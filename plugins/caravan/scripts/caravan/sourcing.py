"""Sourcing: the price request (RFQ) to a supplier.

A request never carries the buyer's name, a sale price or anything from a linked document: it is built from the
shipment's goods and the choices the user gives, and nothing else is read from the shipment (addendum 5, 6.3).
Requests and their sheets live inside the shipment folder (``sheets/`` and ``rfq/``)."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import countries, docmodel, fx, incoterms, io_utf8, money, numbering, sheets, textfold
from . import shipment as shipment_mod
from . import contacts as contacts_mod
from .contacts import Contact
from .issues import Issue
from .labels import bilingual
from .landed import _BASIS
from .profile import Profile
from .render_html import dmy
from .shipment import FILE_NAME as SHIPMENT_FILE, Shipment, ShipmentError, folder

# what the supplier is asked, per line, in the order of the sheet (design 6.3)
ASK_KEYS = ("ask_price", "ask_vat", "ask_rule", "ask_place", "ask_moq", "ask_lead", "ask_payment", "ask_validity",
            "ask_origin", "ask_pcs_box", "ask_box_size", "ask_net_box", "ask_gross_box")


class SourcingError(Exception):
    """A request cannot be made; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> SourcingError:
    return SourcingError("E_RFQ_INVALID", message)


def _check_lines(s: Shipment, line_nos: List[int]) -> None:
    if not line_nos:
        raise _invalid("a price request needs at least one line")
    if len(set(line_nos)) != len(line_nos):
        raise _invalid("a line is listed twice: %s" % ",".join(str(n) for n in line_nos))
    have = {ln.no for ln in s.lines}
    missing = [n for n in line_nos if n not in have]
    if missing:
        raise _invalid("shipment %r has no line %s" % (s.id, ", ".join(str(n) for n in missing)))


def rfq_sheet(s: Shipment, supplier: Contact, line_nos: List[int], profile: Profile, langs: List[str],
              issue_date: date, needed_by: date, reply_by: date, basis_rule: str = "EXW",
              basis_place: Optional[str] = None, currency_wanted: Optional[str] = None,
              show_destination: bool = True, specs: Optional[Dict[int, str]] = None) -> sheets.Sheet:
    """The request as a sheet, without number or banner (``build_request`` sets those).

    Only the goods of the chosen lines are read from the shipment: the buyer, the linked documents and every
    price stay out. ``profile`` is the user whose brand the printed sheet carries."""
    specs = specs or {}
    if supplier.role != "supplier":
        raise _invalid("%s is a %s, not a supplier" % (supplier.id, supplier.role))
    if not incoterms.is_rule(basis_rule):
        raise _invalid("%r is not an Incoterms 2020 rule" % basis_rule)
    _check_lines(s, line_nos)
    chosen = [ln for no in line_nos for ln in s.lines if ln.no == no]
    place = basis_place if basis_place else bilingual("supplier_works", langs)

    fields = [sheets.Field("supplier", "rfq_to", ", ".join([supplier.name] + list(supplier.address_lines)
                                                           + [supplier.country])),
              sheets.Field("needed_by", "needed_by", dmy(needed_by.isoformat())),
              sheets.Field("reply_by", "reply_by", dmy(reply_by.isoformat())),
              sheets.Field("basis_rule", "basis_rule", basis_rule),
              sheets.Field("basis_place", "basis_place", place)]
    if currency_wanted:
        fields.append(sheets.Field("currency", "currency", currency_wanted))
    if show_destination:
        fields.append(sheets.Field("destination", "rfq_destination", s.destination))

    goods = sheets.Table("goods", "goods", [
        sheets.Column("no", "no"), sheets.Column("sku", "sku"), sheets.Column("description", "description"),
        sheets.Column("hs_code", "hs_code"), sheets.Column("qty", "qty"), sheets.Column("unit", "unit"),
        sheets.Column("spec", "specification")],
        [{"no": str(ln.no), "sku": ln.sku, "description": ln.description, "hs_code": ln.hs_code,
          "qty": format(ln.qty, "f"), "unit": ln.unit,
          "spec": specs.get(ln.no)} for ln in chosen])
    asks = [{"no": str(ln.no), "item": bilingual(key, langs), "answer": None} for ln in chosen for key in ASK_KEYS]
    ask = sheets.Table("ask", "rfq_ask", [
        sheets.Column("no", "no"), sheets.Column("item", "rfq_item"), sheets.Column("answer", "rfq_answer")], asks)
    return sheets.Sheet(kind="rfq", title="rfq", langs=list(langs), issue_date=issue_date.isoformat(), number=None,
                        banner=None, fields=fields, tables=[goods, ask], notes=[bilingual("rfq_note_vat", langs)])


def _content_hash(sheet: sheets.Sheet, supplier_id: str, sid: str) -> str:
    """Of what the supplier reads, not of the issue date: asking again on another day is the same request."""
    body = {"cells": sheets.expected(sheet), "supplier": supplier_id, "shipment": sid}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def build_request(data_dir, s: Shipment, supplier: Contact, line_nos: List[int], profile: Profile, langs: List[str],
                  issue_date: date, needed_by: date, reply_by: date, basis_rule: str = "EXW",
                  basis_place: Optional[str] = None, currency_wanted: Optional[str] = None,
                  show_destination: bool = True, specs: Optional[Dict[int, str]] = None,
                  final: bool = False) -> dict:
    """Write ``sheets/rfq_<number or draft-supplier>.html/.xlsx`` and ``rfq/<request id>.json`` in the shipment
    folder. A final request takes its number from the RFQ series (the same content gives the same number);
    a draft has the draft banner and no number. The lines are taken in number order, so the order they are given in
    does not change the request or its number.

    The folder lock is held from reading the shipment to the last write; ``s`` names the shipment, and it is read again
    under the lock."""
    try:
        line_nos = sorted(line_nos)
    except TypeError:  # not numbers: rfq_sheet refuses them
        pass
    base = folder(data_dir, s.id)
    number = None
    with shipment_mod.locked(data_dir, s.id):
        s = shipment_mod.load(data_dir, s.id)
        sheet = rfq_sheet(s, supplier, line_nos, profile, langs, issue_date, needed_by, reply_by, basis_rule,
                          basis_place, currency_wanted, show_destination, specs)
        if final:
            doc_id = "rfq:%s:%s:%s" % (s.id, supplier.id, ",".join(str(n) for n in line_nos))
            counter = numbering.Counter(Path(data_dir))
            try:
                number = counter.finalize(doc_id, profile.rfq_prefix, issue_date.year,
                                          _content_hash(sheet, supplier.id, s.id))
            except numbering.ContentChanged:
                earlier = counter.number_of(doc_id)
                raise SourcingError("E_RFQ_CHANGED", "%s was issued to %s for line %s with other content (the record is "
                                    "rfq/%s.json); a numbered request is not changed. Run it with the arguments of that "
                                    "request to get its number again; agree the change with the supplier in writing; or "
                                    "ask with a draft (without --final)" % (
                                        earlier, supplier.id, ",".join(str(n) for n in line_nos), earlier))
            except ValueError as exc:  # cancelled, or another series: not "changed"
                raise _invalid(str(exc))
            except sheets.SheetError as exc:  # a control character in the text: the same refusal as the draft path
                raise SourcingError("E_SHEET_INVALID", str(exc))
            sheet.number = number
        else:
            sheet.banner = "draft"
        request_id = number or "draft-%s" % supplier.id
        try:
            html_path, xlsx_path = sheets.write(sheet, profile, base / "sheets", "rfq_" + request_id)
        except sheets.SheetError as exc:
            raise SourcingError("E_SHEET_INVALID", str(exc))
        record = {"id": request_id, "number": number, "shipment": s.id, "supplier": supplier.id,
                  "lines": list(line_nos), "issue_date": issue_date.isoformat(), "needed_by": needed_by.isoformat(),
                  "reply_by": reply_by.isoformat(), "basis_rule": basis_rule, "basis_place": basis_place,
                  "currency_wanted": currency_wanted, "show_destination": show_destination,
                  "langs": list(langs), "specs": {str(k): v for k, v in sorted((specs or {}).items())}}
        record_path = base / "rfq" / (request_id + ".json")
        io_utf8.atomic_write_json(record_path, record)
    return {"number": number, "request": record, "html": str(html_path), "xlsx": str(xlsx_path),
            "record_file": str(record_path), "warnings": []}


