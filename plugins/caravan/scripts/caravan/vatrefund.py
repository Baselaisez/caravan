"""Purchase VAT log and the refund data sheet (Task 31).

Exporters in many countries can claim back the VAT they paid on purchases for exported goods. What a country allows is
recorded in its origin pack (``texts.json`` key ``vat_refund``); Caravan only prepares data: the input VAT the user
recorded, the exports of a period in the home currency, and the pack's checklist with what the user marked present or
missing. It never says a refund is due, never files and never claims.

``<data>/purchases.jsonl`` is the purchase VAT log. It is append-only: an entry is never changed or removed, and a wrong
one is answered by a new entry with ``cancels: <id>`` (as in ``statuslog``). It is written under ``lock.FileLock``.
Money is integer minor units; a rate is ``Decimal``; each figure is rounded once, half-up. A missing rate means the
conversion is not run, never 0. The data sheet is a workings sheet: it never goes to ``documents/``."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import fx, io_utf8, money, packs, receivables, seller, sheets, statuslog
from . import shipment as shipment_mod
from .issues import Issue
from .lock import FileLock

PURCHASES_FILE = "purchases.jsonl"
MARKS = ("present", "missing", "not_applicable")
NOT_MARKED = "not_marked"
_KEYS = ("supplier", "number", "date", "net", "vat", "vat_rate", "currency", "shipment", "cancels")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_AMOUNT = re.compile(r"\d{1,15}(\.\d{1,6})?", re.ASCII)
_PERIOD = re.compile(r"(\d{4})(-(\d{2}))?", re.ASCII)
_NOT_CHECKED = ("vr_nc_conditions", "vr_nc_deadline", "vr_nc_invoices", "vr_nc_amounts", "vr_nc_scope")


class VatRefundError(Exception):
    """Input or a file cannot be used; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Purchase:
    id: int
    supplier: str
    number: Optional[str]
    date: str
    net_minor: int
    vat_rate: Decimal
    vat_minor: int
    currency: str
    shipment: Optional[str]
    cancels: Optional[int]


def _invalid(message: str) -> VatRefundError:
    return VatRefundError("E_PURCHASE_INVALID", message)


def purchases_file(data_dir) -> Path:
    return Path(data_dir) / PURCHASES_FILE


# ------------------------------------------------------------------ the log
def _from_json(rec: Any, line: int) -> Purchase:
    try:
        ids = (rec["id"], rec["net_minor"], rec["vat_minor"])
        if any(isinstance(x, bool) or not isinstance(x, int) for x in ids):
            raise ValueError("whole numbers expected")
        cancels = rec.get("cancels")
        if cancels is not None and (isinstance(cancels, bool) or not isinstance(cancels, int)):
            raise ValueError("cancels must be a whole number")
        for name in ("supplier", "date", "currency"):
            if not isinstance(rec[name], str):
                raise ValueError("%s must be text" % name)
        for name in ("number", "shipment"):
            if rec.get(name) is not None and not isinstance(rec[name], str):
                raise ValueError("%s must be text" % name)
        money.exponent(rec["currency"])
        return Purchase(rec["id"], rec["supplier"], rec.get("number"), rec["date"], rec["net_minor"],
                        Decimal(rec["vat_rate"]), rec["vat_minor"], rec["currency"], rec.get("shipment"), cancels)
    except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError) as exc:
        raise VatRefundError("E_PURCHASE_INVALID", "%s line %d cannot be read: %s" % (PURCHASES_FILE, line, exc))


def _to_json(p: Purchase) -> dict:
    return {"id": p.id, "supplier": p.supplier, "number": p.number, "date": p.date, "net_minor": p.net_minor,
            "vat_rate": format(p.vat_rate, "f"), "vat_minor": p.vat_minor, "currency": p.currency,
            "shipment": p.shipment, "cancels": p.cancels}


