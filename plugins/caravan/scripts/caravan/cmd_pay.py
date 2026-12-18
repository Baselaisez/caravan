"""The ``pay`` command group: payment terms, the documents date and the payments the user records (Task 20a).

Caravan records what the user tells it; it never collects, presents or moves money."""
from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import fx, io_utf8, money, packs, receivables, shipment, sheets, statuslog
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs, parse_whole
from .issues import Issue

_ERRORS = (receivables.ReceivablesError, shipment.ShipmentError, statuslog.StatusError)


def _parts_json(parts) -> list:
    return [{"part": p.part, "percent": format(p.percent, "f"), "due": p.due} for p in parts]


def _read(path: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (path, exc))


def _proceeds_json(b: dict) -> dict:
    keep = ("invoice", "status", "start", "deadline", "days_left", "text", "days", "counted_from", "to_confirm")
    out = {k: b[k] for k in keep if k in b}
    out["rule_text"] = b["rule_text"]
    return out


def _cmd_terms(args) -> int:
    data_dir = Path(args.data)
    parts_data = _read(args.file)
    try:
        parts = receivables.parse_terms(parts_data)
        warnings = []
        amounts = None
        if args.invoice is not None:
            linked, _ = receivables.invoices(shipment.load(data_dir, args.shipment))
            match = next((i for i in linked if i.number == args.invoice), None)
            if match is None:
                warnings.append(Issue("W_INVOICE_NOT_LINKED", "warning", "no linked commercial invoice has the number "
                                      "%r yet; the terms are saved and apply once it is linked" % args.invoice))
            else:
                amounts = receivables.split(match.total_minor, parts)
        path = receivables.save_terms(data_dir, args.shipment, args.invoice, parts)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    out = {"shipment": args.shipment, "invoice": args.invoice, "scope": "invoice" if args.invoice else "default",
           "parts": _parts_json(parts), "file": str(path), "warnings": _dicts(warnings)}
    if amounts is not None:
        out["amounts_minor"] = amounts
    return _emit(out)


def _cmd_documents(args) -> int:
    data_dir = Path(args.data)
    on = parse_day(args.on, "--on")
    try:
        warnings = receivables.set_documents_date(data_dir, args.shipment, on)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": args.shipment, "documents_date": on.isoformat(), "warnings": _dicts(warnings)})


def _cmd_record(args) -> int:
    data_dir = Path(args.data)
    on = parse_day(args.on, "--on")
    cancels = None if args.cancels is None else parse_whole(args.cancels, "--cancels")
    if cancels is None and (args.invoice is None or args.part is None or args.amount is None or args.currency is None):
        raise _Blocked("E_INPUT_INVALID", "a payment needs --invoice, --part, --amount and --currency (only a correction "
                       "with --cancels may leave them out)")
    part = None if args.part is None else parse_whole(args.part, "--part")
    try:
        payment, issues = receivables.record_payment(
            data_dir, args.shipment, on, args.amount, args.currency, args.invoice, part, charges=args.charges,
            reference=args.reference, cancels=cancels)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    shown = receivables.payment_to_dict(payment)
    shown["amount"] = money.format_minor(payment.amount_minor, payment.currency, "en")
    return _emit({"shipment": args.shipment, "payment": shown, "warnings": _dicts(issues)})


def _cmd_status(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang)
    shift = None
    if args.shift is not None:
        try:
            shift = Decimal(args.shift)
            if not shift.is_finite() or not (0 < shift <= 100):
                raise InvalidOperation
        except InvalidOperation:
            raise _Blocked("E_INPUT_INVALID", "--shift must be a percent above 0 and up to 100, got %r" % (args.shift,))
    table = None
    if args.rates:
        try:
            table = fx.load_table(args.rates)
        except fx.RateFileInvalid as exc:
            raise _Blocked("E_RATE_FILE_INVALID", str(exc))
    try:
        s = shipment.load(data_dir, args.shipment)
        home, unreadable = receivables.home_currency_issues(data_dir)
        if table is None:
            table = receivables.pick_table(data_dir, s, as_of, home)
        result = receivables.status(data_dir, s, as_of, table, home, shift)
        result["issues"] = unreadable + list(result["issues"])
        errors = [i for i in result["issues"] if i.severity == "error"]
        if errors:
            raise _Blocked(errors[0].code, "; ".join(i.message for i in errors))
        try:  # a workings sheet: no brand, and nothing goes to documents/
            html, xlsx = sheets.write(receivables.sheet(result, s, langs, as_of), None, data_dir / "workings",
                                      "receivables-%s-%s" % (s.id, as_of.isoformat()))
        except sheets.SheetError as exc:
            raise _Blocked("E_SHEET_INVALID", str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": s.id, "as_of": as_of.isoformat(), "parts": result["parts"], "totals": result["totals"],
                  "exposure": result["exposure"], "proceeds": [_proceeds_json(b) for b in result["proceeds"]], "sheet": {"html": str(html), "xlsx": str(xlsx)},
                  "warnings": _dicts(result["issues"])})


def register(sub, common) -> None:
    group = sub.add_parser("pay", help="payment terms and the payments log of a shipment")
    cmds = group.add_subparsers(dest="pay_command", required=True)
    p = cmds.add_parser("terms", parents=[common], help="set the payment parts of a shipment, or of one invoice")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--invoice", help="the invoice number (leave out: the shipment's terms, which every invoice inherits)")
    p.add_argument("--file", required=True, help="the parts as JSON: [{\"percent\": \"30\", \"due\": \"before_shipment\"}, ...]")
    p.set_defaults(func=_cmd_terms)
    p = cmds.add_parser("documents", parents=[common], help="record the date the documents were handed over")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--on", required=True, help="the documents date, YYYY-MM-DD")
    p.set_defaults(func=_cmd_documents)
    p = cmds.add_parser("record", parents=[common], help="record a payment (a wrong one is cancelled by a new entry)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--invoice", help="the invoice number")
    p.add_argument("--part", help="the number of the part it pays, from 1")
    p.add_argument("--on", required=True, help="the date received, YYYY-MM-DD (with --cancels: the day of the correction)")
    p.add_argument("--amount", help="the amount received, such as 8352.00")
    p.add_argument("--currency", help="its currency; it must be the invoice's")
    p.add_argument("--charges", help="bank charges kept from it, if known (not counted as received)")
    p.add_argument("--reference", help="the bank's reference or a note")
    p.add_argument("--cancels", help="the number of an earlier entry this one takes back")
    p.set_defaults(func=_cmd_record)
    p = cmds.add_parser("status", parents=[common], help="what is owed, ageing and exposure in the home currency")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--as-of", help="the day to age the amounts at, YYYY-MM-DD (default today)")
    p.add_argument("--rates", help="a saved rate table for the exposure (default: the newest saved one on or before --as-of)")
    p.add_argument("--shift", help="also show the exposure if the rate moves by this percent, both ways")
    p.add_argument("--lang", default="en", help="sheet language, one or two of en, tr, ru (default en)")
    p.set_defaults(func=_cmd_status)
