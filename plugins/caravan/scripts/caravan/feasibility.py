"""The feasibility study: the landed cost and the quotation price under changed inputs (scenarios), the price worked
back from the buyer's own prices, five gates, a go / conditional / no-go verdict and a pilot lot, rendered through
the report model.

Money is integer minor units; each rounding is Decimal or Fraction half-up, once, at the stated point. The landed
and pricing engines do all cost and price arithmetic: a scenario changes a deep copy of the input and runs them. A
gate is ``pass``, ``fail`` or ``unknown``; ``unknown`` never counts as a pass, and an incomplete cost is not a
failure of the deal. A gate's reason is kept as parts (a text key and its values) so the report can say it in
either language."""
from __future__ import annotations

import copy
import decimal
import json
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional

from . import incoterms, io_utf8, landed, money, msg, pricing, report, hscode
from .issues import Issue, errors

_SCENARIOS = Path(__file__).resolve().parent / "data" / "scenarios.json"
GATES = ("market", "cost_complete", "margin", "buyer", "re_export")
MARKET_MIN = 50
MARKET_MAX_AGE_DAYS = 400
MARKET_MAX_DATA_YEARS = 3  # the screen's latest year of data may be at most this many years before today's year
BUYER_MAX_AGE_DAYS = 7
PILOT_LABEL = "pilot input (--pilot): "  # put before every error found in the pilot input
LISTS = ("un", "ofac", "eu", "uk", "national")  # the screened lists and the hand check of the national list
SCREENED = LISTS[:4]
# Landed-cost warnings that mean the cost may be understated, so the cost gate cannot pass while one stands:
# an extra duty for the origin is not modelled (W_ORIGIN_TREATMENT); no pack, so the customs basis is assumed
# (W_CUSTOMS_BASIS_ASSUMED); a rate checked more than 12 months ago (W_RATE_STALE). The others are carried and
# shown, not gated: W_CUSTOMS_VALUE_FULL_CARRIAGE, W_MIN_WEIGHT_ASSUMED and W_REGIME_FALLBACK (the standard row,
# which the user's proof could only lower) err high; W_FEE_BAND_EDGE may understate by one fee band; W_RATE_DATE
# (an exchange rate dated away from the document) can move the cost either way.
UNDERSTATED = ("W_ORIGIN_TREATMENT", "W_CUSTOMS_BASIS_ASSUMED", "W_RATE_STALE", "W_PACK_TO_CONFIRM")
FACTORS = ("size", "growth", "origin_position", "fragmentation", "price_fit")
_BIG = 10 ** 15


class FeasibilityError(Exception):
    """An input that cannot be used; the CLI prints ``code`` and the message, exit 2."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def scenario_defs() -> List[dict]:
    return io_utf8.read_json(_SCENARIOS)["scenarios"]


# ------------------------------------------------------------------ small helpers
def _fmt(minor: int, currency: str) -> str:
    return str(Decimal(minor).scaleb(-money.exponent(currency)))


def _major(minor: int, currency: str) -> Decimal:
    return Decimal(minor).scaleb(-money.exponent(currency))


def _half_up(x: Fraction) -> int:
    return landed._half_up(x)


def _decimal(value) -> Optional[Decimal]:
    """A JSON string or integer as a Decimal; None when it is anything else (the landed engine reports it)."""
    if value is None or isinstance(value, (bool, float)):
        return None
    try:
        d = Decimal(value if isinstance(value, int) else str(value))
    except ArithmeticError:
        return None
    return d if d.is_finite() else None


def _round(d: Decimal, places: int) -> Decimal:
    return d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def file_stem(name: str) -> str:
    """The landed file's stem as [a-z0-9-], at most 60 characters; "input" when nothing is left."""
    stem = re.sub(r"[^a-z0-9]+", "-", Path(str(name)).stem.lower()).strip("-")[:60].strip("-")
    return stem or "input"


# ------------------------------------------------------------------ scenarios
def _scale_line_total(ln: dict, old_qty: Decimal, new_qty: Decimal, currency) -> None:
    """The line's ``exw_line_total`` (the goods an award wrote) follows the quantity: total x new qty / old qty, rounded
    once, half-up, to the currency's minor unit. Anything the landed engine would refuse is left as it is."""
    total = _decimal(ln.get("exw_line_total"))
    if total is None or old_qty <= 0 or not isinstance(currency, str):
        return
    try:
        places = money.exponent(currency)
        scaled = Fraction(total) * Fraction(new_qty) / Fraction(old_qty) * 10 ** places
    except (ArithmeticError, ValueError, KeyError):
        return
    ln["exw_line_total"] = str(_major(_half_up(scaled), currency))


