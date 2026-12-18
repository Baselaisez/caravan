"""Correspondence drafts with engine-checked figures (Task 22).

Claude writes a letter to a buyer, a supplier or a forwarder in any language. The engine does the two things a language
model must not do alone:

* ``facts`` builds the **fact block**: every figure the letter may carry (amounts, dates, quantities, document numbers)
  as a *shown form*, the exact way the draft has to write it in that language;
* ``check`` reads the finished draft and refuses every figure that is not one of those shown forms (``E_DRAFT_FIGURE``)
  and every name or price the reader must not see (``E_DRAFT_LEAK``).

Money is whole minor units; the shown forms come from ``data/draft_formats.json`` (en, tr and ru), from the origin pack's
``number_format`` for a language the pack lists, or plain (``19488.00 USD``, ISO dates) for any other ``[a-z]{2,3}`` code.
Caravan never sends a draft: the first line of every draft is ``DRAFT — NOT SENT``."""
from __future__ import annotations

import dataclasses
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import contacts as contacts_mod
from . import docmodel, freight, history, io_utf8, lc, money, origin_rules, pricing, receivables, seller, sourcing
from . import statuslog, textfold, transport, vatrefund
from . import shipment as shipment_mod
from .issues import Issue

KINDS = ("offer_cover", "proforma_cover", "payment_reminder", "shipment_advice", "document_dispatch",
         "supplier_follow_up", "lc_amendment")
AUDIENCES = ("buyer", "supplier", "forwarder")
_AUDIENCE = {"offer_cover": "buyer", "proforma_cover": "buyer", "payment_reminder": "buyer", "shipment_advice": "buyer",
             "document_dispatch": "buyer", "supplier_follow_up": "supplier", "lc_amendment": "buyer"}
MARK = "DRAFT — NOT SENT"
_DATA = Path(__file__).parent / "data" / "draft_formats.json"
_LANG = re.compile(r"[a-z]{2,3}", re.ASCII)
_EXTRA_KEY = re.compile(r"[a-z][a-z0-9_]{0,30}", re.ASCII)
_EXTRA_MAX = 200
_REFERENCE = re.compile(r"(?=.*[A-Za-z])[\w./-]{1,40}")
_CONTROL_KEYS = ("audience", "supplier")  # steer the block; they are not facts
_FACT_KINDS = ("amount", "date", "number", "text", "code")


class DraftError(Exception):
    """A fact block cannot be built or read; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> DraftError:
    return DraftError("E_DRAFT_INVALID", message)


@dataclass
class Fact:
    key: str
    kind: str  # "amount" | "date" | "number" | "text" | "code"
    value: str  # the exact value: "<minor> <CUR>", an ISO date, a decimal, the text
    shown: str  # the one way the draft writes it


@dataclass
class Secrets:
    names: List[str]
    amounts: List[Tuple[int, str]]  # minor units, currency
    decimals: List[str] = field(default_factory=list)  # stored decimal texts that are not exact to the minor unit
    warnings: List[Issue] = field(default_factory=list)  # what could not be kept out, said aloud
    percents: List[str] = field(default_factory=list)  # margins ("26.09"), a leak when written next to a percent sign
    shown_percents: List[str] = field(default_factory=list)  # the sale documents' payment-terms percents ("30"): never a margin


# ------------------------------------------------------------------ formats
_FORMATS: Optional[dict] = None


def _formats() -> dict:
    global _FORMATS
    if _FORMATS is None:
        _FORMATS = io_utf8.read_json(_DATA)
    return _FORMATS


def _check_lang(lang) -> str:
    if not isinstance(lang, str) or not _LANG.fullmatch(lang):
        raise _invalid("the language %r must be a code of two or three lower-case letters, such as en, tr, ru or sw"
                       % (lang,))
    return lang


def _style(lang: str, pack) -> dict:
    """``{"group", "decimal", "indian"?}`` for a language: the fixed table, else the origin pack's number format when the
    pack lists the language, else plain."""
    fixed = _formats()["languages"].get(lang)
    if fixed is not None:
        return fixed
    fmt = getattr(pack, "number_format", None)
    if fmt and lang in (getattr(pack, "languages", None) or []):
        found = _formats()["pack_formats"].get(fmt)
        if found is not None:
            return found
    return _formats()["plain"]


def _grouped(digits: str, group: str, indian: bool) -> str:
    if not group or len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    size = 2 if indian else 3
    parts = []
    while len(head) > size:
        parts.insert(0, head[-size:])
        head = head[:-size]
    if head:
        parts.insert(0, head)
    return group.join(parts + [tail])


def _write(value: Decimal, places: int, style: dict) -> str:
    q = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    sign = "-" if q < 0 else ""
    text = format(abs(q), "f")
    whole, _, frac = text.partition(".")
    out = _grouped(whole, style["group"], bool(style.get("indian"))) + ((style["decimal"] + frac) if places else "")
    return sign + out


def fmt_amount(minor: int, currency: str, lang: str, pack=None) -> str:
    """``19 488,00 USD``: the amount in the language's way, then the currency code (never a symbol)."""
    exp = money.exponent(currency)
    return "%s %s" % (_write(Decimal(minor).scaleb(-exp), exp, _style(lang, pack)), currency)


def fmt_number(value, lang: str, pack=None) -> str:
    """A quantity or a count in the language's way, with as many decimals as the value has."""
    d = Decimal(value)
    places = max(0, -d.normalize().as_tuple().exponent)
    return _write(d, places, _style(lang, pack))


def fmt_date(d: date, lang: str) -> str:
    """``17 Dec 2026`` (en), ``17.12.2026`` (tr, ru), ``2026-12-17`` for any other language."""
    fixed = _formats()["languages"].get(lang)
    spec = fixed if fixed is not None else _formats()["plain"]
    months = spec.get("months") or []
    return (spec["date"].replace("{yyyy}", "%04d" % d.year).replace("{mm}", "%02d" % d.month)
            .replace("{dd}", "%02d" % d.day).replace("{mon}", months[d.month - 1] if months else "")
            .replace("{d}", str(d.day)))


# ------------------------------------------------------------------ the leak forms (C19: the one place they live)
def leak_forms(minor: int, currency: str) -> List[str]:
    """Every way an amount may be written in a draft: the plain forms and the grouped ones of en, tr and ru, with a decimal
    point or a comma, the apostrophe-grouped one with a point ("1'460.00"), the short fraction ("571.2") and the minor-unit integer ("57120", from four digits). A whole amount
    needs its fraction ("300.00", never "300"), or "300" would match any quantity. Part A's matcher
    (``tests/test_golden_sourcing_chain.price_pattern``) finds the same figures; Task 34 imports this."""
    try:
        exp = money.exponent(currency)
    except money.UnknownCurrency:
        exp = 2
    whole, frac = divmod(abs(int(minor)), 10 ** exp)
    w = str(whole)
    fracs: List[str] = []
    if exp:
        full = str(frac).zfill(exp)
        fracs = [full] + ([full.rstrip("0")] if full.rstrip("0") and full.rstrip("0") != full else [])
        if not frac:
            fracs.append("0")
    forms: List[str] = []

    def add(text: str) -> None:
        if text not in forms:
            forms.append(text)

    # (group, decimal) pairs: plain, en, tr, ru (space group, either decimal), and the apostrophe group of the
    # apostrophe_dot pack format ("1'460.00", straight or typographic)
    styles = [("", "."), ("", ","), (",", "."), (".", ","), (" ", ","), (" ", "."), ("'", "."), ("’", ".")]
    for group, dec in styles:
        shown = _grouped(w, group, False)
        if group and shown == w:
            continue
        if exp:
            for f in fracs:
                add(shown + dec + f)
        elif len(w) >= 4:
            add(shown)
    if len(str(abs(int(minor)))) >= 4:
        add(str(abs(int(minor))))
    return forms