# ------------------------------------------------------------------ supplier replies (design 6.4)
REPLY_SOURCES = ("email", "pdf", "phone", "other")
_NUMBER = re.compile(r"\d+(\.\d+)?", re.ASCII)  # a canonical decimal string: digits, one point, no sign, no thousands mark
_WHOLE = re.compile(r"\d+", re.ASCII)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
_REPLY_KEYS = ("request", "supplier", "received", "source", "lines")
_LINE_FIELDS = ("line", "unit_price", "currency", "price_unit", "units_per_price_unit", "vat_included", "vat_rate",
                "rule", "price_place", "moq", "lead_days", "payment", "valid_until", "origin", "packing", "note")
_SURROGATE = re.compile("[\ud800-\udfff]")
_PAYMENT_FIELDS = ("advance_percent", "credit_days", "text")
_PACKING_FIELDS = ("pcs_per_box", "box_cm", "net_kg_per_box", "gross_kg_per_box")


@dataclass
class Packing:
    pcs_per_box: Optional[int]
    box_cm: Optional[Tuple[Decimal, Decimal, Decimal]]
    net_kg_per_box: Optional[Decimal]
    gross_kg_per_box: Optional[Decimal]


@dataclass
class Payment:
    advance_percent: Optional[Decimal]
    credit_days: Optional[int]
    text: Optional[str]


@dataclass
class ReplyLine:
    """What a supplier answered for one line. ``None`` is "not stated", never 0. ``vat_rate`` and
    ``payment.advance_percent`` are percents (20 means 20 %). ``price_place`` is "supplier_works" or a place text."""
    line_no: int
    unit_price: Optional[Decimal]
    currency: Optional[str]
    price_unit: Optional[str]
    units_per_price_unit: Optional[Decimal]
    vat_included: Optional[bool]
    vat_rate: Optional[Decimal]
    rule: Optional[str]
    price_place: Optional[str]
    moq: Optional[Decimal]
    lead_days: Optional[int]
    payment: Payment
    valid_until: Optional[str]
    origin: Optional[str]
    packing: Packing
    note: Optional[str]


@dataclass
class Reply:
    id: str  # "<request>_<n>", given when the reply is recorded
    request: str
    supplier_id: str
    received: str  # ISO date the answer came in
    source: str
    lines: List[ReplyLine]


def _refuse(where: str, field: str, message: str) -> SourcingError:
    return SourcingError("E_REPLY_INVALID", "%s, field %r: %s" % (where, field, message))


def _check_keys(data, allowed, where: str) -> None:
    if not isinstance(data, dict):
        raise SourcingError("E_REPLY_INVALID", "%s must be a JSON object, not %r" % (where, data))
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise _refuse(where, unknown[0], "unknown field (the fields are %s)" % ", ".join(allowed))


def _number(value, where: str, field: str, positive: bool = False, at_most: Optional[int] = None) -> Optional[Decimal]:
    if value is None:
        return None
    if not isinstance(value, str) or not _NUMBER.fullmatch(value):
        raise _refuse(where, field, "%r is not a plain decimal string such as 476.00 (digits and a point; a comma is "
                      "not a decimal point). If the supplier gave a range or 'on request', use null and put the "
                      "text in note" % (value,))
    number = Decimal(value)
    if positive and number <= 0:
        raise _refuse(where, field, "%r must be above 0 (use null for 'not stated')" % (value,))
    if at_most is not None and number > at_most:
        raise _refuse(where, field, "%r must be at most %d" % (value, at_most))
    return number


def _whole(value, where: str, field: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str) and _WHOLE.fullmatch(value):
        return int(value)
    raise _refuse(where, field, "%r must be a whole number of 0 or more (digits only)" % (value,))


def _text(value, where: str, field: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _refuse(where, field, "must be a text, not %r" % (value,))
    found = sheets._BAD_CHAR.search(value)
    if found:
        raise _refuse(where, field, "holds a control character (%r); paste the text again without it" % found.group())
    if _SURROGATE.search(value):
        raise _refuse(where, field, "holds a character that cannot be stored (a lone surrogate); paste the text again")
    return value if value.strip() else None


def _flag(value, where: str, field: str) -> Optional[bool]:
    if value is not None and not isinstance(value, bool):
        raise _refuse(where, field, "must be true, false or null, not %r" % (value,))
    return value


def _day(value, where: str, field: str) -> Optional[str]:
    if value is None:
        return None
    try:
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise _refuse(where, field, "%r must be a date as YYYY-MM-DD" % (value,)) from None
    return value


def _read_payment(value, where: str) -> Payment:
    if value is None:
        return Payment(None, None, None)
    _check_keys(value, _PAYMENT_FIELDS, where + ", field 'payment'")
    return Payment(advance_percent=_number(value.get("advance_percent"), where, "advance_percent", at_most=100),
                   credit_days=_whole(value.get("credit_days"), where, "credit_days"),
                   text=_text(value.get("text"), where, "text"))


def _read_packing(value, where: str) -> Packing:
    if value is None:
        return Packing(None, None, None, None)
    _check_keys(value, _PACKING_FIELDS, where + ", field 'packing'")
    box = value.get("box_cm")
    if box is not None:
        if not isinstance(box, (list, tuple)) or len(box) != 3:
            raise _refuse(where, "box_cm", "must be three plain decimal strings (length, width, height), not %r" % (box,))
        box = tuple(_number(x, where, "box_cm", positive=True) for x in box)
        if None in box:
            raise _refuse(where, "box_cm", "must be three plain decimal strings, not null")
    return Packing(pcs_per_box=_whole(value.get("pcs_per_box"), where, "pcs_per_box"), box_cm=box,
                   net_kg_per_box=_number(value.get("net_kg_per_box"), where, "net_kg_per_box", positive=True),
                   gross_kg_per_box=_number(value.get("gross_kg_per_box"), where, "gross_kg_per_box", positive=True))


def _read_line(data, wanted: List[int], seen: set, idx: int) -> ReplyLine:
    if not isinstance(data, dict):
        raise SourcingError("E_REPLY_INVALID", "entry %d of lines must be a JSON object, not %r" % (idx + 1, data))
    no = data.get("line")
    if isinstance(no, bool) or not isinstance(no, int):
        raise SourcingError("E_REPLY_INVALID", "entry %d of lines, field 'line': must be a line number, not %r"
                            % (idx + 1, no))
    where = "line %d" % no
    _check_keys(data, _LINE_FIELDS, where)
    if no not in wanted:
        raise _refuse(where, "line", "the price request did not ask about line %d (it asked about %s)"
                      % (no, ", ".join(str(n) for n in wanted)))
    if no in seen:
        raise _refuse(where, "line", "line %d is answered twice in one reply" % no)
    seen.add(no)
    price = _number(data.get("unit_price"), where, "unit_price", positive=True)
    currency = data.get("currency")
    if currency is not None and (not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency)
                                 or not docmodel.known_currency(currency)):
        raise _refuse(where, "currency", "%r is not a known currency code such as TRY, USD or EUR" % (currency,))
    if price is not None and currency is None:
        raise _refuse(where, "currency", "a price needs its currency")
    rule = data.get("rule")
    if rule is not None and not (isinstance(rule, str) and incoterms.is_rule(rule)):
        raise _refuse(where, "rule", "%r is not an Incoterms 2020 rule such as EXW or FCA" % (rule,))
    origin = data.get("origin")
    if origin is not None:
        origin = countries.code_of(origin) if isinstance(origin, str) else None
        if origin is None:
            raise _refuse(where, "origin", "%r is not a country (give a name or a two-letter code such as TR)"
                          % (data["origin"],))
    return ReplyLine(
        line_no=no, unit_price=price, currency=currency, price_unit=_text(data.get("price_unit"), where, "price_unit"),
        units_per_price_unit=_number(data.get("units_per_price_unit"), where, "units_per_price_unit", positive=True),
        vat_included=_flag(data.get("vat_included"), where, "vat_included"),
        vat_rate=_number(data.get("vat_rate"), where, "vat_rate", at_most=100), rule=rule,
        price_place=_text(data.get("price_place"), where, "price_place"),
        moq=_number(data.get("moq"), where, "moq", positive=True), lead_days=_whole(data.get("lead_days"), where, "lead_days"),
        payment=_read_payment(data.get("payment"), where), valid_until=_day(data.get("valid_until"), where, "valid_until"),
        origin=origin, packing=_read_packing(data.get("packing"), where), note=_text(data.get("note"), where, "note"))


