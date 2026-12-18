"""The ``commit`` command group (Task 32): incentive and inward-processing commitments.

Caravan counts the exports and inputs the user links; it files nothing, applies for nothing and closes nothing."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import commitments, fx, io_utf8, packs, seller, shipment, sheets
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs

_ERRORS = (commitments.CommitmentError, shipment.ShipmentError)


def _read(path: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (path, exc))


def _origin(data_dir: Path):
    try:
        return seller.origin_pack(data_dir)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))


def _cmd_add(args) -> int:
    data_dir = Path(args.data)
    try:
        path = commitments.add(data_dir, _read(args.file), _origin(data_dir))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"commitment": path.stem, "file": str(path)})


def _cmd_link(args) -> int:
    data_dir = Path(args.data)
    try:
        if args.cancels is not None:
            if args.invoice or args.shipment:
                raise _Blocked("E_USAGE", "--cancels stands alone; give it without --invoice and --shipment")
            commitments.link(data_dir, args.id, "export", {"cancels": args.cancels})
            return _emit({"commitment": args.id, "cancelled_link": args.cancels})
        if not (args.invoice and args.shipment):
            raise _Blocked("E_USAGE", "give --invoice NUMBER and --shipment ID, or --cancels LINK")
        qty = {}
        for item in args.qty or []:
            product, sep, amount = item.partition("=")
            if not sep:
                raise _Blocked("E_USAGE", "--qty is PRODUCT=QUANTITY, got %r" % item)
            qty[product] = amount
        ref = commitments.invoice_ref(data_dir, args.shipment, args.invoice, qty)
        commitments.link(data_dir, args.id, "export", ref)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"commitment": args.id, "linked": ref})


def _cmd_import(args) -> int:
    data = _read(args.file)
    try:
        count = commitments.import_batch(Path(args.data), args.id, data if isinstance(data, list) else [data])
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"commitment": args.id, "recorded": count})


def _cmd_status(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang)
    table = None
    if args.rates:
        try:
            table = fx.load_table(args.rates)
        except fx.RateFileInvalid as exc:
            raise _Blocked("E_RATE_FILE_INVALID", str(exc))
    try:
        origin = _origin(data_dir)
        if table is None:
            home = commitments.load(data_dir, args.id).get("currency")
            for cur in commitments.foreign_currencies(data_dir, args.id):
                table = fx.latest_table(data_dir, cur, home, as_of)
                if table is not None:
                    break
        result = commitments.status(data_dir, args.id, as_of, table, origin)
        try:  # a workings sheet: no brand, and nothing goes to documents/
            html, xlsx = sheets.write(commitments.sheet(result, langs), None, data_dir / "workings",
                                      "commitment-%s" % args.id)
        except sheets.SheetError as exc:
            raise _Blocked("E_SHEET_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    out = {k: v for k, v in result.items() if k not in ("issues", "scheme_info")}
    out["scheme_status"] = result["scheme_info"]["status"]
    out["statements"] = commitments.statements(result, langs[0])
    out["sheet"] = {"html": str(html), "xlsx": str(xlsx)}
    out["warnings"] = _dicts(result["issues"])
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("commit", help="incentive and inward-processing commitments: count the exports and inputs you "
                                          "link and warn before the deadline (Caravan files nothing)")
    cmds = group.add_subparsers(dest="commit_command", required=True)
    p = cmds.add_parser("add", parents=[common], help="save a commitment (JSON: id, scheme, authorisation, issued, "
                                                      "deadline, value + currency and/or quantities, inputs_allowed)")
    p.add_argument("--file", required=True, help="the commitment as JSON")
    p.set_defaults(func=_cmd_add)
    p = cmds.add_parser("link", parents=[common], help="link one of your commercial invoices as an export, or take a "
                                                       "link back with --cancels")
    p.add_argument("--id", required=True, help="the commitment id")
    p.add_argument("--invoice", help="the invoice number")
    p.add_argument("--shipment", help="the shipment id")
    p.add_argument("--qty", action="append", help="PRODUCT=QUANTITY exported on this invoice (repeat for more)")
    p.add_argument("--cancels", type=int, help="the number of a link to take back (the log keeps both lines)")
    p.set_defaults(func=_cmd_link)
    p = cmds.add_parser("import", parents=[common], help="record inputs imported under the scheme (JSON object or list: "
                                                         "date, reference, currency, value, quantities)")
    p.add_argument("--id", required=True, help="the commitment id")
    p.add_argument("--file", required=True, help="the imports as JSON")
    p.set_defaults(func=_cmd_import)
    p = cmds.add_parser("status", parents=[common], help="what the links add up to, the days left and the warnings")
    p.add_argument("--id", required=True, help="the commitment id")
    p.add_argument("--as-of", help="the day to count on, YYYY-MM-DD (default today)")
    p.add_argument("--rates", help="a saved rate table (default: the newest saved one on or before --as-of)")
    p.add_argument("--lang", default="en", help="sheet language, one or two of en, tr, ru (default en)")
    p.set_defaults(func=_cmd_status)
