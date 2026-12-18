"""Request and data sheets (RFQ, comparisons, booking, CMR ...) as A4 HTML and one Excel sheet, from one model.

Both files are read back and compared with what the model says before either is kept, as the documents are.
Values are strings the caller has formatted; ``None`` shows as a dash and reads back as ``None``.
Keys: ``f:<field>``, ``t:<table>:<row>:<column>``, ``n:<index>`` (notes), ``number`` and ``banner``."""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import io_utf8, xlsx
from .issues import Issue
from .labels import bilingual, label
from .profile import Profile
from .render_html import _COLOUR, _DEFAULT_COLOUR, _logo_uri, dmy

DASH = "\u2014"
_SHEET_NAME = "Sheet"
_BAD_CHAR = xlsx._BAD_XML  # control characters (a tab, newline and return are fine) and U+FFFE / U+FFFF


@dataclass
class Field:
    key: str
    label: str  # a labels.json key
    value: Optional[str]


@dataclass
class Column:
    key: str
    label: str  # a labels.json key


@dataclass
class Table:
    key: str
    title: Optional[str]  # a labels.json key
    columns: List[Column]
    rows: List[Dict[str, Optional[str]]]


@dataclass
class Sheet:
    kind: str
    title: str  # a labels.json key
    langs: List[str]
    issue_date: str  # ISO
    number: Optional[str]
    banner: Optional[str]  # a labels.json key
    fields: List[Field] = field(default_factory=list)
    tables: List[Table] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


class SheetError(Exception):
    def __init__(self, issues: List[Issue]):
        self.issues = issues
        super().__init__("; ".join("%s: %s" % (i.code, i.message) for i in issues))


_CSS = """
@page { size: A4; margin: 12mm; @bottom-right { content: "%(page)s " counter(page); font-size: 8pt; color: #555; } }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Segoe UI", Arial, sans-serif; font-size: 9pt; color: #1b1b1b; }
.page { width: 100%%; max-width: 186mm; margin: 0 auto; }
.head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid %(brand)s; padding-bottom: 4mm; }
.seller-name { font-size: 14pt; font-weight: 700; color: %(brand)s; }
.logo { max-height: 18mm; max-width: 50mm; display: block; margin-bottom: 2mm; }
.doc-title { text-align: right; }
.doc-title h1 { margin: 0 0 2mm; font-size: 15pt; color: %(brand)s; }
.banner { margin: 3mm 0; padding: 2mm; border: 2px solid #b00020; color: #b00020; font-weight: 700; text-align: center; letter-spacing: 1px; }
h2 { font-size: 8pt; text-transform: uppercase; color: %(brand)s; margin: 4mm 0 1mm; letter-spacing: .5px; }
table { width: 100%%; border-collapse: collapse; }
.meta td { padding: .8mm 3mm .8mm 0; vertical-align: top; }
.meta td:first-child { color: #555; white-space: nowrap; width: 45mm; }
.lines { table-layout: auto; }
.lines th { background: %(brand)s; color: #fff; font-size: 8pt; text-align: left; padding: 1mm; overflow-wrap: anywhere; }
.lines td { border-bottom: 1px solid #ccc; padding: 1mm; vertical-align: top; overflow-wrap: anywhere; }
.lines tr { page-break-inside: avoid; }
.notes { margin-top: 3mm; font-size: 8.5pt; }
"""


def _e(value) -> str:
    return escape(str(value))


def _shown(value: Optional[str]) -> str:
    return DASH if value is None or value == "" else str(value)


def _nl(value):
    """Line ends as one newline: an XML reader gives "\\n" for "\\r\\n" and "\\r", so both sides are compared that way."""
    return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value


def _norm(value):
    return None if value is None or value == "" else _nl(value)


def _check(sheet: Sheet) -> None:
    """Keys must be unique, or two values would share one key and read back wrongly."""
    bad = []

    def dup(what: str, keys) -> None:
        seen = set()
        for k in keys:
            if k in seen:
                bad.append(Issue("E_SHEET_INVALID", "error", "%s key used twice: %s" % (what, k)))
            seen.add(k)

    dup("field", [f.key for f in sheet.fields])
    dup("table", [t.key for t in sheet.tables])
    for t in sheet.tables:
        dup("column of table %s" % t.key, [c.key for c in t.columns])
    if bad:
        raise SheetError(bad)
    for key, _, value in _cells(sheet):
        found = _BAD_CHAR.search(value) if isinstance(value, str) else None
        if found:
            bad.append(Issue("E_SHEET_INVALID", "error", "%s holds a control character (%r) that a sheet cannot store"
                             % (key, found.group())))
    if bad:
        raise SheetError(bad)


