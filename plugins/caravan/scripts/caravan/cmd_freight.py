"""The ``freight`` command group: quote requests to forwarders, their replies, other sources, the comparison and the award."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import cli, contacts, freight, fx, io_utf8, shipment, sheets, sourcing
from .cliutil import _Blocked, _dicts, _emit
from .cmd_rfq import _date, _langs
from .issues import Issue


def _cmd_request(args) -> int:
    data_dir = Path(args.data)
    issue = _date(args.date, "--date") if args.date else datetime.date.today()
    order = _date(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    reply_by = _date(args.reply_by, "--reply-by")
    langs = _langs(args.lang)
    profile = cli._load_profile(data_dir)
    try:
        s = shipment.load(data_dir, args.shipment)
        found = contacts.load(data_dir)
        if args.forwarder not in found:
            raise _Blocked("E_CONTACT_NOT_FOUND", "there is no contact %r in %s" % (
                args.forwarder, data_dir / "contacts.json"))
        result = freight.build_request(
            data_dir, s, found[args.forwarder], profile, langs, issue, reply_by, args.equipment, args.insurance, order,
            dangerous=args.dangerous, final=args.final, new_number=args.new_number)
    except (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError, freight.FreightError) as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(result)


_ERRORS = (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError, freight.FreightError)


def _ids(replies, request: str):
    return {r.id for r in replies if r.request == request}


def _cmd_record(args) -> int:
    data_dir = Path(args.data)
    try:
        data = io_utf8.read_json(Path(args.file))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", "cannot read the reply file %s: %s" % (args.file, exc))
    try:
        with freight.held(data_dir, args.shipment):  # the reads and the write, as one step
            s = shipment.load(data_dir, args.shipment)
            request = freight.load_request(data_dir, args.shipment, data.get("request") if isinstance(data, dict) else None)
            reply = freight.read_reply(data, s, request)
            _, before = freight.current_replies(data_dir, args.shipment)
            path = freight.record_reply(data_dir, args.shipment, reply)
            _, after = freight.current_replies(data_dir, args.shipment)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    warnings = []
    for rid in sorted(_ids(after, reply.request) - _ids(before, reply.request)):
        if rid == reply.id:
            warnings.append(Issue("W_REPLY_SUPERSEDED", "warning", "this reply is older than one already recorded, so the "
                                  "earlier answer still stands"))
        else:
            warnings.append(Issue("W_REPLY_SUPERSEDES", "warning", "this reply supersedes %s (kept, listed as superseded)"
                                  % rid))
    return _emit({"reply": freight.reply_to_dict(reply), "reply_file": str(path), "warnings": _dicts(warnings)})


def _cmd_other(args) -> int:
    data_dir = Path(args.data)
    try:
        amount = freight.parse_amount(args.amount, "--amount")
        freight.add_other_source(data_dir, args.shipment, args.item, amount, args.currency, args.source)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"other_source": {"item": args.item, "amount": format(amount, "f"), "currency": args.currency,
                                   "source": args.source.strip()}, "warnings": []})


def _cmd_place(args) -> int:
    data_dir = Path(args.data)
    try:
        freight.place_charge(data_dir, args.shipment, args.reply, args.charge, args.on)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"placed": {"reply": args.reply, "charge": args.charge, "on": args.on}, "warnings": []})


def _cmd_compare(args) -> int:
    data_dir = Path(args.data)
    as_of = _date(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    order = _date(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    table = None
    if args.rates:
        try:
            table = fx.load_table(args.rates)
        except fx.RateFileInvalid as exc:
            raise _Blocked("E_RATE_FILE_INVALID", str(exc))
    try:
        with freight.held(data_dir, args.shipment):  # every read down to the sheet, as one step
            s = shipment.load(data_dir, args.shipment)
            current, superseded = freight.current_replies(data_dir, args.shipment)
            others = freight.load_other_sources(data_dir, args.shipment)
            award = shipment.load_award(data_dir, args.shipment)
            sup_current, sup_superseded = sourcing.current_replies(data_dir, args.shipment)
            points = freight.pickups(s, award, sup_current + sup_superseded, contacts.load(data_dir), order)
            latest = freight.latest_ready(points)
            candidates, recommended = freight.compare(s, current, others, table, as_of, latest)
            changed = freight.cargo_changes(data_dir, s.id, current, freight.cargo_summary(
                s, award, sup_current + sup_superseded, points))
            sheet = freight.comparison_sheet(s, candidates, current, others, table, as_of, latest, superseded)
            sheet.notes.extend(i.message for i in changed)
            try:  # a workings sheet: no brand, and nothing goes to documents/
                html, xlsx = sheets.write(sheet, None, data_dir / "workings", "freight_comparison_" + s.id)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    warnings = sourcing.rate_warnings(table, as_of) + changed
    best = candidates[0] if candidates and candidates[0].status == "comparable" else None
    if best is not None and best.unplaced:  # recommended, but a charge is left out of its total
        warnings.append(Issue("W_RECOMMENDED_UNPLACED", "warning", "the recommended answer %s has a charge not placed on an "
                              "item (%s): it is not in the total, and the answer cannot be awarded until you place it "
                              "(freight place)" % (best.reply_id, ", ".join(best.unplaced))))
    if latest is None:
        warnings.append(Issue("W_READY_UNKNOWN", "warning", "the ready date of at least one pickup is not known yet, so "
                              "no arrival is checked against the promised date"))
    return _emit({
        "shipment": s.id, "as_of": as_of.isoformat(), "order_date": order.isoformat(), "currency": s.currency,
        "rule": s.rule, "latest_ready": None if latest is None else latest.isoformat(), "promised_date": s.promised_date,
        "rate_table": None if table is None else "%s %s %s" % (table.source.upper(), table.rate_date, table.rate_type),
        "recommended": recommended, "recommended_reply": None if best is None else best.reply_id,
        "recommended_unplaced": [] if best is None else best.unplaced, "candidates": [freight._plain(c) for c in candidates],
        "superseded": [{"reply": r.id, "forwarder": r.forwarder_id, "received": r.received} for r in superseded],
        "note": "a recommendation, not a decision: nothing is awarded", "html": str(html), "xlsx": str(xlsx),
        "warnings": _dicts(warnings)})


def _cmd_award(args) -> int:
    data_dir = Path(args.data)
    as_of = _date(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    order = _date(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    prefer = set()
    for text in args.prefer_other or []:
        prefer.update(x.strip() for x in text.split(",") if x.strip())
    table = None
    try:
        if args.rates:
            try:
                table = fx.load_table(args.rates)
            except fx.RateFileInvalid as exc:
                raise _Blocked("E_RATE_FILE_INVALID", str(exc))
        with freight.held(data_dir, args.shipment):  # the read, the comparison and the writes, as one step
            s = shipment.load(data_dir, args.shipment)
            plan = freight.award(data_dir, s, args.forwarder, as_of, order, table, prefer, args.force, dry_run=True,
                                 reply_id=args.reply)
            sheet = freight.award_sheet(s, plan["award"], plan["issues"], as_of, freight.load_other_sources(data_dir, s.id))
            try:  # a workings sheet: no brand, and nothing goes to documents/; made before anything is recorded
                html, xlsx = sheets.write(sheet, None, data_dir / "workings", "freight_award_" + s.id)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
            done = freight.award(data_dir, s, args.forwarder, as_of, order, table, prefer, args.force, reply_id=args.reply)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    landed_file = shipment.folder(data_dir, s.id) / shipment.LANDED_FILE
    return _emit({"shipment": s.id, "award": done["award"], "landed_written": done["landed_written"],
                  "landed_file": str(landed_file.resolve()) if done["landed_written"] else None,
                  "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(done["issues"])})


def register(sub, common) -> None:
    group = sub.add_parser("freight", help="freight quote requests to forwarders")
    cmds = group.add_subparsers(dest="freight_command", required=True)
    p = cmds.add_parser("request", parents=[common],
                        help="build a freight quote request sheet (draft, or numbered with --final)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--forwarder", required=True, help="the forwarder's contact id")
    p.add_argument("--equipment", required=True,
                   help="road: FTL or LTL; sea: 20GP, 40GP, 40HC or LCL")
    p.add_argument("--insurance", action="store_true", help="ask the forwarder to quote cargo insurance")
    p.add_argument("--reply-by", dest="reply_by", required=True, help="the date the forwarder should reply by, YYYY-MM-DD")
    p.add_argument("--order-date", dest="order_date",
                   help="the date the order would be placed, YYYY-MM-DD (default today); ready dates count from it")
    p.add_argument("--dangerous", help="dangerous goods, in words (default: none declared)")
    p.add_argument("--lang", default="en", help="en, tr or ru, or two such as tr,en (default en)")
    p.add_argument("--final", action="store_true", help="number the request (without it the sheet is a draft)")
    p.add_argument("--new-number", dest="new_number", action="store_true",
                   help="with --final: ask the forwarder again with changed content under a new number")
    p.add_argument("--date", help="the issue date, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_request)
    p = cmds.add_parser("record", parents=[common], help="record a forwarder's reply (a JSON file) to a freight request")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--file", required=True, help="the reply as a JSON file (request, received, source, currency, items, ...)")
    p.set_defaults(func=_cmd_record)
    p = cmds.add_parser("other", parents=[common],
                        help="enter an amount for one item from another source (an insurer, a tariff)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--item", required=True, help="export_clearance, main_carriage, insurance, unloading_at_destination "
                   "or import_clearance")
    p.add_argument("--amount", required=True, help="the amount as a plain decimal such as 120.00")
    p.add_argument("--currency", required=True, help="the currency of the amount, such as USD")
    p.add_argument("--source", required=True, help="where the amount comes from, in words")
    p.set_defaults(func=_cmd_other)
    p = cmds.add_parser("place", parents=[common], help="say which item a reply's extra charge belongs to")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--reply", required=True, help="the reply id, such as draft-fwd-y-FTL_1")
    p.add_argument("--charge", required=True, help="the charge's name as in the reply")
    p.add_argument("--on", required=True, help="one of the five items, or outside (listed, never added)")
    p.set_defaults(func=_cmd_place)
    p = cmds.add_parser("compare", parents=[common],
                        help="compare the forwarders' current replies (a recommendation, not an award)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--rates", help="a rate table saved by fx fetch or fx import (needed for other currencies)")
    p.add_argument("--order-date", dest="order_date", help="the date the order would be placed, YYYY-MM-DD (default today)")
    p.add_argument("--as-of", dest="as_of", help="the comparison date, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_compare)
    p = cmds.add_parser("award", parents=[common],
                        help="record your forwarder choice and write the five cost items into the landed input")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--forwarder", required=True, help="the forwarder's contact id")
    p.add_argument("--reply", help="the reply id, when the forwarder has more than one current answer")
    p.add_argument("--rates", help="a rate table saved by fx fetch or fx import (needed for other currencies)")
    p.add_argument("--as-of", dest="as_of", help="the comparison date, YYYY-MM-DD (default today)")
    p.add_argument("--order-date", dest="order_date", help="the date the order would be placed, YYYY-MM-DD (default today)")
    p.add_argument("--prefer-other", dest="prefer_other", action="append",
                   help="an item (such as insurance) where the other source wins over the forwarder; repeat or use commas")
    p.add_argument("--force", action="store_true", help="replace an award or landed costs already written")
    p.set_defaults(func=_cmd_award)
