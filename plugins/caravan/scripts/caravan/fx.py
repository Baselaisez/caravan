"""Exchange rates from TCMB, CBU and ECB, always with source, rate date and rate type. Exact arithmetic only."""
from __future__ import annotations

import csv
import dataclasses
import hashlib
import io
import json
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Dict, Optional

from . import io_utf8, money, msg, xmlsafe
from .issues import Issue

_MIN_ADJUSTED, _MAX_ADJUSTED = -9, 15  # a rate is 1E-9 or more and below 1E+16, so Fraction arithmetic stays small

TCMB_RATE_TYPES = ("ForexBuying", "ForexSelling")
FILE_SOURCE = "file"  # a table the user imported from a CSV file


_SOURCES = Path(__file__).parent / "data" / "sources.json"


def rate_sources() -> dict:
    """The exchange-rate sources: the entries of sources.json that have a ``base`` currency (not the list or trade-data ones)."""
    return {k: v for k, v in io_utf8.read_json(_SOURCES).items() if "base" in v or k == FILE_SOURCE}


def credit_of(table) -> str:
    """The credit line of a table: its own (an imported file names where its rates came from), else the source's."""
    return table.credit or rate_sources()[table.source]["credit"]


FETCHABLE = tuple(k for k, v in rate_sources().items() if "url" in v)  # the sources that can be downloaded


class RateFileInvalid(ValueError):
    """The file is not a usable rate table of the kind it was read as."""


class RateMissing(LookupError):
    def __init__(self, frm: str, to: str):
        super().__init__("this table has no rate for %s to %s" % (frm, to))
        self.frm, self.to = frm, to


@dataclasses.dataclass
class RateTable:
    source: str
    base: str
    rate_date: str  # ISO
    rate_type: str
    retrieved_at: str  # ISO UTC
    quotes: Dict[str, Decimal]
    units: Dict[str, int]
    quote_style: str  # "base_per_unit" (TCMB, CBU) or "units_per_base" (ECB)
    file_sha256: str
    manual: bool = False
    credit: Optional[str] = None  # set for an imported file; the others take the credit of sources.json


# ---------------------------------------------------------------- parsing
def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _number(text, where: str) -> Decimal:
    try:
        value = Decimal((text or "").strip())
    except InvalidOperation:
        raise RateFileInvalid("%s is not a number: %r" % (where, text))
    if not value.is_finite() or value <= 0:
        raise RateFileInvalid("%s must be greater than 0, got %r" % (where, text))
    if not _MIN_ADJUSTED <= value.adjusted() <= _MAX_ADJUSTED:
        raise RateFileInvalid("%s is out of range: give a number from 1E-9 to below 1E+16, got %r" % (where, text))
    return value


def _units(text, where: str) -> int:
    value = _number(text, where)
    if value != value.to_integral_value():
        raise RateFileInvalid("%s must be a whole number, got %r" % (where, text))
    return int(value)


def _date(text, form: str, where: str) -> str:
    try:
        return datetime.strptime((text or "").strip(), form).date().isoformat()
    except ValueError:
        raise RateFileInvalid("%s is not a date as %s: %r" % (where, form, text))


def _xml_root(data: bytes) -> ET.Element:
    try:
        xmlsafe.check(data)
    except ValueError as exc:
        raise RateFileInvalid(str(exc))
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise RateFileInvalid("not an XML rate file (%s)" % exc)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _table(source, base, rate_date, rate_type, quotes, units, style, data, retrieved_at) -> RateTable:
    if not quotes:
        raise RateFileInvalid("the file holds no %s rates" % rate_type)
    return RateTable(source, base, rate_date, rate_type, retrieved_at or _now(), quotes, units, style,
                     hashlib.sha256(data).hexdigest(), False)


def parse_tcmb(data: bytes, rate_type: str = "ForexBuying", retrieved_at: Optional[str] = None) -> RateTable:
    if rate_type not in TCMB_RATE_TYPES:
        raise RateFileInvalid("TCMB rate type must be one of %s, got %r" % (", ".join(TCMB_RATE_TYPES), rate_type))
    root = _xml_root(data)
    if root.tag != "Tarih_Date":
        raise RateFileInvalid("not a TCMB file: the root element is %r, not Tarih_Date" % root.tag)
    rate_date = _date(root.get("Tarih"), "%d.%m.%Y", "Tarih")
    quotes, units = {}, {}
    for cur in root.findall("Currency"):
        code = (cur.get("CurrencyCode") or cur.get("Kod") or "").strip()
        if not code:
            raise RateFileInvalid("a Currency element has no CurrencyCode")
        text = cur.findtext(rate_type)
        if text is None or not text.strip():
            continue  # no rate of this type for this currency
        quotes[code] = _number(text, "%s %s" % (code, rate_type))
        units[code] = _units(cur.findtext("Unit"), "%s Unit" % code)
    return _table("tcmb", "TRY", rate_date, rate_type, quotes, units, "base_per_unit", data, retrieved_at)


