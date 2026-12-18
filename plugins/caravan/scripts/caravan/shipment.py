"""The shipment folder: one deal's goods, terms and loading points, in ``<data>/shipments/<id>/shipment.json``.

Later steps (price requests, awards, freight, transport sheets) add files beside it and write under the same
folder lock."""
from __future__ import annotations

import contextlib
import dataclasses
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import docmodel, incoterms, io_utf8, money
from .docmodel import Party, parse_decimal
from .issues import Issue
from .landed import COMPONENTS
from .lock import FileLock

ID_PATTERN = r"[A-Za-z0-9_-]{1,40}"
FILE_NAME = "shipment.json"
AWARD_FILE = "award.json"  # the user's supplier choice per line (``sourcing.award`` writes it)
LANDED_FILE = "landed-input.json"  # Plan 2's landed-cost input, written from the awards
FREIGHT_AWARD_FILE = "freight-award.json"  # the user's forwarder choice and the five cost items (``freight.award``)
OTHER_FILE = "other_sources.json"  # amounts for the five items from other sources (``freight.add_other_source``)
HAULAGE_FILE = "haulage.json"  # each supplier's haulage to the loading point (``sourcing.add_haulage``)
_ALLOCATE = ("weight", "value", "boxes")
_REQUIRED = ("currency", "rule", "named_place", "mode", "origin_country", "destination", "allocate_by",
             "regime", "shipment_date")
_LINE_KEYS = ("no", "sku", "description", "hs_code", "qty", "dest_code", "unit", "net_kg", "gross_kg", "boxes",
              "loading_place", "origin")
_OPTIONAL_LINE_KEYS = ("box_cm", "cbm", "package_kind")  # added with the award; a file written before it has neither


class ShipmentError(Exception):
    """A shipment cannot be made, read or changed; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class ShipLine:
    no: int
    sku: Optional[str]
    description: str
    hs_code: Optional[str]
    qty: Decimal
    dest_code: Optional[str]
    unit: str
    net_kg: Optional[Decimal]
    gross_kg: Optional[Decimal]
    boxes: Optional[int]
    loading_place: Optional[str]  # None = at the supplier
    origin: Optional[str]  # from the document line, if any
    box_cm: Optional[List[str]] = None  # length, width, height of one box in cm (decimal strings), from a supplier's reply
    cbm: Optional[str] = None  # the volume in m3 (decimal string), from a supplier's reply
    package_kind: Optional[str] = None  # kind of package (cartons, pallets, bags), from a document line or the user


@dataclass
class Shipment:
    id: str
    currency: str
    rule: str
    named_place: str
    mode: str
    origin_country: str
    destination: str
    allocate_by: str
    regime: str
    shipment_date: str
    promised_date: Optional[str]
    buyer: Optional[Party]
    linked_docs: List[str]
    lines: List[ShipLine]


def _invalid(message: str) -> ShipmentError:
    return ShipmentError("E_SHIPMENT_INVALID", message)


def _check_id(sid) -> str:
    if not isinstance(sid, str) or not re.fullmatch(ID_PATTERN, sid):
        raise _invalid("shipment id %r must be 1-40 letters, digits, - or _" % (sid,))
    return sid


def folder(data_dir, sid: str) -> Path:
    """``<data>/shipments/<sid>``; the id is checked so it cannot leave the shipments folder."""
    return Path(data_dir) / "shipments" / _check_id(sid)


# ------------------------------------------------------------------ reading a source
def _text(value, name: str, where: str) -> Optional[str]:
    try:
        return docmodel.text_field(value, name, where)
    except ValueError as exc:
        raise _invalid(str(exc))


def _num(value, name: str, where: str) -> Optional[Decimal]:
    try:
        return parse_decimal(value, "%s of %s" % (name, where))
    except ValueError as exc:
        raise _invalid(str(exc))


def clean_kind(value, where: str) -> Optional[str]:
    """A package kind: ``None`` or a short text with no control character, no lone surrogate and no U+FFFE / U+FFFF."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid("the package kind of %s must be a text, not %r" % (where, value))
    value = value.strip()
    if not value or len(value) > 60:
        raise _invalid("the package kind of %s must be 1-60 characters (leave it out for none)" % where)
    if any(unicodedata.category(ch) in ("Cc", "Cs") or ch in "\ufffe\uffff" for ch in value):
        raise _invalid("the package kind of %s holds a character a sheet cannot store" % where)
    return value