def read_reply(data: dict, s: Shipment, request: dict) -> Reply:
    """Check one supplier answer to ``request`` and make a ``Reply`` (no id yet). Numbers are plain decimal strings
    only, so "476,00" is refused; what the supplier did not say is ``None``. Raises ``E_REPLY_INVALID`` naming the
    field."""
    where = "the reply"
    _check_keys(data, _REPLY_KEYS, where)
    if request.get("shipment") != s.id:
        raise _refuse(where, "request", "price request %r belongs to shipment %r, not %r"
                      % (request.get("id"), request.get("shipment"), s.id))
    if data.get("request") != request["id"]:
        raise _refuse(where, "request", "%r is not the price request %r" % (data.get("request"), request["id"]))
    if data.get("supplier") not in (None, request["supplier"]):
        raise _refuse(where, "supplier", "%r is not the supplier %r the request went to"
                      % (data.get("supplier"), request["supplier"]))
    received = _day(data.get("received"), where, "received")
    if received is None:
        raise _refuse(where, "received", "the date the answer came in is needed, as YYYY-MM-DD")
    if data.get("source") not in REPLY_SOURCES:
        raise _refuse(where, "source", "%r must be one of %s" % (data.get("source"), ", ".join(REPLY_SOURCES)))
    raw = data.get("lines")
    if not isinstance(raw, list) or not raw:
        raise _refuse(where, "lines", "must list at least one answered line")
    seen: set = set()
    lines = [_read_line(x, list(request["lines"]), seen, i) for i, x in enumerate(raw)]
    return Reply(id="", request=request["id"], supplier_id=request["supplier"], received=received,
                 source=data["source"], lines=lines)


def _plain(obj):
    """Dataclasses, Decimals and tuples as JSON data: a number is kept as its decimal string, never a float."""
    if dataclasses.is_dataclass(obj):
        return {f.name: _plain(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (list, tuple)):
        return [_plain(x) for x in obj]
    return obj


def reply_to_dict(reply: Reply) -> dict:
    return _plain(reply)


def _dec(value) -> Optional[Decimal]:
    return None if value is None else Decimal(value)


def _from_record(rec: dict) -> Reply:
    lines = []
    for x in rec["lines"]:
        pay, pack = x["payment"], x["packing"]
        box = None if pack["box_cm"] is None else tuple(Decimal(v) for v in pack["box_cm"])
        lines.append(ReplyLine(
            line_no=x["line_no"], unit_price=_dec(x["unit_price"]), currency=x["currency"], price_unit=x["price_unit"],
            units_per_price_unit=_dec(x["units_per_price_unit"]), vat_included=x["vat_included"],
            vat_rate=_dec(x["vat_rate"]), rule=x["rule"], price_place=x["price_place"], moq=_dec(x["moq"]),
            lead_days=x["lead_days"], payment=Payment(_dec(pay["advance_percent"]), pay["credit_days"], pay["text"]),
            valid_until=x["valid_until"], origin=x["origin"],
            packing=Packing(pack["pcs_per_box"], box, _dec(pack["net_kg_per_box"]), _dec(pack["gross_kg_per_box"])),
            note=x["note"]))
    return Reply(id=rec["id"], request=rec["request"], supplier_id=rec["supplier_id"], received=rec["received"],
                 source=rec["source"], lines=lines)


def load_request(data_dir, sid: str, request_id) -> dict:
    """The record of a price request made by ``build_request`` (``rfq/<id>.json``)."""
    if not isinstance(request_id, str) or not _NAME.fullmatch(request_id):
        raise _refuse("the reply", "request", "%r is not a price request id" % (request_id,))
    path = folder(data_dir, sid) / "rfq" / (request_id + ".json")
    if not path.is_file():
        raise _refuse("the reply", "request", "shipment %r has no price request %r (build the request first)"
                      % (sid, request_id))
    try:
        return io_utf8.read_json(path)
    except (OSError, ValueError) as exc:
        raise SourcingError("E_REPLY_INVALID", "price request %r cannot be read: %s" % (request_id, exc))


def record_reply(data_dir, sid: str, reply: Reply) -> Path:
    """Write the reply as ``replies/<request>_<n>.json`` (n counts up per request) and give it its id. An earlier
    reply is never changed or deleted: ``current_replies`` decides which answer stands."""
    base = folder(data_dir, sid)
    if not (base / SHIPMENT_FILE).is_file():  # before the lock file could make a folder for it
        raise ShipmentError("E_SHIPMENT_NOT_FOUND", "there is no shipment %r in %s" % (sid, Path(data_dir) / "shipments"))
    with shipment_mod.locked(data_dir, sid):
        load_request(data_dir, sid, reply.request)
        taken = [int(m.group(1)) for p in (base / "replies").glob(reply.request + "_*.json")
                 for m in [re.fullmatch(re.escape(reply.request) + r"_(\d+)\.json", p.name)] if m]
        number = max(taken, default=0) + 1
        reply.id = "%s_%d" % (reply.request, number)
        path = base / "replies" / (reply.id + ".json")
        io_utf8.atomic_write_json(path, reply_to_dict(reply))
    return path


def _load_replies(data_dir, sid: str) -> List[Tuple[int, Reply]]:
    base = folder(data_dir, sid) / "replies"
    found = []
    for path in base.glob("*.json") if base.is_dir() else []:
        m = re.fullmatch(r"(.+)_(\d+)\.json", path.name)
        if not m:
            continue
        try:
            found.append((int(m.group(2)), _from_record(io_utf8.read_json(path))))
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:  # a corrupt decimal is one
            raise SourcingError("E_REPLY_INVALID", "reply file %s cannot be read: %s" % (path.name, exc))
    return sorted(found, key=lambda x: (x[1].request, x[0]))


def current_replies(data_dir, sid: str) -> Tuple[List[Reply], List[Reply]]:
    """``(current, superseded)``. For one request and line the answer with the latest ``received`` date stands; on a
    tie the one recorded last. A reply that stands for some lines only is returned with just those lines, and its
    other lines are listed in ``superseded``. Nothing is deleted."""
    loaded = _load_replies(data_dir, sid)
    best: Dict[Tuple[str, int], Tuple[Tuple[str, int], str]] = {}
    for number, reply in loaded:
        for ln in reply.lines:
            key, rank = (reply.request, ln.line_no), (reply.received, number)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, reply.id)
    current: List[Reply] = []
    superseded: List[Reply] = []
    for _, reply in loaded:
        stands = [ln for ln in reply.lines if best[(reply.request, ln.line_no)][1] == reply.id]
        others = [ln for ln in reply.lines if best[(reply.request, ln.line_no)][1] != reply.id]
        if stands:
            current.append(dataclasses.replace(reply, lines=stands))
        if others:
            superseded.append(dataclasses.replace(reply, lines=others))
    return current, superseded


