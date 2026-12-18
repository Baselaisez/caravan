"""The ``refund`` command group (Task 31): the purchase VAT log and the refund data sheet.

Caravan prepares data for the user's accountant. It files nothing and claims nothing."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import fx, io_utf8, packs, seller, shipment, sheets, vatrefund
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs

_ERRORS = (vatrefund.VatRefundError, shipment.ShipmentError)


def _read(path: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (path, exc))


def _cmd_purchase(args) -> int:
    data_dir = Path(args.data)
    data = _read(args.file)
    batch = data if isinstance(data, list) else [data]
    try:
        purchases, issues = vatrefund.record_purchases(data_dir, batch)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    saved = [vatrefund._to_json(p) for p in purchases]
    return _emit({"purchases": saved, "file": str(vatrefund.purchases_file(data_dir)), "warnings": _dicts(issues)})


def _cmd_prefill(args) -> int:
    try:
        rows = vatrefund.prefill(Path(args.data), args.shipment)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": args.shipment, "purchases": rows,
                  "note": "drafts from the supplier award: complete number, date, vat_rate and vat, then record each "
                          "with refund purchase --file"})


def _cmd_build(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang)
    marks = _read(args.marks) if args.marks else {}
    table = None
    if args.rates:
        try:
            table = fx.load_table(args.rates)
        except fx.RateFileInvalid as exc:
            raise _Blocked("E_RATE_FILE_INVALID", str(exc))
    try:
        origin = seller.origin_pack(data_dir)
        home = vatrefund._home(data_dir, None, origin)
        result = vatrefund.build(data_dir, args.period, as_of, table, marks, origin, home)
        errors = [i for i in result["issues"] if i.severity == "error"]
        if errors:
            raise _Blocked(errors[0].code, "; ".join(i.message for i in errors))
        try:  # a workings sheet: no brand, and nothing goes to documents/
            html, xlsx = sheets.write(vatrefund.sheet(result, langs), None, data_dir / "workings",
                                      "vat-refund-%s" % result["period"])
        except sheets.SheetError as exc:
            raise _Blocked("E_SHEET_INVALID", str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    out = {k: result[k] for k in ("period", "as_of", "home", "exports", "exports_total", "purchases", "unlinked",
                                  "input_vat", "ceiling", "missing", "not_checked")}
    out["checklist"] = result["checklist"]
    out["statements"] = vatrefund.statements(result, langs[0])
    out["sheet"] = {"html": str(html), "xlsx": str(xlsx)}
    out["warnings"] = _dicts(result["issues"])
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("refund", help="the purchase VAT log and the refund data sheet (data for your accountant; "
                                          "Caravan files nothing)")
    cmds = group.add_subparsers(dest="refund_command", required=True)
    p = cmds.add_parser("purchase", parents=[common], help="record purchase invoices (a JSON object or list: supplier, "
                                                           "number, date, net, vat, vat_rate, currency, shipment); a "
                                                           'wrong entry is answered by {"cancels": <id>}')
    p.add_argument("--file", required=True, help="the purchase as JSON")
    p.set_defaults(func=_cmd_purchase)
    p = cmds.add_parser("prefill", parents=[common], help="draft the purchases of a shipment from its supplier award, "
                                                          "for you to complete")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.set_defaults(func=_cmd_prefill)
    p = cmds.add_parser("build", parents=[common], help="the data sheet of a period: exports in the home currency, input "
                                                        "VAT recorded, and the origin pack's checklist as you marked it")
    p.add_argument("--period", required=True, help="a month YYYY-MM or a year YYYY, counted by invoice date")
    p.add_argument("--as-of", help="the day of the sheet, YYYY-MM-DD (default today)")
    p.add_argument("--rates", help="one rate table to use for every export (default: for each export, the newest "
                                    "saved table on or before the day its declaration closed, as the pack's rule says)")
    p.add_argument("--marks", help='the checklist as JSON: {"<item>": "present" | "missing" | "not_applicable"}')
    p.add_argument("--lang", default="en", help="sheet language, one or two of en, tr, ru (default en)")
    p.set_defaults(func=_cmd_build)
