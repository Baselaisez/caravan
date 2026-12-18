"""Country packs: the format (see packs/FORMAT.md), loading, validation and rate lookup.

One parser serves both ``validate_pack`` (which reports every problem it finds) and ``load_pack`` (which refuses a
pack with any problem). Decimals in JSON are strings; a JSON number is refused. Codes are strings, always."""
from __future__ import annotations

import codecs
import csv
import json
import re
import string
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import numread
from .issues import Issue

PLUGIN_PACKS = Path(__file__).resolve().parents[2] / "packs"

RATES_HEADER = ["tax", "code", "regime", "valid_from", "valid_to", "ad_valorem_percent", "min_per_kg",
                "min_currency", "proof_of_origin", "source", "checked_on", "note"]
TAXES = ("duty", "excise", "vat")
ROLES = ("origin", "destination")
FX_SOURCES = ("tcmb", "cbu", "ecb", "file")
VAT_BASE = ("customs_value", "duty", "excise")
KINDS = ("percent", "fixed", "banded")
STATUS = ("to_confirm",)  # the only status an entry may carry; no status means a sourced, checked value
TO_CONFIRM_MARK = "[TO CONFIRM]"
COUNTED_FROM = ("export_date", "invoice_date", "customs_exit")
SCHEME_KINDS = ("inward_processing", "support")
# the keys a texts.json entry may hold, by entry name, besides source, checked_on and status
TEXT_ENTRY_KEYS = {
    "national_lists": ("lists",), "invoice_notes": ("notes",), "export_declaration_note": ("text",),
    "export_proceeds_deadline": ("value", "counted_from", "text", "also_source"),
    "vat_refund": ("checklist", "period", "ceiling_percent", "conversion", "also_source"),
    "incentives": ("schemes", "also_source"),
    "export_control": ("authority", "links", "text", "also_source")}
_COMMON_ENTRY_KEYS = ("source", "checked_on", "status")
# the rule atoms of an agreement rule file (agreements/<id>.json), and the prices a percent may be taken of
RULE_ATOMS = ("cc", "cth", "ctsh", "max_nom_percent", "min_rvc_percent", "wholly_obtained", "manual")
_RULE_FLAGS = ("cc", "cth", "ctsh", "wholly_obtained", "manual")
_RULE_PERCENTS = ("max_nom_percent", "min_rvc_percent")
RULE_BASES = ("exw", "fob")
RULE_FILE_KEYS = ("parties", "proof", "cumulation", "tolerance", "rules", "source", "checked_on", "status")
_RULE_ROW_KEYS = ("hs", "rule", "source", "checked_on", "status")

