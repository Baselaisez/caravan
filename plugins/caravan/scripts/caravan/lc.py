"""The letter-of-credit record (Plan 4B, Task 23a) and the file of article citations.

The user (or Claude, from what the user pastes) gives the LC's terms as canonical decimals and ISO dates. A value written
the way a bank writes it (``USD 27.840,00``, ``261220``, ``+/-5 PCT``) is refused and named: Caravan never rereads it by
guesswork, so it never turns 27.840,00 into 2,784,000,00 or puts a century on a two-digit year. A field left out is
"not given" (``None``), never a default; the checks that need it say "not run". ``about: true`` is the only way to say
"about", and it gives the 10 % tolerance."""
from __future__ import annotations

import datetime
import json
import math
import re
from dataclasses import asdict, dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional

from . import docmodel, incoterms, io_utf8, money, shipment, textfold, transport
from .freight import held

LC_FIELDS = ("amount", "currency", "tolerance_percent", "about", "applicant", "beneficiary", "expiry_date",
             "expiry_place", "latest_shipment", "presentation_days", "partial_shipments", "transhipment",
             "taking_in_charge", "final_destination", "goods", "incoterm", "documents_required", "insurance_percent")
RECORD_DIR = "lc"
RECORD_FILE = "terms.json"
ABOUT_PERCENT = "10"  # the tolerance "about" gives (UCP 600 Art. 30(a))

_ARTICLES = Path(__file__).parent / "data" / "lc_articles.json"
_DECIMAL = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]{1,6})?", re.ASCII)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_TAG = re.compile(r"[0-9]{2}[A-Z]?", re.ASCII)
_CURRENCY = re.compile(r"[A-Z]{3}", re.ASCII)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_TEXT_MAX = 500
_LIST_MAX = 50
_TEXT_FIELDS = ("applicant", "beneficiary", "expiry_place", "taking_in_charge", "final_destination")
_LIST_FIELDS = ("goods", "documents_required")
_BOOL_FIELDS = ("about", "partial_shipments", "transhipment")


class LcError(Exception):
    """The LC record cannot be read or saved; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _bad(field: str, why: str) -> LcError:
    return LcError("E_LC_INVALID", "%s: %s" % (field, why))


def _decimal(value, field: str, low: Decimal, high: Decimal, low_open: bool = False) -> str:
    """A decimal written with ASCII digits and a point only: ``27840.00``, never ``27.840,00`` or ``5 PCT``."""
    if isinstance(value, bool) or isinstance(value, float):
        raise _bad(field, 'write the number as text such as "27840.00", not as %r' % (value,))
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str) or not _DECIMAL.fullmatch(value):
        raise _bad(field, 'must be a plain decimal such as "27840.00" (digits and one point; no currency, sign, '
                          'percent sign or thousands separator), got %r' % (value,))
    number = Decimal(value)
    if number < low or number > high or (low_open and number == low):
        raise _bad(field, "must be %s %s and at most %s, got %s" % ("above" if low_open else "at least", low, high, value))
    return value


def _day(value, field: str) -> str:
    if isinstance(value, str) and _DAY.fullmatch(value):
        try:
            datetime.date.fromisoformat(value)
            return value
        except ValueError:
            pass
    raise _bad(field, "must be a date as YYYY-MM-DD with the full year, got %r (Caravan does not read 261220 or "
                      "20 DEC 26)" % (value,))


def _text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _bad(field, "must be a text that is not empty, got %r" % (value,))
    value = value.strip()
    if len(value) > _TEXT_MAX or _CONTROL.search(value):
        raise _bad(field, "must be one line of at most %d characters" % _TEXT_MAX)
    return value


def _clean(field: str, value):
    """The canonical form of one field's value (never ``None``: the caller handles "not given")."""
    if field == "amount":
        return _decimal(value, field, Decimal(0), Decimal("999999999999"), low_open=True)
    if field == "currency":
        if not isinstance(value, str) or not _CURRENCY.fullmatch(value):
            raise _bad(field, "must be a three-letter code in capitals such as USD, got %r" % (value,))
        try:
            money.exponent(value)
        except money.UnknownCurrency:
            raise _bad(field, "%s is not a currency Caravan knows" % value)
        return value
    if field == "tolerance_percent":
        return _decimal(value, field, Decimal(0), Decimal(100))
    if field == "insurance_percent":
        return _decimal(value, field, Decimal(0), Decimal(1000), low_open=True)
    if field in ("expiry_date", "latest_shipment"):
        return _day(value, field)
    if field == "presentation_days":
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,3}", value, re.ASCII):
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 366:
            raise _bad(field, "must be a whole number of days from 1 to 366, got %r" % (value,))
        return value
    if field in _BOOL_FIELDS:
        if not isinstance(value, bool):
            raise _bad(field, "must be true or false (write false for not allowed, true for allowed), got %r" % (value,))
        return value
    if field == "incoterm":
        if not isinstance(value, str) or not incoterms.is_rule(value):
            raise _bad(field, "must be one Incoterms rule in capitals, such as CIP, with no place; got %r" % (value,))
        return value
    if field in _LIST_FIELDS:
        items = [value] if isinstance(value, str) else value
        if not isinstance(items, list) or not items or len(items) > _LIST_MAX:
            raise _bad(field, "must be a text or a list of up to %d texts, got %r" % (_LIST_MAX, value))
        return [_text(x, field) for x in items]
    return _text(value, field)