def parse_cbu(data: bytes, retrieved_at: Optional[str] = None) -> RateTable:
    try:
        entries = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise RateFileInvalid("not a JSON rate file")
    if not isinstance(entries, list) or not entries or not all(isinstance(e, dict) for e in entries):
        raise RateFileInvalid("not a CBU file: expected a non-empty JSON array of objects")
    quotes, units, dates = {}, {}, set()
    for e in entries:
        code = e.get("Ccy")
        if not isinstance(code, str) or not code.strip():
            raise RateFileInvalid("a CBU entry has no Ccy")
        code = code.strip()
        dates.add(_date(e.get("Date") if isinstance(e.get("Date"), str) else None, "%d.%m.%Y", "%s Date" % code))
        quotes[code] = _number(e.get("Rate") if isinstance(e.get("Rate"), str) else None, "%s Rate" % code)
        units[code] = _units(e.get("Nominal") if isinstance(e.get("Nominal"), str) else None, "%s Nominal" % code)
    if len(dates) != 1:
        raise RateFileInvalid("the CBU entries carry different dates: %s" % ", ".join(sorted(dates)))
    return _table("cbu", "UZS", dates.pop(), "official", quotes, units, "base_per_unit", data, retrieved_at)


def parse_ecb(data: bytes, retrieved_at: Optional[str] = None) -> RateTable:
    root = _xml_root(data)
    if root.tag != "{http://www.gesmes.org/xml/2002-08-01}Envelope":
        raise RateFileInvalid("not an ECB file: the root element is %r, not gesmes:Envelope" % root.tag)
    rate_date, quotes, units = None, {}, {}
    for cube in root.iter():
        if _local(cube.tag) != "Cube":
            continue
        if cube.get("time") is not None:
            if rate_date is not None:
                raise RateFileInvalid("the ECB file holds more than one date")
            rate_date = _date(cube.get("time"), "%Y-%m-%d", "Cube time")
        elif cube.get("currency") is not None:
            code = cube.get("currency").strip()
            quotes[code] = _number(cube.get("rate"), "%s rate" % code)
            units[code] = 1
    if rate_date is None:
        raise RateFileInvalid("the ECB file has no date")
    return _table("ecb", "EUR", rate_date, "reference", quotes, units, "units_per_base", data, retrieved_at)


def parse_csv(data: bytes, base: str, retrieved_at: Optional[str] = None) -> RateTable:
    """A CSV ``date,currency,rate,units,source``: ``rate`` is how many ``base`` buy ``units`` of ``currency``."""
    base = (base or "").strip().upper()
    try:
        money.exponent(base)
    except (ValueError, LookupError) as exc:
        raise RateFileInvalid("the base currency %r cannot be used: %s" % (base, exc))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise RateFileInvalid("not a UTF-8 CSV file")
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in ("date", "currency", "rate", "units") if c not in (reader.fieldnames or [])]
    if missing:
        raise RateFileInvalid("the CSV has no %s column (expected date,currency,rate,units,source)" % ", ".join(missing))
    quotes, units, dates, origins = {}, {}, set(), []
    for n, row in enumerate(reader, 2):
        code = (row.get("currency") or "").strip().upper()
        if not code:
            raise RateFileInvalid("line %d has no currency" % n)
        if code in quotes:
            raise RateFileInvalid("line %d: %s appears twice" % (n, code))
        dates.add(_date(row.get("date"), "%Y-%m-%d", "line %d date" % n))
        quotes[code] = _number(row.get("rate"), "line %d rate" % n)
        units[code] = _units(row.get("units"), "line %d units" % n)
        origin = (row.get("source") or "").strip()
        if origin and origin not in origins:
            origins.append(origin)
    if len(dates) > 1:
        raise RateFileInvalid("the CSV carries different dates: %s" % ", ".join(sorted(dates)))
    table = _table(FILE_SOURCE, base, dates.pop() if dates else "", "imported", quotes, units, "base_per_unit", data,
                   retrieved_at)
    return dataclasses.replace(table, credit="Rates imported from %s" % (", ".join(origins) or "a file"))


# ---------------------------------------------------------------- using a table
def _value_in_base(table: RateTable, currency: str, frm: str, to: str) -> Fraction:
    """Value of one unit of ``currency`` in the table's base currency, exactly."""
    if currency == table.base:
        return Fraction(1)
    if currency not in table.quotes:
        raise RateMissing(frm, to)
    quote = Fraction(table.quotes[currency])
    if table.quote_style == "base_per_unit":
        return quote / table.units.get(currency, 1)
    return Fraction(table.units.get(currency, 1)) / quote


