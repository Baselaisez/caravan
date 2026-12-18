"""World Bank WITS (UNCTAD TRAINS) tariff responses read into plain records, and the ``extra_rates`` rows built
from them. The field names (TARIFFTYPE, SimpleAverage / OBS_Value, TOTALNOOFLINES, NOMENCODE) come from the WITS
API guide; no live response was read, so the parser reads both the SDMX-JSON layout (dimensions and attributes
named in ``structure``) and a flat list of records, with field names matched without regard to letter case."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

REGIME_PREF = "wits-pref"
PROOF_TO_CONFIRM = "[TO CONFIRM] which agreement and proof"
NOTE = "HS-6 average; the national line may differ \u2014 confirm with a customs broker"


class WitsInvalid(ValueError):
    """The body is not a WITS tariff response (not JSON, or nothing like a tariff record)."""


def _id(value: Any) -> Any:
    if isinstance(value, dict):
        return value.get("id", value.get("name"))
    return value


def _sdmx_records(obj: dict) -> List[dict]:
    """Records from an SDMX-JSON message: one per series observation, dimension and attribute ids as keys."""
    structure = obj.get("structure") or {}
    dims = structure.get("dimensions") or {}
    attrs = structure.get("attributes") or {}
    s_dims, o_dims = dims.get("series") or [], dims.get("observation") or []
    s_attrs, o_attrs = attrs.get("series") or [], attrs.get("observation") or []
    out: List[dict] = []
    for ds in obj.get("dataSets") or []:
        for key, series in (ds.get("series") or {}).items():
            base: Dict[str, Any] = {}
            for pos, idx in enumerate(str(key).split(":")):
                if pos < len(s_dims) and idx.isdigit() and int(idx) < len(s_dims[pos].get("values") or []):
                    base[str(s_dims[pos].get("id", "")).upper()] = _id(s_dims[pos]["values"][int(idx)])
            for pos, idx in enumerate(series.get("attributes") or []):
                if idx is not None and pos < len(s_attrs) and 0 <= idx < len(s_attrs[pos].get("values") or []):
                    base[str(s_attrs[pos].get("id", "")).upper()] = _id(s_attrs[pos]["values"][idx])
            for okey, obs in (series.get("observations") or {}).items():
                rec = dict(base)
                if o_dims and str(okey).isdigit() and int(okey) < len(o_dims[0].get("values") or []):
                    rec[str(o_dims[0].get("id", "TIME_PERIOD")).upper()] = _id(o_dims[0]["values"][int(okey)])
                if isinstance(obs, list) and obs:
                    rec["OBS_VALUE"] = obs[0]
                    for pos, val in enumerate(obs[1:]):
                        if val is not None and pos < len(o_attrs) and isinstance(val, int) \
                                and 0 <= val < len(o_attrs[pos].get("values") or []):
                            rec[str(o_attrs[pos].get("id", "")).upper()] = _id(o_attrs[pos]["values"][val])
                out.append(rec)
    return out


def _flat_records(obj: Any, out: List[dict]) -> List[dict]:
    if isinstance(obj, dict):
        if any(str(k).lower() == "tarifftype" for k in obj):
            out.append(obj)
        else:
            for v in obj.values():
                _flat_records(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _flat_records(v, out)
    return out


def _decimal(value: Any) -> Optional[Decimal]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _kind(value: Any) -> Optional[str]:
    text = str(value or "").strip().upper()
    if text.startswith("MFN"):
        return "MFN"
    if text.startswith("PREF"):
        return "PREF"
    return None


def parse(data: bytes, retrieved_at: str) -> List[dict]:
    """The tariff records of a WITS response: {tariff_type MFN|PREF, rate Decimal, lines int|None, nomen str|None,
    year int, retrieved_at}. An empty list means the response held no data. Raises WitsInvalid."""
    try:
        obj = json.loads(bytes(data).decode("utf-8-sig"), parse_float=Decimal)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise WitsInvalid("not a WITS JSON response: %s" % exc)
    if not isinstance(obj, (dict, list)):
        raise WitsInvalid("not a WITS JSON response: the top level is neither an object nor a list")
    try:
        raw = _sdmx_records(obj) if isinstance(obj, dict) and obj.get("dataSets") is not None else []
    except (AttributeError, TypeError, ValueError, KeyError, IndexError) as exc:
        raise WitsInvalid("the SDMX message is not laid out as expected (%s)" % type(exc).__name__)
    raw = raw or _flat_records(obj, [])
    out: List[dict] = []
    for rec in raw:
        low = {str(k).lower(): v for k, v in rec.items()}
        kind = _kind(low.get("tarifftype"))
        rate = _decimal(low.get("obs_value", low.get("simpleaverage")))
        if rate is None:
            rate = _decimal(low.get("simpleaverage"))
        year_raw = low.get("time_period", low.get("year", low.get("period")))
        year_text = str(_id(year_raw) or "").strip()
        if kind is None or rate is None or len(year_text) < 4 or not year_text[:4].isdigit():
            continue
        lines = _decimal(low.get("totalnooflines"))
        nomen = low.get("nomencode")
        out.append({"tariff_type": kind, "rate": rate,
                    "lines": int(lines) if lines is not None and lines == lines.to_integral_value() else None,
                    "nomen": None if nomen is None else str(_id(nomen)),
                    "year": int(year_text[:4]), "retrieved_at": retrieved_at})
    return out


def _percent(rate: Decimal) -> str:
    return format(rate.normalize(), "f")


def rate_rows(records: List[dict], hs6: str, checked_on: date) -> List[dict]:
    """``extra_rates`` rows (the rates.csv fields, as strings) for the latest year in ``records``: the MFN average
    as regime ``standard``, the preferential average as regime ``wits-pref``. [] when there are no records."""
    if not records:
        return []
    year = max(r["year"] for r in records)
    rows: List[dict] = []
    for kind in ("MFN", "PREF"):
        rec = next((r for r in records if r["year"] == year and r["tariff_type"] == kind), None)
        if rec is None:
            continue
        n = "%d" % rec["lines"] if rec["lines"] is not None else "an unknown number of"
        rows.append({"tax": "duty", "code": hs6, "regime": "standard" if kind == "MFN" else REGIME_PREF,
                     "valid_from": "%04d-01-01" % year, "valid_to": "", "ad_valorem_percent": _percent(rec["rate"]),
                     "min_per_kg": "", "min_currency": "",
                     "proof_of_origin": "" if kind == "MFN" else PROOF_TO_CONFIRM,
                     "source": "WITS (UNCTAD TRAINS), HS-6 simple average of %s national lines, %d" % (n, year),
                     "checked_on": checked_on.isoformat(), "note": NOTE})
    return rows