def _line_from_dict(data, idx: int) -> ShipLine:
    where = "line %d" % (idx + 1)
    if not isinstance(data, dict):
        raise _invalid("%s must be a JSON object" % where)
    description = _text(data.get("description"), "description", where)
    if not description or not description.strip():
        raise _invalid("%s has no description" % where)
    if "qty" not in data:
        raise _invalid("%s has no qty" % where)
    qty = _num(data["qty"], "qty", where)
    if qty is None or qty <= 0:
        raise _invalid("field 'qty' of %s must be a number above 0, not %r" % (where, data["qty"]))
    boxes = data.get("boxes")
    if boxes is not None and (isinstance(boxes, bool) or not isinstance(boxes, int) or boxes < 0):
        raise _invalid("field 'boxes' of %s must be a whole number, not %r" % (where, boxes))
    no = data.get("no", idx + 1)
    if isinstance(no, bool) or not isinstance(no, int) or no < 1:
        raise _invalid("field 'no' of %s must be a whole number from 1, not %r" % (where, no))
    return ShipLine(
        no=no, sku=_text(data.get("sku"), "sku", where), description=description,
        hs_code=_text(data.get("hs_code"), "hs_code", where), qty=qty,
        dest_code=_text(data.get("dest_code"), "dest_code", where),
        unit=_text(data.get("unit", "pcs"), "unit", where) or "pcs",
        net_kg=_num(data.get("net_kg"), "net_kg", where), gross_kg=_num(data.get("gross_kg"), "gross_kg", where),
        boxes=boxes, loading_place=_text(data.get("loading_place"), "loading_place", where),
        origin=_text(data.get("origin"), "origin", where), package_kind=clean_kind(data.get("package_kind"), where))


