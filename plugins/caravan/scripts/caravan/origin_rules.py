"""Origin check, part one: the agreement rule atoms and the bill of materials (BOM) of a product.

Caravan keeps what the user records and never decides origin. A material's ``origin`` is the user's own record, a data
label with one of three words; it is not a verdict. Values are integers in the smallest currency unit (C16)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

from . import fx, io_utf8, landed, money, packs

ATOMS = packs.RULE_ATOMS
ORIGINS = ("originating", "non_originating", "unknown")  # the user's record, a data label
_SKU = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_VALUE = re.compile(r"^[0-9]{1,15}(\.[0-9]{1,8})?$")
_HS = re.compile(r"(?:[0-9]{2}|[0-9]{4}|[0-9]{6}|[0-9]{8}|[0-9]{10})")
_MATERIAL_KEYS = ("name", "hs", "value", "value_minor", "currency", "origin")
BOM_DIR = "boms"


class OriginError(Exception):
    """A record cannot be read or saved; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _bad(where: str, why: str) -> OriginError:
    return OriginError("E_BOM_INVALID", "%s: %s" % (where, why))


@dataclass
class Material:
    """One input material of one finished unit. ``origin`` is the user's record, never a verdict of Caravan."""
    hs: Optional[str]
    value_minor: int
    currency: str
    origin: str
    name: str = ""


def _material(raw, where: str) -> Material:
    if not isinstance(raw, dict):
        raise _bad(where, "must be an object with value, currency and origin")
    for key in raw:
        if key not in _MATERIAL_KEYS:
            raise _bad("%s.%s" % (where, key), "is not a key of a material; use one of %s" % list(_MATERIAL_KEYS))
    hs = raw.get("hs")
    if hs is not None and (not isinstance(hs, str) or not re.fullmatch(_HS.pattern, hs)):
        raise _bad(where + ".hs", "must be a code of digits written as text such as \"5205\" (or left out), got %r" % (hs,))
    currency = raw.get("currency")
    try:
        money.exponent(currency)
    except (money.UnknownCurrency, TypeError):
        raise _bad(where + ".currency", "%r is not a currency in Caravan's currency list" % (currency,)) from None
    origin = raw.get("origin")
    if origin not in ORIGINS:
        raise _bad(where + ".origin", "must be one of %s (your own record of the material), got %r"
                   % (list(ORIGINS), origin))
    name = raw.get("name", "")
    if not isinstance(name, str) or len(name) > 120 or re.search(r"[\x00-\x1f]", name):
        raise _bad(where + ".name", "must be one line of text")
    if "value_minor" in raw and "value" not in raw:  # a saved record read back
        minor = raw["value_minor"]
        if isinstance(minor, bool) or not isinstance(minor, int) or minor <= 0:
            raise _bad(where + ".value_minor", "must be a whole number above 0, got %r" % (minor,))
        return Material(hs, minor, currency, origin, name.strip())
    value = raw.get("value")
    if not isinstance(value, str) or not _VALUE.fullmatch(value):
        raise _bad(where + ".value", "must be a decimal written as text such as \"2.10\" (digits and one point), got %r"
                   % (value,))
    try:
        minor = money.to_minor(value, currency)
    except ValueError as exc:
        raise _bad(where + ".value", str(exc)) from None
    if minor <= 0:
        raise _bad(where + ".value", "must be above 0, got %s" % value)
    return Material(hs, minor, currency, origin, name.strip())


def read_bom(data) -> List[Material]:
    """The materials of a BOM given as ``{"materials": [...]}`` (values as decimal texts, or ``value_minor`` as saved)."""
    if not isinstance(data, dict) or not isinstance(data.get("materials"), list) or not data["materials"]:
        raise _bad("materials", "must be a non-empty list of {name, hs, value, currency, origin}")
    extra = [k for k in data if k not in ("materials", "sku")]
    if extra:
        raise _bad(extra[0], "is not a key of a BOM; use materials")
    return [_material(m, "materials[%d]" % i) for i, m in enumerate(data["materials"])]