REQ_HEADER = ["code", "kind", "requirement", "language", "source", "checked_on", "status", "note"]
REQ_KINDS = ("certification", "label_language", "marking", "other")
_REQ_CODE = re.compile(r"^[0-9]{2,12}$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_AGREEMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_RATE_CODE = re.compile(r"^(\*|[0-9]{2}|[0-9]{4}|[0-9]{6}|[0-9]{8}|[0-9]{10}|[0-9]{12})$")


# the display texts a pack's national list may give in place of Caravan's generic ones, with the values each may use
NATIONAL_TEXT_LANGS = ("en", "tr", "ru")
NATIONAL_TEXT_FIELDS = {
    "national_none": ("list", "date"), "national_note": ("list", "note"),
    "national_hit_unresolved": ("list", "ref"), "national_hit_resolved": ("list", "ref", "resolution"),
    "msg_national_missing": (), "msg_national_old": ("list", "day", "days", "today"),
    "resolution_unmatched": ("list", "ref"), "possible_warning": ("list",), "r_buyer_national_date": ("date",)}


class PackError(ValueError):
    """A pack that does not pass validation cannot be loaded."""


class PackExists(PackError):
    """``new_pack`` found a pack with that country code in a root already."""


@dataclass
class RateRow:
    tax: str
    code: str
    regime: str
    valid_from: date
    valid_to: Optional[date]
    ad_valorem: Optional[Decimal]
    min_per_kg: Optional[Decimal]
    min_currency: Optional[str]
    proof_of_origin: Optional[str]
    source: Optional[str]
    checked_on: Optional[date]
    note: str
    line: int = field(default=0, compare=False)  # line in rates.csv
    status: Optional[str] = None  # "to_confirm", or None for a sourced value


@dataclass
class Band:
    lower: Decimal
    upper: Optional[Decimal]
    amount: Decimal
    from_included: bool = False  # the source puts a value of exactly ``lower`` in this band ("X and more")


@dataclass
class Fee:
    name: str
    kind: Optional[str]  # None only for a to_confirm fee with no body
    percent: Optional[Decimal]
    amount: Optional[Decimal]
    currency: Optional[str]
    min: Optional[Decimal]
    max: Optional[Decimal]
    source: Optional[str]
    checked_on: Optional[date]
    basis: Optional[str] = None
    band_currency: Optional[str] = None
    bands: List[Band] = field(default_factory=list)
    unit: Optional[str] = None
    status: Optional[str] = None

    def band_for(self, value: Decimal) -> Tuple[Band, bool]:
        """The band with lower < value <= upper (the first band also takes 0), except that a band marked
        ``from_included`` takes its own lower edge. The flag is True when ``value`` sits on a band edge other than
        0 that no band settles, where the official table may be read either way."""
        if value < 0:
            raise ValueError("a customs value cannot be negative: %s" % value)
        for i, band in enumerate(self.bands):
            if (value == 0 and i == 0) or (band.from_included and value == band.lower):
                return band, False
            nxt = self.bands[i + 1] if i + 1 < len(self.bands) else None
            if nxt is not None and nxt.from_included and value == band.upper:
                continue  # the next band takes this edge
            if value > band.lower and (band.upper is None or value <= band.upper):
                return band, band.upper is not None and value == band.upper
        raise ValueError("fee %r has no band for %s" % (self.name, value))


@dataclass
class BaseAmount:
    amount: Optional[Decimal]  # None only for a to_confirm entry with no body
    currency: Optional[str]
    valid_from: Optional[date]
    source: Optional[str]
    checked_on: Optional[date]
    status: Optional[str] = None


@dataclass
class Lookup:
    status: str  # "found" | "no_row" | "national_code_needed"
    row: Optional[RateRow] = None
    candidates: List[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class Agreement:
    """A trade agreement the country names, such as a customs union or a preferential trade agreement."""
    id: str  # compared case-insensitively between an origin and a destination pack
    name: Dict[str, str]  # language code to text
    source: Optional[str]
    checked_on: Optional[date]
    status: Optional[str] = None


@dataclass
class OriginProof:
    """A preferential proof (EUR.1 and the like) that applies under one agreement."""
    agreement: str  # an ``Agreement.id`` of the same pack
    text: Dict[str, str]


@dataclass
class OriginDocument:
    """A certificate of origin an origin pack describes: who issues it and how to apply."""
    name: Dict[str, str]
    issuer: Dict[str, str]
    how_to_apply: Dict[str, str]
    proofs: List[OriginProof]
    source: Optional[str]
    checked_on: Optional[date]
    status: Optional[str] = None


@dataclass
class ProceedsRule:
    """The export-proceeds deadline: ``days`` counted from ``counted_from`` (one of COUNTED_FROM)."""
    days: int
    counted_from: str
    text: Dict[str, str]
    to_confirm: bool = False


@dataclass
class VatRefundRule:
    checklist: List[Tuple[str, Dict[str, str]]]
    period: str
    ceiling_percent: Optional[Decimal]
    conversion_text: Dict[str, str]
    to_confirm: bool = False


@dataclass
class Scheme:
    key: str
    name: Dict[str, str]
    kind: str  # one of SCHEME_KINDS
    text: Dict[str, str]
    warn_days: Optional[int] = None  # read from a string in the JSON ("90"); None when the pack gives none


@dataclass
class ExportControl:
    authority: Dict[str, str]
    links: List[str]
    text: Dict[str, str]
    to_confirm: bool = False


@dataclass
class Requirement:
    """One row of ``requirements.csv``: something the destination pack records for goods under ``code`` (a prefix of the
    line's HS code). ``checked_on`` and ``source`` may be empty only on a ``to_confirm`` row (C22)."""
    code: str
    kind: str
    requirement: str
    language: Optional[str]
    source: Optional[str]
    checked_on: Optional[date]
    to_confirm: bool
    note: Optional[str]
    line: int = field(default=0, compare=False)  # line in requirements.csv


@dataclass
class Pack:
    country: str
    name: str
    roles: List[str]
    version: str
    currency: Optional[str]  # None only while pack.json marks it "currency_status": "to_confirm"
    fx_source: str
    languages: List[str]
    destination: dict
    path: Path
    fees: List[Fee] = field(default_factory=list)
    texts: dict = field(default_factory=dict)
    base_amounts: Dict[str, BaseAmount] = field(default_factory=dict)
    rows: List[RateRow] = field(default_factory=list, repr=False)
    data_dir: Optional[Path] = None
    agreements: List[Agreement] = field(default_factory=list)
    origin_documents: List[OriginDocument] = field(default_factory=list)
    number_format: Optional[str] = None  # how the country writes numbers in a product list (numread.FORMATS)
    legacy_encoding: Optional[str] = None  # the codec of the country's older CSV files (a Python codec name)
    cisg: Optional[bool] = None  # is the country a CISG contracting state; None when the pack does not say
    cisg_to_confirm: bool = False  # pack.json marks the cisg entry "status": "to_confirm"
    currency_to_confirm: bool = False  # pack.json says "currency_status": "to_confirm"
    requirements: List[Requirement] = field(default_factory=list)  # requirements.csv, in file order

    def _valid(self, tax: str, regime: str, on: date) -> List[RateRow]:
        return [r for r in self.rows if r.tax == tax and r.regime == regime and r.valid_from <= on
                and (r.valid_to is None or on <= r.valid_to)]

    @staticmethod
    def _best(rows: List[RateRow], digits: str) -> Optional[RateRow]:
        fits = [r for r in rows if r.code == "*" or digits.startswith(r.code)]
        return max(fits, key=lambda r: 0 if r.code == "*" else len(r.code)) if fits else None

    def rate(self, tax: str, code: str, on: date, regime: str = "standard") -> Lookup:
        digits = normalise_code(code)
        rows = self._valid(tax, regime, on)
        shorter = self._best(rows, digits)
        longer = sorted({r.code for r in rows if r.code != "*" and len(r.code) > len(digits)
                         and r.code.startswith(digits)})
        if longer:
            reason = "the rate depends on the national subheading: give one of %s" % ", ".join(longer)
            if shorter is not None:
                reason += "; the row for %s applies to the subheadings not listed" % shorter.code
            return Lookup("national_code_needed", shorter, longer, reason)
        if shorter is None:
            return Lookup("no_row", None, [], "no %s row for %s (%s) on %s" % (tax, digits, regime, on.isoformat()))
        return Lookup("found", shorter)

    def alternatives(self, tax: str, code: str, on: date) -> List[RateRow]:
        """The non-standard rows that match (the longest per regime), sorted by regime name."""
        digits = normalise_code(code)
        regimes = sorted({r.regime for r in self.rows if r.tax == tax and r.regime != "standard"})
        out = []
        for regime in regimes:
            best = self._best(self._valid(tax, regime, on), digits)
            if best is not None:
                out.append(best)
        return out

    def codes(self) -> Dict[str, str]:
        """The national code list: the pack folder's codes.csv, else <data>/packs/<cc>/codes.csv."""
        places = [self.path / "codes.csv"]
        if self.data_dir is not None:
            places.append(Path(self.data_dir) / "packs" / self.country.lower() / "codes.csv")
        for place in places:
            if place.is_file():
                with open(place, encoding="utf-8-sig", newline="") as f:
                    return {r["code"]: r["description"] for r in csv.DictReader(f) if r.get("code")}
        return {}


def normalise_code(code: str) -> str:
    """Digits only: dots and spaces go; anything else that is not a digit is refused."""
    digits = re.sub(r"[.\s]", "", str(code))
    if not re.fullmatch(r"[0-9]+", digits):
        raise ValueError("%r is not a tariff code (digits, dots and spaces only)" % (code,))
    return digits


def is_to_confirm(entry) -> bool:
    """True for a dict with ``"status": "to_confirm"``, or a RateRow, Fee, BaseAmount (and the like) with that status."""
    status = entry.get("status") if isinstance(entry, dict) else getattr(entry, "status", None)
    return status == "to_confirm"


def confirm_issue(pack: "Pack", where: str) -> Issue:
    """``W_PACK_TO_CONFIRM``: the pack marks ``where`` (a key, a row or a fee) as not yet checked against a source."""
    return Issue("W_PACK_TO_CONFIRM", "warning",
                 "%s the %s pack marks %s as to be confirmed: it has no checked source yet, so confirm it before you "
                 "rely on it" % (TO_CONFIRM_MARK, pack.country, where))


def stale(checked_on: date, today: date) -> bool:
    """True when ``checked_on`` falls before the same day 12 months earlier (Feb 29 counts as Feb 28)."""
    try:
        cutoff = today.replace(year=today.year - 1)
    except ValueError:
        cutoff = today.replace(year=today.year - 1, day=28)
    return checked_on < cutoff


# ------------------------------------------------------------------ parsing
def _date(value, name: str, today: Optional[date] = None) -> date:
    if not isinstance(value, str) or not _ISO_DATE.match(value.strip()):
        raise ValueError("%s must be a date as YYYY-MM-DD, got %r" % (name, value))
    try:
        d = date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("%s is not a real date: %r" % (name, value)) from None
    if name.endswith("checked_on") and today is not None and d > today:
        raise ValueError("%s %s is after today (%s)" % (name, value, today.isoformat()))
    return d


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("%s is required (a non-empty text)" % name)
    return value.strip()


def _dec(value, name: str, positive: bool = False) -> Decimal:
    """A decimal given as a string; a JSON number is refused."""
    if not isinstance(value, str):
        raise ValueError("%s must be a string such as \"0.2\", not %r" % (name, value))
    try:
        d = Decimal(value.strip())
    except Exception:
        raise ValueError("%s is not a number: %r" % (name, value)) from None
    if not d.is_finite():
        raise ValueError("%s is not a finite number: %r" % (name, value))
    if d < 0 or (positive and d == 0):
        raise ValueError("%s must be %s, got %s" % (name, "above 0" if positive else "0 or more", value))
    if d != 0 and not -9 <= d.adjusted() <= 15:  # keeps exact arithmetic quick: 1E-9 up to below 1E+16, or 0
        raise ValueError("%s is out of range: give 0, or a number from 1E-9 to below 1E+16, got %s" % (name, value))
    return d


def _opt_dec(value, name: str) -> Optional[Decimal]:
    return None if value is None else _dec(value, name)


def _text_map(value, name: str) -> Dict[str, str]:
    """Language code to non-empty text, as pack texts are."""
    if (not isinstance(value, dict) or not value or any(not isinstance(k, str) or not k or not isinstance(v, str)
                                                         or not v.strip() for k, v in value.items())):
        raise ValueError("%s must map language codes to non-empty texts, such as {\"en\": \"...\"}" % name)
    return dict(value)


def _currency(value, name: str) -> str:
    if not isinstance(value, str) or not _CURRENCY.match(value):
        raise ValueError("%s must be an upper-case 3-letter currency code, got %r" % (name, value))
    return value


def _guard(issues: List[Issue], where: str, fn: Callable, *args):
    """Run one check; a ValueError becomes an E_PACK_INVALID issue naming ``where``."""
    try:
        return fn(*args)
    except ValueError as exc:
        issues.append(Issue("E_PACK_INVALID", "error", "%s: %s" % (where, exc)))
        return None


def _read_json(path: Path, issues: List[Issue]):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        issues.append(Issue("E_PACK_INVALID", "error", "\"%s\" cannot be read as JSON: %s" % (path.name, exc)))
        return None


def _status(raw, where: str) -> Optional[str]:
    """The entry's status: None (absent), or one of STATUS; anything else is refused naming the allowed values."""
    if not isinstance(raw, dict) or "status" not in raw:
        return None
    if raw["status"] not in STATUS:
        raise ValueError("%s status must be one of %s, got %r" % (where, list(STATUS), raw["status"]))
    return raw["status"]


_NO_SOURCE = ("%s is required (a non-empty text): a value with no source is refused; to leave it unsourced for now "
              "write \"status\": \"to_confirm\"")


def _sourced(raw, where: str, today: Optional[date]) -> Tuple[Optional[str], Optional[date]]:
    """``(source, checked_on)``. Both are required unless the entry says ``"status": "to_confirm"``; then each may be
    null or left out, and is checked only when given."""
    if not isinstance(raw, dict):
        raise ValueError("%s must be an object with source and checked_on" % where)
    confirm = _status(raw, where) == "to_confirm"
    source, checked = raw.get("source"), raw.get("checked_on")
    if confirm and source is None:
        out_source = None
    elif not isinstance(source, str) or not source.strip():
        raise ValueError(_NO_SOURCE % (where + " source").strip())
    else:
        out_source = source.strip()
    if confirm and checked is None:
        return out_source, None
    if checked is None:
        raise ValueError(_NO_SOURCE % (where + " checked_on").strip())
    return out_source, _date(checked, (where + " checked_on").strip(), today)


def _parse_pack_json(raw: dict, folder: Path, today: Optional[date], issues: List[Issue]) -> dict:
    """Checks pack.json; returns the parts the Pack needs (anything missing is None)."""
    got: dict = {}

    def one(key, fn, *args):
        got[key] = _guard(issues, "pack.json " + key, fn, *args)

    def country():
        value = raw.get("country")
        if not isinstance(value, str) or not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("country must be an upper-case ISO 3166-1 alpha-2 code, got %r" % (value,))
        if value.lower() != folder.name:
            raise ValueError("country %s does not match the folder name %r" % (value, folder.name))
        return value

    def roles():
        value = raw.get("roles")
        if (not isinstance(value, list) or not value or any(r not in ROLES for r in value)
                or len(set(value)) != len(value)):
            raise ValueError("roles must be a non-empty list from %s, got %r" % (list(ROLES), value))
        return value

    def choice(key, options):
        def check():
            if raw.get(key) not in options:
                raise ValueError("%s must be one of %s, got %r" % (key, list(options), raw.get(key)))
            return raw[key]
        return check

    def languages():
        value = raw.get("languages")
        if not isinstance(value, list) or not value or any(not isinstance(v, str) or not v for v in value):
            raise ValueError("languages must be a non-empty list of language codes, got %r" % (value,))
        return value

    one("country", country)
    one("name", _text, raw.get("name"), "name")
    one("roles", roles)
    one("version", _text, raw.get("version"), "version")
    def currency():
        status = raw.get("currency_status")
        if status is not None and status != "to_confirm":
            raise ValueError("currency_status must be \"to_confirm\" or left out, got %r" % (status,))
        if raw.get("currency") is None and status == "to_confirm":
            return None  # the currency is not known yet and says so
        return _currency(raw.get("currency"), "currency")
    one("currency", currency)
    one("fx_source", choice("fx_source", FX_SOURCES))
    one("languages", languages)

    def number_format():
        value = raw.get("number_format")
        if value is None:
            return None
        if value not in numread.FORMATS:
            raise ValueError("number_format must be one of %s, got %r" % (list(numread.FORMATS), value))
        return value

    def legacy_encoding():
        value = raw.get("legacy_encoding")
        if value is None:
            return None
        try:
            if not isinstance(value, str):
                raise LookupError(value)
            codecs.lookup(value)
        except LookupError:
            raise ValueError("legacy_encoding must be a Python codec name, got %r" % (value,))
        return value

    one("number_format", number_format)
    one("legacy_encoding", legacy_encoding)

    def cisg():
        block = raw.get("cisg")
        if block is None:
            return None, False
        if not isinstance(block, dict):
            raise ValueError("cisg must be an object {value, source, checked_on}")
        extra = sorted(set(block) - {"value", "source", "checked_on", "status"})
        if extra:
            raise ValueError("unknown key %r; the keys are value, source, checked_on and status" % extra[0])
        _sourced(block, "cisg", today)
        status = _status(block, "cisg")
        value = block.get("value")
        if value is None and status is not None:
            return None, True  # to_confirm: the body may be left out
        if not isinstance(value, bool):
            raise ValueError("cisg value must be true or false (a JSON boolean, not text), got %r" % (value,))
        return value, status is not None
    one("cisg", cisg)

    def destination():
        dest = raw.get("destination")
        if dest is None:
            if "destination" in (got.get("roles") or []):
                raise ValueError("destination is required for the destination role")
            return {}
        if not isinstance(dest, dict):
            raise ValueError("destination must be an object")
        if _status(dest, "destination") == "to_confirm":
            _sourced(dest, "destination", today)  # a source, when given, is checked; the body is not (C4)
            return dest
        if dest.get("customs_value_basis") not in ("cif", "fob"):
            raise ValueError("destination.customs_value_basis must be \"cif\" or \"fob\", got %r"
                             % (dest.get("customs_value_basis"),))
        vb = dest.get("vat_base")
        if not isinstance(vb, list) or any(v not in VAT_BASE for v in vb) or len(set(vb)) != len(vb):
            raise ValueError("destination.vat_base must be a list from %s, got %r" % (list(VAT_BASE), vb))
        if dest.get("min_per_kg_weight") not in ("net", "gross", None):
            raise ValueError("destination.min_per_kg_weight must be \"net\", \"gross\" or null, got %r"
                             % (dest.get("min_per_kg_weight"),))
        bro = dest.get("base_rate_origins")
        if bro is not None and (not isinstance(bro, list) or not bro or len(set(map(str, bro))) != len(bro)
                                or not all(isinstance(c, str) and re.fullmatch(r"[A-Z]{2}", c) for c in bro)):
            raise ValueError("destination.base_rate_origins must be a non-empty list of distinct two-letter "
                             "upper-case country codes, got %r" % (bro,))
        return dest
    one("destination", destination)

    def codes_build():
        cb = raw.get("codes_build")
        if cb is None:
            return None
        if not isinstance(cb, dict):
            raise ValueError("codes_build must be an object")
        for key in ("sheet", "code_column", "description_column"):
            if cb.get(key) is not None and (not isinstance(cb[key], str) or not cb[key].strip()):
                raise ValueError("codes_build.%s must be a name or null, got %r" % (key, cb[key]))
        _sourced(cb, "codes_build", today)
        return cb
    one("codes_build", codes_build)

    def base_amounts():
        out = {}
        block = raw.get("base_amounts")
        if block is None:
            return out
        if not isinstance(block, dict):
            raise ValueError("base_amounts must be an object")
        for key, entry in block.items():
            where = "base_amounts %s" % key
            try:
                if not isinstance(entry, dict):
                    raise ValueError("must be an object")
                source, checked = _sourced(entry, "source", today)
                status = _status(entry, "status")
                if status is not None and entry.get("amount") is None:  # to_confirm: the body may be left out
                    out[key] = BaseAmount(None, None, None, source, checked, status)
                    continue
                out[key] = BaseAmount(_dec(entry.get("amount"), "amount", positive=True),
                                      _currency(entry.get("currency"), "currency"),
                                      _date(entry.get("valid_from"), "valid_from"), source, checked, status)
            except ValueError as exc:
                issues.append(Issue("E_PACK_INVALID", "error", "pack.json %s: %s" % (where, exc)))
        return out
    got["base_amounts"] = base_amounts()

    def agreements():
        block = raw.get("agreements")
        if block is None:
            return []
        if not isinstance(block, list):
            raise ValueError("agreements must be a list of {id, name, source, checked_on}")
        out, seen = [], set()
        for i, entry in enumerate(block):
            where = "agreements[%d]" % i
            if not isinstance(entry, dict):
                raise ValueError("%s must be an object" % where)
            ident = entry.get("id")
            if not isinstance(ident, str) or not _AGREEMENT_ID.match(ident):
                raise ValueError("%s id must be a short code of letters, digits, . _ - (not %r)" % (where, ident))
            if ident.upper() in seen:
                raise ValueError("%s id %s repeats" % (where, ident))
            seen.add(ident.upper())
            source, checked = _sourced(entry, where, today)
            status = _status(entry, where)
            name = {} if status is not None and "name" not in entry else _text_map(entry.get("name"), where + " name")
            out.append(Agreement(ident, name, source, checked, status))
        return out
    one("agreements", agreements)

    def origin_documents():
        block = raw.get("origin_documents")
        if block is None:
            return []
        if "origin" not in (got.get("roles") or []):
            raise ValueError("origin_documents belongs to an origin pack (roles must include \"origin\")")
        if not isinstance(block, list):
            raise ValueError("origin_documents must be a list of {name, issuer, how_to_apply, source, checked_on}")
        known = {a.id.upper() for a in (got.get("agreements") or [])}
        out = []
        for i, entry in enumerate(block):
            where = "origin_documents[%d]" % i
            if not isinstance(entry, dict):
                raise ValueError("%s must be an object" % where)
            source, checked = _sourced(entry, where, today)
            status = _status(entry, where)
            if status is not None and not any(k in entry for k in ("name", "issuer", "how_to_apply")):
                out.append(OriginDocument({}, {}, {}, [], source, checked, status))  # to_confirm: no body (C4)
                continue
            proofs = []
            listed = entry.get("preferential_proofs", [])
            if not isinstance(listed, list):
                raise ValueError("%s preferential_proofs must be a list of {agreement, text}" % where)
            for j, proof in enumerate(listed):
                pwhere = "%s preferential_proofs[%d]" % (where, j)
                if not isinstance(proof, dict):
                    raise ValueError("%s must be an object" % pwhere)
                agreement = proof.get("agreement")
                if not isinstance(agreement, str) or agreement.upper() not in known:
                    raise ValueError("%s agreement %r is not one of this pack's agreements" % (pwhere, agreement))
                proofs.append(OriginProof(agreement, _text_map(proof.get("text"), pwhere + " text")))
            out.append(OriginDocument(_text_map(entry.get("name"), where + " name"),
                                      _text_map(entry.get("issuer"), where + " issuer"),
                                      _text_map(entry.get("how_to_apply"), where + " how_to_apply"), proofs, source,
                                      checked, status))
        return out
    one("origin_documents", origin_documents)
    return got


def _parse_files(raw: dict, folder: Path, today: Optional[date], issues: List[Issue]) -> None:
    listed = raw.get("files")
    if not isinstance(listed, dict):
        issues.append(Issue("E_PACK_INVALID", "error", "pack.json files must be an object naming every file"))
        return
    on_disk = sorted(n for n in (p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
                     if n != "pack.json")
    # codes.csv is exempt from "listed and present": `pack build-codes` writes it into <data>/packs/<cc>/, which
    # may be the pack's own folder. When present it is still checked.
    for name in on_disk:
        if name not in listed and name != "codes.csv":
            issues.append(Issue("E_PACK_INVALID", "error", "pack.json files does not list %s" % name))
    for name, entry in listed.items():
        if name not in on_disk and name != "codes.csv":
            issues.append(Issue("E_PACK_INVALID", "error", "pack.json files lists \"%s\", which is not in the folder" % name))
        _guard(issues, "pack.json files %s" % name, _sourced, entry, "entry", today)


def _parse_rates(path: Path, today: Optional[date], issues: List[Issue]) -> List[RateRow]:
    rows: List[RateRow] = []
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            if header not in (RATES_HEADER, RATES_HEADER + ["status"]):
                issues.append(Issue("E_PACK_INVALID", "error", "rates.csv line 1: the header must be exactly %s, "
                                    "optionally followed by the column status" % ",".join(RATES_HEADER), 1))
                return rows
            for cells in reader:
                line = reader.line_num
                if not any(c.strip() for c in cells):
                    continue
                try:
                    rows.append(_rate_row(cells, line, today, header))
                except ValueError as exc:
                    issues.append(Issue("E_PACK_INVALID", "error", "rates.csv line %d: %s" % (line, exc), line))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        issues.append(Issue("E_PACK_INVALID", "error", "rates.csv cannot be read: %s" % exc))
        return rows
    groups: Dict[tuple, List[RateRow]] = {}
    for r in rows:
        groups.setdefault((r.tax, r.code, r.regime), []).append(r)
    for (tax, code, regime), group in groups.items():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a.valid_from <= (b.valid_to or date.max) and b.valid_from <= (a.valid_to or date.max):
                    issues.append(Issue("E_PACK_INVALID", "error",
                                        "rates.csv lines %d and %d: %s %s %s overlap in time"
                                        % (a.line, b.line, tax, code, regime), b.line))
    return rows


def _rate_row(cells: List[str], line: int, today: Optional[date], header: Optional[List[str]] = None) -> RateRow:
    header = header or RATES_HEADER
    if len(cells) != len(header):
        raise ValueError("expected %d columns, got %d" % (len(header), len(cells)))
    c = dict(zip(header, (x.strip() for x in cells)))
    status = None
    if c.get("status"):
        status = _status({"status": c["status"]}, "status")
    if c["tax"] not in TAXES:
        raise ValueError("tax must be one of %s, got %r" % (list(TAXES), c["tax"]))
    if not _RATE_CODE.match(c["code"]):
        raise ValueError("code must be * or 2, 4, 6, 8, 10 or 12 digits, got %r" % c["code"])
    if not c["regime"]:
        raise ValueError("regime is required (standard or an agreement name)")
    if c["regime"] != "standard" and not c["proof_of_origin"]:
        raise ValueError("proof_of_origin is required when the regime is %r" % c["regime"])
    valid_from = _date(c["valid_from"], "valid_from")
    valid_to = _date(c["valid_to"], "valid_to") if c["valid_to"] else None
    if valid_to is not None and valid_to < valid_from:
        raise ValueError("valid_to %s is before valid_from %s" % (c["valid_to"], c["valid_from"]))
    ad_valorem = _dec(c["ad_valorem_percent"], "ad_valorem_percent") if c["ad_valorem_percent"] else None
    min_per_kg = _dec(c["min_per_kg"], "min_per_kg") if c["min_per_kg"] else None
    if min_per_kg is not None:
        _currency(c["min_currency"], "min_currency (required with min_per_kg)")
    elif c["min_currency"]:
        raise ValueError("min_currency is given without min_per_kg")
    source, checked_on = _sourced({"source": c["source"] or None, "checked_on": c["checked_on"] or None,
                                   "status": status} if status else
                                  {"source": c["source"], "checked_on": c["checked_on"]}, "", today)
    return RateRow(c["tax"], c["code"], c["regime"], valid_from, valid_to, ad_valorem, min_per_kg,
                   c["min_currency"] or None, c["proof_of_origin"] or None, source, checked_on, c["note"], line,
                   status)


def _parse_requirements(path: Path, today: Optional[date], issues: List[Issue]) -> List[Requirement]:
    rows: List[Requirement] = []
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            if header != REQ_HEADER:
                issues.append(Issue("E_PACK_INVALID", "error", "requirements.csv line 1: the header must be exactly %s"
                                    % ",".join(REQ_HEADER), 1))
                return rows
            for cells in reader:
                line = reader.line_num
                if not any(c.strip() for c in cells):
                    continue
                try:
                    rows.append(_requirement_row(cells, line, today))
                except ValueError as exc:
                    issues.append(Issue("E_PACK_INVALID", "error", "requirements.csv line %d: %s" % (line, exc), line))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        issues.append(Issue("E_PACK_INVALID", "error", "requirements.csv cannot be read: %s" % exc))
    return rows


def _requirement_row(cells: List[str], line: int, today: Optional[date]) -> Requirement:
    if len(cells) != len(REQ_HEADER):
        raise ValueError("expected %d columns, got %d" % (len(REQ_HEADER), len(cells)))
    c = dict(zip(REQ_HEADER, (x.strip() for x in cells)))
    if not _REQ_CODE.match(c["code"]):
        raise ValueError("code must be 2 to 12 digits (an HS prefix), got %r" % c["code"])
    if c["kind"] not in REQ_KINDS:
        raise ValueError("kind must be one of %s, got %r" % (list(REQ_KINDS), c["kind"]))
    if not c["requirement"]:
        raise ValueError("requirement is required (what the pack records)")
    status = _status({"status": c["status"]}, "status") if c["status"] else None
    source, checked_on = _sourced({"source": c["source"] or None, "checked_on": c["checked_on"] or None,
                                   **({"status": status} if status else {})}, "", today)
    return Requirement(c["code"], c["kind"], c["requirement"], c["language"] or None, source, checked_on,
                       status == "to_confirm", c["note"] or None, line)


def requirements(pack: Pack) -> List[Requirement]:
    """Every row of the pack's ``requirements.csv``, in file order (empty when the pack has none)."""
    return list(pack.requirements)


def _parse_fee(raw, bases: Dict[str, BaseAmount], today: Optional[date]) -> Fee:
    if not isinstance(raw, dict):
        raise ValueError("a fee must be an object")
    kind = raw.get("kind")
    status = _status(raw, "fee")
    source, checked_on = _sourced(raw, "fee", today)
    if status is not None and kind is None:  # to_confirm with no body (C4)
        return Fee(raw["name"], None, None, None, None, None, None, source, checked_on, status=status)
    if kind not in KINDS:
        raise ValueError("kind must be one of %s, got %r" % (list(KINDS), kind))

    def absent(*keys):
        for key in keys:
            if raw.get(key) not in (None, []):
                raise ValueError("%s must be null for a %s fee" % (key, kind))

    name = raw["name"]
    percent = amount = lo = hi = currency = None
    if raw.get("currency") is not None:
        currency = _currency(raw["currency"], "currency")
    lo, hi = _opt_dec(raw.get("min"), "min"), _opt_dec(raw.get("max"), "max")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("min %s is above max %s" % (lo, hi))
    bands: List[Band] = []
    unit = None
    if kind == "percent":
        percent = _dec(raw.get("percent"), "percent")
        absent("amount", "basis", "band_currency", "bands", "unit")
        if (lo is not None or hi is not None) and currency is None:
            raise ValueError("currency is required with min or max")
    elif kind == "fixed":
        amount = _dec(raw.get("amount"), "amount")
        if currency is None:
            raise ValueError("currency is required for a fixed fee")
        absent("percent", "min", "max", "basis", "band_currency", "bands", "unit")
    else:
        absent("percent", "amount", "min", "max")
        if raw.get("basis") != "customs_value":
            raise ValueError("basis must be \"customs_value\", got %r" % (raw.get("basis"),))
        _currency(raw.get("band_currency"), "band_currency")
        if (currency is None) == (raw.get("unit") is None):
            raise ValueError("exactly one of currency and unit must be given")
        unit = raw.get("unit")
        if unit is not None and (not isinstance(unit, str) or unit not in bases):
            raise ValueError("unit %r is not a key of base_amounts in pack.json" % (unit,))
        bands = _parse_bands(raw.get("bands"))
    return Fee(name, kind, percent, amount, currency, lo, hi, source, checked_on, raw.get("basis"),
               raw.get("band_currency"), bands, unit, status)


def _parse_bands(raw) -> List[Band]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("bands must be a non-empty list")
    bands: List[Band] = []
    for i, b in enumerate(raw):
        if not isinstance(b, dict):
            raise ValueError("band %d must be an object" % (i + 1))
        lower = _dec(b.get("from"), "band %d from" % (i + 1))
        upper = None if b.get("to") is None else _dec(b["to"], "band %d to" % (i + 1))
        amount = _dec(b.get("amount"), "band %d amount" % (i + 1), positive=True)
        if i == 0 and lower != 0:
            raise ValueError("the first band must start at \"0\"")
        if i > 0 and lower != bands[-1].upper:
            raise ValueError("band %d starts at %s but the band before ends at %s" % (i + 1, lower, bands[-1].upper))
        if upper is None and i != len(raw) - 1:
            raise ValueError("only the last band may have \"to\": null")
        if upper is not None and upper <= lower:
            raise ValueError("band %d: to (%s) must be above from (%s)" % (i + 1, upper, lower))
        included = b.get("from_included", False)
        if not isinstance(included, bool):
            raise ValueError("band %d from_included must be true or false, got %r" % (i + 1, included))
        if included and i == 0:
            raise ValueError("band 1 cannot have from_included: the first band already takes 0")
        bands.append(Band(lower, upper, amount, included))
    return bands


def _parse_fees(path: Path, bases: Dict[str, BaseAmount], today: Optional[date], issues: List[Issue]) -> List[Fee]:
    raw = _read_json(path, issues)
    if raw is None:
        return []
    items = raw.get("fees") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        issues.append(Issue("E_PACK_INVALID", "error", "fees.json must be {\"fees\": [...]}"))
        return []
    fees = []
    for i, item in enumerate(items):
        name = item.get("name") if isinstance(item, dict) else None
        label = "fees.json fee %s" % (repr(name) if isinstance(name, str) and name else "#%d" % (i + 1))
        if not isinstance(name, str) or not name.strip():
            issues.append(Issue("E_PACK_INVALID", "error", "%s: name is required" % label))
            continue
        fee = _guard(issues, label, _parse_fee, item, bases, today)
        if fee is not None:
            fees.append(fee)
    return fees


def _parse_texts(path: Path, today: Optional[date], issues: List[Issue]) -> dict:
    raw = _read_json(path, issues)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        issues.append(Issue("E_PACK_INVALID", "error", "texts.json must be an object of entries"))
        return {}

    def entry_check(entry):
        _sourced(entry, "entry", today)
        if _status(entry, "entry") == "to_confirm":
            return  # the body is checked only when status is absent (C4)
        if "text" not in entry and "value" not in entry:
            raise ValueError("needs text or value")
        if "text" in entry:
            t = entry["text"]
            if not isinstance(t, dict) or not t or any(not isinstance(k, str) or not isinstance(v, str) or not v
                                                       for k, v in t.items()):
                raise ValueError("text must map language codes to non-empty strings")
        if "value" in entry and not isinstance(entry["value"], str):
            raise ValueError("value must be a string, got %r" % (entry["value"],))
        if "unit" in entry and ("value" not in entry or not isinstance(entry["unit"], str)):
            raise ValueError("unit goes only with a value, as a string")
        if "also_source" in entry and (not isinstance(entry["also_source"], str) or not entry["also_source"].strip()):
            raise ValueError("also_source must be a non-empty text, got %r" % (entry["also_source"],))

    def national_lists_check(entry):
        _sourced(entry, "entry", today)
        extra = sorted(set(entry) - {"lists", "source", "checked_on"})
        if extra:
            raise ValueError("unknown key %r; the keys are lists, source and checked_on" % extra[0])
        lists = entry.get("lists")
        if not isinstance(lists, list) or not lists:
            raise ValueError("lists must be a non-empty list of {key, name, links, text}")
        seen = set()
        for n, item in enumerate(lists, 1):
            where = "list %d" % n
            if not isinstance(item, dict):
                raise ValueError("%s must be an object" % where)
            extra = sorted(set(item) - {"key", "name", "links", "text", "to_confirm", "texts"})
            if extra:
                raise ValueError("%s: unknown key %r; the keys are key, name, links, text, texts and to_confirm"
                                 % (where, extra[0]))
            key = item.get("key")
            if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key):
                raise ValueError("%s: key must be lower-case letters, digits, - or _, got %r" % (where, key))
            if key in seen:
                raise ValueError("%s: the key %r is used twice" % (where, key))
            seen.add(key)
            for field_ in ("name", "text"):
                v = item.get(field_)
                if not isinstance(v, dict) or not v or any(not isinstance(k, str) or not isinstance(t, str) or not t.strip()
                                                           for k, t in v.items()):
                    raise ValueError("%s: %s must map language codes to non-empty strings" % (where, field_))
            links = item.get("links", [])
            if not isinstance(links, list) or any(not isinstance(u, str) or not re.fullmatch(r"https?://\S+", u)
                                                  for u in links):
                raise ValueError("%s: links must be a list of web addresses (http or https)" % where)
            if "to_confirm" in item and not isinstance(item["to_confirm"], bool):
                raise ValueError("%s: to_confirm must be true or false, got %r" % (where, item["to_confirm"]))
            texts = item.get("texts", {})
            if not isinstance(texts, dict):
                raise ValueError("%s: texts must be an object of display texts" % where)
            for tkey, by_lang in texts.items():
                if tkey not in NATIONAL_TEXT_FIELDS:
                    raise ValueError("%s: unknown display text %r; the texts are %s"
                                     % (where, tkey, ", ".join(sorted(NATIONAL_TEXT_FIELDS))))
                if (not isinstance(by_lang, dict) or set(by_lang) != set(NATIONAL_TEXT_LANGS)
                        or any(not isinstance(v, str) or not v.strip() for v in by_lang.values())):
                    raise ValueError("%s: display text %r needs a non-empty text for each of %s"
                                     % (where, tkey, ", ".join(NATIONAL_TEXT_LANGS)))
                for lang_, text_ in by_lang.items():
                    try:
                        used = {f for _, f, _, _ in string.Formatter().parse(text_) if f is not None}
                    except ValueError as exc:
                        raise ValueError("%s: display text %r (%s): %s" % (where, tkey, lang_, exc)) from None
                    if not used <= set(NATIONAL_TEXT_FIELDS[tkey]):
                        raise ValueError("%s: display text %r (%s) uses {%s}; it may use only %s"
                                         % (where, tkey, lang_, sorted(used - set(NATIONAL_TEXT_FIELDS[tkey]))[0],
                                            ", ".join("{%s}" % f for f in NATIONAL_TEXT_FIELDS[tkey]) or "no value"))

    def lang_text(value, where):
        if (not isinstance(value, dict) or not value or any(not isinstance(k, str) or not k.strip() or
                                                            not isinstance(v, str) or not v.strip()
                                                            for k, v in value.items())):
            raise ValueError("%s must map language codes to non-empty strings" % where)

    def invoice_notes_check(entry):
        _sourced(entry, "entry", today)
        extra = sorted(set(entry) - {"notes", "source", "checked_on"})
        if extra:
            raise ValueError("unknown key %r; the keys are notes, source and checked_on" % extra[0])
        notes = entry.get("notes")
        if not isinstance(notes, list) or not notes:
            raise ValueError("notes must be a non-empty list of {key, text, code}")
        seen = set()
        for n, item in enumerate(notes, 1):
            where = "note %d" % n
            if not isinstance(item, dict):
                raise ValueError("%s must be an object" % where)
            extra = sorted(set(item) - {"key", "text", "code"})
            if extra:
                raise ValueError("%s: unknown key %r; the keys are key, text and code" % (where, extra[0]))
            key = item.get("key")
            if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key):
                raise ValueError("%s: key must be lower-case letters, digits, - or _, got %r" % (where, key))
            if key in seen:
                raise ValueError("%s: the key %r is used twice" % (where, key))
            seen.add(key)
            lang_text(item.get("text"), "%s: text" % where)
            if "code" in item and (not isinstance(item["code"], str) or not item["code"].strip()):
                raise ValueError("%s: code must be a non-empty text, got %r" % (where, item["code"]))

    def declaration_note_check(entry):
        _sourced(entry, "entry", today)
        extra = sorted(set(entry) - {"text", "source", "checked_on"})
        if extra:
            raise ValueError("unknown key %r; the keys are text, source and checked_on" % extra[0])
        lang_text(entry.get("text"), "text")

    def only_keys(entry, key):
        if not isinstance(entry, dict):
            raise ValueError("must be an object")
        allowed = TEXT_ENTRY_KEYS[key] + _COMMON_ENTRY_KEYS
        extra = sorted(set(entry) - set(allowed))
        if extra:
            raise ValueError("unknown key %r; the keys are %s" % (extra[0], ", ".join(allowed)))

    def one_of(value, options, name):
        if value not in options:
            raise ValueError("%s must be one of %s, got %r" % (name, list(options), value))

    def opt_also_source(entry):
        if "also_source" in entry and (not isinstance(entry["also_source"], str) or not entry["also_source"].strip()):
            raise ValueError("also_source must be a non-empty text, got %r" % (entry["also_source"],))

    def whole_days(value, name):
        if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,4}", value.strip()):
            raise ValueError("%s must be a whole number of days written as text, such as \"180\", got %r" % (name, value))

    def proceeds_check(entry):
        only_keys(entry, "export_proceeds_deadline")
        _sourced(entry, "entry", today)
        whole_days(entry.get("value"), "value")
        one_of(entry.get("counted_from"), COUNTED_FROM, "counted_from")
        lang_text(entry.get("text"), "text")
        opt_also_source(entry)

    def vat_refund_check(entry):
        only_keys(entry, "vat_refund")
        _sourced(entry, "entry", today)
        items = entry.get("checklist")
        if not isinstance(items, list) or not items:
            raise ValueError("checklist must be a non-empty list of {key, text}")
        seen = set()
        for n, item in enumerate(items, 1):
            where = "checklist item %d" % n
            if not isinstance(item, dict):
                raise ValueError("%s must be an object" % where)
            extra = sorted(set(item) - {"key", "text"})
            if extra:
                raise ValueError("%s: unknown key %r; the keys are key and text" % (where, extra[0]))
            k = item.get("key")
            if not isinstance(k, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", k):
                raise ValueError("%s: key must be lower-case letters, digits, - or _, got %r" % (where, k))
            if k in seen:
                raise ValueError("%s: the key %r is used twice" % (where, k))
            seen.add(k)
            lang_text(item.get("text"), "%s: text" % where)
        if not isinstance(entry.get("period"), str) or not entry["period"].strip():
            raise ValueError("period must be a non-empty text")
        if entry.get("ceiling_percent") is not None:
            _dec(entry["ceiling_percent"], "ceiling_percent")
        lang_text(entry.get("conversion"), "conversion")
        opt_also_source(entry)

    def incentives_check(entry):
        only_keys(entry, "incentives")
        _sourced(entry, "entry", today)
        schemes = entry.get("schemes")
        if not isinstance(schemes, list) or not schemes:
            raise ValueError("schemes must be a non-empty list of {key, name, kind, text, warn_days}")
        seen = set()
        for n, item in enumerate(schemes, 1):
            where = "scheme %d" % n
            if not isinstance(item, dict):
                raise ValueError("%s must be an object" % where)
            extra = sorted(set(item) - {"key", "name", "kind", "text", "warn_days"})
            if extra:
                raise ValueError("%s: unknown key %r; the keys are key, name, kind, text and warn_days" % (where, extra[0]))
            k = item.get("key")
            if not isinstance(k, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", k):
                raise ValueError("%s: key must be lower-case letters, digits, - or _, got %r" % (where, k))
            if k in seen:
                raise ValueError("%s: the key %r is used twice" % (where, k))
            seen.add(k)
            one_of(item.get("kind"), SCHEME_KINDS, "%s: kind" % where)
            lang_text(item.get("name"), "%s: name" % where)
            lang_text(item.get("text"), "%s: text" % where)
            if item.get("warn_days") is not None:
                whole_days(item["warn_days"], "%s: warn_days" % where)
        opt_also_source(entry)

    def export_control_check(entry):
        only_keys(entry, "export_control")
        _sourced(entry, "entry", today)
        lang_text(entry.get("authority"), "authority")
        links = entry.get("links")
        if not isinstance(links, list) or any(not isinstance(u, str) or not re.fullmatch(r"https?://\S+", u)
                                              for u in links):
            raise ValueError("links must be a list of web addresses (http or https)")
        lang_text(entry.get("text"), "text")
        opt_also_source(entry)

    checks_by_key = {"national_lists": national_lists_check, "invoice_notes": invoice_notes_check,
                     "export_declaration_note": declaration_note_check, "export_proceeds_deadline": proceeds_check,
                     "vat_refund": vat_refund_check, "incentives": incentives_check,
                     "export_control": export_control_check}

    def checked(key, check):
        def run(entry):
            if isinstance(entry, dict) and _status(entry, "entry") == "to_confirm":
                _sourced(entry, "entry", today)  # a source, when given, is checked; the body is not (C4)
                if key in TEXT_ENTRY_KEYS:
                    only_keys(entry, key)  # but a misspelt key is refused, not ignored (Review Focus 5)
                return
            check(entry)
        return run

    for key, entry in raw.items():
        _guard(issues, "texts.json entry %r" % key, checked(key, checks_by_key.get(key, entry_check)), entry)
    return raw


def _entry(pack: Pack, key: str) -> Optional[dict]:
    entry = pack.texts.get(key)
    return entry if isinstance(entry, dict) else None


def _texts_of(value) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str) and v.strip()}