def _change(data: dict, spec: dict) -> dict:
    """A deep copy of the landed input with the scenario's change; the caller's dict is never touched. A value the
    landed engine would refuse is left as it is, so that the engine reports it."""
    out = copy.deepcopy(data)
    pct = spec.get("main_carriage_percent")
    costs = out.get("costs")
    if pct is not None and isinstance(costs, dict):
        amount, cur = _decimal(costs.get("main_carriage")), out.get("currency")
        if amount is not None and isinstance(cur, str):
            try:
                places = money.exponent(cur)
            except Exception:
                places = None
            if places is not None:
                try:
                    costs["main_carriage"] = str(_round(amount * pct / 100, places))
                except ArithmeticError:
                    pass
    vol = spec.get("volume_percent")
    lines = out.get("lines")
    if vol is not None and isinstance(lines, list):
        for ln in lines:
            if not isinstance(ln, dict):
                continue
            d = _decimal(ln.get("qty"))
            if d is not None:  # a count: half-up at the input's own decimals, never to 0
                try:
                    half = str(_round(d * vol / 100, max(0, -d.as_tuple().exponent)))
                except ArithmeticError:
                    half = None
                if half is not None:
                    ln["qty"] = int(half) if isinstance(ln["qty"], int) else half
                    _scale_line_total(ln, d, Decimal(half), out.get("currency"))
            for key in ("net_kg", "gross_kg"):
                d = _decimal(ln.get(key))
                if d is None:
                    continue
                try:  # exact (1.5 -> 0.75): landed limits only the size of a number, not its decimals
                    with decimal.localcontext() as ctx:
                        ctx.prec = 80
                        ctx.traps[decimal.Inexact] = True
                        exact = d * vol / 100
                except ArithmeticError:
                    continue
                if isinstance(ln[key], int) and exact == exact.to_integral_value():
                    ln[key] = int(exact)
                else:
                    ln[key] = format(exact, "f")
            if isinstance(ln.get("boxes"), int) and not isinstance(ln["boxes"], bool):
                try:
                    ln["boxes"] = int(_round(Decimal(ln["boxes"]) * vol / 100, 0))
                except ArithmeticError:
                    pass
    return out


def _missing_parts(result: dict, rule: str) -> List[str]:
    parts = pricing.cost_parts(rule)
    return [p for p in parts if any(ln[p] is None or p in ln["incomplete"] for ln in result["lines"])]


def _price(result: dict, rule: str, margin: Decimal):
    """(quote or None, missing cost parts, issues as dicts)."""
    try:
        return pricing.quote(result, rule, margin), [], []
    except pricing.QuoteError as exc:
        return None, _missing_parts(result, rule), [_issue(i) for i in exc.issues]


def _issue(i: Issue) -> dict:
    return {"code": i.code, "message": i.message, "line": i.line}


def _missing_value(row: dict) -> dict:
    """What a cost row lacks, kept as data so that each report says it in its own language: the cost part codes, or
    when it names none the engine's messages."""
    return {"parts": list(row["missing"])} if row["missing"] else {"issues": [i["message"] for i in row["items"]]}


def _scenario(spec: dict, data: dict, rule: str, margin: Decimal, today: date, data_dir, roots,
              base_error: bool) -> dict:
    row = {"key": spec["key"], "label": dict(spec["label"]), "complete": False, "cost": None, "price": None,
           "lines": [], "missing": [], "items": []}
    changed = _change(data, spec)
    try:
        res = landed.compute(changed, today, data_dir=data_dir, roots=roots)
    except landed.LandedError as exc:
        if base_error:
            raise
        row["items"] = [_issue(i) for i in exc.issues]
        return row
    q, missing, items = _price(res, rule, margin)
    row["missing"], row["items"] = missing, items
    if q is not None:
        row.update(complete=True, cost=q["totals"]["cost"], price=q["totals"]["price"],
                   lines=[{"no": x["no"], "unit_price": x["unit_price"]} for x in q["lines"]])
    row["_landed"], row["_quote"] = res, q
    return row