# ------------------------------------------------------------------ the fact block
class _Facts:
    def __init__(self, lang: str, pack):
        self.lang, self.pack = lang, pack
        self.items: List[Fact] = []
        self._keys: set = set()

    def _add(self, key: str, kind: str, value: str, shown: str) -> None:
        if key in self._keys:
            if any(f.key == key and f.shown != shown for f in self.items):
                raise _invalid("the fact %r appears twice with different values" % key)
            return
        self._keys.add(key)
        self.items.append(Fact(key, kind, value, shown))

    def amount(self, key: str, minor: int, cur: str) -> None:
        self._add(key, "amount", "%d %s" % (minor, cur), fmt_amount(minor, cur, self.lang, self.pack))

    def date(self, key: str, d: date) -> None:
        self._add(key, "date", d.isoformat(), fmt_date(d, self.lang))

    def number(self, key: str, value) -> None:
        d = Decimal(value)
        self._add(key, "number", format(d.normalize(), "f"), fmt_number(d, self.lang, self.pack))

    def text(self, key: str, value) -> None:
        text = " ".join(str(value).split()) if value is not None else ""
        if text:
            self._add(key, "text", text, text)

    def code(self, key: str, value: str) -> None:
        self._add(key, "code", value, value)


def _shipment_docs(s: shipment_mod.Shipment) -> Tuple[List[Tuple[Path, docmodel.DocInput]], List[Issue]]:
    found, issues = [], []
    for path in s.linked_docs:
        try:
            found.append((Path(path), docmodel.load_doc_input(Path(path))))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            issues.append(Issue("W_DOCUMENT_UNREADABLE", "warning", 'the linked document "%s" cannot be read, so it gives no '
                                "facts: %s" % (Path(path).name, exc)))
    return found, issues


def _need_doc(s, kinds: Iterable[str], what: str) -> docmodel.DocInput:
    docs, _ = _shipment_docs(s)
    for kind in kinds:
        for _, doc in docs:
            if doc.kind == kind:
                return doc
    raise DraftError("E_DRAFT_NO_SOURCE", "shipment %s has no linked %s, so there is nothing to state (link one first)"
                     % (s.id, what))


def _minor_or_none(value, cur: str) -> Optional[int]:
    try:
        return money.to_minor(value, cur)
    except (ValueError, money.UnknownCurrency, ArithmeticError):
        return None


def _doc_facts(b: _Facts, doc: docmodel.DocInput, prices: bool) -> None:
    cur = doc.currency
    b.text("document_id", doc.doc_id)
    try:
        issued = date.fromisoformat(doc.issue_date)
    except (TypeError, ValueError):
        issued = None
    if issued is not None:
        b.date("issue_date", issued)
        if doc.validity_days:
            b.number("validity_days", doc.validity_days)
            b.date("valid_until", issued + timedelta(days=doc.validity_days))
    b.text("terms", "%s %s" % (doc.incoterm, doc.named_place))
    b.text("payment_terms", doc.payment_terms)
    b.text("lead_time", doc.lead_time)
    b.code("currency", cur)
    totals = docmodel.compute_totals(doc)
    for ln, line_total in zip(doc.lines, totals.line_minor):
        _line_facts(b, ln.no, ln.sku, ln.description, ln.qty, ln.unit)
        if prices:
            unit = _minor_or_none(ln.unit_price, cur)
            if unit is not None:
                b.amount("line%d_unit_price" % ln.no, unit, cur)
            b.amount("line%d_total" % ln.no, line_total, cur)
    if prices:
        b.amount("goods_total", totals.goods_minor, cur)
        if doc.freight is not None:
            b.amount("freight", totals.freight_minor, cur)
        if doc.insurance is not None:
            b.amount("insurance", totals.insurance_minor, cur)
        b.amount("total", totals.total_minor, cur)


def _line_facts(b: _Facts, no: int, sku, description, qty, unit) -> None:
    b.text("line%d_sku" % no, sku)
    b.text("line%d_description" % no, description)
    b.number("line%d_qty" % no, qty)
    b.text("line%d_unit" % no, unit)


def _cargo_facts(b: _Facts, s: shipment_mod.Shipment, lines) -> None:
    for ln in lines:
        _line_facts(b, ln.no, ln.sku, ln.description, ln.qty, ln.unit)
    boxes = [ln.boxes for ln in lines if ln.boxes is not None]
    if boxes and len(boxes) == len(lines):
        b.number("boxes_total", sum(boxes))
    for key, attr in (("gross_kg_total", "gross_kg"), ("net_kg_total", "net_kg")):
        vals = [getattr(ln, attr) for ln in lines]
        if vals and all(v is not None for v in vals):
            b.number(key, sum(vals, Decimal(0)))


def _common(b: _Facts, s: shipment_mod.Shipment, as_of: date, buyer: bool) -> None:
    b.text("shipment", s.id)
    b.date("draft_date", as_of)
    if buyer and s.buyer is not None:
        b.text("buyer", s.buyer.name)


def _build_offer(b, data_dir, s, as_of, kind, warnings, extra):
    if kind == "proforma_cover":
        doc = _need_doc(s, ("proforma",), "proforma")
    else:
        doc = _need_doc(s, ("quotation", "proforma"), "quotation or proforma")
    _common(b, s, as_of, True)
    _doc_facts(b, doc, prices=True)


