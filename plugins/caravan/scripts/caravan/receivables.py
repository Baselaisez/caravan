"""Receivables: what a buyer owes on Caravan's own commercial invoices, and the payments the user records (Task 20a).

Receivables come only from the legal commercial invoices linked to a shipment and from the payments the user records:
there is no ledger import. Two files live in the shipment folder:

* ``terms.json``: ``{"default": [parts], "invoices": {number: [parts]}, "documents_date": date or null}``. The terms are
  agreed at the proforma, before any invoice, so ``default`` is the shipment's; an invoice inherits it unless it has
  parts of its own.
* ``payments.jsonl``: one JSON line per payment. It is append-only: an entry is never changed or removed, and a wrong one
  is answered by a new entry with ``cancels: <id>`` (as in ``statuslog``).

Money is integers in the smallest unit of the invoice's currency; a payment in another currency is refused, never
converted. Nothing is sent, collected or presented to a bank."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import docmodel, fx, io_utf8, money, packs, sheets, statuslog
from . import shipment as shipment_mod
from .freight import held
from .issues import Issue
from .lock import FileLock

TERMS_FILE = "terms.json"
PAYMENTS_FILE = "payments.jsonl"
FIXED_DUES = ("before_shipment", "against_documents")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_RELATIVE_DUE = re.compile(r"([0-9]{1,3})_days_after_(invoice|shipment|documents)", re.ASCII)
_MAX_PARTS = 12
_PAYMENT_KEYS = ("id", "on", "amount_minor", "currency", "charges_minor", "reference", "invoice", "part", "cancels")
_TERM_KEYS = ("part", "percent", "due")
_REFERENCE_MAX = 200


class ReceivablesError(Exception):
    """Terms or a payment cannot be saved, or a file cannot be read; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Invoice:
    number: str
    date: str  # ISO
    currency: str
    total_minor: int
    doc_path: str


@dataclass
class TermPart:
    part: int
    percent: Decimal
    due: str  # "YYYY-MM-DD" | "before_shipment" | "against_documents" | "<N>_days_after_<invoice|shipment|documents>"


@dataclass
class Payment:
    id: int
    on: str  # ISO date
    amount_minor: int
    currency: str
    charges_minor: Optional[int]  # what the bank kept, if the user knows; never counted as received
    reference: Optional[str]
    invoice: str
    part: int
    cancels: Optional[int]  # for a correction: the id of the earlier entry it takes back


def _terms_invalid(message: str) -> ReceivablesError:
    return ReceivablesError("E_TERMS_INVALID", message)


def _payment_invalid(message: str) -> ReceivablesError:
    return ReceivablesError("E_PAYMENT_INVALID", message)


def _day(value, name: str, make) -> date:
    """A date given as ``date`` or as text YYYY-MM-DD (ASCII digits); a date and time or any other text is refused."""
    if isinstance(value, datetime):
        raise make("%s must be a date, not a date and time" % name)
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise make("%s must be a date as YYYY-MM-DD, got %r" % (name, value))


# ------------------------------------------------------------------ the invoices
def _figures(inv: Invoice):
    return (inv.date, inv.currency, inv.total_minor)