def bom_path(data_dir, sku: str) -> Path:
    if not isinstance(sku, str) or not _SKU.fullmatch(sku):
        raise _bad("sku", "must be letters, digits and . _ - only (at most 64), got %r" % (sku,))
    return Path(data_dir) / BOM_DIR / (sku + ".json")


def save_bom(data_dir, sku: str, data) -> Path:
    """Check the BOM and write ``<data>/boms/<sku>.json`` with every value in minor units. Nothing is written on error."""
    path = bom_path(data_dir, sku)
    materials = read_bom(data)
    record = {"sku": sku, "materials": [
        {"name": m.name, "hs": m.hs, "value_minor": m.value_minor, "currency": m.currency, "origin": m.origin}
        for m in materials]}
    io_utf8.atomic_write_json(path, record)
    return path


def load_bom(data_dir, sku: str) -> List[Material]:
    path = bom_path(data_dir, sku)
    if not path.is_file():
        raise OriginError("E_BOM_NOT_FOUND", "no BOM saved for %s; save one first with origin bom" % sku)
    try:
        return read_bom(io_utf8.read_json(path))
    except (OSError, ValueError) as exc:
        if isinstance(exc, OriginError):
            raise
        raise OriginError("E_BOM_INVALID", 'the BOM file "%s" cannot be read: %s' % (path, exc)) from None


# ------------------------------------------------------------------ the check (Task 28b)
# The only three verdicts. Each is a statement about the rule and the data given, never about the goods' origin.
RESULTS = ("met", "not_met", "cannot_tell")
WORDS = {"met": "meets the rule on the data given", "not_met": "does not meet the rule on the data given",
         "cannot_tell": "cannot tell"}
NOT_CHECKED = ("supplier_declarations", "cumulation", "tolerance")  # what no result covers
_LEVEL = {"cc": (2, "chapter"), "cth": (4, "heading"), "ctsh": (6, "subheading")}
_PERCENTS = ("max_nom_percent", "min_rvc_percent")


def words(result: str, lang: str = "en") -> str:
    """The verdict phrase of ``result`` (one of RESULTS) in ``lang``."""
    from .labels import label
    return label("or_v_" + result, lang)


def _not_qualifying(materials: List[Material]) -> List[Material]:
    """Materials counted against the rule: anything not recorded as originating, so an unknown record counts (addendum
    section 10)."""
    return [m for m in materials if m.origin != "originating"]


def _outside_value(price_minor: int, currency: str, materials: List[Material], table):
    """The total value of the counted materials in ``currency`` (minor units), or (None, why). A currency is converted
    once per currency, not per material."""
    totals: Dict[str, int] = {}
    for m in _not_qualifying(materials):
        totals[m.currency] = totals.get(m.currency, 0) + m.value_minor
    total = 0
    for cur, minor in sorted(totals.items()):
        if cur == currency:
            total += minor
            continue
        if table is None:
            return None, "a material is in %s and no rate table was given to convert it to %s" % (cur, currency)
        try:
            total += fx.convert(minor, cur, currency, table)
        except fx.RateMissing as exc:
            return None, "the rate table has no rate for %s to %s: %s" % (cur, currency, exc)
    return total, None


def _cents(numerator: int, denominator: int) -> int:
    """numerator / denominator as hundredths of a percent-point, rounded once, half-up (both above or equal 0)."""
    x = Fraction(numerator * 10000, denominator)
    return int(x + Fraction(1, 2)) if x >= 0 else -int(-x + Fraction(1, 2))


