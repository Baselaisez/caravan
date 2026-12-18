"""Incentive and inward-processing commitment tracker (Task 32).

An exporter who imports inputs under a scheme (for example inward processing) commits to export a value or quantity
by a deadline. Caravan counts the exports the user links to the commitment (invoices of its own shipments) and the
inputs the user records as imported, and warns before the deadline. It only counts: it never says a commitment is met,
closed or compliant, never files, and never applies for or closes anything. What the scheme is called and how it works
comes from the origin pack's ``incentives`` entry; a seller with no pack, or a pack with no scheme, gets "nothing
recorded".

``<data>/commitments/<id>.json`` is the commitment. ``<id>.links.jsonl`` holds the links, append-only: a link is
never changed or removed, and a wrong one is answered by an entry with ``cancels: <id>`` (as in ``statuslog``). It is
written under ``lock.FileLock``. Money is integer minor units; quantities are ``Decimal``; each percent is rounded once,
half-up. A rate that is missing means "not converted", never 0. Every date comparison takes ``as_of``."""
from __future__ import annotations

import json
import os
import re
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import fx, io_utf8, money, packs, receivables, seller, sheets
from . import shipment as shipment_mod
from .issues import Issue
from .lock import FileLock

DEFAULT_WARN_DAYS = 60  # ruling C11: used when the pack's scheme gives no warn_days
KINDS = ("export", "import")
_KEYS = ("id", "scheme", "authorisation", "issued", "deadline", "value", "currency", "quantities", "inputs_allowed")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_AMOUNT = re.compile(r"\d{1,15}(\.\d{1,6})?", re.ASCII)
_QUANTITY = re.compile(r"\d{1,15}(\.\d{1,6})?", re.ASCII)
_NOT_CHECKED = ("cm_nc_terms", "cm_nc_closing", "cm_nc_extensions", "cm_nc_basis", "cm_nc_goods")


