"""Product list import from Excel or CSV, with header detection and honest number reading."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import numread, xlsx
from .textfold import fold
from .io_utf8 import atomic_write_json, read_json
from .issues import Issue

_HEADERS_FILE = Path(__file__).resolve().parent / "data" / "product_headers.json"
_HEADER_SCAN_ROWS = 10

_NUMBER_FIELDS = ("pcs_per_box", "net_kg_per_unit", "gross_kg_per_box", "unit_price")


@dataclass
class Product:
    sku: str
    description: str
    hs_code: Optional[str]
    unit: str
    pcs_per_box: Optional[int]
    net_kg_per_unit: Optional[Decimal]
    gross_kg_per_box: Optional[Decimal]
    unit_price: Optional[Decimal]
    currency: Optional[str]
    origin: Optional[str]


@dataclass
class ImportResult:
    products: List[Product]
    issues: List[Issue]
    mapping_used: Dict[str, str]
    header_row: int  # 0-based


def _synonyms() -> Dict[str, set]:
    raw = read_json(_HEADERS_FILE)
    return {f: {fold(s) for s in syns} for f, syns in raw.items()}


def _match_columns(header: List[Any], syn: Dict[str, set]) -> Dict[str, int]:
    """field -> column index; each column serves one field, first match wins."""
    found: Dict[str, int] = {}
    used = set()
    for field_name, names in syn.items():
        for i, cell in enumerate(header):
            if i in used or cell is None or not str(cell).strip():
                continue
            if fold(cell) in names:
                found[field_name] = i
                used.add(i)
                break
    return found


def _read_csv(path: str, legacy_encoding: Optional[str] = None):
    """Rows and issues. UTF-8 first; then the origin pack's ``legacy_encoding``, if it names one."""
    with open(path, "rb") as f:
        raw = f.read()
    issues: List[Issue] = []
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            if not legacy_encoding:
                raise UnicodeDecodeError("utf-8", b"", 0, 1, "no legacy encoding")
            text = raw.decode(legacy_encoding)
        except UnicodeDecodeError:
            named = "neither UTF-8 nor %s text" % legacy_encoding if legacy_encoding else "not UTF-8 text"
            return [], [Issue("E_CSV_ENCODING", "error",
                              "The file is %s; " % named +
                              'save it as "CSV UTF-8" and import again.')]
        issues.append(Issue("W_CSV_ENCODING", "warning",
                            "The file was not UTF-8 and was read as %s; " % legacy_encoding +
                            'check the letters, or save as "CSV UTF-8".'))
    sample = text[:4096]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = []
    for row in csv.reader(io.StringIO(text, newline=""), delimiter=delim):
        cells = [c.strip() or None for c in row]
        while cells and cells[-1] is None:
            cells.pop()
        rows.append(cells)
    return rows, issues


def _cell(row: List[Any], idx: Optional[int]) -> Any:
    if idx is None or idx >= len(row):
        return None
    v = row[idx]
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _hs_code(value: Any, line: int, issues: List[Issue]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float):
        issues.append(Issue("W_HS_NUMERIC_AMBIGUOUS", "warning",
                            "HS cell %r is a number with a fraction; the code cannot be recovered, "
                            "format the column as text." % (value,), line))
        return None
    if isinstance(value, int):
        digits = str(value)
        if len(digits) % 2 == 1:
            digits = "0" + digits
            issues.append(Issue("W_HS_LEADING_ZERO", "warning",
                                "HS cell %d was stored as a number; a leading zero was restored (%s)."
                                % (value, digits), line))
    else:
        digits = re.sub(r"\D", "", str(value))
    if len(digits) not in (6, 8, 10, 12):
        issues.append(Issue("W_HS_LENGTH", "warning",
                            "HS code %r has %d digits; expected 6, 8, 10 or 12." % (digits, len(digits)), line))
    return digits or None