# ------------------------------------------------------------------ buyer prices
def parse_buyer_prices(obj) -> Dict[int, int]:
    """The buyer-prices JSON: line number (a JSON string) -> unit price, a positive integer in minor units."""
    if not isinstance(obj, dict) or not obj:
        raise FeasibilityError("E_BUYER_PRICES_INVALID", "the buyer prices must be an object of line number to unit "
                               "price, such as {\"1\": 1500, \"2\": 1080}")
    out: Dict[int, int] = {}
    for key, value in obj.items():
        if not (isinstance(key, str) and re.fullmatch(r"[1-9][0-9]{0,8}", key)):
            raise FeasibilityError("E_BUYER_PRICES_INVALID", "buyer prices: %r is not a line number" % (key,))
        out[int(key)] = value
    return _check_prices(out)


def _check_prices(prices) -> Dict[int, int]:
    if not isinstance(prices, dict):
        raise FeasibilityError("E_BUYER_PRICES_INVALID", "the buyer prices must be a mapping of line number to price")
    for no, price in prices.items():
        if isinstance(no, bool) or not isinstance(no, int) or no < 1:
            raise FeasibilityError("E_BUYER_PRICES_INVALID", "buyer prices: %r is not a line number" % (no,))
        if isinstance(price, bool) or not isinstance(price, int) or not 0 < price < _BIG:
            raise FeasibilityError("E_BUYER_PRICES_INVALID", "buyer prices: line %d needs a positive whole number in "
                                   "minor units, got %r" % (no, price))
    return dict(prices)


def _worked_back(prices: Dict[int, int], res: dict, q: Optional[dict], margin: Decimal) -> dict:
    lines = res["lines"]
    cur = res["currency"]
    unknown = sorted(set(prices) - {ln["no"] for ln in lines})
    absent = [ln["no"] for ln in lines if ln["no"] not in prices]
    if unknown or absent:
        raise FeasibilityError("E_BUYER_PRICES_INVALID", "buyer prices must cover every line exactly once; "
                               "unknown line(s): %s; line(s) without a price: %s"
                               % (", ".join(map(str, unknown)) or "none", ", ".join(map(str, absent)) or "none"))
    rows = []
    for ln in lines:
        qty = Decimal(str(ln["qty"]))
        total = money.line_minor(qty, _major(prices[ln["no"]], cur), cur)
        rows.append({"no": ln["no"], "unit_price": prices[ln["no"]], "price": total})
    price = sum(r["price"] for r in rows)
    if price <= 0:
        raise FeasibilityError("E_BUYER_PRICES_INVALID", "the buyer's prices give a price total of 0; check the "
                               "prices and the quantities")
    out = {"price": price, "lines": rows, "cost": None, "margin": None, "max_cost_for_target": None,
           "cost_gap": None, "meets_target": None}
    if q is None:
        for r in rows:
            r.update(cost=None, margin=None)
        return out
    cost = q["totals"]["cost"]
    for r, x in zip(rows, q["lines"]):
        r["cost"], r["margin"] = x["cost"], pricing._margin(r["price"], x["cost"])
    max_cost = _half_up(Fraction(price) * (1 - Fraction(margin) / 100))
    out.update(cost=cost, margin=pricing._margin(price, cost), max_cost_for_target=max_cost, cost_gap=cost - max_cost,
               meets_target=(price - cost) * 100 >= Fraction(margin) * price)
    return out


# ------------------------------------------------------------------ gates
def _gate(status: str, *parts, **extra) -> dict:
    g = {"status": status, "reason_parts": [{"key": k, "params": p} for k, p in parts]}
    g["reason"] = reason_text(g, "en")
    g.update(extra)
    return g


def _own_text(own) -> bool:
    """A wording the origin pack gave for a line, as a report keeps it: short texts by language, English among them."""
    return (isinstance(own, dict) and isinstance(own.get("en"), str)
            and all(isinstance(k, str) and isinstance(v, str) and len(v) <= 600 for k, v in own.items()))


def reason_text(gate: dict, lang: str) -> str:
    t = report.texts(lang)
    out = []
    for p in gate["reason_parts"]:
        values = {k: _param(v, t, lang) for k, v in p["params"].items() if k != "own"}
        own = p["params"].get("own")
        if _own_text(own):  # the pack's own wording; only {date} is filled in, whatever else the text holds
            out.append(str(own.get(lang) or own["en"]).replace("{date}", str(values.get("date", ""))))
        else:
            out.append(t["r_" + p["key"]].format(**values))
    return " ".join(out)