def rate(table: RateTable, frm: str, to: str) -> Fraction:
    """Exact rate: how many ``to`` one ``frm`` buys, direct or crossed through the base."""
    if frm == to:
        return Fraction(1)
    return _value_in_base(table, frm, frm, to) / _value_in_base(table, to, frm, to)


def _half_up(x: Fraction) -> int:
    n = (abs(x) * 2 + 1) // 2
    return int(n) if x >= 0 else -int(n)


def convert(minor: int, frm: str, to: str, table: RateTable) -> int:
    value = Fraction(minor, 10 ** money.exponent(frm)) * rate(table, frm, to) * 10 ** money.exponent(to)
    return _half_up(value)


def _decimals(x: Fraction, places: int) -> str:
    scaled = _half_up(x * 10 ** places)
    sign, scaled = ("-", -scaled) if scaled < 0 else ("", scaled)
    whole, frac = divmod(scaled, 10 ** places)
    return "%s%d.%0*d" % (sign, whole, places, frac)


def rate_text(table: RateTable, frm: str, to: str) -> str:
    """The published line for a direct pair, or the computed cross rate naming the base."""
    if frm == to:
        return "1 %s = 1 %s" % (frm, to)
    r = rate(table, frm, to)  # raises RateMissing first
    if table.base in (frm, to):
        foreign = to if frm == table.base else frm
        quote = table.quotes[foreign]
        if table.quote_style == "base_per_unit":
            return "%d %s = %s %s" % (table.units.get(foreign, 1), foreign, quote, table.base)
        return "1 %s = %s %s" % (table.base, quote, foreign)
    return "1 %s = %s %s (via %s)" % (frm, _decimals(r, 6), to, table.base)


def rate_age_issue(table: RateTable, doc_date: date) -> Optional[Issue]:
    rate_date = date.fromisoformat(table.rate_date)
    if rate_date > doc_date:
        key = "msg_rate_after"
    elif (doc_date - rate_date).days > 10:
        key = "msg_rate_old"
    else:
        return None
    return Issue("W_RATE_DATE", "warning", msg.en(key, source=table.source.upper(), day=table.rate_date,
                                                  date=doc_date.isoformat()))


# ---------------------------------------------------------------- files
def save_table(table: RateTable, data_dir) -> Path:
    path = Path(data_dir) / "rates" / ("%s_%s_%s.json" % (table.source, table.rate_date, table.rate_type))
    obj = dataclasses.asdict(table)
    obj["quotes"] = {k: str(v) for k, v in table.quotes.items()}
    if table.credit is None:
        del obj["credit"]  # the saved file of a TCMB, CBU or ECB table stays as it was
    io_utf8.atomic_write_json(path, obj)
    return path


def latest_table(data_dir, frm: str, to: str, as_of: date) -> Optional[RateTable]:
    """The newest saved table under ``<data>/rates/`` that converts ``frm`` to ``to`` and whose rate date is on or before
    ``as_of``; never a later one (a report for a past day must not use tomorrow's rates). ``None`` when there is none.
    A file that is not a usable table is skipped."""
    best, best_key = None, None
    for path in sorted((Path(data_dir) / "rates").glob("*.json")):
        try:
            table = load_table(path)
            if date.fromisoformat(table.rate_date) > as_of:
                continue
            rate(table, frm, to)
        except (RateFileInvalid, RateMissing, ValueError, ArithmeticError):
            continue
        key = (table.rate_date, path.name)
        if best_key is None or key > best_key:
            best, best_key = table, key
    return best


def load_table(path) -> RateTable:
    try:
        obj = io_utf8.read_json(Path(path))
        table = RateTable(source=obj["source"], base=obj["base"], rate_date=obj["rate_date"],
                          rate_type=obj["rate_type"], retrieved_at=obj["retrieved_at"],
                          quotes={k: _number(v, "quote %s" % k) for k, v in obj["quotes"].items()},
                          units={k: int(v) for k, v in obj["units"].items()}, quote_style=obj["quote_style"],
                          file_sha256=obj["file_sha256"], manual=bool(obj["manual"]),
                          credit=obj.get("credit"))
        date.fromisoformat(table.rate_date)
    except (OSError, ArithmeticError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RateFileInvalid('"%s" is not a Caravan rate table (%s: %s)' % (path, type(exc).__name__, exc))
    if table.quote_style not in ("base_per_unit", "units_per_base") or not table.quotes:
        raise RateFileInvalid('"%s" is not a Caravan rate table (bad quote_style or no quotes)' % path)
    known = rate_sources()
    if table.source not in known or any(u <= 0 for u in table.units.values()):
        raise RateFileInvalid("\"%s\" is not a usable rate table: its source must be one of %s and every unit above 0"
                              % (path, ", ".join(known)))
    return table
