"""Freight: the quote request to a forwarder (design 6.6).

A freight request is built from the shipment's cargo and the user's awards. It carries the pickup points with their
ready dates, the place of delivery (rule, city and country), the cargo figures and the cost items to quote. It never
carries the buyer's name or a price. Requests and their sheets live inside the shipment folder (``sheets/`` and
``frq/``); nothing is written to ``documents/``."""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import contacts as contacts_mod
from . import docmodel, fx, incoterms, io_utf8, landed, money, numbering, sheets, sourcing, textfold
from . import shipment as shipment_mod
from .contacts import Contact
from .issues import Issue
from .labels import bilingual
from .profile import Profile
from .render_html import dmy
from .shipment import Shipment, ShipmentError, folder

MODES = ("road", "sea")  # the owner's choice, 2026-12-13: nothing else is covered
EQUIPMENT = {"road": ("FTL", "LTL"), "sea": ("20GP", "40GP", "40HC", "LCL")}
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


class FreightError(Exception):
    """A request cannot be made; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> FreightError:
    return FreightError("E_REQUEST_INVALID", message)


@dataclass
class Cargo:
    """The cargo of the whole shipment. ``None`` is "to confirm": a figure that is missing, zero or only partly known is
    never printed as a number."""
    packages: Optional[int]
    gross_kg: Optional[Decimal]
    net_kg: Optional[Decimal]
    cbm: Optional[Decimal]
    chargeable_kg: Optional[Decimal]


@dataclass
class Pickup:
    label: str  # the loading place, or the supplier's name; "" when not known yet
    address_lines: List[str]
    ready_date: Optional[str]  # ISO; None when a lead time is not known
    line_nos: List[int]


def _day(value, name: str) -> date:
    """A date given as ``date`` or as text YYYY-MM-DD; anything else is refused."""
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


def _sum(values: Iterable[Any]) -> Optional[Any]:
    """The total of figures that are all known and above zero; ``None`` as soon as one is missing (0 means missing)."""
    values = list(values)
    if not values or any(v is None or isinstance(v, bool) or v <= 0 for v in values):
        return None
    return sum(values[1:], values[0])


def _answers(replies: Iterable[sourcing.Reply]) -> Dict[Tuple[str, int], sourcing.ReplyLine]:
    return {(r.id, ln.line_no): ln for r in replies for ln in r.lines}


def _awarded(award: Optional[dict], no: int) -> Optional[dict]:
    rec = None if not award else award["lines"].get(str(no))
    return None if rec is None or rec.get("stale") else rec  # a stale award line (the shipment changed) is not current


def _cbm(s: Shipment, award: Optional[dict], replies: Iterable[sourcing.Reply]) -> Optional[Decimal]:
    answers = _answers(replies)
    volumes = []
    for ln in s.lines:
        rec = _awarded(award, ln.no)
        rl = None if rec is None else answers.get((rec.get("reply"), ln.no))
        box = None if rl is None else rl.packing.box_cm
        if box is None or isinstance(ln.boxes, bool) or not isinstance(ln.boxes, int) or ln.boxes <= 0:
            return None
        try:
            volumes.append(landed.cbm(box[0], box[1], box[2], ln.boxes))
        except ValueError:
            return None
    return _sum(volumes)


def cargo(s: Shipment, supplier_award: Optional[dict], replies: List[sourcing.Reply]) -> Cargo:
    """Packages, gross and net kilograms from the shipment's lines; CBM from the boxes' outer size in the replies the
    lines were awarded on (``landed.cbm`` per line, then added). A figure is ``None`` when any line lacks it."""
    gross = _sum(ln.gross_kg for ln in s.lines)
    volume = _cbm(s, supplier_award, replies)
    chargeable = None if gross is None or volume is None else landed.chargeable_kg(gross, volume, s.mode)
    return Cargo(packages=_sum(ln.boxes for ln in s.lines), gross_kg=gross, net_kg=_sum(ln.net_kg for ln in s.lines),
                 cbm=volume, chargeable_kg=chargeable)


def pickups(s: Shipment, supplier_award: Optional[dict], replies: List[sourcing.Reply],
            contacts: Dict[str, Contact], order_date: date) -> List[Pickup]:
    """The awarded lines grouped by loading place (a line with a named place) or else by supplier, in the order of
    their first line. The ready date is the order date plus the longest lead time of the group; a line that is not
    awarded, or an answer without a lead time, leaves it ``None``."""
    answers = _answers(replies)
    groups: Dict[Tuple[str, str], dict] = {}
    for ln in sorted(s.lines, key=lambda x: x.no):
        rec = _awarded(supplier_award, ln.no)
        place = ln.loading_place.strip() if ln.loading_place else None
        if place:
            key = ("place", place)
        elif rec is not None:
            key = ("supplier", rec["supplier"])
        else:
            key = ("unknown", "")
        group = groups.setdefault(key, {"lines": [], "leads": []})
        group["lines"].append(ln.no)
        rl = None if rec is None else answers.get((rec.get("reply"), ln.no))
        group["leads"].append(None if rl is None else rl.lead_days)
    out = []
    for (kind, name), group in groups.items():
        address: List[str] = []
        label = name if kind == "place" else ""
        if kind == "supplier":
            contact = contacts.get(name)
            label = name if contact is None else contact.name
            address = [] if contact is None else [x for x in list(contact.address_lines) + [contact.country] if x]
        leads = group["leads"]
        ready = None if any(x is None for x in leads) else (order_date + timedelta(days=max(leads))).isoformat()
        out.append(Pickup(label=label, address_lines=address, ready_date=ready, line_nos=sorted(set(group["lines"]))))
    return out


def _check_request(s: Shipment, forwarder: Contact, equipment, insurance_wanted, dangerous) -> None:
    if forwarder.role != "forwarder":
        raise _invalid("%s is a %s, not a forwarder" % (forwarder.id, forwarder.role))
    if s.mode not in MODES:
        raise FreightError("E_MODE_NOT_COVERED", "shipment %r goes by %s; freight requests cover road and sea only"
                           % (s.id, s.mode))
    if not isinstance(equipment, str) or equipment not in EQUIPMENT[s.mode]:
        raise _invalid("equipment %r is not one for %s freight (%s)" % (equipment, s.mode, ", ".join(EQUIPMENT[s.mode])))
    if not isinstance(insurance_wanted, bool):
        raise _invalid("insurance_wanted must be true or false, got %r" % (insurance_wanted,))
    if dangerous is not None and (not isinstance(dangerous, str) or not dangerous.strip()):
        raise _invalid("dangerous goods must be text, or left out for none declared")
    try:
        incoterms.includes(s.rule, "main_carriage")
    except ValueError as exc:
        raise _invalid("shipment %r: %s" % (s.id, exc))


def _text(value: Optional[Decimal], unit: str, langs) -> str:
    return bilingual("frq_to_confirm", langs) if value is None else format(value, "f") + unit


def frq_sheet(s: Shipment, forwarder: Contact, profile: Profile, langs: List[str], issue_date, reply_by, equipment: str,
              insurance_wanted: bool, order_date, dangerous: Optional[str] = None,
              supplier_award: Optional[dict] = None, replies: Iterable[sourcing.Reply] = (),
              found: Optional[Dict[str, Contact]] = None) -> sheets.Sheet:
    """The request as a sheet, without number or banner (``build_request`` sets those).

    ``supplier_award``, ``replies`` (every reply, current or superseded) and ``found`` (the contacts by id) give the
    pickups and the box sizes; without them the pickups are one group "to confirm" and the volume is "to confirm".
    Only goods, cargo figures, places and dates are read: the buyer, the linked documents and every price stay out.
    ``profile`` is the user whose brand the printed sheet carries."""
    issue_date, reply_by, order_date = (_day(issue_date, "issue_date"), _day(reply_by, "reply_by"),
                                        _day(order_date, "order_date"))
    _check_request(s, forwarder, equipment, insurance_wanted, dangerous)
    replies = list(replies)
    figures = cargo(s, supplier_award, replies)
    points = pickups(s, supplier_award, replies, found or {}, order_date)

    fields = [
        sheets.Field("forwarder", "frq_to", ", ".join([forwarder.name] + list(forwarder.address_lines) + [forwarder.country])),
        sheets.Field("reply_by", "reply_by", dmy(reply_by.isoformat())),
        sheets.Field("mode", "frq_mode", bilingual("frq_mode_" + s.mode, langs)),
        sheets.Field("equipment", "frq_equipment", equipment),
        sheets.Field("delivery", "frq_delivery", "%s %s, %s" % (s.rule, s.named_place, s.destination)),
        sheets.Field("insurance", "frq_insurance",
                     bilingual("frq_insurance_yes" if insurance_wanted else "frq_insurance_no", langs)),
        sheets.Field("dangerous", "frq_dangerous", dangerous.strip() if dangerous else bilingual("frq_none_declared", langs)),
        sheets.Field("packages", "frq_packages",
                     bilingual("frq_to_confirm", langs) if figures.packages is None else str(figures.packages)),
        sheets.Field("gross", "gross_weight", _text(figures.gross_kg, "", langs)),
        sheets.Field("net", "net_weight", _text(figures.net_kg, "", langs)),
        sheets.Field("cbm", "frq_cbm", _text(figures.cbm, "", langs)),
        sheets.Field("chargeable", "frq_chargeable", _text(figures.chargeable_kg, " kg", langs))]

    goods = sheets.Table("goods", "goods", [
        sheets.Column("no", "no"), sheets.Column("description", "description"), sheets.Column("hs_code", "hs_code"),
        sheets.Column("boxes", "boxes")],
        [{"no": str(ln.no), "description": ln.description, "hs_code": ln.hs_code,
          "boxes": None if ln.boxes is None or ln.boxes <= 0 else str(ln.boxes)} for ln in sorted(s.lines, key=lambda x: x.no)])
    pickup_table = sheets.Table("pickups", "frq_pickups", [
        sheets.Column("pickup", "frq_pickup"), sheets.Column("address", "frq_address"),
        sheets.Column("ready", "frq_ready"), sheets.Column("lines", "frq_lines")],
        [{"pickup": p.label or bilingual("frq_to_confirm", langs), "address": "\n".join(p.address_lines) or None,
          "ready": bilingual("frq_to_confirm", langs) if p.ready_date is None else dmy(p.ready_date),
          "lines": ", ".join(str(n) for n in p.line_nos)} for p in points])
    items = sheets.Table("items", "frq_items", [
        sheets.Column("item", "frq_item"), sheets.Column("status", "frq_status"), sheets.Column("answer", "frq_answer")],
        [{"item": bilingual("frq_c_" + c, langs),
          "status": bilingual("frq_required" if incoterms.includes(s.rule, c) else "frq_for_estimate", langs),
          "answer": None} for c in landed.COMPONENTS])
    return sheets.Sheet(kind="frq", title="frq", langs=list(langs), issue_date=issue_date.isoformat(), number=None,
                        banner=None, fields=fields, tables=[goods, pickup_table, items],
                        notes=[bilingual("frq_note", langs)])


def _content_hash(sheet: sheets.Sheet, forwarder_id: str, sid: str) -> str:
    """Of what the forwarder reads, not of the issue date: asking again on another day is the same request."""
    body = {"cells": sheets.expected(sheet), "forwarder": forwarder_id, "shipment": sid}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _dec_text(value) -> Optional[str]:
    return None if value is None else format(Decimal(value).normalize(), "f")


CARGO_KEYS = ("packages", "gross_kg", "net_kg", "cbm", "chargeable_kg", "lines", "pickups")


def cargo_summary(s: Shipment, supplier_award: Optional[dict], replies: List[sourcing.Reply],
                  points: List[Pickup]) -> dict:
    """What a freight request asks about, kept in its record so a later change is seen: the cargo figures, the quantity
    of every line and the lines of each pickup."""
    figures = cargo(s, supplier_award, replies)
    return {"packages": figures.packages, "gross_kg": _dec_text(figures.gross_kg), "net_kg": _dec_text(figures.net_kg),
            "cbm": _dec_text(figures.cbm), "chargeable_kg": _dec_text(figures.chargeable_kg),
            "lines": {str(ln.no): _dec_text(ln.qty) for ln in sorted(s.lines, key=lambda x: x.no)},
            "pickups": [list(p.line_nos) for p in points]}


def _cargo_change(key: str, then, now) -> str:
    if key == "lines" and isinstance(then, dict) and isinstance(now, dict):
        return "; ".join("line %s quantity %s, now %s" % (no, then.get(no, "none"), now.get(no, "none"))
                         for no in sorted(set(then) | set(now), key=lambda x: str(x).zfill(8)) if then.get(no) != now.get(no))
    if key == "pickups":
        def text(groups):
            return " / ".join(",".join(str(n) for n in g) for g in groups) if isinstance(groups, list) else "none"
        return "pickups by lines %s, now %s" % (text(then), text(now))
    return "%s %s, now %s" % (key.replace("_", " "), "to confirm" if then is None else then,
                              "to confirm" if now is None else now)


def cargo_changes(data_dir, sid: str, replies: Iterable[FreightReply], now: dict) -> List[Issue]:
    """``W_FREIGHT_CARGO_CHANGED`` for each reply whose request was asked for other cargo than ``now`` (a
    ``cargo_summary``): its amounts were priced on cargo that no longer exists. A request record written before the
    cargo was kept in it gives none."""
    out = []
    for r in replies:
        try:
            then = r.asked_cargo  # kept in the reply itself, so rebuilding a draft request cannot hide a change
            if not isinstance(then, dict):  # a reply recorded before that: the request record's cargo
                then = load_request(data_dir, sid, r.request).get("cargo")
        except FreightError:  # recording the reply needed it; nothing to compare
            continue
        if not isinstance(then, dict):
            continue
        diff = [k for k in CARGO_KEYS if then.get(k) != now.get(k)]
        if diff:
            out.append(Issue("W_FREIGHT_CARGO_CHANGED", "warning", "the answer %s of %s was given to request %s, which asked "
                             "about other cargo than the shipment's now (%s): its amounts may not fit; ask %s to confirm "
                             "them, or ask again (freight request --final --new-number)" % (
                                 r.id, r.forwarder_id, r.request, "; ".join(_cargo_change(k, then.get(k), now.get(k))
                                                                           for k in diff), r.forwarder_id), None))
    return out


def _finalize(data_dir, s: Shipment, forwarder: Contact, equipment: str, prefix: str, year: int, content: str,
              new_number: bool) -> Tuple[str, List[Issue]]:
    """The FRQ number of this request. The first request to a forwarder for an equipment is ``frq:<shipment>:<forwarder>:
    <equipment>``; asked again with other content (the cargo changed, insurance is wanted now) it is refused with
    ``E_REQUEST_CHANGED`` unless ``new_number``: then it is issued under a new number (``...:2``, ``...:3``), and the earlier
    numbered request stands as issued. The same content always gives back the number it was issued under."""
    counter = numbering.Counter(Path(data_dir))
    base = "frq:%s:%s:%s" % (s.id, forwarder.id, equipment)
    earlier: List[str] = []
    cancelled: List[str] = []  # numbers of this request that were cancelled: passed over, never issued again
    for k in range(1, 1000):
        doc_id = base if k == 1 else "%s:%d" % (base, k)
        known = counter.number_of(doc_id)
        if known is not None and counter.status(known) == "cancelled":
            cancelled.append(known)
            continue
        if known is None and cancelled and not earlier and not new_number:
            raise FreightError("E_REQUEST_CANCELLED", "%s was cancelled; add --new-number to ask %s for %s again"
                               % (cancelled[-1], forwarder.id, equipment))
        if known is None and earlier and not new_number:
            raise FreightError("E_REQUEST_CHANGED", "%s %s issued to %s for %s with other content (the record is frq/%s.json); "
                               "a numbered request is not changed. Run it with the arguments of that request (often the "
                               "same --order-date) to get its number again, or add --new-number to ask %s again with this "
                               "content under a new number" % (", ".join(earlier), "was" if len(earlier) == 1 else "were",
                                                               forwarder.id, equipment, earlier[-1], forwarder.id))
        try:
            number = counter.finalize(doc_id, prefix, year, content)
        except numbering.ContentChanged:
            earlier.append(known)
            continue
        except ValueError as exc:  # cancelled, or another series: not "changed"
            raise _invalid(str(exc))
        issues = []
        if known is None and earlier:
            issues.append(Issue("W_REQUEST_NEW_NUMBER", "warning", "this request differs from %s, issued to %s for %s: it "
                                "takes its own number %s. The earlier request stands as issued; its replies stay on record "
                                "(W_FREIGHT_CARGO_CHANGED marks those asked about other cargo)" % (
                                    ", ".join(earlier), forwarder.id, equipment, number), None))
        return number, issues
    raise _invalid("too many requests to %s for %s in shipment %r" % (forwarder.id, equipment, s.id))


def build_request(data_dir, s: Shipment, forwarder: Contact, profile: Profile, langs: List[str], issue_date, reply_by,
                  equipment: str, insurance_wanted: bool, order_date, dangerous: Optional[str] = None,
                  final: bool = False, new_number: bool = False) -> dict:
    """Write ``sheets/frq_<number or draft-forwarder-equipment>.html/.xlsx`` and ``frq/<request id>.json`` in the
    shipment folder. A final request takes its number from the FRQ series (the same content gives the same number;
    other content is refused unless ``new_number``, see ``_finalize``); a draft has the draft banner and no number. The
    record keeps the cargo it asks about (``cargo_summary``).

    The folder lock is held from reading the shipment, the award and the replies to the last write; ``s`` names the
    shipment, and it is read again under the lock."""
    issue_date, reply_by, order_date = (_day(issue_date, "issue_date"), _day(reply_by, "reply_by"),
                                        _day(order_date, "order_date"))
    warnings: List[Issue] = []
    try:
        with shipment_mod.locked(data_dir, s.id):
            s = shipment_mod.load(data_dir, s.id)
            award = shipment_mod.load_award(data_dir, s.id)
            current, superseded = sourcing.current_replies(data_dir, s.id)
            found = contacts_mod.load(data_dir)
            sheet = frq_sheet(s, forwarder, profile, langs, issue_date, reply_by, equipment, insurance_wanted, order_date,
                              dangerous, award, current + superseded, found)
            summary = cargo_summary(s, award, current + superseded,
                                    pickups(s, award, current + superseded, found, order_date))
            number = None
            try:
                if final:
                    number, warnings = _finalize(data_dir, s, forwarder, equipment, profile.freight_prefix,
                                                 issue_date.year, _content_hash(sheet, forwarder.id, s.id), new_number)
                    sheet.number = number
                else:
                    sheet.banner = "draft"
                request_id = number or "draft-%s-%s" % (forwarder.id, equipment)
                html_path, xlsx_path = sheets.write(sheet, profile, folder(data_dir, s.id) / "sheets", "frq_" + request_id)
            except sheets.SheetError as exc:  # a control character in the text: one refusal for draft and final
                raise FreightError("E_SHEET_INVALID", str(exc))
            record = {"id": request_id, "number": number, "shipment": s.id, "forwarder": forwarder.id,
                      "lines": sorted({ln.no for ln in s.lines}), "mode": s.mode, "equipment": equipment,
                      "insurance_wanted": insurance_wanted, "dangerous": dangerous.strip() if dangerous else None,
                      "issue_date": issue_date.isoformat(), "reply_by": reply_by.isoformat(),
                      "order_date": order_date.isoformat(), "langs": list(langs), "cargo": summary}
            record_path = folder(data_dir, s.id) / "frq" / (request_id + ".json")
            io_utf8.atomic_write_json(record_path, record)
    except ArithmeticError as exc:  # a corrupt decimal or a date out of range
        raise _invalid("a figure of shipment %r cannot be worked out: %s" % (s.id, exc))
    return {"number": number, "request": record, "html": str(html_path), "xlsx": str(xlsx_path),
            "record_file": str(record_path), "warnings": [dataclasses.asdict(i) for i in warnings]}


# ====================================================================== forwarder replies and the comparison (design 6.7)
PLACES = tuple(landed.COMPONENTS) + ("outside",)  # where a charge outside the five items can be put
_NUMBER = re.compile(r"\d+(\.\d+)?", re.ASCII)  # a canonical decimal string: digits, one point, no sign, no thousands mark
_WHOLE = re.compile(r"\d{1,6}", re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
_REPLY_ID = re.compile(r"[A-Za-z0-9_-]{1,80}_[0-9]+")
_CURRENCY = re.compile(r"[A-Z]{3}", re.ASCII)
_SURROGATE = re.compile("[\ud800-\udfff]")
_REPLY_KEYS = ("request", "forwarder", "received", "source", "currency", "items", "others", "transit_days",
               "valid_until", "free_days", "conditions")
_CHARGE_KEYS = ("name", "amount", "placed_on")
_MAX_AMOUNT = Decimal(10) ** 12
_MAX_DAYS = 365
REPLIES_DIR = "freplies"  # apart from the suppliers' ``replies/``: the two kinds of record differ


@dataclass
class Charge:
    """A charge the forwarder lists besides its five items. ``placed_on`` is a component, "outside", or ``None`` (the
    user has not said where it belongs)."""
    name: str
    amount: Decimal
    placed_on: Optional[str]


@dataclass
class FreightReply:
    """What a forwarder answered to one freight request. ``None`` is "not quoted", never 0. All amounts are in
    ``currency``."""
    id: str  # "<request>_<n>", given when the reply is recorded
    request: str
    forwarder_id: str
    received: str
    source: str
    currency: str
    items: Dict[str, Optional[Decimal]]  # the five components
    others: List[Charge]
    transit_days: Optional[int]
    valid_until: Optional[str]
    free_days: Optional[int]
    conditions: Optional[str]
    asked_cargo: Optional[dict] = None  # the cargo the request asked about, copied in when the reply is recorded


@contextlib.contextmanager
def held(data_dir, sid: str):
    """Hold the shipment folder's lock for a whole read or read-modify-write (the same thread may take it again). A
    shipment that is not there is refused before any lock file could make a folder for it."""
    base = folder(data_dir, sid)
    if not (base / shipment_mod.FILE_NAME).is_file():
        raise ShipmentError("E_SHIPMENT_NOT_FOUND", "there is no shipment %r in %s" % (sid, Path(data_dir) / "shipments"))
    with shipment_mod.locked(data_dir, sid):
        yield


def _refuse(where: str, field_name: str, message: str) -> FreightError:
    return FreightError("E_REPLY_INVALID", "%s, field %r: %s" % (where, field_name, message))


def _rtext(value, where: str, name: str, required: bool = False) -> Optional[str]:
    if value is None:
        if required:
            raise _refuse(where, name, "is needed")
        return None
    if not isinstance(value, str):
        raise _refuse(where, name, "must be a text, not %r" % (value,))
    found = sheets._BAD_CHAR.search(value)
    if found:
        raise _refuse(where, name, "holds a control character (%r); paste the text again without it" % found.group())
    if _SURROGATE.search(value):
        raise _refuse(where, name, "holds a character that cannot be stored (a lone surrogate); paste the text again")
    value = value.strip()
    if not value:
        if required:
            raise _refuse(where, name, "is empty")
        return None
    return value


def _ramount(value, where: str, name: str, currency: str) -> Decimal:
    if not isinstance(value, str) or len(value) > 20 or not _NUMBER.fullmatch(value):
        raise _refuse(where, name, "%r is not a plain decimal string such as 150.00 (digits and a point; a comma is not "
                      "a decimal point). If the forwarder gave a range or 'on request', use null and keep the text in "
                      "conditions" % (value,))
    number = Decimal(value)
    if number <= 0:
        raise _refuse(where, name, "%r must be above 0 (use null for 'not quoted')" % (value,))
    if number >= _MAX_AMOUNT:
        raise _refuse(where, name, "%r is too large" % (value,))
    try:
        money.to_minor(number, currency)
    except ValueError:
        raise _refuse(where, name, "%r has more decimals than %s allows" % (value, currency)) from None
    return number


def _rcount(value, where: str, name: str, minimum: int) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not (isinstance(value, int) or (isinstance(value, str) and _WHOLE.fullmatch(value))):
        raise _refuse(where, name, "%r must be a whole number of days (digits only)" % (value,))
    number = int(value)
    if not minimum <= number <= _MAX_DAYS:
        raise _refuse(where, name, "%r must be from %d to %d days (use null for 'not stated')" % (value, minimum, _MAX_DAYS))
    return number


def _rday(value, where: str, name: str, required: bool = False) -> Optional[str]:
    if value is None:
        if required:
            raise _refuse(where, name, "the date is needed, as YYYY-MM-DD")
        return None
    try:
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise _refuse(where, name, "%r must be a date as YYYY-MM-DD" % (value,)) from None
    return value


def _rcurrency(value, where: str) -> str:
    if not isinstance(value, str) or not _CURRENCY.fullmatch(value) or not docmodel.known_currency(value):
        raise _refuse(where, "currency", "%r must be a known currency code of 3 capital letters, such as USD" % (value,))
    return value


def _check_keys(data, allowed, where: str) -> None:
    if not isinstance(data, dict):
        raise FreightError("E_REPLY_INVALID", "%s must be a JSON object, not %r" % (where, data))
    unknown = sorted(set(map(str, data)) - set(allowed))
    if unknown:
        raise _refuse(where, unknown[0], "unknown field (the fields are %s)" % ", ".join(allowed))


def _read_body(data: dict, where: str) -> dict:
    """The parts shared by a new reply and a stored one: everything but the request, the forwarder and the id."""
    currency = _rcurrency(data.get("currency"), where)
    raw_items = data.get("items", {})
    if not isinstance(raw_items, dict):
        raise _refuse(where, "items", "must be an object of the five items, not %r" % (raw_items,))
    _check_keys(raw_items, landed.COMPONENTS, where + ", field 'items'")
    items = {c: (None if raw_items.get(c) is None else _ramount(raw_items[c], where, c, currency))
             for c in landed.COMPONENTS}
    raw_others = data.get("others", [])
    if not isinstance(raw_others, list):
        raise _refuse(where, "others", "must be a list of charges, not %r" % (raw_others,))
    others: List[Charge] = []
    seen = set()
    for i, raw in enumerate(raw_others):
        here = "%s, charge %d" % (where, i + 1)
        _check_keys(raw, _CHARGE_KEYS, here)
        name = _rtext(raw.get("name"), here, "name", required=True)
        if textfold.fold(name) in seen:
            raise _refuse(here, "name", "%r is listed twice; give each charge its own name" % name)
        seen.add(textfold.fold(name))
        placed = raw.get("placed_on")
        if placed is not None and (not isinstance(placed, str) or placed not in PLACES):
            raise _refuse(here, "placed_on", "%r must be one of %s, or null" % (placed, ", ".join(PLACES)))
        others.append(Charge(name, _ramount(raw.get("amount"), here, "amount", currency), placed))
    if all(v is None for v in items.values()) and not others:
        raise _refuse(where, "items", "the reply quotes no amount at all (nothing to record)")
    return {"currency": currency, "items": items, "others": others,
            "transit_days": _rcount(data.get("transit_days"), where, "transit_days", 1),
            "valid_until": _rday(data.get("valid_until"), where, "valid_until"),
            "free_days": _rcount(data.get("free_days"), where, "free_days", 0),
            "conditions": _rtext(data.get("conditions"), where, "conditions")}


def read_reply(data: dict, s: Shipment, request: dict) -> FreightReply:
    """Check one forwarder answer to ``request`` and make a ``FreightReply`` (no id yet). Amounts are plain decimal
    strings above 0 only ("1050,00" is refused, so is "0"); what the forwarder did not quote is ``None``. Raises
    ``E_REPLY_INVALID`` naming the field."""
    where = "the reply"
    _check_keys(data, _REPLY_KEYS, where)
    if request.get("shipment") != s.id:
        raise _refuse(where, "request", "freight request %r belongs to shipment %r, not %r"
                      % (request.get("id"), request.get("shipment"), s.id))
    if data.get("request") != request.get("id"):
        raise _refuse(where, "request", "%r is not the freight request %r" % (data.get("request"), request.get("id")))
    if data.get("forwarder") not in (None, request.get("forwarder")):
        raise _refuse(where, "forwarder", "%r is not the forwarder %r the request went to"
                      % (data.get("forwarder"), request.get("forwarder")))
    received = _rday(data.get("received"), where, "received", required=True)
    if data.get("source") not in sourcing.REPLY_SOURCES:
        raise _refuse(where, "source", "%r must be one of %s" % (data.get("source"), ", ".join(sourcing.REPLY_SOURCES)))
    return FreightReply(id="", request=request["id"], forwarder_id=request["forwarder"], received=received,
                        source=data["source"], **_read_body(data, where))


def _plain(obj):
    """Dataclasses, Decimals and tuples as JSON data: a number is kept as its decimal string, never a float."""
    if dataclasses.is_dataclass(obj):
        return {f.name: _plain(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(x) for x in obj]
    return obj


def reply_to_dict(reply: FreightReply) -> dict:
    return _plain(reply)


def _from_record(rec: dict, name: str) -> FreightReply:
    where = "reply file %s" % name
    if not isinstance(rec, dict):
        raise FreightError("E_REPLY_INVALID", "%s must hold a JSON object" % where)
    for key in ("id", "request", "forwarder_id", "received", "source"):
        if not isinstance(rec.get(key), str):
            raise _refuse(where, key, "is missing or not a text")
    _rday(rec["received"], where, "received", required=True)
    asked = rec.get("asked_cargo")
    return FreightReply(id=rec["id"], request=rec["request"], forwarder_id=rec["forwarder_id"], received=rec["received"],
                        source=rec["source"], asked_cargo=asked if isinstance(asked, dict) else None,
                        **_read_body(rec, where))


def load_request(data_dir, sid: str, request_id) -> dict:
    """The record of a freight request made by ``build_request`` (``frq/<id>.json``)."""
    if not isinstance(request_id, str) or not _NAME.fullmatch(request_id):
        raise _refuse("the reply", "request", "%r is not a freight request id" % (request_id,))
    with held(data_dir, sid):
        path = folder(data_dir, sid) / "frq" / (request_id + ".json")
        if not path.is_file():
            raise _refuse("the reply", "request", "shipment %r has no freight request %r (build the request first)"
                          % (sid, request_id))
        try:
            rec = io_utf8.read_json(path)
        except (OSError, ValueError) as exc:
            raise FreightError("E_REPLY_INVALID", "freight request %r cannot be read: %s" % (request_id, exc))
    if not isinstance(rec, dict) or not isinstance(rec.get("id"), str) or not isinstance(rec.get("forwarder"), str):
        raise FreightError("E_REPLY_INVALID", "freight request %r is not a request record" % request_id)
    return rec


def record_reply(data_dir, sid: str, reply: FreightReply) -> Path:
    """Write the reply as ``freplies/<request>_<n>.json`` (n counts up per request) and give it its id. An earlier reply
    is never changed or deleted: ``current_replies`` decides which answer stands."""
    with held(data_dir, sid):
        asked = load_request(data_dir, sid, reply.request).get("cargo")
        reply.asked_cargo = dict(asked) if isinstance(asked, dict) else None
        base = folder(data_dir, sid) / REPLIES_DIR
        taken = [int(m.group(1)) for p in base.glob(reply.request + "_*.json")
                 for m in [re.fullmatch(re.escape(reply.request) + r"_(\d+)\.json", p.name)] if m]
        reply.id = "%s_%d" % (reply.request, max(taken, default=0) + 1)
        path = base / (reply.id + ".json")
        io_utf8.atomic_write_json(path, reply_to_dict(reply))
    return path


def _load_replies(data_dir, sid: str) -> List[Tuple[int, FreightReply]]:
    base = folder(data_dir, sid) / REPLIES_DIR
    found = []
    for path in base.glob("*.json") if base.is_dir() else []:
        m = re.fullmatch(r"(.+)_(\d+)\.json", path.name)
        if not m:
            continue
        try:
            found.append((int(m.group(2)), _from_record(io_utf8.read_json(path), path.name)))
        except FreightError:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            raise FreightError("E_REPLY_INVALID", "reply file %s cannot be read: %s" % (path.name, exc))
    return sorted(found, key=lambda x: (x[1].request, x[0]))


def current_replies(data_dir, sid: str) -> Tuple[List[FreightReply], List[FreightReply]]:
    """``(current, superseded)``. For one request the answer with the latest ``received`` date stands; on a tie the one
    recorded last. Nothing is deleted. Answers to different requests (to one forwarder or to several) all stand."""
    with held(data_dir, sid):
        loaded = _load_replies(data_dir, sid)
    best: Dict[str, Tuple[Tuple[str, int], str]] = {}
    for number, reply in loaded:
        rank = (reply.received, number)
        if reply.request not in best or rank > best[reply.request][0]:
            best[reply.request] = (rank, reply.id)
    current = [r for _, r in loaded if best[r.request][1] == r.id]
    superseded = [r for _, r in loaded if best[r.request][1] != r.id]
    return current, superseded


# ------------------------------------------------------------------ amounts from other sources (an insurer, a tariff)
def _other_invalid(message: str) -> FreightError:
    return FreightError("E_OTHER_SOURCE_INVALID", message)


def parse_amount(text, name: str = "amount") -> Decimal:
    """A plain decimal string such as 120.00 (a comma is refused, as in a reply)."""
    if not isinstance(text, str) or len(text) > 20 or not _NUMBER.fullmatch(text):
        raise _other_invalid("%s %r is not a plain decimal string such as 120.00 (digits and a point, no comma)"
                             % (name, text))
    return Decimal(text)


def add_other_source(data_dir, sid: str, component: str, amount: Decimal, currency: str, source: str) -> None:
    """Record an amount for one of the five items that does not come from a forwarder (the insurer's premium, a terminal
    tariff): one per item, with where it came from. A new entry for the same item replaces the old one. It fills only
    an item a forwarder did not quote. Stored in minor units in ``other_sources.json``."""
    if not isinstance(component, str) or component not in landed.COMPONENTS:
        raise _other_invalid("%r is not one of the five items (%s)" % (component, ", ".join(landed.COMPONENTS)))
    if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= 0 or amount >= _MAX_AMOUNT:
        raise _other_invalid("the amount must be a number above 0, not %r (a missing amount is not entered at all)"
                             % (amount,))
    if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency) or not docmodel.known_currency(currency):
        raise _other_invalid("%r is not a known currency code of 3 capital letters" % (currency,))
    try:
        minor = money.to_minor(amount, currency)
    except ValueError as exc:
        raise _other_invalid(str(exc))
    if not isinstance(source, str) or not source.strip():
        raise _other_invalid("say where the amount comes from (the source text is empty)")
    if sheets._BAD_CHAR.search(source) or _SURROGATE.search(source):
        raise _other_invalid("the source text holds a character that cannot be stored")
    with held(data_dir, sid):
        path = folder(data_dir, sid) / "other_sources.json"
        stored = _read_other(path)
        stored[component] = {"amount_minor": minor, "currency": currency, "source": source.strip()}
        io_utf8.atomic_write_json(path, dict(sorted(stored.items())))


def _read_other(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        stored = io_utf8.read_json(path)
        for comp, x in stored.items():
            if (comp not in landed.COMPONENTS or isinstance(x["amount_minor"], bool) or not isinstance(x["amount_minor"], int)
                    or x["amount_minor"] <= 0 or not docmodel.known_currency(x["currency"])
                    or not isinstance(x["source"], str)):
                raise ValueError("entry %r is not valid" % (comp,))
        return stored
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _other_invalid("other_sources.json cannot be read: %s" % exc)


def load_other_sources(data_dir, sid: str) -> Dict[str, Tuple[Decimal, str, str]]:
    """``{item: (amount, currency, source)}``; empty when none was entered."""
    with held(data_dir, sid):
        stored = _read_other(folder(data_dir, sid) / "other_sources.json")
    return {comp: (Decimal(x["amount_minor"]).scaleb(-money.exponent(x["currency"])), x["currency"], x["source"])
            for comp, x in stored.items()}


# ------------------------------------------------------------------ placing a charge
def _charge_invalid(message: str) -> FreightError:
    return FreightError("E_CHARGE_INVALID", message)


def place_charge(data_dir, sid: str, reply_id: str, charge_name: str, placed_on: str) -> None:
    """Say where one of a reply's extra charges belongs: on one of the five items (it is added to that item before the
    item is converted) or "outside" (listed, never added). The item must be one the forwarder quoted."""
    if not isinstance(placed_on, str) or placed_on not in PLACES:
        raise _charge_invalid("%r must be one of %s" % (placed_on, ", ".join(PLACES)))
    if not isinstance(reply_id, str) or not _REPLY_ID.fullmatch(reply_id):
        raise _charge_invalid("%r is not a freight reply id (such as draft-fwd-x-FTL_1)" % (reply_id,))
    if not isinstance(charge_name, str) or not charge_name.strip():
        raise _charge_invalid("the charge name is empty")
    with held(data_dir, sid):
        path = folder(data_dir, sid) / REPLIES_DIR / (reply_id + ".json")
        if not path.is_file():
            raise _charge_invalid("shipment %r has no freight reply %r" % (sid, reply_id))
        try:
            reply = _from_record(io_utf8.read_json(path), path.name)
        except FreightError as exc:
            raise _charge_invalid(str(exc))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            raise _charge_invalid("reply file %s cannot be read: %s" % (path.name, exc))
        match = [c for c in reply.others if textfold.fold(c.name) == textfold.fold(charge_name.strip())]
        if not match:
            raise _charge_invalid("reply %r has no charge %r (its charges: %s)" % (
                reply_id, charge_name, ", ".join(c.name for c in reply.others) or "none"))
        if placed_on in landed.COMPONENTS and reply.items[placed_on] is None:
            raise _charge_invalid("reply %r quotes no %s, so a charge cannot be added to it" % (reply_id, placed_on))
        match[0].placed_on = placed_on
        io_utf8.atomic_write_json(path, reply_to_dict(reply))


# ------------------------------------------------------------------ the comparison
@dataclass
class FreightCandidate:
    """One forwarder answer worked into the shipment's currency. ``None`` is "not known", never 0. ``items_minor`` has
    the five items; ``item_source`` says "forwarder" or "other" for each item that has an amount. ``seller_total_minor``
    adds only the items the rule puts on the seller."""
    reply_id: str
    forwarder_id: str
    status: str  # "comparable" | "knocked_out" | "not_comparable"
    reasons: List[str]
    items_minor: Dict[str, Optional[int]]
    item_source: Dict[str, str]
    seller_total_minor: Optional[int]
    unplaced: List[str]
    arrival: Optional[str]
    outside: List[str] = field(default_factory=list)
    transit_days: Optional[int] = None


class _Stop(Exception):
    """A step cannot proceed: the item (or the candidate) is not comparable yet, for this reason."""


def _to_shipment_currency(minor: int, frm: str, to: str, table: Optional["fx.RateTable"]) -> int:
    if frm == to:
        return minor
    if table is None:
        raise _Stop("no rate table given (needed to convert %s to %s)" % (frm, to))
    for cur in (frm, to):
        if cur != table.base and cur not in table.quotes:
            raise _Stop("no rate for %s in %s %s" % (cur, table.source.upper(), table.rate_date))
    try:
        if fx.rate(table, frm, to) <= 0:
            raise _Stop("the rate for %s to %s in %s %s is not usable" % (frm, to, table.source.upper(), table.rate_date))
        return fx.convert(minor, frm, to, table)
    except (ArithmeticError, LookupError) as exc:
        raise _Stop("%s to %s cannot be converted: %s" % (frm, to, exc))


def _amount_minor(amount: Decimal, currency: str) -> int:
    try:
        return money.to_minor(amount, currency)
    except (ValueError, ArithmeticError) as exc:
        raise _Stop("%s %s cannot be worked out: %s" % (amount, currency, exc))


def _other_currency(entry) -> Optional[str]:
    if isinstance(entry, dict):
        return entry.get("currency")
    return entry[1] if isinstance(entry, (tuple, list)) and len(entry) > 1 else None


def _other_minor(entry) -> Tuple[int, str]:
    """``(minor units, currency)`` of an other-source entry: ``load_other_sources``' tuple or the stored dict."""
    try:
        if isinstance(entry, dict):
            return int(entry["amount_minor"]), entry["currency"]
        return _amount_minor(entry[0], entry[1]), entry[1]
    except (KeyError, TypeError, IndexError, ValueError, ArithmeticError):
        raise _Stop("the other-source amount cannot be read")