def proceeds_rule(pack: Pack) -> Optional[ProceedsRule]:
    """The pack's export-proceeds deadline, or None (nothing recorded, or a to_confirm entry with no body)."""
    e = _entry(pack, "export_proceeds_deadline")
    if e is None:
        return None
    value, basis = e.get("value"), e.get("counted_from")
    if (not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,4}", value.strip())
            or basis not in COUNTED_FROM):
        return None
    return ProceedsRule(int(value), basis, _texts_of(e.get("text")), is_to_confirm(e))


def vat_refund_rule(pack: Pack) -> Optional[VatRefundRule]:
    e = _entry(pack, "vat_refund")
    if e is None or not isinstance(e.get("checklist"), list) or not isinstance(e.get("period"), str):
        return None
    items = [(i["key"], _texts_of(i.get("text"))) for i in e["checklist"]
             if isinstance(i, dict) and isinstance(i.get("key"), str)]
    if not items:
        return None
    ceiling = None
    if e.get("ceiling_percent") is not None:
        try:
            ceiling = _dec(e["ceiling_percent"], "ceiling_percent")
        except ValueError:
            return None
    return VatRefundRule(items, e["period"].strip(), ceiling, _texts_of(e.get("conversion")), is_to_confirm(e))


def schemes(pack: Pack) -> List[Scheme]:
    e = _entry(pack, "incentives")
    if e is None or not isinstance(e.get("schemes"), list):
        return []
    out = []
    for s in e["schemes"]:
        if not isinstance(s, dict) or not isinstance(s.get("key"), str) or s.get("kind") not in SCHEME_KINDS:
            continue
        warn = s.get("warn_days")
        warn = int(warn) if isinstance(warn, str) and re.fullmatch(r"[1-9][0-9]{0,4}", warn.strip()) else None
        out.append(Scheme(s["key"], _texts_of(s.get("name")), s["kind"], _texts_of(s.get("text")), warn))
    return out


