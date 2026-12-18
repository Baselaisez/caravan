"""Market figures from Comtrade rows: size, growth, partner shares, concentration (HHI) and unit prices. Decimal
only, rounded half-up once at the stated decimals; a missing figure is None, never 0."""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Dict, List, Optional

from . import comtrade, msg
from .issues import Issue

_PREC = 28
_ZERO = Decimal(0)
_HUNDRED = Decimal(100)


def _q(x: Decimal, places: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def hhi_band(hhi) -> Optional[str]:
    """The band of an HHI: give it the unrounded HHI (a Decimal), so that 1499.7 is low although it shows as 1500."""
    if hhi is None:
        return None
    return "low" if hhi < 1500 else "moderate" if hhi <= 2500 else "high"


def _resolve(country: str) -> str:
    """A Comtrade numeric code from an ISO alpha-2 country, or from a numeric code given directly."""
    text = country.strip() if isinstance(country, str) else ""
    return str(int(text)) if text.isdigit() else comtrade.m49(text)


def _warn(code: str, message: str) -> dict:
    return dataclasses.asdict(Issue(code, "warning", message))


def figures(fetches: List[comtrade.Fetch], reporter: str, origin: str, hs: str) -> dict:
    with localcontext() as ctx:
        ctx.prec = _PREC
        return _figures(fetches, _resolve(reporter), _resolve(origin), str(origin).strip().upper(), hs)


def _figures(fetches, rep: str, org: str, origin_name: str, hs: str) -> dict:
    gaps: List[str] = []
    warnings: List[dict] = []
    for f in fetches:
        warnings.extend(f.warnings)
        if f.capped:
            ys = sorted({r.year for r in f.rows})
            warnings.append(_warn("W_COMTRADE_CAP", msg.en("msg_w_cap_years", years=", ".join(map(str, ys)), count=f.count)
                                  if ys else msg.en("msg_w_cap", count=f.count)))
    rows = [r for f in fetches for r in f.rows if r.reporter == rep and r.cmd == hs and r.flow == "M"]
    unknown = sorted({r.partner for r in rows if r.partner != "0" and not comtrade.is_known_country(r.partner)},
                     key=int)
    if unknown:
        warnings.append(_warn("W_COMTRADE_PARTNER_UNKNOWN", msg.en("msg_w_partner_unknown", codes=", ".join(unknown))))
    world: Dict[int, comtrade.Row] = {}
    partners: Dict[int, List[comtrade.Row]] = {}
    for r in rows:
        if r.partner == "0":
            world.setdefault(r.year, r)
        else:
            partners.setdefault(r.year, []).append(r)

    name = lambda r: comtrade.iso2_of(r.partner) or r.partner  # noqa: E731
    series: Dict[int, Decimal] = {}
    from_world: Dict[int, bool] = {}
    for y in sorted(set(world) | set(partners)):
        w = world.get(y)
        if w is not None and w.value is not None:
            series[y], from_world[y] = w.value, True
            continue
        vals = [r.value for r in partners.get(y, []) if r.value is not None]
        if vals:
            series[y], from_world[y] = sum(vals, _ZERO), False
            warnings.append(_warn("W_WORLD_MISSING", msg.en("msg_w_world_value" if w is not None else "msg_w_world_row",
                                                            year=y)))
            left_out = [name(r) for r in partners[y] if r.value is None]
            if left_out:
                gaps.append(msg.en("msg_gap_partner_sum", year=y, partners=", ".join(sorted(left_out))))
        else:
            gaps.append(msg.en("msg_gap_no_import_value", year=y))
    years = sorted(series)

    out = {"years": years, "size_usd": None, "size_basis": None, "cagr": None, "cagr_percent": None,
           "cagr_years": None, "series": series, "latest_year": None, "shares": {}, "hhi": None, "hhi_band": None,
           "hhi_exact": None, "unit_prices": {}, "market_unit_price": None, "origin_share_percent": None,
           "origin_position_percent": None, "origin_share": None, "origin_position": None,
           "gaps": gaps, "warnings": warnings}
    if not years:
        gaps.append(msg.en("msg_gap_no_rows", reporter=rep, hs=hs))
        return out
    latest = years[-1]
    out["latest_year"] = latest
    out["size_usd"] = series[latest]
    out["size_basis"] = "world" if from_world[latest] else "partner_sum"

    positive = [y for y in years if series[y] > 0]
    if len(positive) >= 2:
        first, last = positive[0], positive[-1]
        cagr = ((series[last] / series[first]).ln() / (last - first)).exp() - 1
        out["cagr"], out["cagr_percent"], out["cagr_years"] = cagr, _q(cagr * _HUNDRED, 2), [first, last]
    else:
        gaps.append(msg.en("msg_gap_growth"))

    latest_rows = partners.get(latest, [])
    valued = [r for r in latest_rows if r.value is not None]
    total = sum((r.value for r in valued), _ZERO)
    if total > 0:
        exact = sorted(((name(r), r.value / total * _HUNDRED) for r in valued), key=lambda kv: (-kv[1], kv[0]))
        out["shares"] = {k: _q(v, 2) for k, v in exact}
        hhi = sum((v * v for _, v in exact), _ZERO)  # unrounded: the band and the points use this
        out["hhi_exact"] = hhi
        out["hhi"] = int(_q(hhi, 0))  # for display only
        out["hhi_band"] = hhi_band(hhi)
        left_out = sorted(name(r) for r in latest_rows if r.value is None)
        if left_out:
            gaps.append(msg.en("msg_gap_shares", year=latest, partners=", ".join(left_out)))
    else:
        gaps.append(msg.en("msg_gap_no_partner_rows", year=latest))

    origin_row = next((r for r in latest_rows if r.partner == org), None)
    if origin_row is None:
        gaps.append(msg.en("msg_gap_no_origin_row", origin=origin_name, year=latest))
    elif origin_row.value is None:
        gaps.append(msg.en("msg_gap_no_origin_value", origin=origin_name, year=latest))
    elif total <= 0:
        pass
    else:
        out["origin_share_percent"] = out["shares"].get(name(origin_row))
        out["origin_share"] = origin_row.value / total

    exact_prices: Dict[str, Decimal] = {}
    paired_value, paired_kg = _ZERO, _ZERO
    for r in latest_rows:
        key = name(r)
        if r.value is None:
            out["unit_prices"][key] = None
            gaps.append(msg.en("msg_gap_no_price_value", partner=key))
        elif r.net_kg is None or r.net_kg <= 0:
            out["unit_prices"][key] = None
            gaps.append(msg.en("msg_gap_no_price_weight", partner=key))
        else:
            exact_prices[key] = r.value / r.net_kg
            out["unit_prices"][key] = _q(exact_prices[key], 4)
            paired_value += r.value
            paired_kg += r.net_kg
    market_exact = None
    if paired_kg > 0:
        market_exact = paired_value / paired_kg
        out["market_unit_price"] = _q(market_exact, 4)
    else:
        gaps.append(msg.en("msg_gap_no_market_price"))
    if origin_row is not None and market_exact is not None and name(origin_row) in exact_prices:
        out["origin_position"] = exact_prices[name(origin_row)] / market_exact - 1
        out["origin_position_percent"] = _q(out["origin_position"] * _HUNDRED, 2)
    return out


# --- forecast, mirror check and score ---------------------------------------------------------------------

def forecast(series: Dict[int, Decimal], ahead: int = 3) -> Optional[dict]:
    """Least squares on ln(value) against year, over the years with a value above zero; None under 3 such years."""
    with localcontext() as ctx:
        ctx.prec = _PREC
        pts = [(y, v.ln()) for y, v in sorted(series.items()) if v is not None and v > 0]
        n = len(pts)
        if n < 3:
            return None
        mx = sum((Decimal(y) for y, _ in pts), _ZERO) / n
        my = sum((l for _, l in pts), _ZERO) / n
        sxx = sum(((Decimal(y) - mx) ** 2 for y, _ in pts), _ZERO)
        sxy = sum(((Decimal(y) - mx) * (l - my) for y, l in pts), _ZERO)
        syy = sum(((l - my) ** 2 for _, l in pts), _ZERO)
        b = sxy / sxx
        a = my - b * mx
        r2 = Decimal(1) if syy == 0 else sxy * sxy / (sxx * syy)
        last = pts[-1][0]
        years = {y: int(_q((a + b * y).exp(), 0)) for y in range(last + 1, last + 1 + ahead)}
        return {"years": years, "implied_growth_percent": _q((b.exp() - 1) * _HUNDRED, 2), "r2": _q(r2, 3)}


def mirror(importer_value: Optional[Decimal], exporter_value: Optional[Decimal]) -> dict:
    """Importer-reported imports against the origin-reported exports: importer / exporter - 1; flagged above 10 %."""
    if importer_value is None or exporter_value is None or exporter_value <= 0:
        return {"gap_percent": None, "flag": False,
                "gaps": [msg.en("msg_gap_mirror")]}
    with localcontext() as ctx:
        ctx.prec = _PREC
        gap = (importer_value / exporter_value - 1) * _HUNDRED
        return {"gap_percent": _q(gap, 2), "flag": abs(gap) > 10, "gaps": []}


_RULES: Optional[dict] = None


def _rules() -> dict:
    global _RULES
    if _RULES is None:
        with open(Path(__file__).parent / "data" / "market_score.json", encoding="utf-8") as f:
            _RULES = json.load(f)
    return _RULES


def verdict(score: int) -> str:
    cut = _rules()["cutoffs"]
    return "strong" if score >= cut["strong"] else "conditional" if score >= cut["conditional"] else "weak"


def score(fig: dict, user_price_usd_per_kg: Optional[Decimal] = None) -> dict:
    with localcontext() as ctx:
        ctx.prec = _PREC
        return _score(fig, user_price_usd_per_kg)


def _score(fig: dict, user_price: Optional[Decimal]) -> dict:
    rules = _rules()
    neutral, lo, hi = (Decimal(str(rules[k])) for k in ("neutral", "points_min", "points_max"))
    d = lambda x: Decimal(str(x))  # noqa: E731
    p = rules["factors"]
    cagr = fig.get("cagr")
    size = fig.get("size_usd")
    # the points come from the unrounded HHI; the rounded "hhi" is shown as the input (and used for a figure without it)
    hhi = fig.get("hhi_exact") if fig.get("hhi_exact") is not None else fig.get("hhi")
    raw = {
        "size": (size, None if size is None or size <= 0
                 else size.log10() / d(p["size"]["log_divisor"]) * d(p["size"]["scale"])),
        "growth": (fig.get("cagr_percent"), None if cagr is None
                   else d(p["growth"]["base"]) + cagr * _HUNDRED * d(p["growth"]["per_percent"])),
        "origin_position": (fig.get("origin_share_percent"), None if fig.get("origin_share") is None
                            else (1 - fig["origin_share"]) * d(p["origin_position"]["scale"])),
        "fragmentation": (fig.get("hhi"), None if hhi is None
                          else d(p["fragmentation"]["base"]) - d(hhi) / d(p["fragmentation"]["hhi_divisor"])),
        "price_fit": (fig.get("origin_position_percent"), None if fig.get("origin_position") is None
                      else d(p["price_fit"]["base"]) - fig["origin_position"] * d(p["price_fit"]["scale"])),
    }
    factors: Dict[str, dict] = {}
    gaps: List[str] = []
    total = _ZERO
    for key, (inp, pts) in raw.items():
        missing = pts is None
        exact = neutral if missing else max(lo, min(hi, pts))
        if missing:
            gaps.append(msg.en("msg_gap_neutral", factor=p[key]["label"], points=neutral))
        total += exact * d(p[key]["weight"])
        factors[key] = {"points": _q(exact, 1), "weight": d(p[key]["weight"]), "input": inp, "missing": missing}
    result = {"factors": factors, "score": int(_q(total, 0)), "unrounded": total, "gaps": gaps}
    result["verdict"] = verdict(result["score"])
    if user_price is not None:
        mp = fig.get("market_unit_price")
        if mp:
            result["user_price_note"] = msg.en("msg_price_note", price=user_price,
                                               percent=_q((user_price / mp - 1) * _HUNDRED, 2), market=mp)
        else:
            result["user_price_note"] = msg.en("msg_price_note_none", price=user_price)
    return result
