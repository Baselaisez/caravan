"""The ``deal`` command group: the deal page of one shipment and the pipeline of all of them (Task 24)."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import deals, lc, receivables, sheets, shipment, statuslog
from .cliutil import _Blocked, _emit, parse_day, parse_langs

_ERRORS = (receivables.ReceivablesError, shipment.ShipmentError, statuslog.StatusError, lc.LcError)


def _as_of(args):
    return parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()


def _write(sheet, data_dir: Path, stem: str) -> dict:
    try:  # a workings sheet in desk/: no brand, nothing goes to documents/
        html, xlsx = sheets.write(sheet, None, data_dir / "desk", stem)
    except sheets.SheetError as exc:
        raise _Blocked("E_SHEET_INVALID", str(exc))
    return {"html": str(html), "xlsx": str(xlsx)}


def _cmd_page(args) -> int:
    data_dir, as_of, langs = Path(args.data), _as_of(args), parse_langs(args.lang)
    try:
        s = shipment.load(data_dir, args.shipment)
        out = deals.page(data_dir, s, as_of)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    out["sheet"] = _write(deals.page_sheet(out, langs), data_dir, "deal_%s" % s.id)
    return _emit(out)


def _cmd_pipeline(args) -> int:
    data_dir, as_of, langs = Path(args.data), _as_of(args), parse_langs(args.lang)
    try:
        rows = deals.pipeline(data_dir, as_of)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"as_of": as_of.isoformat(), "rows": rows, "sheet": _write(deals.pipeline_sheet(rows, langs, as_of), data_dir, "pipeline")})


def register(sub, common) -> None:
    group = sub.add_parser("deal", help="the deal page of one shipment, and the pipeline of all of them")
    cmds = group.add_subparsers(dest="deal_command", required=True)
    p = cmds.add_parser("page", parents=[common], help="documents, payment status, check results and the status log of one shipment")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--as-of", dest="as_of", help="the day to read the records as of, YYYY-MM-DD (default today)")
    p.add_argument("--lang", default="en", help="sheet language: en, tr or ru (two with a comma)")
    p.set_defaults(func=_cmd_page)
    p = cmds.add_parser("pipeline", parents=[common], help="every shipment, by its next due date")
    p.add_argument("--as-of", dest="as_of", help="the day to read the records as of, YYYY-MM-DD (default today)")
    p.add_argument("--lang", default="en", help="sheet language: en, tr or ru (two with a comma)")
    p.set_defaults(func=_cmd_pipeline)