def entries(data_dir) -> List[Purchase]:
    """Every entry of the log in the order recorded, cancelling entries too; ``[]`` before the first."""
    path = purchases_file(data_dir)
    if not path.is_file():
        return []
    out = []
    for n, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if text.strip():
            try:
                rec = json.loads(text)
            except ValueError as exc:
                raise VatRefundError("E_PURCHASE_INVALID", "%s line %d is not JSON: %s" % (PURCHASES_FILE, n, exc))
            out.append(_from_json(rec, n))
    return out


def active(all_entries: List[Purchase]) -> List[Purchase]:
    """The purchases no cancelling entry points at (the cancelling entries are not purchases)."""
    gone = {e.cancels for e in all_entries if e.cancels is not None}
    return [e for e in all_entries if e.cancels is None and e.id not in gone]


def _amount(value, name: str, currency: str) -> int:
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise _invalid('%s must be an amount written as text such as "400000.00", got %r' % (name, value))
    try:
        return money.to_minor(value, currency)
    except ValueError as exc:
        raise _invalid("%s: %s" % (name, exc))


def _text(value, name: str, required: bool) -> Optional[str]:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise _invalid("%s must be a text%s" % (name, "" if required else " or left out"))
    return value.strip()


def _half_up(x: Fraction) -> int:
    return int((x + Fraction(1, 2)).__floor__())


def _check_new(data: dict) -> Tuple[dict, List[Issue]]:
    supplier = _text(data.get("supplier"), "supplier", True)
    number = _text(data.get("number"), "number", False)
    day = data.get("date")
    if not (isinstance(day, str) and _ISO_DATE.fullmatch(day)):
        raise _invalid("date must be a date as YYYY-MM-DD, got %r" % (day,))
    try:
        date.fromisoformat(day)
    except ValueError:
        raise _invalid("date must be a date as YYYY-MM-DD, got %r" % (day,))
    currency = data.get("currency")
    try:
        money.exponent(currency)
    except (money.UnknownCurrency, TypeError):
        raise _invalid("currency %r is not a known currency code such as TRY, USD or EUR" % (currency,))
    net, vat = _amount(data.get("net"), "net", currency), _amount(data.get("vat"), "vat", currency)
    rate_text = data.get("vat_rate")
    if not isinstance(rate_text, str) or not re.fullmatch(r"\d{1,3}(\.\d{1,4})?", rate_text, re.ASCII):
        raise _invalid('vat_rate must be a percent written as text such as "20", got %r' % (rate_text,))
    rate = Decimal(rate_text)
    if rate > 100:
        raise _invalid("vat_rate must be between 0 and 100, got %s" % rate_text)
    shipment_id = _text(data.get("shipment"), "shipment", False)
    issues = []
    expected = _half_up(Fraction(net) * Fraction(rate) / 100)
    if expected != vat:
        issues.append(Issue("W_VAT_ARITHMETIC", "warning", "net %s x %s %% is %s, but the VAT you gave is %s: check the "
                            "figures on the invoice (the entry is saved as you gave it)"
                            % (money.format_minor(net, currency, "en"), rate_text,
                               money.format_minor(expected, currency, "en"), money.format_minor(vat, currency, "en"))))
    return {"supplier": supplier, "number": number, "date": day, "net_minor": net, "vat_rate": rate, "vat_minor": vat,
            "currency": currency, "shipment": shipment_id}, issues


def _supplier_id(data_dir, text: str) -> str:
    """A supplier given by contact name is stored under the contact's id, so the same invoice entered by id and by name
    is one invoice; text that is neither stays as written."""
    from . import contacts
    try:
        book = contacts.load(data_dir)
    except (contacts.ContactError, OSError, ValueError, TypeError, AttributeError):
        return text
    if text in book:
        return text
    named = [c.id for c in book.values() if c.name.casefold() == text.casefold()]
    return named[0] if len(named) == 1 else text