def _unwrap(field: str, raw):
    """``(value, tag)``: a field is its value, or ``{"value": ..., "tag": "32B"}``."""
    if isinstance(raw, dict):
        extra = sorted(set(raw) - {"value", "tag"})
        if extra:
            raise _bad(field, "an object holds only value and tag, not %s" % ", ".join(extra))
        tag = raw.get("tag")
        if tag is not None and not (isinstance(tag, str) and _TAG.fullmatch(tag)):
            raise _bad(field, 'the tag must be two digits and an optional capital letter, such as "32B", got %r' % (tag,))
        return raw.get("value"), tag
    return raw, None


def read_record(data: dict) -> dict:
    """The LC record from what was transcribed. A field absent or ``null`` is "not given" (``None``). The result has
    every name in ``LC_FIELDS`` plus ``tags`` (field -> the tag the user recorded beside it, such as "32B")."""
    if not isinstance(data, dict):
        raise LcError("E_LC_INVALID", "the LC record must be an object with the fields %s" % ", ".join(LC_FIELDS))
    unknown = sorted(set(data) - set(LC_FIELDS))
    if unknown:
        raise _bad(unknown[0], "is not an LC field; the fields are %s" % ", ".join(LC_FIELDS))
    record: dict = {}
    tags: Dict[str, str] = {}
    for field in LC_FIELDS:
        value, tag = _unwrap(field, data.get(field))
        record[field] = None if value is None else _clean(field, value)
        if tag is not None:
            tags[field] = tag
    if record["about"] is True:
        if record["tolerance_percent"] is not None and Decimal(record["tolerance_percent"]) != Decimal(ABOUT_PERCENT):
            raise _bad("tolerance_percent", "about: true means a tolerance of %s %%; leave tolerance_percent out or "
                                            "set it to %s" % (ABOUT_PERCENT, ABOUT_PERCENT))
        record["tolerance_percent"] = ABOUT_PERCENT
    if record["amount"] is not None and record["currency"] is not None:
        try:
            money.to_minor(record["amount"], record["currency"])
        except ValueError:
            raise _bad("amount", "%s has more decimals than %s has" % (record["amount"], record["currency"]))
    record["tags"] = tags
    return record


def amount_minor(record: dict) -> Optional[int]:
    """The amount in the currency's smallest unit; ``None`` while the amount or the currency is not given."""
    if record.get("amount") is None or record.get("currency") is None:
        return None
    return money.to_minor(record["amount"], record["currency"])


def not_given(record: dict) -> List[str]:
    """The fields the record leaves out; the checks that need one say "not run"."""
    return [f for f in LC_FIELDS if record.get(f) is None]