def export_control(pack: Pack) -> Optional[ExportControl]:
    e = _entry(pack, "export_control")
    if e is None or not _texts_of(e.get("authority")):
        return None
    links = [u for u in e.get("links", []) if isinstance(u, str)] if isinstance(e.get("links"), list) else []
    return ExportControl(_texts_of(e["authority"]), links, _texts_of(e.get("text")), is_to_confirm(e))


def _check_codes_file(path: Path, issues: List[Issue]) -> None:
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            if next(reader, []) != ["code", "description"]:
                issues.append(Issue("E_PACK_INVALID", "error", "codes.csv line 1: the header must be code,description"))
                return
            for cells in reader:
                if not cells or not re.fullmatch(r"\d+", cells[0]) or len(cells) != 2:
                    issues.append(Issue("E_PACK_INVALID", "error", "codes.csv line %d: a code (digits) and a "
                                        "description are required" % reader.line_num, reader.line_num))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        issues.append(Issue("E_PACK_INVALID", "error", "codes.csv cannot be read: %s" % exc))


# ------------------------------------------------------------------ agreement rule files
def _rule_expr(expr, where: str) -> None:
    """One rule: ``{"any": [...]}``, ``{"all": [...]}`` or a single atom (a percent atom also names its ``of``)."""
    if not isinstance(expr, dict) or not expr:
        raise ValueError("%s must be an object holding one atom or any/all" % where)
    if "any" in expr or "all" in expr:
        op = "any" if "any" in expr else "all"
        if set(expr) != {op}:
            raise ValueError("%s: %s stands alone, found also %s" % (where, op, sorted(set(expr) - {op})))
        if not isinstance(expr[op], list) or not expr[op]:
            raise ValueError("%s.%s must be a non-empty list of rules" % (where, op))
        for i, sub in enumerate(expr[op]):
            _rule_expr(sub, "%s.%s[%d]" % (where, op, i))
        return
    atoms = [k for k in expr if k != "of"]
    for key in atoms:
        if key not in RULE_ATOMS:
            raise ValueError("%s.%s is not a rule atom; use one of %s, or any/all" % (where, key, list(RULE_ATOMS)))
    if len(atoms) != 1:
        raise ValueError("%s must hold exactly one atom (use all to combine), found %s" % (where, sorted(atoms)))
    atom = atoms[0]
    if atom in _RULE_FLAGS:
        if expr[atom] is not True:
            raise ValueError("%s.%s must be true" % (where, atom))
        if "of" in expr:
            raise ValueError("%s.of is only for max_nom_percent and min_rvc_percent" % where)
        return
    d = _dec(expr[atom], "%s.%s" % (where, atom))
    if d > 100:
        raise ValueError("%s.%s must be at most 100, got %s" % (where, atom, expr[atom]))
    if expr.get("of") not in RULE_BASES:
        raise ValueError("%s.of must be one of %s, got %r" % (where, list(RULE_BASES), expr.get("of")))