def charge_roles(reply: FreightReply) -> Tuple[Dict[str, Decimal], List[Charge], List[Charge]]:
    """``(added per item, unplaced, outside)`` of a reply's charges. A charge placed on an item the forwarder did not
    quote counts as unplaced (it is not lost, and not added to an amount that does not exist)."""
    added: Dict[str, Decimal] = {}
    unplaced: List[Charge] = []
    outside: List[Charge] = []
    for ch in reply.others:
        if ch.placed_on == "outside":
            outside.append(ch)
        elif ch.placed_on in landed.COMPONENTS and reply.items.get(ch.placed_on) is not None:
            added[ch.placed_on] = added.get(ch.placed_on, Decimal(0)) + ch.amount
        else:
            unplaced.append(ch)
    return added, unplaced, outside


def latest_ready(points: Iterable[Pickup]) -> Optional[date]:
    """The latest ready date over the pickups; ``None`` when there are none or any one has no date yet."""
    dates = [p.ready_date for p in points]
    if not dates or any(x is None for x in dates):
        return None
    return max(date.fromisoformat(x) for x in dates)


def _charge_text(ch: Charge, currency: str, lang: str = "en") -> str:
    try:
        return "%s %s %s" % (ch.name, money.format_minor(money.to_minor(ch.amount, currency), currency, lang), currency)
    except (ValueError, ArithmeticError):
        return "%s %s %s" % (ch.name, ch.amount, currency)