def _build_reminder(b, data_dir, s, as_of, kind, warnings, extra):
    _common(b, s, as_of, True)
    home, unreadable = receivables.home_currency_issues(data_dir)
    warnings.extend(unreadable)
    table = receivables.pick_table(data_dir, s, as_of, home)
    result = receivables.status(data_dir, s, as_of, table, home)
    errors = [i for i in result["issues"] if i.severity == "error"]
    if errors:
        raise DraftError(errors[0].code, "; ".join(i.message for i in errors))
    invoices, _ = receivables.invoices(s)
    for inv in invoices:
        b.code("currency:" + inv.currency, inv.currency)
        b.text("invoice_number:%s" % inv.number, inv.number)
        b.date("invoice_date:%s" % inv.number, date.fromisoformat(inv.date))
        b.amount("invoice_total:%s" % inv.number, inv.total_minor, inv.currency)
    open_by: Dict[str, int] = {}
    for r in result["parts"]:
        tag = "%s:%d" % (r["invoice"], r["part"])
        b.amount("part_amount:" + tag, r["amount_minor"], r["currency"])
        if r["received_minor"]:
            b.amount("received:" + tag, r["received_minor"], r["currency"])
        if r["open_minor"] <= 0:
            continue
        open_by[r["currency"]] = open_by.get(r["currency"], 0) + r["open_minor"]
        b.amount("open:" + tag, r["open_minor"], r["currency"])
        if r["due_date"] is not None:
            b.date("due_date:" + tag, date.fromisoformat(r["due_date"]))
            if r["days_late"]:
                b.number("days_late:" + tag, r["days_late"])
        else:
            warnings.append(Issue("W_DUE_UNKNOWN", "warning", "the due date of part %d of invoice %s is not known yet (%s), "
                                  "so the draft cannot state it" % (r["part"], r["invoice"], r["due_missing"] or "?")))
    for cur, minor in sorted(open_by.items()):
        b.amount("open_total:" + cur, minor, cur)
    if not open_by:
        warnings.append(Issue("W_NOTHING_OPEN", "warning", "nothing is open on shipment %s as of %s, so there is no payment "
                              "to remind of" % (s.id, as_of.isoformat())))


def _live(entries: List[statuslog.Entry]) -> List[statuslog.Entry]:
    gone = {e.cancels for e in entries if e.event == "cancel"}
    return [e for e in entries if e.event != "cancel" and e.id not in gone]


def _build_advice(b, data_dir, s, as_of, kind, warnings, extra):
    _common(b, s, as_of, True)
    b.text("terms", "%s %s" % (s.rule, s.named_place))
    b.date("shipment_date", date.fromisoformat(s.shipment_date))
    if s.promised_date:
        b.date("promised_date", date.fromisoformat(s.promised_date))
    entries = _live(statuslog.load(data_dir, s.id))
    shipped = receivables.shipped_on(statuslog.load(data_dir, s.id))
    if shipped is not None:
        b.date("shipped_on", shipped)
    if entries:
        last = max(entries, key=lambda e: (e.on, e.id))
        b.text("latest_event", last.event)
        b.date("latest_event_date", date.fromisoformat(last.on))
    for e in entries:
        if e.ref is None:
            continue
        if _REFERENCE.fullmatch(e.ref):
            b.text("reference:%d" % e.id, e.ref)
        else:
            warnings.append(Issue("W_REFERENCE_SKIPPED", "warning", "the reference of log entry %d is not a plain reference "
                                  "number (letters, digits, - . / _ and no spaces), so it gives no fact" % e.id))
    refs, issues = transport.document_references(s)
    warnings.extend(issues)
    for i, ref in enumerate(refs, 1):
        b.text("document_ref:%d" % i, ref)
    _cargo_facts(b, s, s.lines)


def _build_dispatch(b, data_dir, s, as_of, kind, warnings, extra):
    _common(b, s, as_of, True)
    b.text("terms", "%s %s" % (s.rule, s.named_place))
    docs, issues = _shipment_docs(s)
    warnings.extend(issues)
    if not docs:
        raise DraftError("E_DRAFT_NO_SOURCE", "shipment %s has no linked document to dispatch (link one first)" % s.id)
    for i, (_, doc) in enumerate(docs, 1):
        b.text("document:%d:number" % i, doc.doc_id)
        b.text("document:%d:kind" % i, doc.kind.replace("_", " "))
        if doc.legal_invoice is not None:
            li = doc.legal_invoice
            b.text("invoice_number:%s" % li.number, li.number)
            b.date("invoice_date:%s" % li.number, date.fromisoformat(li.date))
            b.amount("invoice_total:%s" % li.number, li.total_minor, li.currency)
    docs_date = receivables.documents_date(data_dir, s.id)
    if docs_date:
        b.date("documents_date", date.fromisoformat(docs_date))


def _build_follow_up(b, data_dir, s, as_of, kind, warnings, extra):
    _common(b, s, as_of, False)
    lines = list(s.lines)
    chosen = extra.get("supplier")
    if chosen is not None:
        award = shipment_mod.load_award(data_dir, s.id)
        if award is None:
            raise DraftError("E_DRAFT_NO_SOURCE", "shipment %s has no supplier award yet, so --extra supplier=%s cannot pick "
                             "its lines" % (s.id, chosen))
        mine = {int(no) for no, rec in award["lines"].items() if rec["supplier"] == chosen}
        lines = [ln for ln in lines if ln.no in mine]
        if not lines:
            warnings.append(Issue("W_NO_LINES", "warning", "supplier %s was awarded no line of shipment %s" % (chosen, s.id)))
    b.date("shipment_date", date.fromisoformat(s.shipment_date))
    _cargo_facts(b, s, lines)


def _build_lc_amendment(b, data_dir, s, as_of, kind, warnings, extra):
    """The terms of the saved LC record and the findings of its last check: what the buyer asks the issuing bank to amend.
    Both come from the shipment's own ``lc/`` folder; no figure comes from anywhere else."""
    try:
        record = lc.load_record(data_dir, s.id)
        last = lc.load_last(data_dir, s.id)
    except lc.LcError as exc:
        raise DraftError(exc.code if exc.code.startswith("E_DRAFT") else "E_DRAFT_NO_SOURCE", str(exc))
    if record is None:
        raise DraftError("E_DRAFT_NO_SOURCE", "shipment %s has no LC record, so there is nothing to amend (save one with lc record)"
                         % s.id)
    _common(b, s, as_of, True)
    amount = lc.amount_minor(record)
    if amount is not None:
        b.amount("lc_amount", amount, record["currency"])
    if record["currency"] is not None:
        b.code("lc_currency", record["currency"])
    b.text("lc_applicant", record["applicant"])
    b.text("lc_beneficiary", record["beneficiary"])
    for key in ("expiry_date", "latest_shipment"):
        if record[key] is not None:
            b.date("lc_" + key, date.fromisoformat(record[key]))
    for key in ("presentation_days", "insurance_percent", "tolerance_percent"):
        if record[key] is not None:
            b.number("lc_" + key, record[key])
    for key in ("partial_shipments", "transhipment"):
        if record[key] is not None:
            b.text("lc_" + key, "allowed" if record[key] else "not allowed")
    if record["incoterm"] is not None:
        b.code("lc_incoterm", record["incoterm"])
    if last is None:
        warnings.append(Issue("W_LC_NOT_CHECKED", "warning", "no pre-check of shipment %s has been run (lc check), so the draft "
                              "states the LC's terms but no discrepancy" % s.id))
        return
    b.date("lc_check_as_of", date.fromisoformat(last["as_of"]))
    found = [f for f in last["findings"] if f["result"] == "discrepancy"]
    b.number("lc_discrepancies", last["discrepancies"])
    seen = set()
    for f in found:
        if f["root"] in seen:  # one root cause, one line (C13)
            continue
        seen.add(f["root"])
        n = len(seen)
        b.text("lc_discrepancy:%d:check" % n, f["check"].replace("_", " "))
        b.text("lc_discrepancy:%d:cite" % n, f["cite"])
    if last["not_run"]:
        warnings.append(Issue("W_LC_CHECKS_NOT_RUN", "warning", "the last check did not run: %s" % ", ".join(last["not_run"])))


