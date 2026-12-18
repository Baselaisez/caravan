"""What a document takes from rates and packs: the converted total with its rate source, and the origin
invoice notes. Errors are raised as `_Blocked` (the CLI turns them into an exit 2)."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import fx, io_utf8, packs, readback, seller
from .cliutil import _Blocked

_SOURCES = Path(__file__).parent / "data" / "sources.json"
_RATE_TYPE_LABELS = {"ForexBuying": "fx_forexbuying", "ForexSelling": "fx_forexselling", "official": "fx_official",
                     "reference": "fx_reference",
                     "imported": "fx_imported"}


def conversion(doc, totals, data: Path):
    """The converted total with its rate source (None when the document asks for none), and the warnings.
    A fault of the rate file itself (unreadable, bad figures, unknown source or rate type) is E_RATE_FILE_INVALID, a
    pair it cannot make is E_RATE_MISSING, a conversion the document's currencies cannot take is E_INPUT_INVALID."""
    conv = doc.conversion
    if conv is None:
        return None, []
    try:
        table = fx.load_table(data / conv.rates_file)
    except fx.RateFileInvalid as exc:  # the same code `cost landed` gives for a broken rates_file
        raise _Blocked("E_RATE_FILE_INVALID", "the rate table \"%s\" cannot be used: %s" % (conv.rates_file, exc))
    sources = fx.rate_sources()
    if table.source not in sources:
        raise _Blocked("E_RATE_FILE_INVALID", "the rate table \"%s\" cannot be used: unknown source %r (one of %s)"
                       % (conv.rates_file, table.source, ", ".join(sources)))
    if table.rate_type not in _RATE_TYPE_LABELS:
        raise _Blocked("E_RATE_FILE_INVALID", "the rate table \"%s\" cannot be used: unknown rate type %r (one of %s)"
                       % (conv.rates_file, table.rate_type, ", ".join(_RATE_TYPE_LABELS)))
    try:
        minor = fx.convert(totals.total_minor, doc.currency, conv.to, table)
        text = fx.rate_text(table, doc.currency, conv.to)
    except fx.RateMissing as exc:
        raise _Blocked("E_RATE_MISSING", "%s (\"%s\")" % (exc, conv.rates_file))
    except (ArithmeticError, ValueError) as exc:  # a unit of 0, an unknown currency
        raise _Blocked("E_INPUT_INVALID", "the rate table \"%s\" cannot be used: %s: %s"
                       % (conv.rates_file, type(exc).__name__, exc))
    age = fx.rate_age_issue(table, datetime.date.fromisoformat(doc.issue_date))
    return (readback.Converted(to=conv.to, minor=minor, rate_text=text, credit=fx.credit_of(table),
                               rate_type_key=_RATE_TYPE_LABELS[table.rate_type], rate_date=table.rate_date),
            [age] if age else [])


def origin_notes(doc, profile, data: Path):
    """The notes the seller's origin pack puts on an invoice data sheet, and the warnings. Another kind of document, or
    a seller with no origin pack (generic origin mode): none."""
    if doc.kind != "invoice_data":
        return [], []
    try:
        pack = seller.origin_pack(data)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "the origin pack cannot be loaded: %s" % exc)
    return seller.invoice_notes(pack, datetime.date.fromisoformat(doc.issue_date))