def _cells(sheet: Sheet) -> List[Tuple[str, str, Optional[str]]]:
    """Every checked value as (key, readable name, value), in sheet order."""
    out: List[Tuple[str, str, Optional[str]]] = []
    langs = sheet.langs
    if sheet.number is not None:
        out.append(("number", bilingual("number", langs), sheet.number))
    if sheet.banner is not None:
        out.append(("banner", "banner", bilingual(sheet.banner, langs)))
    for f in sheet.fields:
        out.append(("f:" + f.key, bilingual(f.label, langs), _norm(f.value)))
    for t in sheet.tables:
        heading = bilingual(t.title, langs) if t.title else t.key
        for i, row in enumerate(t.rows):
            for c in t.columns:
                out.append(("t:%s:%d:%s" % (t.key, i, c.key),
                            "%s #%d %s" % (heading, i + 1, bilingual(c.label, langs)), _norm(row.get(c.key))))
    for i, text in enumerate(sheet.notes):
        out.append(("n:%d" % i, bilingual("notes", langs), _norm(text)))
    return out


def expected(sheet: Sheet) -> Dict[str, Optional[str]]:
    """What reading either file back must give."""
    _check(sheet)
    return {k: v for k, _, v in _cells(sheet)}


def _span(key: str, value: Optional[str]) -> str:
    return '<span data-k="%s">%s</span>' % (_e(key), _e(_shown(value)))


def render_html(sheet: Sheet, profile: Optional[Profile]) -> str:
    _check(sheet)
    langs = sheet.langs or ["en"]
    brand = _DEFAULT_COLOUR
    if profile is not None and _COLOUR.match(profile.brand_colour or ""):
        brand = profile.brand_colour
    title = bilingual(sheet.title, langs)
    css_page = bilingual("page", langs[:1]).replace("\\", "\\\\").replace('"', '\\"')
    out = ["<!DOCTYPE html>", '<html lang="%s">' % _e(langs[0]), "<head>", '<meta charset="utf-8">',
           "<title>%s</title>" % _e(title + (" " + sheet.number if sheet.number else "")),
           "<style>%s</style>" % (_CSS % {"brand": brand, "page": css_page}), "</head>", '<body><div class="page">']

    left = ""
    if profile is not None:
        logo = _logo_uri(profile.logo_path)
        left = "%s<div class=\"seller-name\">%s</div><div>%s</div>" % (
            '<img class="logo" src="%s" alt="">' % logo if logo else "", _e(profile.name),
            "<br>".join(_e(x) for x in profile.address_lines + [profile.country]))
    right = "<h1>%s</h1>" % _e(title)
    if sheet.number is not None:
        right += "<div>%s: <b>%s</b></div>" % (_e(bilingual("number", langs)), _span("number", sheet.number))
    right += "<div>%s: %s</div>" % (_e(bilingual("date", langs)), _e(dmy(sheet.issue_date)))
    out.append('<div class="head"><div>%s</div><div class="doc-title">%s</div></div>' % (left, right))

    if sheet.banner is not None:
        out.append('<div class="banner" data-k="banner">%s</div>' % _e(bilingual(sheet.banner, langs)))
    if sheet.fields:
        out.append('<table class="meta">')
        for f in sheet.fields:
            out.append("<tr><td>%s</td><td>%s</td></tr>" % (_e(bilingual(f.label, langs)), _span("f:" + f.key, f.value)))
        out.append("</table>")
    for t in sheet.tables:
        if t.title:
            out.append("<h2>%s</h2>" % _e(bilingual(t.title, langs)))
        out.append('<table class="lines"><thead><tr>%s</tr></thead><tbody>' % "".join(
            "<th>%s</th>" % _e(bilingual(c.label, langs)) for c in t.columns))
        for i, row in enumerate(t.rows):
            out.append("<tr>%s</tr>" % "".join(
                "<td>%s</td>" % _span("t:%s:%d:%s" % (t.key, i, c.key), _norm(row.get(c.key))) for c in t.columns))
        out.append("</tbody></table>")
    if sheet.notes:
        out.append('<div class="notes"><h2>%s</h2>%s</div>' % (
            _e(bilingual("notes", langs)),
            "".join("<div>%s</div>" % _span("n:%d" % i, text) for i, text in enumerate(sheet.notes))))
    out.append("</div></body></html>")
    return "\n".join(out) + "\n"