_BUILDERS = {"offer_cover": _build_offer, "proforma_cover": _build_offer, "payment_reminder": _build_reminder,
             "shipment_advice": _build_advice, "document_dispatch": _build_dispatch, "supplier_follow_up": _build_follow_up,
             "lc_amendment": _build_lc_amendment}


def _clean_extra(extra) -> Dict[str, str]:
    if extra is None:
        return {}
    if not isinstance(extra, dict):
        raise _invalid("extra must be key=value pairs")
    out: Dict[str, str] = {}
    for key, value in extra.items():
        if not isinstance(key, str) or not _EXTRA_KEY.fullmatch(key):
            raise _invalid("extra key %r must be lower-case letters, digits and _, starting with a letter" % (key,))
        if (not isinstance(value, str) or not value.strip() or len(value) > _EXTRA_MAX or "\n" in value
                or any(unicodedata.category(c) == "Cc" for c in value)):
            raise _invalid("extra %s must be one line of text, 1 to %d characters" % (key, _EXTRA_MAX))
        out[key] = " ".join(value.split())
    return out


def _secret_numbers(secret: Secrets) -> set:
    nums = set()
    for minor, cur in secret.amounts:
        nums.update([str(abs(minor) // 10 ** _exp(cur)), str(abs(minor))])
    for dec in secret.decimals:
        whole, _, frac = dec.partition(".")
        nums.update([whole, frac.rstrip("0")] if frac.rstrip("0") else [whole])
    return nums


def _drop_amount_references(b: "_Facts", secret: Secrets, warnings: List[Issue]) -> None:
    """A status-log reference is a document number, not a place for a figure: a reference that holds a decimal amount, or a
    number equal to the whole part (or minor-unit form) of a confidential amount, gives no fact (and a warning). Skipping,
    not refusing, because the user's log is not the draft; the draft just cannot quote that reference."""
    nums = _secret_numbers(secret)
    for f in list(b.items):
        if not f.key.startswith("reference:"):
            continue
        if re.search(r"[0-9][.,][0-9]", f.shown) or any(tok in nums for tok in re.findall(r"[0-9]+", f.shown)):
            b.items.remove(f)
            b._keys.discard(f.key)
            warnings.append(Issue("W_REFERENCE_SKIPPED", "warning", "the log reference \"%s\" holds a decimal amount or a number "
                                  "equal to a confidential amount, so it gives no fact" % f.shown))


def facts_path(data_dir, sid: str, kind: str, as_of: date, lang: str) -> Path:
    return shipment_mod.folder(data_dir, sid) / "drafts" / ("%s-%s-%s.facts.json" % (kind, as_of.isoformat(), lang))


def facts(data_dir, s: shipment_mod.Shipment, kind: str, lang: str, as_of: date,
          extra: Optional[Dict[str, str]] = None, write: bool = True) -> dict:
    """The fact block of a draft: ``{"kind", "lang", "audience", "facts": [Fact as dict ...], "as_of", "shipment",
    "warnings"}``, written to ``<shipment>/drafts/<kind>-<as_of>-<lang>.facts.json``. ``extra`` (``key=value`` pairs the user
    gives) becomes text facts ``extra:<key>``; ``audience`` (``forwarder``, for a supplier follow-up) and ``supplier`` (a
    contact id, to keep the lines it was awarded) steer the block instead. An extra holding a figure must write it as an exact
    shown form of the block, or be named ``own_<key>``: the user's own text, which ``check`` reports as not checked by Caravan."""
    if kind not in KINDS:
        raise _invalid("the draft kind %r must be one of %s" % (kind, ", ".join(KINDS)))
    _check_lang(lang)
    options = _clean_extra(extra)
    audience = _AUDIENCE[kind]
    if "audience" in options:
        if kind != "supplier_follow_up" or options["audience"] not in ("supplier", "forwarder"):
            raise _invalid("--extra audience=forwarder is only for a supplier_follow_up (supplier or forwarder)")
        audience = options["audience"]
    pack = seller.origin_pack(data_dir)
    b = _Facts(lang, pack)
    warnings: List[Issue] = []
    _BUILDERS[kind](b, data_dir, s, as_of, kind, warnings, options)
    secret = secrets(data_dir, s, audience)
    warnings.extend(secret.warnings)
    _drop_amount_references(b, secret, warnings)
    seen = [f.shown for f in b.items if not f.key.startswith("extra:")]
    for key, value in options.items():
        if key in _CONTROL_KEYS:
            continue
        found = _leaks(_norm(value), secret, seen)
        if found:
            raise DraftError("E_DRAFT_LEAK", 'extra %s holds "%s", which this %s-facing draft must not carry%s'
                             % (key, found[0][0], audience, ("; " + found[0][3]) if found[0][3] else ""))
        if not key.startswith("own_"):
            known = [dataclasses.asdict(f) for f in b.items if not f.key.startswith("extra:")]
            bad = [i for i in check(MARK + "\n" + value, {"facts": known}, Secrets([], [])) if i.code == "E_DRAFT_FIGURE"]
            if bad:
                raise DraftError("E_DRAFT_FIGURE", "extra %s: %s Write a figure only as a shown form of this block, or name "
                                 "the extra own_%s for text of your own that Caravan does not check" % (key, bad[0].message, key))
        b.text("extra:" + key, value)
    block = {"kind": kind, "lang": lang, "audience": audience, "as_of": as_of.isoformat(), "shipment": s.id,
             "extra": options, "facts": [dataclasses.asdict(f) for f in b.items],
             "warnings": [dataclasses.asdict(w) for w in warnings]}
    if not write:
        return block
    with shipment_mod.locked(data_dir, s.id):
        path = facts_path(data_dir, s.id, kind, as_of, lang)
        path.parent.mkdir(parents=True, exist_ok=True)
        io_utf8.atomic_write_json(path, block)
    return block


def rebuild(data_dir, s: shipment_mod.Shipment, block) -> dict:
    """The fact block built again from today's data and the block's own kind, language, date and extras. A block read from
    disk is trusted only if it equals this (same shipment, reader and facts): a changed, stale or foreign file is
    ``E_DRAFT_FACTS``, so a file edited by hand can never widen what ``check`` allows."""
    try:
        fresh = facts(data_dir, s, block["kind"], block["lang"], date.fromisoformat(block["as_of"]),
                      block.get("extra") or {}, write=False)
        same = (block["shipment"] == s.id and block["audience"] == fresh["audience"] and block["facts"] == fresh["facts"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DraftError("E_DRAFT_FACTS", "the fact block cannot be read: %r is missing or wrong" % (exc.args[:1],))
    if not same:
        raise DraftError("E_DRAFT_FACTS", "the fact block is not the one the engine builds for shipment %s now (it was changed "
                         "by hand, belongs to another shipment, or the data moved on); build it again with draft facts" % s.id)
    return fresh


# ------------------------------------------------------------------ the secrets of an audience
def _sale_figures(s: shipment_mod.Shipment) -> Tuple[set, set, List[str]]:
    """(every figure a sale document states, the sale prices only, the buyers' names) from the linked documents."""
    everything: set = set()
    prices: set = set()
    names: List[str] = []
    docs, unreadable = _shipment_docs(s)
    if unreadable:
        raise DraftError("E_DRAFT_INVALID", "%s; the check cannot know the buyer or the sale prices without it, so fix or "
                         "unlink the document first" % unreadable[0].message)
    for _, doc in docs:
        if doc.buyer is not None and doc.buyer.name not in names:
            names.append(doc.buyer.name)
        if doc.kind not in docmodel.PRICED_KINDS:
            continue
        cur = doc.currency
        totals = docmodel.compute_totals(doc)
        for ln, line_total in zip(doc.lines, totals.line_minor):
            unit = _minor_or_none(ln.unit_price, cur)
            for amount in (unit, line_total):
                if amount is not None:
                    prices.add((amount, cur))
        prices.update([(totals.goods_minor, cur), (totals.total_minor, cur)])
        everything.update(prices)
        everything.update([(totals.freight_minor, cur), (totals.insurance_minor, cur)])
        if doc.legal_invoice is not None:
            li = doc.legal_invoice
            prices.update([(li.total_minor, li.currency)] + [(m, li.currency) for m in li.line_totals_minor])
            everything.update(prices)
    if s.buyer is not None and s.buyer.name not in names:
        names.append(s.buyer.name)
    return everything, prices, names


def _decimal_minor(value, cur: str) -> Optional[int]:
    try:
        return _minor_or_none(Decimal(str(value)), cur)
    except ArithmeticError:
        return None


def _cost_amounts(data_dir, s: shipment_mod.Shipment) -> Tuple[List[Tuple[int, str]], List[str]]:
    """What the shipment's own files hold of suppliers and forwarders: their prices, the award and landed figures, and the
    names of the contacts behind them."""
    amounts: List[Tuple[int, str]] = []
    ids: List[str] = []
    current, superseded = sourcing.current_replies(data_dir, s.id)
    for reply in current + superseded:
        ids.append(reply.supplier_id)
        for ln in reply.lines:
            if ln.unit_price is not None and ln.currency:
                m = _minor_or_none(ln.unit_price, ln.currency)
                if m is not None:
                    amounts.append((m, ln.currency))
        sums: Dict[str, int] = {}
        for ln in reply.lines:
            mine = next((x for x in s.lines if x.no == ln.line_no), None)
            if mine is not None and ln.unit_price is not None and ln.currency and ln.currency in money._currencies():
                per = ln.units_per_price_unit or Decimal(1)
                total = money.line_minor(mine.qty / per, ln.unit_price, ln.currency)
                amounts.append((total, ln.currency))
                sums[ln.currency] = sums.get(ln.currency, 0) + total
        amounts += [(v, c) for c, v in sums.items()]
    fcurrent, fsuperseded = freight.current_replies(data_dir, s.id)
    for fr in fcurrent + fsuperseded:
        ids.append(fr.forwarder_id)
        reply_total = 0
        for value in list(fr.items.values()) + [c.amount for c in fr.others]:
            if value is not None:
                m = _minor_or_none(value, fr.currency)
                if m is not None:
                    amounts.append((m, fr.currency))
                    reply_total += m
        amounts.append((reply_total, fr.currency))
    award = shipment_mod.load_award(data_dir, s.id)
    if award:
        cur = award.get("currency") or s.currency
        for rec in award["lines"].values():
            ids.append(rec["supplier"])
            amounts += [(rec[k], cur) for k in ("total_minor", "goods_minor", "haulage_minor")]
        for supplier, entry in (award.get("haulage") or {}).items():
            ids.append(supplier)
            amounts.append((entry["amount_minor"], entry["currency"]))
    fa = shipment_mod.load_freight_award(data_dir, s.id)
    if fa:
        ids.append(fa["forwarder"])
        for value in fa["costs"].values():
            if value is not None:
                m = _decimal_minor(value, s.currency)
                if m is not None:
                    amounts.append((m, s.currency))
        for entry in (fa.get("other_sources") or {}).values():
            amounts.append((entry["amount_minor"], entry["currency"]))
        if isinstance(fa.get("seller_total_minor"), int) and not isinstance(fa.get("seller_total_minor"), bool):
            amounts.append((fa["seller_total_minor"], s.currency))
    return amounts, ids


def _landed_amounts(data_dir, s: shipment_mod.Shipment, sale_total: Dict[str, int]) -> Tuple[List[Tuple[int, str]], List[str], List[Issue]]:
    """The goods and cost figures of ``landed-input.json`` and, when its currency is the sale currency, the margin: the sale
    total less the goods and the five cost items."""
    path = shipment_mod.folder(data_dir, s.id) / shipment_mod.LANDED_FILE
    if not path.is_file():
        return [], [], []
    exact: List[str] = []
    warns: List[Issue] = []
    try:
        data = io_utf8.read_json(path)
        cur = data["currency"]
        money.exponent(cur)
        found: List[Tuple[int, str]] = []
        cost = 0
        known = True
        for ln in data["lines"]:
            for key in ("exw_line_total", "exw_unit_price"):
                if ln.get(key) is None:
                    continue
                m = _decimal_minor(ln.get(key), cur)
                if m is not None:
                    found.append((m, cur))
                else:
                    exact.append(format(Decimal(str(ln[key])), "f"))
                    if key == "exw_line_total" and known:
                        known = False
                        warns.append(Issue("W_MARGIN_NOT_KNOWN", "warning", "a landed line total (%s) is not exact to the "
                                           "minor unit, so the margin cannot be worked out and kept out of a draft"
                                           % ln[key]))
            if ln.get("exw_line_total") is not None and _decimal_minor(ln["exw_line_total"], cur) is not None:
                cost += _decimal_minor(ln["exw_line_total"], cur)
            else:
                known = False
        costs = data["costs"]
        if not isinstance(costs, dict):
            raise TypeError("costs must be an object")
        for name, value in costs.items():
            if value is None:
                known = False
                warns.append(Issue("W_MARGIN_NOT_KNOWN", "warning", "landed cost %s is not known yet, so the margin cannot be "
                                   "worked out and kept out of a draft" % name))
                continue
            if isinstance(value, (float, bool)):
                raise TypeError("cost %s must be a decimal text, not %r" % (name, value))
            m = _decimal_minor(value, cur)
            if m is not None:
                found.append((m, cur))
                cost += m
            else:
                exact.append(format(Decimal(str(value)), "f"))
                known = False
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, money.UnknownCurrency) as exc:
        raise DraftError("E_DRAFT_INVALID", "%s of shipment %s cannot be read (%s), so its cost figures cannot be kept out of a "
                         "draft; fix or remove the file" % (shipment_mod.LANDED_FILE, s.id, repr(exc)))
    if known and cur in sale_total and sale_total[cur] - cost > 0:
        found.append((sale_total[cur] - cost, cur))
    return found, exact, warns


def _unreadable(what: str, s: shipment_mod.Shipment, why) -> DraftError:
    return DraftError("E_DRAFT_INVALID", "%s cannot be read (%s), so its figures cannot be kept out of a draft for shipment "
                      "%s; fix or remove it" % (what, why, s.id))


def _store_amounts(data_dir, s: shipment_mod.Shipment, docs) -> Tuple[List[Tuple[int, str]], List[str], List[str]]:
    """(amounts, names, margins) of the Plan 4B stores that hold this shipment's costs: the purchase invoices linked to it
    (supplier, net, VAT, net plus VAT, and their sums per currency, which are its share of the input VAT a refund claims),
    the BOM value of each of its SKUs, and the unit cost, line cost and margin of its documents in ``costs_<doc_id>.json``
    and ``history.jsonl``. A file that is there but cannot be read raises ``E_DRAFT_INVALID``: a cost silently dropped
    would pass a leak."""
    amounts: List[Tuple[int, str]] = []
    names: List[str] = []
    margins: List[str] = []
    # purchases.jsonl
    try:
        mine = [p for p in vatrefund.active(vatrefund.entries(data_dir)) if p.shipment == s.id]
    except (vatrefund.VatRefundError, OSError, UnicodeDecodeError) as exc:
        raise _unreadable(vatrefund.PURCHASES_FILE, s, exc)
    if mine:
        book = contacts_mod.load(data_dir)
        sums: Dict[str, List[int]] = {}
        for p in mine:
            contact = book.get(p.supplier)
            name = contact.name if contact is not None else p.supplier
            if len(textfold.fold(name).strip()) >= 3 and name not in names:  # a one- or two-letter text would match everywhere
                names.append(name)
            amounts += [(p.net_minor, p.currency), (p.vat_minor, p.currency), (p.net_minor + p.vat_minor, p.currency)]
            total = sums.setdefault(p.currency, [0, 0])
            total[0] += p.net_minor
            total[1] += p.vat_minor
        for cur, (net, vat) in sums.items():
            amounts += [(net, cur), (vat, cur), (net + vat, cur)]
    # boms/<sku>.json
    for sku in sorted({ln.sku for ln in s.lines if ln.sku}):
        try:
            saved = origin_rules.bom_path(data_dir, sku).is_file()
        except origin_rules.OriginError:
            continue  # a SKU no BOM file can be named after has no BOM
        if not saved:
            continue
        try:
            materials = origin_rules.load_bom(data_dir, sku)
        except origin_rules.OriginError as exc:
            raise _unreadable("the BOM of %s" % sku, s, exc)
        amounts += [(m.value_minor, m.currency) for m in materials]
    # workings/costs_<doc_id>.json and history.jsonl
    doc_ids = []
    for _, doc in docs:
        if doc.doc_id in doc_ids:
            continue
        doc_ids.append(doc.doc_id)
        path = history.costs_file(data_dir, doc.doc_id)
        if not path.is_file():
            continue
        try:
            data = io_utf8.read_json(path)
            cur = data["currency"]
            money.exponent(cur)
            costs = {}
            for sku, v in data["lines"].items():
                unit, line = v["cost_minor"], v.get("line_cost_minor")
                if not (history._whole(unit) and (line is None or history._whole(line))):
                    raise TypeError("the cost of %s is not a whole number of minor units" % sku)
                amounts.append((unit, cur))
                if line is not None:
                    amounts.append((line, cur))
                costs[sku] = {"unit": unit, "line": line, "qty": Fraction(str(v["qty"])) if line is not None else None}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError, money.UnknownCurrency) as exc:
            raise _unreadable(path.name, s, repr(exc))
        if doc.kind in docmodel.PRICED_KINDS and doc.currency == cur:
            for ln, line_total in zip(doc.lines, docmodel.compute_totals(doc).line_minor):
                c = costs.get(ln.sku or "line-%d" % ln.no)
                if c is not None and (c["line"] is None or c["qty"] > 0):
                    cost = history._line_cost(c, Fraction(str(ln.qty)))
                    amounts.append((cost, cur))
                    margin = pricing._margin(line_total, cost)
                    if margin is not None:
                        margins.append(margin)
    path = history.history_file(data_dir)
    try:
        rows, bad = history._read_rows_lines(path)
    except OSError as exc:
        raise _unreadable(path.name, s, repr(exc))
    if bad:
        where = ("line %d" % bad[0]) if len(bad) == 1 else ("lines %s" % ", ".join(str(n) for n in bad))
        raise DraftError("E_DRAFT_INVALID", "%s of %s %s not a row of the price history, so the costs and margins it may "
                         "hold cannot be kept out of a draft for shipment %s: fix or delete %s (do not delete the file, "
                         "it is your sales history)" % (where, path.name, "is" if len(bad) == 1 else "are", s.id,
                                                         "that line" if len(bad) == 1 else "those lines"))
    for row in history._active(rows):
        if row["doc_id"] not in doc_ids:
            continue
        amounts += [(row[k], row["currency"]) for k in ("cost_minor", "line_cost_minor") if row[k] is not None]
        margin = history._margin(row)
        if margin is not None:
            margins.append(margin)
    return amounts, names, margins


def secrets(data_dir, s: shipment_mod.Shipment, audience: str) -> Secrets:
    """What a draft for ``audience`` must not carry.

    * ``buyer``: the names of the suppliers and forwarders of this shipment, and their prices, the award and landed figures
      and the margin; and Plan 4B's stores: the purchase invoices linked to the shipment (supplier, net, VAT and their
      sums), the BOM values of its SKUs, and the unit and line costs and margins of its documents (``costs_<doc_id>.json``,
      ``history.jsonl``). A figure the sale documents themselves state (the freight and insurance lines of a CIP proforma, a
      goods total that is the cost) is not a secret: the buyer already sees it. So is a percent of their payment terms
      ("30 % advance"): ``shown_percents``, never read as the margin in any buyer draft.
    * ``supplier`` or ``forwarder``: the buyer's name and the sale prices."""
    if audience not in AUDIENCES:
        raise _invalid("the audience %r must be one of %s" % (audience, ", ".join(AUDIENCES)))
    everything, prices, buyers = _sale_figures(s)
    if audience != "buyer":
        return Secrets(names=buyers, amounts=sorted(prices))
    amounts, ids = _cost_amounts(data_dir, s)
    totals: Dict[str, int] = {}
    docs, _ = _shipment_docs(s)
    for _, doc in docs:
        if doc.kind in docmodel.OFFER_KINDS:
            totals.setdefault(doc.currency, docmodel.compute_totals(doc).total_minor)
    landed, decimals, notes = _landed_amounts(data_dir, s, totals)
    amounts += landed
    stored, stored_names, margins = _store_amounts(data_dir, s, docs)
    amounts += stored
    book = contacts_mod.load(data_dir)
    names: List[str] = []
    for cid in ids:
        contact = book.get(cid)
        if contact is not None and contact.name not in names:
            names.append(contact.name)
    names += [n for n in stored_names if n not in names]
    secret_amounts = sorted({a for a in amounts if a not in everything})
    terms = {str(v) for _, doc in docs for v, _, _ in _percents(_norm(doc.payment_terms or ""))}
    return Secrets(names=names, amounts=secret_amounts, decimals=sorted(set(decimals)), warnings=notes,
                   percents=sorted(set(margins)), shown_percents=sorted(terms))


# ------------------------------------------------------------------ the check
_SPACES = re.compile("[  -   　]")
_NUM = r"(?:\d{1,3}(?:[ '’]\d{3})+(?:[.,]\d+)?|\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)"
_BARE = r"(?<![0-9])" + _NUM + r"(?![0-9])"
_MONTH = r"(?i:jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?"
_DATE = re.compile(r"(?<![0-9A-Za-z])(?:\d{4}-\d{2}-\d{2}|\d{1,2} " + _MONTH + r" \d{4}|" + _MONTH
                   + r" \d{1,2},? \d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})(?![0-9])")
_SYMBOL_CODES = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "₺": "TRY", "₽": "RUB",
                 "₸": "KZT", "₴": "UAH", "₹": "INR"}
_CODES: Optional[str] = None


def _norm(text: str) -> str:
    """Every kind of space as a plain space."""
    return _SPACES.sub(" ", text)


def _codes() -> str:
    global _CODES
    if _CODES is None:
        _CODES = "|".join(sorted(money._currencies(), key=lambda c: (-len(c), c)))
    return _CODES


def _blank(text: str, spans: List[Tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        for i in range(a, b):
            chars[i] = " "
    return "".join(chars)


def _name_candidates(name: str) -> List[str]:
    folded = textfold.fold(name)
    words = folded.split()
    out = [folded] if folded else []
    if len(words) >= 3:
        out.append(" ".join(words[:2]))
    return out


def _exp(cur: str) -> int:
    try:
        return money.exponent(cur)
    except money.UnknownCurrency:
        return 2


def _tail_guard(form: str) -> str:
    """A form that starts with a group of exactly three digits may be the tail of a larger amount grouped the way a draft
    writes one: a space with a decimal comma ("488,00" in "19 488,00") or an apostrophe with a decimal point ("488.00" in
    "19'488.00"); a whole form either way. It matches only where no such head (one to three digits and the separator)
    comes before it. Four digits before ("on 17 Dec 2026 488.00") or a style no language writes (a space with a decimal
    point, "Line 2 488.00") make no larger amount, so the form still leaks. "Line 2 488,00" stays ambiguous and passes."""
    if not re.match(r"[0-9]{3}(?![0-9])", form):
        return ""
    dec = re.search(r"([.,])[0-9]+$", form)
    seps = ([" "] if dec is None or dec.group(1) == "," else []) + (["'", "’"] if dec is None or dec.group(1) == "." else [])
    return "".join(r"(?<!(?<![0-9])[0-9]{%d}%s)" % (n, re.escape(s)) for s in seps for n in (1, 2, 3))


def _currency_words(cur: str) -> List[str]:
    """The words the currency data knows for ``cur`` in every language: the names amounts are written in words with
    ("US dollars", "Türk lirası", "рублей") and the everyday ones ("TL", "dollars", "руб.", "сум")."""
    entry = money._currencies().get(cur) or {}
    out: List[str] = []
    for words in list((entry.get("everyday") or {}).values()) + [w.get("major") for w in (entry.get("words") or {}).values()]:
        for w in [words] if isinstance(words, str) else (words or []):
            if w and w not in out:
                out.append(w)
    return out


def _word_alt(words: Iterable[str]) -> str:
    """An alternation of words in any letter case, longest first. A word of the data that ends in ``*`` is a stem: any
    letters may follow it ("lira*" is "liralık", "liraya"; "рубл*" is "рублях"), so its inflections need no list."""
    out = []
    for w in sorted(set(words), key=lambda w: (-len(w), w)):
        out.append("(?i:%s)" % (re.escape(w[:-1]) + r"[^\W\d_]*" if w.endswith("*") else re.escape(w)))
    return "|".join(out)


def _units(cur: str) -> str:
    """The code in any letter case, the symbols written for it ("US$", "$" for USD) and the currency's words."""
    marks = [s for s, c in _SYMBOL_CODES.items() if c == cur]
    if "$" in marks:
        marks.append("US$")
    marks += _currency_words(cur)
    return "(?:%s)" % "|".join(["(?i:%s)" % re.escape(cur), _word_alt(marks)])


def _amount_pattern(minor: int, cur: str) -> "re.Pattern":
    forms = sorted({_norm(f) for f in leak_forms(minor, cur)}, key=lambda f: (-len(f), f))
    decimal = [_tail_guard(f) + (re.escape(f) + "0*" if re.search(r"[.,][0-9]+$", f) and f != str(abs(minor)) else re.escape(f))
               for f in forms]
    code = _units(cur)
    whole = str(abs(int(minor)) // 10 ** _exp(cur))
    wholes = {whole}
    if len(whole) > 3:
        wholes.update(_grouped(whole, g, False) for g in (",", ".", " ", "'", "’"))
    plain = "|".join(_tail_guard(w) + re.escape(w) for w in sorted(wholes, key=lambda w: (-len(w), w)))
    edge = r"(?<![0-9])(?<![0-9][.,])(?:%s)(?![0-9])(?![.,][0-9])" % plain
    return re.compile(r"(?:(?<![^\W\d_])%s ?)?(?<![0-9])(?<![0-9][.,])(?:%s)(?![0-9])(?![.,][0-9])(?: ?%s(?![^\W\d_]))?"
                      r"|%s ?%s(?![^\W\d_])|(?<![^\W\d_])%s ?%s" % (code, "|".join(decimal), code, edge, code, code, edge))


_PERCENT: Optional["re.Pattern"] = None


def _percent_re() -> "re.Pattern":
    """A number written as a percent: next to the sign ("26.09 %", "%26,09") or to a percent word of the draft formats
    data ("26.09 percent", "yüzde 26,09", "26 процентов"). The number is group ``a`` (before the mark) or ``b`` (after)."""
    global _PERCENT
    if _PERCENT is None:
        signs = list(_formats()["percent_signs"])
        before, after = list(signs), list(signs)
        for spec in _formats()["percent_words"].values():
            before += spec.get("before", [])
            after += spec.get("after", [])
        num = r"(?<![0-9])(?<![0-9][.,])(?P<%s>[0-9]+(?:[.,][0-9]+)?)(?![0-9])(?![.,][0-9])"
        _PERCENT = re.compile(r"%s ?(?:%s)(?![^\W\d_])|(?<![^\W\d_])(?:%s) ?%s"
                              % (num % "a", _word_alt(after), _word_alt(before), num % "b"))
    return _PERCENT


def _percents(text: str) -> List[Tuple[Decimal, int, Tuple[int, int]]]:
    """``(value, decimals written, span)`` of every percent in the text."""
    out = []
    for m in _percent_re().finditer(text):
        num = (m.group("a") or m.group("b")).replace(",", ".")
        out.append((Decimal(num), len(num.partition(".")[2]), m.span()))
    return out


def _is_margin(value: Decimal, places: int, margin: Decimal) -> bool:
    """Whether a percent written with ``places`` decimals is the margin: exactly it from two places on ("26.09",
    "26.090"), the margin rounded half-up to those places below ("26.1", "26")."""
    if places >= 2:
        return value == margin
    return value == margin.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _decimal_pattern(text: str) -> "re.Pattern":
    """A stored decimal such as 11.8333333333 as it may be written: point or comma, trailing zeros allowed."""
    whole, _, frac = text.partition(".")
    frac = frac.rstrip("0")
    forms = [re.escape(whole + sep + frac) for sep in ".,"] if frac else [re.escape(whole)]
    return re.compile(r"(?<![0-9])(?<![0-9][.,])(?:%s)0*(?![0-9])(?![.,][0-9])" % "|".join(forms))


_Leak = Tuple[str, Optional[int], Optional[Tuple[int, int]], str]
_MARGIN_WHY = "it reads as the margin%s; leave it out or write it another way"


def _leaks(text: str, secret: Secrets, seen: Iterable[str] = ()) -> List[_Leak]:
    """``(what, line, span, why)`` for every secret name or price in the (space-normalised) text; ``span`` is ``None``
    for a name; ``why`` is the reason to give beyond "must never show" ("" for a name or an amount). ``seen`` are the shown
    forms of the facts the reader sees (never an extra): a percent one of them states is not the margin, even when its
    value is; nor is a percent of the sale documents' payment terms (``secret.shown_percents``), whatever the draft kind."""
    found: List[_Leak] = []
    lines = text.split("\n")
    flat = textfold.fold(text.replace("\n", " "))
    folded = [textfold.fold(ln) for ln in lines]
    for name in secret.names:
        for cand in _name_candidates(name):
            pattern = re.compile(r"(?<![^\W_])%s(?![^\W_])" % re.escape(cand))
            hit = next((i for i, ln in enumerate(folded, 1) if pattern.search(ln)), None)
            if hit is not None or pattern.search(flat):
                found.append((name, hit, None, ""))
                break
    for dec in secret.decimals:
        for m in _decimal_pattern(dec).finditer(text):
            found.append((m.group(0).strip(), text.count("\n", 0, m.start()) + 1, (m.start(), m.end()), ""))
    for minor, cur in secret.amounts:
        for m in _amount_pattern(minor, cur).finditer(text):
            found.append((m.group(0).strip(), text.count("\n", 0, m.start()) + 1, (m.start(), m.end()), ""))
    if secret.percents:
        margins = [abs(Decimal(p)) for p in secret.percents]
        shown = {v for t in seen for v, _, _ in _percents(_norm(t))} | {Decimal(p) for p in secret.shown_percents}
        for value, places, (a, b) in _percents(text):
            hits = [m for m in margins if _is_margin(value, places, m)]
            if value not in shown and hits:
                why = _MARGIN_WHY % ("" if any(value == m for m in hits) else ", rounded")
                found.append((text[a:b].strip(), text.count("\n", 0, a) + 1, (a, b), why))
    return found


def check(text: str, block: dict, secret: Secrets) -> List[Issue]:
    """The issues of a finished draft: ``E_DRAFT_MARK`` when the first line is not ``DRAFT — NOT SENT``;
    ``E_DRAFT_LEAK`` for any name or price of ``secret`` in any of its forms; ``E_DRAFT_FIGURE`` for every number, date,
    currency code or currency symbol that is not exactly the shown form of a fact in ``block``. A leak wins over a figure.
    Spaces of any kind count as one plain space."""
    issues: List[Issue] = []
    if text.startswith("﻿"):
        text = text[1:]
    work = _norm(text)
    first = work.split("\n", 1)[0]
    if first.strip() == MARK:
        work = " " * len(first) + work[len(first):]
    else:
        issues.append(Issue("E_DRAFT_MARK", "error", 'the first line of a draft must be "%s", so nobody takes it for a '
                            "letter that was sent" % MARK, 1))
    listed = [f if isinstance(f, dict) else dataclasses.asdict(f) for f in block.get("facts", [])]
    allowed = {_norm(f["shown"]) for f in listed if f["kind"] != "text"}
    masks = sorted({_norm(f["shown"]) for f in listed if f["kind"] == "text"}, key=lambda t: (-len(t), t))

    def line_of(pos: int) -> int:
        return work.count("\n", 0, pos) + 1

    spans: List[Tuple[int, int]] = []
    seen = [f["shown"] for f in listed if not str(f["key"]).startswith("extra:")]
    for what, line, span, why in _leaks(work, secret, seen):
        issues.append(Issue("E_DRAFT_LEAK", "error", 'the draft carries "%s", which a draft for this reader must never '
                            "show; %s" % (what, why or "take it out"), line))
        if span is not None:
            spans.append(span)
    work = _blank(work, spans)
    own = {_norm(f["shown"]) for f in listed if f["kind"] == "text" and str(f["key"]).startswith("extra:own_")}
    for shown in masks:
        spans = [m.span() for m in re.finditer(r"(?<!\w)%s(?!\w)" % re.escape(shown), work)]
        if shown in own and spans:
            issues.append(Issue("W_DRAFT_UNCHECKED", "warning", 'the text "%s" is your own (an own_ extra); it was not checked '
                                "by Caravan" % shown, line_of(spans[0][0])))
        work = _blank(work, spans)

    def refuse(token: str, pos: int, what: str = "figure") -> None:
        issues.append(Issue("E_DRAFT_FIGURE", "error", 'the %s "%s" is not a shown form from the fact block; write it exactly '
                            "as shown, or leave it out" % (what, token), line_of(pos)))

    def sweep(pattern: "re.Pattern", what: str = "figure") -> None:
        nonlocal work
        spans: List[Tuple[int, int]] = []
        for m in pattern.finditer(work):
            if m.group(0) not in allowed:
                refuse(m.group(0), m.start(), what)
            spans.append(m.span())
        work = _blank(work, spans)

    symbols = sorted({c for c in work if unicodedata.category(c) == "Sc"})
    if symbols:
        cls = "[" + re.escape("".join(symbols)) + "]"
        spans = []
        for m in re.finditer("%s ?%s|%s ?%s|%s" % (cls, _BARE, _BARE, cls, cls), work):
            sym = next(c for c in m.group(0) if c in symbols)
            code = _SYMBOL_CODES.get(sym)
            hint = "write the code (%s)" % code if code else "write the code (the three-letter currency code)"
            issues.append(Issue("E_DRAFT_FIGURE", "error", 'the currency symbol in "%s" is not allowed: %s' % (m.group(0), hint),
                                line_of(m.start())))
            spans.append(m.span())
        work = _blank(work, spans)
    sweep(_DATE, "date")
    codes = _codes()
    sweep(re.compile(r"(?<![A-Za-z])(?:%s) ?%s" % (codes, _BARE)))
    sweep(re.compile(r"%s(?: ?(?:%s)(?![A-Za-z]))?" % (_BARE, codes)))
    sweep(re.compile(r"(?<![A-Za-z])(?:%s)(?![A-Za-z])" % codes), "currency code")
    return issues + list(secret.warnings)