def _scan(s: shipment_mod.Shipment) -> Tuple[List[Invoice], List[Issue], set]:
    found: List[Invoice] = []
    issues: List[Issue] = []
    conflicted: Dict[str, str] = {}  # number -> the first file whose figures another file contradicts
    for path in s.linked_docs:
        try:
            doc = docmodel.load_doc_input(Path(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            issues.append(Issue("W_INVOICE_UNREADABLE", "warning", 'the linked document "%s" cannot be read, so it is not '
                                "counted as a receivable: %s" % (Path(path).name, exc)))
            continue
        if doc.kind != "commercial_invoice":
            continue
        legal = doc.legal_invoice
        if legal is None:
            issues.append(Issue("W_INVOICE_NO_LEGAL", "warning", 'the commercial invoice "%s" has no legal invoice '
                                "number, date and total yet, so it is not counted as a receivable" % Path(path).name))
            continue
        inv = Invoice(number=legal.number, date=legal.date, currency=legal.currency,
                      total_minor=legal.total_minor, doc_path=str(path))
        first = next((i for i in found if i.number == inv.number), None)
        if first is None:
            found.append(inv)
        elif _figures(first) != _figures(inv) and inv.number not in conflicted:
            conflicted[inv.number] = first.doc_path
            issues.append(Issue("E_INVOICE_CONFLICT", "error", conflict_message(inv.number, first.doc_path, inv.doc_path)))
    return [i for i in found if i.number not in conflicted], issues, set(conflicted)


def conflict_message(number: str, first: str, second: str) -> str:
    return ('invoice number %s is in two linked files with different figures: "%s" and "%s". Caravan keeps one set of '
            "figures per number: overwrite the old file with the corrected one (same path) and link it again, or give the "
            "re-issue its own number" % (number, first, second))


def invoices(s: shipment_mod.Shipment) -> Tuple[List[Invoice], List[Issue]]:
    """The receivables of a shipment: its linked commercial invoices that carry a legal invoice (number, date, total).
    A linked proforma or quotation is not a receivable. A document that cannot be read, or a commercial invoice without
    its legal invoice, is a warning, not a stop; a number linked twice with the same figures counts once. A number found
    in two files with different figures is ``E_INVOICE_CONFLICT`` (an error issue): neither file is preferred, and the
    number is left out until the conflict is settled."""
    found, issues, _ = _scan(s)
    return found, issues


# ------------------------------------------------------------------ the terms
def _percent(value, where: str) -> Decimal:
    try:
        percent = docmodel.parse_decimal(value, "percent of %s" % where)
    except ValueError as exc:
        raise _terms_invalid(str(exc))
    if percent is None or not (0 < percent <= 100):
        raise _terms_invalid("percent of %s must be a number above 0 and up to 100, not %r" % (where, value))
    return percent


def _due(value, where: str) -> str:
    if isinstance(value, str):
        if value in FIXED_DUES or _RELATIVE_DUE.fullmatch(value) and int(value.split("_", 1)[0]) >= 1:
            return value
        if _ISO_DATE.fullmatch(value):
            _day(value, "due of %s" % where, _terms_invalid)
            return value
    raise _terms_invalid("due of %s must be a date as YYYY-MM-DD, before_shipment, against_documents or N_days_after_"
                         "invoice (or shipment, documents), not %r" % (where, value))


def parse_terms(data) -> List[TermPart]:
    """The payment parts from a terms file: a list of ``{"percent", "due"}`` (``part`` is optional, and when given must be
    its place from 1), or an object holding that list as ``parts``. The percents must total exactly 100."""
    if isinstance(data, dict):
        extra = sorted(set(data) - {"parts"})
        if extra or "parts" not in data:
            raise _terms_invalid("a terms file is a list of parts, or an object with a 'parts' list (found: %s)"
                                 % (", ".join(sorted(data)) or "nothing"))
        data = data["parts"]
    if not isinstance(data, list) or not data:
        raise _terms_invalid("the terms need at least one part")
    if len(data) > _MAX_PARTS:
        raise _terms_invalid("the terms have %d parts; the most is %d" % (len(data), _MAX_PARTS))
    parts: List[TermPart] = []
    for i, raw in enumerate(data, start=1):
        where = "part %d" % i
        if not isinstance(raw, dict) or "percent" not in raw or "due" not in raw:
            raise _terms_invalid("%s must be an object with percent and due" % where)
        extra = sorted(set(raw) - set(_TERM_KEYS))
        if extra:
            raise _terms_invalid("%s has a key that is not known: %s (allowed: %s)" % (where, ", ".join(extra),
                                                                                       ", ".join(_TERM_KEYS)))
        if "part" in raw and (isinstance(raw["part"], bool) or raw["part"] != i):
            raise _terms_invalid("%s says part %r; the parts are numbered 1, 2, ... in order" % (where, raw["part"]))
        parts.append(TermPart(part=i, percent=_percent(raw["percent"], where), due=_due(raw["due"], where)))
    total = sum((p.percent for p in parts), Decimal(0))
    if total != 100:
        raise _terms_invalid("the percents of the parts total %s, not 100" % format(total.normalize(), "f"))
    return parts


def split(total_minor: int, parts: List[TermPart]) -> List[int]:
    """An invoice total shared over the parts by their percents, the leftover minor units going to the largest
    remainders (``money.allocate``), so the shares always add up to the total."""
    return money.allocate(total_minor, [p.percent for p in parts])


def _parts_to_json(parts: List[TermPart]) -> List[dict]:
    return [{"part": p.part, "percent": format(p.percent, "f"), "due": p.due} for p in parts]


def _read_terms_file(data_dir, sid: str) -> dict:
    path = shipment_mod.folder(data_dir, sid) / TERMS_FILE
    if not path.is_file():
        return {"default": None, "invoices": {}, "documents_date": None}
    try:
        data = io_utf8.read_json(path)
        if not isinstance(data, dict) or set(data) != {"default", "invoices", "documents_date"}:
            raise ValueError("it must be an object with exactly default, invoices and documents_date")
        if data["default"] is not None:
            parse_terms(data["default"])
        if not isinstance(data["invoices"], dict):
            raise ValueError("invoices must be an object")
        for parts in data["invoices"].values():
            parse_terms(parts)
        if data["documents_date"] is not None:
            _day(data["documents_date"], "documents_date", ValueError)
    except (OSError, ValueError, ReceivablesError) as exc:
        raise _terms_invalid("%s of shipment %r cannot be read: %s" % (TERMS_FILE, sid, exc))
    return data


def _write_terms_file(data_dir, sid: str, data: dict) -> Path:
    path = shipment_mod.folder(data_dir, sid) / TERMS_FILE
    io_utf8.atomic_write_json(path, data)
    return path


def save_terms(data_dir, sid: str, invoice: Optional[str], parts: List[TermPart]) -> Path:
    """Save the payment parts of one invoice, or with ``invoice=None`` the shipment's ``default`` (an invoice inherits it
    unless it has parts of its own). Replaces what was there for that name; the rest of ``terms.json`` stays."""
    if invoice is not None and (not isinstance(invoice, str) or not invoice.strip()):
        raise _terms_invalid("the invoice number must be a text, or left out for the shipment's terms")
    with held(data_dir, sid):  # a shipment that is not there is refused before any file could be made
        data = _read_terms_file(data_dir, sid)
        if invoice is None:
            data["default"] = _parts_to_json(parts)
        else:
            data["invoices"][invoice] = _parts_to_json(parts)
        return _write_terms_file(data_dir, sid, data)


def terms_for(data_dir, sid: str, invoice: Optional[str]) -> Optional[List[TermPart]]:
    """The invoice's own parts, else the shipment's ``default``, else ``None`` (the terms are not agreed yet). With
    ``invoice=None``: the ``default``."""
    with held(data_dir, sid):
        data = _read_terms_file(data_dir, sid)
    raw = data["invoices"].get(invoice) if invoice is not None else None
    if raw is None:
        raw = data["default"]
    return None if raw is None else parse_terms(raw)


def documents_date(data_dir, sid: str) -> Optional[str]:
    """The date the documents were presented or handed over, as the user recorded it; ``None`` until then."""
    with held(data_dir, sid):
        return _read_terms_file(data_dir, sid)["documents_date"]


def set_documents_date(data_dir, sid: str, on: date) -> List[Issue]:
    """Record the documents date. A date that differs from one recorded before is saved and warned about
    (``W_DOCUMENTS_DATE_CHANGED``): due dates counted from the documents move with it."""
    day = _day(on, "the documents date", _terms_invalid).isoformat()
    issues: List[Issue] = []
    with held(data_dir, sid):
        data = _read_terms_file(data_dir, sid)
        was = data["documents_date"]
        if was is not None and was != day:
            issues.append(Issue("W_DOCUMENTS_DATE_CHANGED", "warning", "the documents date was %s and is now %s; due "
                                "dates counted from the documents move with it" % (was, day)))
        data["documents_date"] = day
        _write_terms_file(data_dir, sid, data)
    return issues


# ------------------------------------------------------------------ the payments log
def _log_path(data_dir, sid: str) -> Path:
    return shipment_mod.folder(data_dir, sid) / PAYMENTS_FILE


def _clean_reference(value) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _payment_invalid("reference must be a text, not %r" % (value,))
    value = value.strip()
    if not value:
        raise _payment_invalid("reference cannot be blank (leave it out for none)")
    if len(value) > _REFERENCE_MAX:
        raise _payment_invalid("reference is longer than %d characters" % _REFERENCE_MAX)
    for ch in value:
        if unicodedata.category(ch) in ("Cc", "Cs") or ch in "￾￿":
            raise _payment_invalid("reference holds a character that cannot be stored (%r)" % (ch,))
    return value


def _whole(value, name: str, low: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise ValueError("%s must be a whole number from %d, not %r" % (name, low, value))
    return value


def _payment_from(rec: Any, number: int) -> Payment:
    if not isinstance(rec, dict) or set(rec) != set(_PAYMENT_KEYS):
        raise ValueError("an entry must be an object with exactly %s" % ", ".join(_PAYMENT_KEYS))
    if isinstance(rec["id"], bool) or rec["id"] != number:
        raise ValueError("its id is %r, expected %d" % (rec["id"], number))
    if not isinstance(rec["on"], str):
        raise ValueError("on must be a date as YYYY-MM-DD, not %r" % (rec["on"],))
    day = _day(rec["on"], "on", ValueError).isoformat()
    _whole(rec["amount_minor"], "amount_minor", 1)
    if rec["charges_minor"] is not None:
        _whole(rec["charges_minor"], "charges_minor", 0)
    if not docmodel.known_currency(rec["currency"]):
        raise ValueError("currency %r is not a known currency code" % (rec["currency"],))
    if not isinstance(rec["invoice"], str) or not rec["invoice"]:
        raise ValueError("invoice must be a text")
    _whole(rec["part"], "part", 1)
    if rec["cancels"] is not None:
        _whole(rec["cancels"], "cancels", 1)
        if rec["cancels"] >= number:
            raise ValueError("it cancels entry %d, which is not an earlier entry" % rec["cancels"])
    if rec["reference"] is not None and not isinstance(rec["reference"], str):
        raise ValueError("reference must be a text or null")
    return Payment(id=number, on=day, amount_minor=rec["amount_minor"], currency=rec["currency"],
                   charges_minor=rec["charges_minor"], reference=rec["reference"], invoice=rec["invoice"],
                   part=rec["part"], cancels=rec["cancels"])


def _cancelled(entries: List[Payment]) -> set:
    return {e.cancels for e in entries if e.cancels is not None}


def payments(data_dir, sid: str) -> List[Payment]:
    """Every entry of the shipment's payments log in the order recorded, corrections and cancelled ones too; ``[]`` before
    the first. A damaged file is ``E_LOG_CORRUPT``, never a crash."""
    path = _log_path(data_dir, sid)
    with held(data_dir, sid):
        if not path.is_file():
            return []
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ReceivablesError("E_LOG_CORRUPT", "%s of shipment %r cannot be read: %s" % (PAYMENTS_FILE, sid, exc))
    if not text:
        return []
    if not text.endswith("\n"):
        raise ReceivablesError("E_LOG_CORRUPT", "%s of shipment %r ends in the middle of an entry" % (PAYMENTS_FILE, sid))
    entries: List[Payment] = []
    for number, raw in enumerate(text[:-1].split("\n"), start=1):
        try:
            entry = _payment_from(json.loads(raw), number)
            if entry.cancels is not None:
                target = entries[entry.cancels - 1]
                if target.cancels is not None or target.id in _cancelled(entries):
                    raise ValueError("it cancels entry %d, which is a correction or already cancelled" % entry.cancels)
        except (ValueError, TypeError, KeyError, IndexError, RecursionError) as exc:
            raise ReceivablesError("E_LOG_CORRUPT", "%s of shipment %r, line %d: %s" % (PAYMENTS_FILE, sid, number, exc))
        entries.append(entry)
    return entries


def active_payments(entries: List[Payment]) -> List[Payment]:
    """The payments that count: not a correction entry, and not taken back by one."""
    gone = _cancelled(entries)
    return [e for e in entries if e.cancels is None and e.id not in gone]


def _find_invoice(s: shipment_mod.Shipment, number: str) -> Invoice:
    found, issues, conflicted = _scan(s)
    if number in conflicted:
        message = next(i.message for i in issues if i.code == "E_INVOICE_CONFLICT" and ("number %s " % number) in i.message)
        raise ReceivablesError("E_INVOICE_CONFLICT", message)
    for inv in found:
        if inv.number == number:
            return inv
    raise _payment_invalid("shipment %r has no linked commercial invoice %r (link it with shipment link)" % (s.id, number))


def _before_invoice_warns(part: TermPart, invoice: Invoice) -> bool:
    """An early payment is the normal case for a part due before shipment, and for a dated part due before the invoice;
    for any other part it is odd enough to mention (C14)."""
    if part.due == "before_shipment":
        return False
    if _ISO_DATE.fullmatch(part.due) and part.due < invoice.date:
        return False
    return True


def record_payment(data_dir, sid: str, on, amount: Decimal, currency: Optional[str], invoice: Optional[str],
                   part: Optional[int], charges=None, reference: Optional[str] = None,
                   cancels: Optional[int] = None) -> Tuple[Payment, List[Issue]]:
    """Append one payment to ``payments.jsonl`` and return it with its warnings.

    The payment is checked against its invoice and part: a currency other than the invoice's is ``E_PAYMENT_CURRENCY``
    (never converted); an invoice that is not linked, a part the terms do not have, or terms not agreed yet are
    ``E_PAYMENT_INVALID``. Warnings: ``W_OVERPAID`` (the part's received total goes over its amount) and
    ``W_PAYMENT_BEFORE_INVOICE`` (dated before the invoice, on a part that is not due before shipment).

    With ``cancels=<id>`` the entry takes that earlier payment back: ``amount``, ``currency``, ``invoice`` and ``part``
    may be left ``None`` (they are copied from it) and when given must equal it; ``on`` is the day of the correction. A
    correction cannot be taken back; record the payment again instead."""
    day = _day(on, "the payment date", _payment_invalid)
    reference = _clean_reference(reference)
    path = _log_path(data_dir, sid)
    with held(data_dir, sid), FileLock(path):
        entries = payments(data_dir, sid)
        if cancels is not None:
            payment = _cancel_entry(entries, day, cancels, amount, currency, invoice, part, charges, reference)
            issues: List[Issue] = []
        else:
            payment, issues = _new_entry(data_dir, sid, entries, day, amount, currency, invoice, part, charges, reference)
        line = json.dumps(dataclasses.asdict(payment), ensure_ascii=False) + "\n"
        with open(path, "ab") as f:  # appended, never rewritten
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
    return payment, issues


def _cancel_entry(entries: List[Payment], day: date, cancels, amount, currency, invoice, part, charges,
                  reference) -> Payment:
    try:
        _whole(cancels, "cancels", 1)
    except ValueError as exc:
        raise _payment_invalid(str(exc))
    target = next((e for e in entries if e.id == cancels), None)
    if target is None:
        raise _payment_invalid("there is no entry %d to cancel" % cancels)
    if target.cancels is not None:
        raise _payment_invalid("entry %d is itself a correction; record the payment again instead" % cancels)
    if target.id in _cancelled(entries):
        raise _payment_invalid("entry %d is already cancelled" % cancels)
    if charges is not None:
        raise _payment_invalid("a correction takes no charges; they are those of entry %d" % cancels)
    given = {"invoice": invoice, "part": part, "currency": currency}
    for name, value in given.items():
        if value is not None and value != getattr(target, name):
            raise _payment_invalid("entry %d is %s %r, not %r" % (cancels, name, getattr(target, name), value))
    if amount is not None:
        minor = _minor(amount, target.currency)
        if minor != target.amount_minor:
            raise _payment_invalid("entry %d is %s %s, not %s" % (
                cancels, money.format_minor(target.amount_minor, target.currency, "en"), target.currency, amount))
    return Payment(id=len(entries) + 1, on=day.isoformat(), amount_minor=target.amount_minor, currency=target.currency,
                   charges_minor=None, reference=reference, invoice=target.invoice, part=target.part, cancels=cancels)


def _minor(amount, currency: str) -> int:
    try:
        value = docmodel.parse_decimal(amount, "amount")
        if value is None:
            raise ValueError("amount is missing")
        return money.to_minor(value, currency)
    except (ValueError, ArithmeticError) as exc:
        raise _payment_invalid(str(exc))


def _new_entry(data_dir, sid: str, entries: List[Payment], day: date, amount, currency, invoice, part, charges,
               reference) -> Tuple[Payment, List[Issue]]:
    if not isinstance(invoice, str) or not invoice.strip():
        raise _payment_invalid("a payment names its invoice number")
    if isinstance(part, bool) or not isinstance(part, int) or part < 1:
        raise _payment_invalid("a payment names its part, a whole number from 1, not %r" % (part,))
    s = shipment_mod.load(data_dir, sid)
    inv = _find_invoice(s, invoice)
    if currency != inv.currency:
        raise ReceivablesError("E_PAYMENT_CURRENCY", "the payment is in %r but invoice %s is in %s; Caravan never converts "
                               "a payment silently (record it in %s, or ask the buyer's bank)"
                               % (currency, inv.number, inv.currency, inv.currency))
    parts = terms_for(data_dir, sid, inv.number)
    if parts is None:
        raise _payment_invalid("no payment terms are agreed for invoice %s (run pay terms first)" % inv.number)
    if part > len(parts):
        raise _payment_invalid("invoice %s has %d part(s), not a part %d" % (inv.number, len(parts), part))
    minor = _minor(amount, inv.currency)
    if minor < 1:
        raise _payment_invalid("the amount must be above 0")
    charges_minor = None
    if charges is not None:
        charges_minor = _minor(charges, inv.currency)
        if charges_minor < 0:
            raise _payment_invalid("charges cannot be negative")
    term = parts[part - 1]
    issues: List[Issue] = []
    if day.isoformat() < inv.date and _before_invoice_warns(term, inv):
        issues.append(Issue("W_PAYMENT_BEFORE_INVOICE", "warning", "the payment is dated %s, before invoice %s of %s, and "
                            "part %d is not due before shipment; check the date" % (day.isoformat(), inv.number, inv.date,
                                                                                     part)))
    due = split(inv.total_minor, parts)[part - 1]
    received = sum(p.amount_minor for p in active_payments(entries) if p.invoice == inv.number and p.part == part)
    over = received + minor - due
    if over > 0:
        issues.append(Issue("W_OVERPAID", "warning", "part %d of invoice %s is %s %s; with this payment %s %s is received, "
                            "so it is overpaid %s %s" % (
                                part, inv.number, money.format_minor(due, inv.currency, "en"), inv.currency,
                                money.format_minor(received + minor, inv.currency, "en"), inv.currency,
                                money.format_minor(over, inv.currency, "en"), inv.currency)))
    payment = Payment(id=len(entries) + 1, on=day.isoformat(), amount_minor=minor, currency=inv.currency,
                      charges_minor=charges_minor, reference=reference, invoice=inv.number, part=part, cancels=None)
    return payment, issues


def payment_to_dict(p: Payment) -> Dict[str, Any]:
    return dataclasses.asdict(p)


# ------------------------------------------------------------------ status, ageing and exposure (Task 20b)
BUCKETS = ("not_due", "1-30", "31-60", "61-90", "over_90")
NOT_KNOWN = "not_known_yet"
_SHIPPED_EVENTS = ("picked_up", "departed")


def shipped_on(entries: List[statuslog.Entry]) -> Optional[date]:
    """The earliest day the goods were picked up or departed, from the status log, a cancelled entry left out; ``None``
    while neither is recorded."""
    gone = {e.cancels for e in entries if e.event == "cancel"}
    days = [e.on for e in entries if e.event in _SHIPPED_EVENTS and e.id not in gone]
    return date.fromisoformat(min(days)) if days else None


def home_currency_issues(data_dir) -> Tuple[Optional[str], List[Issue]]:
    """(the currency the exporter keeps books in, issues): the profile's ``home_currency``, else the origin pack's
    currency, else ``None`` (no profile, no pack, or a pack whose currency is still to confirm). A ``company.json`` that is
    there but cannot be read gives ``W_PROFILE_UNREADABLE``, so the fallback to the pack is never silent."""
    from . import profile as profile_mod, seller
    issues: List[Issue] = []
    path = Path(data_dir) / "company.json"
    try:
        home = profile_mod.load_profile(Path(data_dir)).home_currency
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        home = None
        if path.is_file():
            issues.append(Issue("W_PROFILE_UNREADABLE", "warning", "company.json cannot be read (%s), so its home currency "
                                "is not known; the origin pack's currency is used if there is one. Fix the profile"
                                % exc))
    if home:
        return home, issues
    pack = seller.origin_pack(data_dir)
    return (pack.currency if pack is not None else None), issues


def home_currency(data_dir) -> Optional[str]:
    """``home_currency_issues`` without the issues."""
    return home_currency_issues(data_dir)[0]


def pick_table(data_dir, s: shipment_mod.Shipment, as_of: date, home: Optional[str]) -> Optional["fx.RateTable"]:
    """The saved rate table the exposure uses: the newest with ``rate_date <= as_of`` that converts the first invoice
    currency that is not the home currency. ``None`` when there is none (or nothing to convert)."""
    if home is None:
        return None
    found, _ = invoices(s)
    for cur in sorted({i.currency for i in found} - {home}):
        return fx.latest_table(data_dir, cur, home, as_of)
    return None


def _bucket(late: int) -> str:
    if late <= 0:
        return "not_due"
    return "1-30" if late <= 30 else "31-60" if late <= 60 else "61-90" if late <= 90 else "over_90"


def _due_date(term: TermPart, inv: Invoice, s: shipment_mod.Shipment, shipped: Optional[date],
              docs: Optional[str]) -> Tuple[Optional[date], Optional[str]]:
    """(the day the part falls due, None) or (None, what is missing)."""
    from datetime import timedelta
    due = term.due
    if _ISO_DATE.fullmatch(due):
        return date.fromisoformat(due), None
    if due == "before_shipment":
        return date.fromisoformat(str(s.shipment_date)), None
    if due == "against_documents":
        return (date.fromisoformat(docs), None) if docs else (None, "documents_date")
    n_text, _, base = due.partition("_days_after_")
    n = int(n_text)
    if base == "invoice":
        return date.fromisoformat(inv.date) + timedelta(days=n), None
    if base == "shipment":
        return (shipped + timedelta(days=n), None) if shipped else (None, "shipped_on")
    return (date.fromisoformat(docs) + timedelta(days=n), None) if docs else (None, "documents_date")


_LOAD = object()  # status(): read the origin pack from the data folder


def status(data_dir, s: shipment_mod.Shipment, as_of: date, table: Optional["fx.RateTable"], home: Optional[str],
           shift: Optional[Decimal] = None, pack=_LOAD) -> dict:
    """What is owed, part by part, as of ``as_of``.

    ``parts``: invoice, part, due (the term as agreed), due_date (``None`` while not known), currency, amount_minor,
    received_minor, open_minor (never negative), overpaid_minor, charges_minor (what banks kept; never counted as
    received), days_late (``None`` while not known or settled) and bucket (``not_due``, ``1-30``, ``31-60``, ``61-90``,
    ``over_90``; ``not_known_yet`` while the due date is not known; ``None`` once settled). A short payment stays open:
    there is no write-off. ``totals`` is per currency. ``exposure`` is the open amounts converted to ``home`` at
    ``table`` (a ``shift`` percent moves it both ways), or the text ``"not converted"``: never 0. ``proceeds`` is the
    export-proceeds deadline of each linked invoice (see ``proceeds``), from the origin pack (``pack``: the seller's, read
    from ``data_dir`` unless given, ``None`` for generic origin mode)."""
    found, issues, conflicted = _scan(s)
    entries = statuslog.load(data_dir, s.id)
    shipped = shipped_on(entries)
    docs = documents_date(data_dir, s.id)
    paid = active_payments(payments(data_dir, s.id))
    known = {i.number for i in found}
    for p in paid:
        if p.invoice not in known and p.invoice not in conflicted:
            issues.append(Issue("W_PAYMENT_ORPHAN", "warning", "a payment of %s %s names invoice %s, which is not a linked "
                                "commercial invoice now, so it is not counted" % (
                                    money.format_minor(p.amount_minor, p.currency, "en"), p.currency, p.invoice)))
    rows: List[dict] = []
    for inv in found:
        terms = terms_for(data_dir, s.id, inv.number)
        if terms is None:
            issues.append(Issue("W_TERMS_MISSING", "warning", "no payment terms are agreed for invoice %s (pay terms), so "
                                "it is not aged" % inv.number))
            continue
        for term, amount in zip(terms, split(inv.total_minor, terms)):
            mine = [p for p in paid if p.invoice == inv.number and p.part == term.part]
            received = sum(p.amount_minor for p in mine)
            charges = [p.charges_minor for p in mine if p.charges_minor is not None]
            open_minor, over = max(0, amount - received), max(0, received - amount)
            due_day, missing = _due_date(term, inv, s, shipped, docs)
            if open_minor == 0:
                late, bucket = None, None
            elif due_day is None:
                late, bucket = None, NOT_KNOWN
            else:
                late = max(0, (as_of - due_day).days)
                bucket = _bucket((as_of - due_day).days)
            rows.append({"invoice": inv.number, "part": term.part, "due": term.due, "due_missing": missing,
                         "due_date": None if due_day is None else due_day.isoformat(), "currency": inv.currency,
                         "amount_minor": amount, "received_minor": received, "open_minor": open_minor,
                         "overpaid_minor": over, "charges_minor": sum(charges) if charges else None,
                         "charges_unrecorded": [p.id for p in mine if p.charges_minor is None],
                         "days_late": late, "bucket": bucket})
    totals: Dict[str, Dict[str, int]] = {}
    for r in rows:
        t = totals.setdefault(r["currency"], {"amount_minor": 0, "received_minor": 0, "open_minor": 0,
                                              "overpaid_minor": 0, "charges_minor": None, "charges_unrecorded": []})
        for k in ("amount_minor", "received_minor", "open_minor", "overpaid_minor"):
            t[k] += r[k]
        if r["charges_minor"] is not None:  # null until some payment records its charges; then the known ones
            t["charges_minor"] = (t["charges_minor"] or 0) + r["charges_minor"]
        t["charges_unrecorded"].extend(r["charges_unrecorded"])
    exposure = _exposure(totals, table, home, as_of, shift, issues)
    blocks = _proceeds_blocks(data_dir, found, entries, paid, as_of, pack, issues)
    return {"parts": rows, "totals": totals, "exposure": exposure, "proceeds": blocks, "issues": issues}


# ------------------------------------------------------------------ the export-proceeds deadline (Task 21)
_START_EVENT = {"export_date": "export_cleared", "customs_exit": "border_crossed"}
PROCEEDS_WARN_DAYS = 30


def export_date(entries: List[statuslog.Entry], counted_from: str, invoice: Invoice) -> Optional[date]:
    """The day the proceeds deadline is counted from, or ``None`` while it is not recorded: ``export_date`` is the status
    log's ``export_cleared`` (the day the export declaration closed), ``customs_exit`` its ``border_crossed``,
    ``invoice_date`` the invoice's own date. The earliest entry that is not cancelled counts."""
    if counted_from == "invoice_date":
        return date.fromisoformat(invoice.date)
    event = _START_EVENT.get(counted_from)
    gone = {e.cancels for e in entries if e.event == "cancel"}
    days = [e.on for e in entries if e.event == event and e.id not in gone]
    return date.fromisoformat(min(days)) if days else None


def _proceeds_out(status_: str, key: str, args: dict, issues, deadline=None, days_left=None, rule=None) -> dict:
    from .labels import label
    text = label(key, "en").format(**args)
    out = {"status": status_, "deadline": deadline, "days_left": days_left, "text": text, "text_key": key,
           "text_args": args, "issues": issues}
    if rule is not None:
        out.update({"days": rule.days, "counted_from": rule.counted_from, "to_confirm": rule.to_confirm})
    return out


def proceeds(pack: Optional["packs.Pack"], seller_cc: Optional[str], invoice: Invoice, start: Optional[date],
             received_minor: int, as_of: date) -> dict:
    """The export-proceeds deadline of one invoice, as of ``as_of``.

    ``status``: ``nothing_recorded`` (generic origin mode, or the pack has no proceeds rule: said, never "no deadline"),
    ``not_known_yet`` (the start day is not recorded: never a guessed date), ``open`` or ``settled`` (the invoice's total
    is received). ``deadline`` is ISO text; ``days_left`` is negative once passed. ``W_PROCEEDS_SOON`` from 30 days before
    the deadline while money is open, ``W_PROCEEDS_PASSED`` after it; a ``to_confirm`` rule adds ``W_PACK_TO_CONFIRM``."""
    from datetime import timedelta
    rule = packs.proceeds_rule(pack) if pack is not None else None
    if rule is None:
        if seller_cc is None:
            return _proceeds_out("nothing_recorded", "rc_pr_nothing_generic", {}, [])
        if pack is None:  # a country is known but no pack is installed: no pack was searched for a row
            return _proceeds_out("nothing_recorded", "rc_pr_no_pack", {"cc": seller_cc}, [])
        return _proceeds_out("nothing_recorded", "rc_pr_nothing_recorded",
                             {"cc": seller_cc or pack.country}, [])
    issues: List[Issue] = []
    mark = " " + packs.TO_CONFIRM_MARK if rule.to_confirm else ""
    if rule.to_confirm:
        issues.append(packs.confirm_issue(pack, "the export-proceeds deadline"))
    if start is None:
        event = _START_EVENT.get(rule.counted_from, rule.counted_from)
        return _proceeds_out("not_known_yet", "rc_pr_not_known_yet", {"event": event, "mark": mark}, issues, rule=rule)
    deadline = start + timedelta(days=rule.days)
    left = (deadline - as_of).days
    args = {"deadline": deadline.isoformat(), "days_left": left, "late": -left, "mark": mark}
    if received_minor >= invoice.total_minor:
        return _proceeds_out("settled", "rc_pr_settled", args, issues, deadline.isoformat(), left, rule)
    if left < 0:
        issues.append(Issue("W_PROCEEDS_PASSED", "warning", "the export-proceeds deadline of invoice %s passed on %s (%d "
                            "%s ago) and money is still open: bring the proceeds in or ask your bank or accountant "
                            "about an extension" % (invoice.number, deadline.isoformat(), -left,
                                                    "day" if left == -1 else "days")))
        key = "rc_pr_passed_1" if left == -1 else "rc_pr_passed"
    else:
        if left <= PROCEEDS_WARN_DAYS:
            issues.append(Issue("W_PROCEEDS_SOON", "warning", "the export-proceeds deadline of invoice %s is %s, %d %s "
                                "left, and money is still open" % (invoice.number, deadline.isoformat(), left,
                                                                   "day" if left == 1 else "days")))
        key = "rc_pr_open_1" if left == 1 else "rc_pr_open"
    return _proceeds_out("open", key, args, issues, deadline.isoformat(), left, rule)


def _proceeds_blocks(data_dir, found: List[Invoice], entries, paid, as_of: date, pack, issues: List[Issue]) -> List[dict]:
    from . import seller
    if pack is _LOAD:
        pack = seller.origin_pack(data_dir)
    cc = seller.country(data_dir)[0]
    blocks, confirm_said = [], False
    for inv in found:
        rule = packs.proceeds_rule(pack) if pack is not None else None
        start = None if rule is None else export_date(entries, rule.counted_from, inv)
        got = sum(p.amount_minor for p in paid if p.invoice == inv.number)
        block = proceeds(pack, cc, inv, start, got, as_of)
        for i in block["issues"]:
            if i.code == "W_PACK_TO_CONFIRM":
                if confirm_said:
                    continue
                confirm_said = True
            issues.append(i)
        block["invoice"] = inv.number
        block["start"] = None if start is None else start.isoformat()
        block["rule_text"] = None if rule is None else rule.text
        blocks.append(block)
    return blocks


def proceeds_text(block: dict, lang: str) -> str:
    """The block's one-line text in ``lang`` (the English text is in ``block["text"]``)."""
    from .labels import label
    return label(block["text_key"], lang).format(**block["text_args"])


def _exposure(totals, table, home, as_of: date, shift: Optional[Decimal], issues: List[Issue]):
    open_by = {c: t["open_minor"] for c, t in totals.items() if t["open_minor"] > 0}
    if not open_by:
        return "nothing open"
    if home is None:
        issues.append(Issue("W_HOME_CURRENCY_UNKNOWN", "warning", "no home currency is known (set home_currency in the "
                            "profile), so the open amounts are not converted"))
        return "not converted"
    need = [c for c in open_by if c != home]
    if need and table is None:
        issues.append(Issue("W_NO_RATE_TABLE", "warning", "no saved rate table with a rate date on or before %s converts %s "
                            "to %s (give --rates, or fetch one), so the open amounts are not converted"
                            % (as_of.isoformat(), ", ".join(need), home)))
        return "not converted"
    by: Dict[str, dict] = {}
    try:
        for cur, minor in sorted(open_by.items()):
            if cur == home:
                by[cur] = {"open_minor": minor, "converted_minor": minor, "rate": "1"}
            else:
                by[cur] = {"open_minor": minor, "converted_minor": fx.convert(minor, cur, home, table),
                           "rate": fx.rate_text(table, cur, home)}
    except fx.RateMissing as exc:
        issues.append(Issue("W_NO_RATE_TABLE", "warning", "the rate table has no rate for %s to %s, so the open amounts are "
                            "not converted" % (exc.frm, exc.to)))
        return "not converted"
    total = sum(v["converted_minor"] for v in by.values())
    out = {"home": home, "converted_minor": total, "by_currency": by, "rate_date": None, "rate_source": None}
    if table is not None and need:
        out["rate_date"], out["rate_source"] = table.rate_date, table.source
        warn = fx.rate_age_issue(table, as_of)
        if warn is not None:
            issues.append(warn)
    if shift is not None:
        move = int(fx._half_up(Fraction(total) * Fraction(shift) / 100))
        out.update({"shift_percent": format(shift, "f"), "plus_minor": total + move, "minus_minor": total - move,
                    "shift_minor": move})
    return out


def _fmt(minor: int, cur: str, lang: str) -> str:
    return money.format_minor(minor, cur, lang)


def sheet(result: dict, s: shipment_mod.Shipment, langs, as_of: date) -> "sheets.Sheet":
    """The receivables sheet (a workings sheet: no brand, never in documents/). Strings only; read back by ``sheets.write``."""
    lang = list(langs)[0]
    from .labels import label
    rows = []
    for r in result["parts"]:
        cur = r["currency"]
        remark = []
        if r["overpaid_minor"]:
            remark.append("%s %s" % (label("rc_overpaid", lang), _fmt(r["overpaid_minor"], cur, lang)))
        if r["charges_minor"] is not None:
            remark.append("%s %s" % (label("rc_charges", lang), _fmt(r["charges_minor"], cur, lang)))
            if r["charges_unrecorded"]:
                remark.append("%s %s" % (label("rc_charges_unrecorded", lang),
                                         ", ".join(str(i) for i in r["charges_unrecorded"])))
        if r["due_missing"]:
            remark.append(label("rc_missing_" + r["due_missing"], lang))
        due = label("rc_due_" + r["due"], lang) if r["due"] in FIXED_DUES else r["due"]
        bucket = None if r["bucket"] is None else label("rc_b_" + r["bucket"], lang)
        rows.append({"invoice": r["invoice"], "part": str(r["part"]), "due": due, "due_date": r["due_date"],
                     "currency": cur, "amount": _fmt(r["amount_minor"], cur, lang),
                     "received": _fmt(r["received_minor"], cur, lang), "open": _fmt(r["open_minor"], cur, lang),
                     "days_late": None if r["days_late"] is None else str(r["days_late"]), "bucket": bucket,
                     "remark": "; ".join(remark) or None})
    cols = [sheets.Column(k, "rc_c_" + k) for k in ("invoice", "part", "due", "due_date", "currency", "amount", "received",
                                                    "open", "days_late", "bucket", "remark")]
    total_rows = [{"currency": c, "amount": _fmt(t["amount_minor"], c, lang), "received": _fmt(t["received_minor"], c, lang),
                   "open": _fmt(t["open_minor"], c, lang), "overpaid": _fmt(t["overpaid_minor"], c, lang)}
                  for c, t in sorted(result["totals"].items())]
    tcols = [sheets.Column(k, "rc_c_" + k) for k in ("currency", "amount", "received", "open", "overpaid")]
    pr_rows = [{"invoice": b["invoice"], "deadline": b["deadline"], "days_left": None if b["status"] != "open"
                else str(b["days_left"]), "text": proceeds_text(b, lang)} for b in result["proceeds"]]
    pcols = [sheets.Column(k, "rc_c_" + k) for k in ("invoice", "deadline", "days_left", "text")]
    pr_notes = []
    for b in result["proceeds"][:1]:
        if b["rule_text"]:
            pr_notes.append(b["rule_text"].get(lang) or b["rule_text"].get("en") or "")
    exp = result["exposure"]
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "cmp_as_of", as_of.isoformat())]
    if isinstance(exp, dict):
        fields.append(sheets.Field("exposure", "rc_exposure", "%s %s" % (_fmt(exp["converted_minor"], exp["home"], lang),
                                                                          exp["home"])))
        if exp["rate_date"]:
            fields.append(sheets.Field("rate_date", "rc_rate_date", "%s (%s)" % (exp["rate_date"], exp["rate_source"])))
        if "shift_percent" in exp:
            fields.append(sheets.Field("shift_up", "rc_shift_up", "%s %s" % (_fmt(exp["plus_minor"], exp["home"], lang), exp["home"])))
            fields.append(sheets.Field("shift_down", "rc_shift_down", "%s %s" % (_fmt(exp["minus_minor"], exp["home"], lang), exp["home"])))
    else:
        fields.append(sheets.Field("exposure", "rc_exposure", label("rc_" + exp.replace(" ", "_"), lang)))
    return sheets.Sheet(kind="receivables", title="rc_title", langs=list(langs), issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=fields,
                        tables=[sheets.Table("parts", "rc_parts", cols, rows),
                                sheets.Table("totals", "rc_totals", tcols, total_rows)]
                        + ([sheets.Table("proceeds", "rc_proceeds", pcols, pr_rows)] if pr_rows else []),
                        notes=[i.message for i in result["issues"]] + [n for n in pr_notes if n])
