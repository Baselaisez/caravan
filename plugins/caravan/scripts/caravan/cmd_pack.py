"""The ``pack`` command group: list, check, new, status, lookup and build-codes."""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path
from typing import List, Optional

from . import hscode, io_utf8, packs, xlsx
from .cliutil import _Blocked, _dicts, _emit
from .issues import Issue

_OLE2 = bytes.fromhex("D0CF11E0A1B11AE1")
_COLUMN = re.compile(r"^[A-Za-z]{1,3}$")
_DIGITS = re.compile(r"^[0-9]+$")


def _pack_dir(args) -> Path:
    folder = packs.find_pack_dir(args.country, Path(args.data))
    if folder is None:
        raise _Blocked("E_PACK_NOT_FOUND", "no pack for %r in the plugin or in \"%s\""
                       % (args.country, Path(args.data) / "packs"))
    return folder


def _row_json(row: Optional[packs.RateRow]) -> Optional[dict]:
    if row is None:
        return None
    out = {"tax": row.tax, "code": row.code, "regime": row.regime, "valid_from": row.valid_from.isoformat(),
            "valid_to": row.valid_to.isoformat() if row.valid_to else None,
            "ad_valorem": None if row.ad_valorem is None else str(row.ad_valorem),
            "min_per_kg": None if row.min_per_kg is None else str(row.min_per_kg),
            "min_currency": row.min_currency, "proof_of_origin": row.proof_of_origin,
            "source": row.source, "checked_on": row.checked_on.isoformat() if row.checked_on else None,
            "note": row.note}
    if row.status:
        out["status"] = row.status
        out["to_confirm"] = packs.TO_CONFIRM_MARK
    return out


def _cmd_list(args) -> int:
    out = []
    for folder in packs.list_pack_dirs(Path(args.data)):
        try:
            p = packs.load_pack(folder.name, roots=[folder.parent])
            out.append({"country": p.country, "name": p.name, "roles": p.roles, "version": p.version})
        except packs.PackError as exc:
            out.append({"country": folder.name.upper(), "name": None, "roles": [], "version": None,
                        "error": str(exc)})
    return _emit({"packs": out})


def _cmd_check(args) -> int:
    issues = packs.validate_pack(_pack_dir(args))
    return _emit({"issues": _dicts(issues)}, 2 if issues else 0)


def _cmd_lookup(args) -> int:
    on = date.today()
    if args.date is not None:
        try:
            on = date.fromisoformat(args.date)
        except ValueError:
            raise _Blocked("E_INPUT_INVALID", "--date must be a date as YYYY-MM-DD, got %r" % args.date)
    try:
        pack = packs.load_pack(args.country, Path(args.data))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "pack %s cannot be loaded: %s" % (args.country, exc))
    if pack is None:
        raise _Blocked("E_PACK_NOT_FOUND", "no pack for %r in the plugin or in \"%s\""
                       % (args.country, Path(args.data) / "packs"))
    try:
        code = hscode.normalize(args.code)
        found = pack.rate(args.tax, code, on, args.regime)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    warnings: List[Issue] = []
    if found.row is not None and packs.is_to_confirm(found.row):
        warnings.append(packs.confirm_issue(pack, "the %s row for %s" % (found.row.tax, found.row.code)))
    elif found.row is not None and packs.stale(found.row.checked_on, on):
        warnings.append(Issue("W_RATE_STALE", "warning", "the %s row for %s was last checked on %s, more than 12 "
                              "months before %s" % (found.row.tax, found.row.code, found.row.checked_on.isoformat(),
                                                    on.isoformat())))
    return _emit({"country": pack.country, "tax": args.tax, "code": code,
                  "date": on.isoformat(), "regime": args.regime, "status": found.status,
                  "row": _row_json(found.row), "candidates": found.candidates, "reason": found.reason,
                  "warnings": _dicts(warnings)})


def _today(args) -> date:
    if args.today is None:
        return date.today()
    try:
        return date.fromisoformat(args.today)
    except ValueError:
        raise _Blocked("E_INPUT_INVALID", "--today must be a date as YYYY-MM-DD, got %r" % args.today)


def _split(value: Optional[str]) -> Optional[List[str]]:
    return None if value is None else [v.strip() for v in value.split(",") if v.strip()]


def _cmd_new(args) -> int:
    try:
        folder = packs.new_pack(Path(args.data), args.country, _split(args.roles) or [], _today(args),
                                args.name, args.currency, _split(args.lang))
    except packs.PackExists as exc:
        raise _Blocked("E_PACK_EXISTS", str(exc))
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    issues = packs.validate_pack(folder)
    return _emit({"pack": str(folder), "issues": _dicts(issues),
                  "next": "pack status %s lists what is left to confirm" % args.country.lower()}, 2 if issues else 0)


def _cmd_status(args) -> int:
    report = packs.status_report(_pack_dir(args), _today(args))
    return _emit(dict(report, country=args.country.upper()))


# ---------------------------------------------------------------- build-codes
def _column(value: Optional[str], option: str) -> int:
    if value is None:
        raise _Blocked("E_INPUT_INVALID", "the pack names no column for this (null in codes_build); give %s" % option)
    if not _COLUMN.match(value):
        raise _Blocked("E_INPUT_INVALID", "%s must be a column letter such as A, got %r" % (option, value))
    return xlsx._col_index(value)


def _is_xls(path: Path) -> bool:
    if path.suffix.lower() == ".xls":
        return True
    try:
        with open(path, "rb") as f:
            return f.read(8) == _OLE2
    except OSError:
        return False


