"""Read a rendered document back and compare it with the numbers that were computed."""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import labels, money, words, xlsx
from .docmodel import PRICED_KINDS, DocInput, Totals  # noqa: F401  (PRICED_KINDS stays importable from here)
from .issues import Issue


def is_priced(kind: str) -> bool:
    return kind in PRICED_KINDS


@dataclass
class Converted:
    """The document total in another currency, with where the rate came from (built by the CLI from a rate table)."""
    to: str
    minor: int
    rate_text: str  # the source's own notation, e.g. "1 USD = 34.1234 TRY"
    credit: str  # who published the rate
    rate_type_key: str  # label key of the rate type, e.g. "fx_forexbuying"
    rate_date: str  # ISO


@dataclass
class OriginNote:
    """A note the seller's origin pack asks the invoice data sheet to carry (for the e-invoice), with its code when the
    pack has one."""
    key: str
    text: str
    code: Optional[str]


def rate_line(conv: Converted, langs) -> str:
    """The line under the converted total: the rate, its source, its type and its date."""
    date = datetime.date.fromisoformat(conv.rate_date).strftime("%d.%m.%Y")
    return "%s · %s, %s, %s" % (conv.rate_text, conv.credit, labels.bilingual(conv.rate_type_key, langs), date)


def _extras(doc: DocInput, conv: Optional[Converted], notes: Optional[List[OriginNote]]) -> Dict[str, Any]:
    """The keys the conversion, the e-invoice note and the end-use clause add, the same in both files."""
    out: Dict[str, Any] = {}
    if conv is not None:
        out["conv-rate"] = rate_line(conv, doc.langs)
    for n, note in enumerate(notes or [], 1):
        out["origin-note-%d" % n] = note.text
        if note.code:
            out["origin-note-code-%d" % n] = note.code
    if doc.end_use_clause:
        for code in doc.langs:
            out["end-use-" + code] = labels.label("end_use_clause", code)
    return out


def words_for(doc: DocInput, totals: Totals, lang: str) -> Optional[str]:
    """The total in words in `lang`, or None when that language or currency has no words."""
    try:
        return words.amount_in_words(totals.total_minor, doc.currency, lang)
    except words.WordsUnavailable:
        return None


def places(value: Decimal, minimum: int) -> int:
    """Decimal places to show: those the value carries, but at least `minimum`."""
    return max(minimum, -value.as_tuple().exponent)


def _exp(currency: str) -> int:
    try:
        return money.exponent(currency)
    except money.UnknownCurrency:
        return 2


def _major(minor: int, currency: str) -> Decimal:
    return Decimal(minor).scaleb(-money.exponent(currency))


def expected_values(doc: DocInput, totals: Totals, number: Optional[str], conv: Optional[Converted] = None,
                    notes: Optional[List[OriginNote]] = None) -> Dict[str, Any]:
    """What the HTML must show, formatted exactly as rendered (first language). Only keys the kind renders."""
    lang = doc.langs[0]
    out: Dict[str, Any] = {}
    if number is not None and doc.kind != "invoice_data":
        out["number"] = number
    if is_priced(doc.kind):
        out["total"] = money.format_minor(totals.total_minor, doc.currency, lang)
        for code in doc.langs:
            text = words_for(doc, totals, code)
            if text is not None:
                out["words-" + code] = text
        out["line_amounts"] = [money.format_minor(m, doc.currency, lang) for m in totals.line_minor]
        out["line_prices"] = [money.format_number(l.unit_price, places(l.unit_price, _exp(doc.currency)), lang)
                              for l in doc.lines]
        for key, minor in (("freight", totals.freight_minor), ("insurance", totals.insurance_minor)):
            if minor:
                out[key] = money.format_minor(minor, doc.currency, lang)
    out["line_qty"] = [money.format_number(l.qty, places(l.qty, 0), lang) for l in doc.lines]
    out["line_hs"] = [l.hs_code or "" for l in doc.lines]
    out["boxes"] = money.format_number(totals.boxes, 0, lang)
    out["net"] = money.format_number(totals.net_kg, 2, lang)
    out["gross"] = money.format_number(totals.gross_kg, 2, lang)
    out.update(_extras(doc, conv, notes))
    if conv is not None:
        out["conv-total"] = money.format_minor(conv.minor, conv.to, lang)
    return out


