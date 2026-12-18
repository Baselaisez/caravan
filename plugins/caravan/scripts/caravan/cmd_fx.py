"""The ``fx`` command group: fetch, import and convert exchange rates."""
from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import docmodel, fetch, fx, io_utf8, money
from .cliutil import _Blocked, _dicts, _emit
from .issues import Issue

_SOURCES = Path(__file__).parent / "data" / "sources.json"


def _sources() -> dict:
    return io_utf8.read_json(_SOURCES)


def _manual(source: str, data: Path) -> dict:
    info = _sources()[source]
    save_to = str(data / fetch.FETCHES / source / ("manual." + info["ext"]))
    return {"url": info["url"], "save_to": save_to, "then": 'fx import %s "%s"' % (source, save_to)}


def _failed(code: str, message: str, source: str, data: Path) -> int:
    return _emit({"errors": _dicts([Issue(code, "error", message)]), "warnings": [],
                  "manual": _manual(source, data)}, 2)


def _rate_type(args) -> Optional[str]:
    if args.rate_type is not None and args.source != "tcmb":
        raise _Blocked("E_INPUT_INVALID", "--rate-type applies to tcmb only (%s publishes one rate type)" % args.source)
    return args.rate_type


def _parse(source: str, data: bytes, rate_type: Optional[str]) -> fx.RateTable:
    if source == "tcmb":
        return fx.parse_tcmb(data, rate_type or "ForexBuying")
    return fx.parse_cbu(data) if source == "cbu" else fx.parse_ecb(data)


def _table_json(table: fx.RateTable) -> dict:
    obj = dataclasses.asdict(table)
    obj["quotes"] = {k: str(v) for k, v in table.quotes.items()}
    if table.credit is None:
        del obj["credit"]
    return obj


def _finish(source: str, raw_file: Path, rate_type: Optional[str], manual: bool, data: Path) -> int:
    try:
        raw = raw_file.read_bytes()
    except OSError as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read: %s' % (raw_file, exc))
    try:
        table = _parse(source, raw, rate_type)
    except fx.RateFileInvalid as exc:
        return _failed("E_RATE_FILE_INVALID", '"%s" is not a usable %s rate file: %s' % (raw_file, source.upper(), exc),
                       source, data)
    table = dataclasses.replace(table, manual=manual)
    saved = fx.save_table(table, data)
    return _emit(dict(_table_json(table), credit=fx.credit_of(table), file=str(raw_file),
                      table_file=str(saved)))


def _cmd_fetch(args) -> int:
    rate_type = _rate_type(args)
    data = Path(args.data)
    info = _sources()[args.source]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = data / fetch.FETCHES / args.source / ("%s.%s" % (stamp, info["ext"]))
    try:
        fetch.download(info["url"], dest)
    except fetch.FetchError as exc:
        return _failed("E_FETCH_FAILED", "the %s rates could not be downloaded: %s" % (args.source.upper(), exc),
                       args.source, data)
    return _finish(args.source, dest, rate_type, False, data)


def _cmd_import(args) -> int:
    rate_type = _rate_type(args)
    path = Path(args.file)
    if not path.is_file():
        raise _Blocked("E_INPUT_INVALID", '"%s" does not exist' % args.file)
    return _finish(args.source, path, rate_type, True, Path(args.data))


def _cmd_import_csv(args) -> int:
    path = Path(args.file)
    if not path.is_file():
        raise _Blocked("E_INPUT_INVALID", '"%s" does not exist' % args.file)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read: %s' % (path, exc))
    try:
        table = fx.parse_csv(raw, args.base)
    except fx.RateFileInvalid as exc:
        raise _Blocked("E_RATE_FILE_INVALID", '"%s" is not a usable rate file: %s' % (path, exc))
    table = dataclasses.replace(table, manual=True)
    saved = fx.save_table(table, Path(args.data))
    return _emit(dict(_table_json(table), credit=fx.credit_of(table), file=str(path), table_file=str(saved)))


def _cmd_convert(args) -> int:
    frm, to = args.frm.upper(), args.to.upper()
    try:
        table = fx.load_table(args.rates)
    except fx.RateFileInvalid as exc:
        raise _Blocked("E_RATE_FILE_INVALID", str(exc))
    try:
        minor = money.to_minor(docmodel.parse_decimal(args.amount, "amount"), frm)
    except (ArithmeticError, ValueError) as exc:  # includes UnknownCurrency, a non-finite or huge amount
        raise _Blocked("E_INPUT_INVALID", "amount %r in %s cannot be used: %s" % (args.amount, frm, exc))
    try:
        converted = fx.convert(minor, frm, to, table)
        text = fx.rate_text(table, frm, to)
    except fx.RateMissing as exc:
        raise _Blocked("E_RATE_MISSING", str(exc))
    except money.UnknownCurrency as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    return _emit({"amount_minor": converted, "currency": to, "rate_text": text, "source": table.source,
                  "rate_date": table.rate_date, "rate_type": table.rate_type,
                  "credit": fx.credit_of(table)})


def register(sub, common) -> None:
    group = sub.add_parser("fx", help="exchange rates: fetch or import a table, convert with it")
    cmds = group.add_subparsers(dest="fx_command", required=True)
    p = cmds.add_parser("fetch", parents=[common], help="download today's table and save it")
    p.add_argument("source", choices=fx.FETCHABLE)
    p.add_argument("--rate-type", choices=fx.TCMB_RATE_TYPES, help="TCMB only (default ForexBuying)")
    p.set_defaults(func=_cmd_fetch)
    p = cmds.add_parser("import", parents=[common], help="read a rate file you saved yourself")
    p.add_argument("source", choices=fx.FETCHABLE)
    p.add_argument("file")
    p.add_argument("--rate-type", choices=fx.TCMB_RATE_TYPES, help="TCMB only (default ForexBuying)")
    p.set_defaults(func=_cmd_import)
    p = cmds.add_parser("import-csv", parents=[common], help="read a CSV of rates: date,currency,rate,units,source")
    p.add_argument("file")
    p.add_argument("--base", required=True, metavar="CCY", help="the currency the rates are quoted in")
    p.set_defaults(func=_cmd_import_csv)
    p = cmds.add_parser("convert", parents=[common], help="convert an amount with a saved table")
    p.add_argument("amount", help="in major units, e.g. 1000.00")
    p.add_argument("frm", metavar="from")
    p.add_argument("to")
    p.add_argument("--rates", required=True, help="a table saved by fx fetch or fx import")
    p.set_defaults(func=_cmd_convert)