def _prepare(data_dir, log: List[Purchase], data: dict) -> Tuple[Purchase, List[Issue]]:
    """Check one entry against the log as it stands and return it, writing nothing."""
    if not isinstance(data, dict):
        raise _invalid("a purchase is a JSON object")
    unknown = sorted(set(data) - set(_KEYS))
    if unknown:
        raise _invalid("unknown key %s; the keys are %s" % (", ".join(unknown), ", ".join(_KEYS)))
    next_id = max((e.id for e in log), default=0) + 1
    if "cancels" in data:
        target_id = data["cancels"]
        if len(data) != 1 or isinstance(target_id, bool) or not isinstance(target_id, int):
            raise _invalid("a correction is only {\"cancels\": <the number of the entry>}")
        target = next((e for e in active(log) if e.id == target_id), None)
        if target is None:
            raise _invalid("entry %s is not an active purchase, so there is nothing to cancel" % target_id)
        return Purchase(next_id, target.supplier, target.number, target.date, target.net_minor, target.vat_rate,
                        target.vat_minor, target.currency, target.shipment, target_id), []
    fields, issues = _check_new(data)
    fields["supplier"] = _supplier_id(data_dir, fields["supplier"])
    if fields["number"] is not None and any(
            e.supplier == fields["supplier"] and e.number == fields["number"] for e in active(log)):
        issues.append(Issue("W_PURCHASE_DUPLICATE", "warning", "purchase %s of %s is already in the log: if this "
                            "is the same invoice, cancel one entry or the VAT counts twice"
                            % (fields["number"], fields["supplier"])))
    if fields["shipment"] is not None and not (shipment_mod.folder(data_dir, fields["shipment"])
                                               / shipment_mod.FILE_NAME).is_file():
        issues.append(Issue("W_PURCHASE_SHIPMENT_UNKNOWN", "warning", "there is no shipment %r yet, so this "
                            "purchase is not linked to any export until there is" % fields["shipment"]))
    return Purchase(next_id, cancels=None, **fields), issues


def record_purchases(data_dir, batch: List[dict]) -> Tuple[List[Purchase], List[Issue]]:
    """Append purchases (``supplier`` as a contact id or name, ``number`` or null, ``date``, ``net``, ``vat``,
    ``vat_rate`` in percent, ``currency``, ``shipment`` or null; amounts and rate are text), or corrections
    ``{"cancels": <id>}``. The whole batch is checked first: if any entry is refused (``E_PURCHASE_INVALID``) nothing is
    written. ``W_VAT_ARITHMETIC`` when net x rate is not the VAT."""
    path = purchases_file(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path):
        log = entries(data_dir)
        new, issues = [], []
        for n, data in enumerate(batch, 1):
            try:
                p, more = _prepare(data_dir, log + new, data)
            except VatRefundError as exc:
                raise VatRefundError(exc.code, "entry %d of the file: %s (nothing was written)" % (n, exc)
                                     if len(batch) > 1 else str(exc))
            new.append(p)
            issues.extend(more)
        if new:
            with open(str(path), "a", encoding="utf-8", newline="\n") as f:
                f.write("".join(json.dumps(_to_json(p), ensure_ascii=False) + "\n" for p in new))
                f.flush()
                os.fsync(f.fileno())
    return new, issues


def record_purchase(data_dir, data: dict) -> Tuple[Purchase, List[Issue]]:
    """One purchase, or one correction; see ``record_purchases``."""
    new, issues = record_purchases(data_dir, [data])
    return new[0], issues


def prefill(data_dir, sid: str) -> List[dict]:
    """One draft purchase per supplier of the shipment's award, for the user to complete: the supplier and the net goods
    from the award, the shipment and the currency; the number, date, VAT rate and VAT are left null."""
    award = shipment_mod.load_award(data_dir, sid)
    if award is None:
        raise VatRefundError("E_NO_AWARD", "shipment %r has no supplier award yet (award a supplier per line first)" % sid)
    currency = award["currency"]
    exp = money.exponent(currency)
    by: Dict[str, int] = {}
    for rec in award["lines"].values():
        by[rec["supplier"]] = by.get(rec["supplier"], 0) + rec["goods_minor"]
    return [{"supplier": sup, "number": None, "date": None, "net": format(Decimal(minor).scaleb(-exp), "f"),
             "vat_rate": None, "vat": None, "currency": currency, "shipment": sid}
            for sup, minor in sorted(by.items())]


