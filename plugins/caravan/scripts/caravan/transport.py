"""Transport data sheets: the booking data sheet for the chosen forwarder (design 6.8; later tasks add the CMR,
bill-of-lading and origin data).

The sheet is data for the forwarder's own booking, marked "BOOKING DATA - NOT A BOOKING" and unnumbered. It carries the
user's brand and never a price: goods, places, dates and cargo figures only. Caravan books nothing."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import countries, docmodel, freight, incoterms, packs, sheets, sourcing
from .contacts import Contact
from .docmodel import DocInput, Party
from .issues import Issue
from .labels import bilingual
from .profile import Profile
from .render_html import dmy
from .shipment import Shipment
from .statuslog import STAGES  # noqa: F401  (the stages of a status log, also reached from here)

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_LANGS = ("en", "tr", "ru")
_PARTY_KEYS = ("name", "address_lines", "country", "tax_id")


class TransportError(Exception):
    """A transport sheet cannot be made; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> TransportError:
    return TransportError("E_BOOKING_INVALID", message)


# ------------------------------------------------------------------ text and dates the user gives
def clean_text(value, name: str, multiline: bool = False, limit: int = 500) -> str:
    """``value`` stripped: a text that is not blank, not longer than ``limit``, with no control character (a newline is
    allowed when ``multiline``), no lone surrogate and no U+FFFE / U+FFFF. Anything else is ``E_BOOKING_INVALID``."""
    if not isinstance(value, str):
        raise _invalid("%s must be a text, not %r" % (name, value))
    value = value.replace("\r\n", "\n").replace("\r", "\n").strip() if multiline else value.strip()
    if not value:
        raise _invalid("%s cannot be blank (leave it out for nothing)" % name)
    if len(value) > limit:
        raise _invalid("%s is longer than %d characters" % (name, limit))
    for ch in value:
        if (unicodedata.category(ch) in ("Cc", "Cs") and not (multiline and ch == "\n")) or ch in "￾￿":
            raise _invalid("%s holds a character that a sheet cannot store (%r)" % (name, ch))
    return value


def party_from_dict(data) -> Party:
    """A party (the notify party) from ``{"name", "address_lines", "country", "tax_id"}``; name and country are needed."""
    if not isinstance(data, dict):
        raise _invalid("a party must be a JSON object with a name and a country")
    unknown = sorted(str(k) for k in set(data) - set(_PARTY_KEYS))
    if unknown:
        raise _invalid("a party has no field %s (only %s)" % (", ".join(unknown), ", ".join(_PARTY_KEYS)))
    lines = data.get("address_lines", [])
    if not isinstance(lines, list):
        raise _invalid("address_lines must be a list of texts, not %r" % (lines,))
    tax_id = data.get("tax_id")
    return Party(name=clean_text(data.get("name"), "name", limit=200),
                 address_lines=[clean_text(x, "address line", limit=200) for x in lines],
                 country=clean_text(data.get("country"), "country", limit=60),
                 tax_id=None if tax_id is None else clean_text(tax_id, "tax_id", limit=60))


def _day(value, name: str) -> date:
    if isinstance(value, datetime):
        raise _invalid("%s must be a date, not a date and time" % name)
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise _invalid("%s must be a date as YYYY-MM-DD, got %r" % (name, value))