def _judge(c: FreightCandidate, reply: FreightReply, s: Shipment, as_of: date, latest: Optional[date]) -> List[str]:
    """Arrival, the promised date and the validity: fills ``c.arrival``, adds gap reasons, returns the knock-outs."""
    out: List[str] = []
    if reply.transit_days is None:
        c.reasons.append("transit time not stated (gap): the arrival cannot be worked out")
    elif latest is None:
        c.reasons.append("the ready date of the goods is not known yet: the arrival cannot be worked out")
    else:
        try:
            c.arrival = (latest + timedelta(days=reply.transit_days)).isoformat()
        except OverflowError:
            c.reasons.append("transit time %s days is out of range: the arrival cannot be worked out" % reply.transit_days)
    if c.arrival is not None:
        if not s.promised_date:
            c.reasons.append("promised delivery date missing: the arrival is not checked against it")
        elif date.fromisoformat(c.arrival) > date.fromisoformat(s.promised_date):
            out.append("arrives %s, after the promised delivery date %s" % (c.arrival, s.promised_date))
    if reply.valid_until is None:
        c.reasons.append("validity not stated (gap)")
    elif date.fromisoformat(reply.valid_until) < as_of:
        out.append("the quote was valid until %s, before the comparison date %s" % (reply.valid_until, as_of.isoformat()))
    return out