# ------------------------------------------------------------------ the data sheet
def _period(period: str) -> str:
    m = _PERIOD.fullmatch(period) if isinstance(period, str) else None
    if m is None or (m.group(3) is not None and not 1 <= int(m.group(3)) <= 12):
        raise VatRefundError("E_INPUT_INVALID", "the period must be a month YYYY-MM or a year YYYY, got %r" % (period,))
    return period


def exports(data_dir, period: str) -> Tuple[List[Tuple[shipment_mod.Shipment, receivables.Invoice]], List[Issue]]:
    """The exports of the period: every linked legal commercial invoice, in any shipment, dated in the period."""
    period = _period(period)
    out, issues = [], []
    root = Path(data_dir) / "shipments"
    for folder in sorted(p for p in root.glob("*") if (p / shipment_mod.FILE_NAME).is_file()) if root.is_dir() else []:
        try:
            s = shipment_mod.load(data_dir, folder.name)
        except shipment_mod.ShipmentError as exc:
            issues.append(Issue("W_SHIPMENT_UNREADABLE", "warning", "shipment %s cannot be read, so its exports are not "
                                "counted: %s" % (folder.name, exc)))
            continue
        found, more = receivables.invoices(s)
        issues.extend(more)
        out.extend((s, inv) for inv in found if inv.date.startswith(period))
    return out, issues


def _home(data_dir, home: Optional[str], origin: Optional[packs.Pack]) -> Optional[str]:
    """C28, as ``receivables.home_currency``: the profile's ``home_currency``, else the origin pack's currency."""
    if home:
        return home
    from . import profile as profile_mod
    try:
        from_profile = profile_mod.load_profile(Path(data_dir)).home_currency
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        from_profile = None
    return from_profile or (origin.currency if origin is not None else None)


def _closing_day(data_dir, s, inv) -> Optional[date]:
    try:
        return receivables.export_date(statuslog.load(data_dir, s.id), "export_date", inv)
    except (statuslog.StatusError, OSError, ValueError):
        return None


def _checklist(rule: Optional[packs.VatRefundRule], origin: Optional[packs.Pack], cc: Optional[str],
               marks: Dict[str, str], issues: List[Issue]) -> dict:
    if rule is None:
        if origin is not None:
            status = "nothing_recorded"
        else:
            status = "no_pack" if cc else "generic"
        return {"status": status, "cc": cc, "items": [], "period_text": None, "conversion_text": None,
                "to_confirm": False}
    unknown = sorted(set(marks) - {k for k, _ in rule.checklist})
    if unknown:
        issues.append(Issue("W_MARK_UNKNOWN", "warning", "the marks %s are not items of the pack's checklist, so they are "
                            "left out" % ", ".join(unknown)))
    items = [{"key": k, "text": text, "status": marks.get(k, NOT_MARKED)} for k, text in rule.checklist]
    if rule.to_confirm and origin is not None:
        issues.append(packs.confirm_issue(origin, "vat_refund"))
    return {"status": "rule", "cc": cc, "items": items, "period_text": rule.period,
            "conversion_text": rule.conversion_text, "to_confirm": rule.to_confirm}


def _names(data_dir, purchases: List[Purchase]) -> Dict[str, str]:
    from . import contacts
    try:
        book = contacts.load(data_dir)
    except (contacts.ContactError, OSError, ValueError, TypeError, AttributeError):
        return {}
    return {p.supplier: book[p.supplier].name for p in purchases if p.supplier in book}


