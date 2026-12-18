"""The Excel copy of a document: one sheet named after the kind, numbers as numeric cells."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from . import money, xlsx
from .docmodel import DocInput, Totals
from .labels import bilingual, label
from .profile import Profile, account_text
from .readback import Converted, OriginNote, is_priced, rate_line, words_for
from .render_html import TITLE_KEYS, banks_for, dmy, offer_rows, terms_text


def _major(minor: int, currency: str) -> Decimal:
    return Decimal(minor).scaleb(-money.exponent(currency))


def render_xlsx(path: Path, doc: DocInput, totals: Totals, profile: Profile, number: Optional[str],
                preliminary: Optional[bool] = None, conv: Optional[Converted] = None,
                notes: Optional[List[OriginNote]] = None) -> None:
    langs = doc.langs or ["en"]
    priced = is_priced(doc.kind)
    shown = None if doc.kind == "invoice_data" else number
    doc_date = doc.legal_invoice.date if doc.kind == "commercial_invoice" and doc.legal_invoice else doc.issue_date

    def lab(key):
        return bilingual(key, langs)

    rows: List[list] = [[lab(TITLE_KEYS[doc.kind])]]
    if shown is not None:
        rows.append([lab("ref" if doc.kind == "packing_list" else "number"), shown])
    else:
        rows.append([lab("draft_not_invoice" if doc.kind == "invoice_data" else "draft")])
    if doc.kind == "packing_list" and (not doc.ref if preliminary is None else preliminary):
        rows.append([lab("preliminary")])
    rows.append([lab("date"), dmy(doc_date)])
    rows.append([lab("seller"), profile.name])
    for line in profile.address_lines + [profile.country]:
        rows.append([None, line])
    rows.append([lab("buyer"), doc.buyer.name if doc.buyer else ""])
    if doc.buyer:
        for line in doc.buyer.address_lines + [doc.buyer.country]:
            rows.append([None, line])
    rows.append([lab("terms"), terms_text(doc, langs)])
    rows.append([lab("currency"), doc.currency])
    if priced and doc.payment_terms:
        rows.append([lab("payment"), doc.payment_terms])
    rows += [[lab(key), text] for key, text in offer_rows(doc)]
    rows.append([])

    head = ["no", "sku", "description", "hs_code", "qty", "unit"]
    if priced:
        head += ["unit_price", "amount"]
    head += ["boxes", "net_weight", "gross_weight"]
    rows.append([lab(k) for k in head])
    for line, minor in zip(doc.lines, totals.line_minor):
        row = [line.no, line.sku, line.description, line.hs_code, line.qty, line.unit]
        if priced:
            row += [line.unit_price, _major(minor, doc.currency)]
        row += [line.boxes, line.net_kg, line.gross_kg]
        rows.append(row)
    rows.append([])

    if priced:
        rows.append([lab("goods"), _major(totals.goods_minor, doc.currency)])
        if totals.freight_minor:
            rows.append([lab("freight"), _major(totals.freight_minor, doc.currency)])
        if totals.insurance_minor:
            rows.append([lab("insurance"), _major(totals.insurance_minor, doc.currency)])
        rows.append([lab("total"), _major(totals.total_minor, doc.currency)])
        if conv is not None:
            rows.append([lab("total_in"), _major(conv.minor, conv.to), conv.to])
            rows.append([None, rate_line(conv, langs)])
        for code in langs:
            text = words_for(doc, totals, code)
            if text is not None:
                rows.append([label("say", code), text])
    rows.append([lab("boxes"), totals.boxes])
    rows.append([lab("net_weight"), totals.net_kg])
    rows.append([lab("gross_weight"), totals.gross_kg])
    if doc.end_use_clause:
        rows.append([])
        for code in langs:
            rows.append([label("end_use_clause", code)])

    if priced and profile.banks:
        rows.append([])
        for b in banks_for(doc, profile):
            rows.append([lab("bank"), account_text(b, langs)])
    for note in notes or []:
        rows.append([lab("for_e_invoice"), note.text] + ([note.code] if note.code else []))
    for n in doc.notes:
        rows.append([lab("notes"), n])
    xlsx.write_workbook(path, [(doc.kind, rows)])