# ------------------------------------------------------------------ haulage: supplier's works to the loading point
def parse_amount(text, name: str = "amount") -> Decimal:
    """A plain decimal string such as 1500.00 (a comma is refused, as in a reply)."""
    if not isinstance(text, str) or not _NUMBER.fullmatch(text):
        raise SourcingError("E_HAULAGE_INVALID", "%s %r is not a plain decimal string such as 1500.00 (digits and a "
                            "point, no comma)" % (name, text))
    return Decimal(text)


def add_haulage(data_dir, sid: str, supplier_id: str, amount: Decimal, currency: str, source: str) -> None:
    """Record the haulage from one supplier's works to the loading point: one amount per supplier, with where it
    came from. A new entry for the same supplier replaces the old one. Stored in minor units in ``haulage.json``."""
    def bad(message: str) -> SourcingError:
        return SourcingError("E_HAULAGE_INVALID", message)

    if not isinstance(supplier_id, str) or not re.fullmatch(contacts_mod.ID_PATTERN, supplier_id):
        raise bad("supplier id %r must be 1-40 letters, digits, - or _" % (supplier_id,))
    if not isinstance(amount, Decimal) or not amount.is_finite() or amount < 0:
        raise bad("the amount must be a number of 0 or more, not %r" % (amount,))
    if not isinstance(currency, str) or not docmodel.known_currency(currency):
        raise bad("%r is not a known currency code" % (currency,))
    try:
        minor = money.to_minor(amount, currency)
    except ValueError as exc:
        raise bad(str(exc))
    if not isinstance(source, str) or not source.strip():
        raise bad("say where the amount comes from (the source text is empty)")
    if sheets._BAD_CHAR.search(source):
        raise bad("the source text holds a control character")
    base = folder(data_dir, sid)
    if not (base / SHIPMENT_FILE).is_file():
        raise ShipmentError("E_SHIPMENT_NOT_FOUND", "there is no shipment %r in %s" % (sid, Path(data_dir) / "shipments"))
    with shipment_mod.locked(data_dir, sid):
        path = base / "haulage.json"
        load_haulage(data_dir, sid)  # a damaged file is E_HAULAGE_INVALID, never overwritten
        stored = io_utf8.read_json(path) if path.is_file() else {}
        stored[supplier_id] = {"amount_minor": minor, "currency": currency, "source": source.strip()}
        io_utf8.atomic_write_json(path, dict(sorted(stored.items())))