def _parse_agreement_file(path: Path, ids: set, today: Optional[date], issues: List[Issue]) -> Optional[dict]:
    name = "agreements/%s" % path.name
    mine: List[Issue] = []
    raw = _read_json(path, mine)
    for i in mine:  # _read_json names the bare file; say the folder too
        issues.append(Issue(i.code, i.severity, i.message.replace('"%s"' % path.name, '"%s"' % name, 1)))
    if raw is None:
        return None
    n0 = len(issues)

    def bad(where: str, fn, *args):
        return _guard(issues, "%s %s" % (name, where) if where else name, fn, *args)
    if path.stem.upper() not in ids:
        issues.append(Issue("E_PACK_INVALID", "error", "%s: %s is not an id in this pack's agreements in pack.json "
                            "(a rule file is agreements/<id>.json)" % (name, path.stem)))
    if not isinstance(raw, dict):
        issues.append(Issue("E_PACK_INVALID", "error", "%s must be an object" % name))
        return None
    for key in raw:
        if key not in RULE_FILE_KEYS:
            issues.append(Issue("E_PACK_INVALID", "error", "%s: %s is not a key of a rule file; use one of %s"
                                % (name, key, list(RULE_FILE_KEYS))))
    file_sourced = False
    got = bad("", _sourced, raw, "", today)
    if got is not None:
        file_sourced = got[0] is not None and got[1] is not None and raw.get("status") is None
    parties = raw.get("parties")
    if parties is not None and (not isinstance(parties, list) or not parties
                                or any(not isinstance(x, str) or not x.strip() for x in parties)):
        issues.append(Issue("E_PACK_INVALID", "error", "%s parties must be a list of country codes" % name))
    for key in ("proof", "cumulation", "tolerance"):
        if key in raw:
            bad(key, _text_map, raw[key], key)
    rows = raw.get("rules")
    if not isinstance(rows, list):
        issues.append(Issue("E_PACK_INVALID", "error", "%s rules must be a list of {hs, rule}" % name))
        return None
    for i, row in enumerate(rows):
        where = "rules[%d]" % i
        if not isinstance(row, dict):
            issues.append(Issue("E_PACK_INVALID", "error", "%s %s must be an object" % (name, where)))
            continue
        for key in row:
            if key not in _RULE_ROW_KEYS:
                issues.append(Issue("E_PACK_INVALID", "error", "%s %s.%s is not a key of a rule row; use one of %s"
                                    % (name, where, key, list(_RULE_ROW_KEYS))))
        hs = row.get("hs")
        if not isinstance(hs, str) or not re.fullmatch(r"[0-9]{2}|[0-9]{4}|[0-9]{6}|[0-9]{8}", hs):
            issues.append(Issue("E_PACK_INVALID", "error", "%s %s.hs must be a code of 2, 4, 6 or 8 digits as text, "
                                "got %r" % (name, where, hs)))
        bad("%s.rule" % where, _rule_expr, row.get("rule"), "rule")
        status = bad("%s.status" % where, _status, row, "status")
        if status is None and ("source" in row or "checked_on" in row):
            bad(where, _sourced, row, "", today)
        elif status is None and not file_sourced:
            issues.append(Issue("E_PACK_INVALID", "error", "%s %s needs a source and checked_on (its own, or the "
                                "file's), or \"status\": \"to_confirm\"" % (name, where)))
    return raw if len(issues) == n0 else None