def render_xlsx(path: Path, sheet: Sheet, profile: Optional[Profile]) -> None:
    """One sheet: key, readable name, value. Rows whose key starts with ``meta:`` are for people and not read back."""
    _check(sheet)
    langs = sheet.langs or ["en"]
    rows: List[list] = [["key", "name", "value"],
                        ["meta:title", "title", bilingual(sheet.title, langs)],
                        ["meta:date", bilingual("date", langs), dmy(sheet.issue_date)]]
    if profile is not None:
        rows.append(["meta:company", bilingual("seller", langs), profile.name])
    for key, name, value in _cells(sheet):
        rows.append([key, name, _shown(value)])
    xlsx.write_workbook(path, [(_SHEET_NAME, rows)])


_KEY = re.compile(r"^(?:number|banner|f:.*|t:.*|n:\d+)$", re.S)


class _Spans(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: Dict[str, str] = {}
        self._key: Optional[str] = None
        self._tag: Optional[str] = None
        self._buf: List[str] = []

    def handle_starttag(self, tag, attrs):
        k = dict(attrs).get("data-k")
        if k is not None and self._key is None:
            self._key, self._tag, self._buf = k, tag, []

    def handle_data(self, data):
        if self._key is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if self._key is not None and tag == self._tag:
            self.found[self._key] = "".join(self._buf)
            self._key = self._tag = None


def read_html(text: str) -> Dict[str, Optional[str]]:
    p = _Spans()
    p.feed(text)
    p.close()
    return {k: (None if v == DASH else _nl(v)) for k, v in p.found.items()}


def read_xlsx(path: Path) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {}
    for row in xlsx.read_sheet(path, _SHEET_NAME)[1:]:
        if not row or not isinstance(row[0], str) or not _KEY.match(row[0]):
            continue
        value = row[2] if len(row) > 2 else None
        out[row[0]] = None if value is None or value == DASH else _nl(value if isinstance(value, str) else str(value))
    return out


def _compare(where: str, want: Dict[str, Optional[str]], found: Dict[str, Optional[str]]) -> List[Issue]:
    issues = []
    for key in list(want) + [k for k in found if k not in want]:
        if key not in found:
            issues.append(Issue("E_SHEET_READBACK", "error", "%s: %s is missing" % (where, key)))
        elif key not in want:
            issues.append(Issue("E_SHEET_READBACK", "error", "%s: %s is not in the sheet" % (where, key)))
        elif want[key] != found[key]:
            issues.append(Issue("E_SHEET_READBACK", "error", "%s: %s reads back as %r, expected %r"
                                % (where, key, found[key], want[key])))
    return issues


def write(sheet: Sheet, profile: Optional[Profile], out_dir: Path, stem: str) -> Tuple[Path, Path]:
    """Build both files under temporary names, read both back, and only when both match ``expected(sheet)`` move
    them into place together. A mismatch raises ``SheetError`` and leaves nothing new (and earlier files as they were)."""
    want = expected(sheet)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path, xlsx_path = out_dir / (stem + ".html"), out_dir / (stem + ".xlsx")
    with tempfile.TemporaryDirectory(dir=str(out_dir), prefix=".sheet.") as tmp:
        tmp_xlsx = Path(tmp) / "sheet.xlsx"
        html = render_html(sheet, profile)
        render_xlsx(tmp_xlsx, sheet, profile)
        bad = _compare("html", want, read_html(html)) + _compare("xlsx", want, read_xlsx(tmp_xlsx))
        if bad:
            raise SheetError(bad)
        data = tmp_xlsx.read_bytes()
    io_utf8.atomic_write_set([(html_path, html), (xlsx_path, data)])
    return html_path, xlsx_path