def load_haulage(data_dir, sid: str) -> Dict[str, Tuple[Decimal, str, str]]:
    """``{supplier id: (amount, currency, source)}``; empty when none was entered."""
    path = folder(data_dir, sid) / "haulage.json"
    if not path.is_file():
        return {}
    out = {}
    try:
        for supplier, x in io_utf8.read_json(path).items():
            out[supplier] = (Decimal(x["amount_minor"]).scaleb(-money.exponent(x["currency"])), x["currency"], x["source"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise SourcingError("E_HAULAGE_INVALID", "haulage.json of shipment %r cannot be read: %s" % (sid, exc))
    return out


# ------------------------------------------------------------------ comparison (design 6.4, addendum 6.5)
@dataclass
class Candidate:
    """One supplier's answer for one line, in the shipment's currency. ``gross``, ``vat`` and ``net`` are in the reply's
    ``currency``; ``goods``, ``haulage`` and ``total`` in the shipment's. ``None`` is "not known", never 0."""
    reply_id: str
    supplier_id: str
    line_no: int
    status: str  # "comparable" | "knocked_out" | "not_comparable"
    reasons: List[str]
    gross_minor: Optional[int]
    vat_minor: Optional[int]
    net_minor: Optional[int]
    goods_minor: Optional[int]
    haulage_minor: Optional[int]
    total_minor: Optional[int]
    ready_date: Optional[str]
    payment_text: Optional[str]
    currency: Optional[str] = None
    lead_days: Optional[int] = None
    received: str = ""
    needs_haulage: bool = False  # priced away from the loading point, so a haulage share is part of the total


@dataclass
class LineResult:
    line_no: int
    candidates: List[Candidate]
    recommended: Optional[str]  # a supplier id; a recommendation, never an award


class _Stop(Exception):
    """A step cannot proceed: the candidate is not comparable yet, for this reason."""


def _half_up_fraction(x: Fraction) -> int:
    return int((x * 2 + 1) // 2)  # x is never negative here


def _rate_source(table: "fx.RateTable") -> str:
    return "%s %s" % (table.source.upper(), table.rate_date)


def _convert(minor: int, frm: str, to: str, table: Optional["fx.RateTable"]) -> int:
    if frm == to:
        return minor
    if table is None:
        raise _Stop("no rate table given (needed to convert %s to %s)" % (frm, to))
    for cur in (frm, to):
        if cur != table.base and cur not in table.quotes:
            raise _Stop("no rate for %s in %s" % (cur, _rate_source(table)))
    return fx.convert(minor, frm, to, table)


def rate_warnings(table: Optional["fx.RateTable"], as_of: date) -> List[Issue]:
    """The rate table's age against the comparison date, as ``fx.rate_age_issue`` judges it."""
    issue = None if table is None else fx.rate_age_issue(table, as_of)
    return [] if issue is None else [issue]


def _payment_text(p: Payment) -> Optional[str]:
    if p.text:
        return p.text
    parts = []
    if p.advance_percent is not None:
        parts.append("advance %s %%" % format(p.advance_percent, "f"))
    if p.credit_days is not None:
        parts.append("credit %d days" % p.credit_days)
    return ", ".join(parts) or None


def _haulage_entry(entry, s: Shipment, table) -> int:
    """The supplier's haulage in the shipment's currency, minor units. ``entry`` is what ``load_haulage`` gives
    ``(amount, currency, source)``, or the stored form ``{"amount_minor", "currency"}``."""
    if isinstance(entry, dict):
        minor, cur = entry["amount_minor"], entry["currency"]
    else:
        minor, cur = money.to_minor(entry[0], entry[1]), entry[1]
    return _convert(minor, cur, s.currency, table)


def _price_steps(c: Candidate, rl: ReplyLine, sl, s: Shipment, table) -> bool:
    """Steps 1 to 5. Returns whether haulage is needed; raises ``_Stop`` when the candidate cannot go on."""
    if sl is None:
        raise _Stop("line %d is not in the shipment" % rl.line_no)
    if rl.unit_price is None:
        raise _Stop("price missing")
    if rl.currency is None:
        raise _Stop("currency missing")
    per = rl.units_per_price_unit
    if per is None and rl.price_unit is not None and textfold.fold(rl.price_unit) != textfold.fold(sl.unit):
        raise _Stop("unit differs")
    if per is None:
        c.gross_minor = money.line_minor(sl.qty, rl.unit_price, rl.currency)
    else:  # exact: a price per box divided by the pieces in it
        scaled = Fraction(sl.qty) * Fraction(rl.unit_price) / Fraction(per) * 10 ** money.exponent(rl.currency)
        c.gross_minor = _half_up_fraction(scaled)
    if rl.vat_included is None:
        raise _Stop("VAT status unknown")
    if rl.vat_included:
        if rl.vat_rate is None:
            raise _Stop("VAT rate missing")
        c.net_minor = _half_up_fraction(Fraction(c.gross_minor) * 100 / (100 + Fraction(rl.vat_rate)))
        c.vat_minor = c.gross_minor - c.net_minor
    else:
        c.net_minor = c.gross_minor
        if rl.vat_rate is not None:
            c.vat_minor = _half_up_fraction(Fraction(c.net_minor) * Fraction(rl.vat_rate) / 100)
    c.goods_minor = _convert(c.net_minor, rl.currency, s.currency, table)
    if rl.price_place is None:
        raise _Stop("price place missing")
    if textfold.fold(rl.price_place) == "supplier works":
        return sl.loading_place is not None
    return sl.loading_place is None or textfold.fold(rl.price_place) != textfold.fold(sl.loading_place)


def _block(c: Candidate, reason: str) -> None:
    c.status = "not_comparable"
    c.reasons.append(reason)
    c.total_minor = None


def _share_haulage(group: List[Tuple[Candidate, Any]], entry, s: Shipment, table) -> None:
    """Spread one supplier's haulage over the distinct lines it answered that need it, one weight per line. A line's
    share applies in full to every answer the supplier has for that line (two answers are alternatives, not two
    pickups). Where a line has several answers and the basis is value, the latest answer's goods give the weight."""
    lines = sorted({c.line_no for c, _ in group})
    try:
        total = _haulage_entry(entry, s, table)
        field = _BASIS[s.allocate_by]
        weights = []
        for no in lines:
            mine = [(c, sl) for c, sl in group if c.line_no == no]
            c, sl = max(mine, key=lambda x: (x[0].received, x[0].reply_id))
            w = c.goods_minor if field == "goods" else getattr(sl, field)
            if w is None:
                raise _Stop("haulage cannot be split by %s: %s is missing for line %d" % (s.allocate_by, field, no))
            weights.append(w)
        if sum(Decimal(w) for w in weights) <= 0:
            raise _Stop("haulage cannot be split by %s: the weights add up to 0" % s.allocate_by)
    except _Stop as stop:
        for c, _ in group:
            _block(c, str(stop))
        return
    share = dict(zip(lines, money.allocate(total, weights)))
    for c, _ in group:
        c.haulage_minor = share[c.line_no]


def compare(s: Shipment, replies: List[Reply], requests: Dict[str, dict], haulage: Dict[str, Any],
            table: Optional["fx.RateTable"], as_of: date, order_date: date) -> Dict[int, LineResult]:
    """Per line, every current supplier answer worked into the shipment's currency, knocked out where it cannot
    meet the request, and a recommendation: the lowest total among the comparable ones. Nothing is awarded."""
    by_no = {ln.no: ln for ln in s.lines}
    built: List[Tuple[Candidate, Any, Optional[ReplyLine]]] = []
    needing: Dict[str, List[Tuple[Candidate, Any]]] = {}
    for reply in replies:
        for rl in reply.lines:
            sl = by_no.get(rl.line_no)
            c = Candidate(reply_id=reply.id, supplier_id=reply.supplier_id, line_no=rl.line_no, status="comparable",
                          reasons=[], gross_minor=None, vat_minor=None, net_minor=None, goods_minor=None,
                          haulage_minor=None, total_minor=None,
                          ready_date=None if rl.lead_days is None else (order_date + timedelta(days=rl.lead_days)).isoformat(),
                          payment_text=_payment_text(rl.payment), currency=rl.currency, lead_days=rl.lead_days,
                          received=reply.received)
            built.append((c, rl, reply))
            try:
                if _price_steps(c, rl, sl, s, table):
                    c.needs_haulage = True
                    needing.setdefault(reply.supplier_id, []).append((c, sl))
                else:
                    c.haulage_minor = 0
            except _Stop as stop:
                _block(c, str(stop))
    for supplier, group in needing.items():
        group.sort(key=lambda x: x[0].line_no)
        if supplier not in haulage:
            for c, _ in group:
                _block(c, "place differs, no haulage")
        else:
            _share_haulage(group, haulage[supplier], s, table)
    for c, rl, reply in built:
        if c.status != "comparable":
            continue
        c.total_minor = c.goods_minor + c.haulage_minor
        qty = by_no[c.line_no].qty
        needed = requests.get(reply.request, {}).get("needed_by")
        out = []
        if rl.moq is not None and rl.moq > qty:
            out.append("MOQ %s is above the quantity %s" % (format(rl.moq, "f"), format(qty, "f")))
        if rl.lead_days is None:
            c.reasons.append("lead time not stated (gap): the needed-by date cannot be checked")
        elif not needed:
            c.reasons.append("lead time not checked: needed-by date missing")
        elif date.fromisoformat(c.ready_date) > date.fromisoformat(needed):
            out.append("ready %s is after the needed-by date %s" % (c.ready_date, needed))
        if rl.valid_until is None:
            c.reasons.append("validity not stated (gap)")
        elif date.fromisoformat(rl.valid_until) < as_of:
            out.append("the offer was valid until %s, before the comparison date %s" % (rl.valid_until, as_of.isoformat()))
        if out:
            c.status = "knocked_out"
            c.reasons = out + c.reasons
    result: Dict[int, LineResult] = {}
    for no in sorted(set(by_no) | {c.line_no for c, _, _ in built}):
        mine = [c for c, _, _ in built if c.line_no == no]

        def rank(c):
            return (c.total_minor, c.lead_days if c.lead_days is not None else 10 ** 9, c.received, c.reply_id)
        ok = sorted((c for c in mine if c.status == "comparable"), key=rank)
        out = sorted((c for c in mine if c.status == "knocked_out"), key=rank)
        rest = sorted((c for c in mine if c.status == "not_comparable"), key=lambda c: (c.supplier_id, c.reply_id))
        result[no] = LineResult(no, ok + out + rest, ok[0].supplier_id if ok else None)
    return result


def _fmt(minor: Optional[int], currency: Optional[str], lang: str) -> Optional[str]:
    if minor is None or currency is None:
        return None
    return "%s %s" % (money.format_minor(minor, currency, lang), currency)


def comparison_sheet(s: Shipment, result: Dict[int, LineResult], table: Optional["fx.RateTable"], as_of: date,
                     superseded: Optional[List[Reply]] = None, langs: Optional[List[str]] = None) -> sheets.Sheet:
    """The comparison for the user's own eyes (``workings/``): no brand, every adjustment on its own, the reasons, the
    recommendation, the rates used and the replies that were superseded."""
    langs = list(langs or ["en"])
    lang = langs[0]
    rows = []
    for no in sorted(result):
        for c in result[no].candidates:
            rows.append({"line": str(no), "supplier": c.supplier_id, "reply": c.reply_id,
                         "status": bilingual("cmp_status_" + c.status, langs),
                         "gross": _fmt(c.gross_minor, c.currency, lang), "vat": _fmt(c.vat_minor, c.currency, lang),
                         "net": _fmt(c.net_minor, c.currency, lang), "goods": _fmt(c.goods_minor, s.currency, lang),
                         "haulage": _fmt(c.haulage_minor, s.currency, lang), "total": _fmt(c.total_minor, s.currency, lang),
                         "ready": None if c.ready_date is None else dmy(c.ready_date),
                         "reasons": "; ".join(c.reasons) or None, "payment": c.payment_text})
    columns = [sheets.Column(k, "no" if k == "line" else "cmp_" + k) for k in (
        "line", "supplier", "reply", "status", "gross", "vat", "net", "goods", "haulage", "total", "ready", "reasons",
        "payment")]
    recs = [{"line": str(no), "supplier": result[no].recommended,
             "total": next((_fmt(c.total_minor, s.currency, lang) for c in result[no].candidates
                            if c.supplier_id == result[no].recommended), None)} for no in sorted(result)]
    fields = [sheets.Field("shipment", "cmp_shipment", s.id),
              sheets.Field("as_of", "cmp_as_of", dmy(as_of.isoformat())),
              sheets.Field("currency", "currency", s.currency)]
    notes = []
    if table is not None:
        fields.append(sheets.Field("rate_table", "cmp_rate_table", "%s %s %s" % (
            table.source.upper(), table.rate_date, table.rate_type)))
        used = sorted({c.currency for lr in result.values() for c in lr.candidates
                       if c.currency and c.currency != s.currency and c.goods_minor is not None})
        for cur in used:
            fields.append(sheets.Field("rate_" + cur, "cmp_rate", fx.rate_text(table, cur, s.currency)))
        notes.extend(i.message for i in rate_warnings(table, as_of))
    else:
        fields.append(sheets.Field("rate_table", "cmp_rate_table", None))
    notes.append(bilingual("cmp_note_limits", langs))
    notes.append(bilingual("cmp_note_recommendation", langs))
    tables = [sheets.Table("candidates", "cmp_candidates", columns, rows),
              sheets.Table("recommended", "cmp_recommended", [
                  sheets.Column("line", "no"), sheets.Column("supplier", "cmp_supplier"),
                  sheets.Column("total", "cmp_total")], recs)]
    if superseded:
        tables.append(sheets.Table("superseded", "cmp_superseded", [
            sheets.Column("reply", "cmp_reply"), sheets.Column("supplier", "cmp_supplier"), sheets.Column("line", "no"),
            sheets.Column("received", "cmp_received")],
            [{"reply": r.id, "supplier": r.supplier_id, "line": str(ln.line_no), "received": dmy(r.received)}
             for r in superseded for ln in r.lines]))
    return sheets.Sheet(kind="comparison", title="cmp_title", langs=langs, issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=fields, tables=tables, notes=notes)


# ------------------------------------------------------------------ the award (design 6.5)
def _award_error(code: str, message: str) -> SourcingError:
    return SourcingError(code, message)


def _pick(result: Dict[int, LineResult], no: int, supplier, s: Shipment) -> Candidate:
    """The candidate the user chose on one line: the supplier's best-placed answer there."""
    if not isinstance(no, int) or isinstance(no, bool) or no not in {ln.no for ln in s.lines}:
        raise _award_error("E_AWARD_INVALID", "shipment %r has no line %r" % (s.id, no))
    if not isinstance(supplier, str) or not supplier.strip():
        raise _award_error("E_AWARD_INVALID", "line %d: name the supplier chosen (a contact id)" % no)
    mine = [c for c in result.get(no, LineResult(no, [], None)).candidates if c.supplier_id == supplier]
    if not mine:
        raise _award_error("E_AWARD_INVALID", "line %d: %r has no current reply for this line" % (no, supplier))
    chosen = mine[0]  # comparable answers come first, then knocked-out ones, then the rest
    if chosen.status == "not_comparable":
        raise _award_error("E_AWARD_NOT_COMPARABLE", "line %d: the answer of %r is not comparable yet (%s), so it cannot "
                           "be awarded" % (no, supplier, "; ".join(chosen.reasons) or "no reason given"))
    return chosen


def _resplit_haulage(picked: Dict[int, Candidate], haulage: Dict[str, Any], s: Shipment, table) -> Dict[int, Candidate]:
    """Each supplier's haulage shared again over only the lines it won (design 6.5): copies of the picked candidates with
    the new haulage and total."""
    by_no = {ln.no: ln for ln in s.lines}
    out = {no: dataclasses.replace(c, reasons=list(c.reasons)) for no, c in picked.items()}
    suppliers = sorted({c.supplier_id for c in out.values() if c.needs_haulage})
    for supplier in suppliers:
        group = [(c, by_no[no]) for no, c in sorted(out.items()) if c.supplier_id == supplier and c.needs_haulage]
        _share_haulage(group, haulage[supplier], s, table)
        for c, _ in group:
            if c.status == "not_comparable":
                raise _award_error("E_AWARD_NOT_COMPARABLE", "line %d: the haulage of %r cannot be shared over the lines "
                                   "it won (%s)" % (c.line_no, supplier, c.reasons[-1]))
    for c in out.values():
        c.total_minor = c.goods_minor + c.haulage_minor
    return out


def _grams(kg: Fraction) -> Decimal:
    """Kilograms rounded once, half-up, to the gram."""
    return Decimal(_half_up_fraction(kg * 1000)).scaleb(-3)


def _cargo_fill(sl, rl) -> Tuple[Any, List[str]]:
    """The shipment line with what the chosen reply's packing data adds where the line has no value yet (design 6.5: the
    user's own figures are never overwritten, and the user confirms the rest). Returns ``(line, names of fields filled)``.
    Boxes are the quantity over the pieces per box, rounded up. The net weight is quantity x net kg per box over pieces
    per box; the gross is that plus the boxes x (gross - net per box); the volume is the boxes x the box's volume."""
    pack, filled, fields = rl.packing, [], {}
    boxes = sl.boxes
    whole = sl.qty == sl.qty.to_integral_value()
    if boxes is None and pack.pcs_per_box and whole:
        boxes = -(-int(sl.qty) // pack.pcs_per_box)
        fields["boxes"] = boxes
    net = None  # exact, each figure rounded once to grams, half-up
    if pack.pcs_per_box and pack.net_kg_per_box is not None:
        net = Fraction(sl.qty) * Fraction(pack.net_kg_per_box) / pack.pcs_per_box
        if sl.net_kg is None:
            fields["net_kg"] = _grams(net)
    if sl.net_kg is not None:
        net = Fraction(sl.net_kg)  # the user's own net; the gross follows from it
    if (sl.gross_kg is None and net is not None and boxes is not None and pack.net_kg_per_box is not None
            and pack.gross_kg_per_box is not None):
        fields["gross_kg"] = _grams(net + boxes * (Fraction(pack.gross_kg_per_box) - Fraction(pack.net_kg_per_box)))
    if sl.box_cm is None and pack.box_cm is not None:
        fields["box_cm"] = [format(x, "f") for x in pack.box_cm]
        if boxes is not None and sl.cbm is None:
            volume = pack.box_cm[0] * pack.box_cm[1] * pack.box_cm[2] / Decimal(1000000) * boxes
            fields["cbm"] = format(volume.quantize(Decimal("0.000001"), rounding="ROUND_HALF_UP"), "f")
    if sl.origin is None and rl.origin is not None:
        fields["origin"] = rl.origin
    return (dataclasses.replace(sl, **fields) if fields else sl), sorted(fields)


def award(data_dir, s: Shipment, choices: Dict[int, str], as_of: date, order_date: date, table: Optional["fx.RateTable"],
          force: bool = False, dry_run: bool = False) -> dict:
    """Record the user's supplier choice per line and, once every line has one, write the shipment's landed input.

    Nothing is awarded on Caravan's own: ``choices`` is ``{line number: supplier id}`` as the user gave it. The
    comparison is run again, and each choice is recorded with its reply, total, quantity, origin, whether it followed
    the recommendation, and the date. Choosing an answer that is not comparable is ``E_AWARD_NOT_COMPARABLE``; a
    knocked-out one is allowed with a warning. Each supplier's haulage is shared again over every line it holds in the
    awards so far (earlier calls and this one), and those lines are rewritten; a line whose quantity has changed since
    it was awarded is left as it was until it is awarded again. The chosen replies' packing data and origin fill the
    shipment's cargo figures where the line has none. The landed input is written only when every line is awarded and
    none of the awards is stale; a changed one needs ``force`` (``E_AWARD_EXISTS``). With ``dry_run`` the same checks
    run and the result is returned, but nothing is written.

    The folder lock is held from reading the shipment to the last write; ``s`` names the shipment, and it is read again
    under the lock. Returns ``{"award": ..., "issues": [Issue], "landed_written": bool}``."""
    if not isinstance(choices, dict) or not choices:
        raise _award_error("E_AWARD_INVALID", "choose a supplier for at least one line (such as 1=sup-a)")
    with shipment_mod.locked(data_dir, s.id):
        s = shipment_mod.load(data_dir, s.id)
        by_no = {ln.no: ln for ln in s.lines}
        prior = shipment_mod.load_award(data_dir, s.id)
        current, _ = current_replies(data_dir, s.id)
        requests = {r.request: load_request(data_dir, s.id, r.request) for r in current}
        haulage = load_haulage(data_dir, s.id)
        result = compare(s, current, requests, haulage, table, as_of, order_date)
        answers = {(r.id, ln.line_no): ln for r in current for ln in r.lines}
        picked = {no: _pick(result, no, supplier, s) for no, supplier in sorted(choices.items(), key=lambda kv: str(kv[0]).zfill(8))}
        prior_lines = {} if prior is None else prior["lines"]
        stale_nos = {no for no, _, _ in shipment_mod.stale_lines(s, prior)}
        unpicked: Dict[int, str] = {}
        for key, rec in sorted(prior_lines.items(), key=lambda kv: int(kv[0])):
            no = int(key)
            if no in picked:
                continue
            if no in stale_nos:  # stays as it was, marked, until awarded again (even if the quantity is set back)
                if not rec.get("stale"):
                    was_qty = next(w for n, w, _ in shipment_mod.stale_lines(s, prior) if n == no)
                    unpicked[no] = "quantity changed since it was awarded (awarded for %s, now %s)" % (
                        was_qty, format(by_no[no].qty, "f") if no in by_no else "not in the shipment")
                continue
            # the very reply that was awarded, never the supplier's newest: if it has gone, the line is stale
            same = [c for c in result.get(no, LineResult(no, [], None)).candidates if c.reply_id == rec["reply"]]
            if not same:
                unpicked[no] = "the reply %s it was awarded on is no longer current" % rec["reply"]
            elif same[0].status == "not_comparable":
                unpicked[no] = "the reply %s cannot be compared now (%s)" % (rec["reply"], "; ".join(same[0].reasons))
            else:
                picked[no] = same[0]
        final = _resplit_haulage(picked, haulage, s, table)

        issues: List[Issue] = []
        lines = dict(prior_lines)
        for no, reason in unpicked.items():  # kept as recorded, marked stale: no landed input until awarded again
            lines[str(no)] = dict(prior_lines[str(no)], stale=reason)
        new_s = s
        for no, c in sorted(final.items()):
            sl, was, rl = by_no[no], picked[no], answers[(picked[no].reply_id, no)]
            fresh = no in choices
            rival = min((o for o in result[no].candidates if o.status == "comparable" and o.supplier_id != c.supplier_id
                         and c.total_minor > o.total_minor >= was.total_minor), default=None,
                        key=lambda o: o.total_minor)
            if rival is not None:
                issues.append(Issue("W_HAULAGE_FLIP", "warning", "line %d: with the haulage of %s shared over the lines "
                                    "it won, the total is %s, above %s of %s; the choice stands" % (
                                        no, c.supplier_id, _fmt(c.total_minor, s.currency, "en"),
                                        _fmt(rival.total_minor, s.currency, "en"), rival.supplier_id), no))
            origin = rl.origin
            converted = c.currency is not None and c.currency != s.currency and table is not None
            record = {
                "supplier": c.supplier_id, "reply": c.reply_id, "total_minor": c.total_minor, "currency": s.currency,
                "goods_minor": c.goods_minor, "haulage_minor": c.haulage_minor, "qty": format(sl.qty, "f"),
                "origin": origin, "followed_recommendation": c.supplier_id == result[no].recommended,
                "date": as_of.isoformat(), "price_currency": c.currency,
                "rate": fx.rate_text(table, c.currency, s.currency) if converted else None,
                "rate_table": _rate_source(table) if converted else None}
            if not fresh:  # only the figures move; the choice, its date and its flag are the user's earlier ones
                keep = lines[str(no)]
                record["date"], record["followed_recommendation"] = keep.get("date", record["date"]), keep.get(
                    "followed_recommendation", record["followed_recommendation"])
                lines[str(no)] = record
                continue
            if c.status == "knocked_out":
                issues.append(Issue("W_AWARD_KNOCKED_OUT", "warning", "line %d: %s is knocked out (%s); the choice "
                                    "stands" % (no, c.supplier_id, "; ".join(c.reasons)), no))
            if origin is None:
                issues.append(Issue("W_ORIGIN_UNKNOWN", "warning", "line %d: the reply of %s gives no country of origin"
                                    % (no, c.supplier_id), no))
            elif sl.origin and sl.origin.strip().upper() != origin.strip().upper():
                issues.append(Issue("W_ORIGIN_DIFFERS", "warning", "line %d: the reply says origin %s, the shipment "
                                    "line says %s" % (no, origin, sl.origin), no))
            lines[str(no)] = record
            filled_line, filled = _cargo_fill(sl, rl)
            if filled:
                new_s = dataclasses.replace(new_s, lines=[filled_line if x.no == no else x for x in new_s.lines])
                issues.append(Issue("W_CARGO_FILLED", "warning", "line %d: %s taken from the reply of %s; check them (your "
                                    "own figures are never replaced)" % (no, ", ".join(filled), c.supplier_id), no))
        # the haulage each supplier's share was worked from, so a later change in haulage.json is seen (write_landed refuses)
        decided = {c.supplier_id for c in final.values()}
        present = {rec["supplier"] for rec in lines.values()}
        kept = {k: v for k, v in ((prior or {}).get("haulage") or {}).items() if k in present and k not in decided}
        for supplier in sorted({c.supplier_id for c in final.values() if c.needs_haulage}):
            amount, cur, _ = haulage[supplier]
            kept[supplier] = {"amount_minor": money.to_minor(amount, cur), "currency": cur}
        merged = {"shipment": s.id, "currency": s.currency, "lines": dict(sorted(lines.items(), key=lambda kv: int(kv[0]))),
                  "haulage": dict(sorted(kept.items()))}

        origins = sorted({rec["origin"].strip().upper() for rec in lines.values() if rec.get("origin")})
        if len(origins) > 1 or (origins and origins[0] != s.origin_country.strip().upper()):
            issues.append(Issue("W_ORIGIN_MIXED", "warning", "the awarded lines come from %s and the landed input has "
                                "origin %s, one origin for the whole shipment: its duty treatment is worked on that one"
                                % (", ".join(origins), s.origin_country), None))
        for doc in s.linked_docs:
            issues.append(Issue("W_PRICED_BEFORE_AWARD", "warning", "%s was priced before this award and is not changed; "
                                "revise it (doc revise) if the prices should follow" % doc, None))
        missing = [ln.no for ln in s.lines if str(ln.no) not in lines]
        if missing:
            issues.append(Issue("W_AWARD_PARTIAL", "warning", "line %s has no award yet; the landed input is written "
                                "when every line is awarded" % ", ".join(str(n) for n in missing), None))
        stale = shipment_mod.stale_issues(s, merged)  # also the lines marked stale above
        # the warnings also name a changed haulage or other source (check_landed refuses those when the input is written)
        issues.extend(shipment_mod.stale_issues(s, merged, data_dir))
        issues.extend(rate_warnings(table, as_of))

        freight_kept = shipment_mod.load_freight_award(data_dir, s.id)  # the kept forwarder choice, if any
        landed_data = None if missing or stale else shipment_mod.landed_input(new_s, merged, freight_kept)
        landed_path = None
        if landed_data is not None:  # refuses before anything is written
            landed_path = shipment_mod.check_landed(data_dir, new_s, landed_data, force, merged, freight_kept)
            if freight_kept is not None:  # the ready dates are known now: the kept answer's arrival is checked again
                from . import freight  # late: freight imports this module
                late = freight.late_arrival(data_dir, new_s, merged, freight_kept, order_date)
                if late is not None:
                    issues.append(late)
        if not dry_run:
            if new_s is not s:
                shipment_mod.save(data_dir, new_s)
            io_utf8.atomic_write_json(shipment_mod.folder(data_dir, s.id) / shipment_mod.AWARD_FILE, merged)
            if landed_data is not None:
                io_utf8.atomic_write_json(landed_path, landed_data)
        return {"award": merged, "issues": issues, "landed_written": landed_data is not None and not dry_run}


def drop_line(data_dir, sid: str, line_no: int) -> dict:
    """Take line ``line_no`` out of ``award.json`` once it is no longer in the shipment (a line removed by hand stays
    stale for good otherwise). A line the shipment still has is ``E_AWARD_LINE_PRESENT``: change it with ``rfq award
    --force``. Haulage of a supplier that holds no line any more is dropped with it; the other shares are not worked
    again. When every remaining line is awarded and none is stale, the landed input is written again (the user asked for
    the drop, so it replaces the file). Returns ``{"award", "issues", "landed_written", "dropped"}``."""
    with shipment_mod.locked(data_dir, sid):
        s = shipment_mod.load(data_dir, sid)
        prior = shipment_mod.load_award(data_dir, sid)
        if prior is None or str(line_no) not in prior["lines"]:
            raise _award_error("E_AWARD_INVALID", "line %d is not in the award of shipment %r" % (line_no, sid))
        if any(ln.no == line_no for ln in s.lines):
            raise _award_error("E_AWARD_LINE_PRESENT", "line %d is still in shipment %r; change it with rfq award --force "
                               "instead" % (line_no, sid))
        lines = {k: v for k, v in prior["lines"].items() if k != str(line_no)}
        present = {rec["supplier"] for rec in lines.values()}
        haulage = {k: v for k, v in (prior.get("haulage") or {}).items() if k in present}
        merged = dict(prior, lines=lines, haulage=dict(sorted(haulage.items())))
        issues = list(shipment_mod.stale_issues(s, merged, data_dir))
        missing = [ln.no for ln in s.lines if str(ln.no) not in lines]
        if missing:
            issues.append(Issue("W_AWARD_PARTIAL", "warning", "line %s has no award yet; the landed input is written "
                                "when every line is awarded" % ", ".join(str(n) for n in missing), None))
        stale = shipment_mod.stale_lines(s, merged)
        freight_kept = shipment_mod.load_freight_award(data_dir, sid)
        landed_data = None if missing or stale else shipment_mod.landed_input(s, merged, freight_kept)
        landed_path = None
        if landed_data is not None:  # refuses before anything is written
            landed_path = shipment_mod.check_landed(data_dir, s, landed_data, True, merged, freight_kept)
        io_utf8.atomic_write_json(shipment_mod.folder(data_dir, sid) / shipment_mod.AWARD_FILE, merged)
        if landed_data is not None:
            io_utf8.atomic_write_json(landed_path, landed_data)
        return {"award": merged, "issues": issues, "landed_written": landed_data is not None, "dropped": line_no}


def award_sheet(s: Shipment, award_data: dict, issues: List[Issue], as_of: date, table: Optional["fx.RateTable"],
                langs: Optional[List[str]] = None) -> sheets.Sheet:
    """The award for the user's own files (``workings/``): no brand; each awarded line with its supplier, reply, goods,
    haulage, total and unit price, the rates used and the warnings."""
    langs = list(langs or ["en"])
    lang = langs[0]
    cur = award_data["currency"]
    qty = {ln.no: ln.qty for ln in s.lines}
    rows = []
    for key, rec in award_data["lines"].items():
        per = None
        if int(key) in qty:
            per = shipment_mod.unit_price_text(rec["total_minor"], Decimal(rec["qty"]), cur)
        rows.append({"line": key, "supplier": rec["supplier"], "reply": rec["reply"], "qty": rec["qty"],
                     "goods": _fmt(rec["goods_minor"], cur, lang), "haulage": _fmt(rec["haulage_minor"], cur, lang),
                     "total": _fmt(rec["total_minor"], cur, lang), "unit_price": per, "origin": rec["origin"],
                     "followed": bilingual("awd_yes" if rec["followed_recommendation"] else "awd_no", langs)})
    columns = [sheets.Column("line", "no"), sheets.Column("supplier", "cmp_supplier"), sheets.Column("reply", "cmp_reply"),
               sheets.Column("qty", "awd_qty"), sheets.Column("goods", "cmp_goods"), sheets.Column("haulage", "cmp_haulage"),
               sheets.Column("total", "cmp_total"), sheets.Column("unit_price", "awd_unit_price"),
               sheets.Column("origin", "awd_origin"), sheets.Column("followed", "awd_followed")]
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "awd_date", dmy(as_of.isoformat())),
              sheets.Field("currency", "currency", cur)]
    if table is not None:
        fields.append(sheets.Field("rate_table", "cmp_rate_table", "%s %s %s" % (
            table.source.upper(), table.rate_date, table.rate_type)))
        for used in sorted({rec["price_currency"] for rec in award_data["lines"].values() if rec.get("rate")}):
            fields.append(sheets.Field("rate_" + used, "cmp_rate", fx.rate_text(table, used, cur)))
    notes = [i.message for i in issues]
    notes.append(bilingual("awd_note", langs))
    return sheets.Sheet(kind="award", title="awd_title", langs=langs, issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=fields, tables=[sheets.Table("awarded", "awd_awarded", columns, rows)],
                        notes=notes)