def build(data_dir, period: str, as_of: date, table: Optional["fx.RateTable"], marks: Dict[str, str],
          origin: Optional[packs.Pack], home: Optional[str]) -> dict:
    """The refund data of a period. Exports are the linked legal commercial invoices dated in the period, in the home
    currency when ``table`` converts them (else "not converted": a missing rate never counts as 0). The input VAT is that
    of the active purchases linked to those shipments. The checklist is the origin pack's, each item present, missing,
    not_applicable or "not_marked"; with no rule in the pack it says "nothing recorded". Nothing says a refund is due."""
    period = _period(period)
    if not isinstance(marks, dict) or any(v not in MARKS for v in marks.values()) or any(
            not isinstance(k, str) for k in marks):
        raise VatRefundError("E_MARKS_INVALID", "marks are {item: %s}" % " | ".join(MARKS))
    issues: List[Issue] = []
    found, more = exports(data_dir, period)
    issues.extend(more)
    home = _home(data_dir, home, origin)
    cc = origin.country if origin is not None else seller.country(data_dir)[0]
    rows, no_home = [], False
    for s, inv in found:
        converted, rate, rate_date, why = None, None, None, None
        closing = _closing_day(data_dir, s, inv)
        closing_text = None if closing is None else closing.isoformat()
        if home is None:
            no_home = True
            why = "no home currency"
        elif inv.currency == home:
            converted, rate = inv.total_minor, "1"
        else:
            used = table  # a table the user gave is used as given; else the pack's rule: the closing day's rate
            if used is None:
                if closing is None:
                    why = "the day the export declaration closed is not recorded (add export_cleared to the status log)"
                else:
                    used = fx.latest_table(data_dir, inv.currency, home, closing)
                    if used is None:
                        why = "no saved rate table on or before %s converts %s to %s" % (closing_text, inv.currency, home)
            if used is not None:
                try:
                    converted = fx.convert(inv.total_minor, inv.currency, home, used)
                    rate, rate_date = fx.rate_text(used, inv.currency, home), used.rate_date
                except fx.RateMissing:
                    why = "the rate table has no rate for %s to %s" % (inv.currency, home)
                if converted is not None and table is not None and closing is not None and used.rate_date != closing_text:
                    issues.append(Issue("W_RATE_DAY", "warning", "invoice %s: the rate table you gave is dated %s but the "
                                        "export declaration closed on %s; check the pack's conversion rule"
                                        % (inv.number, used.rate_date, closing_text)))
        if why is not None and home is not None:
            issues.append(Issue("W_NOT_CONVERTED", "warning", "invoice %s is not converted to %s: %s"
                                % (inv.number, home, why)))
        rows.append({"shipment": s.id, "invoice": inv.number, "date": inv.date, "currency": inv.currency,
                     "total_minor": inv.total_minor, "converted_minor": converted, "rate": rate, "rate_date": rate_date,
                     "closing_day": closing_text, "not_converted": why})
    if no_home:
        issues.append(Issue("W_HOME_CURRENCY_UNKNOWN", "warning", "no home currency is known (set home_currency in the "
                            "profile), so the exports are not converted"))
    converted_all = bool(rows) and all(r["converted_minor"] is not None for r in rows)
    by_cur: Dict[str, int] = {}
    for r in rows:
        by_cur[r["currency"]] = by_cur.get(r["currency"], 0) + r["total_minor"]
    rates = sorted({"%s %s (%s)" % (r["currency"], r["rate"], r["rate_date"]) for r in rows
                    if r["rate_date"] is not None})
    exp_total = {"home": home, "by_currency": by_cur, "rates": rates, "converted_minor": sum(
        r["converted_minor"] for r in rows) if converted_all else None}
    if not rows:
        issues.append(Issue("W_NO_EXPORTS", "warning", "no linked legal commercial invoice is dated in %s, so there are no "
                            "exports to count" % period))
    # input VAT: purchases linked to a shipment that has an export in the period
    shipments = {r["shipment"] for r in rows}
    log = active(entries(data_dir))
    linked = [p for p in log if p.shipment in shipments]
    unlinked = [p.id for p in log if p.shipment not in shipments]
    if unlinked:
        issues.append(Issue("W_PURCHASES_UNLINKED", "warning", "%d recorded purchases are not linked to an export of %s and "
                            "are not counted: %s" % (len(unlinked), period, ", ".join(str(i) for i in unlinked))))
    vat_by: Dict[str, int] = {}
    for p in linked:
        vat_by[p.currency] = vat_by.get(p.currency, 0) + p.vat_minor
    vat_total, vat_home = None, home
    if linked and home is not None:
        try:
            vat_total = sum(v if c == home else fx.convert(v, c, home, table or fx.latest_table(data_dir, c, home, as_of))
                            for c, v in vat_by.items())
        except (fx.RateMissing, AttributeError):  # no table: AttributeError from None
            vat_total = None
            issues.append(Issue("W_NO_RATE_TABLE", "warning", "no rate table converts the purchase currency to %s, so the "
                                "input VAT is shown by currency only" % home))
    elif not linked:
        vat_total = 0 if home is not None else None
    input_vat = {"by_currency": vat_by, "home": vat_home, "total_minor": vat_total, "count": len(linked)}
    rule = packs.vat_refund_rule(origin) if origin is not None else None
    checklist = _checklist(rule, origin, cc, dict(marks), issues)
    ceiling = None
    if rule is not None and rule.ceiling_percent is not None:
        if exp_total["converted_minor"] is None:
            ceiling = {"percent": format(rule.ceiling_percent, "f"), "base_minor": None, "ceiling_minor": None,
                       "home": home}
        else:
            ceiling = {"percent": format(rule.ceiling_percent, "f"), "base_minor": exp_total["converted_minor"],
                       "ceiling_minor": _half_up(Fraction(exp_total["converted_minor"]) * Fraction(rule.ceiling_percent)
                                                 / 100), "home": home}
    missing = [i["key"] for i in checklist["items"] if i["status"] == "missing"]
    return {"period": period, "as_of": as_of.isoformat(), "home": home, "exports": rows, "exports_total": exp_total,
            "purchases": [_to_json(p) for p in linked], "unlinked": unlinked, "input_vat": input_vat,
            "checklist": checklist, "ceiling": ceiling, "missing": missing, "not_checked": list(_NOT_CHECKED),
            "supplier_names": _names(data_dir, linked), "issues": issues}