def _build(reply: FreightReply, s: Shipment, others: Dict[str, Any], table, as_of: date,
           latest: Optional[date]) -> FreightCandidate:
    c = FreightCandidate(reply_id=reply.id, forwarder_id=reply.forwarder_id, status="comparable", reasons=[],
                         items_minor={k: None for k in landed.COMPONENTS}, item_source={}, seller_total_minor=None,
                         unplaced=[], arrival=None, outside=[], transit_days=reply.transit_days)
    added, unplaced, outside = charge_roles(reply)
    c.unplaced, c.outside = [x.name for x in unplaced], [x.name for x in outside]
    for ch in unplaced:
        c.reasons.append("charge %s is not placed on an item: it is not in the total" % _charge_text(ch, reply.currency))
    try:
        seller = [k for k in landed.COMPONENTS if incoterms.includes(s.rule, k)]
    except ValueError as exc:
        raise FreightError("E_COMPARE_INVALID", "shipment %r: %s" % (s.id, exc))
    blocked: List[str] = []
    for comp in landed.COMPONENTS:
        mine = comp in seller
        try:
            base = reply.items.get(comp)
            if base is not None:
                minor, frm, src = _amount_minor(base + added.get(comp, Decimal(0)), reply.currency), reply.currency, "forwarder"
            elif comp in others:
                (minor, frm), src = _other_minor(others[comp]), "other"
            else:
                if mine:
                    blocked.append("%s: no amount from the forwarder or from another source" % comp)
                continue
            c.items_minor[comp] = _to_shipment_currency(minor, frm, s.currency, table)
            c.item_source[comp] = src
        except _Stop as stop:
            if mine:
                blocked.append("%s: %s" % (comp, stop))
            else:
                c.reasons.append("%s (the buyer pays, not ranked) cannot be converted: %s" % (comp, stop))
    if not seller:
        blocked.append("rule %s puts none of the five items on the seller: there is nothing to rank" % s.rule)
    knock = _judge(c, reply, s, as_of, latest)
    if blocked:
        c.status = "not_comparable"
        c.reasons = blocked + c.reasons
    else:
        c.seller_total_minor = sum(c.items_minor[k] for k in seller)
    if knock:
        c.reasons = knock + c.reasons
        if c.status == "comparable":
            c.status = "knocked_out"
    return c


