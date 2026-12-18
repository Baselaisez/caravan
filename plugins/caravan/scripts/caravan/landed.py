"""Landed cost from EXW to the buyer's door, every figure sourced and dated.

``compute`` walks the rules of the Plan 2 brief (Task 9) in order, 1 to 13. Money is integer minor units; rates
and percentages are Decimal or Fraction, and each amount is rounded once, half-up. A missing rate is None, never 0:
a figure that depends on it is worked out from the known parts and named in ``incomplete``, and the missing item
is listed with its reason."""
from __future__ import annotations

import dataclasses
import re
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import countries, fx, hscode, incoterms, io_utf8, money, msg, packs
from .docmodel import parse_decimal, text_field
from .issues import Issue

_DATA = Path(__file__).parent / "data"
COMPONENTS = ("export_clearance", "main_carriage", "insurance", "unloading_at_destination", "import_clearance")
LINE_AMOUNTS = ("goods", "export_clearance", "main_carriage", "insurance", "customs_value", "duty", "excise", "fees",
                "import_clearance", "unloading_at_destination", "vat", "landed", "per_unit")
TOTAL_AMOUNTS = LINE_AMOUNTS[:-1]  # per-unit figures of different lines do not add up to anything
_CUSTOMS_PARTS = {"cif": ("goods", "export_clearance", "main_carriage", "insurance"),
                  "fob": ("goods", "export_clearance")}
_LANDED_PARTS = ("goods",) + COMPONENTS + ("duty", "excise", "fees")
_DDP_TAXES = ("duty", "excise", "fees", "vat")  # the seller pays them under DDP and cannot recover the VAT
_GENERIC_VAT_BASE = ("customs_value", "duty", "excise")
_BASIS = {"weight": "gross_kg", "value": "goods", "boxes": "boxes"}
_MODES = ("sea", "road", "rail", "air", "multimodal")  # as incoterms.mode_warnings
_TOP_KEYS = ("doc_id", "currency", "origin", "destination", "shipment_date", "mode", "allocate_by", "regime",
             "lines", "costs", "extra_rates", "rates_file", "show_in")
_LINE_KEYS = ("sku", "description", "hs_code", "dest_code", "qty", "unit", "exw_unit_price", "exw_line_total", "net_kg",
              "gross_kg", "boxes")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Every input number is below 1E+16 and, unless 0, at least 1E-9: far beyond any shipment, and inside what Decimal
# sums without overflow, what Fraction takes without hanging and what JSON prints (Python's 4300-digit limit).
_MAX_ADJUSTED, _MIN_ADJUSTED = 15, -9
_MAX_COUNT = 10 ** 16


class LandedError(Exception):
    """The input cannot be worked out; ``issues`` are the blocking errors (the CLI prints them, exit 2)."""

    def __init__(self, issues: List[Issue]):
        super().__init__("; ".join(i.message for i in issues))
        self.issues = issues


class _Missing(Exception):
    """A figure cannot be worked out; the message is the reason shown in ``missing``."""


# ------------------------------------------------------------------ input
@dataclasses.dataclass
class _Line:
    no: int
    echo: dict  # the input fields shown again in the output
    lookup_code: str
    qty: Decimal
    price: Decimal
    net_kg: Optional[Decimal]
    gross_kg: Optional[Decimal]
    boxes: Optional[int]
    line_total: Optional[int] = None  # exw_line_total in minor units; replaces qty x price when given


@dataclasses.dataclass
class _Input:
    doc_id: str
    currency: str
    destination: str
    on: date
    mode: str
    allocate_by: str
    regime: str
    lines: List[_Line]
    costs: Dict[str, Optional[int]]
    given: List[packs.RateRow]
    rates_file: Optional[str]
    show_in: Optional[str]
    origin: Optional[str] = None