# ------------------------------------------------------------------ words and the sheet
def _fmt(minor: Optional[int], cur: Optional[str], lang: str, none_key: str = "vr_not_converted") -> str:
    from .labels import label
    if minor is None or cur is None:
        return label(none_key, lang)
    return "%s %s" % (money.format_minor(minor, cur, lang), cur)


def _pack_text(by_lang: Optional[Dict[str, str]], lang: str) -> str:
    return (by_lang or {}).get(lang) or (by_lang or {}).get("en") or ""


def statements(result: dict, lang: str) -> Dict[str, Optional[str]]:
    """The sheet's own words in ``lang``: input VAT recorded, the ceiling (only if the pack has one), what the checklist
    says. Never a verdict."""
    from .labels import label
    iv, home = result["input_vat"], result["home"]
    if iv["total_minor"] is not None:
        shown = _fmt(iv["total_minor"], iv["home"], lang)
    elif iv["by_currency"]:
        shown = ", ".join(_fmt(m, c, lang) for c, m in sorted(iv["by_currency"].items()))
    else:
        shown = label("vr_not_converted", lang)
    out: Dict[str, Optional[str]] = {"input_vat": "%s: %s" % (label("vr_input_vat", lang), shown), "ceiling": None}
    c = result["ceiling"]
    if c is not None:
        out["ceiling"] = "%s: %s" % (label("vr_ceiling", lang), _fmt(c["ceiling_minor"], c["home"], lang))
    cl = result["checklist"]
    if cl["status"] == "rule":
        out["checklist"] = None
    else:
        key = {"nothing_recorded": "vr_nothing_recorded", "no_pack": "vr_no_pack", "generic": "vr_generic"}[cl["status"]]
        out["checklist"] = label(key, lang).format(cc=cl["cc"] or "")
    return out