def _as_input(record: dict) -> dict:
    """A saved record in the form ``read_record`` takes, so saving and loading pass through the same checks."""
    if not isinstance(record, dict):
        raise LcError("E_LC_INVALID", "the LC record must be an object")
    tags = record.get("tags") or {}
    if not isinstance(tags, dict):
        raise _bad("tags", "must be an object")
    out = {}
    for key, value in record.items():
        if key == "tags":
            continue
        out[key] = {"value": value, "tag": tags[key]} if key in tags else value
    for key in tags:
        if key not in LC_FIELDS:
            raise _bad(key, "is not an LC field")
        out.setdefault(key, {"value": None, "tag": tags[key]})
    return out


def record_path(data_dir, sid: str) -> Path:
    return shipment.folder(data_dir, sid) / RECORD_DIR / RECORD_FILE


def save_record(data_dir, sid: str, record: dict) -> Path:
    """Write ``lc/terms.json`` in the shipment folder, replacing an earlier record. The record is checked again, so a
    hand-made one cannot get in. A shipment that is not there is refused before any folder is made. The last check
    (``lc/last-check.json``) was run on the earlier record, so it is removed: the deal page then says the check was not
    run, and an amendment draft cannot quote it, until the record is checked again."""
    record = read_record(_as_input(record))
    with held(data_dir, sid):
        path = record_path(data_dir, sid)
        io_utf8.atomic_write_json(path, record)
        stale = last_check_path(data_dir, sid)
        if stale.is_file():
            stale.unlink()
        return path


def load_record(data_dir, sid: str) -> Optional[dict]:
    """The saved record, or ``None`` when none was recorded."""
    with held(data_dir, sid):
        path = record_path(data_dir, sid)
        if not path.is_file():
            return None
        try:
            return read_record(_as_input(io_utf8.read_json(path)))
        except (OSError, ValueError) as exc:
            raise LcError("E_LC_INVALID", "%s cannot be read: %s" % (path.name, exc))


