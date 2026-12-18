"""Minimal .xlsx reading and writing with zipfile and xml.etree (standard library only)."""
import datetime
import re
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from xml.sax.saxutils import escape

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_BAD_SHEET = re.compile(r"[\[\]:*?/\\]")
_REF = re.compile(r"^([A-Za-z]+)(\d+)$")


class StrictOoxml(ValueError):
    """The workbook is Strict Open XML, whose element names Caravan does not read."""


_STRICT = "http://purl.oclc.org/ooxml/"
_STRICT_MESSAGE = ("this is a Strict Open XML workbook, which Caravan cannot read; open it in Excel and save it as "
                   "an ordinary Excel workbook (.xlsx), or as CSV")
_EPOCH = datetime.datetime(1899, 12, 30)  # the 1900 date system, with Excel's 1900 leap-year slip built in
_BUILTIN_DATE_IDS = frozenset(list(range(14, 23)) + [45, 46, 47])
_QUOTED = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]')


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _read_xml(z, name):
    root = ET.fromstring(z.read(name))
    if root.tag.startswith("{" + _STRICT):
        raise StrictOoxml(_STRICT_MESSAGE)
    return root


def _col_index(letters):
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _col_letters(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _text_of(si):
    """Text of an <si> or <is>: plain <t> and rich-text runs <r><t>, never phonetic <rPh>."""
    parts = []
    for child in si:
        t = _tag(child)
        if t == "t":
            parts.append(child.text or "")
        elif t == "r":
            parts.extend((x.text or "") for x in child if _tag(x) == "t")
    return "".join(parts)


def _sheet_targets(z):
    wb = _read_xml(z, "xl/workbook.xml")
    rels = {}
    if "xl/_rels/workbook.xml.rels" in z.namelist():
        for r in _read_xml(z, "xl/_rels/workbook.xml.rels"):
            rels[r.get("Id")] = r.get("Target")
    out = []
    for sh in wb.iter("{%s}sheet" % _MAIN):
        target = rels.get(sh.get("{%s}id" % _REL))
        if target is None:
            raise ValueError("sheet %r has no relationship target" % sh.get("name"))
        target = target.lstrip("/") if target.startswith("/") else "xl/" + target
        out.append((sh.get("name"), target))
    return out


def sheet_names(path):
    """Sheet names in workbook order."""
    with zipfile.ZipFile(path) as z:
        return [n for n, _ in _sheet_targets(z)]


def _is_date_format(num_fmt_id, custom):
    """True for the built-in date and time formats (ids 14-22 and 45-47) and for a custom format code that has
    d, m and y and no 0 or # (so a number format such as ``0.0 "m"`` is not taken for a date)."""
    if num_fmt_id in _BUILTIN_DATE_IDS:
        return True
    code = _QUOTED.sub("", custom.get(num_fmt_id, "")).lower()
    return bool(code) and "d" in code and "m" in code and "y" in code and "0" not in code and "#" not in code


def _date_style_flags(z):
    """For each cell style index (the ``s`` of a cell), whether its number format is a date one."""
    if "xl/styles.xml" not in z.namelist():
        return []
    root = _read_xml(z, "xl/styles.xml")
    custom = {}
    for nf in root.iter("{%s}numFmt" % _MAIN):
        try:
            custom[int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
        except (TypeError, ValueError):
            pass
    flags = []
    for xfs in root.iter("{%s}cellXfs" % _MAIN):
        for xf in xfs:
            try:
                flags.append(_is_date_format(int(xf.get("numFmtId", "0")), custom))
            except ValueError:
                flags.append(False)
    return flags


def _serial_to_iso(number):
    """An Excel date serial (1900 system) as ``YYYY-MM-DD``, or ``YYYY-MM-DDTHH:MM:SS`` when it has a time."""
    try:
        moment = _EPOCH + datetime.timedelta(days=float(number))
    except (OverflowError, ValueError):
        return number
    if moment.time() == datetime.time(0):
        return moment.date().isoformat()
    return moment.replace(microsecond=0).isoformat()


def _number(text):
    try:
        return int(text)
    except ValueError:
        f = float(text)
        return int(f) if f.is_integer() else f


def read_sheet(path, sheet=None):
    """Read one sheet (first if ``sheet`` is None) as a list of rows.

    Cells are placed by their reference, so gaps are ``None`` and a skipped row
    is ``[]``; trailing ``None`` cells of a row are dropped. Numbers come back as
    ``int`` when integral and ``float`` otherwise (so a written ``Decimal("11.90")``
    reads back as ``11.9``); booleans as ``"TRUE"``/``"FALSE"``; shared, inline and
    formula-result strings as ``str``. A number in a cell with a date format is read as an ISO date string
    (1900 date system; the 1904 system is not read). A Strict Open XML workbook raises ``StrictOoxml``.
    """
    with zipfile.ZipFile(path) as z:
        targets = _sheet_targets(z)
        if sheet is None:
            if not targets:
                return []
            target = targets[0][1]
        else:
            found = [t for n, t in targets if n == sheet]
            if not found:
                raise ValueError("no sheet named %r (have %s)" % (sheet, [n for n, _ in targets]))
            target = found[0]
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = [_text_of(si) for si in _read_xml(z, "xl/sharedStrings.xml") if _tag(si) == "si"]
        date_styles = _date_style_flags(z)
        root = _read_xml(z, target)
    rows = {}
    next_row = 0
    for row in root.iter("{%s}row" % _MAIN):
        ridx = int(row.get("r")) - 1 if row.get("r") else next_row
        next_row = ridx + 1
        cells = rows.setdefault(ridx, {})
        next_col = 0
        for c in row:
            if _tag(c) != "c":
                continue
            m = _REF.match(c.get("r") or "")
            cidx = _col_index(m.group(1)) if m else next_col
            next_col = cidx + 1
            kind = c.get("t")
            v = c.find("{%s}v" % _MAIN)
            vtext = v.text if v is not None and v.text is not None else None
            if kind == "inlineStr":
                is_ = c.find("{%s}is" % _MAIN)
                val = _text_of(is_) if is_ is not None else None
            elif vtext is None:
                val = None
            elif kind == "s":
                val = shared[int(vtext)]
            elif kind == "b":
                val = "TRUE" if vtext.strip() == "1" else "FALSE"
            elif kind in ("str", "e"):
                val = vtext
            else:
                val = _number(vtext.strip())
                style = c.get("s")
                if style is not None and style.isdigit() and int(style) < len(date_styles) and date_styles[int(style)]:
                    val = _serial_to_iso(val)
            cells[cidx] = val
    out = []
    for r in range(max(rows) + 1 if rows else 0):
        cells = rows.get(r, {})
        line = [None] * (max(cells) + 1 if cells else 0)
        for i, val in cells.items():
            line[i] = val
        while line and line[-1] is None:
            line.pop()
        out.append(line)
    return out


_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="%s">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>' % _MAIN
)


def _check_text(s):
    if _BAD_XML.search(s):
        raise ValueError("text contains a character that cannot be stored in xlsx: %r" % (s,))


def _cell_xml(ref, value, bold):
    style = ' s="1"' if bold else ""
    if isinstance(value, bool):
        raise TypeError("booleans are not supported in write_workbook: %r" % (value,))
    if isinstance(value, str):
        _check_text(value)
        return '<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, escape(value))
    if isinstance(value, (int, Decimal)):
        return '<c r="%s"%s><v>%s</v></c>' % (ref, style, format(value, "f") if isinstance(value, Decimal) else value)
    if isinstance(value, float):
        return '<c r="%s"%s><v>%s</v></c>' % (ref, style, repr(value))
    raise TypeError("cannot write %r (use str, int, Decimal or None)" % (value,))


def write_workbook(path, sheets):
    """Write ``[(sheet_name, rows), ...]`` as a minimal .xlsx.

    ``int``/``Decimal`` become numeric cells, ``str`` becomes an inline string,
    ``None`` leaves the cell empty. Row 1 of every sheet is bold. No formulas.
    """
    if not sheets:
        raise ValueError("a workbook needs at least one sheet")
    seen = set()
    for name, _ in sheets:
        if not name or len(name) > 31 or _BAD_SHEET.search(name) or name.lower() in seen:
            raise ValueError("invalid or duplicate sheet name: %r" % (name,))
        _check_text(name)
        seen.add(name.lower())
    n = len(sheets)
    ctypes = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(n))
        + "</Types>")
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        % (_PKG_REL, _REL))
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>'
        % (_MAIN, _REL, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(nm, {'"': "&quot;"}), i + 1, i + 1)
                                for i, (nm, _) in enumerate(sheets))))
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="%s">%s<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/></Relationships>'
        % (_PKG_REL, "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, _REL, i + 1) for i in range(n)),
           n + 1, _REL))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/styles.xml", _STYLES)
        for i, (_, rows) in enumerate(sheets):
            out = []
            for r, row in enumerate(rows):
                cells = "".join(_cell_xml("%s%d" % (_col_letters(c), r + 1), v, r == 0)
                                for c, v in enumerate(row) if v is not None)
                out.append('<row r="%d">%s</row>' % (r + 1, cells))
            z.writestr("xl/worksheets/sheet%d.xml" % (i + 1),
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (_MAIN, "".join(out)))
