"""Print-ready HTML (A4) for a checked document, in the exporter's own letterhead and brand colour."""
from __future__ import annotations

import base64
import datetime
import re
from html import escape
from pathlib import Path
from typing import List, Optional

from . import money
from .docmodel import OFFER_KINDS, DocInput, DocLine, Totals
from .labels import bilingual, label
from .profile import BankAccount, Profile, account_text
from .readback import Converted, OriginNote, is_priced, places, rate_line, words_for

TITLE_KEYS = {"proforma": "proforma_invoice", "commercial_invoice": "commercial_invoice",
              "packing_list": "packing_list", "invoice_data": "invoice_data_sheet", "quotation": "quotation"}
_DEFAULT_COLOUR = "#2F3B45"
_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
         ".svg": "image/svg+xml", ".webp": "image/webp"}

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Segoe UI", Arial, sans-serif; font-size: 9pt; color: #1b1b1b; }
.page { width: 100%%; max-width: 186mm; margin: 0 auto; }
.head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid %(brand)s; padding-bottom: 4mm; }
.seller-name { font-size: 14pt; font-weight: 700; color: %(brand)s; }
.logo { max-height: 18mm; max-width: 50mm; display: block; margin-bottom: 2mm; }
.doc-title { text-align: right; }
.doc-title h1 { margin: 0 0 2mm; font-size: 15pt; color: %(brand)s; }
.banner { margin: 3mm 0; padding: 2mm; border: 2px solid #b00020; color: #b00020; font-weight: 700; text-align: center; letter-spacing: 1px; }
.prelim { margin: 2mm 0; font-weight: 700; }
.cols { display: flex; gap: 6mm; margin: 4mm 0; }
.cols > div { flex: 1; }
h2 { font-size: 8pt; text-transform: uppercase; color: %(brand)s; margin: 0 0 1mm; letter-spacing: .5px; }
table { width: 100%%; border-collapse: collapse; }
.lines { table-layout: fixed; }
.lines th { background: %(brand)s; color: #fff; font-size: 8pt; text-align: left; padding: 1mm; overflow-wrap: anywhere; }
.lines th.num { text-align: right; }
.lines td { border-bottom: 1px solid #ccc; padding: 1mm; vertical-align: top; }
.lines td:nth-child(2), .lines td:nth-child(3) { overflow-wrap: anywhere; }
.lines tr { page-break-inside: avoid; }
td.num { text-align: right; white-space: nowrap; }
.totals td.num { text-align: right; }
.sku { color: #555; font-size: 8pt; }
.totals { width: 80mm; margin-left: auto; margin-top: 3mm; }
.totals td { padding: 1mm 1.5mm; }
.totals .grand td { border-top: 2px solid %(brand)s; font-weight: 700; font-size: 10.5pt; }
.say { margin: 3mm 0; font-style: italic; }
.rate { margin: 1mm 0 0 auto; width: 80mm; text-align: right; font-size: 8pt; color: #555; }
.clause { margin-top: 4mm; font-size: 8.5pt; }
.origin-note { margin-top: 3mm; font-size: 8.5pt; }
.meta td { padding: .8mm 3mm .8mm 0; vertical-align: top; }
.meta td:first-child { color: #555; white-space: nowrap; }
.bank { margin-top: 4mm; font-size: 8.5pt; }
.notes { margin-top: 3mm; font-size: 8.5pt; }
""".strip()


def dmy(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return "%s.%s.%s" % (d, m, y)


def valid_until(doc: DocInput) -> Optional[str]:
    if doc.validity_days is None:
        return None
    start = datetime.date.fromisoformat(doc.issue_date[:10])
    return (start + datetime.timedelta(days=doc.validity_days)).strftime("%d.%m.%Y")


def terms_text(doc: DocInput, langs: List[str]) -> str:
    """The terms line: the rule and place under Incoterms 2020, and whether the seller's costs are in the prices."""
    text = "%s %s, Incoterms 2020" % (doc.incoterm, doc.named_place)
    return text + ". " + bilingual("costs_in_prices", langs) if doc.costs_in_unit_prices else text


def offer_rows(doc: DocInput) -> List[tuple]:
    """(label key, text) of the validity and the lead time, on the kinds that make an offer."""
    if doc.kind not in OFFER_KINDS:
        return []
    rows = [("valid_until", valid_until(doc))] if valid_until(doc) else []
    return rows + ([("lead_time", doc.lead_time)] if doc.lead_time else [])


def banks_for(doc: DocInput, profile: Profile) -> List[BankAccount]:
    """The accounts in the document's currency; all accounts when none matches."""
    same = [b for b in profile.banks if b.currency == doc.currency]
    return same or list(profile.banks)


def _logo_uri(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    mime = _MIME.get(p.suffix.lower(), "application/octet-stream")
    return "data:%s;base64,%s" % (mime, base64.b64encode(p.read_bytes()).decode("ascii"))


def _e(value) -> str:
    return escape(str(value))


def _exp(currency: str) -> int:
    try:
        return money.exponent(currency)
    except money.UnknownCurrency:
        return 2


def _lines_table(doc: DocInput, totals: Totals, langs: List[str], priced: bool) -> str:
    lang = langs[0]
    exp = _exp(doc.currency)
    head = [("no", ""), ("description", ""), ("hs_code", ""), ("qty", "num")]
    if priced:
        head += [("unit_price", "num"), ("amount", "num")]
    head += [("boxes", "num"), ("net_weight", "num"), ("gross_weight", "num")]
    widths = (4, 25, 10, 12, 9, 13, 7, 10, 10) if priced else (5, 34, 12, 13, 8, 14, 14)
    cols = "<colgroup>%s</colgroup>" % "".join('<col style="width:%d%%">' % w for w in widths)
    rows = [cols, "<tr>%s</tr>" % "".join('<th class="%s">%s</th>' % (cls, _e(bilingual(k, langs))) for k, cls in head)]
    for line, minor in zip(doc.lines, totals.line_minor):
        rows.append("<tr>%s</tr>" % "".join(_line_cells(doc, line, minor, lang, exp, priced)))
    return '<table class="lines">%s</table>' % "".join(rows)


def _line_cells(doc: DocInput, line: DocLine, minor: int, lang: str, exp: int, priced: bool) -> List[str]:
    desc = _e(line.description)
    if line.sku:
        desc += '<div class="sku">%s</div>' % _e(line.sku)
    qty = '<span data-k="line-qty">%s</span> %s' % (money.format_number(line.qty, places(line.qty, 0), lang),
                                                    _e(line.unit))
    cells = ["<td>%s</td>" % _e(line.no), "<td>%s</td>" % desc,
             '<td><span data-k="line-hs">%s</span></td>' % _e(line.hs_code or ""), '<td class="num">%s</td>' % qty]
    if priced:
        cells.append('<td class="num"><span data-k="line-price">%s</span></td>'
                     % money.format_number(line.unit_price, places(line.unit_price, exp), lang))
        cells.append('<td class="num"><span data-k="line-amount" data-line="%s">%s</span></td>'
                     % (_e(line.no), money.format_minor(minor, doc.currency, lang)))
    for value, digits in ((line.boxes, 0), (line.net_kg, 2), (line.gross_kg, 2)):
        cells.append('<td class="num">%s</td>' % ("" if value is None else money.format_number(value, digits, lang)))
    return cells


def _amount_span(key: str, text: str) -> str:
    """Freight and insurance are read back, so they are wrapped; the goods row is not (the lines are)."""
    return '<span data-k="%s">%s</span>' % (key, text) if key in ("freight", "insurance") else text


def _party_block(title: str, name: str, lines: List[str], extra: List[str]) -> str:
    body = "<br>".join(_e(x) for x in [name] + lines + extra if x)
    return "<div><h2>%s</h2>%s</div>" % (_e(title), body)


def render_html(doc: DocInput, totals: Totals, profile: Profile, number: Optional[str],
                preliminary: Optional[bool] = None, conv: Optional[Converted] = None,
                notes: Optional[List[OriginNote]] = None) -> str:
    langs = doc.langs or ["en"]
    lang = langs[0]
    priced = is_priced(doc.kind)
    shown = None if doc.kind == "invoice_data" else number
    brand = profile.brand_colour if _COLOUR.match(profile.brand_colour or "") else _DEFAULT_COLOUR
    title = bilingual(TITLE_KEYS[doc.kind], langs)
    doc_date = doc.legal_invoice.date if doc.kind == "commercial_invoice" and doc.legal_invoice else doc.issue_date

    logo = _logo_uri(profile.logo_path)
    seller_extra = []
    if profile.tax_office or profile.tax_id:
        seller_extra.append("%s: %s" % (bilingual("tax_id", langs),
                                        " / ".join(x for x in (profile.tax_office, profile.tax_id) if x)))
    for prefix, value in (("Tel", profile.phone), ("E-mail", profile.email), ("", profile.website)):
        if value:
            seller_extra.append("%s %s" % (prefix, value) if prefix else value)

    out = ['<!DOCTYPE html>', '<html lang="%s">' % _e(lang), "<head>", '<meta charset="utf-8">',
           "<title>%s</title>" % _e(title + (" " + shown if shown else "")),
           "<style>%s</style>" % (_CSS % {"brand": brand}), "</head>", '<body><div class="page">']

    out.append('<div class="head"><div>%s<div class="seller-name">%s</div>%s</div>'
               % ('<img class="logo" src="%s" alt="">' % logo if logo else "", _e(profile.name),
                  "<div>%s</div>" % "<br>".join(_e(x) for x in profile.address_lines + [profile.country])))
    num_label = bilingual("ref" if doc.kind == "packing_list" else "number", langs)
    out.append('<div class="doc-title"><h1>%s</h1>' % _e(title))
    if shown:
        out.append("<div>%s: <b><span data-k=\"number\">%s</span></b></div>" % (_e(num_label), _e(shown)))
    out.append("<div>%s: %s</div></div></div>" % (_e(bilingual("date", langs)), dmy(doc_date)))

    if shown is None:
        out.append('<div class="banner">%s</div>' % _e(bilingual("draft_not_invoice" if doc.kind == "invoice_data" else "draft", langs)))
    if doc.kind == "packing_list" and (not doc.ref if preliminary is None else preliminary):
        out.append('<div class="prelim">%s</div>' % _e(bilingual("preliminary", langs)))

    buyer = doc.buyer
    out.append('<div class="cols">%s%s</div>' % (
        _party_block(bilingual("seller", langs), profile.name, profile.address_lines + [profile.country], seller_extra),
        _party_block(bilingual("buyer", langs), buyer.name if buyer else "",
                     (buyer.address_lines + [buyer.country]) if buyer else [],
                     ["%s: %s" % (bilingual("tax_id", langs), buyer.tax_id)] if buyer and buyer.tax_id else [])))

    meta = [("terms", terms_text(doc, langs)), ("currency", doc.currency)]
    if priced and doc.payment_terms:
        meta.append(("payment", doc.payment_terms))
    meta += offer_rows(doc)
    out.append('<table class="meta">%s</table>' % "".join(
        "<tr><td>%s</td><td>%s</td></tr>" % (_e(bilingual(k, langs)), _e(v)) for k, v in meta))

    out.append(_lines_table(doc, totals, langs, priced))

    if priced:
        cur = _e(doc.currency)
        rows = [("goods", totals.goods_minor)]
        if totals.freight_minor:
            rows.append(("freight", totals.freight_minor))
        if totals.insurance_minor:
            rows.append(("insurance", totals.insurance_minor))
        body = "".join('<tr><td>%s</td><td class="num">%s %s</td></tr>'
                       % (_e(bilingual(k, langs)), _amount_span(k, money.format_minor(m, doc.currency, lang)), cur)
                       for k, m in rows)
        body += ('<tr class="grand"><td>%s</td><td class="num"><span data-k="total">%s</span> %s</td></tr>'
                 % (_e(bilingual("total", langs)), money.format_minor(totals.total_minor, doc.currency, lang), cur))
        if conv is not None:
            body += ('<tr><td>%s</td><td class="num"><span data-k="conv-total">%s</span> %s</td></tr>'
                     % (_e(bilingual("total_in", langs)), money.format_minor(conv.minor, conv.to, lang), _e(conv.to)))
        out.append('<table class="totals">%s</table>' % body)
        if conv is not None:
            out.append('<div class="rate"><span data-k="conv-rate">%s</span></div>' % _e(rate_line(conv, langs)))
        for code in langs:
            text = words_for(doc, totals, code)
            if text is not None:
                out.append('<div class="say">%s: <span data-k="words-%s">%s</span></div>'
                           % (_e(label("say", code)), code, _e(text)))

    summary = [("boxes", "boxes", totals.boxes, 0), ("net_weight", "net", totals.net_kg, 2),
               ("gross_weight", "gross", totals.gross_kg, 2)]
    out.append('<table class="totals">%s</table>' % "".join(
        '<tr><td>%s</td><td class="num"><span data-k="%s">%s</span></td></tr>'
        % (_e(bilingual(name, langs)), key, money.format_number(value, digits, lang))
        for name, key, value, digits in summary))

    if doc.end_use_clause:
        out.append('<div class="clause">%s</div>' % "".join(
            '<div><span data-k="end-use-%s">%s</span></div>' % (code, _e(label("end_use_clause", code)))
            for code in langs))
    if priced and profile.banks:
        accounts = "".join("<div>%s</div>" % _e(account_text(b, langs)) for b in banks_for(doc, profile))
        out.append('<div class="bank"><h2>%s</h2>%s</div>' % (_e(bilingual("bank", langs)), accounts))
    if notes:
        rows = "".join('<div><span data-k="origin-note-%d">%s</span>%s</div>' % (
            n, _e(note.text), ' (<span data-k="origin-note-code-%d">%s</span>)' % (n, _e(note.code)) if note.code else "")
            for n, note in enumerate(notes, 1))
        out.append('<div class="origin-note"><h2>%s</h2>%s</div>' % (_e(bilingual("for_e_invoice", langs)), rows))
    if doc.notes:
        out.append('<div class="notes"><h2>%s</h2>%s</div>' % (
            _e(bilingual("notes", langs)), "".join("<div>%s</div>" % _e(n) for n in doc.notes)))

    out.append("</div></body></html>")
    return "\n".join(out) + "\n"
