"""The quotation price: a margin read as people write it, unit prices from the landed cost under one Incoterms rule,
and the quotation input and internal workings that `cost quote` writes.

Money is integer minor units. Each unit price is worked once from exact fractions and rounded half-up to the
currency's minor unit. A cost part that is missing, or worked from missing parts, blocks the price: no price
without a full cost. Freight and insurance shown apart are at cost, never marked up (spec section 5: moving margin
out of the goods would be a lever on the declared value)."""
from __future__ import annotations

import dataclasses
import types
from decimal import Decimal
from fractions import Fraction
from typing import List, Optional, Tuple

from . import checks, incoterms, landed, money, msg
from .docmodel import _doc_id, parse_decimal
from .issues import Issue

INTERNAL = "INTERNAL — price workings, not for the buyer"
_APART = (("main_carriage", "freight"), ("insurance", "insurance"))  # cost part shown apart -> its document row


class QuoteError(Exception):
    """No price can be given; ``issues`` are the blocking errors (the CLI prints them, exit 2)."""

    def __init__(self, issues: List[Issue]):
        super().__init__("; ".join(i.message for i in issues))
        self.issues = issues


def parse_margin(text: str) -> Tuple[Optional[Decimal], List[Issue]]:
    """The margin on the price in percent, from "18", "18%", "%18", " 18 " or "18,5". None with E_MARGIN unless it
    is a number from 0 up to (not including) 100; W_MARGIN_SMALL below 1, where 0.18 was likely meant as 18 %."""
    s = "".join(str(text).split())
    if s.startswith("%"):
        s = s[1:]
    elif s.endswith("%"):
        s = s[:-1]
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    try:
        m = parse_decimal(s, "margin")
    except ValueError:
        m = None
    if m is not None and m != 0 and m.adjusted() < -9:  # too small to mean anything; keeps the arithmetic quick
        m = None
    if m is None or not 0 <= m < 100:
        return None, [Issue("E_MARGIN", "error", "margin %r is not a percentage from 0 up to (not including) 100, "
                            "such as 18 or 18%%" % (text,))]
    if 0 < m < 1:
        meant = format((m * 100).normalize(), "f")
        return m, [Issue("W_MARGIN_SMALL", "warning", "margin %s means %s %%, below 1 %%; did you mean %s %%?"
                         % (text, format(m, "f"), meant))]
    return m, []


def cost_parts(rule: str) -> List[str]:
    """The landed-cost amounts the seller pays under ``rule`` (``landed.rule_parts``)."""
    return landed.rule_parts(rule)


def _missing(ln: dict, parts: List[str], rule: str) -> List[Issue]:
    out = []
    for part in parts:
        state = "missing" if ln[part] is None else "incomplete" if part in ln["incomplete"] else None
        if state is not None:
            text = msg.en("msg_cost_missing", line=ln["no"], part=part, state=state, rule=rule)
            out.append(Issue("E_COST_MISSING", "error", text, ln["no"]))
    return out


def _margin(price: int, cost: int) -> Optional[str]:
    """(price - cost) / price as a percentage string with 2 decimals, half-up; None when the price is 0."""
    if price == 0:
        return None
    return str(Decimal(landed._half_up(Fraction(price - cost, price) * 10000)).scaleb(-2))


def quote(landed_result: dict, rule: str, margin: Decimal, separate_costs: bool = False) -> dict:
    """Unit prices for the lines of a landed result under ``rule`` at ``margin`` percent of the price. With
    ``separate_costs`` the main carriage and insurance the rule includes are shown apart at cost, and the margin
    sits in the goods price. Raises QuoteError when the rule or margin is not usable or a cost part is missing."""
    if not incoterms.is_rule(rule):
        raise QuoteError([Issue("E_UNKNOWN_INCOTERM", "error", "unknown Incoterms rule %r" % (rule,))])
    if not (isinstance(margin, Decimal) and margin.is_finite() and 0 <= margin < 100):
        raise QuoteError([Issue("E_MARGIN", "error", "margin %r is not a percentage from 0 up to (not including) 100"
                                % (margin,))])
    parts = cost_parts(rule)
    gaps = [issue for ln in landed_result["lines"] for issue in _missing(ln, parts, rule)]
    if gaps:
        raise QuoteError(gaps)

    cur = landed_result["currency"]
    keep = 1 - Fraction(margin) / 100
    apart = [part for part, _ in _APART if separate_costs and incoterms.includes(rule, part)]
    lines, warnings = [], []
    for ln in landed_result["lines"]:
        cost = sum(ln[p] for p in parts)
        shares = sum(ln[p] for p in apart)
        qty = Decimal(str(ln["qty"]))
        unit = landed._half_up((Fraction(cost) / keep - shares) / Fraction(qty))  # minor units, rounded once
        total = money.line_minor(qty, _major(unit, cur), cur)
        lines.append({"no": ln["no"], "sku": ln.get("sku"), "description": ln.get("description"),
                      "hs_code": ln.get("hs_code"), "qty": ln["qty"], "unit": ln.get("unit"), "cost": cost,
                      "unit_price": unit, "line_total": total, "margin_actual": _margin(total + shares, cost)})
        if ln.get("hs_code"):
            warnings += checks._chpl_warning(types.SimpleNamespace(no=ln["no"], hs_code=ln["hs_code"]))
    shown = {row: (sum(ln[part] for ln in landed_result["lines"]) if part in apart else None) for part, row in _APART}
    totals = {"cost": sum(x["cost"] for x in lines),
              "price": sum(x["line_total"] for x in lines) + sum(v for v in shown.values() if v is not None)}
    if rule == "DDP":
        warnings.insert(0, Issue("W_DDP_TAX_ON_COST", "warning", "DDP: duty and VAT are worked on the cost-based "
                                 "customs value, but at the border they are worked on the sale price, so they are low "
                                 "by about margin × rate. Have the customs broker check duty and VAT on the sale "
                                 "price."))
    return {"rule": rule, "currency": cur, "margin_target": str(margin),
            "margin_actual": _margin(totals["price"], totals["cost"]), "separate_costs": bool(separate_costs),
            "lines": lines, "freight": shown["freight"], "insurance": shown["insurance"], "totals": totals,
            "warnings": [dataclasses.asdict(w) for w in warnings]}


