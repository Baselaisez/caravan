"""The document model: what a quotation, proforma, invoice data sheet, commercial invoice or packing list is
made of."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import List, Optional

from . import io_utf8, money

KINDS = ("proforma", "invoice_data", "commercial_invoice", "packing_list", "quotation")
PRICED_KINDS = ("proforma", "invoice_data", "commercial_invoice", "quotation")
OFFER_KINDS = ("proforma", "quotation")  # numbered from the counter; validity, lead time, costs in the unit prices
END_USE_KINDS = OFFER_KINDS
MODES = ("sea", "road", "rail", "air", "multimodal")
LANGS = ("en", "tr", "ru")
_FALLBACK_CURRENCY = "USD"  # 2 decimals; used only so totals can be computed for a currency check() will reject


@dataclass
class Party:
    name: str
    address_lines: List[str]
    country: str
    tax_id: Optional[str] = None


@dataclass
class DocLine:
    no: int
    sku: Optional[str]
    description: str
    hs_code: Optional[str]
    qty: Decimal
    unit: str
    unit_price: Decimal
    boxes: Optional[int]
    pcs_per_box: Optional[int]
    net_kg: Optional[Decimal]
    gross_kg: Optional[Decimal]
    origin: Optional[str]
    package_kind: Optional[str] = None  # kind of package (cartons, pallets, bags), if the document says


@dataclass
class LegalInvoice:
    number: str
    date: str  # ISO
    total_minor: int
    line_totals_minor: List[int]
    currency: str


@dataclass
class Conversion:
    """The total shown also in another currency, at a saved rate table (the path is relative to --data)."""
    to: str
    rates_file: str


@dataclass
class DocInput:
    kind: str
    doc_id: str
    buyer: Optional[Party]
    currency: str
    incoterm: str
    named_place: str
    mode: str
    place_is_inland: bool
    lines: List[DocLine]
    freight: Optional[Decimal]
    insurance: Optional[Decimal]
    payment_terms: Optional[str]
    validity_days: Optional[int]
    langs: List[str]
    issue_date: str
    legal_invoice: Optional[LegalInvoice] = None
    ref: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    conversion: Optional[Conversion] = None
    end_use_clause: bool = False
    lead_time: Optional[str] = None
    costs_in_unit_prices: bool = False  # the seller's costs under the rule are in the unit prices, not shown apart


@dataclass
class Totals:
    line_minor: List[int]
    goods_minor: int
    freight_minor: int
    insurance_minor: int
    total_minor: int
    boxes: int
    net_kg: Decimal
    gross_kg: Decimal


def parse_decimal(value, name) -> Optional[Decimal]:
    """A JSON string or integer becomes a Decimal; None stays None. A float or bool is refused (it cannot carry
    money exactly), and so is a value that is not finite (NaN, Infinity), which would poison every total."""
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("field %r must be a JSON string or integer, not a float" % name)
    try:
        result = Decimal(value if isinstance(value, int) else str(value))
    except Exception:
        raise ValueError("field %r is not a number: %r" % (name, value)) from None
    if not result.is_finite():
        raise ValueError("field %r is not a finite number: %r" % (name, value))
    return result


def text_field(value, name, where) -> Optional[str]:
    """A text field must be a JSON string (or absent): a number would lose its leading zeros or its identity."""
    if value is not None and not isinstance(value, str):
        raise ValueError("field %r in %s must be a JSON string, not %r" % (name, where, value))
    return value


def _legal_currency(value):
    """The currency of the legal invoice amounts: required, and a string."""
    if value is None:
        raise ValueError("missing field 'currency' in legal_invoice")
    return text_field(value, "currency", "legal_invoice")


def _minor(value, name):
    """An amount in minor units from the legal invoice: a whole number; a float or bool is refused."""
    if isinstance(value, (bool, float)):
        raise ValueError("field %r in legal_invoice must be a whole number of minor units, not %r" % (name, value))
    return int(value)


def _text_list(value, name, where):
    """A list of strings (or absent): a bare string would be split into characters."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ValueError("field %r in %s must be a list of strings, not %r" % (name, where, value))
    return list(value)


def _doc_id(value):
    """The document id names output files, so it must be a short string that is safe as a file name."""
    if not isinstance(value, str) or not value:
        raise ValueError("field 'doc_id' in document must be a non-empty string, not %r" % (value,))
    if len(value) > 80:
        raise ValueError("field 'doc_id' in document is longer than 80 characters")
    if value.endswith((".", " ")):
        raise ValueError("field 'doc_id' in document must not end with a dot or a space: %r" % (value,))
    return value


def _int(value, name, where):
    """A count must be a whole JSON number (or absent); a string, a fraction or true/false is refused."""
    if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
        raise ValueError("field %r in %s must be a whole number, not %r" % (name, where, value))
    return value


def _conversion(value, kind):
    """The optional conversion: an object with the text fields `to` and `rates_file`, on a priced kind only."""
    if value is None:
        return None
    if kind in KINDS and kind not in PRICED_KINDS:
        raise ValueError("field 'conversion' in document is for priced documents (%s), not %s"
                         % (", ".join(PRICED_KINDS), kind))
    if (not isinstance(value, dict) or set(value) != {"to", "rates_file"}
            or not all(isinstance(v, str) and v for v in value.values())):
        raise ValueError("field 'conversion' in document must be an object with the text fields 'to' and "
                         "'rates_file', not %r" % (value,))
    return Conversion(to=value["to"], rates_file=value["rates_file"])