def _parse_agreement_files(folder: Path, agreements, today: Optional[date], issues: List[Issue]) -> None:
    root = folder / "agreements"
    if not root.is_dir():
        return
    ids = {a.id.upper() for a in (agreements or [])}
    for path in sorted(root.glob("*.json")):
        _parse_agreement_file(path, ids, today, issues)


def agreement_rules(pack: Pack, agreement_id: str) -> Optional[dict]:
    """The rule file of one agreement of ``pack`` (``agreements/<id>.json``), already validated by the pack check, or
    None when the pack has no rule file for it. A file that fails validation raises PackError."""
    root = Path(pack.path) / "agreements"
    if not root.is_dir() or not isinstance(agreement_id, str):
        return None
    ids = {a.id.upper() for a in pack.agreements}
    for path in sorted(root.glob("*.json")):
        if path.stem.upper() == agreement_id.upper():
            issues: List[Issue] = []
            got = _parse_agreement_file(path, ids, None, issues)
            if got is None:
                raise PackError("; ".join(i.message for i in issues[:5]))
            return got
    return None


def _parse(path: Path, today: Optional[date]) -> Tuple[Optional[Pack], List[Issue]]:
    folder = Path(path)
    issues: List[Issue] = []
    if not (folder / "pack.json").is_file():
        return None, [Issue("E_PACK_INVALID", "error", "pack.json is missing in \"%s\"" % folder)]
    raw = _read_json(folder / "pack.json", issues)
    if raw is None:
        return None, issues
    if not isinstance(raw, dict):
        return None, [Issue("E_PACK_INVALID", "error", "pack.json must be an object")]
    got = _parse_pack_json(raw, folder, today, issues)
    _parse_files(raw, folder, today, issues)
    rows = _parse_rates(folder / "rates.csv", today, issues) if (folder / "rates.csv").is_file() else []
    fees = (_parse_fees(folder / "fees.json", got["base_amounts"], today, issues)
            if (folder / "fees.json").is_file() else [])
    reqs = (_parse_requirements(folder / "requirements.csv", today, issues)
            if (folder / "requirements.csv").is_file() else [])
    texts = _parse_texts(folder / "texts.json", today, issues) if (folder / "texts.json").is_file() else {}
    if (folder / "codes.csv").is_file():
        _check_codes_file(folder / "codes.csv", issues)
    _parse_agreement_files(folder, got["agreements"], today, issues)
    if issues:
        return None, issues
    return Pack(got["country"], got["name"], got["roles"], got["version"], got["currency"], got["fx_source"],
                got["languages"], got["destination"], folder, fees, texts, got["base_amounts"], rows,
                agreements=got["agreements"] or [], origin_documents=got["origin_documents"] or [],
                number_format=got["number_format"], legacy_encoding=got["legacy_encoding"],
                cisg=(got["cisg"] or (None, False))[0], cisg_to_confirm=(got["cisg"] or (None, False))[1],
                currency_to_confirm=raw.get("currency_status") == "to_confirm", requirements=reqs), []