def _from_doc(source: dict):
    path = Path(source["path"]) if isinstance(source, dict) and source.get("path") else None
    if path is None:
        raise _invalid("a document source needs its path")
    try:
        doc = docmodel.load_doc_input(path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise _invalid('"%s" cannot be read as a document: %s' % (path, exc))
    origins = {ln.origin for ln in doc.lines if ln.origin}
    header = {"currency": doc.currency, "rule": doc.incoterm, "named_place": doc.named_place, "mode": doc.mode,
              "origin_country": next(iter(origins)) if len(origins) == 1 else None,
              "destination": doc.buyer.country if doc.buyer else None, "shipment_date": doc.issue_date,
              "buyer": doc.buyer}
    lines = [{"no": ln.no, "sku": ln.sku, "description": ln.description, "hs_code": ln.hs_code, "qty": ln.qty,
              "unit": ln.unit, "net_kg": ln.net_kg, "gross_kg": ln.gross_kg, "boxes": ln.boxes,
              "origin": ln.origin, "package_kind": ln.package_kind} for ln in doc.lines]
    return header, lines, [str(path.resolve())]


def _from_landed(source: dict):
    if not isinstance(source, dict):
        raise _invalid("a landed-cost input must be a JSON object")
    header = {"currency": source.get("currency"), "origin_country": source.get("origin"),
              "destination": source.get("destination"), "shipment_date": source.get("shipment_date"),
              "mode": source.get("mode"), "allocate_by": source.get("allocate_by"), "regime": source.get("regime")}
    return header, source.get("lines"), []


def _from_lines(source):
    if isinstance(source, list):
        source = {"lines": source}
    if not isinstance(source, dict):
        raise _invalid("a lines file must be a list of lines or an object with a 'lines' list")
    header = {k: source.get(k) for k in ("currency", "rule", "named_place", "mode", "origin_country", "destination",
                                         "allocate_by", "regime", "shipment_date", "promised_date")}
    return header, source.get("lines"), []


def _party(value) -> Optional[Party]:
    if value is None or isinstance(value, Party):
        return value
    try:
        return Party(name=value["name"], address_lines=list(value.get("address_lines", [])),
                     country=value["country"], tax_id=value.get("tax_id"))
    except (KeyError, TypeError, AttributeError):
        raise _invalid("buyer must be an object with a name and a country")


def _date(value, name: str) -> Optional[str]:
    if value is None:
        return None
    try:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(value)
        date.fromisoformat(value)
    except ValueError:
        raise _invalid("%s must be a date as YYYY-MM-DD, not %r" % (name, value))
    return value


def create(data_dir, sid: str, source: Any, source_kind: str, overrides: Dict[str, Any]) -> Shipment:
    """Make the folder and write ``shipment.json``.

    ``source_kind`` is "doc" (``source`` = {"path": proforma or quotation JSON}), "landed" (the landed-cost input as
    a dict) or "lines" (a list of lines, or {"lines": [...], plus any header field}). ``overrides`` (header field
    names: currency, rule, named_place, mode, origin_country, destination, allocate_by, regime, shipment_date,
    promised_date, buyer) win over the source; what is still missing is listed in E_SHIPMENT_INVALID."""
    _check_id(sid)
    readers = {"doc": _from_doc, "landed": _from_landed, "lines": _from_lines}
    if source_kind not in readers:
        raise _invalid("source kind must be one of %s, not %r" % (", ".join(readers), source_kind))
    header, raw_lines, linked = readers[source_kind](source)
    unknown = sorted(set(overrides or {}) - set(_REQUIRED) - {"promised_date", "buyer"})
    if unknown:
        raise _invalid("unknown field(s) to set: %s" % ", ".join(unknown))
    header = dict(header)
    header.update({k: v for k, v in (overrides or {}).items() if v is not None})
    if header.get("allocate_by") is None:
        header["allocate_by"] = "weight"
    if header.get("regime") is None:
        header["regime"] = "standard"
    missing = [k for k in _REQUIRED if not header.get(k)]
    if missing:
        raise _invalid("the shipment is missing: %s (give it in the source or as an override)" % ", ".join(missing))
    for k in _REQUIRED:
        if not isinstance(header[k], str):
            raise _invalid("field %r must be a text, not %r" % (k, header[k]))
    if not incoterms.is_rule(header["rule"]):
        raise _invalid("rule %r is not an Incoterms 2020 rule (such as CIP or FCA)" % header["rule"])
    if not docmodel.known_currency(header["currency"]):
        raise _invalid("currency %r is not a known currency code" % header["currency"])
    if header["mode"] not in docmodel.MODES:
        raise _invalid("mode must be one of %s, not %r" % (", ".join(docmodel.MODES), header["mode"]))
    if header["allocate_by"] not in _ALLOCATE:
        raise _invalid("allocate_by must be one of %s, not %r" % (", ".join(_ALLOCATE), header["allocate_by"]))
    if not isinstance(raw_lines, list) or not raw_lines:
        raise _invalid("the shipment needs at least one line")
    lines = [_line_from_dict(x, i) for i, x in enumerate(raw_lines)]
    numbers = [ln.no for ln in lines]
    if len(set(numbers)) != len(numbers):
        raise _invalid("line numbers repeat: %s" % numbers)
    s = Shipment(
        id=sid, currency=header["currency"], rule=header["rule"], named_place=header["named_place"],
        mode=header["mode"], origin_country=header["origin_country"].upper(),
        destination=header["destination"].upper(), allocate_by=header["allocate_by"], regime=header["regime"],
        shipment_date=_date(header["shipment_date"], "shipment_date"),
        promised_date=_date(header.get("promised_date"), "promised_date"), buyer=_party(header.get("buyer")),
        linked_docs=linked, lines=lines)
    path = folder(data_dir, sid)
    with locked(data_dir, sid):
        if (path / FILE_NAME).exists():
            raise ShipmentError("E_SHIPMENT_EXISTS", "shipment %r already exists" % sid)
        _write(path, s)
    return s


# ------------------------------------------------------------------ the file
def to_dict(s: Shipment) -> dict:
    """The shipment as plain JSON data: quantities and weights are strings, never floats."""
    data = dataclasses.asdict(s)
    for line in data["lines"]:
        for key in ("qty", "net_kg", "gross_kg"):
            if line[key] is not None:
                line[key] = str(line[key])
    return data


def _write(path: Path, s: Shipment) -> None:
    io_utf8.atomic_write_json(path / FILE_NAME, to_dict(s))


def load(data_dir, sid: str) -> Shipment:
    path = folder(data_dir, sid) / FILE_NAME
    if not path.is_file():
        raise ShipmentError("E_SHIPMENT_NOT_FOUND", "there is no shipment %r in %s" % (sid, Path(data_dir) / "shipments"))
    try:
        data = io_utf8.read_json(path)
        buyer = data["buyer"]
        lines = [ShipLine(**{k: _decode(k, x[k]) for k in _LINE_KEYS}, **{k: x.get(k) for k in _OPTIONAL_LINE_KEYS})
                 for x in data["lines"]]
        for ln in lines:
            clean_kind(ln.package_kind, "line %s" % ln.no)
        return Shipment(buyer=None if buyer is None else Party(**buyer), lines=lines,
                        **{k: data[k] for k in ("id", "currency", "rule", "named_place", "mode", "origin_country",
                                                "destination", "allocate_by", "regime", "shipment_date",
                                                "promised_date", "linked_docs")})
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:  # a hand-corrupted decimal is one
        raise ShipmentError("E_SHIPMENT_INVALID", "%s of shipment %r cannot be read: %s" % (FILE_NAME, sid, exc))


def _decode(key: str, value):
    return Decimal(value) if key in ("qty", "net_kg", "gross_kg") and value is not None else value


_held = threading.local()


@contextlib.contextmanager
def locked(data_dir, sid: str):
    """Hold the shipment folder's lock (``<folder>/.lock``) for a whole read-modify-write. Taking it again in the same
    thread, from code that runs inside, is allowed and changes nothing."""
    path = folder(data_dir, sid) / ".lock"
    key = str(path)
    mine = _held.__dict__.setdefault("keys", set())
    if key in mine:
        yield
        return
    with FileLock(path):
        mine.add(key)
        try:
            yield
        finally:
            mine.discard(key)


def save(data_dir, s: Shipment) -> None:
    """Write the shipment under the folder lock."""
    with locked(data_dir, s.id):
        _write(folder(data_dir, s.id), s)


def update(data_dir, sid: str, change) -> Shipment:
    """Read the shipment, let ``change(shipment)`` return the new one, and write it: all under one hold of the lock."""
    with locked(data_dir, sid):
        s = change(load(data_dir, sid))
        _write(folder(data_dir, sid), s)
        return s


def _refuse_conflict(s: Shipment, legal, resolved: str) -> None:
    """One invoice number keeps one set of figures: another linked file with the same number and different date, currency
    or total is ``E_INVOICE_CONFLICT``. The file being linked again at its own path is the corrected file, not a rival."""
    for other in s.linked_docs:
        if other == resolved:
            continue
        try:
            old = docmodel.load_doc_input(Path(other)).legal_invoice
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
            continue
        if old is not None and old.number == legal.number and (old.date, old.currency, old.total_minor) != (
                legal.date, legal.currency, legal.total_minor):
            raise ShipmentError("E_INVOICE_CONFLICT", (
                'invoice number %s is already linked from "%s" with different figures than "%s". Caravan keeps one set of '
                "figures per number: overwrite the old file with the corrected one (same path) and link it again, or give "
                "the re-issue its own number" % (legal.number, other, resolved)))


def link_doc(data_dir, sid: str, path: Path) -> Shipment:
    """Add a document input (a proforma, a commercial invoice ...) to the shipment's ``linked_docs``. The file must load as a
    document, else ``E_SHIPMENT_INVALID``; linking the same file again changes nothing."""
    path = Path(path)
    try:
        doc = docmodel.load_doc_input(path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _invalid('"%s" cannot be read as a document: %s' % (path, exc))
    resolved = str(path.resolve())

    def add(s: Shipment) -> Shipment:
        if doc.kind == "commercial_invoice" and doc.legal_invoice is not None:
            _refuse_conflict(s, doc.legal_invoice, resolved)
        if resolved in s.linked_docs:
            return s
        return dataclasses.replace(s, linked_docs=list(s.linked_docs) + [resolved])
    return update(data_dir, sid, add)


def set_loading(s: Shipment, line_no: int, place: Optional[str]) -> Shipment:
    """A copy of ``s`` with one line's loading place set; ``None`` puts it back at the supplier."""
    if place is not None:
        place = place.strip()
        if not place:
            raise _invalid("a loading place cannot be blank (leave it out to put the line back at the supplier)")
    if not any(ln.no == line_no for ln in s.lines):
        raise _invalid("shipment %r has no line %s" % (s.id, line_no))
    lines = [dataclasses.replace(ln, loading_place=place) if ln.no == line_no else ln for ln in s.lines]
    return dataclasses.replace(s, lines=lines)


def set_package_kind(s: Shipment, line_no: int, kind: Optional[str]) -> Shipment:
    """A copy of ``s`` with one line's package kind set; ``None`` clears it."""
    kind = clean_kind(kind, "line %s" % line_no)
    if not any(ln.no == line_no for ln in s.lines):
        raise _invalid("shipment %r has no line %s" % (s.id, line_no))
    return dataclasses.replace(s, lines=[dataclasses.replace(ln, package_kind=kind) if ln.no == line_no else ln
                                         for ln in s.lines])


# ------------------------------------------------------------------ the award and the landed input (design 6.5)
def _award_invalid(message: str) -> ShipmentError:
    return ShipmentError("E_AWARD_INVALID", message)


def load_award(data_dir, sid: str) -> Optional[dict]:
    """``award.json`` of the shipment: ``{"shipment", "currency", "lines": {"<no>": {...}}}``; ``None`` when no line was
    awarded yet."""
    path = folder(data_dir, sid) / AWARD_FILE
    if not path.is_file():
        return None
    try:
        data = io_utf8.read_json(path)
        for no, rec in data["lines"].items():
            int(no)
            rec["supplier"], Decimal(rec["qty"])
            for name in ("total_minor", "goods_minor", "haulage_minor"):
                if isinstance(rec[name], bool) or not isinstance(rec[name], int):
                    raise ValueError("line %s: %s must be a whole number, not %r" % (no, name, rec[name]))
            if "stale" in rec and not isinstance(rec["stale"], str):
                raise ValueError("line %s: stale must be a text, not %r" % (no, rec["stale"]))
        for supplier, entry in data.get("haulage", {}).items():  # optional: an award written before it has no such key
            if (isinstance(entry["amount_minor"], bool) or not isinstance(entry["amount_minor"], int)
                    or not isinstance(entry["currency"], str)):
                raise ValueError("haulage of %s must be {amount_minor: whole number, currency: text}" % supplier)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _award_invalid("%s of shipment %r cannot be read: %s" % (AWARD_FILE, sid, exc))
    return data


def load_freight_award(data_dir, sid: str) -> Optional[dict]:
    """``freight-award.json`` of the shipment (``freight.award`` writes it): ``{"forwarder", "reply", "costs": {component:
    "150.00" or None}, ...}``; ``None`` when no forwarder was awarded yet."""
    path = folder(data_dir, sid) / FREIGHT_AWARD_FILE
    if not path.is_file():
        return None
    try:
        data = io_utf8.read_json(path)
        costs = data["costs"]
        if set(costs) != set(COMPONENTS):
            raise ValueError("costs must name exactly %s" % ", ".join(COMPONENTS))
        for key, value in costs.items():
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError("cost %s must be a decimal text or null, not %r" % (key, value))
                Decimal(value)
        for item, entry in data.get("other_sources", {}).items():  # optional: what the other-source amounts were
            if (item not in COMPONENTS or isinstance(entry["amount_minor"], bool) or not isinstance(entry["amount_minor"], int)
                    or not isinstance(entry["currency"], str)):
                raise ValueError("other_sources of %s must be {amount_minor: whole number, currency: text}" % item)
        data["forwarder"], data["reply"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _award_invalid("%s of shipment %r cannot be read: %s" % (FREIGHT_AWARD_FILE, sid, exc))
    return data


def _moved(recorded, path: Path) -> List[Tuple[str, str, str]]:
    """The names in ``recorded`` (``{name: {amount_minor, currency}}``) whose entry in the JSON file at ``path`` is no
    longer the same amount in the same currency, as ``(name, then, now)``."""
    if not recorded:
        return []
    try:
        now = io_utf8.read_json(path) if path.is_file() else {}
        if not isinstance(now, dict):
            raise ValueError("not an object")
    except (OSError, ValueError):
        now = None
    out = []
    for name, was in sorted(recorded.items()):
        was_text = "%s %s" % (_major(was["amount_minor"], was["currency"]), was["currency"])
        entry = None if now is None else now.get(name)
        try:
            same = (entry is not None and entry["amount_minor"] == was["amount_minor"]
                    and entry["currency"] == was["currency"])
            now_text = "not entered" if entry is None else "%s %s" % (_major(entry["amount_minor"], entry["currency"]),
                                                                      entry["currency"])
        except (KeyError, TypeError, ArithmeticError, ValueError):
            same, now_text = False, "not readable"
        if not same:
            out.append((name, was_text, now_text))
    return out


def haulage_changes(data_dir, sid: str, award: Optional[dict]) -> List[Tuple[str, str, str]]:
    """The suppliers whose haulage in ``haulage.json`` is no longer the one the award shared over its lines, as
    ``(supplier, haulage then, haulage now)``. An award written before the award recorded its haulage has nothing to
    compare and gives none."""
    return _moved((award or {}).get("haulage"), folder(data_dir, sid) / HAULAGE_FILE)


def other_source_changes(data_dir, sid: str, freight_award: Optional[dict]) -> List[Tuple[str, str, str]]:
    """The items whose other-source amount (``other_sources.json``) is no longer the one the freight award used, as
    ``(item, amount then, amount now)``. A freight award without the record gives none."""
    return _moved((freight_award or {}).get("other_sources"), folder(data_dir, sid) / OTHER_FILE)


def stale_lines(s: Shipment, award: Optional[dict]) -> List[Tuple[int, str, Optional[str]]]:
    """The awarded lines whose quantity is no longer the one that was awarded, as ``(line no, awarded qty, current qty)``;
    the current quantity is ``None`` when the line has left the shipment."""
    if not award:
        return []
    now = {ln.no: ln.qty for ln in s.lines}
    out = []
    for key, rec in sorted(award["lines"].items(), key=lambda kv: int(kv[0])):
        no = int(key)
        if no not in now:
            out.append((no, rec["qty"], None))
        elif now[no] != Decimal(rec["qty"]) or rec.get("stale"):  # "stale": the award cannot be kept (see sourcing.award)
            out.append((no, rec["qty"], format(now[no], "f")))
    return out


def stale_issues(s: Shipment, award: Optional[dict], data_dir=None, freight_award="read") -> List[Issue]:
    """``W_AWARD_STALE`` for each awarded line the shipment has changed since (Review Focus 4). With ``data_dir`` also for each
    supplier whose haulage and each item whose other-source amount has changed since it was awarded. ``freight_award`` is
    the freight award to check the other sources against (by default the one in ``freight-award.json``)."""
    out = []
    for no, was, now in stale_lines(s, award):
        reason = award["lines"][str(no)].get("stale")
        if reason:
            message = "line %d: %s; award it again (rfq award --force) before the landed input is written" % (no, reason)
        elif now is None:
            message = "line %d was awarded but is no longer in the shipment; run rfq drop --line %d to take it out of the award" % (no, no)
        else:
            message = ("line %d was awarded for quantity %s and is now %s; the landed input is not written from this "
                       "award until you award the line again (rfq award --force)" % (no, was, now))
        out.append(Issue("W_AWARD_STALE", "warning", message, no))
    if data_dir is not None:
        for supplier, was, now in haulage_changes(data_dir, s.id, award):
            out.append(Issue("W_AWARD_STALE", "warning", "the haulage of %s changed since the suppliers were awarded (was "
                             "%s, now %s); award the lines again (rfq award --force) before the landed input is written"
                             % (supplier, was, now), None))
        if freight_award == "read":
            try:
                freight_award = load_freight_award(data_dir, s.id)
            except ShipmentError:
                freight_award = None
        for item, was, now in other_source_changes(data_dir, s.id, freight_award):
            out.append(Issue("W_AWARD_STALE", "warning", "the other-source amount for %s changed since the freight was "
                             "awarded (was %s, now %s); award the freight again (freight award --force)" % (item, was, now),
                             None))
    return out


def _major(minor: int, currency: str) -> str:
    return format(Decimal(minor).scaleb(-money.exponent(currency)), "f")


def unit_price_text(total_minor: int, qty: Decimal, currency: str) -> str:
    """total / qty in major units to 10 decimal places, half up: qty x this price rounds back to the total for any
    quantity below 1E+8, so the goods worked as qty x price (quotation, pricing) equal the award's total."""
    scaled = Fraction(total_minor) * 10 ** 10 / (Fraction(qty) * 10 ** money.exponent(currency))
    digits = str(int((scaled * 2 + 1) // 2)).rjust(11, "0")
    return "%s.%s" % (digits[:-10], digits[-10:])


def landed_input(s: Shipment, supplier_award: Optional[dict], freight_award: Optional[dict]) -> Optional[dict]:
    """The shipment as a Plan 2 landed-cost input, each line priced from its award; ``None`` until every line has one.
    ``freight_award`` may hold ``{"costs": {component: amount or None}}`` for the five cost items; without it they are
    all ``null`` (not known)."""
    awarded = (supplier_award or {}).get("lines", {})
    if not s.lines or any(str(ln.no) not in awarded for ln in s.lines):
        return None
    costs = (freight_award or {}).get("costs") or {}
    lines = []
    for ln in s.lines:
        total = awarded[str(ln.no)]["total_minor"]
        lines.append({"sku": ln.sku, "description": ln.description, "hs_code": ln.hs_code, "dest_code": ln.dest_code,
                      "qty": format(ln.qty, "f"), "unit": ln.unit,
                      "exw_unit_price": unit_price_text(total, ln.qty, s.currency),
                      "exw_line_total": _major(total, s.currency),
                      "net_kg": None if ln.net_kg is None else format(ln.net_kg, "f"),
                      "gross_kg": None if ln.gross_kg is None else format(ln.gross_kg, "f"), "boxes": ln.boxes})
    return {"doc_id": s.id, "currency": s.currency, "origin": s.origin_country, "destination": s.destination,
            "shipment_date": s.shipment_date, "mode": s.mode, "allocate_by": s.allocate_by, "regime": s.regime,
            "lines": lines, "costs": {k: costs.get(k) for k in COMPONENTS}, "extra_rates": [], "rates_file": None,
            "show_in": None}


def _same_amount(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except ArithmeticError:
        return False


def _changes_prices(old, new: dict) -> bool:
    """Whether ``old`` (a landed input already on disk) differs from ``new`` in a line price or a cost."""
    try:
        if len(old["lines"]) != len(new["lines"]):
            return True
        for a, b in zip(old["lines"], new["lines"]):
            if not (_same_amount(a.get("exw_unit_price"), b["exw_unit_price"])
                    and _same_amount(a.get("exw_line_total"), b["exw_line_total"])):
                return True
        # a cost the file does not know yet (null) may be filled in; one it holds may not be changed or taken away
        return not all(old["costs"].get(k) is None or _same_amount(old["costs"][k], new["costs"][k]) for k in COMPONENTS)
    except (KeyError, TypeError, AttributeError):
        return True


def check_landed(data_dir, s: Shipment, landed: dict, force: bool, award: Optional[dict] = None,
                 freight_award: Optional[dict] = None) -> Path:
    """Refuse, before anything is written, a landed input made from an award that the shipment has outgrown
    (``E_AWARD_STALE``) or one that would change the prices or costs of the file already there (``E_AWARD_EXISTS``,
    unless ``force``). Writing the same values again is fine. ``award`` and ``freight_award`` are the awards the input was made from (the ones in
    ``award.json`` when not given). Returns the path of the file."""
    stale = stale_lines(s, award or load_award(data_dir, s.id))
    if stale:
        raise ShipmentError("E_AWARD_STALE", "the supplier award no longer fits the shipment (line %s changed since it "
                            "was awarded); award the lines again (rfq award --force) before the landed input is written"
                            % ", ".join(str(no) for no, _, _ in stale))
    moved = haulage_changes(data_dir, s.id, award or load_award(data_dir, s.id))
    if moved:
        raise ShipmentError("E_AWARD_STALE", "the haulage changed since the suppliers were awarded (%s); award the lines "
                            "again (rfq award --force) before the landed input is written"
                            % "; ".join("%s: was %s, now %s" % m for m in moved))
    moved = other_source_changes(data_dir, s.id, freight_award or load_freight_award(data_dir, s.id))
    if moved:
        raise ShipmentError("E_AWARD_STALE", "an other-source amount changed since the freight was awarded (%s); award the "
                            "freight again (freight award --force) before the landed input is written"
                            % "; ".join("%s: was %s, now %s" % m for m in moved))
    path = folder(data_dir, s.id) / LANDED_FILE
    if path.is_file() and not force:
        try:
            old = io_utf8.read_json(path)
        except (OSError, ValueError):
            old = None
        if _changes_prices(old, landed):
            raise ShipmentError("E_AWARD_EXISTS", "%s already holds other line prices or costs; --force replaces them"
                                % path)
    return path


def write_landed(data_dir, s: Shipment, landed: dict, force: bool = False) -> Path:
    """Write ``landed`` as ``<folder>/landed-input.json`` under the folder lock, after ``check_landed``."""
    with locked(data_dir, s.id):
        path = check_landed(data_dir, s, landed, force)
        io_utf8.atomic_write_json(path, landed)
        return path