def import_products(path: str, sheet: Optional[str] = None,
                    mapping: Optional[Dict[str, str]] = None, number_format: Optional[str] = None,
                    legacy_encoding: Optional[str] = None) -> ImportResult:
    """``number_format`` and ``legacy_encoding`` come from the origin pack (or are None): the format settles a
    column that has no evidence either way, the codec reads a CSV that is not UTF-8."""
    if str(path).lower().endswith(".csv"):
        rows, issues = _read_csv(path, legacy_encoding)
        if any(i.severity == "error" for i in issues):
            return ImportResult([], issues, {}, 0)
    else:
        rows = xlsx.read_sheet(path, sheet)
        issues = []
    syn = _synonyms()

    if mapping:
        header_row = 0
        for i, row in enumerate(rows[:_HEADER_SCAN_ROWS]):
            folded = {fold(c) for c in row if c is not None}
            if all(fold(h) in folded for h in mapping.values()):
                header_row = i
                break
        cols: Dict[str, int] = {}
        header = rows[header_row] if rows else []
        for f, h in mapping.items():
            for i, c in enumerate(header):
                if c is not None and fold(c) == fold(h):
                    cols[f] = i
                    break
    else:
        header_row, best = 0, -1
        for i, row in enumerate(rows[:_HEADER_SCAN_ROWS]):
            n = len(_match_columns(row, syn))
            if n > best:
                header_row, best = i, n
        header = rows[header_row] if rows else []
        cols = _match_columns(header, syn)

    mapping_used = {f: str(header[i]).strip() for f, i in cols.items() if i < len(header)}
    if "sku" not in cols or "description" not in cols:
        issues.append(Issue("E_NO_HEADER", "error",
                            "No header row with SKU and description columns was found in the first %d rows."
                            % _HEADER_SCAN_ROWS, header_row + 1))

    data = [(i, r) for i, r in enumerate(rows) if i > header_row and any(
        c is not None and str(c).strip() for c in r)]

    numbers: Dict[str, List[Optional[Decimal]]] = {}
    for f in _NUMBER_FIELDS:
        if f not in cols:
            numbers[f] = [None] * len(data)
            continue
        cells = [_cell(r, cols[f]) for _, r in data]
        try:
            numbers[f] = numread.read_number_column(cells, number_format)
        except numread.AmbiguousColumn as e:
            ex = ", ".join(repr(x) for x in e.examples[:3])
            issues.append(Issue("E_AMBIGUOUS_NUMBERS", "error",
                                "Column %r does not say which separator is the decimal one (examples: %s); "
                                "write the numbers with a decimal comma or point and a thousands "
                                "separator, or format the column as numbers." % (mapping_used[f], ex)))
            numbers[f] = [None] * len(data)
        except ValueError as e:
            issues.append(Issue("E_AMBIGUOUS_NUMBERS", "error",
                                "Column %r could not be read as numbers: %s" % (mapping_used[f], e)))
            numbers[f] = [None] * len(data)

    products: List[Product] = []
    seen: set = set()
    for n, (idx, row) in enumerate(data):
        line = idx + 1
        sku = _cell(row, cols.get("sku"))
        sku = "" if sku is None else str(sku).strip()
        desc = _cell(row, cols.get("description"))
        desc = "" if desc is None else str(desc).strip()
        if sku:
            if sku in seen:
                issues.append(Issue("E_DUPLICATE_SKU", "error", "SKU %r appears more than once." % sku, line))
            seen.add(sku)
        if not desc:
            issues.append(Issue("E_NO_DESCRIPTION", "error", "Product %r has no description." % sku, line))
        hs = _hs_code(_cell(row, cols.get("hs_code")), line, issues)
        unit = _cell(row, cols.get("unit"))
        pcs = numbers["pcs_per_box"][n]
        pcs_int = int(pcs) if pcs is not None and pcs == pcs.to_integral_value() else None
        if pcs is not None and pcs_int is None:
            issues.append(Issue("W_PCS_PER_BOX_NOT_WHOLE", "warning",
                                "pieces per box %s is not a whole number; it is left empty." % pcs, line))
        cur = _cell(row, cols.get("currency"))
        origin = _cell(row, cols.get("origin"))
        products.append(Product(
            sku=sku, description=desc, hs_code=hs,
            unit=str(unit) if unit is not None else "pcs",
            pcs_per_box=pcs_int,
            net_kg_per_unit=numbers["net_kg_per_unit"][n],
            gross_kg_per_box=numbers["gross_kg_per_box"][n],
            unit_price=numbers["unit_price"][n],
            currency=str(cur).strip().upper() if cur is not None else None,
            origin=str(origin).strip() if origin is not None else None))
    return ImportResult(products, issues, mapping_used, header_row)


def save_products(data_dir: Path, items: List[Product]) -> None:
    atomic_write_json(Path(data_dir) / "products.json", [asdict(p) for p in items])


def load_products(data_dir: Path) -> List[Product]:
    out = []
    for d in read_json(Path(data_dir) / "products.json"):
        for k in ("net_kg_per_unit", "gross_kg_per_box", "unit_price"):
            if d.get(k) is not None:
                d[k] = Decimal(d[k])
        out.append(Product(**d))
    return out