def _pct(cents: int) -> str:
    sign, c = ("-", -cents) if cents < 0 else ("", cents)
    return "%s%d.%02d" % (sign, c // 100, c % 100)


def _shown_pct(cents: int, exact: Fraction, bound: Decimal) -> str:
    """The percent for the workings: 2 places, or, when those round to the bound itself while the exact figure is not the
    bound, as many places (up to 8) as tell the two apart, so "40.00 % ... at most 40 %" never reads as met when it is not."""
    text = _pct(cents)
    if Decimal(text) != bound or exact == Fraction(bound):
        return text
    for places in range(3, 9):
        scaled = exact * 10 ** places
        rounded = Decimal(int(scaled + Fraction(1, 2))).scaleb(-places)
        if rounded != bound:
            return format(rounded, "f")
    step = Decimal(1).scaleb(-8)  # closer than 8 places: say which side of the bound it is on
    return format(bound + step if exact > Fraction(bound) else bound - step, "f")


def _atom_result(atom: str, expr: dict, product_hs, price_minor, currency, basis, materials, table, nom) -> dict:
    def out(result: str, workings: str) -> dict:
        return {"atom": atom, "result": result, "workings": workings}
    if atom == "manual":
        return out("cannot_tell", "cannot tell: judge it yourself: the rule for this product is not a formula in the "
                                  "pack, so read the agreement text for it")
    if atom == "wholly_obtained":
        counted = _not_qualifying(materials)
        if counted:
            return out("not_met", "%d material(s) count against the rule (%s), so the goods are not wholly obtained "
                                  "on the BOM as given"
                       % (len(counted), ", ".join(m.name or (m.hs or "no code") for m in counted)))
        return out("cannot_tell", "the BOM lists no counted material, but whether the goods are wholly obtained is for "
                                  "you to judge; Caravan does not decide it")
    if atom in _LEVEL:
        n, name = _LEVEL[atom]
        if not isinstance(product_hs, str) or len(product_hs) < n:
            return out("cannot_tell", "the product code %r has fewer than %d digits, so its %s is not known"
                       % (product_hs, n, name))
        counted = _not_qualifying(materials)
        if not counted:
            return out("met", "no material counts against the rule, so no %s change is needed" % name)
        for m in counted:
            if m.hs is not None and len(m.hs) >= n and m.hs[:n] == product_hs[:n]:
                return out("not_met", "material %s (%s) is in the same %s as the product (%s)"
                           % (m.name or "without a name", m.hs, name, product_hs[:n]))
        short = [m for m in counted if m.hs is None or len(m.hs) < n]
        if short:
            return out("cannot_tell", "material %s has no HS code of %d digits, so its %s is not known"
                       % (short[0].name or "without a name", n, name))
        return out("met", "every counted material is in another %s than the product (%s)" % (name, product_hs[:n]))
    # a percent atom
    limit = Decimal(str(expr[atom]))
    if expr.get("of") != basis:
        return out("cannot_tell", "the rule takes the percent of the %s price but the price you gave is the %s price"
                   % (expr.get("of"), basis))
    if nom is None or nom[0] is None:
        return out("cannot_tell", nom[1] if nom else "the value of the materials is not known")
    if atom == "max_nom_percent":
        met = nom[3] <= Fraction(limit)  # the exact figure; the rounded one is only for display
        return out("met" if met else "not_met", "NOM %s %% of the %s price; the rule allows at most %s %%"
                   % (_shown_pct(nom[0], nom[3], limit), basis, limit))
    rvc = _cents(price_minor - nom[2], price_minor)
    met = 100 - nom[3] >= Fraction(limit)
    return out("met" if met else "not_met", "regional value %s %% of the %s price (100 less NOM); the rule needs at "
               "least %s %%" % (_shown_pct(rvc, 100 - nom[3], limit), basis, limit))


def _walk(expr: dict, ctx) -> tuple:
    """(result, atoms) of one rule expression; any / all combine as the plan says."""
    for op in ("any", "all"):
        if op in expr:
            subs = [_walk(e, ctx) for e in expr[op]]
            results = [r for r, _ in subs]
            atoms = [a for _, group in subs for a in group]
            if op == "any":
                got = "met" if "met" in results else "cannot_tell" if "cannot_tell" in results else "not_met"
            else:
                got = "not_met" if "not_met" in results else "cannot_tell" if "cannot_tell" in results else "met"
            return got, atoms
    atom = next(k for k in expr if k != "of")
    one = _atom_result(atom, expr, *ctx)
    return one["result"], [one]


def _has_percent(expr: dict) -> bool:
    for op in ("any", "all"):
        if op in expr:
            return any(_has_percent(e) for e in expr[op])
    return any(k in _PERCENTS for k in expr)


def evaluate(rule: dict, product_hs: str, price_minor: int, currency: str, basis: str,
             materials: List[Material], table=None) -> dict:
    """The rule against the BOM: ``{"result": met|not_met|cannot_tell, "atoms": [{atom, result, workings}],
    "nom_percent": "23.20"|None}``. The NOM percent is one Fraction, rounded once, half-up, to 2 decimals. A statement
    about the rule on the data given, never about the goods' origin."""
    nom = None  # (cents, why-less, value) or (None, why)
    if isinstance(price_minor, int) and not isinstance(price_minor, bool) and price_minor > 0:
        value, why = _outside_value(price_minor, currency, materials, table)
        nom = (None, why) if value is None else (_cents(value, price_minor), None, value, Fraction(value * 100, price_minor))
    else:
        nom = (None, "the price must be above 0 to take a percent of it")
    result, atoms = _walk(rule, (product_hs, price_minor, currency, basis, materials, table, nom))
    shown = _pct(nom[0]) if nom[0] is not None and _has_percent(rule) else None
    return {"result": result, "atoms": atoms, "nom_percent": shown}


def rule_for(rules: dict, product_hs: str) -> Optional[dict]:
    """The rule row with the longest HS prefix of ``product_hs``, or None."""
    best = None
    for row in rules.get("rules", []):
        hs = row["hs"]
        if isinstance(product_hs, str) and product_hs.startswith(hs) and (best is None or len(hs) > len(best["hs"])):
            best = row
    return best


def check(pack, agreement_id: str, sku: str, line_no: int, product_hs: str, price_minor: int, currency: str,
          basis: str, materials: List[Material], table=None) -> dict:
    """The whole check of one product against one agreement of ``pack`` (the destination's pack, or None). With no rule
    recorded the result is cannot_tell and says so; nothing is inferred from silence."""
    cc = pack.country.upper() if pack is not None else None
    rules = packs.agreement_rules(pack, agreement_id) if pack is not None else None
    row = rule_for(rules, product_hs) if rules is not None else None
    base = {"sku": sku, "line": line_no, "agreement": agreement_id, "hs": product_hs, "basis": basis,
            "price_minor": price_minor, "currency": currency, "pack_country": cc,
            "materials": [{"name": m.name, "hs": m.hs, "value_minor": m.value_minor, "currency": m.currency,
                           "origin": m.origin} for m in materials],
            "not_checked": list(NOT_CHECKED), "duty_saved": None, "duty_saved_currency": None, "duty_saved_why": None}
    if row is None:
        if pack is None:
            why = "there is no destination pack on this machine, so no rule is recorded for %s" % product_hs
        else:
            why = "no rule recorded in the %s pack for %s; check the agreement yourself" % (cc, product_hs)
        base.update({"result": "cannot_tell", "atoms": [], "nom_percent": None, "reason": why, "rule_status": None,
                     "proof": None, "cumulation": None, "tolerance": None})
        return base
    got = evaluate(row["rule"], product_hs, price_minor, currency, basis, materials, table)
    base.update(got)
    base.update({"reason": None, "rule_status": row.get("status"), "proof": rules.get("proof"),
                 "cumulation": rules.get("cumulation"), "tolerance": rules.get("tolerance")})
    return base


def summary(result: dict, as_of, lang: str = "en") -> dict:
    """The check summary the deal page reads (C21): ``{"result", "as_of", "words"}``."""
    return {"result": result["result"], "as_of": as_of.isoformat() if hasattr(as_of, "isoformat") else as_of,
            "words": words(result["result"], lang)}


def duty_saved(landed_input: dict, regime: str, line_no: int, today, data_dir=None, roots=None) -> Optional[int]:
    """The amount of ``duty_saved_in`` alone; its currency is the landed input's, so use ``duty_saved_in`` to label it."""
    got = duty_saved_in(landed_input, regime, line_no, today, data_dir, roots)
    return None if got is None else got[0]


def duty_saved_in(landed_input: dict, regime: str, line_no: int, today, data_dir=None, roots=None):
    """(amount, currency) of what line ``line_no``'s duty would drop by under ``regime``: that line's duty in the standard run less its duty in
    the run with the agreement's regime, in minor units (C10). None when either duty is not known, the line is not
    there, or the regime has no row for the line's code (the standard rate would be used, which saves nothing)."""
    lines = landed_input.get("lines") if isinstance(landed_input, dict) else None
    if not isinstance(lines, list) or isinstance(line_no, bool) or not isinstance(line_no, int) \
            or not 1 <= line_no <= len(lines):
        return None
    duties, cur = [], None
    for which in ("standard", regime):
        data = dict(landed_input, regime=which)
        out = landed.compute(data, today, data_dir=data_dir, roots=roots)
        if which != "standard" and any(i.get("code") == "W_REGIME_FALLBACK" and i.get("line") == line_no
                                       for i in out["issues"]):
            return None
        duties.append(out["lines"][line_no - 1]["duty"])
        cur = out["currency"]  # the currency landed.compute used: the label of the amount, never the shipment's
    if duties[0] is None or duties[1] is None:
        return None
    return duties[0] - duties[1], cur


def sheet(result: dict, s, langs, as_of):
    """The internal check sheet (workings: no brand, never in documents/). Its verdict is one of the three phrases; the
    only place a material is called by its recorded origin is the column labelled "origin as you recorded it"."""
    from . import sheets
    from .labels import label
    lang = list(langs)[0]
    cur = result["currency"]

    def text(mapping) -> Optional[str]:
        if not isinstance(mapping, dict) or not mapping:
            return None
        return mapping.get(lang) or mapping.get("en") or next(iter(mapping.values()))
    if result["duty_saved"] is not None:
        dcur = result.get("duty_saved_currency") or cur
        duty = "%s %s" % (money.format_minor(result["duty_saved"], dcur, lang), dcur)
    else:
        duty = "%s: %s" % (label("or_not_run", lang), result.get("duty_saved_why") or "-")
    status = label("or_status_to_confirm", lang) if result.get("rule_status") == "to_confirm" else None
    fields = [sheets.Field("shipment", "cmp_shipment", s.id), sheets.Field("as_of", "cmp_as_of", as_of.isoformat()),
              sheets.Field("line", "or_f_line", str(result["line"])), sheets.Field("sku", "or_f_sku", result["sku"]),
              sheets.Field("hs", "or_f_hs", result["hs"]), sheets.Field("agreement", "or_f_agreement", result["agreement"]),
              sheets.Field("basis", "or_f_basis", result["basis"].upper()),
              sheets.Field("price", "or_f_price", "%s %s" % (money.format_minor(result["price_minor"], cur, lang), cur)),
              sheets.Field("verdict", "or_f_verdict", words(result["result"], lang)),
              sheets.Field("nom", "or_f_nom", result["nom_percent"]),
              sheets.Field("duty", "or_f_duty", duty), sheets.Field("proof", "or_f_proof", text(result.get("proof"))),
              sheets.Field("status", "or_f_status", status)]
    if result.get("reason"):
        fields.append(sheets.Field("reason", "or_f_reason", result["reason"]))
    atoms = [{"atom": label("or_a_" + a["atom"], lang), "result": label("or_r_" + a["result"], lang),
              "workings": a["workings"]} for a in result["atoms"]]
    mats = [{"name": m["name"] or None, "hs": m["hs"], "value": "%s %s" % (money.format_minor(m["value_minor"], m["currency"], lang), m["currency"]),
             "origin": m["origin"]} for m in result["materials"]]
    notes = [label("or_note_scope", lang), label("or_note_nc", lang)]
    for key, field_ in (("or_note_cum", "cumulation"), ("or_note_tol", "tolerance")):
        got = text(result.get(field_))
        if got:
            notes.append("%s %s" % (label(key, lang), got))
    tables = [sheets.Table("atoms", "or_t_atoms", [sheets.Column(k, "or_c_" + k) for k in ("atom", "result", "workings")],
                           atoms),
              sheets.Table("materials", "or_t_materials",
                           [sheets.Column(k, "or_c_" + k) for k in ("name", "hs", "value", "origin")], mats)]
    return sheets.Sheet(kind="origin_check", title="or_title", langs=list(langs), issue_date=as_of.isoformat(),
                        number=None, banner=None, fields=fields, tables=tables, notes=notes)