def compare(s: Shipment, replies: List[FreightReply], other_sources: Dict[str, Any], table: Optional["fx.RateTable"],
            as_of: date, latest_ready: Optional[date]) -> Tuple[List[FreightCandidate], Optional[str]]:
    """Every current forwarder answer worked into the shipment's currency, item by item (each converted on its own,
    half up), knocked out where it cannot meet the promised date or has expired, and the recommendation: the forwarder
    of the comparable answer with the lowest seller total (tie: shorter transit, then reply id). An item the forwarder
    did not quote takes the other-source amount; each answer carries every amount in full. Nothing is awarded."""
    built = [_build(r, s, other_sources, table, as_of, latest_ready) for r in replies]

    def rank(c):
        return (c.seller_total_minor, c.transit_days if c.transit_days is not None else 10 ** 9, c.reply_id)
    ok = sorted((c for c in built if c.status == "comparable"), key=rank)
    out = sorted((c for c in built if c.status == "knocked_out"), key=rank)
    rest = sorted((c for c in built if c.status == "not_comparable"), key=lambda c: (c.forwarder_id, c.reply_id))
    return ok + out + rest, (ok[0].forwarder_id if ok else None)


def _fmt(minor: Optional[int], currency: Optional[str], lang: str) -> Optional[str]:
    if minor is None or currency is None:
        return None
    return "%s %s" % (money.format_minor(minor, currency, lang), currency)