def validate_pack(path: Path, today: Optional[date] = None) -> List[Issue]:
    """Every problem in the pack folder, all E_PACK_INVALID."""
    return _parse(Path(path), today or date.today())[1]


def origin_document_issues(pack: Pack, on: date) -> List[Issue]:
    """``W_RATE_STALE`` for each origin document checked more than 12 months before ``on`` (as for other pack files)."""
    out = []
    for i, d in enumerate(pack.origin_documents):
        if is_to_confirm(d):
            out.append(confirm_issue(pack, "the origin document %d" % (i + 1)))
        if d.checked_on is not None and stale(d.checked_on, on):
            out.append(Issue("W_RATE_STALE", "warning", "the origin document %d of the %s pack was last checked on %s, "
                             "more than 12 months ago: check it again" % (i + 1, pack.country, d.checked_on.isoformat())))
    return out


def offered_proofs(origin: Optional[Pack], destination: Optional[Pack]) -> List[OriginProof]:
    """The preferential proofs to offer: only those whose agreement BOTH packs name. No pack on either side: none."""
    if origin is None or destination is None:
        return []
    shared = {a.id.upper() for a in origin.agreements} & {a.id.upper() for a in destination.agreements}
    return [p for d in origin.origin_documents for p in d.proofs if p.agreement.upper() in shared]