def expected_xlsx_values(doc: DocInput, totals: Totals, number: Optional[str], conv: Optional[Converted] = None,
                         notes: Optional[List[OriginNote]] = None) -> Dict[str, Any]:
    """What the workbook must hold: numbers as numbers (major units), text as text."""
    out: Dict[str, Any] = {}
    if number is not None and doc.kind != "invoice_data":
        out["number"] = number
    if is_priced(doc.kind):
        out["total"] = _major(totals.total_minor, doc.currency)
        for code in doc.langs:
            text = words_for(doc, totals, code)
            if text is not None:
                out["words-" + code] = text
        out["line_amounts"] = [_major(m, doc.currency) for m in totals.line_minor]
        out["line_prices"] = [l.unit_price for l in doc.lines]
        for key, minor in (("freight", totals.freight_minor), ("insurance", totals.insurance_minor)):
            if minor:
                out[key] = _major(minor, doc.currency)
    out["line_qty"] = [l.qty for l in doc.lines]
    out["line_hs"] = [l.hs_code or "" for l in doc.lines]
    out["boxes"] = totals.boxes
    out["net"] = totals.net_kg
    out["gross"] = totals.gross_kg
    out.update(_extras(doc, conv, notes))
    if conv is not None:
        out["conv-total"] = _major(conv.minor, conv.to)
        out["conv-to"] = conv.to
    return out


# per-line spans of the HTML: data-k -> key of the list they make up
_LINE_KEYS = {"line-amount": "line_amounts", "line-qty": "line_qty", "line-price": "line_prices",
              "line-hs": "line_hs"}


