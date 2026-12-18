"""The ``rfq`` command group: price requests to suppliers, their replies and haulage (later tasks add comparison
and award)."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from . import cli, contacts, freight, fx, io_utf8, shipment, sheets, sourcing
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs
from .issues import Issue


def _date(value, name: str) -> datetime.date:
    """YYYY-MM-DD in ASCII digits only (not 20261214, not 2026-W50-1); cmd_freight uses it too."""
    return parse_day(value, name)


def _lines(text: str):
    parts = [x.strip() for x in str(text).split(",")]
    if not all(re.fullmatch("[0-9]{1,9}", x) for x in parts):  # ASCII digits: not "1_0", not Arabic-Indic digits
        raise _Blocked("E_INPUT_INVALID", "--lines must be line numbers separated by commas, such as 1,2; got %r" % text)
    return [int(x) for x in parts]


def _langs(text: str):
    return parse_langs(text)


def _cmd_build(args) -> int:
    data_dir = Path(args.data)
    issue = _date(args.date, "--date") if args.date else datetime.date.today()
    needed_by, reply_by = _date(args.needed_by, "--needed-by"), _date(args.reply_by, "--reply-by")
    line_nos, langs = _lines(args.lines), _langs(args.lang)
    profile = cli._load_profile(data_dir)
    try:
        with freight.held(data_dir, args.shipment):  # from the first read to the last write, as one step
            s = shipment.load(data_dir, args.shipment)
            found = contacts.load(data_dir)
            if args.supplier not in found:
                raise _Blocked("E_CONTACT_NOT_FOUND", "there is no contact %r in %s" % (
                    args.supplier, data_dir / "contacts.json"))
            result = sourcing.build_request(
                data_dir, s, found[args.supplier], line_nos, profile, langs, issue, needed_by, reply_by,
                basis_rule=args.basis, basis_place=args.basis_place, currency_wanted=args.currency,
                show_destination=not args.hide_destination, final=args.final)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(result)


def _supplier_known(data_dir, supplier: str) -> None:
    if supplier not in contacts.load(data_dir):
        raise _Blocked("E_CONTACT_NOT_FOUND", "there is no contact %r in %s" % (supplier, Path(data_dir) / "contacts.json"))


def _ids(replies, request: str):
    return {(r.id, ln.line_no) for r in replies if r.request == request for ln in r.lines}


def _cmd_record(args) -> int:
    data_dir = Path(args.data)
    try:
        data = io_utf8.read_json(Path(args.file))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", "cannot read the reply file %s: %s" % (args.file, exc))
    try:
        with freight.held(data_dir, args.shipment):  # the reads and the write, as one step
            s = shipment.load(data_dir, args.shipment)
            request = sourcing.load_request(data_dir, args.shipment,
                                            data.get("request") if isinstance(data, dict) else None)
            reply = sourcing.read_reply(data, s, request)
            _, superseded_before = sourcing.current_replies(data_dir, args.shipment)
            path = sourcing.record_reply(data_dir, args.shipment, reply)
            current, superseded = sourcing.current_replies(data_dir, args.shipment)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    warnings = []
    newly = sorted(x for x in _ids(superseded, reply.request) - _ids(superseded_before, reply.request))
    for (rid, no) in newly:
        if rid == reply.id:
            warnings.append(Issue("W_REPLY_SUPERSEDED", "warning", "line %d: this reply is older than one already "
                                  "recorded, so the earlier answer still stands" % no, no))
        else:
            warnings.append(Issue("W_REPLY_SUPERSEDES", "warning", "line %d: this reply supersedes %s (kept, listed as "
                                  "superseded)" % (no, rid), no))
    return _emit({"reply": sourcing.reply_to_dict(reply), "reply_file": str(path), "warnings": _dicts(warnings)})


def _cmd_haulage(args) -> int:
    data_dir = Path(args.data)
    try:
        amount = sourcing.parse_amount(args.amount, "--amount")
        _supplier_known(data_dir, args.supplier)
        sourcing.add_haulage(data_dir, args.shipment, args.supplier, amount, args.currency, args.source)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"haulage": {"supplier": args.supplier, "amount": format(amount, "f"), "currency": args.currency,
                              "source": args.source.strip()}, "warnings": []})


def _cmd_compare(args) -> int:
    data_dir = Path(args.data)
    as_of = _date(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    order = _date(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    try:
        table = None
        if args.rates:
            try:
                table = fx.load_table(args.rates)
            except fx.RateFileInvalid as exc:
                raise _Blocked("E_RATE_FILE_INVALID", str(exc))
        with freight.held(data_dir, args.shipment):  # every read down to the sheet, as one step
            s = shipment.load(data_dir, args.shipment)
            current, superseded = sourcing.current_replies(data_dir, args.shipment)
            requests = {r.request: sourcing.load_request(data_dir, args.shipment, r.request) for r in current}
            result = sourcing.compare(s, current, requests, sourcing.load_haulage(data_dir, args.shipment), table, as_of,
                                      order)
            sheet = sourcing.comparison_sheet(s, result, table, as_of, superseded)
            try:  # a workings sheet: no brand, and nothing goes to documents/
                html, xlsx = sheets.write(sheet, None, data_dir / "workings", "comparison_" + s.id)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({
        "shipment": s.id, "as_of": as_of.isoformat(), "order_date": order.isoformat(), "currency": s.currency,
        "rate_table": None if table is None else "%s %s %s" % (table.source.upper(), table.rate_date, table.rate_type),
        "lines": {str(no): {"recommended": lr.recommended, "candidates": [sourcing._plain(c) for c in lr.candidates]}
                  for no, lr in sorted(result.items())},
        "superseded": [{"reply": r.id, "supplier": r.supplier_id, "line": ln.line_no, "received": r.received}
                       for r in superseded for ln in r.lines],
        "note": "a recommendation, not a decision: nothing is awarded",
        "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(sourcing.rate_warnings(table, as_of))})


def _choices(text: str):
    """``1=sup-a,2=sup-d`` as ``{1: "sup-a", 2: "sup-d"}``; a line named twice is refused."""
    found = {}
    for part in text.split(","):
        no, eq, supplier = part.partition("=")
        if not eq or not re.fullmatch("[0-9]+", no.strip()) or not supplier.strip():
            raise _Blocked("E_INPUT_INVALID", "--choose must be line=supplier pairs separated by commas, such as "
                           "1=sup-a,2=sup-d; got %r" % text)
        if int(no) in found:
            raise _Blocked("E_INPUT_INVALID", "--choose names line %d twice" % int(no))
        found[int(no)] = supplier.strip()
    return found


def _cmd_award(args) -> int:
    data_dir = Path(args.data)
    as_of = _date(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    order = _date(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    choices = _choices(args.choose)
    try:
        table = None
        if args.rates:
            try:
                table = fx.load_table(args.rates)
            except fx.RateFileInvalid as exc:
                raise _Blocked("E_RATE_FILE_INVALID", str(exc))
        with freight.held(data_dir, args.shipment):  # the read, the comparison and the writes, as one step
            s = shipment.load(data_dir, args.shipment)
            plan = sourcing.award(data_dir, s, choices, as_of, order, table, args.force, dry_run=True)
            sheet = sourcing.award_sheet(s, plan["award"], plan["issues"], as_of, table)
            try:  # a workings sheet: no brand, and nothing goes to documents/; made before anything is recorded
                html, xlsx = sheets.write(sheet, None, data_dir / "workings", "award_" + s.id)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
            done = sourcing.award(data_dir, s, choices, as_of, order, table, args.force)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    landed_file = shipment.folder(data_dir, s.id) / shipment.LANDED_FILE
    return _emit({"shipment": s.id, "award": done["award"], "landed_written": done["landed_written"],
                  "landed_file": str(landed_file.resolve()) if done["landed_written"] else None,
                  "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(done["issues"])})


def _cmd_drop(args) -> int:
    data_dir = Path(args.data)
    try:
        done = sourcing.drop_line(data_dir, args.shipment, args.line)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError) as exc:
        raise _Blocked(exc.code, str(exc))
    landed_file = shipment.folder(data_dir, args.shipment) / shipment.LANDED_FILE
    return _emit({"shipment": args.shipment, "dropped": done["dropped"], "award": done["award"],
                  "landed_written": done["landed_written"],
                  "landed_file": str(landed_file.resolve()) if done["landed_written"] else None,
                  "warnings": _dicts(done["issues"])})


def register(sub, common) -> None:
    group = sub.add_parser("rfq", help="price requests to suppliers")
    cmds = group.add_subparsers(dest="rfq_command", required=True)
    p = cmds.add_parser("build", parents=[common], help="build a price request sheet (draft, or numbered with --final)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--supplier", required=True, help="the supplier's contact id")
    p.add_argument("--lines", required=True, help="the line numbers to ask this supplier about, such as 1,2")
    p.add_argument("--lang", default="en", help="en, tr or ru, or two such as tr,en (default en)")
    p.add_argument("--needed-by", dest="needed_by", required=True, help="the date the goods are needed, YYYY-MM-DD")
    p.add_argument("--reply-by", dest="reply_by", required=True, help="the date the supplier should reply by")
    p.add_argument("--basis", default="EXW", help="the Incoterms 2020 rule the price is wanted on (default EXW)")
    p.add_argument("--basis-place", dest="basis_place", help="the place of the price basis (default: the supplier's works)")
    p.add_argument("--currency", help="the currency the price is wanted in, such as TRY")
    p.add_argument("--hide-destination", dest="hide_destination", action="store_true",
                   help="leave the destination country off the request")
    p.add_argument("--final", action="store_true", help="number the request (without it the sheet is a draft)")
    p.add_argument("--date", help="the issue date, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_build)
    p = cmds.add_parser("record", parents=[common], help="record a supplier's reply (a JSON file) to a price request")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--file", required=True, help="the reply as a JSON file (request, received, source, lines)")
    p.set_defaults(func=_cmd_record)
    p = cmds.add_parser("haulage", parents=[common],
                        help="enter the haulage from a supplier's works to the loading point (one amount per supplier)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--supplier", required=True, help="the supplier's contact id")
    p.add_argument("--amount", required=True, help="the amount as a plain decimal such as 1500.00")
    p.add_argument("--currency", required=True, help="the currency of the amount, such as TRY")
    p.add_argument("--source", required=True, help="where the amount comes from, in words (a quote, a phone call)")
    p.set_defaults(func=_cmd_haulage)
    p = cmds.add_parser("compare", parents=[common],
                        help="compare the suppliers' current replies per line (a recommendation, not an award)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--rates", help="a rate table saved by fx fetch or fx import (needed for prices in other currencies)")
    p.add_argument("--order-date", dest="order_date", help="the date the order would be placed, YYYY-MM-DD (default today)")
    p.add_argument("--as-of", dest="as_of", help="the comparison date, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_compare)
    p = cmds.add_parser("award", parents=[common], help="record your supplier choice per line and write the landed input")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--choose", required=True, help="your choice per line as line=supplier, such as 1=sup-a,2=sup-d")
    p.add_argument("--rates", help="the rate table the comparison uses (as for rfq compare)")
    p.add_argument("--order-date", dest="order_date", help="the date the order would be placed, YYYY-MM-DD (default today)")
    p.add_argument("--as-of", dest="as_of", help="the comparison date, YYYY-MM-DD (default today)")
    p.add_argument("--force", action="store_true", help="replace a landed input that already holds other prices or costs")
    p.set_defaults(func=_cmd_award)
    p = cmds.add_parser("drop", parents=[common], help="take a line that is no longer in the shipment out of the award")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--line", required=True, type=int, help="the line number to take out of award.json")
    p.set_defaults(func=_cmd_drop)