def _major(minor: Optional[int], currency: str) -> Optional[Decimal]:
    return None if minor is None else Decimal(minor).scaleb(-money.exponent(currency))


def quotation_input(landed_result: dict, q: dict, doc_id: str, place: str, inland: bool, mode: str,
                    issue_date: str, langs: List[str]) -> dict:
    """The quotation document input: the priced lines, and the text fields (buyer, payment terms, validity, lead
    time) left null for the skill to fill. Raises ValueError for a doc_id or place a document cannot carry."""
    _doc_id(doc_id)
    if not place.strip():
        raise ValueError("--place must name the place, such as Tashkent")
    cur = q["currency"]

    def text(minor):
        return None if minor is None else str(_major(minor, cur))
    lines = [{"no": x["no"], "sku": x["sku"], "description": x["description"], "hs_code": x["hs_code"],
              "qty": x["qty"], "unit": "pcs" if x["unit"] is None else x["unit"], "unit_price": text(x["unit_price"]),
              "boxes": ln.get("boxes"), "net_kg": ln.get("net_kg"), "gross_kg": ln.get("gross_kg")}
             for x, ln in zip(q["lines"], landed_result["lines"])]
    return {"kind": "quotation", "doc_id": doc_id, "issue_date": issue_date, "langs": list(langs), "buyer": None,
            "currency": cur, "incoterm": q["rule"], "named_place": place, "mode": mode, "place_is_inland": inland,
            "lines": lines, "freight": text(q["freight"]), "insurance": text(q["insurance"]),
            "costs_in_unit_prices": not q["separate_costs"], "payment_terms": None, "validity_days": None,
            "lead_time": None, "end_use_clause": False, "notes": []}


def workings_rows(landed_result: dict, q: dict, doc_id: str, place: str, warnings: List[dict]) -> List[list]:
    """The internal workings sheet: each line's cost parts, cost, price and margin; never for the buyer."""
    cur = q["currency"]
    parts = cost_parts(q["rule"])
    rows: List[list] = [
        [INTERNAL], ["Document", doc_id], ["Rule", "%s %s, Incoterms 2020" % (q["rule"], place)], ["Currency", cur],
        ["Margin target %", Decimal(q["margin_target"])],
        ["Margin actual %", None if q["margin_actual"] is None else Decimal(q["margin_actual"])],
        ["Freight and insurance", "shown apart at cost" if q["separate_costs"] else "in the unit prices"], [],
        ["No.", "SKU", "Description", "HS code", "Qty", "Unit"] + parts
        + ["Cost", "Unit price", "Line total", "Margin %"]]
    for x, ln in zip(q["lines"], landed_result["lines"]):
        rows.append([x["no"], x["sku"], x["description"], x["hs_code"], Decimal(str(x["qty"])), x["unit"]]
                    + [_major(ln[p], cur) for p in parts]
                    + [_major(x["cost"], cur), _major(x["unit_price"], cur), _major(x["line_total"], cur),
                       None if x["margin_actual"] is None else Decimal(x["margin_actual"])])
    rows.append([])
    for key, name in (("freight", "Freight, at cost"), ("insurance", "Insurance, at cost")):
        if q[key] is not None:
            rows.append([name, _major(q[key], cur)])
    rows += [["Total cost", _major(q["totals"]["cost"], cur)], ["Total price", _major(q["totals"]["price"], cur)]]
    if warnings:
        rows += [[]] + [[w["code"], w["message"]] for w in warnings]
    return rows
