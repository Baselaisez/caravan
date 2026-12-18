"""Checks that block a bad document (errors) or warn about it (warnings). Never raises on bad input."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from . import hscode, incoterms, money, packs, seller, words
from .docmodel import KINDS, LANGS, MODES, DocInput, Totals, known_currency
from .issues import Issue


def _err(code, message, line=None):
    return Issue(code, "error", message, line)


def _warn(code, message, line=None):
    return Issue(code, "warning", message, line)


def _check_amount(out, name, value, currency):
    if value is None:
        return
    if value < 0:
        out.append(_err("E_AMOUNT_NEGATIVE", "%s must not be negative" % name))
    if known_currency(currency):
        try:
            money.to_minor(value, currency)
        except ValueError:
            out.append(_err("E_AMOUNT_PRECISION", "%s has more decimals than %s allows" % (name, currency)))


# Characters an xlsx cell cannot hold (and no document needs): all C0 controls except tab, line feed, carriage return.
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _text_fields(doc: DocInput) -> Iterator[Tuple[str, str, Optional[int]]]:
    """(field name, text, line number) for every text the document carries."""
    for name in ("doc_id", "kind", "currency", "incoterm", "named_place", "mode", "payment_terms", "issue_date", "ref",
                 "lead_time"):
        yield name, getattr(doc, name), None
    for i, note in enumerate(doc.notes):
        yield "notes[%d]" % i, note, None
    if doc.buyer is not None:
        yield "buyer.name", doc.buyer.name, None
        yield "buyer.country", doc.buyer.country, None
        yield "buyer.tax_id", doc.buyer.tax_id, None
        for i, line in enumerate(doc.buyer.address_lines):
            yield "buyer.address_lines[%d]" % i, line, None
    if doc.legal_invoice is not None:
        yield "legal_invoice.number", doc.legal_invoice.number, None
        yield "legal_invoice.date", doc.legal_invoice.date, None
        yield "legal_invoice.currency", doc.legal_invoice.currency, None
    for l in doc.lines:
        for name in ("sku", "description", "hs_code", "unit", "origin"):
            yield name, getattr(l, name), l.no


def _chpl_warning(line) -> List[Issue]:
    """W_CHPL when the line's HS code is on the Common High Priority List; W_HS_CODE_FORMAT when the code is not
    a well-formed HS code, so the list could not be checked (a warning: such documents still build)."""
    try:
        hit = hscode.chpl_match(line.hs_code)
        code = hscode.normalize(line.hs_code)
    except ValueError:
        return [_warn("W_HS_CODE_FORMAT", "line %d: the HS code %r is not a well-formed HS code (2, 4, 6, 8, 10 or "
                      "12 digits), so the Common High Priority List (CHPL) check could not run on it; correct it "
                      "and check it with `hs check`." % (line.no, line.hs_code), line.no)]
    if hit is None:
        return []
    return [_warn("W_CHPL", "line %d: HS %s is %s the Common High Priority List (version %s): re-export risk; the "
                  "end-use clause can be added; a specialist should check."
                  % (line.no, code, "possibly on" if hit["partial"] else "on", hit["version"]), line.no)]


def mode_warnings(rule: str, mode: str, place_is_inland: bool) -> List[Issue]:
    """W_SEA_RULE_INLAND for a sea-only rule used off the sea or for an inland place (a known rule and mode)."""
    return [_warn(code, "%s is a sea rule but the mode is %s and the place is %s"
                  % (rule, mode, "inland" if place_is_inland else "a port"))
            for code in incoterms.mode_warnings(rule, mode, place_is_inland)]


def _quotation_fields(doc: DocInput) -> List[Issue]:
    """E_QUOTE_FIELD for each of the buyer, validity, payment terms and lead time a quotation lacks."""
    blank = [("buyer", doc.buyer is None), ("validity_days", doc.validity_days is None),
             ("payment_terms", not (doc.payment_terms or "").strip()), ("lead_time", not (doc.lead_time or "").strip())]
    return [_err("E_QUOTE_FIELD", "a quotation needs %s; fill it in" % name) for name, missing in blank if missing]


def _language_warning(doc: DocInput, data_dir) -> List[Issue]:
    """W_LANG_UNUSUAL when none of the document's languages is one the buyer country's pack lists. No buyer, no
    pack for the country, a pack that cannot be loaded, or an invalid `langs` (reported elsewhere): nothing."""
    if doc.buyer is None or not doc.langs or any(x not in LANGS for x in doc.langs):
        return []
    try:
        pack = packs.load_pack(doc.buyer.country, Path(data_dir) if data_dir is not None else None)
    except (packs.PackError, TypeError, ValueError):
        return []
    if pack is None or any(x in pack.languages for x in doc.langs):
        return []
    return [_warn("W_LANG_UNUSUAL", "the document is in %s, but the %s pack lists %s for documents to %s; the buyer's "
                  "customs may expect one of those" % (", ".join(doc.langs), pack.country, ", ".join(pack.languages),
                                                       pack.name))]


def check(doc: DocInput, totals: Totals, preliminary: Optional[bool] = None, data_dir=None) -> List[Issue]:
    """Errors and warnings for a document. `preliminary` says whether a packing list is preliminary (it has no
    invoice number yet, or cites a proforma); left out, a packing list without a `ref` is. `data_dir` adds the
    user's own packs to the plugin's when the buyer country's pack is looked up."""
    out: List[Issue] = []
    if doc.kind not in KINDS:
        out.append(_err("E_UNKNOWN_KIND", "unknown document kind %r; use one of %s" % (doc.kind, ", ".join(KINDS))))
    if doc.kind == "quotation":
        out.extend(_quotation_fields(doc))  # a missing buyer among them, reported once
    elif doc.buyer is None:
        out.append(_err("E_NO_BUYER", "the document has no buyer"))
    if not doc.lines:
        out.append(_err("E_NO_LINES", "the document has no lines"))
    if not known_currency(doc.currency):
        out.append(_err("E_UNKNOWN_CURRENCY", "unknown currency %r" % (doc.currency,)))
    if (not doc.langs or len(doc.langs) > 2 or any(x not in LANGS for x in doc.langs)
            or len(set(doc.langs)) != len(doc.langs)):
        out.append(_err("E_LANGS", "langs must hold one or two different languages of %s" % ", ".join(LANGS)))

    out.extend(_language_warning(doc, data_dir))

    for name, text, line in _text_fields(doc):
        if isinstance(text, str) and _CONTROL.search(text):
            out.append(_err("E_CONTROL_CHAR", "%s contains a control character; remove it" % name, line))
    exp = money.exponent(doc.currency) if known_currency(doc.currency) else 2
    if totals.total_minor // 10 ** exp > words.MAX_MAJOR:
        out.append(_err("E_AMOUNT_TOO_LARGE", "the total is too large (more than %d %s)"
                        % (words.MAX_MAJOR, doc.currency)))

    for l in doc.lines:
        if l.qty <= 0:
            out.append(_err("E_QTY_NOT_POSITIVE", "quantity must be greater than zero", l.no))
        if l.unit_price < 0:
            out.append(_err("E_PRICE_NEGATIVE", "unit price must not be negative", l.no))
        if (l.net_kg is not None and l.net_kg < 0) or (l.gross_kg is not None and l.gross_kg < 0):
            out.append(_err("E_WEIGHT_NEGATIVE", "weights must not be negative", l.no))
        if not l.hs_code:
            out.append(_warn("W_MISSING_HS", "no HS code", l.no))
        else:
            out.extend(_chpl_warning(l))
        if l.boxes is not None and l.pcs_per_box is not None and l.qty != l.boxes * l.pcs_per_box:
            out.append(_warn("W_QTY_BOXES", "quantity %s differs from %d boxes x %d pieces per box"
                             % (l.qty, l.boxes, l.pcs_per_box), l.no))
        if l.net_kg is not None and l.gross_kg is not None and l.net_kg > l.gross_kg:
            out.append(_warn("W_NET_GT_GROSS", "net weight is greater than gross weight", l.no))

    _check_amount(out, "freight", doc.freight, doc.currency)
    _check_amount(out, "insurance", doc.insurance, doc.currency)

    if doc.mode not in MODES:
        out.append(_err("E_UNKNOWN_MODE", "unknown transport mode %r; use one of %s" % (doc.mode, ", ".join(MODES))))
    if not incoterms.is_rule(doc.incoterm):
        out.append(_err("E_UNKNOWN_INCOTERM", "unknown Incoterms rule %r" % (doc.incoterm,)))
    else:
        if totals.freight_minor != 0 and not incoterms.includes(doc.incoterm, "main_carriage"):
            out.append(_err("E_COST_NOT_IN_RULE", "%s excludes the main carriage; the seller cannot charge freight"
                            % doc.incoterm))
        if totals.insurance_minor != 0 and not incoterms.includes(doc.incoterm, "insurance"):
            out.append(_err("E_COST_NOT_IN_RULE", "%s excludes insurance; the seller cannot charge insurance"
                            % doc.incoterm))
        if doc.incoterm in ("CIF", "CIP") and totals.insurance_minor == 0 and not doc.costs_in_unit_prices:
            out.append(_warn("W_INSURANCE_MISSING", "%s needs an insurance amount" % doc.incoterm))
        if doc.costs_in_unit_prices and incoterms.includes(doc.incoterm, "main_carriage"):
            try:
                note = seller.declaration_note(seller.origin_pack(data_dir)) if data_dir is not None else None
            except packs.PackError as exc:
                out.append(_err("E_PACK_INVALID", "the origin pack cannot be loaded: %s" % exc))
                note = None
            out.append(_warn("W_COSTS_IN_PRICES", "destination customs%s may need freight and insurance shown "
                             "separately; `cost quote --separate-costs` shows them." % (" and " + note if note else "")))
        if doc.mode in MODES:
            out.extend(mode_warnings(doc.incoterm, doc.mode, doc.place_is_inland))
    if doc.costs_in_unit_prices and (totals.freight_minor or totals.insurance_minor):
        out.append(_err("E_COSTS_TWICE", "costs_in_unit_prices is true, so the freight and insurance are already in "
                        "the unit prices; leave the freight and insurance amounts out, or set costs_in_unit_prices "
                        "to false"))

    if doc.kind == "commercial_invoice":
        li = doc.legal_invoice
        if li is None:
            out.append(_err("E_LEGAL_MISSING", "a commercial invoice needs the legal invoice (number, date, amounts)"))
        elif (li.currency != doc.currency or li.total_minor != totals.total_minor or len(li.line_totals_minor) != len(totals.line_minor)
              or any(a != b for a, b in zip(li.line_totals_minor, totals.line_minor))):
            out.append(_err("E_LEGAL_MISMATCH", "the amounts or the currency differ from the legal invoice %s" % li.number))
    if doc.kind == "packing_list" and (not doc.ref if preliminary is None else preliminary):
        out.append(_warn("W_PL_PRELIMINARY", "packing list %s: preliminary"
                         % ("has no invoice number" if not doc.ref else "refers to the proforma %s, not an invoice"
                            % doc.ref)))
    return out