def _read_rows(path: Path, sheet: Optional[str]):
    """(rows, sheet name read or None for CSV)."""
    if path.suffix.lower() in (".csv", ".txt"):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f)), None
    names = xlsx.sheet_names(path)
    return xlsx.read_sheet(path, sheet), (sheet if sheet is not None else (names[0] if names else None))


def _code_of(cell):
    """Digits of a code cell (dots and spaces stripped), or None when the cell is not a code."""
    if isinstance(cell, bool) or cell is None:
        return None
    if isinstance(cell, float):
        if not cell.is_integer():
            return None
        cell = int(cell)
    text = re.sub(r"[.\s]", "", str(cell))
    return text if _DIGITS.match(text) else None


def _cmd_build_codes(args) -> int:
    folder = _pack_dir(args)
    raw = io_utf8.read_json(folder / "pack.json") if (folder / "pack.json").is_file() else None
    build = raw.get("codes_build") if isinstance(raw, dict) else None
    if not isinstance(build, dict):
        raise _Blocked("E_INPUT_INVALID", "pack %s has no codes_build in pack.json" % args.country)
    sheet = args.sheet or build.get("sheet")
    code_col = _column(args.code_column or build.get("code_column"), "--code-column")
    desc_col = _column(args.description_column or build.get("description_column"), "--description-column")
    found: dict = {}
    warnings: List[Issue] = []
    files = []
    for name in args.files:
        path = Path(name)
        if not path.is_file():
            raise _Blocked("E_INPUT_INVALID", '"%s" does not exist' % name)
        if _is_xls(path):
            raise _Blocked("E_INPUT_INVALID", "\"%s\" is an old Excel 97-2003 (.xls) file, which Caravan cannot read; "
                           "open it in Excel and save it as .xlsx or CSV first" % name)
        try:
            rows, sheet_read = _read_rows(path, sheet)
        except xlsx.StrictOoxml as exc:
            raise _Blocked("E_XLSX_STRICT", '"%s": %s' % (name, exc))
        except (OSError, ValueError, zipfile.BadZipFile, KeyError, ET.ParseError, csv.Error, UnicodeDecodeError) as exc:
            raise _Blocked("E_INPUT_INVALID", "\"%s\" cannot be read: %s: %s; save it as .xlsx or CSV"
                           % (name, type(exc).__name__, exc))
        kept = 0
        for number, row in enumerate(rows, 1):
            cell = row[code_col] if code_col < len(row) else None
            digits = _code_of(cell)
            if digits is None:
                continue
            restored = len(digits) % 2 == 1
            if restored:
                digits = "0" + digits
            if not 4 <= len(digits) <= 12:
                continue
            if restored:
                warnings.append(Issue("W_HS_LEADING_ZERO", "warning",
                                      "\"%s\" row %d: code %s has an odd number of digits; a leading zero was put "
                                      "back (%s)" % (path.name, number, cell, digits), number))
            if digits not in found:
                text = row[desc_col] if desc_col < len(row) else None
                found[digits] = "" if text is None else str(text).strip()
                kept += 1
        files.append({"file": path.name, "sheet": sheet_read, "codes": kept})
    if not found:
        raise _Blocked("E_INPUT_INVALID", "no tariff codes found in the given file(s); check the column letters")
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["code", "description"])
    writer.writerows(found.items())
    target = Path(args.data) / "packs" / folder.name / "codes.csv"
    io_utf8.atomic_write_text(target, buf.getvalue())
    return _emit({"codes_file": str(target), "count": len(found), "files": files, "warnings": _dicts(warnings)})


def register(sub, common) -> None:
    group = sub.add_parser("pack", help="country packs: list, check, new, status, look up rates, build the code list")
    cmds = group.add_subparsers(dest="pack_command", required=True)
    cmds.add_parser("list", parents=[common], help="the packs found").set_defaults(func=_cmd_list)
    p = cmds.add_parser("check", parents=[common], help="validate a pack")
    p.add_argument("country")
    p.set_defaults(func=_cmd_check)
    p = cmds.add_parser("new", parents=[common], help="write a skeleton pack, every fact marked to confirm")
    p.add_argument("country", help="two-letter country code")
    p.add_argument("--roles", required=True, help="origin, destination or origin,destination")
    p.add_argument("--name", help="the country's name (default: the code)")
    p.add_argument("--currency", help="three-letter currency code (default: not known yet, marked to confirm)")
    p.add_argument("--lang", help="language code(s), comma-separated (default en)")
    p.add_argument("--today", help="YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_new)
    p = cmds.add_parser("status", parents=[common], help="what a pack still has to confirm, and what is stale")
    p.add_argument("country")
    p.add_argument("--today", help="YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_status)
    p = cmds.add_parser("lookup", parents=[common], help="look up one rate")
    p.add_argument("country")
    p.add_argument("tax", choices=list(packs.TAXES))
    p.add_argument("code")
    p.add_argument("--date", help="YYYY-MM-DD (default today)")
    p.add_argument("--regime", default="standard")
    p.set_defaults(func=_cmd_lookup)
    p = cmds.add_parser("build-codes", parents=[common], help="write the national code list from the official file(s)")
    p.add_argument("country")
    p.add_argument("files", nargs="+", help=".xlsx or CSV file(s)")
    p.add_argument("--sheet")
    p.add_argument("--code-column")
    p.add_argument("--description-column")
    p.set_defaults(func=_cmd_build_codes)