def articles() -> Dict[str, dict]:
    """``data/lc_articles.json``: ``{id: {cite, words}}``, Caravan's own short words for each article it cites."""
    with open(_ARTICLES, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ Task 23b: the pre-check
LAST_CHECK_FILE = "last-check.json"
NOT_CHECKED = ("signatures", "originals_and_copies", "stamps", "the_bank_reading", "isbp_paragraphs")
TRANSPORT_KINDS = ("cmr", "rail_note", "bl", "sea_waybill", "charter_bl", "awb", "multimodal")
_KIND_MODE = {"cmr": "road", "rail_note": "rail", "bl": "sea", "sea_waybill": "sea", "charter_bl": "sea", "awb": "air",
              "multimodal": None}  # None: a document for two modes or more, read under Art. 19, fits any mode
_KIND_ARTICLE = {"cmr": "ucp24", "rail_note": "ucp24", "bl": "ucp20", "sea_waybill": "ucp21", "charter_bl": "ucp22",
                 "awb": "ucp23", "multimodal": "ucp19"}
CHECKS = ("amount", "currency", "applicant", "beneficiary", "goods", "conflict", "shipment_date", "presentation_period",
          "expiry", "partial", "transport_kind", "insurance_amount", "insurance_cover", "documents")
_PRESENTATION_KEYS = ("presented_on", "transport", "insurance", "documents_held")


@dataclass
class Finding:
    check: str
    result: str  # "discrepancy" | "passed" | "not_run"
    document: str
    lc_field: str
    lc_value: Optional[str]
    doc_value: Optional[str]
    cite: str
    root: str  # one root cause is counted once, whichever articles it breaks (C13)
    why: Optional[str] = None  # the reason, in a few words (always given for not_run)


def _presentation_bad(exc: LcError) -> LcError:
    return LcError("E_PRESENTATION_INVALID", str(exc))


def read_presentation(data: dict) -> dict:
    """What the user presents, as canonical values: ``{presented_on, transport: {kind, date, count}, insurance: {amount,
    currency, cover_from} | None, documents_held: [...]}``. The same strictness as the LC record: ISO dates, plain decimals,
    a kind from ``TRANSPORT_KINDS``. A part left out is ``None`` (the checks that need it say "not run")."""
    if not isinstance(data, dict):
        raise LcError("E_PRESENTATION_INVALID", "the presentation must be an object with %s" % ", ".join(_PRESENTATION_KEYS))
    unknown = sorted(set(data) - set(_PRESENTATION_KEYS))
    if unknown:
        raise LcError("E_PRESENTATION_INVALID", "%s: is not a presentation field; the fields are %s"
                      % (unknown[0], ", ".join(_PRESENTATION_KEYS)))
    try:
        out: dict = {"presented_on": None if data.get("presented_on") is None else _day(data["presented_on"], "presented_on"),
                     "transport": None, "insurance": None, "documents_held": None}
        tr = data.get("transport")
        if tr is not None:
            if not isinstance(tr, dict) or set(tr) - {"kind", "date", "count"}:
                raise _bad("transport", "an object holding kind, date and count")
            kind = tr.get("kind")
            if kind not in TRANSPORT_KINDS:
                raise _bad("transport.kind", "must be one of %s, got %r" % (", ".join(TRANSPORT_KINDS), kind))
            count = tr.get("count")
            if count is not None and (isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 99):
                raise _bad("transport.count", "must be a whole number from 1 to 99, got %r" % (count,))
            out["transport"] = {"kind": kind, "date": None if tr.get("date") is None else _day(tr["date"], "transport.date"),
                                "count": count}
        ins = data.get("insurance")
        if ins is not None:
            if not isinstance(ins, dict) or set(ins) - {"amount", "currency", "cover_from"}:
                raise _bad("insurance", "an object holding amount, currency and cover_from")
            out["insurance"] = {
                "amount": None if ins.get("amount") is None else _decimal(ins["amount"], "insurance.amount", Decimal(0),
                                                                          Decimal("999999999999"), low_open=True),
                "currency": None if ins.get("currency") is None else _insurance_currency(ins["currency"]),
                "cover_from": None if ins.get("cover_from") is None else _day(ins["cover_from"], "insurance.cover_from")}
        if out["insurance"] and out["insurance"]["amount"] and out["insurance"]["currency"]:
            try:
                money.to_minor(out["insurance"]["amount"], out["insurance"]["currency"])
            except ValueError:
                raise _bad("insurance.amount", "%s has more decimals than %s has" % (out["insurance"]["amount"],
                                                                                   out["insurance"]["currency"]))
        docs_held = data.get("documents_held")
        if docs_held is not None:
            try:
                out["documents_held"] = _clean("documents_required", docs_held)
            except LcError as exc:
                raise _bad("documents_held", str(exc).partition(": ")[2])
        return out
    except LcError as exc:
        if exc.code == "E_PRESENTATION_INVALID":
            raise
        raise _presentation_bad(exc)


def _insurance_currency(value) -> str:
    try:
        return _clean("currency", value)
    except LcError as exc:
        raise _bad("insurance.currency", str(exc).partition(": ")[2])


def _cite(key: str) -> str:
    return articles()[key]["cite"]


def _fold(text: str) -> str:
    return " ".join(textfold.fold(text or "").split())


def _missing(record: dict, *fields: str) -> List[str]:
    return [f for f in fields if record.get(f) is None]


def _nr(check, document, lc_field, cite, why) -> Finding:
    return Finding(check, "not_run", document, lc_field, None, None, _cite(cite), check, why)


def _need_text(names: List[str]) -> str:
    return "needs %s, which is not given" % ", ".join(names)


def _hs(value) -> Optional[str]:
    return None if value is None else re.sub(r"[.\s]", "", value)


def _conflicts(invoice, packing) -> list:
    """What the two presented documents say differently: ``(field, line, invoice value, packing value, message)``. Only the
    invoice and the packing list are compared (Art. 14(d) is about the documents presented, not about Caravan's own shipment
    record). One wrong figure is one conflict, so totals, which only repeat the lines, are not compared."""
    out = []
    mine = {ln.no: ln for ln in invoice.lines}
    theirs = {ln.no: ln for ln in packing.lines}
    if set(mine) != set(theirs):
        out.append(("lines", 0, str(sorted(mine)), str(sorted(theirs)), "the packing list has lines %s, the invoice has lines %s"
                    % (sorted(theirs), sorted(mine))))
    for no in sorted(set(mine) & set(theirs)):
        i, p = mine[no], theirs[no]
        if _hs(i.hs_code) != _hs(p.hs_code):
            out.append(("hs_code", no, i.hs_code, p.hs_code, "line %d: HS code %s on the invoice, %s on the packing list"
                        % (no, i.hs_code, p.hs_code)))
        for attr, name in (("boxes", "packages"), ("gross_kg", "gross kg"), ("net_kg", "net kg")):
            a, b = getattr(i, attr), getattr(p, attr)
            if a is not None and b is not None and Decimal(a) != Decimal(b):
                out.append((attr, no, str(a), str(b), "line %d: %s %s on the invoice, %s on the packing list" % (no, name, a, b)))
    if invoice.buyer is not None and packing.buyer is not None and _fold(invoice.buyer.name) != _fold(packing.buyer.name):
        out.append(("consignee", 0, invoice.buyer.name, packing.buyer.name, "the consignee is %r on the packing list and %r on "
                    "the invoice" % (packing.buyer.name, invoice.buyer.name)))
    return out


def _invoice_total(invoice) -> int:
    if invoice.legal_invoice is not None:
        return invoice.legal_invoice.total_minor
    return docmodel.compute_totals(invoice).total_minor


def check(record: dict, presentation: dict, invoice, packing, s, profile) -> List[Finding]:
    """The pre-check: every check returns one finding (several for goods and documents), each "discrepancy", "passed" or
    "not_run". A field the LC record or the presentation leaves out makes its checks "not_run", never "passed". This is a
    check of the data the user gave, against Caravan's own short words for the articles; it is not a bank's examination."""
    out: List[Finding] = []
    pres = presentation
    transport_ = pres.get("transport") or {}
    t_date = transport_.get("date")
    inv_name = "invoice"

    def add(*args, **kw) -> Finding:
        f = Finding(*args, **kw)
        out.append(f)
        return f

    # amount and currency (Art. 18, 30)
    cur = record.get("currency")
    if invoice is None:
        out.append(_nr("currency", inv_name, "currency", "ucp18_a", "no commercial invoice with a legal invoice number is linked"))
        out.append(_nr("amount", inv_name, "amount", "ucp18_b", "no commercial invoice with a legal invoice number is linked"))
    else:
        if cur is None:
            out.append(_nr("currency", inv_name, "currency", "ucp18_a", _need_text(["currency"])))
        elif invoice.currency != cur:
            add("currency", "discrepancy", inv_name, "currency", cur, invoice.currency, _cite("ucp18_a"), "currency",
                "the invoice is not in the credit's currency")
        else:
            add("currency", "passed", inv_name, "currency", cur, invoice.currency, _cite("ucp18_a"), "currency")
        amount = amount_minor(record)
        if amount is None:
            out.append(_nr("amount", inv_name, "amount", "ucp18_b", _need_text(_missing(record, "amount", "currency"))))
        elif invoice.currency != cur:
            out.append(_nr("amount", inv_name, "amount", "ucp18_b", "the currencies differ, so the amounts are not compared"))
        else:
            tolerance = Decimal(record["tolerance_percent"] or 0)
            limit = Fraction(amount) * (Fraction(100) + Fraction(tolerance)) / 100
            total = _invoice_total(invoice)
            cite = "ucp30_a" if record.get("about") else "ucp18_b"
            shown = lambda v: money.format_minor(v, cur, "en")  # noqa: E731
            note = "up to %s %% over the amount is allowed" % format(tolerance.normalize(), "f") if tolerance else None
            add("amount", "discrepancy" if total > limit else "passed", inv_name, "amount", shown(amount), shown(total),
                _cite(cite), "amount", note)

    # applicant and beneficiary (Art. 18(a))
    applicant_found: Optional[Finding] = None
    if invoice is None or invoice.buyer is None:
        out.append(_nr("applicant", inv_name, "applicant", "ucp18_a", "the invoice names no buyer" if invoice else
                       "no commercial invoice with a legal invoice number is linked"))
    elif record.get("applicant") is None:
        out.append(_nr("applicant", inv_name, "applicant", "ucp18_a", _need_text(["applicant"])))
    else:
        same = _fold(record["applicant"]) == _fold(invoice.buyer.name)
        applicant_found = add("applicant", "passed" if same else "discrepancy", inv_name, "applicant", record["applicant"],
                              invoice.buyer.name, _cite("ucp18_a"), "applicant")
    if profile is None:
        out.append(_nr("beneficiary", "company profile", "beneficiary", "ucp18_a", "no company profile is saved to compare"))
    elif record.get("beneficiary") is None:
        out.append(_nr("beneficiary", "company profile", "beneficiary", "ucp18_a", _need_text(["beneficiary"])))
    else:
        same = _fold(record["beneficiary"]) == _fold(profile.name)
        add("beneficiary", "passed" if same else "discrepancy", "company profile", "beneficiary", record["beneficiary"],
            profile.name, _cite("ucp18_a"), "beneficiary")

    # goods (Art. 18(c))
    if invoice is None:
        out.append(_nr("goods", inv_name, "goods", "ucp18_c", "no commercial invoice with a legal invoice number is linked"))
    elif record.get("goods") is None:
        out.append(_nr("goods", inv_name, "goods", "ucp18_c", _need_text(["goods"])))
    else:
        described = {_fold(ln.description) for ln in invoice.lines}
        for i, wanted in enumerate(record["goods"], 1):
            hit = _fold(wanted) in described
            add("goods", "passed" if hit else "discrepancy", inv_name, "goods", wanted, None if hit else "no invoice line says it",
                _cite("ucp18_c"), "goods:%d" % i)

    # conflicting data across the invoice and the packing list (Art. 14(d))
    if packing is None or invoice is None:
        out.append(_nr("conflict", "packing list", "-", "ucp14_d", "no packing list was given (use --packing)"
                       if packing is None else "no commercial invoice with a legal invoice number is linked"))
    else:
        conflicts = _conflicts(invoice, packing)
        if not conflicts:
            add("conflict", "passed", "packing list", "-", None, None, _cite("ucp14_d"), "conflict")
        for field_name, no, invoice_value, packing_value, message in conflicts:
            if field_name == "consignee":
                # the packing list naming the credit's applicant repeats the applicant discrepancy; a third name is a
                # cause of its own
                own = (applicant_found is not None and applicant_found.result == "discrepancy"
                       and _fold(packing_value or "") == _fold(record["applicant"]))
                root = "applicant" if own else "consignee:" + _fold(packing_value or "")
            else:
                root = "conflict:%s:%s:%s" % (field_name, no, packing_value)
            add("conflict", "discrepancy", "packing list", field_name, invoice_value, packing_value, _cite("ucp14_d"), root,
                message)

    # transport date against the latest shipment date, then the presentation window (Art. 14(c), 29)
    if record.get("latest_shipment") is None or t_date is None:
        names = _missing(record, "latest_shipment") + ([] if t_date else ["the transport document's date"])
        out.append(_nr("shipment_date", "transport document", "latest_shipment", "lc_latest_shipment", _need_text(names)))
    else:
        late = t_date > record["latest_shipment"]
        add("shipment_date", "discrepancy" if late else "passed", "transport document", "latest_shipment",
            record["latest_shipment"], t_date, _cite("lc_latest_shipment"), "shipment_date")
    presented = pres.get("presented_on")
    if record.get("presentation_days") is None or t_date is None or presented is None:
        names = (_missing(record, "presentation_days") + ([] if t_date else ["the transport document's date"])
                 + ([] if presented else ["presented_on"]))
        out.append(_nr("presentation_period", "documents", "presentation_days", "ucp14_c", _need_text(names)))
    else:
        last = (datetime.date.fromisoformat(t_date) + datetime.timedelta(days=record["presentation_days"])).isoformat()
        add("presentation_period", "discrepancy" if presented > last else "passed", "documents", "presentation_days",
            "%d days from shipment" % record["presentation_days"], presented, _cite("ucp14_c"), "presentation_period",
            "last day %s" % last)
    if record.get("expiry_date") is None or presented is None:
        names = _missing(record, "expiry_date") + ([] if presented else ["presented_on"])
        out.append(_nr("expiry", "documents", "expiry_date", "ucp14_c", _need_text(names)))
    else:
        add("expiry", "discrepancy" if presented > record["expiry_date"] else "passed", "documents", "expiry_date",
            record["expiry_date"], presented, _cite("ucp14_c"), "expiry")

    # partial shipments (Art. 31) and the kind of transport document (Art. 19 to 24)
    count = transport_.get("count")
    if record.get("partial_shipments") is None or count is None:
        names = _missing(record, "partial_shipments") + ([] if count else ["the number of transport documents"])
        out.append(_nr("partial", "transport document", "partial_shipments", "ucp31", _need_text(names)))
    else:
        split = count > 1 and record["partial_shipments"] is False
        add("partial", "discrepancy" if split else "passed", "transport document", "partial_shipments",
            "allowed" if record["partial_shipments"] else "not allowed", "%d transport documents" % count, _cite("ucp31"),
            "partial")
    kind = transport_.get("kind")
    if kind is None or invoice is None:
        out.append(_nr("transport_kind", "transport document", "-", "ucp24", "the transport document's kind or the invoice's mode "
                       "is not known"))
    else:
        mode = _KIND_MODE[kind]
        fits = mode is None or mode == invoice.mode
        add("transport_kind", "passed" if fits else "discrepancy", "transport document", "-", "carriage by %s" % invoice.mode,
            kind, _cite(_KIND_ARTICLE[kind]), "transport_kind")

    # insurance (Art. 28)
    ins = pres.get("insurance")
    pct = record.get("insurance_percent")
    insurance_blocker = None
    if pct is None:
        insurance_blocker = _need_text(["insurance_percent"])
    elif ins is None:
        insurance_blocker = "no insurance data in the presentation"
    elif invoice is None:
        insurance_blocker = "no commercial invoice with a legal invoice number is linked"
    if insurance_blocker is not None:
        out.append(_nr("insurance_amount", "insurance", "insurance_percent", "ucp28", insurance_blocker))
        out.append(_nr("insurance_cover", "insurance", "insurance_percent", "ucp28", insurance_blocker))
    else:
        want_cur = cur or invoice.currency
        base = _invoice_total(invoice)
        # an "at least" floor, so the figure is rounded up, not half-up
        required = math.ceil(Fraction(base) * Fraction(Decimal(pct)) / 100)
        if ins["currency"] is not None and ins["currency"] != want_cur:  # whatever the invoice's currency
            add("insurance_amount", "discrepancy", "insurance", "insurance_percent", want_cur, ins["currency"], _cite("ucp28"),
                "insurance_amount", "the cover is not in the credit's currency")
        elif invoice.currency != want_cur:
            out.append(_nr("insurance_amount", "insurance", "insurance_percent", "ucp28", "the currencies differ (the invoice is in %s, the "
                           "credit in %s); Caravan does not convert, so the cover is not compared" % (invoice.currency, want_cur)))
        elif ins["amount"] is None or ins["currency"] is None:
            out.append(_nr("insurance_amount", "insurance", "insurance_percent", "ucp28", "the insurance amount or currency is not given"))
        else:
            have = money.to_minor(ins["amount"], ins["currency"])
            shown = lambda v: money.format_minor(v, want_cur, "en")  # noqa: E731
            fallback = (None if invoice.incoterm in ("CIF", "CIP") else
                        "the invoice total is only the Art. 28(f)(ii) fallback floor; the CIF/CIP value is not known")
            add("insurance_amount", "discrepancy" if have < required else "passed", "insurance", "insurance_percent",
                "%s %% of the invoice total %s %s = %s %s" % (pct, shown(base), want_cur, shown(required), want_cur),
                "%s %s" % (shown(have), want_cur), _cite("ucp28"), "insurance_amount", fallback)
        if ins["cover_from"] is None or t_date is None:
            names = ([] if ins["cover_from"] else ["the cover's start date"]) + ([] if t_date else ["the transport document's date"])
            out.append(_nr("insurance_cover", "insurance", "insurance_percent", "ucp28", _need_text(names)))
        else:
            add("insurance_cover", "discrepancy" if ins["cover_from"] > t_date else "passed", "insurance", "insurance_percent",
                "on or before " + t_date, ins["cover_from"], _cite("ucp28"), "insurance_cover")

    # documents required against held
    held = pres.get("documents_held")
    if record.get("documents_required") is None or held is None:
        names = _missing(record, "documents_required") + ([] if held is not None else ["documents_held"])
        out.append(_nr("documents", "documents", "documents_required", "ucp14_d", _need_text(names)))
    else:
        have = {_fold(x) for x in held}
        for i, need in enumerate(record["documents_required"], 1):
            hit = _fold(need) in have
            add("documents", "passed" if hit else "discrepancy", "documents", "documents_required", need,
                None if hit else "not among the documents held", _cite("ucp14_d"), "doc:%d" % i)
    return out


def count_discrepancies(findings: List[Finding]) -> int:
    return len({f.root for f in findings if f.result == "discrepancy"})


def not_run_checks(findings: List[Finding]) -> List[str]:
    return sorted({f.check for f in findings if f.result == "not_run"}, key=CHECKS.index)


def not_checked(lang: str = "en") -> List[str]:
    from .labels import label
    return [label("lc_nc_" + k, lang) for k in NOT_CHECKED]


def words(findings: List[Finding], lang: str = "en") -> str:
    """The result in words: "N discrepancies found" or "no discrepancy found in the checks Caravan ran", always with the checks
    not run and the list of what Caravan does not check. Never "compliant"."""
    from .labels import label
    n = count_discrepancies(findings)
    head = (label("lc_words_none", lang) if n == 0 else label("lc_words_one", lang) if n == 1
            else label("lc_words_many", lang).format(n=n))
    parts = [head]
    skipped = not_run_checks(findings)
    if skipped:
        parts.append(label("lc_words_notrun", lang).format(list=", ".join(label("lc_chk_" + c, lang) for c in skipped)))
    parts.append(label("lc_words_notchecked", lang).format(list=", ".join(not_checked(lang))))
    return ". ".join(parts) + "."


def summary(findings: List[Finding], as_of, lang: str = "en") -> dict:
    n = count_discrepancies(findings)
    return {"as_of": as_of.isoformat() if hasattr(as_of, "isoformat") else as_of, "discrepancies": n,
            "not_run": not_run_checks(findings), "result": "discrepancies_found" if n else "none_found",
            "words": words(findings, lang)}


def sheet(findings: List[Finding], s, langs, as_of):
    """The check sheet (workings: no brand, never in documents/)."""
    from . import sheets
    from .labels import label
    lang = list(langs)[0]
    rows = []
    for f in findings:
        rows.append({"check": label("lc_chk_" + f.check, lang), "result": label("lc_res_" + f.result, lang),
                     "document": f.document, "lc_value": f.lc_value, "doc_value": f.doc_value, "cite": f.cite, "why": f.why})
    cols = [sheets.Column(k, "lc_c_" + k) for k in ("check", "result", "document", "lc_value", "doc_value", "cite", "why")]
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "cmp_as_of", as_of.isoformat()),
              sheets.Field("result", "lc_result", words(findings, lang))]
    return sheets.Sheet(kind="lc_check", title="lc_title", langs=list(langs), issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=fields, tables=[sheets.Table("findings", "lc_findings", cols, rows)],
                        notes=[label("lc_note_scope", lang), label("lc_note_isbp", lang)])


def last_check_path(data_dir, sid: str) -> Path:
    return shipment.folder(data_dir, sid) / RECORD_DIR / LAST_CHECK_FILE


def save_last(data_dir, sid: str, findings: List[Finding], as_of, lang: str = "en") -> Path:
    """``lc/last-check.json``: the one check-summary shape (C21) plus the findings, read by the deal page and by an
    ``lc_amendment`` draft. A second check replaces the first."""
    if not isinstance(as_of, str):
        as_of = as_of.isoformat()
    data = summary(findings, as_of, lang)
    data["findings"] = [asdict(f) for f in findings]
    with held(data_dir, sid):
        path = last_check_path(data_dir, sid)
        io_utf8.atomic_write_json(path, data)
        return path


def load_last(data_dir, sid: str) -> Optional[dict]:
    with held(data_dir, sid):
        path = last_check_path(data_dir, sid)
        if not path.is_file():
            return None
        try:
            return io_utf8.read_json(path)
        except (OSError, ValueError) as exc:
            raise LcError("E_LC_INVALID", "%s cannot be read: %s" % (path.name, exc))