def sheet(result: dict, langs) -> "sheets.Sheet":
    """The data sheet ``workings/vat-refund-<period>``: strings only, read back by ``sheets.write``."""
    from .labels import label
    lang = list(langs)[0]
    say = statements(result, lang)
    home = result["home"]
    ex_rows = [{"shipment": r["shipment"], "invoice": r["invoice"], "date": r["date"], "currency": r["currency"],
                "amount": _fmt(r["total_minor"], r["currency"], lang),
                "home_amount": _fmt(r["converted_minor"], home, lang), "rate": r["rate"],
                "closing_day": r["closing_day"]} for r in result["exports"]]
    names = result.get("supplier_names", {})
    pu_rows = [{"id": str(p["id"]),
                "supplier": "%s (%s)" % (names[p["supplier"]], p["supplier"]) if p["supplier"] in names else p["supplier"], "number": p["number"], "date": p["date"],
                "net": _fmt(p["net_minor"], p["currency"], lang), "vat_rate": p["vat_rate"],
                "vat": _fmt(p["vat_minor"], p["currency"], lang), "shipment": p["shipment"]}
               for p in result["purchases"]]
    cols = lambda keys: [sheets.Column(k, "vr_c_" + k) for k in keys]  # noqa: E731
    cl = result["checklist"]
    tables = [sheets.Table("exports", "vr_exports", cols(("shipment", "invoice", "date", "currency", "amount", "home_amount",
                                                          "rate", "closing_day")), ex_rows),
              sheets.Table("purchases", "vr_purchases", cols(("id", "supplier", "number", "date", "net", "vat_rate", "vat",
                                                              "shipment")), pu_rows)]
    if cl["status"] == "rule":
        tables.append(sheets.Table("checklist", "vr_checklist", cols(("key", "item", "status")),
                                   [{"key": i["key"], "item": _pack_text(i["text"], lang),
                                     "status": label("vr_s_" + i["status"], lang)} for i in cl["items"]]))
    fields = [sheets.Field("period", "vr_period", result["period"]), sheets.Field("as_of", "cmp_as_of", result["as_of"]),
              sheets.Field("exports_total", "vr_exports_total",
                           _fmt(result["exports_total"]["converted_minor"], home, lang)),
              sheets.Field("input_vat", "vr_input_vat", say["input_vat"].split(": ", 1)[1])]
    if say["ceiling"]:
        fields.append(sheets.Field("ceiling", "vr_ceiling", say["ceiling"].split(": ", 1)[1]))
        c = result["ceiling"]
        orig = ", ".join(_fmt(m, cur, lang) for cur, m in sorted(result["exports_total"]["by_currency"].items()))
        if c["base_minor"] is None:
            basis = label("vr_ceiling_no_base", lang)
        else:
            basis = label("vr_ceiling_basis", lang).format(
                percent=c["percent"], orig=orig, base=_fmt(c["base_minor"], c["home"], lang),
                rates=", ".join(result["exports_total"]["rates"]) or "1", ceiling=_fmt(c["ceiling_minor"], c["home"], lang))
        fields.append(sheets.Field("ceiling_basis", "vr_ceiling_basis_name", basis))
    if say["checklist"]:
        fields.append(sheets.Field("checklist_note", "vr_checklist", say["checklist"]))
    notes = []
    if cl["status"] == "rule":
        notes += [t for t in (cl["period_text"], _pack_text(cl["conversion_text"], lang)) if t]
    notes.append("%s %s" % (label("vr_not_checked", lang), "; ".join(label(k, lang) for k in result["not_checked"])))
    notes.append(label("vr_files_nothing", lang))
    notes += [i.message for i in result["issues"]]
    return sheets.Sheet(kind="vat_refund", title="vr_title", langs=list(langs), issue_date=result["as_of"], number=None,
                        banner=None, fields=fields, tables=tables, notes=notes)