class CommitmentError(Exception):
    """Input or a file cannot be used; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> CommitmentError:
    return CommitmentError("E_COMMITMENT_INVALID", message)


def commitment_file(data_dir, cid: str) -> Path:
    return Path(data_dir) / "commitments" / ("%s.json" % cid)


def links_file(data_dir, cid: str) -> Path:
    return Path(data_dir) / "commitments" / ("%s.links.jsonl" % cid)


# ------------------------------------------------------------------ reading input
def _day(value, name: str) -> date:
    if isinstance(value, str) and _ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise _invalid("%s must be a date as YYYY-MM-DD, got %r" % (name, value))


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _invalid("%s must be a text" % name)
    return value.strip()


def _currency(value) -> str:
    try:
        money.exponent(value)
    except (money.UnknownCurrency, TypeError):
        raise _invalid("currency %r is not a known currency code such as USD or EUR" % (value,))
    return value


def _amount(value, name: str, currency: str) -> int:
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise _invalid('%s must be an amount written as text such as "100000.00", got %r' % (name, value))
    try:
        return money.to_minor(value, currency)
    except ValueError as exc:
        raise _invalid("%s: %s" % (name, exc))


def _quantity(value, name: str) -> Decimal:
    if not isinstance(value, str) or not _QUANTITY.fullmatch(value) or Decimal(value) <= 0:
        raise _invalid('%s must be a quantity above 0 written as text such as "20000", got %r' % (name, value))
    return Decimal(value)


def _dec(x: Decimal) -> str:
    s = format(x, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _quantity_list(value, name: str) -> List[dict]:
    if not isinstance(value, list) or not value:
        raise _invalid("%s must be a list of {product, quantity, unit}" % name)
    out, seen = [], set()
    for n, item in enumerate(value, 1):
        where = "%s #%d" % (name, n)
        if not isinstance(item, dict) or set(item) - {"product", "quantity", "unit"}:
            raise _invalid("%s must be {product, quantity, unit}" % where)
        product = _text(item.get("product"), where + " product")
        if product in seen:
            raise _invalid("%s: product %r is listed twice" % (where, product))
        seen.add(product)
        out.append({"product": product, "quantity": _dec(_quantity(item.get("quantity"), where + " quantity")),
                    "unit": _text(item.get("unit"), where + " unit")})
    return out


def _quantity_map(value, name: str) -> Dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _invalid('%s must be {"<product>": "<quantity>"}' % name)
    return {_text(k, name + " product"): _dec(_quantity(v, "%s %s" % (name, k))) for k, v in value.items()}


# ------------------------------------------------------------------ the commitment
def add(data_dir, data: dict, origin: Optional[packs.Pack]) -> Path:
    """Save a commitment: ``id``, ``scheme`` (a key of the origin pack's schemes, or free text when the pack has none),
    ``authorisation`` (the number as the authority wrote it), ``issued``, ``deadline``, ``value`` as text with its
    ``currency`` and/or ``quantities`` per product, and optionally ``inputs_allowed`` (``value`` and/or ``quantities``).
    Nothing is written when the data is refused (``E_COMMITMENT_INVALID``)."""
    if not isinstance(data, dict):
        raise _invalid("a commitment is a JSON object")
    unknown = sorted(set(data) - set(_KEYS))
    if unknown:
        raise _invalid("unknown key %s; the keys are %s" % (", ".join(unknown), ", ".join(_KEYS)))
    cid = data.get("id")
    if not isinstance(cid, str) or not _ID.fullmatch(cid):
        raise _invalid("id must be letters, digits, dot, dash or underscore (at most 64), got %r" % (cid,))
    scheme = _text(data.get("scheme"), "scheme")
    keys = [s.key for s in packs.schemes(origin)] if origin is not None else []
    if keys and scheme not in keys:
        raise _invalid("scheme %r is not one of the %s pack's schemes: %s" % (scheme, origin.country, ", ".join(keys)))
    issued, deadline = _day(data.get("issued"), "issued"), _day(data.get("deadline"), "deadline")
    if issued > deadline:
        raise _invalid("issued (%s) is after the deadline (%s)" % (data["issued"], data["deadline"]))
    if data.get("value") is None and data.get("quantities") is None:
        raise _invalid("give a value (with its currency) and/or quantities per product")
    cur = _currency(data.get("currency")) if data.get("currency") is not None or data.get("value") is not None else None
    record: Dict[str, Any] = {"id": cid, "scheme": scheme, "authorisation": _text(data.get("authorisation"),
                                                                                  "authorisation"),
                              "issued": data["issued"], "deadline": data["deadline"], "currency": cur,
                              "value_minor": None if data.get("value") is None else _amount(data["value"], "value", cur),
                              "quantities": [] if data.get("quantities") is None
                              else _quantity_list(data["quantities"], "quantities"), "inputs_allowed": None}
    allowed = data.get("inputs_allowed")
    if allowed is not None:
        if not isinstance(allowed, dict) or set(allowed) - {"value", "quantities"} or not allowed:
            raise _invalid("inputs_allowed is {value, quantities}")
        if cur is None and allowed.get("value") is not None:
            raise _invalid("inputs_allowed value needs the commitment's currency")
        record["inputs_allowed"] = {
            "value_minor": None if allowed.get("value") is None else _amount(allowed["value"], "inputs_allowed value", cur),
            "quantities": [] if allowed.get("quantities") is None
            else _quantity_list(allowed["quantities"], "inputs_allowed quantities")}
    path = commitment_file(data_dir, cid)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path):
        if path.exists():
            raise _invalid("commitment %s already exists; use another id" % cid)
        io_utf8.atomic_write_json(path, record)
    return path


def load(data_dir, cid: str) -> dict:
    path = commitment_file(data_dir, cid) if isinstance(cid, str) and _ID.fullmatch(cid) else None
    if path is None or not path.is_file():
        raise CommitmentError("E_COMMITMENT_UNKNOWN", "there is no commitment %r; add it with commit add" % (cid,))
    try:
        return io_utf8.read_json(path)
    except (OSError, ValueError) as exc:
        raise CommitmentError("E_COMMITMENT_INVALID", "commitment %s cannot be read: %s" % (cid, exc))


# ------------------------------------------------------------------ the links
def entries(data_dir, cid: str) -> List[dict]:
    """Every line of the links log in the order recorded, cancelling entries too; ``[]`` before the first."""
    path = links_file(data_dir, cid)
    if not path.is_file():
        return []
    out = []
    for n, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if text.strip():
            try:
                rec = json.loads(text)
                if isinstance(rec["id"], bool) or not isinstance(rec["id"], int) or rec["kind"] not in KINDS:
                    raise ValueError("bad id or kind")
            except (ValueError, KeyError, TypeError) as exc:
                raise CommitmentError("E_COMMITMENT_INVALID", "%s line %d cannot be read: %s" % (path.name, n, exc))
            out.append(rec)
    return out


def active(all_entries: List[dict]) -> List[dict]:
    gone = {e.get("cancels") for e in all_entries if e.get("cancels") is not None}
    return [e for e in all_entries if e.get("cancels") is None and e["id"] not in gone]


def _check_ref(kind: str, ref: dict, c: dict) -> dict:
    allowed = {"export": ("invoice", "shipment", "date", "currency", "total_minor", "quantities"),
               "import": ("reference", "date", "currency", "value_minor", "quantities")}[kind]
    unknown = sorted(set(ref) - set(allowed))
    if unknown:
        raise _invalid("unknown key %s in the %s; the keys are %s" % (", ".join(unknown), kind, ", ".join(allowed)))
    out: Dict[str, Any] = {"date": _day(ref.get("date"), "date").isoformat(), "currency": _currency(ref.get("currency"))}
    amount_key = "total_minor" if kind == "export" else "value_minor"
    amount = ref.get(amount_key)
    if amount is not None and (isinstance(amount, bool) or not isinstance(amount, int) or amount < 0):
        raise _invalid("%s must be a whole number of minor units, got %r" % (amount_key, amount))
    out[amount_key] = amount
    out["quantities"] = _quantity_map(ref.get("quantities"), "quantities")
    if amount is None and not out["quantities"]:
        raise _invalid("a %s needs an amount or quantities" % kind)
    names = ("invoice", "shipment") if kind == "export" else ("reference",)
    for name in names:
        out[name] = _text(ref.get(name), name)
    return out


def link(data_dir, cid: str, kind: str, ref: dict) -> None:
    """Append a link: an export (``invoice``, ``shipment``, ``date``, ``currency``, ``total_minor``, optional
    ``quantities``) or an import of inputs (``reference``, ``date``, ``currency``, ``value_minor``, optional
    ``quantities``). A correction is ``{"cancels": <link id>}``; the line it answers stays in the file."""
    if kind not in KINDS:
        raise _invalid("kind must be export or import, got %r" % (kind,))
    if not isinstance(ref, dict):
        raise _invalid("a link is a JSON object")
    c = load(data_dir, cid)
    path = links_file(data_dir, cid)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path):
        log = entries(data_dir, cid)
        next_id = max((e["id"] for e in log), default=0) + 1
        if "cancels" in ref:
            target_id = ref["cancels"]
            if len(ref) != 1 or isinstance(target_id, bool) or not isinstance(target_id, int):
                raise _invalid('a correction is only {"cancels": <the number of the link>}')
            target = next((e for e in active(log) if e["id"] == target_id), None)
            if target is None:
                raise _invalid("link %s is not an active link of %s, so there is nothing to cancel" % (target_id, cid))
            new = {"id": next_id, "kind": target["kind"], "ref": target["ref"], "cancels": target_id}
        else:
            checked = _check_ref(kind, ref, c)
            if kind == "export" and any(e["kind"] == "export" and e["ref"].get("invoice") == checked["invoice"]
                                        and e["ref"].get("shipment") == checked["shipment"] for e in active(log)):
                raise _invalid("invoice %s of %s is already linked to %s: cancel that link first" %
                               (checked["invoice"], checked["shipment"], cid))
            if kind == "import" and any(e["kind"] == "import" and e["ref"].get("reference") == checked["reference"]
                                        for e in active(log)):
                raise _invalid("an import with reference %s is already recorded for %s: cancel it first"
                               % (checked["reference"], cid))
            new = {"id": next_id, "kind": kind, "ref": checked, "cancels": None}
        with open(str(path), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(new, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())


def import_batch(data_dir, cid: str, items: Any) -> int:
    """Record inputs imported under the scheme: a list of ``{date, reference, currency, value, quantities}`` with the
    same strict reading as ``add`` (value and quantities are plain decimals as text). The whole batch is checked first:
    one bad item, a ``cancels`` entry or a reference seen twice (in the batch or in the log) refuses it all, with
    nothing written. Returns the number recorded."""
    if not isinstance(items, list) or not items:
        raise _invalid("imports are a JSON list (or one object) of {date, reference, currency, value, quantities}")
    c = load(data_dir, cid)
    path = links_file(data_dir, cid)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path):
        log = entries(data_dir, cid)
        next_id = max((e["id"] for e in log), default=0) + 1
        seen = {e["ref"].get("reference") for e in active(log) if e["kind"] == "import"}
        lines = []
        for n, item in enumerate(items, 1):
            try:
                if not isinstance(item, dict):
                    raise _invalid("an import is a JSON object")
                if "cancels" in item:
                    raise _invalid("an import cannot cancel; take a link back with commit link --cancels")
                unknown = sorted(set(item) - {"date", "reference", "currency", "value", "quantities"})
                if unknown:
                    raise _invalid("unknown key %s" % ", ".join(unknown))
                cur = _currency(item.get("currency"))
                minor = None if item.get("value") is None else _amount(item["value"], "value", cur)
                ref = _check_ref("import", {"date": item.get("date"), "reference": item.get("reference"), "currency": cur,
                                            "value_minor": minor, "quantities": item.get("quantities")}, c)
                if ref["reference"] in seen:
                    raise _invalid("reference %s is already recorded (in this batch or the log)" % ref["reference"])
            except CommitmentError as exc:
                raise CommitmentError(exc.code, "import #%d: %s" % (n, exc))
            seen.add(ref["reference"])
            lines.append({"id": next_id + n - 1, "kind": "import", "ref": ref, "cancels": None})
        with open(str(path), "a", encoding="utf-8", newline="\n") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
            f.flush()
            os.fsync(f.fileno())
    return len(lines)


def invoice_ref(data_dir, sid: str, number: str, quantities: Optional[Dict[str, str]] = None) -> dict:
    """The export link for invoice ``number`` of shipment ``sid`` (one of Caravan's own linked commercial invoices)."""
    found, _ = receivables.invoices(shipment_mod.load(data_dir, sid))
    inv = next((i for i in found if i.number == number), None)
    if inv is None:
        raise _invalid("shipment %s has no linked commercial invoice numbered %r (found: %s)"
                       % (sid, number, ", ".join(i.number for i in found) or "none"))
    ref = {"invoice": inv.number, "shipment": sid, "date": inv.date, "currency": inv.currency,
           "total_minor": inv.total_minor}
    if quantities:
        ref["quantities"] = quantities
    return ref


def foreign_currencies(data_dir, cid: str) -> List[str]:
    """The currencies of the active links other than the commitment's own: what a rate table has to cover."""
    cur = load(data_dir, cid).get("currency")
    return sorted({e["ref"]["currency"] for e in active(entries(data_dir, cid))} - {cur})


# ------------------------------------------------------------------ status
def _convert(minor: int, frm: str, to: Optional[str], table: Optional["fx.RateTable"]) -> Optional[int]:
    if frm == to:
        return minor
    if table is None or to is None:
        return None
    try:
        return fx.convert(minor, frm, to, table)
    except fx.RateMissing:
        return None


def _percent(part, whole) -> str:
    """``part`` / ``whole`` as a percent with two decimals, rounded once, half-up."""
    hundredths = int((Fraction(part) * 10000 / Fraction(whole) + Fraction(1, 2)).__floor__())
    return "%d.%02d" % divmod(hundredths, 100)


def _scheme_info(data_dir, c: dict, origin: Optional[packs.Pack], issues: List[Issue]) -> dict:
    if origin is None:
        cc = seller.country(data_dir)[0]
        return {"status": "no_pack" if cc else "generic", "cc": cc, "name": None, "text": None, "to_confirm": False,
                "warn_days": None}
    scheme = next((s for s in packs.schemes(origin) if s.key == c["scheme"]), None)
    if scheme is None:
        return {"status": "nothing_recorded", "cc": origin.country, "name": None, "text": None, "to_confirm": False,
                "warn_days": None}
    to_confirm = packs.is_to_confirm(packs._entry(origin, "incentives"))
    if to_confirm:
        issues.append(packs.confirm_issue(origin, "incentives"))
    return {"status": "scheme", "cc": origin.country, "name": scheme.name, "text": scheme.text,
            "to_confirm": to_confirm, "warn_days": scheme.warn_days}


def _by_product(rows: List[dict], want: List[dict]) -> List[dict]:
    """Per committed product: the quantity counted from ``rows`` against the quantity wanted."""
    out = []
    for item in want:
        done = sum((Decimal(r["quantities"][item["product"]]) for r in rows if item["product"] in r["quantities"]),
                   Decimal(0))
        total = Decimal(item["quantity"])
        out.append({"product": item["product"], "unit": item["unit"], "committed": item["quantity"], "done": _dec(done),
                    "left": _dec(max(Decimal(0), total - done)), "percent": _percent(done, total)})
    return out


def status(data_dir, cid: str, as_of: date, table: Optional["fx.RateTable"], origin: Optional[packs.Pack]) -> dict:
    """What the linked exports and recorded inputs add up to on ``as_of``. Exports dated after ``as_of`` are not yet
    counted, and exports dated after the deadline are listed, not counted. An export in another currency is counted
    only when ``table`` converts it ("not converted" otherwise, never 0). ``W_COMMITMENT_DEADLINE`` when time is
    running out (the scheme's ``warn_days`` from the pack, else 60 days) and something is left; ``W_INPUTS_OVER`` when
    the inputs recorded exceed what the authorisation allows. Nothing here says the commitment is met or closed."""
    c = load(data_dir, cid)
    issues: List[Issue] = []
    cur, value = c.get("currency"), c.get("value_minor")
    deadline = date.fromisoformat(c["deadline"])
    log = active(entries(data_dir, cid))
    counted, not_converted, not_yet, after = [], [], [], []
    for e in (x for x in log if x["kind"] == "export"):
        ref = e["ref"]
        row = dict(ref, link=e["id"], converted_minor=None)
        day = date.fromisoformat(ref["date"])
        if day > as_of:
            not_yet.append(row)
        elif day > deadline:
            after.append(row)
        else:
            row["converted_minor"] = None if ref["total_minor"] is None or cur is None else \
                _convert(ref["total_minor"], ref["currency"], cur, table)
            counted.append(row)
            if ref["total_minor"] is not None and cur is not None and row["converted_minor"] is None:
                not_converted.append(row)
    done = None if value is None else sum(r["converted_minor"] for r in counted if r["converted_minor"] is not None)
    left = None if value is None else max(0, value - done)
    percent = None if value is None else (_percent(done, value) if value else None)
    quantities = _by_product(counted, c["quantities"])
    if not_converted:
        issues.append(Issue("W_NOT_CONVERTED", "warning", "%d export(s) in another currency than %s are not counted, "
                            "because no rate table converts them (give --rates): %s"
                            % (len(not_converted), cur, ", ".join(r["invoice"] for r in not_converted))))
    # inputs
    imports, imp_not_converted = [], []
    for e in (x for x in log if x["kind"] == "import" and date.fromisoformat(x["ref"]["date"]) <= as_of):
        ref = e["ref"]
        row = dict(ref, link=e["id"], converted_minor=None if ref["value_minor"] is None or cur is None
                   else _convert(ref["value_minor"], ref["currency"], cur, table))
        imports.append(row)
        if ref["value_minor"] is not None and cur is not None and row["converted_minor"] is None:
            imp_not_converted.append(row)
    if imp_not_converted:
        issues.append(Issue("W_NOT_CONVERTED", "warning", "%d input import(s) in another currency than %s are not counted, "
                            "because no rate table converts them: %s" % (len(imp_not_converted), cur,
                                                                         ", ".join(r["reference"] for r in imp_not_converted))))
    allowed = c.get("inputs_allowed")
    used = sum(r["converted_minor"] for r in imports if r["converted_minor"] is not None)
    used_q: Dict[str, Decimal] = {}
    for r in imports:
        for p, q in r["quantities"].items():
            used_q[p] = used_q.get(p, Decimal(0)) + Decimal(q)
    inputs = {"used_minor": used, "allowed_minor": allowed["value_minor"] if allowed else None, "currency": cur,
              "imports": imports, "not_converted": imp_not_converted,
              "quantities": [{"product": p, "used": _dec(q), "allowed": None, "unit": None}
                             for p, q in sorted(used_q.items())]}
    if allowed:
        want = {a["product"]: a for a in allowed["quantities"]}
        for row in inputs["quantities"]:
            if row["product"] in want:
                row["allowed"], row["unit"] = want[row["product"]]["quantity"], want[row["product"]]["unit"]
        over = []
        if allowed["value_minor"] is not None and used > allowed["value_minor"]:
            over.append("value %s of %s allowed" % (money.format_minor(used, cur, "en"),
                                                    money.format_minor(allowed["value_minor"], cur, "en")))
        for row in inputs["quantities"]:
            if row["allowed"] is not None and Decimal(row["used"]) > Decimal(row["allowed"]):
                over.append("%s %s %s of %s allowed" % (row["product"], row["used"], row["unit"], row["allowed"]))
        if over:
            issues.append(Issue("W_INPUTS_OVER", "warning", "the inputs recorded are over what the authorisation allows: "
                                "%s (check the imports and the authorisation)" % "; ".join(over)))
    # the deadline
    info = _scheme_info(data_dir, c, origin, issues)
    days_left = (deadline - as_of).days
    warn = info["warn_days"] if info["warn_days"] is not None else DEFAULT_WARN_DAYS
    unfinished = (left is not None and left > 0) or any(Decimal(q["left"]) > 0 for q in quantities)
    if unfinished and days_left <= warn:
        when = ("%d days left" % days_left) if days_left >= 0 else ("the deadline passed %d days ago" % -days_left)
        issues.append(Issue("W_COMMITMENT_DEADLINE", "warning", "commitment %s: %s (deadline %s, warning from %d days "
                            "before) and exports are still left to count" % (cid, when, c["deadline"], warn)))
    return {"id": cid, "scheme": c["scheme"], "scheme_info": info, "authorisation": c["authorisation"],
            "issued": c["issued"], "deadline": c["deadline"], "as_of": as_of.isoformat(), "days_left": days_left,
            "warn_days": warn, "currency": cur, "value_minor": value, "done_minor": done, "left_minor": left,
            "percent": percent, "exports": counted, "not_converted": not_converted, "not_yet": not_yet,
            "after_deadline": after, "quantities": quantities, "inputs": inputs, "not_checked": list(_NOT_CHECKED),
            "issues": issues}


# ------------------------------------------------------------------ words and the sheet
def _fmt(minor: Optional[int], cur: Optional[str], lang: str) -> str:
    from .labels import label
    if minor is None or cur is None:
        return label("cm_not_converted", lang)
    return "%s %s" % (money.format_minor(minor, cur, lang), cur)


def _pack_text(by_lang: Optional[Dict[str, str]], lang: str) -> str:
    return (by_lang or {}).get(lang) or (by_lang or {}).get("en") or ""


def statements(result: dict, lang: str) -> Dict[str, Optional[str]]:
    """The sheet's own words in ``lang``. Counts and dates, never a verdict on the commitment."""
    from .labels import label
    cur = result["currency"]
    out: Dict[str, Optional[str]] = {"progress": None, "left": None}
    if result["value_minor"] is not None:
        out["progress"] = label("cm_progress_text", lang).format(
            percent=result["percent"], done=_fmt(result["done_minor"], cur, lang), value=_fmt(result["value_minor"], cur, lang))
        out["left"] = label("cm_left_text", lang).format(left=_fmt(result["left_minor"], cur, lang))
    days = result["days_left"]
    out["days"] = (label("cm_days_text", lang) if days >= 0 else label("cm_days_passed", lang)).format(
        days=abs(days), deadline=result["deadline"])
    inp = result["inputs"]
    if inp["allowed_minor"] is not None:
        out["inputs"] = label("cm_inputs_allowed", lang).format(used=_fmt(inp["used_minor"], cur, lang),
                                                                allowed=_fmt(inp["allowed_minor"], cur, lang))
    else:
        out["inputs"] = label("cm_inputs_used", lang).format(used=_fmt(inp["used_minor"], cur, lang))
    info = result["scheme_info"]
    if info["status"] == "scheme":
        text = "%s: %s" % (_pack_text(info["name"], lang), _pack_text(info["text"], lang))
        if info["to_confirm"] and packs.TO_CONFIRM_MARK not in text:
            text = "%s %s" % (packs.TO_CONFIRM_MARK, text)
        out["scheme"] = text
    else:
        key = {"nothing_recorded": "cm_nothing_recorded", "no_pack": "cm_no_pack", "generic": "cm_nothing_generic"}[info["status"]]
        out["scheme"] = label(key, lang).format(cc=info["cc"] or "")
    out["not_checked"] = "%s %s" % (label("cm_not_checked", lang), "; ".join(label(k, lang) for k in result["not_checked"]))
    return out


def sheet(result: dict, langs) -> "sheets.Sheet":
    """The sheet ``workings/commitment-<id>``: strings only, read back by ``sheets.write``. It never goes to
    ``documents/``."""
    from .labels import label
    lang = list(langs)[0]
    say = statements(result, lang)
    cur = result["currency"]
    cols = lambda keys: [sheets.Column(k, "cm_c_" + k) for k in keys]  # noqa: E731
    ex_rows = [{"invoice": r["invoice"], "shipment": r["shipment"], "date": r["date"],
                "amount": _fmt(r["total_minor"], r["currency"], lang),
                "counted": _fmt(r["converted_minor"], cur, lang)} for r in result["exports"]]
    im_rows = [{"reference": r["reference"], "date": r["date"], "amount": _fmt(r["value_minor"], r["currency"], lang),
                "counted": _fmt(r["converted_minor"], cur, lang)} for r in result["inputs"]["imports"]]
    q_rows = [{"product": q["product"], "committed": "%s %s" % (q["committed"], q["unit"]), "done": q["done"],
               "left": q["left"], "percent": q["percent"] + " %"} for q in result["quantities"]]
    tables = [sheets.Table("exports", "cm_t_exports", cols(("invoice", "shipment", "date", "amount", "counted")), ex_rows),
              sheets.Table("imports", "cm_t_imports", cols(("reference", "date", "amount", "counted")), im_rows)]
    if q_rows:
        tables.append(sheets.Table("quantities", "cm_t_quantities", cols(("product", "committed", "done", "left", "percent")),
                                   q_rows))
    fields = [sheets.Field("id", "cm_id", result["id"]), sheets.Field("scheme", "cm_scheme", result["scheme"]),
              sheets.Field("authorisation", "cm_authorisation", result["authorisation"]),
              sheets.Field("issued", "cm_issued", result["issued"]), sheets.Field("deadline", "cm_deadline", result["deadline"]),
              sheets.Field("as_of", "cmp_as_of", result["as_of"]), sheets.Field("days", "cm_days_left", str(result["days_left"]))]
    if say["progress"]:
        fields += [sheets.Field("progress", "cm_progress", say["progress"]), sheets.Field("left", "cm_left", say["left"])]
    fields.append(sheets.Field("inputs", "cm_inputs", say["inputs"]))
    notes = [say["scheme"], say["not_checked"], label("cm_files_nothing", lang)] + [i.message for i in result["issues"]]
    return sheets.Sheet(kind="commitment", title="cm_title", langs=list(langs), issue_date=result["as_of"], number=None,
                        banner=None, fields=fields, tables=tables, notes=notes)