class _Spans(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.single: Dict[str, str] = {}
        self.lines: Dict[str, List[str]] = {}
        self._key: Optional[str] = None
        self._buf: List[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "span" and self._key is None:
            key = dict(attrs).get("data-k")
            if key:
                self._key, self._buf = key, []

    def handle_data(self, data):
        if self._key is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "span" and self._key is not None:
            text = "".join(self._buf).strip()
            if self._key in _LINE_KEYS:
                self.lines.setdefault(_LINE_KEYS[self._key], []).append(text)
            else:
                self.single[self._key] = text
            self._key = None


def read_html(html: str) -> Dict[str, Any]:
    """The machine-readable spans of a rendered document; keys that are not there are left out."""
    parser = _Spans()
    parser.feed(html)
    parser.close()
    out: Dict[str, Any] = dict(parser.single)
    out.update(parser.lines)
    return out


# ---------------------------------------------------------------- workbook
_ROW_KEYS = {"number": "number", "ref": "number", "total": "total", "boxes": "boxes",
             "net_weight": "net", "gross_weight": "gross", "freight": "freight", "insurance": "insurance",
             "total_in": "conv-total", "for_e_invoice": "origin-note"}
_LANGS = ("en", "tr", "ru")


def _parts(cell: Any) -> List[str]:
    return [p.strip() for p in cell.split(" / ")] if isinstance(cell, str) else []


def _key_map(names) -> Dict[str, str]:
    """label text (any language) -> value, for a {label key: value} mapping or a plain list of label keys."""
    pairs = names.items() if isinstance(names, dict) else [(k, k) for k in names]
    return {text: value for key, value in pairs for text in labels.all_texts(key)}


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def read_doc_xlsx(path: Path) -> Dict[str, Any]:
    """Find the number, total, words, boxes, weights and line amounts of a rendered workbook by their labels."""
    rows = xlsx.read_sheet(path)
    rowkeys = _key_map(_ROW_KEYS)
    rowkeys.update({labels.label("say", lang): "words-" + lang for lang in _LANGS})
    clauses = {labels.label("end_use_clause", lang): "end-use-" + lang for lang in _LANGS}
    colkeys = _key_map(("no", "amount", "qty", "unit_price", "hs_code"))
    out: Dict[str, Any] = {}
    header: Optional[int] = None
    cols: Dict[str, int] = {}
    for r, row in enumerate(rows):
        first = row[0] if row else None
        if header is None and any(colkeys.get(p) == "no" for p in _parts(first)):
            header = r
            for c, cell in enumerate(row):
                for p in _parts(cell):
                    if colkeys.get(p) in ("amount", "qty", "unit_price", "hs_code"):
                        cols[colkeys[p]] = c
            continue
        if isinstance(first, str) and first in clauses:  # the clause is the whole row: its text is the label
            out[clauses[first]] = first
            continue
        key = next((rowkeys[p] for p in _parts(first) if p in rowkeys), None)
        if key == "origin-note" and len(row) > 1 and row[1] is not None:  # one row per note, in order
            n = sum(1 for k in out if re.fullmatch(r"origin-note-\d+", k)) + 1
            out["origin-note-%d" % n] = _norm(key, row[1])
            if len(row) > 2 and row[2] is not None:
                out["origin-note-code-%d" % n] = str(row[2])
        elif key is not None and len(row) > 1 and row[1] is not None:
            out[key] = _norm(key, row[1])
            if key == "conv-total":  # the currency follows in the next cell, the rate line in the row below
                out["conv-to"] = row[2] if len(row) > 2 else None
                below = rows[r + 1] if r + 1 < len(rows) else []
                if len(below) > 1 and isinstance(below[1], str):
                    out["conv-rate"] = below[1]
    if header is not None:
        columns: Dict[str, list] = {name: [] for name in cols}
        for row in rows[header + 1:]:
            if not row or isinstance(row[0], bool) or not isinstance(row[0], int):
                break
            for name, c in cols.items():
                cell = row[c] if len(row) > c else None
                columns[name].append(_cell(name, cell))
        for name, key in (("amount", "line_amounts"), ("qty", "line_qty"), ("unit_price", "line_prices"),
                          ("hs_code", "line_hs")):
            if columns.get(name):
                out[key] = columns[name]
    return out


def _cell(column: str, cell: Any) -> Any:
    if column == "hs_code":
        return "" if cell is None else str(cell)
    return None if cell is None else _dec(cell)


def _norm(key: str, value: Any) -> Any:
    if key in ("total", "net", "gross", "freight", "insurance", "conv-total"):
        return _dec(value)
    if key == "boxes":
        return int(value)
    return value if isinstance(value, str) else str(value)


# ---------------------------------------------------------------- compare
def compare(expected: Dict[str, Any], found: Dict[str, Any]) -> List[Issue]:
    """One E_READBACK_MISMATCH per key whose value differs; a key on one side only counts as different."""
    out: List[Issue] = []
    for key in sorted(set(expected) | set(found)):
        want, got = expected.get(key), found.get(key)
        if want != got:
            out.append(Issue("E_READBACK_MISMATCH", "error",
                             "%s on the document is %r but %r was computed" % (key, got, want)))
    return out


# ---------------------------------------------------------------- packing list against invoice
def _line_key(line) -> str:
    return line.sku if line.sku else line.description


def match_packing_to_invoice(pl: DocInput, inv: DocInput) -> List[Issue]:
    """E_PL_MISMATCH for every invoice line the packing list lacks or states differently, every extra line,
    and a packing list that cites another invoice number than the invoice's (when the invoice has one)."""
    out: List[Issue] = []
    if inv.legal_invoice is not None and pl.ref != inv.legal_invoice.number:
        out.append(Issue("E_PL_MISMATCH", "error", "the packing list refers to %r but the invoice number is %r"
                         % (pl.ref, inv.legal_invoice.number)))
    pool = list(pl.lines)
    for line in inv.lines:
        key = _line_key(line)
        other = next((p for p in pool if _line_key(p) == key), None)
        if other is None:
            out.append(Issue("E_PL_MISMATCH", "error", "invoice line %s is not on the packing list" % key, line.no))
            continue
        pool.remove(other)
        diffs = []
        for name in ("qty", "boxes", "net_kg", "gross_kg"):
            a, b = getattr(other, name), getattr(line, name)
            if a != b:
                diffs.append("%s %s on the packing list, %s on the invoice" % (name, a, b))
        if diffs:
            out.append(Issue("E_PL_MISMATCH", "error", "line %s: %s" % (key, "; ".join(diffs)), other.no))
    for p in pool:
        out.append(Issue("E_PL_MISMATCH", "error", "packing list line %s is not on the invoice" % _line_key(p), p.no))
    return out