def comparison_sheet(s: Shipment, candidates: List[FreightCandidate], replies: List[FreightReply],
                     other_sources: Dict[str, Any], table: Optional["fx.RateTable"], as_of: date,
                     latest: Optional[date], superseded: Optional[List[FreightReply]] = None,
                     langs: Optional[List[str]] = None) -> sheets.Sheet:
    """The comparison for the user's own eyes (``workings/``): no brand, every item on its own, where each amount came
    from, the reasons, the charges not placed, the recommendation, every rate used (also for an other source's
    currency) and the replies that were superseded."""
    langs = list(langs or ["en"])
    lang = langs[0]
    by_id = {r.id: r for r in replies}
    seller = [k for k in landed.COMPONENTS if incoterms.includes(s.rule, k)]
    rows = []
    used = set()
    for c in candidates:
        r = by_id.get(c.reply_id)
        row = {"forwarder": c.forwarder_id, "reply": c.reply_id, "status": bilingual("cmp_status_" + c.status, langs),
               "quoted_in": None if r is None else r.currency}
        for comp in landed.COMPONENTS:
            text = _fmt(c.items_minor[comp], s.currency, lang)
            if text is not None:
                if c.item_source.get(comp) == "other":
                    text += " (%s)" % bilingual("fcmp_tag_other", langs)
                if comp not in seller:
                    text += " (%s)" % bilingual("fcmp_tag_buyer", langs)
                cur = None if r is None else (r.currency if c.item_source.get(comp) == "forwarder"
                                              else _other_currency(other_sources.get(comp)))
                if cur and cur != s.currency:
                    used.add(cur)
            row[comp] = text
        row.update({"seller_total": _fmt(c.seller_total_minor, s.currency, lang),
                    "transit": None if c.transit_days is None else str(c.transit_days),
                    "arrival": None if c.arrival is None else dmy(c.arrival),
                    "valid_until": None if r is None or r.valid_until is None else dmy(r.valid_until),
                    "free_days": None if r is None or r.free_days is None else str(r.free_days),
                    "reasons": "; ".join(c.reasons) or None,
                    "unplaced": None, "outside": None, "conditions": None if r is None else r.conditions})
        if r is not None:
            _, unplaced, outside = charge_roles(r)
            row["unplaced"] = "; ".join(_charge_text(x, r.currency, lang) for x in unplaced) or None
            row["outside"] = "; ".join(_charge_text(x, r.currency, lang) for x in outside) or None
        rows.append(row)
    keys = ("forwarder", "reply", "status", "quoted_in") + tuple(landed.COMPONENTS) + (
        "seller_total", "transit", "arrival", "valid_until", "free_days", "reasons", "unplaced", "outside", "conditions")
    label = {"forwarder": "fcmp_forwarder", "reply": "cmp_reply", "status": "cmp_status", "quoted_in": "fcmp_quoted_in",
             "seller_total": "fcmp_seller_total", "transit": "fcmp_transit", "arrival": "fcmp_arrival",
             "valid_until": "fcmp_valid_until", "free_days": "fcmp_free_days", "reasons": "cmp_reasons",
             "unplaced": "fcmp_unplaced", "outside": "fcmp_outside", "conditions": "fcmp_conditions"}
    columns = [sheets.Column(k, label.get(k) or "fcmp_c_" + k) for k in keys]
    best = next((c for c in candidates if c.status == "comparable"), None)
    recommended = [] if best is None else [{
        "forwarder": best.forwarder_id, "reply": best.reply_id, "seller_total": _fmt(best.seller_total_minor, s.currency, lang)}]
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "cmp_as_of", dmy(as_of.isoformat())),
              sheets.Field("currency", "currency", s.currency), sheets.Field("rule", "fcmp_rule", "%s %s" % (s.rule, s.named_place)),
              sheets.Field("latest_ready", "fcmp_latest_ready", None if latest is None else dmy(latest.isoformat())),
              sheets.Field("promised", "fcmp_promised", None if not s.promised_date else dmy(s.promised_date))]
    notes = []
    if table is not None:
        fields.append(sheets.Field("rate_table", "cmp_rate_table", "%s %s %s" % (
            table.source.upper(), table.rate_date, table.rate_type)))
        for cur in sorted(used):
            try:
                text = fx.rate_text(table, cur, s.currency)
            except (LookupError, ArithmeticError):
                text = None
            fields.append(sheets.Field("rate_" + cur, "cmp_rate", text))
        notes.extend(i.message for i in sourcing.rate_warnings(table, as_of))
    else:
        fields.append(sheets.Field("rate_table", "cmp_rate_table", None))
    notes.append(bilingual("fcmp_note_limits", langs))
    notes.append(bilingual("fcmp_note_recommendation", langs))
    tables = [sheets.Table("candidates", "fcmp_candidates", columns, rows),
              sheets.Table("recommended", "cmp_recommended", [
                  sheets.Column("forwarder", "fcmp_forwarder"), sheets.Column("reply", "cmp_reply"),
                  sheets.Column("seller_total", "fcmp_seller_total")], recommended)]
    if other_sources:
        os_rows = []
        for comp in landed.COMPONENTS:
            entry = other_sources.get(comp)
            if entry is None:
                continue
            try:
                minor, cur = _other_minor(entry)
            except _Stop:
                continue
            source = entry["source"] if isinstance(entry, dict) else entry[2]
            os_rows.append({"item": bilingual("frq_c_" + comp, langs), "amount": _fmt(minor, cur, lang), "source": source})
        tables.append(sheets.Table("other_sources", "fcmp_other_sources", [
            sheets.Column("item", "fcmp_os_item"), sheets.Column("amount", "fcmp_os_amount"),
            sheets.Column("source", "fcmp_os_source")], os_rows))
    if superseded:
        tables.append(sheets.Table("superseded", "cmp_superseded", [
            sheets.Column("reply", "cmp_reply"), sheets.Column("forwarder", "fcmp_forwarder"),
            sheets.Column("received", "cmp_received")],
            [{"reply": r.id, "forwarder": r.forwarder_id, "received": dmy(r.received)} for r in superseded]))
    return sheets.Sheet(kind="freight_comparison", title="fcmp_title", langs=langs, issue_date=as_of.isoformat(),
                        number=None, banner=None, fields=fields, tables=tables, notes=notes)