def _text(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("%s must be a non-empty text, got %r" % (where, value))
    return value


def _currency(value, where: str) -> str:
    try:
        money.exponent(_text(value, where))
    except money.UnknownCurrency:
        raise ValueError("%s must be an upper-case currency code Caravan knows, got %r" % (where, value)) from None
    return value


def _choice(value, where: str, options) -> str:
    if not isinstance(value, str) or value not in options:
        raise ValueError("%s must be one of %s, got %r" % (where, ", ".join(options), value))
    return value


def _iso_date(value, where: str) -> date:
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise ValueError("%s must be a date as YYYY-MM-DD, got %r" % (where, value))
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("%s is not a real date: %r" % (where, value)) from None


def _bounded(d: Decimal, where: str) -> Decimal:
    """``d`` when it is 0 or between 1E-9 and 1E+16 in size (see _MAX_ADJUSTED)."""
    if d != 0 and not _MIN_ADJUSTED <= d.adjusted() <= _MAX_ADJUSTED:
        raise ValueError("%s is out of range: give a number below 1E+16 and, unless 0, at least 1E-9, got %s"
                         % (where, format(d, ".3E")))
    return d


def _number(value, where: str, required: bool = False, positive: bool = False) -> Optional[Decimal]:
    """A JSON string or integer (never a float), 0 or more; above 0 when ``positive``; within the bounds."""
    if value is None:
        if required:
            raise ValueError("%s is required" % where)
        return None
    d = parse_decimal(value, where)
    if d < 0 or (positive and d == 0):
        raise ValueError("%s must be %s, got %r" % (where, "above 0" if positive else "0 or more", value))
    return _bounded(d, where)


def _cost(value, where: str, currency: Optional[str]) -> Optional[int]:
    amount = _number(value, where)
    if amount is None or currency is None:  # null is "not known"; a bad currency is reported on its own
        return None
    try:
        return money.to_minor(amount, currency)
    except ValueError as exc:
        raise ValueError("%s: %s" % (where, exc)) from None


def _boxes(value, where: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < _MAX_COUNT:
        raise ValueError("%s must be a whole number from 0 to below 1E+16, got %r" % (where, value))
    return value


def _code(value, where: str) -> str:
    if value is None:
        raise ValueError("%s is required" % where)
    if not isinstance(value, str):
        raise ValueError("%s must be a text such as \"630221\", not %r" % (where, value))
    try:
        return hscode.normalize(value)
    except ValueError as exc:
        raise ValueError("%s: %s" % (where, exc)) from None


def _given_row(row, where: str, i: int, today: date) -> packs.RateRow:
    """An ``extra_rates`` row, checked like a rates.csv row (its line number is its place in the list)."""
    if not isinstance(row, dict):
        raise ValueError("%s must be an object with the rates.csv fields" % where)
    unknown = [k for k in row if k not in packs.RATES_HEADER]
    if unknown:
        raise ValueError("%s: unknown field %s; the fields are those of rates.csv: %s"
                         % (where, ", ".join(map(repr, unknown)), ", ".join(packs.RATES_HEADER)))
    cells = []
    for key in packs.RATES_HEADER:
        value = row.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError("%s: %s must be a string such as \"10\", not %r" % (where, key, value))
        cells.append(value or "")
    try:
        got = packs._rate_row(cells, i, today)
    except ValueError as exc:
        raise ValueError("%s: %s" % (where, exc)) from None
    for key, value in (("ad_valorem_percent", got.ad_valorem), ("min_per_kg", got.min_per_kg)):
        if value is not None:
            _bounded(value, "%s %s" % (where, key))
    return got


def _read_input(data, today: date) -> _Input:
    """Every problem in the input, as E_INPUT_INVALID naming the field and the line; raises LandedError."""
    errors: List[Issue] = []

    def check(fn, value, where: str, *rest, line: Optional[int] = None, **kwargs):
        try:
            return fn(value, where, *rest, **kwargs)
        except ValueError as exc:
            errors.append(Issue("E_INPUT_INVALID", "error", str(exc), line))
        except ArithmeticError as exc:  # Decimal's own message is only its class, such as [<class 'decimal.Overflow'>]
            errors.append(Issue("E_INPUT_INVALID", "error", "%s cannot be worked with (%s)"
                                % (where, type(exc).__name__), line))
        return None

    def unknown_keys(obj: dict, allowed, where: str, line: Optional[int] = None) -> None:
        for key in obj:
            if key not in allowed:
                errors.append(Issue("E_INPUT_INVALID", "error", "%s: unknown field %r" % (where, key), line))

    if not isinstance(data, dict):
        raise LandedError([Issue("E_INPUT_INVALID", "error", "the input must be a JSON object")])
    unknown_keys(data, _TOP_KEYS, "the input")
    doc_id = check(_text, data.get("doc_id"), "doc_id")
    currency = check(_currency, data.get("currency"), "currency")
    if data.get("origin") is not None:
        check(_text, data["origin"], "origin")
    destination = check(_text, data.get("destination"), "destination")
    if destination is not None and not re.fullmatch(r"[A-Za-z]{2}", destination):
        errors.append(Issue("E_INPUT_INVALID", "error", "destination must be a two-letter country code, got %r"
                            % destination))
    on = check(_iso_date, data.get("shipment_date"), "shipment_date")
    mode = check(_choice, data.get("mode"), "mode", _MODES)
    allocate_by = check(_choice, data.get("allocate_by"), "allocate_by", tuple(_BASIS))
    regime = "standard" if data.get("regime") is None else check(_text, data["regime"], "regime")

    lines: List[_Line] = []
    raw_lines = data.get("lines")
    if not isinstance(raw_lines, list) or not raw_lines:
        errors.append(Issue("E_INPUT_INVALID", "error", "lines must be a non-empty list"))
        raw_lines = []
    for no, raw in enumerate(raw_lines, 1):
        where = "line %d" % no
        if not isinstance(raw, dict):
            errors.append(Issue("E_INPUT_INVALID", "error", "%s must be an object" % where, no))
            continue
        before = len(errors)
        unknown_keys(raw, _LINE_KEYS, where, no)
        for key in ("sku", "description", "unit"):
            check(text_field, raw.get(key), key, where, line=no)
        hs = check(_code, raw.get("hs_code"), where + " hs_code", line=no)
        dest = None if raw.get("dest_code") is None else check(_code, raw["dest_code"], where + " dest_code", line=no)
        qty = check(_number, raw.get("qty"), where + " qty", required=True, positive=True, line=no)
        price = check(_number, raw.get("exw_unit_price"), where + " exw_unit_price", required=True, line=no)
        total = check(_cost, raw.get("exw_line_total"), where + " exw_line_total", currency, line=no)
        net = check(_number, raw.get("net_kg"), where + " net_kg", line=no)
        gross = check(_number, raw.get("gross_kg"), where + " gross_kg", line=no)
        boxes = check(_boxes, raw.get("boxes"), where + " boxes", line=no)
        if len(errors) == before:
            # The code used abroad: dest_code, else the HS-6 part; the origin's digits after the sixth never travel.
            lookup = dest or hscode.to_hs6(hs) or hs
            echo = {"no": no}
            echo.update({k: raw.get(k) for k in ("sku", "description", "hs_code", "dest_code", "qty", "unit",
                                                 "net_kg", "gross_kg", "boxes")})
            lines.append(_Line(no, echo, lookup, qty, price, net, gross, boxes, total))

    costs: Dict[str, Optional[int]] = {}
    raw_costs = data.get("costs")
    if not isinstance(raw_costs, dict):
        errors.append(Issue("E_INPUT_INVALID", "error", "costs must be an object holding exactly %s"
                            % ", ".join(COMPONENTS)))
    else:
        for key in raw_costs:
            if key not in COMPONENTS:
                errors.append(Issue("E_INPUT_INVALID", "error", "costs: unknown component %r; costs holds exactly %s"
                                    % (key, ", ".join(COMPONENTS))))
        for name in COMPONENTS:
            if name not in raw_costs:
                errors.append(Issue("E_INPUT_INVALID", "error", "costs.%s is missing: give an amount, \"0\" for none,"
                                    " or null when it is not known" % name))
                continue
            costs[name] = check(_cost, raw_costs[name], "costs." + name, currency)

    given: List[packs.RateRow] = []
    extra = data.get("extra_rates") or []
    if not isinstance(extra, list):
        errors.append(Issue("E_INPUT_INVALID", "error", "extra_rates must be a list of rows"))
        extra = []
    for i, row in enumerate(extra, 1):
        got = check(_given_row, row, "extra_rates row %d" % i, i, today)
        if got is not None:
            given.append(got)
    for i, a in enumerate(given):
        for b in given[i + 1:]:
            if ((a.tax, a.code, a.regime) == (b.tax, b.code, b.regime) and a.valid_from <= (b.valid_to or date.max)
                    and b.valid_from <= (a.valid_to or date.max)):
                errors.append(Issue("E_INPUT_INVALID", "error", "extra_rates rows %d and %d: %s %s %s overlap in time"
                                    % (a.line, b.line, a.tax, a.code, a.regime)))

    rates_file = None if data.get("rates_file") is None else check(_text, data["rates_file"], "rates_file")
    show_in = None if data.get("show_in") is None else check(_currency, data["show_in"], "show_in")
    if show_in is not None and data.get("rates_file") is None:
        errors.append(Issue("E_INPUT_INVALID", "error", "show_in %s needs a rates_file to convert with" % show_in))
    if errors:
        raise LandedError(errors)
    # kept as written; the origin check reads it as a country ("DE", "Germany"...), a code being best
    origin = data["origin"].strip() or None if isinstance(data.get("origin"), str) else None
    return _Input(doc_id, currency, destination.upper(), on, mode, allocate_by, regime, lines, costs, given,
                  rates_file, show_in, origin)


# ------------------------------------------------------------------ pack, given rows and rate table


def _destination_pack(country: str, data_dir, roots) -> Optional[packs.Pack]:
    try:
        pack = packs.load_pack(country, data_dir, roots)
    except packs.PackError as exc:
        raise LandedError([Issue("E_PACK_INVALID", "error", "pack %s cannot be loaded: %s" % (country, exc))])
    return pack if pack is not None and "destination" in pack.roles else None


def _lookup_rows(inp: _Input, pack: Optional[packs.Pack]) -> Optional[packs.Pack]:
    """What rates are looked up in: the pack, each given row replacing the pack rows of the same tax, code and
    regime. Without a pack, a holder of the given rows alone, used only for Pack.rate and Pack.alternatives."""
    if not inp.given:
        return pack
    if pack is None:
        return packs.Pack(country=inp.destination, name="given rates", roles=[], version="", currency=inp.currency,
                          fx_source="ecb", languages=[], destination={}, path=Path("."), rows=list(inp.given))
    replaced = {(r.tax, r.code, r.regime) for r in inp.given}
    rows = [r for r in pack.rows if (r.tax, r.code, r.regime) not in replaced] + list(inp.given)
    return dataclasses.replace(pack, rows=rows)


def _rate_table(rates_file: Optional[str], data_dir) -> Optional[fx.RateTable]:
    if rates_file is None:
        return None
    path = Path(data_dir) / rates_file if data_dir is not None else Path(rates_file)
    try:
        table = fx.load_table(path)
    except fx.RateFileInvalid as exc:
        raise LandedError([Issue("E_RATE_FILE_INVALID", "error", str(exc))])
    return table


def rule_parts(rule: str) -> List[str]:
    """The landed-cost amounts the seller pays under ``rule``: the goods, the components the rule includes, and for
    DDP the import taxes too (the seller cannot recover the VAT). One source for ``at_rule`` and for a quotation."""
    parts = ["goods"] + [c for c in COMPONENTS if incoterms.includes(rule, c)]
    return parts + (list(_DDP_TAXES) if rule == "DDP" else [])


# ------------------------------------------------------------------ arithmetic
def _half_up(x: Fraction) -> int:
    n = (abs(x) * 2 + 1) // 2
    return int(n) if x >= 0 else -int(n)


def _percent(minor: int, percent: Decimal) -> int:
    return _half_up(Fraction(minor) * Fraction(percent) / 100)


def _row_item(row: packs.RateRow) -> str:
    return "%s %s (%s)" % (row.tax, row.code, row.regime)


class _Figures:
    """The amounts of one line (or of the totals), each with a state: ok, missing (None) or incomplete."""

    def __init__(self):
        self.value: Dict[str, Optional[int]] = {}
        self.state: Dict[str, str] = {}

    def put(self, name: str, value: Optional[int], deps=(), incomplete: bool = False) -> None:
        self.value[name] = value
        if value is None:
            self.state[name] = "missing"
        elif incomplete or not self.ok(deps):
            self.state[name] = "incomplete"
        else:
            self.state[name] = "ok"

    def ok(self, names) -> bool:
        return all(self.state[n] == "ok" for n in names)

    def known_sum(self, names) -> int:
        return sum(self.value[n] for n in names if self.value[n] is not None)

    def incomplete(self, names) -> List[str]:
        return [n for n in names if self.state.get(n) == "incomplete"]


# ------------------------------------------------------------------ the run
class _Run:
    def __init__(self, inp: _Input, pack: Optional[packs.Pack], table: Optional[fx.RateTable], today: date):
        self.inp, self.pack, self.table, self.today = inp, pack, table, today
        self.cur = inp.currency
        self.rates = _lookup_rows(inp, pack)
        self.given = {id(r) for r in inp.given}
        self.vat_base = (tuple(pack.destination["vat_base"]) if pack is not None and "vat_base" in pack.destination
                         else _GENERIC_VAT_BASE)
        self.figs = [_Figures() for _ in inp.lines]
        self.duty_basis: List[Optional[str]] = [None] * len(inp.lines)
        self.duty_regime = [inp.regime] * len(inp.lines)
        self.vat_rows: List[Optional[packs.RateRow]] = [None] * len(inp.lines)
        self.weights: List = []
        self.issues: List[Issue] = []
        self.missing: List[dict] = []
        self.sources: Dict[str, dict] = {}
        self.confirmed: set = set()  # items already warned about as to_confirm
        self.table_used = False
        self.min_weight_warned = False

    # -------------------------------------------------- bookkeeping
    def warn(self, code: str, message: str, line: Optional[int] = None) -> None:
        self.issues.append(Issue(code, "warning", message, line))

    def miss(self, line: Optional[int], item: str, reason: str) -> None:
        self.missing.append({"line": line, "item": item, "reason": reason})

    def flag(self, item: str, status: Optional[str]) -> None:
        """A to_confirm row, fee or base amount that is used: one W_PACK_TO_CONFIRM, once per item."""
        if status == "to_confirm" and item not in self.confirmed and self.pack is not None:
            self.confirmed.add(item)
            w = packs.confirm_issue(self.pack, item)
            self.issues.append(Issue(w.code, w.severity, w.message))

    def use(self, item: str, source: Optional[str], checked_on: Optional[date], frm: str,
            status: Optional[str] = None) -> None:
        """Rules 12 and 13: list a row, fee or base amount once, and warn when it is stale or to be confirmed."""
        if item in self.sources:
            return
        if status == "to_confirm":
            self.flag(item, status)
            self.sources[item] = {"item": "%s %s" % (item, packs.TO_CONFIRM_MARK), "source": source,
                                  "checked_on": checked_on.isoformat() if checked_on else None, "from": frm,
                                  "status": status}
            if checked_on is None or not packs.stale(checked_on, self.today):
                return
        else:
            self.sources[item] = {"item": item, "source": source, "checked_on": checked_on.isoformat(), "from": frm}
        if packs.stale(checked_on, self.today):
            self.warn("W_RATE_STALE", msg.en("msg_rate_stale", item=item, source=source, day=checked_on.isoformat(),
                                             today=self.today.isoformat()))

    def use_row(self, row: packs.RateRow) -> None:
        self.use(_row_item(row), row.source, row.checked_on, "given" if id(row) in self.given else self.pack_from,
                 row.status)

    @property
    def pack_from(self) -> str:
        return "pack %s" % self.pack.country

    def convert(self, minor: int, frm: str, to: str, what: str) -> int:
        if frm == to:
            return minor
        if self.table is None:
            raise _Missing("%s is in %s; converting it to %s needs a rates_file" % (what, frm, to))
        try:
            out = fx.convert(minor, frm, to, self.table)
        except fx.RateMissing:
            raise _Missing("%s is in %s, and \"%s\" has no rate for %s to %s" % (what, frm, self.inp.rates_file, frm, to))
        except money.UnknownCurrency as exc:
            raise _Missing("%s cannot be converted: %s" % (what, exc))
        self.table_used = True
        return out

    def minor(self, value: Fraction, currency: str, what: str) -> int:
        try:
            return _half_up(value * 10 ** money.exponent(currency))
        except money.UnknownCurrency:
            raise _Missing("%s is in %s, a currency Caravan does not know" % (what, currency))

    def split(self, total: Optional[int]) -> List[Optional[int]]:
        return [None] * len(self.figs) if total is None else money.allocate(total, self.weights)

    # -------------------------------------------------- rules 1 to 3
    def goods(self) -> None:
        for ln, fig in zip(self.inp.lines, self.figs):
            try:
                fig.put("goods", ln.line_total if ln.line_total is not None
                        else money.line_minor(ln.qty, ln.price, self.cur))
            except ArithmeticError:  # beyond what Decimal can hold as a whole number of minor units
                raise LandedError([Issue("E_INPUT_INVALID", "error", "line %d: qty %s x exw_unit_price %s is too large"
                                         % (ln.no, ln.qty, ln.price), ln.no)]) from None

    def allocation_basis(self) -> None:
        name = _BASIS[self.inp.allocate_by]
        if name == "goods":
            weights = [fig.value["goods"] for fig in self.figs]
        else:
            weights = [getattr(ln, name) for ln in self.inp.lines]
        errors = [Issue("E_ALLOC_BASIS", "error", "line %d has no %s, so the shared costs cannot be split by %s"
                        % (ln.no, name, self.inp.allocate_by), ln.no)
                  for ln, w in zip(self.inp.lines, weights) if w is None]
        if not errors and sum(weights) <= 0:
            errors = [Issue("E_ALLOC_BASIS", "error", "the lines' %s add up to 0, so the shared costs cannot be split "
                            "by %s" % (name, self.inp.allocate_by))]
        if errors:
            raise LandedError(errors)
        self.weights = weights

    def components(self) -> None:
        for name in COMPONENTS:
            total = self.inp.costs[name]
            if total is None:
                self.miss(None, name, "costs.%s is not given (null); give \"0\" when there is none" % name)
            for fig, share in zip(self.figs, self.split(total)):
                fig.put(name, share)

    def origin_treatment(self) -> None:
        """The pack's base duty rates hold for the origins its author checked (most-favoured-nation treatment);
        any other origin, or none given, is warned, since an extra duty may apply that is not modelled."""
        checked = (self.pack.destination.get("base_rate_origins") if self.pack is not None else None) or []
        code = countries.code_of(self.inp.origin)
        if not checked or code in checked:
            return
        if self.inp.origin is None:
            given = msg.en("msg_origin_none")
        elif code is None:
            given = msg.en("msg_origin_unread", text=self.inp.origin[:60])
        else:
            given = msg.en("msg_origin_given", origin=code)
        key = "msg_origin_treatment_uz" if self.pack.country == "UZ" else "msg_origin_treatment"  # its law, by name
        self.warn("W_ORIGIN_TREATMENT", msg.en(key, country=self.pack.country, origins=", ".join(checked), given=given))

    def customs_value(self) -> None:
        self.origin_treatment()
        if self.pack is not None and self.pack.destination.get("customs_value_basis") is not None:
            basis = self.pack.destination["customs_value_basis"]
            if packs.is_to_confirm(self.pack.destination):
                w = packs.confirm_issue(self.pack, "destination")
                self.issues.append(Issue(w.code, w.severity, w.message))
        else:
            basis = "cif"
            self.warn("W_CUSTOMS_BASIS_ASSUMED", msg.en("msg_customs_basis_assumed", country=self.inp.destination))
            if self.pack is not None and packs.is_to_confirm(self.pack.destination):
                w = packs.confirm_issue(self.pack, "destination")
                self.issues.append(Issue(w.code, w.severity, w.message))
        parts = _CUSTOMS_PARTS[basis]
        for fig in self.figs:
            fig.put("customs_value", fig.known_sum(parts), parts)
        if basis == "cif" and (self.inp.costs["main_carriage"] or 0) > 0:
            self.warn("W_CUSTOMS_VALUE_FULL_CARRIAGE", msg.en("msg_customs_value_full_carriage"))

    # -------------------------------------------------- rules 4 and 5
    def lookup(self, tax: str, ln: _Line, regime: str) -> Optional[packs.Lookup]:
        return None if self.rates is None else self.rates.rate(tax, ln.lookup_code, self.inp.on, regime)

    def found(self, look: Optional[packs.Lookup], tax: str, ln: _Line) -> packs.RateRow:
        if look is None:
            raise _Missing("there is no destination pack for %s, and extra_rates gives no %s row"
                           % (self.inp.destination, tax))
        if look.status == "national_code_needed":
            raise _Missing("%s for %s: %s; put the national code in the line's dest_code"
                           % (tax, ln.lookup_code, look.reason))
        if look.status != "found":
            raise _Missing(look.reason)
        self.flag(_row_item(look.row), look.row.status)
        return look.row

    def no_rate(self, row: packs.RateRow) -> str:
        where = ("extra_rates row %d" % row.line if id(row) in self.given
                 else "rates.csv line %d of the %s pack" % (row.line, self.pack.country))
        return "the %s row %s (%s) at %s has no rate%s" % (row.tax, row.code, row.regime, where,
                                                          ": " + row.note if row.note else "")

    def min_weight(self, ln: _Line) -> Decimal:
        which = "net"
        if self.pack is not None:
            which = self.pack.destination.get("min_per_kg_weight")
            if which is None:  # rule R7: the pack does not say; gross weight gives the higher minimum
                which = "gross"
                if not self.min_weight_warned:
                    self.min_weight_warned = True
                    self.warn("W_MIN_WEIGHT_ASSUMED", msg.en("msg_min_weight_assumed", country=self.pack.country))
        kg = ln.net_kg if which == "net" else ln.gross_kg
        if kg is None:
            raise _Missing("line %d has no %s_kg, which the minimum duty per kg needs" % (ln.no, which))
        return kg

    def row_amount(self, row: packs.RateRow, ln: _Line, customs_value: int) -> Tuple[int, str]:
        """max(ad valorem, minimum per kg), and which of the two it is."""
        if row.ad_valorem is None:
            raise _Missing(self.no_rate(row))
        ad = _percent(customs_value, row.ad_valorem)
        if row.min_per_kg is None:
            return ad, "ad_valorem"
        kg = self.min_weight(ln)
        what = "the minimum of %s %s per kg in %s" % (row.min_per_kg, row.min_currency, _row_item(row))
        least = self.convert(self.minor(Fraction(row.min_per_kg) * Fraction(kg), row.min_currency, what),
                             row.min_currency, self.cur, what)
        return (ad, "ad_valorem") if ad >= least else (least, "min_per_kg")

    def tax(self, tax: str) -> None:
        """Duty in the chosen regime (falling back to standard where it has no row), or excise in standard."""
        for i, (ln, fig) in enumerate(zip(self.inp.lines, self.figs)):
            regime = self.inp.regime if tax == "duty" else "standard"
            look = self.lookup(tax, ln, regime)
            if regime != "standard" and look is not None and look.status == "no_row":
                self.warn("W_REGIME_FALLBACK", msg.en("msg_regime_fallback", line=ln.no, tax=tax, regime=regime), ln.no)
                regime = "standard"
                look = self.lookup(tax, ln, regime)
            try:
                row = self.found(look, tax, ln)
                amount, basis = self.row_amount(row, ln, fig.value["customs_value"])
            except _Missing as exc:
                amount, basis = None, None
                self.miss(ln.no, tax, str(exc))
            else:
                self.use_row(row)
            fig.put(tax, amount, ("customs_value",))
            if tax == "duty":
                self.duty_basis[i], self.duty_regime[i] = basis, regime

    # -------------------------------------------------- rule 6
    def fee_money(self, value: Decimal, currency: str, what: str) -> int:
        what = "%s (%s %s)" % (what, value, currency)
        return self.convert(self.minor(Fraction(value), currency, what), currency, self.cur, what)

    def banded(self, fee: packs.Fee, customs_value: int, what: str) -> int:
        """Rule R5: the band by the total customs value in the band currency; the band amount in the fee's currency,
        or times a base amount in its currency; rounded once there, then converted."""
        in_band = self.convert(customs_value, self.cur, fee.band_currency, "the total customs value for " + what)
        value = Decimal(in_band).scaleb(-money.exponent(fee.band_currency))
        try:
            band, on_edge = fee.band_for(value)
        except ValueError as exc:  # above a closed last band
            raise _Missing(str(exc)) from None
        if on_edge:
            self.warn("W_FEE_BAND_EDGE", msg.en("msg_fee_band_edge", what=what, value=value, currency=fee.band_currency,
                                                edge=band.upper))
        if fee.unit is None:
            return self.fee_money(band.amount, fee.currency, what)
        base = self.pack.base_amounts[fee.unit]
        item = "base amount %s" % fee.unit
        self.flag(item, base.status)
        if base.amount is None:
            raise _Missing("%s counts in the %s, which the %s pack marks as to be confirmed with no amount"
                           % (what, item, self.pack.country))
        if base.valid_from > self.inp.on:
            raise _Missing("%s counts in the %s, which is valid from %s, after the shipment date %s"
                           % (what, item, base.valid_from.isoformat(), self.inp.on.isoformat()))
        what = "%s (%s x %s of %s %s)" % (what, band.amount, item, base.amount, base.currency)
        amount = self.convert(self.minor(Fraction(band.amount) * Fraction(base.amount), base.currency, what),
                              base.currency, self.cur, what)
        self.use(item, base.source, base.checked_on, self.pack_from, base.status)
        return amount

    def fee(self, fee: packs.Fee, customs_value: int) -> int:
        what = "fee " + fee.name
        self.flag(what, fee.status)
        if fee.kind is None:
            raise _Missing("%s is marked to be confirmed in the %s pack, with no amount recorded"
                           % (what, self.pack.country))
        if fee.kind == "fixed":
            return self.fee_money(fee.amount, fee.currency, what)
        if fee.kind == "banded":
            return self.banded(fee, customs_value, what)
        amount = _percent(customs_value, fee.percent)
        if fee.min is not None:
            amount = max(amount, self.fee_money(fee.min, fee.currency, what + " minimum"))
        if fee.max is not None:
            amount = min(amount, self.fee_money(fee.max, fee.currency, what + " maximum"))
        return amount

    def fees(self) -> None:
        """Every fee on the whole shipment, summed, then allocated once."""
        customs_value = sum(fig.value["customs_value"] for fig in self.figs)
        value_ok = all(fig.ok(("customs_value",)) for fig in self.figs)
        if self.pack is None:
            total, incomplete = None, False
            self.miss(None, "fees", "there is no destination pack for %s, so its customs fees are not known"
                      % self.inp.destination)
        else:
            known, gaps, on_value = [], False, False
            for fee in self.pack.fees:
                try:
                    known.append(self.fee(fee, customs_value))
                except _Missing as exc:
                    gaps = True
                    self.miss(None, "fee " + fee.name, str(exc))
                    continue
                on_value = on_value or fee.kind != "fixed"
                self.use("fee " + fee.name, fee.source, fee.checked_on, self.pack_from, fee.status)
            total = sum(known) if known or not gaps else None  # a pack with no fees charges none
            incomplete = gaps or (on_value and not value_ok)
        for fig, share in zip(self.figs, self.split(total)):
            fig.put("fees", share, incomplete=incomplete)

    # -------------------------------------------------- rules 7 and 8
    def vat(self) -> None:
        for i, (ln, fig) in enumerate(zip(self.inp.lines, self.figs)):
            try:
                row = self.found(self.lookup("vat", ln, "standard"), "vat", ln)
                if row.ad_valorem is None:
                    raise _Missing(self.no_rate(row))
            except _Missing as exc:
                fig.put("vat", None)
                self.miss(ln.no, "vat", str(exc))
                continue
            self.use_row(row)
            self.vat_rows[i] = row
            fig.put("vat", _percent(fig.known_sum(self.vat_base), row.ad_valorem), self.vat_base)

    def landed(self) -> None:
        for ln, fig in zip(self.inp.lines, self.figs):
            fig.put("landed", fig.known_sum(_LANDED_PARTS), _LANDED_PARTS)
            fig.put("per_unit", _half_up(Fraction(fig.value["landed"]) / Fraction(ln.qty)), ("landed",))

    # -------------------------------------------------- rules 9 to 11
    def totals(self) -> _Figures:
        t = _Figures()
        for name in TOTAL_AMOUNTS:
            known = [fig.value[name] for fig in self.figs if fig.value[name] is not None]
            t.put(name, sum(known) if known else None, incomplete=not all(fig.ok((name,)) for fig in self.figs))
        return t

    def at_rule(self, t: _Figures) -> Tuple[Dict[str, Optional[int]], List[str]]:
        out: Dict[str, Optional[int]] = {}
        gaps: List[str] = []
        for rule, entry in incoterms._table().items():
            if entry["sea_only"] and self.inp.mode != "sea":
                continue
            parts = rule_parts(rule)
            if t.ok(parts):
                out[rule] = sum(t.value[p] for p in parts)
            else:  # a partial sum is never shown here
                out[rule] = None
                gaps.append("at_rule." + rule)
        return out, gaps

    def alt_looks(self, i: int, ln: _Line) -> List[Tuple[str, packs.Lookup]]:
        """The other regimes' duty lookups, the standard one first when the line is on a preference. Each goes through
        Pack.rate, so rule 4 binds it too; a regime with no row for the code is left out."""
        if self.rates is None:
            return []
        used = self.duty_regime[i]
        regimes = [r.regime for r in self.rates.alternatives("duty", ln.lookup_code, self.inp.on) if r.regime != used]
        if used != "standard":
            regimes.insert(0, "standard")
        looks = [(regime, self.rates.rate("duty", ln.lookup_code, self.inp.on, regime)) for regime in regimes]
        return [(regime, look) for regime, look in looks if look.status != "no_row"]

    def alternative(self, i: int, ln: _Line, fig: _Figures, regime: str, look: packs.Lookup) -> dict:
        """The line's figures under another regime's duty row; None wherever they would be partial, and all None
        when that regime's row cannot be told (the national code is needed): never a guessed rate."""
        duty = vat = landed = None
        row: Optional[packs.RateRow] = None
        try:
            row = self.found(look, "duty", ln)
            duty, _ = self.row_amount(row, ln, fig.value["customs_value"])
        except _Missing as exc:
            self.miss(ln.no, "duty (%s)" % regime, str(exc))
        if duty is not None and not fig.ok(("customs_value",)):
            duty = None
        if duty is not None:
            self.use_row(row)
            rest = [n for n in self.vat_base if n != "duty"]
            if self.vat_rows[i] is not None and fig.ok(rest):
                base = sum(fig.value[n] for n in rest) + (duty if "duty" in self.vat_base else 0)
                vat = _percent(base, self.vat_rows[i].ad_valorem)
            others = [n for n in _LANDED_PARTS if n != "duty"]
            if fig.ok(others):
                landed = sum(fig.value[n] for n in others) + duty
        return {"regime": regime, "proof_of_origin": row.proof_of_origin if row else None, "duty": duty, "vat": vat,
                "landed": landed, "source": row.source if row else None,
                "checked_on": row.checked_on.isoformat() if row and row.checked_on else None}

    def landed_alternative(self, alts: List[List[dict]]) -> Tuple[Optional[int], bool]:
        """The total with each line's first alternative, and whether it is null for want of a part."""
        if not any(alts):
            return None, False
        parts = [a[0]["landed"] if a else (fig.value["landed"] if fig.ok(("landed",)) else None)
                 for a, fig in zip(alts, self.figs)]
        if any(p is None for p in parts):
            return None, True
        return sum(parts), False

    # -------------------------------------------------- show_in and rule 13 for the rate table
    def show_in(self, t: _Figures) -> Optional[dict]:
        to = self.inp.show_in
        if to is None:
            return None
        try:
            rate = fx.rate(self.table, self.cur, to)
            text = fx.rate_text(self.table, self.cur, to)
        except fx.RateMissing as exc:
            raise LandedError([Issue("E_RATE_MISSING", "error", "show_in %s: %s" % (to, exc))])
        self.table_used = self.table_used or to != self.cur
        scale = rate * Fraction(10 ** money.exponent(to), 10 ** money.exponent(self.cur))

        def shown(minor: Optional[int]) -> Optional[int]:
            return None if minor is None else _half_up(minor * scale)
        per_unit = [_half_up(Fraction(fig.value["landed"]) / Fraction(ln.qty) * scale)
                    for ln, fig in zip(self.inp.lines, self.figs)]
        return {"currency": to, "landed": shown(t.value["landed"]), "vat": shown(t.value["vat"]),
                "per_unit": per_unit, "rate_text": text, "source": self.table.source,
                "rate_date": self.table.rate_date, "rate_type": self.table.rate_type,
                "credit": fx.credit_of(self.table)}

    def rate_table_used(self) -> None:
        if not self.table_used:
            return
        t = self.table
        item = "%s rates of %s (%s)" % (t.source.upper(), t.rate_date, t.rate_type)
        if item not in self.sources:
            self.sources[item] = {"item": item, "source": fx.credit_of(t), "checked_on": t.rate_date,
                                  "from": "rates %s" % self.inp.rates_file}
        age = fx.rate_age_issue(t, self.inp.on)
        if age is not None:
            self.issues.append(age)

    # -------------------------------------------------- the whole
    def result(self) -> dict:
        self.goods()                       # 1
        self.allocation_basis()            # 2
        self.components()
        self.customs_value()               # 3
        self.tax("duty")                   # 4
        self.tax("excise")                 # 5
        self.fees()                        # 6
        self.vat()                         # 7
        self.landed()                      # 8
        totals = self.totals()             # 11, for the totals
        at_rule, gaps = self.at_rule(totals)  # 9
        alts = [[self.alternative(i, ln, fig, regime, look) for regime, look in self.alt_looks(i, ln)]
                for i, (ln, fig) in enumerate(zip(self.inp.lines, self.figs))]  # 10
        landed_alt, alt_gap = self.landed_alternative(alts)
        show_in = self.show_in(totals)
        self.rate_table_used()             # 12 and 13 run as each item is used; this adds the rate table

        lines = []
        for i, (ln, fig) in enumerate(zip(self.inp.lines, self.figs)):
            out = dict(ln.echo, lookup_code=ln.lookup_code)
            for name in LINE_AMOUNTS:
                out[name] = fig.value[name]
                if name == "duty":
                    out["duty_basis"] = self.duty_basis[i]
            out["alternatives"] = alts[i]
            out["incomplete"] = fig.incomplete(LINE_AMOUNTS)
            lines.append(out)
        total_out: dict = {name: totals.value[name] for name in TOTAL_AMOUNTS}
        total_out["incomplete"] = totals.incomplete(TOTAL_AMOUNTS) + gaps + (["landed_alternative"] if alt_gap else [])
        complete = not self.missing and not total_out["incomplete"] and not any(x["incomplete"] for x in lines)
        return {"ok": True, "doc_id": self.inp.doc_id, "currency": self.cur, "complete": complete, "lines": lines,
                "totals": total_out, "at_rule": at_rule, "landed_alternative": landed_alt, "missing": self.missing,
                "sources": list(self.sources.values()), "issues": [dataclasses.asdict(i) for i in self.issues],
                "show_in": show_in}


def compute(data: dict, today: date, data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) -> dict:
    """The landed cost of ``data`` (the ``cost landed`` input). ``roots`` goes to ``load_pack``; ``rates_file`` is
    read relative to ``data_dir``. Blocking problems raise LandedError."""
    inp = _read_input(data, today)
    pack = _destination_pack(inp.destination, data_dir, roots)
    table = _rate_table(inp.rates_file, data_dir)
    return _Run(inp, pack, table, today).result()


# ------------------------------------------------------------------ volume and chargeable weight
def _measure(value, name: str) -> Fraction:
    """A size, weight or count given as a Decimal, an integer or a string (never a float), 0 or more, within the
    bounds of the landed input (Fraction of a Decimal such as 1E+999999999 never finishes)."""
    if isinstance(value, (bool, float)):
        raise ValueError("%s must be a Decimal, an integer or a string, not %r" % (name, value))
    try:
        d = Decimal(str(value))
    except ArithmeticError:
        raise ValueError("%s is not a number: %r" % (name, value)) from None
    if not d.is_finite() or d < 0:
        raise ValueError("%s must be a finite number, 0 or more, got %r" % (name, value))
    return Fraction(_bounded(d, name))


def cbm(length_cm, width_cm, height_cm, boxes) -> Decimal:
    """Volume in m³ of ``boxes`` boxes of the given outer size in cm, to 3 decimals half-up."""
    if isinstance(boxes, bool) or not isinstance(boxes, int) or not 0 <= boxes < _MAX_COUNT:
        raise ValueError("boxes must be a whole number from 0 to below 1E+16, got %r" % (boxes,))
    exact = _measure(length_cm, "length") * _measure(width_cm, "width") * _measure(height_cm, "height") * boxes
    return Decimal(_half_up(exact / 1000)).scaleb(-3)  # cm³ / 1 000 000 = m³; times 1000 for 3 decimals


def _chargeable() -> dict:
    return io_utf8.read_json(_DATA / "chargeable.json")


def chargeable_note() -> str:
    return _chargeable()["note"]


def chargeable_factor(mode: str) -> int:
    factors = _chargeable()["kg_per_m3"]
    if not isinstance(mode, str) or mode not in factors:
        raise ValueError("mode must be one of %s for a chargeable weight, got %r" % (", ".join(factors), mode))
    return factors[mode]


def chargeable_kg(gross_kg, volume_m3, mode: str) -> Decimal:
    """max(gross, volume × the mode's kg per m³), to 2 decimals half-up (data/chargeable.json)."""
    factor = chargeable_factor(mode)
    exact = max(_measure(gross_kg, "gross_kg"), _measure(volume_m3, "volume_m3") * factor)
    return Decimal(_half_up(exact * 100)).scaleb(-2)