def _param(value, t: dict, lang: str):
    """A reason value: as it is, {"t": text key, "p": its values}, {"parts": cost part codes} or {"issues": the engine's
    messages}, said in the report's language."""
    if isinstance(value, dict) and "t" in value:
        return t[value["t"]].format(**{k: _param(v, t, lang) for k, v in value.get("p", {}).items()})
    if isinstance(value, dict) and "parts" in value:
        return ", ".join(t.get("part_" + p, p) for p in value["parts"])
    if isinstance(value, dict) and "issues" in value:
        said = [msg.say(m, lang) for m in value["issues"]]
        if lang != "en" and any(s == m for s, m in zip(said, value["issues"])):  # a message the catalogue lacks
            return t["txt_cost_issues"].format(count=len(said))
        return "; ".join(said)
    return value


def _check_market(m) -> dict:
    ok = isinstance(m, dict) and isinstance(m.get("score"), dict)
    sc = m["score"] if ok else {}
    ok = (ok and isinstance(sc.get("score"), int) and not isinstance(sc["score"], bool)
          and isinstance(sc.get("factors"), dict) and all(isinstance(f, dict) for f in sc["factors"].values())
          and isinstance(m.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", m["date"])
          and isinstance(m.get("sources", []), list))
    if ok:
        try:
            date.fromisoformat(m["date"])
        except ValueError:
            ok = False
    if not ok:
        raise FeasibilityError("E_MARKET_INVALID", "this is not a market screen result: it needs a score with whole "
                               "number points and factors, a date as YYYY-MM-DD and, if it gives sources, a list of "
                               "them")
    return m


def _digits(text) -> str:
    return re.sub(r"\D", "", text) if isinstance(text, str) else ""


def _market_gate(m: Optional[dict], today: date, lines: List[dict], destination) -> dict:
    """The market gate. The screen must be for the deal's destination, its HS code (two digits or more) must be a
    prefix of every line's HS code, it must be at most 400 days old and its data must end at most three years before
    today's year."""
    if m is None:
        return _gate("unknown", ("market_none", {}))
    hs = _digits(m.get("hs"))
    reporter = m.get("reporter")
    other_market = (isinstance(destination, str) and bool(destination.strip())
                    and str(reporter).strip().casefold() != destination.strip().casefold())
    uncovered = [ln.get("no") for ln in lines if len(hs) < 2 or not _digits(ln.get("hs_code")).startswith(hs)]
    if other_market or (uncovered and len(uncovered) == len(lines)):  # another market, or no line is this product
        return _gate("unknown", ("market_other", {
            "hs": {"t": "txt_hs", "p": {"hs": hs}} if hs else {"t": "txt_no_hs"},
            "reporter": reporter.strip() if isinstance(reporter, str) and reporter.strip() else {"t": "txt_no_reporter"}}),
                     lines=uncovered)
    if uncovered:  # some lines are not under the screen's code: name them
        return _gate("unknown", ("market_lines", {"hs": hs, "lines": ", ".join(map(str, uncovered))}), lines=uncovered)
    when = date.fromisoformat(m["date"])
    score = m["score"]["score"]
    age = (today - when).days
    if age < 0:
        return _gate("unknown", ("market_future", {"date": m["date"]}))
    if age > MARKET_MAX_AGE_DAYS:
        return _gate("unknown", ("market_old", {"date": m["date"]}))
    fig = m.get("figures")
    year = fig.get("latest_year") if isinstance(fig, dict) else None
    if isinstance(year, bool) or not isinstance(year, int):
        return _gate("unknown", ("market_no_year", {}))
    if year < today.year - MARKET_MAX_DATA_YEARS:
        return _gate("unknown", ("market_data_old", {"year": year, "this_year": today.year}))
    if score < MARKET_MIN:
        return _gate("fail", ("market_fail", {"score": score, "min": MARKET_MIN}))
    got = m["score"]["factors"]
    gaps = [k for k in FACTORS if k not in got or got[k].get("missing") or got[k].get("points") is None]
    gaps += [k for k, f in got.items() if k not in FACTORS and (f.get("missing") or f.get("points") is None)]
    if gaps:
        return _gate("unknown", ("market_missing", {"score": score, "factors": ", ".join(gaps)}), factors=gaps)
    return _gate("pass", ("market_pass", {"score": score}))


def _check_buyer(b) -> dict:
    bad = lambda why: FeasibilityError("E_BUYER_REPORT_INVALID", "this is not a usable buyer report: " + why)  # noqa: E731
    if not isinstance(b, dict) or b.get("kind") != "buyer":
        raise bad("it is not a buyer report (kind buyer)")
    problems = errors(report.check(b))
    if problems:
        raise bad(problems[0].message)
    try:
        date.fromisoformat(b["date"])
    except (ValueError, TypeError):
        raise bad("its date %r is not a real date" % (b.get("date"),)) from None
    status = b.get("list_status")
    if not isinstance(status, dict) or any(k not in status for k in SCREENED) \
            or not any(k in status for k in report.HAND_KEYS):
        raise bad("list_status must give the status of all five lists (%s; or masak in place of national, as reports before Plan 4B say it)"
                  % ", ".join(LISTS))
    return b


def _day(text) -> Optional[date]:
    """A YYYY-MM-DD text as a date; None for anything else."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _within_week(day: Optional[date], today: date) -> bool:
    return day is not None and 0 <= (today - day).days <= BUYER_MAX_AGE_DAYS


def _buyer_who(b: dict) -> dict:
    who = b.get("buyer")
    return who if isinstance(who, dict) else {}


def _buyer_gate(b: Optional[dict], today: date, destination=None) -> dict:
    """The buyer gate. The 7-day window is measured from the oldest of the report date, the list screen (the local
    day ``buyer.screened_on``, or the UTC date of ``buyer.screened_at`` in an older report; neither is unknown) and
    the national-list check (``list_status.national``, or ``masak`` in a report written before Plan 4B), so the windows
    do not stack; and the report must be for a buyer in the
    deal's destination country."""
    if b is None:
        return _gate("unknown", ("buyer_none", {}))
    when = date.fromisoformat(b["date"])
    verdict = b["verdict"]
    if verdict == "stop":
        return _gate("fail", ("buyer_stop", {"date": b["date"]}))
    age = (today - when).days
    if age < 0:
        return _gate("unknown", ("buyer_future", {"date": b["date"]}))
    if age > BUYER_MAX_AGE_DAYS:
        return _gate("unknown", ("buyer_old", {"date": b["date"]}))
    who = _buyer_who(b)
    parts = []
    if "screened_on" in who or "screened_at" in who:  # the local day; a report written before it has the UTC time
        local = "screened_on" in who
        screened = who["screened_on" if local else "screened_at"]
        day = screened if local else (screened[:10] if isinstance(screened, str) else None)
        if not _within_week(_day(day), today):
            parts.append(("buyer_screen_date", {"date": str(screened)[:40]}))
    else:
        parts.append(("buyer_screen_none", {}))
    hand = [k for k in report.HAND_KEYS if k in b["list_status"]][0]  # national; masak in an older report
    checked = b["list_status"][hand]
    if isinstance(checked, str) and checked.startswith("checked "):
        if not _within_week(_day(checked[len("checked "):].strip()), today):
            own = b.get("national_date_text") if hand == "national" else None
            parts.append(("buyer_national_date", dict({"date": checked[len("checked "):].strip()[:40]},
                                                      **({"own": own} if _own_text(own) else {}))))
    country = who.get("country")
    if not (isinstance(country, str) and country.strip()):
        parts.append(("buyer_country_none", {}))
    elif not (isinstance(destination, str) and destination.strip()):
        parts.append(("buyer_no_destination", {}))
    elif country.strip().casefold() != destination.strip().casefold():
        name = who.get("name")
        parts.append(("buyer_country_other", {"name": name if isinstance(name, str) else "?",
                                              "country": country.strip(), "destination": destination.strip()}))
    unchecked = [k for k in SCREENED + (hand,)
                 if not (isinstance(b["list_status"][k], str) and b["list_status"][k].startswith("checked "))]
    if unchecked:
        parts.append(("buyer_unchecked", {"lists": ", ".join(unchecked)}))
    if verdict != "proceed":
        parts.append(("buyer_checks", {}))
    if parts:
        return _gate("unknown", *parts, lists=unchecked)
    return _gate("pass", ("buyer_pass", {"date": b["date"]}))


def _re_export_gate(res: dict) -> dict:
    listed, bad = [], []
    for ln in res["lines"]:
        code = ln.get("hs_code")
        try:
            if code is None:
                raise ValueError("no HS code")
            if hscode.chpl_match(code):
                listed.append(ln["no"])
        except ValueError:
            bad.append(ln["no"])
    parts = []
    if listed:
        parts.append(("re_export_listed", {"lines": ", ".join(map(str, listed))}))
    if bad:
        parts.append(("re_export_bad", {"lines": ", ".join(map(str, bad))}))
    if parts:
        return _gate("unknown", *parts, lines=listed, bad_lines=bad)
    return _gate("pass", ("re_export_pass", {}))


def _margin_gate(wb: Optional[dict], margin: Decimal, cost_known: bool) -> dict:
    if wb is None:
        return _gate("unknown", ("margin_none", {}))
    if not cost_known:
        return _gate("unknown", ("margin_nocost", {}))
    params = {"margin": wb["margin"], "target": str(margin)}
    return _gate("pass" if wb["meets_target"] else "fail", ("margin_pass" if wb["meets_target"] else "margin_fail", params))


# ------------------------------------------------------------------ build
def build(landed_input: dict, rule: str, margin: Decimal, today: date, market: Optional[dict], buyer: Optional[dict],
          buyer_prices: Optional[Dict[int, int]], pilot_input: Optional[dict], data_dir, roots) -> dict:
    """The feasibility result. Raises landed.LandedError (the landed input cannot be worked out), pricing.QuoteError
    (the rule or margin is not usable) and FeasibilityError (a market screen, buyer report or buyer prices that cannot
    be used). Nothing the caller passed in is changed."""
    if not isinstance(landed_input, dict):
        raise FeasibilityError("E_INPUT_INVALID", "the landed input is not an object")
    if not incoterms.is_rule(rule):
        raise pricing.QuoteError([Issue("E_UNKNOWN_INCOTERM", "error", "unknown Incoterms rule %r" % (rule,))])
    if not (isinstance(margin, Decimal) and margin.is_finite() and 0 <= margin < 100):
        raise pricing.QuoteError([Issue("E_MARGIN", "error", "margin %r is not a percentage from 0 up to (not "
                                        "including) 100" % (margin,))])
    if market is not None:
        market = _check_market(market)
    if buyer is not None:
        buyer = _check_buyer(buyer)
    prices = None if buyer_prices is None else _check_prices(buyer_prices)

    scenarios = [_scenario(s, landed_input, rule, margin, today, data_dir, roots, base_error=(s["key"] == "base"))
                 for s in scenario_defs()]
    base = scenarios[0]
    res, quote = base["_landed"], base["_quote"]
    for s in scenarios:
        s.pop("_landed", None)
        s.pop("_quote", None)

    wb = None if prices is None else _worked_back(prices, res, quote, margin)
    landed_warnings = [{"code": i["code"], "message": i["message"], "line": i.get("line")}
                       for i in res["issues"] if i.get("severity") == "warning"]
    understated = sorted({w["code"] for w in landed_warnings if w["code"] in UNDERSTATED})
    low = [("cost_understated", {"codes": ", ".join(understated)})] if understated else []
    cost_gate = (_gate("unknown", *low) if base["complete"] and low
                 else _gate("pass", ("cost_pass", {"rule": rule})) if base["complete"]
                 else _gate("unknown", ("cost_unknown", {"missing": _missing_value(base)}), *low,
                            missing=list(base["missing"])))
    gates = {"market": _market_gate(market, today, res["lines"], landed_input.get("destination")), "cost_complete": cost_gate,
             "margin": _margin_gate(wb, margin, base["complete"]), "buyer": _buyer_gate(buyer, today, landed_input.get("destination")),
             "re_export": _re_export_gate(res)}
    statuses = [g["status"] for g in gates.values()]
    verdict = "no-go" if "fail" in statuses else "go" if all(s == "pass" for s in statuses) else "conditional"

    pilot = None
    if pilot_input is not None:
        if not isinstance(pilot_input, dict):
            raise FeasibilityError("E_INPUT_INVALID", "the pilot input is not an object")
        try:
            pres = landed.compute(copy.deepcopy(pilot_input), today, data_dir=data_dir, roots=roots)
        except landed.LandedError as exc:  # say which input it is: the deal's (--landed) or the pilot's
            raise landed.LandedError([Issue(i.code, i.severity, PILOT_LABEL + i.message, i.line)
                                      for i in exc.issues]) from None
        pq, pmissing, pitems = _price(pres, rule, margin)
        pilot = {"complete": pq is not None, "currency": pres["currency"], "margin_target": str(margin),
                 "landed_warnings": [{"code": i["code"], "message": i["message"], "line": i.get("line")}
                                     for i in pres["issues"] if i.get("severity") == "warning"],
                 "cost": None if pq is None else pq["totals"]["cost"],
                 "price": None if pq is None else pq["totals"]["price"],
                 "lines": [] if pq is None else [{"no": x["no"], "unit_price": x["unit_price"]} for x in pq["lines"]],
                 "missing": pmissing, "items": pitems}

    ms = None
    if market is not None:
        stamps = sorted(str(s["retrieved_at"])[:10] for s in market.get("sources", [])
                        if isinstance(s, dict) and s.get("retrieved_at"))
        ms = {"score": market["score"]["score"], "date": market["date"], "retrieved": stamps[-1] if stamps else market["date"]}
    return {"rule": rule, "currency": res["currency"], "doc_id": res.get("doc_id"), "margin_target": str(margin),
            "date": today.isoformat(), "scenarios": scenarios, "worked_back": wb, "gates": gates, "verdict": verdict,
            "pilot": pilot, "market": ms, "landed_warnings": landed_warnings,
            "buyer": None if buyer is None else {"verdict": buyer["verdict"], "date": buyer["date"],
                                                 "name": _text_or_none(_buyer_who(buyer).get("name")),
                                                 "country": _text_or_none(_buyer_who(buyer).get("country"))}}


def _text_or_none(x) -> Optional[str]:
    return x.strip() if isinstance(x, str) and x.strip() else None


# ------------------------------------------------------------------ the report
def make_report(result: dict, lang: str, landed_name: str, prices_name: Optional[str] = None,
                pilot_name: Optional[str] = None) -> dict:
    lang = lang if lang in report.LANGS else "en"
    t = report.texts(lang)
    cur, today = result["currency"], result["date"]
    verdict, rule, target = result["verdict"], result["rule"], result["margin_target"]
    label = t["verdict_" + verdict]
    gates = result["gates"]
    src_landed = t["src_landed"].format(file=landed_name)
    src_prices = t["src_prices"].format(file=prices_name) if prices_name else None
    base = result["scenarios"][0]
    wb = result["worked_back"]

    def money_fig(name, minor, source=None, unit=None):
        return {"label": name, "value": _fmt(minor, cur), "unit": unit or cur, "source": source or src_landed,
                "retrieved": today}

    counts = {s: sum(1 for g in gates.values() if g["status"] == s) for s in ("pass", "fail", "unknown")}
    summary = [{"text": t["feas_summary_1"].format(verdict=label, passed=counts["pass"], failed=counts["fail"],
                                                    unknown=counts["unknown"], total=len(gates))}]
    if base["complete"]:
        summary.append({"text": t["feas_summary_2"].format(margin=target, rule=rule),
                        "figures": [money_fig(t["lbl_cost"], base["cost"]), money_fig(t["lbl_price"], base["price"])]})
    else:
        summary.append({"text": t["feas_summary_incomplete"].format(missing=_param(_missing_value(base), t, lang))})
    if wb is not None and wb["margin"] is not None:
        summary.append({"text": t["feas_summary_buyer"].format(margin=wb["margin"], target=target),
                        "figures": [{"label": t["lbl_margin_buyer"], "value": wb["margin"], "unit": "%",
                                     "source": "%s; %s" % (src_landed, src_prices or t["src_prices_none"]),
                                     "retrieved": today}]})

    rows = [[t["gate_" + k], t["status_" + g["status"]], reason_text(g, lang)] for k, g in gates.items()]
    findings = [{"text": t["feas_gates"], "table": {"headers": [t["th_gate"], t["th_status"], t["th_reason"]],
                                                      "rows": rows}}]
    if result["market"]:
        m = result["market"]
        findings.append({"text": t["feas_market_line"].format(date=m["date"]),
                         "figures": [{"label": t["lbl_market_score"], "value": m["score"], "unit": "/100",
                                      "source": "UN Comtrade", "retrieved": m["retrieved"]}]})
    if result.get("buyer"):
        b = result["buyer"]
        findings.append({"text": t["feas_buyer_line"].format(
            name=b.get("name") or t["txt_not_recorded"], country=b.get("country") or t["txt_not_recorded"],
            date=b["date"], verdict=t["verdict_" + b["verdict"].replace(" ", "_")])})

    analysis = []
    srows = []
    for s in result["scenarios"]:
        name = s["label"].get(lang) or s["label"]["en"]
        if s["complete"]:
            srows.append([name, t["txt_yes"], _fmt(s["cost"], cur), _fmt(s["price"], cur),
                          " / ".join(_fmt(x["unit_price"], cur) for x in s["lines"])])
        else:
            srows.append([name, t["txt_no"], "-", "-", _param({"parts": s["missing"]}, t, lang) or "-"])
    analysis.append({"text": t["feas_scenarios"].format(rule=rule, margin=target, currency=cur),
                     "table": {"headers": [t["th_scenario"], t["th_complete"], t["th_cost"], t["th_price"],
                                           t["th_unit_prices"]], "rows": srows},
                     "table_source": {"source": src_landed, "retrieved": today}})
    if wb is not None:
        both = "%s; %s" % (src_landed, src_prices or t["src_prices_none"])
        figs = [money_fig(t["lbl_buyer_total"], wb["price"], src_prices or t["src_prices_none"])]
        if wb["margin"] is not None:
            figs += [{"label": t["lbl_margin_buyer"], "value": wb["margin"], "unit": "%",
                      "source": "%s; %s" % (src_landed, src_prices or t["src_prices_none"]), "retrieved": today},
                     money_fig(t["lbl_max_cost"], wb["max_cost_for_target"], both),
                     money_fig(t["lbl_cost_gap"], wb["cost_gap"], both)]
        analysis.append({"text": t["feas_worked_back"].format(margin=target), "figures": figs})
        wrows = [[str(r["no"]), _fmt(r["unit_price"], cur), "-" if r["cost"] is None else _fmt(r["cost"], cur),
                  _fmt(r["price"], cur), "-" if r["margin"] is None else r["margin"] + " %"] for r in wb["lines"]]
        analysis.append({"text": t["feas_worked_back_lines"],
                         "table": {"headers": [t["th_line"], t["th_buyer_unit"], t["th_cost"], t["th_price"],
                                               t["th_margin"]], "rows": wrows},
                         "table_source": {"source": src_prices or t["src_prices_none"], "retrieved": today}})

    recs = [{"text": t["feas_rec_" + verdict.replace("-", "_")]}]
    if wb is not None and wb["cost_gap"] is not None and gates["margin"]["status"] == "fail":
        recs.append({"text": t["feas_rec_margin"].format(target=target, gap=_fmt(wb["cost_gap"], cur),
                                                         max=_fmt(wb["max_cost_for_target"], cur), currency=cur)})
    pilot = result["pilot"]
    limits = [{"text": t["feas_limits_1"]}]
    if pilot is None:
        limits.append({"text": t["feas_limits_no_pilot"]})
    elif pilot["complete"]:
        pcur = pilot["currency"]
        psrc = t["src_landed"].format(file=pilot_name or landed_name)
        recs.append({"text": t["feas_pilot"].format(margin=pilot["margin_target"]),
                     "figures": [{"label": t["lbl_cost"], "value": _fmt(pilot["cost"], pcur), "unit": pcur,
                                  "source": psrc, "retrieved": today},
                                 {"label": t["lbl_price"], "value": _fmt(pilot["price"], pcur), "unit": pcur,
                                  "source": psrc, "retrieved": today}]})
    else:
        recs.append({"text": t["feas_pilot_incomplete"].format(missing=_param(_missing_value(pilot), t, lang))})
    for k, g in gates.items():
        if g["status"] == "unknown":
            limits.append({"text": t["feas_limits_unknown"].format(gate=t["gate_" + k], reason=reason_text(g, lang))})
    for w in result.get("landed_warnings") or []:
        limits.append({"text": t["feas_limits_landed"].format(code=w["code"], message=engine_said(w, lang))})

    return {"kind": "feasibility", "lang": lang, "title": t["feas_title"].format(doc=result.get("doc_id") or landed_name,
                                                                                rule=rule),
            "date": today, "verdict": verdict,
            "sections": [{"key": k, "items": v} for k, v in zip(report.SECTION_KEYS,
                                                               (summary, findings, analysis, recs, limits))],
            "feasibility": _said(json.loads(json.dumps(result)), lang)}


def engine_said(item: dict, lang: str) -> str:
    """An engine message ({code, message}) in ``lang``: through the catalogue, else a note in that language that
    names the code and points to the landed-cost result, so that no English text is left in another language."""
    said = msg.say(item["message"], lang)
    if lang != "en" and said == item["message"]:
        return report.texts(lang)["txt_engine_untranslated"].format(code=item["code"])
    return said


def _said(result: dict, lang: str) -> dict:
    """The engine result as the report keeps it: each gate's reason and each engine message (the landed-cost
    warnings, and the items of a scenario or pilot that could not be priced) in the report's language; reason_parts
    and the codes keep what they were made from. An English report keeps the result exactly as the engine gave it."""
    if lang == "en":
        return result
    for g in result.get("gates", {}).values():
        if isinstance(g, dict) and isinstance(g.get("reason_parts"), list):
            g["reason"] = reason_text(g, lang)
    rows = list(result.get("scenarios") or []) + ([result["pilot"]] if isinstance(result.get("pilot"), dict) else [])
    for item in (result.get("landed_warnings") or []) + [i for r in rows
                                                         for i in (r.get("items") or []) + (r.get("landed_warnings") or [])]:
        if isinstance(item, dict) and isinstance(item.get("message"), str):
            item["message"] = engine_said(item, lang)
    return result