# ------------------------------------------------------------------ the award (design 6.6)
def _award_error(code: str, message: str) -> FreightError:
    return FreightError(code, message)


def _cost_text(minor: int, currency: str) -> str:
    return format(Decimal(minor).scaleb(-money.exponent(currency)), "f")


def _same_award(old: dict, forwarder_id: str, reply_id: str, costs: Dict[str, Optional[str]]) -> bool:
    return (old.get("forwarder") == forwarder_id and old.get("reply") == reply_id
            and all(shipment_mod._same_amount(old["costs"].get(k), costs[k]) for k in landed.COMPONENTS))


def award(data_dir, s: Shipment, forwarder_id: str, as_of: date, order_date: date, table: Optional["fx.RateTable"],
          prefer_other=frozenset(), force: bool = False, dry_run: bool = False, reply_id: Optional[str] = None) -> dict:
    """Record the user's forwarder choice and write the five cost items into the shipment's landed input.

    Nothing is awarded on Caravan's own: ``forwarder_id`` is the user's choice (and ``reply_id`` which of its answers, when
    the forwarder has more than one current). The comparison is run again. Each item takes the forwarder's amount where
    quoted, else the other source's; ``prefer_other`` names the items where the other source wins. An item with neither is
    ``None`` with ``W_COST_MISSING``. An answer that is not comparable is ``E_AWARD_NOT_COMPARABLE``, one with a charge not
    placed on an item is ``E_AWARD_UNPLACED_CHARGE`` (place it with ``freight place``; no flag overrides this), a knocked-out
    one is allowed with ``W_AWARD_KNOCKED_OUT``. The landed input is written through the same checks as the supplier award
    (``E_AWARD_STALE``, ``E_AWARD_EXISTS`` unless ``force``); while the supplier award is not complete, or no longer fits the
    shipment, the freight award is kept (``W_LANDED_PENDING``) and the landed input is written with the next supplier
    award. A reply to a request asked for other cargo than today's warns ``W_FREIGHT_CARGO_CHANGED``. With ``dry_run`` the checks run and nothing is written.
    The folder lock is held from the first read to the last write. Returns ``{"award", "issues", "landed_written"}``."""
    if not isinstance(forwarder_id, str) or not re.fullmatch(contacts_mod.ID_PATTERN, forwarder_id):
        raise _award_error("E_AWARD_INVALID", "%r is not a forwarder id (1-40 letters, digits, - or _)" % (forwarder_id,))
    if reply_id is not None and (not isinstance(reply_id, str) or not _REPLY_ID.fullmatch(reply_id)):
        raise _award_error("E_AWARD_INVALID", "%r is not a freight reply id" % (reply_id,))
    prefer = set(prefer_other or ())
    unknown = sorted(str(x) for x in prefer if x not in landed.COMPONENTS)
    if unknown:
        raise _award_error("E_AWARD_INVALID", "--prefer-other names %s; it must be among %s" % (
            ", ".join(unknown), ", ".join(landed.COMPONENTS)))
    with held(data_dir, s.id):
        s = shipment_mod.load(data_dir, s.id)
        current, _ = current_replies(data_dir, s.id)
        others = load_other_sources(data_dir, s.id)
        supplier_award = shipment_mod.load_award(data_dir, s.id)
        sup_current, sup_superseded = sourcing.current_replies(data_dir, s.id)
        points = pickups(s, supplier_award, sup_current + sup_superseded, contacts_mod.load(data_dir), order_date)
        latest = latest_ready(points)
        candidates, recommended = compare(s, current, others, table, as_of, latest)
        mine = [c for c in candidates if c.forwarder_id == forwarder_id]
        if not mine:
            raise _award_error("E_AWARD_INVALID", "%r has no current reply to a freight request" % forwarder_id)
        if reply_id is not None:
            mine = [c for c in mine if c.reply_id == reply_id]
            if not mine:
                raise _award_error("E_AWARD_INVALID", "%r has no current reply %r" % (forwarder_id, reply_id))
        elif len(mine) > 1:
            raise _award_error("E_AWARD_INVALID", "%r has %d current replies (%s): choose one by its reply id (--reply)" % (
                forwarder_id, len(mine), ", ".join(c.reply_id for c in mine)))
        chosen = mine[0]
        if chosen.status == "not_comparable":
            raise _award_error("E_AWARD_NOT_COMPARABLE", "the answer %s of %r is not comparable yet (%s), so it cannot be "
                               "awarded" % (chosen.reply_id, forwarder_id, "; ".join(chosen.reasons) or "no reason given"))
        if chosen.unplaced:
            raise _award_error("E_AWARD_UNPLACED_CHARGE", "the answer %s of %r has a charge not placed on an item (%s): it "
                               "would be left out of the costs; place it first (freight place --reply %s --charge NAME "
                               "--on ITEM, or --on outside)" % (chosen.reply_id, forwarder_id, ", ".join(chosen.unplaced),
                                                                chosen.reply_id))
        minors: Dict[str, Optional[int]] = dict(chosen.items_minor)
        source: Dict[str, Optional[str]] = {k: chosen.item_source.get(k) for k in landed.COMPONENTS}
        for comp in sorted(prefer):
            if comp not in others:
                raise _award_error("E_AWARD_INVALID", "--prefer-other %s: no other-source amount was entered for it "
                                   "(freight other)" % comp)
            try:
                minor, frm = _other_minor(others[comp])
                minors[comp] = _to_shipment_currency(minor, frm, s.currency, table)
            except _Stop as stop:
                raise _award_error("E_AWARD_NOT_COMPARABLE", "the other-source amount for %s cannot be used: %s" % (comp, stop))
            source[comp] = "other"
        issues: List[Issue] = []
        if chosen.status == "knocked_out":
            issues.append(Issue("W_AWARD_KNOCKED_OUT", "warning", "%s is knocked out (%s); the choice stands" % (
                chosen.reply_id, "; ".join(chosen.reasons)), None))
        if latest is None:  # no supplier award yet (or a ready date is unknown): the late-arrival knock-out could not run
            issues.append(Issue("W_READY_UNKNOWN", "warning", "the ready date of the goods is not known yet (the suppliers are "
                                "not all awarded), so the arrival of %s was not checked against the promised date; it is "
                                "checked again when the suppliers are awarded" % chosen.reply_id, None))
        issues.extend(cargo_changes(data_dir, s.id, [r for r in current if r.id == chosen.reply_id],
                                    cargo_summary(s, supplier_award, sup_current + sup_superseded, points)))
        for comp in landed.COMPONENTS:
            if minors[comp] is None:
                issues.append(Issue("W_COST_MISSING", "warning", "%s: no amount from the forwarder or from another source; "
                                    "it is written as null (not known), never 0" % comp, None))
        costs = {k: None if minors[k] is None else _cost_text(minors[k], s.currency) for k in landed.COMPONENTS}
        record = {"shipment": s.id, "currency": s.currency, "forwarder": forwarder_id, "reply": chosen.reply_id,
                  "costs": costs, "cost_source": source, "prefer_other": sorted(prefer),
                  "seller_total_minor": chosen.seller_total_minor, "arrival": chosen.arrival,
                  "followed_recommendation": None if latest is None else (
                      chosen.status == "comparable" and recommended == forwarder_id and candidates[0].reply_id == chosen.reply_id),
                  "arrival_checked": latest is not None, "transit_days": chosen.transit_days,
                  "other_sources": {k: {"amount_minor": _other_minor(others[k])[0], "currency": _other_minor(others[k])[1]}
                                    for k in landed.COMPONENTS if source.get(k) == "other"},
                  "date": as_of.isoformat(),
                  "rate_table": None if table is None else "%s %s %s" % (table.source.upper(), table.rate_date, table.rate_type)}
        old = shipment_mod.load_freight_award(data_dir, s.id)
        if old is not None and not force and not _same_award(old, forwarder_id, chosen.reply_id, costs):
            raise _award_error("E_AWARD_EXISTS", "%s already holds the award of %s; --force replaces it" % (
                shipment_mod.FREIGHT_AWARD_FILE, old.get("forwarder")))
        # A supplier award the shipment has outgrown (a changed quantity or haulage) is the supplier side's to settle: the
        # freight award is kept, as while the suppliers are not all awarded, and the next supplier award writes the landed
        # input from both. Refusing here would deadlock with a supplier award that waits for this one (final review I1).
        supplier_stale = bool(shipment_mod.stale_lines(s, supplier_award)
                              or shipment_mod.haulage_changes(data_dir, s.id, supplier_award))
        landed_data = None if supplier_stale else shipment_mod.landed_input(s, supplier_award, record)
        landed_path = None
        if landed_data is None:
            if supplier_stale:
                issues.append(Issue("W_LANDED_PENDING", "warning", "the supplier award no longer fits the shipment: the "
                                    "freight award is kept, and the landed input is written when the lines are awarded "
                                    "again (rfq award --force)", None))
            else:
                issues.append(Issue("W_LANDED_PENDING", "warning", "the suppliers are not all awarded yet: the freight "
                                    "award is kept, and the landed input is written when every line is awarded (rfq "
                                    "award)", None))
            issues.extend(shipment_mod.stale_issues(s, supplier_award, data_dir, freight_award=record))
        else:  # refuses (E_AWARD_STALE, E_AWARD_EXISTS) before anything is written
            landed_path = shipment_mod.check_landed(data_dir, s, landed_data, force, supplier_award, record)
        if not dry_run:
            io_utf8.atomic_write_json(folder(data_dir, s.id) / shipment_mod.FREIGHT_AWARD_FILE, record)
            if landed_data is not None:
                io_utf8.atomic_write_json(landed_path, landed_data)
        return {"award": record, "issues": issues, "landed_written": landed_data is not None and not dry_run}