# ------------------------------------------------------------------ finding and loading
def pack_roots(data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) -> List[Path]:
    if roots is not None:
        return [Path(r) for r in roots]
    out = [PLUGIN_PACKS]
    if data_dir is not None:
        out.append(Path(data_dir) / "packs")
    return out


def find_pack_dir(country: str, data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) -> Optional[Path]:
    cc = str(country).lower()
    if not re.fullmatch(r"[a-z]{2}", cc):
        return None
    for root in pack_roots(data_dir, roots):
        if (root / cc).is_dir():
            return root / cc
    return None


def list_pack_dirs(data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) -> List[Path]:
    """One folder per country, the first root winning; sorted by country."""
    found: Dict[str, Path] = {}
    for root in pack_roots(data_dir, roots):
        if root.is_dir():
            for p in sorted(root.iterdir()):
                if p.is_dir() and re.fullmatch(r"[a-z]{2}", p.name) and p.name not in found:
                    found[p.name] = p
    return [found[k] for k in sorted(found)]


def load_pack(country: str, data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) -> Optional[Pack]:
    """The pack for ``country``, or None (generic mode) when no root has it. A pack that fails validation
    raises PackError. The roots default to the plugin's packs, then <data>/packs."""
    folder = find_pack_dir(country, data_dir, roots)
    if folder is None:
        return None
    pack, issues = _parse(folder, None)
    if pack is None:
        raise PackError("; ".join(i.message for i in issues[:5]) + (" (and more)" if len(issues) > 5 else ""))
    pack.data_dir = Path(data_dir) if data_dir is not None else None
    return pack


# ------------------------------------------------------------------ pack new and pack status
ORIGIN_TEXT_KEYS = ("export_proceeds_deadline", "vat_refund", "incentives", "export_control")
_TO_CONFIRM = {"status": "to_confirm"}


def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def new_pack(data_dir: Path, cc: str, roles: List[str], today: date, name: Optional[str] = None,
             currency: Optional[str] = None, langs: Optional[List[str]] = None) -> Path:
    """Write a skeleton pack to ``<data_dir>/packs/<cc>/`` with every fact marked to_confirm, so that ``pack check``
    passes on it and ``pack status`` lists what is left to fill in. Defaults: name = the code, currency = null
    (marked to_confirm), languages = ["en"]. Refuses with PackExists when any root already has the code."""
    if not isinstance(cc, str) or not re.fullmatch(r"[A-Za-z]{2}", cc):
        raise ValueError("the country code must be two letters, got %r" % (cc,))
    code = cc.upper()
    if (not isinstance(roles, list) or not roles or any(r not in ROLES for r in roles)
            or len(set(roles)) != len(roles)):
        raise ValueError("roles must be a non-empty list from %s, got %r" % (list(ROLES), roles))
    if currency is not None:
        _currency(currency, "currency")
    langs = ["en"] if langs is None else langs
    if not langs or any(not isinstance(v, str) or not v.strip() for v in langs):
        raise ValueError("languages must be a non-empty list of language codes, got %r" % (langs,))
    found = find_pack_dir(code, data_dir)
    if found is not None:
        raise PackExists("a pack for %s already exists in \"%s\"" % (code, found.parent))
    folder = Path(data_dir) / "packs" / code.lower()
    files = {}
    pack = {"country": code, "name": name or code, "roles": list(roles), "version": today.isoformat(),
            "currency": currency, "fx_source": "file", "languages": list(langs), "files": files}
    if currency is None:
        pack["currency_status"] = "to_confirm"
    folder.mkdir(parents=True, exist_ok=False)
    if "origin" in roles:
        pack["cisg"] = dict(_TO_CONFIRM)
        pack["origin_documents"] = [dict(_TO_CONFIRM)]
        _write_json(folder / "texts.json", {k: dict(_TO_CONFIRM) for k in ORIGIN_TEXT_KEYS})
        files["texts.json"] = dict(_TO_CONFIRM)
    if "destination" in roles:
        pack["destination"] = {"status": "to_confirm", "customs_value_basis": None}
        (folder / "rates.csv").write_text(",".join(RATES_HEADER) + "\n", encoding="utf-8")
        _write_json(folder / "fees.json", {"fees": []})
        files["rates.csv"] = dict(_TO_CONFIRM)
        files["fees.json"] = dict(_TO_CONFIRM)
    _write_json(folder / "pack.json", pack)
    return folder


def _entry_state(entry, today: date) -> Tuple[bool, bool]:
    """(to_confirm, stale) for one pack entry given as a dict."""
    if not isinstance(entry, dict):
        return False, False
    checked = entry.get("checked_on")
    old = False
    if isinstance(checked, str) and _ISO_DATE.match(checked):
        try:
            old = stale(date.fromisoformat(checked), today)
        except ValueError:
            old = False
    return entry.get("status") == "to_confirm", old


def status_report(pack_dir: Path, today: date) -> dict:
    """What a pack still has to confirm and what has gone stale (checked_on more than 12 months before ``today``).
    Reads the files as written, so it works on a skeleton. ``{"to_confirm": [where...], "stale": [where...],
    "counts": {"entries", "to_confirm", "stale", "confirmed"}}``; ``entries`` is every entry looked at."""
    folder = Path(pack_dir)
    to_confirm: List[str] = []
    old: List[str] = []
    seen = [0]

    def look(where: str, entry) -> None:
        confirm, aged = _entry_state(entry, today)
        seen[0] += 1
        if confirm:
            to_confirm.append(where)
        if aged:
            old.append(where)

    def load(name: str):
        path = folder / name
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return None

    raw = load("pack.json")
    if isinstance(raw, dict):
        look("pack.json currency", {"status": raw.get("currency_status")})
        for key in ("cisg", "destination", "codes_build"):
            if key in raw:
                look("pack.json " + key, raw[key])
        for key in ("origin_documents", "agreements"):
            for i, entry in enumerate(raw.get(key) or [], 1):
                look("pack.json %s %d" % (key, i), entry)
        for key, entry in (raw.get("base_amounts") or {}).items():
            look("pack.json base_amounts %s" % key, entry)
        for key, entry in (raw.get("files") or {}).items():
            look("pack.json files %s" % key, entry)
    texts = load("texts.json")
    if isinstance(texts, dict):
        for key, entry in texts.items():
            look("texts.json %s" % key, entry)
            if key == "national_lists" and isinstance(entry, dict) and isinstance(entry.get("lists"), list):
                for item in entry["lists"]:  # a single list may be marked on its own (a boolean, not a status)
                    if isinstance(item, dict) and item.get("to_confirm") is True:
                        look("texts.json national_lists %s" % item.get("key"), {"status": "to_confirm"})
    fees = load("fees.json")
    if isinstance(fees, dict):
        for i, entry in enumerate(fees.get("fees") or [], 1):
            look("fees.json %s" % (entry.get("name") if isinstance(entry, dict) and entry.get("name") else "#%d" % i),
                 entry)
    if (folder / "rates.csv").is_file():
        try:
            with open(folder / "rates.csv", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    status = (row.get("status") or "").strip()
                    look("rates.csv %s %s %s" % (row.get("tax"), row.get("code"), row.get("regime")),
                         {"status": status or None, "checked_on": (row.get("checked_on") or "").strip() or None})
        except (OSError, UnicodeDecodeError, csv.Error):
            pass
    return {"to_confirm": to_confirm, "stale": old,
            "counts": {"entries": seen[0], "to_confirm": len(to_confirm), "stale": len(old),
                       "confirmed": seen[0] - len(to_confirm)}}