# ------------------------------------------------------------------ the booking data sheet
def document_references(s: Shipment) -> Tuple[List[str], List[Issue]]:
    """The numbers of the documents the shipment is linked to (the proforma or quotation id, the legal invoice number
    when there is one); a document that cannot be read is a warning, not a stop."""
    refs: List[str] = []
    issues: List[Issue] = []
    for path in s.linked_docs:
        try:
            doc = docmodel.load_doc_input(Path(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            issues.append(Issue("W_REFERENCE_UNREADABLE", "warning", 'the linked document "%s" cannot be read, so its number '
                                "is not on the sheet: %s" % (Path(path).name, exc)))
            continue
        for ref in [doc.doc_id] + ([doc.legal_invoice.number] if doc.legal_invoice else []):
            if ref not in refs:
                refs.append(ref)
    return refs, issues


def _kg(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None or value <= 0 else format(value, "f")


def _line_cbm(text: Optional[str], no: int) -> Optional[str]:
    if text is None:
        return None
    try:
        volume = Decimal(text)
        if not volume.is_finite():
            raise ValueError(text)
        return None if volume <= 0 else format(volume, "f")
    except (ArithmeticError, ValueError, TypeError):
        raise _invalid("the volume stored for line %d (%r) is not a number" % (no, text))


def _contact_text(contact: Optional[Contact]) -> Optional[str]:
    if contact is None:
        return None
    return " / ".join(x for x in (contact.contact_person, contact.phone, contact.email) if x) or None


def _pickup_contact(point: freight.Pickup, s: Shipment, supplier_award: Optional[dict],
                    contacts: Dict[str, Contact]) -> Optional[str]:
    """The supplier's contact for a pickup at the supplier; a loading place the user named has none on file."""
    if any(ln.loading_place for ln in s.lines if ln.no in point.line_nos):
        return None
    awarded = (supplier_award or {}).get("lines", {})
    suppliers = {awarded[str(n)]["supplier"] for n in point.line_nos if str(n) in awarded and not awarded[str(n)].get("stale")}
    return _contact_text(contacts.get(next(iter(suppliers)))) if len(suppliers) == 1 else None


def _party_text(name: str, address_lines: Iterable[str], country: str) -> str:
    return ", ".join([name] + list(address_lines) + [country])


def _no_surrogate(sheet: sheets.Sheet) -> None:
    """A lone surrogate cannot be written to either file; stored text that holds one is refused with a code."""
    values = [f.value for f in sheet.fields] + [v for t in sheet.tables for row in t.rows for v in row.values()] + sheet.notes
    for value in values:
        if isinstance(value, str) and any(unicodedata.category(ch) == "Cs" for ch in value):
            raise TransportError("E_SHEET_INVALID", "a value of the sheet holds a lone surrogate, which a sheet cannot "
                                 "store (a name, an address or a place stored with a broken character)")


def booking_sheet(s: Shipment, profile: Profile, supplier_award: Optional[dict], freight_award: Optional[dict],
                  contacts: Dict[str, Contact], replies: Iterable[sourcing.Reply], langs: List[str], issue_date,
                  notify: Optional[Party] = None, marks: Optional[str] = None, order_date=None,
                  references: Optional[List[str]] = None) -> sheets.Sheet:
    """The booking data for the forwarder the user awarded (``freight_award``), without number.

    Shipper is ``profile`` and consignee the shipment's buyer ("to confirm" when there is none). The pickups come from
    the supplier award and the replies (``freight.pickups``); their ready dates count from ``order_date`` (default
    ``issue_date``). The cargo lines carry HS code, packages, net and gross kg and CBM, and the cargo totals those of the
    freight request; a figure that is missing or 0 is "to confirm", never a number. Freight is ``prepaid`` when the
    Incoterms rule has the seller pay the main carriage, else ``collect``. ``references`` are the document numbers (see
    ``document_references``); the forwarder's reply id is the quote reference. Without a freight award: ``E_NO_FREIGHT_AWARD``.
    No price of any kind is read."""
    if freight_award is None:
        raise TransportError("E_NO_FREIGHT_AWARD", "shipment %r has no freight award: award a forwarder first "
                             "(freight award)" % s.id)
    forwarder_id, reply_id = freight_award.get("forwarder"), freight_award.get("reply")
    if not isinstance(forwarder_id, str) or not isinstance(reply_id, str):
        raise _invalid("the freight award of shipment %r names no forwarder or reply" % s.id)
    if s.mode not in freight.MODES:
        raise TransportError("E_MODE_NOT_COVERED", "shipment %r goes by %s; booking data covers road and sea only"
                             % (s.id, s.mode))
    if not isinstance(langs, list) or not 1 <= len(langs) <= 2 or any(x not in _LANGS for x in langs):
        raise _invalid("langs must be one or two of %s, not %r" % (", ".join(_LANGS), langs))
    issue = _day(issue_date, "issue_date")
    order = issue if order_date is None else _day(order_date, "order_date")
    if notify is not None:
        if not isinstance(notify, Party):
            raise _invalid("the notify party must be a party, not %r" % (notify,))
        notify = party_from_dict({"name": notify.name, "address_lines": notify.address_lines, "country": notify.country,
                                  "tax_id": notify.tax_id})
    if marks is not None:
        marks = clean_text(marks, "marks", multiline=True)
    try:
        prepaid = incoterms.includes(s.rule, "main_carriage")
    except ValueError as exc:
        raise _invalid("shipment %r: %s" % (s.id, exc))

    tbc = bilingual("frq_to_confirm", langs)
    try:
        replies = list(replies)
        figures = freight.cargo(s, supplier_award, replies)
        points = freight.pickups(s, supplier_award, replies, contacts, order)
        lines = sorted(s.lines, key=lambda x: x.no)
        cargo_rows = [{"no": str(ln.no), "description": ln.description, "hs_code": ln.hs_code,
                       "boxes": None if isinstance(ln.boxes, bool) or ln.boxes is None or ln.boxes <= 0 else str(ln.boxes),
                       "kind": ln.package_kind or tbc,
                       "net": _kg(ln.net_kg), "gross": _kg(ln.gross_kg), "cbm": _line_cbm(ln.cbm, ln.no)} for ln in lines]
        pickup_rows = [{"pickup": p.label or tbc, "address": "\n".join(p.address_lines) or None,
                        "contact": _pickup_contact(p, s, supplier_award, contacts),
                        "ready": tbc if p.ready_date is None else dmy(p.ready_date),
                        "lines": ", ".join(str(n) for n in p.line_nos)} for p in points]
    except ArithmeticError as exc:  # a corrupt decimal, or a date out of range
        raise _invalid("a figure of shipment %r cannot be worked out: %s" % (s.id, exc))

    forwarder = contacts.get(forwarder_id)
    forwarder_text = forwarder_id if forwarder is None else _party_text(forwarder.name, forwarder.address_lines,
                                                                        forwarder.country)

    def figure(value, unit="") -> str:
        return tbc if value is None else format(value, "f") + unit

    fields = [
        sheets.Field("forwarder", "frq_to", forwarder_text),
        sheets.Field("shipper", "bk_shipper", _party_text(profile.name, profile.address_lines, profile.country)),
        sheets.Field("consignee", "bk_consignee", tbc if s.buyer is None else _party_text(
            s.buyer.name, s.buyer.address_lines, s.buyer.country)),
        sheets.Field("notify", "bk_notify", None if notify is None else _party_text(
            notify.name, notify.address_lines, notify.country)),
        sheets.Field("mode", "frq_mode", bilingual("frq_mode_" + s.mode, langs)),
        sheets.Field("terms", "bk_terms", "%s %s, %s" % (s.rule, s.named_place, s.destination)),
        sheets.Field("freight", "bk_freight", bilingual("bk_prepaid" if prepaid else "bk_collect", langs)),
        sheets.Field("packages", "frq_packages", tbc if figures.packages is None else str(figures.packages)),
        sheets.Field("gross", "gross_weight", figure(figures.gross_kg)),
        sheets.Field("net", "net_weight", figure(figures.net_kg)),
        sheets.Field("cbm", "frq_cbm", figure(figures.cbm)),
        sheets.Field("marks", "bk_marks", marks),
        sheets.Field("references", "bk_references", "; ".join(references) if references else None),
        sheets.Field("quote_ref", "bk_quote_ref", reply_id)]
    cargo_table = sheets.Table("cargo", "bk_cargo", [
        sheets.Column("no", "no"), sheets.Column("description", "description"), sheets.Column("hs_code", "hs_code"),
        sheets.Column("boxes", "frq_packages"), sheets.Column("kind", "tp_package_kind"),
        sheets.Column("net", "net_weight"), sheets.Column("gross", "gross_weight"),
        sheets.Column("cbm", "frq_cbm")], cargo_rows)
    pickup_table = sheets.Table("pickups", "frq_pickups", [
        sheets.Column("pickup", "frq_pickup"), sheets.Column("address", "frq_address"), sheets.Column("contact", "bk_contact"),
        sheets.Column("ready", "frq_ready"), sheets.Column("lines", "frq_lines")], pickup_rows)
    sheet = sheets.Sheet(kind="booking", title="booking_data", langs=list(langs), issue_date=issue.isoformat(), number=None,
                         banner="booking_data_not_a_booking", fields=fields, tables=[pickup_table, cargo_table], notes=[])
    _no_surrogate(sheet)
    return sheet


def to_confirm(sheet: sheets.Sheet) -> List[str]:
    """The places of the sheet that still say "to confirm" (a field key, or ``table row N column``), in sheet order."""
    text = bilingual("frq_to_confirm", sheet.langs)
    found = [f.key for f in sheet.fields if f.value == text]
    for t in sheet.tables:
        for i, row in enumerate(t.rows):
            found += ["%s %d %s" % (t.key, i + 1, c.key) for c in t.columns if row.get(c.key) == text]
    return found


# ------------------------------------------------------------------ CMR, bill-of-lading and origin data (design 6.10)
# Each sheet is data for its issuer (a carrier, a shipping line, a chamber), unnumbered and marked so. They carry the user's
# brand, goods, parties, places and cargo figures, and never a price: none of the three needs the invoice value, so only the
# legal invoice's number and date are read from it. Everything country-specific (the certificate, its issuer, the
# preferential proofs) comes from the packs; this module names no country, chamber or document.
BL_TYPES = ("bill_of_lading", "sea_waybill")
CONSIGNEE_TYPES = ("named", "to_order", "to_order_of_shipper")
FREIGHT_TERMS = ("prepaid", "collect")
_CONTAINER = re.compile(r"[A-Z]{4}[0-9]{7}", re.ASCII)
_OPEN_POINT = re.compile(r"\[TO CONFIRM[\]:]")  # "[TO CONFIRM]" or "[TO CONFIRM: what]"


def _tinvalid(message: str) -> TransportError:
    return TransportError("E_TRANSPORT_INVALID", message)


def _ttext(value, name: str, multiline: bool = False, limit: int = 500) -> str:
    try:
        return clean_text(value, name, multiline=multiline, limit=limit)
    except TransportError as exc:
        raise _tinvalid(str(exc)) from None


def _tday(value, name: str) -> date:
    try:
        return _day(value, name)
    except TransportError as exc:
        raise _tinvalid(str(exc)) from None


def _check_langs(langs) -> None:
    if not isinstance(langs, list) or not 1 <= len(langs) <= 2 or any(x not in _LANGS for x in langs):
        raise _tinvalid("langs must be one or two of %s, not %r" % (", ".join(_LANGS), langs))


def _same(a: Optional[str], b: Optional[str]) -> bool:
    from .textfold import fold
    return " ".join(fold(a or "").split()) == " ".join(fold(b or "").split())


def _hs(value: Optional[str]) -> Optional[str]:
    return None if value is None else re.sub(r"[.\s]", "", value)


def _doc_name(doc: DocInput) -> str:
    return "the commercial invoice" if doc.kind == "commercial_invoice" else "the %s" % doc.kind.replace("_", " ")


def _volume(ln, tolerate: bool = False) -> Optional[str]:
    try:
        return _line_cbm(ln.cbm, ln.no)
    except TransportError:
        if tolerate:
            return None
        raise


def _total(values: List) -> Optional[Decimal]:
    """The sum when every value is known and the sum is above 0, else ``None`` (never 0)."""
    if not values or any(v is None for v in values):
        return None
    total = sum((Decimal(v) for v in values), Decimal(0))
    return total if total > 0 else None


def cross_check(s: Shipment, invoice: Optional[DocInput], packing: DocInput) -> List[Issue]:
    """The packing list against the invoice data (the proforma before the invoice exists) and against the shipment.

    Packages, gross and net kg, each line's HS code and the consignee must agree: a difference is ``E_TRANSPORT_MISMATCH``
    (an error), and so is an HS code present on one side only. Descriptions that differ give ``W_TRANSPORT_TEXT``. A volume that is not on every shipment line is
    ``W_TRANSPORT_VOLUME`` and a missing legal invoice ``W_TRANSPORT_PRELIMINARY``; both are warnings, never a block (design
    6.10 names neither the volume nor a missing invoice as a reason to stop). A package or weight figure missing on one
    side is not a difference; it is "to confirm" on the sheet."""
    issues: List[Issue] = []

    def err(message: str) -> None:
        issues.append(Issue("E_TRANSPORT_MISMATCH", "error", message))

    plines = {ln.no: ln for ln in packing.lines}
    others = []
    if invoice is not None:
        others.append((_doc_name(invoice), {ln.no: ln for ln in invoice.lines}, invoice.buyer))
    others.append(("the shipment", {ln.no: ln for ln in s.lines}, s.buyer))
    figures = (("boxes", "packages"), ("gross_kg", "gross kg"), ("net_kg", "net kg"))
    for name, other, buyer in others:
        if set(other) != set(plines):
            err("the packing list has lines %s, %s has lines %s" % (sorted(plines), name, sorted(other)))
        failed = set()
        for no in sorted(set(plines) & set(other)):
            p, o = plines[no], other[no]
            if p.hs_code is not None and o.hs_code is not None and _hs(p.hs_code) != _hs(o.hs_code):
                err("line %d: HS code %s on the packing list, %s on %s" % (no, p.hs_code, o.hs_code, name))
            elif (p.hs_code is None) != (o.hs_code is None):
                err("line %d: the HS code is on only one of the packing list and %s" % (no, name))
            for field_name, label_text in figures:
                a, b = getattr(p, field_name), getattr(o, field_name)
                if a is not None and b is not None and Decimal(a) != Decimal(b):
                    failed.add(field_name)
                    err("line %d: %s %s on the packing list, %s on %s" % (no, label_text, a, b, name))
            if p.description and o.description and not _same(p.description, o.description):
                issues.append(Issue("W_TRANSPORT_TEXT", "warning", "line %d: the description differs between the packing "
                                    "list (%r) and %s (%r)" % (no, p.description, name, o.description), no))
        for field_name, label_text in figures:
            a = _total([getattr(plines[n], field_name) for n in sorted(plines)])
            b = _total([getattr(other[n], field_name) for n in sorted(other)])
            if field_name not in failed and a is not None and b is not None and a != b:
                err("total %s: %s on the packing list, %s on %s" % (label_text, a, b, name))
        if buyer is not None and packing.buyer is not None and not _same(buyer.name, packing.buyer.name):
            err("the consignee is %r on the packing list and %r on %s" % (packing.buyer.name, buyer.name, name))
    if any(_volume(ln, tolerate=True) is None for ln in s.lines):
        issues.append(Issue("W_TRANSPORT_VOLUME", "warning", "the volume (CBM) is not known for every line of shipment %r, so "
                            "it is \"to confirm\" on the sheet (a warning, not a block)" % s.id))
    if invoice is None or invoice.legal_invoice is None:
        issues.append(Issue("W_TRANSPORT_PRELIMINARY", "warning", "there is no legal commercial invoice yet: the sheet is "
                            "preliminary and refers to the proforma"))
    return issues


@dataclass
class _Cargo:
    rows: List[dict]
    packages: Optional[int]
    gross: Optional[Decimal]
    net: Optional[Decimal]
    volume: Optional[Decimal]
    kind: Optional[str]
    goods: Optional[str]
    hs_text: Optional[str]
    refs: List[str]
    consignee: Optional[Party]
    preliminary_ref: Optional[str]  # set when the sheet rests on a proforma
    invoice_number: Optional[str]
    invoice_date: Optional[str]


def _prepare(s: Shipment, invoice: Optional[DocInput], packing: DocInput, langs, issue_date) -> Tuple[date, _Cargo]:
    _check_langs(langs)
    issue = _tday(issue_date, "issue_date")
    if invoice is not None and not isinstance(invoice, DocInput):
        raise _tinvalid("the invoice must be a document, not %r" % (invoice,))
    if not isinstance(packing, DocInput) or packing.kind != "packing_list":
        raise _tinvalid("the packing list must be a packing-list document")
    errors = [i for i in cross_check(s, invoice, packing) if i.severity == "error"]
    if errors:
        raise TransportError("E_TRANSPORT_MISMATCH", "the packing list does not agree with the other documents: %s"
                             % "; ".join(i.message for i in errors))
    by_invoice = {} if invoice is None else {ln.no: ln for ln in invoice.lines}
    by_shipment = {ln.no: ln for ln in s.lines}
    rows = []
    for ln in sorted(packing.lines, key=lambda x: x.no):
        source = by_invoice.get(ln.no)
        shipped = by_shipment.get(ln.no)
        kind = ln.package_kind or (shipped.package_kind if shipped else None) or (source.package_kind if source else None)
        rows.append({"no": ln.no, "description": (source.description if source else None) or ln.description,
                     "hs_code": ln.hs_code or (source.hs_code if source else None), "boxes": ln.boxes, "kind": kind,
                     "net": ln.net_kg, "gross": ln.gross_kg})
    try:
        volume = _total([_volume(ln) for ln in s.lines])
    except (ArithmeticError, TransportError) as exc:
        raise _tinvalid("a volume of shipment %r cannot be worked out: %s" % (s.id, exc))
    kinds = [r["kind"] for r in rows]
    distinct = list(dict.fromkeys(k for k in kinds if k is not None))
    descriptions = list(dict.fromkeys(r["description"] for r in rows))
    hs_codes = [r["hs_code"] for r in rows]
    legal = None if invoice is None else invoice.legal_invoice
    refs = []
    if invoice is not None:
        refs.append(legal.number if legal else invoice.doc_id)
    refs.append(packing.doc_id)
    consignee = s.buyer or (invoice.buyer if invoice is not None else None) or packing.buyer
    cargo = _Cargo(
        rows=rows,
        packages=None if any(r["boxes"] is None or r["boxes"] <= 0 for r in rows) else sum(r["boxes"] for r in rows),
        gross=_total([r["gross"] for r in rows]), net=_total([r["net"] for r in rows]), volume=volume,
        kind=", ".join(distinct) if distinct and None not in kinds else None, goods="; ".join(descriptions) or None,
        hs_text=", ".join(dict.fromkeys(hs_codes)) if hs_codes and None not in hs_codes else None, refs=refs,
        consignee=consignee, preliminary_ref=(invoice.doc_id if invoice is not None and legal is None else None),
        invoice_number=None if legal is None else legal.number, invoice_date=None if legal is None else legal.date)
    return issue, cargo


def reference_document(s: Shipment) -> Optional[DocInput]:
    """The proforma or quotation the shipment is linked to, or ``None`` (a document that cannot be read counts as none; the
    sheet is then preliminary and says so)."""
    for path in s.linked_docs:
        try:
            doc = docmodel.load_doc_input(Path(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
            continue
        if doc.kind in docmodel.OFFER_KINDS:
            return doc
    return None


def _fig(value: Optional[Decimal], tbc: str) -> str:
    return tbc if value is None else format(value.normalize(), "f")


def _line_table(cargo: _Cargo, tbc: str, origins: Optional[Dict[int, str]] = None) -> sheets.Table:
    rows = []
    for r in cargo.rows:
        row = {"no": str(r["no"]), "description": r["description"], "hs_code": r["hs_code"] or tbc,
               "boxes": tbc if r["boxes"] is None else str(r["boxes"]), "kind": r["kind"] or tbc,
               "net": _fig(r["net"], tbc), "gross": _fig(r["gross"], tbc)}
        if origins is not None:
            row["origin"] = origins[r["no"]]
        rows.append(row)
    columns = [sheets.Column("no", "no"), sheets.Column("description", "description"), sheets.Column("hs_code", "hs_code"),
               sheets.Column("boxes", "frq_packages"), sheets.Column("kind", "tp_package_kind")]
    if origins is not None:
        columns.append(sheets.Column("origin", "tp_line_origin"))
    columns += [sheets.Column("net", "net_weight"), sheets.Column("gross", "gross_weight")]
    return sheets.Table("goods" if origins is None else "lines", "tp_goods_table", columns, rows)


def _seller_pays_carriage(s: Shipment) -> Optional[bool]:
    try:
        return incoterms.includes(s.rule, "main_carriage")
    except ValueError:
        return None  # a rule that cannot be read is "to confirm", not a block


def _need_mode(s: Shipment, mode: str, what: str) -> None:
    if s.mode != mode:
        raise TransportError("E_MODE_NOT_COVERED", "shipment %r goes by %s; %s covers %s only" % (s.id, s.mode, what, mode))


def _need_consignee(cargo: _Cargo, s: Shipment) -> Party:
    if cargo.consignee is None:
        raise TransportError("E_TRANSPORT_INCOMPLETE", "shipment %r has no consignee (buyer): the sheet cannot be made "
                             "without one" % s.id)
    return cargo.consignee


def _party_line(party) -> str:
    return ", ".join(list(party.address_lines) + [party.country])


def _preliminary_field(cargo: _Cargo, langs) -> List[sheets.Field]:
    if cargo.invoice_number is not None:
        return []
    text = bilingual("tp_preliminary_text", langs)
    return [sheets.Field("preliminary", "preliminary", text if cargo.preliminary_ref is None
                         else "%s (%s)" % (text, cargo.preliminary_ref))]


def cmr_sheet(s: Shipment, profile: Profile, invoice: Optional[DocInput], packing: DocInput, langs, issue_date,
              place_taken_over: str, taken_over_on: str, instructions: Optional[str] = None, *,
              marks: Optional[str] = None, made_out_place: Optional[str] = None,
              special_agreements: Optional[str] = None) -> sheets.Sheet:
    """The data for a CMR consignment note (road), as the carrier needs it, without number.

    The fields are those of the Convention's article 6, named and not numbered. The note is taken as made out where the goods
    are taken over unless ``made_out_place`` says otherwise, on ``issue_date``. The carrier's name and address say "carrier
    fills" (unknown before booking). Marks and the kind of packages that are not known print "to confirm". Needs mode road
    (``E_MODE_NOT_COVERED``) and a packing list that agrees with the invoice and the shipment (``E_TRANSPORT_MISMATCH``)."""
    _need_mode(s, "road", "the CMR data")
    issue, cargo = _prepare(s, invoice, packing, langs, issue_date)
    place = _ttext(place_taken_over, "place of taking over", limit=200)
    taken = _tday(taken_over_on, "date of taking over")
    out_place = place if made_out_place is None else _ttext(made_out_place, "place made out", limit=200)
    instructions = None if instructions is None else _ttext(instructions, "instructions", multiline=True)
    special = None if special_agreements is None else _ttext(special_agreements, "special agreements", multiline=True)
    marks = None if marks is None else _ttext(marks, "marks", multiline=True)
    consignee = _need_consignee(cargo, s)
    tbc = bilingual("frq_to_confirm", langs)
    pays = _seller_pays_carriage(s)
    fills = bilingual("tp_carrier_fills", langs)
    fields = [
        sheets.Field("made_out_place", "tp_made_out_place", out_place),
        sheets.Field("made_out_date", "tp_made_out_date", dmy(issue.isoformat())),
        sheets.Field("sender_name", "tp_sender_name", profile.name),
        sheets.Field("sender_address", "tp_sender_address", _party_line(profile)),
        sheets.Field("carrier_name", "tp_carrier_name", fills),
        sheets.Field("carrier_address", "tp_carrier_address", fills),
        sheets.Field("consignee_name", "tp_consignee_name", consignee.name),
        sheets.Field("consignee_address", "tp_consignee_address", _party_line(consignee)),
        sheets.Field("taking_over_place", "tp_taking_over_place", place),
        sheets.Field("taking_over_date", "tp_taking_over_date", dmy(taken.isoformat())),
        sheets.Field("delivery_place", "tp_delivery_place", "%s, %s" % (s.named_place, s.destination)),
        sheets.Field("documents_attached", "tp_documents", "; ".join(cargo.refs)),
        sheets.Field("marks_numbers", "bk_marks", tbc if marks is None else marks),
        sheets.Field("package_count", "frq_packages", tbc if cargo.packages is None else str(cargo.packages)),
        sheets.Field("package_kind", "tp_package_kind", cargo.kind or tbc),
        sheets.Field("goods_description", "tp_goods", cargo.goods or tbc),
        sheets.Field("hs_codes", "tp_hs_codes", cargo.hs_text or tbc),
        sheets.Field("gross_kg", "gross_weight", _fig(cargo.gross, tbc)),
        sheets.Field("net_kg", "net_weight", _fig(cargo.net, tbc)),
        sheets.Field("volume_m3", "frq_cbm", _fig(cargo.volume, tbc)),
        sheets.Field("sender_instructions", "tp_instructions", instructions),
        sheets.Field("carriage_charges_payer", "tp_charges", tbc if pays is None else bilingual(
            "tp_charges_sender" if pays else "tp_charges_consignee", langs)),
        sheets.Field("convention_statement", "tp_convention", bilingual("tp_convention_text", langs)),
        sheets.Field("special_agreements", "tp_special", special)] + _preliminary_field(cargo, langs)
    sheet = sheets.Sheet(kind="cmr", title="cmr_data_title", langs=list(langs), issue_date=issue.isoformat(), number=None,
                         banner="data_for_carrier_not_a_cmr", fields=fields, tables=[_line_table(cargo, tbc)], notes=[])
    _no_surrogate(sheet)
    return sheet


def _containers(containers) -> Tuple[List[str], List[str]]:
    if not isinstance(containers, list):
        raise _tinvalid("containers must be a list of (number, seal) pairs, not %r" % (containers,))
    numbers: List[str] = []
    seals: List[str] = []
    for item in containers:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise _tinvalid("a container must be a (number, seal) pair, not %r" % (item,))
        number = _ttext(item[0], "container number", limit=11).upper()
        if not _CONTAINER.fullmatch(number):
            raise _tinvalid("container number %r is not four letters and seven digits" % number)
        if number in numbers:
            raise _tinvalid("container number %s is listed twice" % number)
        numbers.append(number)
        if item[1] is not None:
            seals.append(_ttext(item[1], "seal number", limit=40))
    return numbers, seals


def bl_sheet(s: Shipment, profile: Profile, invoice: Optional[DocInput], packing: DocInput, langs, issue_date,
             consignee_type: str, port_loading: str, port_discharge: str, vessel: Optional[str],
             containers: List[Tuple[str, Optional[str]]], originals: Optional[int], notify: Optional[Party], *,
             bill_type: str = "bill_of_lading", marks: Optional[str] = None, place_of_receipt: Optional[str] = None,
             place_of_delivery: Optional[str] = None, freight_terms: Optional[str] = None) -> sheets.Sheet:
    """Shipping instructions for a bill of lading (sea), without number.

    ``consignee_type`` is "named", "to_order" or "to_order_of_shipper"; an order bill needs a notify party
    (``E_TRANSPORT_INCOMPLETE``) and a sea waybill cannot be to order. ``containers`` are (number, seal) pairs; a number is
    four letters and seven digits. ``freight_terms`` ("prepaid" or "collect") and ``originals`` are optional until a carrier's
    form settles them: freight comes from the Incoterms rule when not given, and either one that cannot be known prints "to
    confirm", never blank and never a block. Needs mode sea (``E_MODE_NOT_COVERED``)."""
    _need_mode(s, "sea", "the bill-of-lading data")
    issue, cargo = _prepare(s, invoice, packing, langs, issue_date)
    if consignee_type not in CONSIGNEE_TYPES:
        raise _tinvalid("consignee_type must be one of %s, not %r" % (", ".join(CONSIGNEE_TYPES), consignee_type))
    if bill_type not in BL_TYPES:
        raise _tinvalid("bill_type must be one of %s, not %r" % (", ".join(BL_TYPES), bill_type))
    if bill_type == "sea_waybill" and consignee_type != "named":
        raise _tinvalid("a sea waybill is not to order: name the consignee")
    if freight_terms is not None and freight_terms not in FREIGHT_TERMS:
        raise _tinvalid("freight_terms must be one of %s, not %r" % (", ".join(FREIGHT_TERMS), freight_terms))
    if originals is not None and (isinstance(originals, bool) or not isinstance(originals, int) or not 1 <= originals <= 9):
        raise _tinvalid("originals must be a whole number from 1 to 9, not %r" % (originals,))
    loading = _ttext(port_loading, "port of loading", limit=200)
    discharge = _ttext(port_discharge, "port of discharge", limit=200)
    vessel = None if vessel is None else _ttext(vessel, "vessel and voyage", limit=200)
    marks = None if marks is None else _ttext(marks, "marks", multiline=True)
    receipt = None if place_of_receipt is None else _ttext(place_of_receipt, "place of receipt", limit=200)
    delivery = None if place_of_delivery is None else _ttext(place_of_delivery, "place of delivery", limit=200)
    numbers, seals = _containers(containers)
    if notify is not None:
        if not isinstance(notify, Party):
            raise _tinvalid("the notify party must be a party, not %r" % (notify,))
        notify = party_from_dict({"name": notify.name, "address_lines": notify.address_lines, "country": notify.country,
                                  "tax_id": notify.tax_id})
    if consignee_type != "named" and notify is None:
        raise TransportError("E_TRANSPORT_INCOMPLETE", "a bill that is %s needs a notify party"
                             % consignee_type.replace("_", " "))
    named = consignee_type == "named"
    consignee = _need_consignee(cargo, s) if named else None
    tbc = bilingual("frq_to_confirm", langs)
    if freight_terms is None:
        pays = _seller_pays_carriage(s)
        terms = tbc if pays is None else bilingual("bk_prepaid" if pays else "bk_collect", langs)
    else:
        terms = bilingual("bk_prepaid" if freight_terms == "prepaid" else "bk_collect", langs)
    fields = [
        sheets.Field("bill_type", "bl_type", bilingual("bl_type_bl" if bill_type == "bill_of_lading" else "bl_type_waybill",
                                                       langs)),
        sheets.Field("shipper_name", "bl_shipper_name", profile.name),
        sheets.Field("shipper_address", "bl_shipper_address", _party_line(profile)),
        sheets.Field("shipper_tax_id", "tp_tax_id", profile.tax_id),
        sheets.Field("consignee_mode", "bl_consignee_mode", bilingual("bl_mode_" + consignee_type, langs)),
        sheets.Field("consignee_name", "bl_consignee_name", consignee.name if named else None),
        sheets.Field("consignee_address", "bl_consignee_address", _party_line(consignee) if named else None),
        sheets.Field("consignee_tax_id", "tp_tax_id", consignee.tax_id if named else None),
        sheets.Field("notify_name", "bl_notify_name", None if notify is None else notify.name),
        sheets.Field("notify_address", "bl_notify_address", None if notify is None else _party_line(notify)),
        sheets.Field("place_of_receipt", "bl_place_of_receipt", receipt),
        sheets.Field("port_of_loading", "bl_port_loading", loading),
        sheets.Field("port_of_discharge", "bl_port_discharge", discharge),
        sheets.Field("place_of_delivery", "bl_place_of_delivery", delivery),
        sheets.Field("vessel_voyage", "bl_vessel", vessel),
        sheets.Field("container_numbers", "bl_containers", ", ".join(numbers) or None),
        sheets.Field("seal_numbers", "bl_seals", ", ".join(seals) or None),
        sheets.Field("marks_numbers", "bk_marks", tbc if marks is None else marks),
        sheets.Field("package_count", "frq_packages", tbc if cargo.packages is None else str(cargo.packages)),
        sheets.Field("package_kind", "tp_package_kind", cargo.kind or tbc),
        sheets.Field("goods_description", "tp_goods", cargo.goods or tbc),
        sheets.Field("hs_codes", "tp_hs_codes", cargo.hs_text or tbc),
        sheets.Field("gross_kg", "gross_weight", _fig(cargo.gross, tbc)),
        sheets.Field("volume_cbm", "frq_cbm", _fig(cargo.volume, tbc)),
        sheets.Field("freight_terms", "bl_freight_terms", terms),
        sheets.Field("originals_count", "bl_originals", tbc if originals is None else str(originals)),
        sheets.Field("documents_attached", "tp_documents", "; ".join(cargo.refs))] + _preliminary_field(cargo, langs)
    sheet = sheets.Sheet(kind="bl", title="bl_data_title", langs=list(langs), issue_date=issue.isoformat(), number=None,
                         banner="shipping_instructions_not_a_bl", fields=fields, tables=[_line_table(cargo, tbc)],
                         notes=[bilingual("bl_confirm_note", langs)])
    _no_surrogate(sheet)
    return sheet


def _country(value) -> Optional[str]:
    return countries.code_of(value) if isinstance(value, str) else None


def line_origins(s: Shipment, supplier_award: Optional[dict], invoice: Optional[DocInput],
                 packing: DocInput) -> Dict[int, str]:
    """Each line's country of origin from the supplier award (design 6.10). A line with none is ``E_ORIGIN_UNKNOWN``; one that
    differs from the invoice line's or the packing line's is ``E_ORIGIN_MISMATCH``."""
    recorded = supplier_award.get("lines", {}) if isinstance(supplier_award, dict) else {}
    found: Dict[int, str] = {}
    unknown: List[int] = []
    different: List[str] = []
    for ln in sorted(s.lines, key=lambda x: x.no):
        rec = recorded.get(str(ln.no))
        code = _country(rec.get("origin")) if isinstance(rec, dict) else None
        if code is None:
            unknown.append(ln.no)
            continue
        found[ln.no] = code
        for name, doc in (("the invoice", invoice), ("the packing list", packing)):
            same = next((x for x in doc.lines if x.no == ln.no), None) if doc is not None else None
            if same is not None and same.origin and (_country(same.origin) or same.origin.strip().upper()) != code:
                different.append("line %d: %s on the supplier award, %s on %s" % (ln.no, code, same.origin, name))
    if unknown:
        raise TransportError("E_ORIGIN_UNKNOWN", "no country of origin from the supplier award for line(s) %s: award the "
                             "line to a supplier whose reply states the origin" % ", ".join(str(n) for n in unknown))
    if different:
        raise TransportError("E_ORIGIN_MISMATCH", "the origin differs between documents: %s" % "; ".join(different))
    return found


def _pick(texts: Dict[str, str], langs) -> str:
    """A pack text for the sheet's language(s): each language's text, else English, else any; joined when two."""
    parts: List[str] = []
    for lang in langs:
        text = texts.get(lang) or texts.get("en") or next(iter(texts.values()))
        if text not in parts:
            parts.append(text)
    return " / ".join(parts)


def _agreement_text(pack: packs.Pack, agreement_id: str, langs) -> str:
    """The agreement's id and its name text (open points in the name, such as [TO CONFIRM: ...], stay visible)."""
    found = next((a for a in pack.agreements if a.id.upper() == agreement_id.upper()), None)
    return agreement_id if found is None else "%s: %s" % (agreement_id, _pick(found.name, langs))


def _origin_documents(pack: Optional[packs.Pack]) -> List[packs.OriginDocument]:
    return [d for d in pack.origin_documents if d.name] if pack is not None and "origin" in pack.roles else []


def origin_warnings(origin_pack: Optional[packs.Pack], destination_pack: Optional[packs.Pack],
                    issue_date) -> List[Issue]:
    """Warnings about the pack text the origin sheet prints: ``W_RATE_STALE`` for an entry checked over 12 months before
    ``issue_date``, and ``W_ORIGIN_TO_CONFIRM`` when a printed text still holds an open point (``[TO CONFIRM]``)."""
    on = _tday(issue_date, "issue_date")
    docs = _origin_documents(origin_pack)
    if origin_pack is None or "origin" not in origin_pack.roles or not origin_pack.origin_documents:
        return []
    found = packs.origin_document_issues(origin_pack, on)  # every document, a bodiless to_confirm one too
    shown = [t for d in docs for t in (d.issuer, d.how_to_apply)]
    shown += [d.name for d in docs]
    offered = packs.offered_proofs(origin_pack, destination_pack)
    shown += [p.text for p in offered]
    named = {p.agreement.upper() for p in offered}
    shown += [a.name for a in origin_pack.agreements if a.id.upper() in named]
    if any(_OPEN_POINT.search(text) for texts in shown for text in texts.values()):
        found.append(Issue("W_ORIGIN_TO_CONFIRM", "warning", "the certificate text of the %s pack still holds open points "
                           "marked [TO CONFIRM]: check them with the issuing body" % origin_pack.country))
    return found


def origin_sheet(s: Shipment, profile: Profile, invoice: Optional[DocInput], packing: DocInput,
                 supplier_award: Optional[dict], origin_pack: Optional[packs.Pack], langs, issue_date, *,
                 destination_pack: Optional[packs.Pack] = None, marks: Optional[str] = None) -> sheets.Sheet:
    """The application data for a certificate of origin, as the issuing body needs it, without number.

    Each line's origin comes from the supplier award (``line_origins``). The certificate, its issuer and how to apply come
    from the origin pack's ``origin_documents``; without an entry the sheet gives the generic sentence. A preferential proof
    (one the pack names) is offered only where the origin pack and ``destination_pack`` both name its agreement; Caravan does
    not decide origin. Only the legal invoice's number and date are read from the invoice, never a value."""
    issue, cargo = _prepare(s, invoice, packing, langs, issue_date)
    origins = line_origins(s, supplier_award, invoice, packing)
    marks = None if marks is None else _ttext(marks, "marks", multiline=True)
    consignee = _need_consignee(cargo, s)
    tbc = bilingual("frq_to_confirm", langs)
    docs = _origin_documents(origin_pack)
    try:
        mode = bilingual("frq_mode_" + s.mode, langs)
    except KeyError:
        mode = s.mode
    fields = [
        sheets.Field("exporter", "og_exporter", ", ".join([profile.name, _party_line(profile)])),
        sheets.Field("consignee", "og_consignee", ", ".join([consignee.name, _party_line(consignee)])),
        sheets.Field("transport", "og_transport", "%s; %s %s, %s" % (mode, s.rule, s.named_place, s.destination)),
        sheets.Field("marks_numbers", "bk_marks", tbc if marks is None else marks),
        sheets.Field("packages", "frq_packages", tbc if cargo.packages is None else str(cargo.packages)),
        sheets.Field("gross_kg", "gross_weight", _fig(cargo.gross, tbc)),
        sheets.Field("invoice_no", "og_invoice_no", cargo.invoice_number or tbc),
        sheets.Field("invoice_date", "og_invoice_date", tbc if cargo.invoice_date is None else dmy(cargo.invoice_date)),
        sheets.Field("certificate", "og_certificate",
                     _pick(docs[0].name, langs) if docs else bilingual("og_generic", langs))] + _preliminary_field(cargo, langs)
    tables = [_line_table(cargo, tbc, origins=origins)]
    notes: List[str] = []
    if docs:
        rows = [{"name": _pick(d.name, langs), "issuer": _pick(d.issuer, langs),
                 "how_to_apply": _pick(d.how_to_apply, langs),
                 "source": ("%s, %s %s" % (d.source, bilingual("og_checked", langs), dmy(d.checked_on.isoformat()))
                            if d.status is None else
                            " ".join(x for x in (packs.TO_CONFIRM_MARK, d.source,
                                                 dmy(d.checked_on.isoformat()) if d.checked_on else None) if x))}
                for d in docs]
        tables.append(sheets.Table("documents", "og_certificate", [
            sheets.Column("name", "og_certificate"), sheets.Column("issuer", "og_issuer"),
            sheets.Column("how_to_apply", "og_how"), sheets.Column("source", "og_source")], rows))
        offered = packs.offered_proofs(origin_pack, destination_pack)
        if offered:
            tables.append(sheets.Table("proofs", "og_proofs", [sheets.Column("agreement", "og_agreement"),
                                                               sheets.Column("proof", "og_proof")],
                                       [{"agreement": _agreement_text(origin_pack, p.agreement, langs), "proof": _pick(p.text, langs)}
                                        for p in offered]))
        elif any(d.proofs for d in docs):
            notes.append(bilingual("og_none_offered", langs))
    sheet = sheets.Sheet(kind="origin", title="origin_data_title", langs=list(langs), issue_date=issue.isoformat(),
                         number=None, banner="data_for_chamber_not_a_certificate", fields=fields, tables=tables, notes=notes)
    _no_surrogate(sheet)
    return sheet