def award_sheet(s: Shipment, record: dict, issues: List[Issue], as_of: date, other_sources: Dict[str, Any],
                langs: Optional[List[str]] = None) -> sheets.Sheet:
    """The freight award for the user's own files (``workings/``): no brand; the forwarder, each of the five items with its
    amount and where it came from, and the warnings."""
    langs = list(langs or ["en"])
    lang = langs[0]
    rows = []
    for comp in landed.COMPONENTS:
        amount = record["costs"][comp]
        src = record["cost_source"].get(comp)
        if src == "other":
            entry = other_sources.get(comp)
            text = bilingual("fcmp_tag_other", langs) + ("" if entry is None else ": %s" % (entry["source"] if isinstance(entry, dict) else entry[2]))
        elif src == "forwarder":
            text = record["forwarder"]
        else:
            text = None
        rows.append({"item": bilingual("frq_c_" + comp, langs), "amount": None if amount is None else "%s %s" % (
            money.format_minor(money.to_minor(Decimal(amount), record["currency"]), record["currency"], lang), record["currency"]),
            "source": text})
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "awd_date", dmy(as_of.isoformat())),
              sheets.Field("currency", "currency", record["currency"]),
              sheets.Field("forwarder", "fcmp_forwarder", record["forwarder"]),
              sheets.Field("reply", "cmp_reply", record["reply"]),
              sheets.Field("rate_table", "cmp_rate_table", record["rate_table"])]
    notes = [i.message for i in issues]
    notes.append(bilingual("fawd_note", langs))
    return sheets.Sheet(kind="freight_award", title="fawd_title", langs=langs, issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=fields, tables=[sheets.Table("costs", "fawd_costs", [
                            sheets.Column("item", "fawd_item"), sheets.Column("amount", "fawd_amount"),
                            sheets.Column("source", "fawd_source")], rows)], notes=notes)


def late_arrival(data_dir, s: Shipment, supplier_award: dict, freight_record: dict, order_date: date) -> Optional[Issue]:
    """The arrival of a kept freight award worked against the ready dates of the (now known) supplier award: a
    ``W_AWARD_KNOCKED_OUT`` warning when it lands after the promised delivery date, else ``None`` (also when a date needed
    for the check is still not known). The choice stands; the user is told."""
    transit = freight_record.get("transit_days")
    if transit is None or not s.promised_date:
        return None
    sup_current, sup_superseded = sourcing.current_replies(data_dir, s.id)
    ready = latest_ready(pickups(s, supplier_award, sup_current + sup_superseded, contacts_mod.load(data_dir), order_date))
    if ready is None:
        return None
    try:
        arrival = ready + timedelta(days=transit)
    except OverflowError:
        return None
    if arrival.isoformat() <= s.promised_date:
        return None
    return Issue("W_AWARD_KNOCKED_OUT", "warning", "the freight award of %s (reply %s) arrives %s, after the promised delivery "
                 "date %s (goods ready %s, transit %s days); the choice stands" % (
                     freight_record.get("forwarder"), freight_record.get("reply"), arrival.isoformat(), s.promised_date,
                     ready.isoformat(), transit), None)