def _switch(value, name, kind, kinds):
    """A true/false switch of the document, true only on `kinds`."""
    if not isinstance(value, bool):
        raise ValueError("field %r in document must be true or false, not %r" % (name, value))
    if value and kind in KINDS and kind not in kinds:
        raise ValueError("field %r in document is for %s, not %s" % (name, ", ".join(kinds), kind))
    return value


def _need(data, key, where):
    if key not in data:
        raise ValueError("missing field %r in %s" % (key, where))
    return data[key]


def _party(data):
    if data is None:
        return None
    return Party(name=text_field(_need(data, "name", "buyer"), "name", "buyer"),
                 address_lines=_text_list(data.get("address_lines"), "address_lines", "buyer"),
                 country=_need(data, "country", "buyer"), tax_id=data.get("tax_id"))


def _line(data, idx):
    where = "lines[%d]" % idx
    return DocLine(
        no=_int(data.get("no", idx + 1), "no", where), sku=text_field(data.get("sku"), "sku", where),
        description=text_field(_need(data, "description", where), "description", where),
        hs_code=text_field(data.get("hs_code"), "hs_code", where),
        qty=parse_decimal(_need(data, "qty", where), "qty"),
        unit=text_field(data.get("unit", "pcs"), "unit", where),
        unit_price=parse_decimal(_need(data, "unit_price", where), "unit_price"),
        boxes=_int(data.get("boxes"), "boxes", where), pcs_per_box=_int(data.get("pcs_per_box"), "pcs_per_box", where),
        net_kg=parse_decimal(data.get("net_kg"), "net_kg"),
        gross_kg=parse_decimal(data.get("gross_kg"), "gross_kg"), origin=data.get("origin"),
        package_kind=text_field(data.get("package_kind"), "package_kind", where))


def load_doc_input(path: Path) -> DocInput:
    """Read a document JSON file. Keys are the dataclass field names; decimals are strings (or integers)."""
    data = io_utf8.read_json(path)
    li = data.get("legal_invoice")
    legal = None if li is None else LegalInvoice(
        number=_need(li, "number", "legal_invoice"), date=_need(li, "date", "legal_invoice"),
        total_minor=_minor(_need(li, "total_minor", "legal_invoice"), "total_minor"),
        line_totals_minor=[_minor(x, "line_totals_minor") for x in _need(li, "line_totals_minor", "legal_invoice")],
        currency=_legal_currency(_need(li, "currency", "legal_invoice")))
    inland = data.get("place_is_inland", False)
    if not isinstance(inland, bool):
        raise ValueError("field 'place_is_inland' in document must be true or false, not %r" % (inland,))
    kind = _need(data, "kind", "document")
    return DocInput(
        kind=kind, doc_id=_doc_id(_need(data, "doc_id", "document")),
        buyer=_party(data.get("buyer")), currency=_need(data, "currency", "document"),
        incoterm=_need(data, "incoterm", "document"),
        named_place=text_field(_need(data, "named_place", "document"), "named_place", "document"),
        mode=_need(data, "mode", "document"), place_is_inland=inland,
        lines=[_line(x, i) for i, x in enumerate(data.get("lines", []))],
        freight=parse_decimal(data.get("freight"), "freight"),
        insurance=parse_decimal(data.get("insurance"), "insurance"),
        payment_terms=text_field(data.get("payment_terms"), "payment_terms", "document"), validity_days=_int(data.get("validity_days"), "validity_days", "document"),
        langs=list(data.get("langs", [])), issue_date=_need(data, "issue_date", "document"),
        legal_invoice=legal, ref=text_field(data.get("ref"), "ref", "document"), notes=_text_list(data.get("notes"), "notes", "document"),
        conversion=_conversion(data.get("conversion"), kind),
        end_use_clause=_switch(data.get("end_use_clause", False), "end_use_clause", kind, END_USE_KINDS),
        lead_time=text_field(data.get("lead_time"), "lead_time", "document"),
        costs_in_unit_prices=_switch(data.get("costs_in_unit_prices", False), "costs_in_unit_prices", kind,
                                     OFFER_KINDS))


def known_currency(currency) -> bool:
    try:
        money.exponent(currency)
        return True
    except money.UnknownCurrency:
        return False


def amount_minor(value, currency) -> int:
    """Minor units of a freight or insurance amount; None is 0. Excess decimals round half up here
    (checks.check reports them as E_AMOUNT_PRECISION), so the gate itself never raises."""
    if value is None:
        return 0
    cur = currency if known_currency(currency) else _FALLBACK_CURRENCY
    try:
        return money.to_minor(value, cur)
    except ValueError:
        exp = money.exponent(cur)
        return int((Decimal(value) * (Decimal(10) ** exp)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def compute_totals(doc: DocInput) -> Totals:
    cur = doc.currency if known_currency(doc.currency) else _FALLBACK_CURRENCY
    line_minor = [money.line_minor(l.qty, l.unit_price, cur) for l in doc.lines]
    goods = sum(line_minor)
    freight = amount_minor(doc.freight, doc.currency)
    insurance = amount_minor(doc.insurance, doc.currency)
    return Totals(
        line_minor=line_minor, goods_minor=goods, freight_minor=freight, insurance_minor=insurance,
        total_minor=goods + freight + insurance,
        boxes=sum(l.boxes for l in doc.lines if l.boxes is not None),
        net_kg=sum((l.net_kg for l in doc.lines if l.net_kg is not None), Decimal(0)),
        gross_kg=sum((l.gross_kg for l in doc.lines if l.gross_kg is not None), Decimal(0)))
