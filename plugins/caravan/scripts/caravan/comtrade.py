"""UN Comtrade JSON responses read into plain rows: only total rows (no transport, customs or second-partner
breakdown), no area aggregates, no duplicates. Values are Decimal; a missing or non-numeric value is None, never 0."""
from __future__ import annotations

import dataclasses
import functools
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

from . import io_utf8, msg
from .issues import Issue

_M49 = Path(__file__).parent / "data" / "m49.json"
_VALUE_FIELDS = ("primaryvalue", "cifvalue", "fobvalue")


class ComtradeInvalid(ValueError):
    """The body is not a Comtrade data response (an error envelope, a page, or not JSON)."""


@dataclass
class Row:
    reporter: str  # Comtrade numeric code, no leading zeros
    partner: str  # same; "0" is World
    year: int
    flow: str  # "M" imports, "X" exports
    cmd: str  # commodity code, a string
    value: Optional[Decimal]  # USD
    net_kg: Optional[Decimal]


@dataclass
class Fetch:
    rows: List[Row]
    count: int  # the response's own record count (what the cap is compared with)
    capped: bool  # the response may have been cut at the cap
    retrieved_at: str
    warnings: List[dict] = field(default_factory=list)  # Issue dicts


@functools.lru_cache(maxsize=1)
def _full_table() -> Dict[str, dict]:
    """data/m49.json without its _comment: country entries, WORLD and the AREA_* groups."""
    return {k: v for k, v in io_utf8.read_json(_M49).items() if isinstance(v, dict)}


MONACO = " (Monaco is reported within France: use FR)"  # the 193rd UN member state has no code of its own


def m49_table() -> Dict[str, dict]:
    """The country entries of data/m49.json only (two-letter ISO keys; no WORLD, AREA_* or _comment), each
    {comtrade, iso_numeric, aggregate}. Do not modify the result."""
    return {k: v for k, v in _full_table().items() if len(k) == 2}


def is_known_country(code) -> bool:
    norm = _code(code)
    return any(e["comtrade"] == norm for e in m49_table().values())


def m49(iso2: str) -> str:
    """Comtrade's numeric code for an ISO alpha-2 country. KeyError when unknown (an aggregate is not a country)."""
    if not isinstance(iso2, str):
        raise KeyError(iso2)
    key = iso2.strip().upper()
    if len(key) != 2:
        raise KeyError(iso2)
    return m49_table()[key]["comtrade"]


def _code(value) -> Optional[str]:
    """A numeric code as a string without leading zeros, or None when it is not an integer code."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return str(int(value)) if value.is_finite() and value == value.to_integral_value() else None
    if isinstance(value, str) and value.strip().isdigit():
        return str(int(value.strip()))
    return None


def iso2_of(code) -> Optional[str]:
    """The ISO alpha-2 country for a Comtrade numeric code, or None (World, an area, or a code not in the table)."""
    norm = _code(code)
    for key, entry in m49_table().items():
        if len(key) == 2 and entry["comtrade"] == norm:
            return key
    return None


def _aggregate_codes() -> frozenset:
    return frozenset(e["comtrade"] for e in _full_table().values() if e["aggregate"])


def _number(value) -> Optional[Decimal]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, Decimal) and value.is_finite():
        return value
    return None


def _value(low: dict) -> Optional[Decimal]:
    for name in _VALUE_FIELDS:
        if low.get(name) is not None:
            return _number(low[name])
    return None


def _year(low: dict) -> Optional[int]:
    for name in ("refyear", "period"):
        raw = low.get(name)
        text = _code(raw) if not isinstance(raw, str) else raw.strip()
        if text and len(text) >= 4 and text[:4].isdigit():
            return int(text[:4])
    return None


def _is_total(low: dict) -> bool:
    for name in ("partner2code", "motcode"):
        if low.get(name) not in (None, "") and _code(low[name]) != "0":
            return False
    customs = low.get("customscode")
    return customs in (None, "") or str(customs).strip().upper() == "C00"


def _warn(code: str, message: str) -> dict:
    return dataclasses.asdict(Issue(code, "warning", message))


def parse(data: bytes, retrieved_at: str, cap: Optional[int] = 500) -> Fetch:
    try:
        obj = json.loads(bytes(data).decode("utf-8-sig"), parse_float=Decimal, parse_constant=lambda _c: None)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ComtradeInvalid("not a Comtrade JSON response: %s" % exc)
    if not isinstance(obj, dict):
        raise ComtradeInvalid("not a Comtrade JSON response: the top level is not an object")
    low_obj = {str(k).lower(): v for k, v in obj.items()}
    if low_obj.get("error"):
        raise ComtradeInvalid("Comtrade returned an error: %s" % str(low_obj["error"])[:200])
    records = low_obj.get("data")
    if not isinstance(records, list):
        raise ComtradeInvalid("not a Comtrade data response: no data list (%s)" % str(low_obj.get("message", ""))[:200])
    count = low_obj.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        count = len(records)
    aggregates = _aggregate_codes()
    rows: List[Row] = []
    warnings: List[dict] = []
    seen = set()
    for rec in records:
        if not isinstance(rec, dict):
            continue
        low = {str(k).lower(): v for k, v in rec.items()}
        year = _year(low)
        reporter, partner = _code(low.get("reportercode")), _code(low.get("partnercode"))
        flow = str(low.get("flowcode") or "").strip().upper()
        cmd = low.get("cmdcode")
        cmd = "" if cmd is None or isinstance(cmd, bool) else str(cmd).strip()
        if year is None or reporter is None or partner is None or not flow or not cmd:
            continue
        if not _is_total(low) or partner in aggregates:
            continue
        key = (reporter, partner, year, flow, cmd)
        if key in seen:
            warnings.append(_warn("W_COMTRADE_DUPLICATE", msg.en("msg_w_duplicate_row", partner=partner, year=year,
                                                                 flow=flow)))
            continue
        seen.add(key)
        rows.append(Row(reporter, partner, year, flow, cmd, _value(low), _number(low.get("netwgt"))))
    return Fetch(rows, count, cap is not None and count == cap, retrieved_at, warnings)
