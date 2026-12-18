"""The ``shipment`` command group: the folder of one deal (later tasks add subcommands)."""
from __future__ import annotations

import dataclasses
import datetime
from pathlib import Path

from . import cli, contacts, docmodel, freight, io_utf8, packs, sheets, shipment, sourcing, statuslog, transport
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs, parse_whole
from .issues import Issue


def _shown(data_dir: Path, s: shipment.Shipment, warnings=None) -> dict:
    return {"shipment": shipment.to_dict(s), "folder": str(shipment.folder(data_dir, s.id).resolve()),
            "warnings": warnings or []}


def _read(path: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (path, exc))


def _cmd_new(args) -> int:
    data_dir = Path(args.data)
    if args.from_doc:
        source, kind = {"path": args.from_doc}, "doc"
    elif args.from_landed:
        source, kind = _read(args.from_landed), "landed"
    else:
        source, kind = _read(args.from_lines), "lines"
    overrides = {"rule": args.rule, "named_place": args.place, "mode": args.mode, "currency": args.currency,
                 "promised_date": args.promised}
    try:
        s = shipment.create(data_dir, args.id, source, kind, overrides)
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(_shown(data_dir, s))


def _cmd_show(args) -> int:
    data_dir = Path(args.data)
    try:
        s = shipment.load(data_dir, args.id)
        warnings = _dicts(shipment.stale_issues(s, shipment.load_award(data_dir, args.id), data_dir))
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(_shown(data_dir, s, warnings))


def _cmd_link(args) -> int:
    data_dir = Path(args.data)
    try:
        s = shipment.link_doc(data_dir, args.id, Path(args.doc))
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(_shown(data_dir, s))


def _cmd_loading(args) -> int:
    data_dir = Path(args.data)
    try:
        s = shipment.update(data_dir, args.id, lambda current: shipment.set_loading(current, args.line, args.place))
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(_shown(data_dir, s))


_ERRORS = (shipment.ShipmentError, contacts.ContactError, sourcing.SourcingError, freight.FreightError,
           transport.TransportError, statuslog.StatusError)


def _cmd_booking(args) -> int:
    data_dir = Path(args.data)
    issue = parse_day(args.date, "--date") if args.date else datetime.date.today()
    order = parse_day(args.order_date, "--order-date") if args.order_date else datetime.date.today()
    langs = parse_langs(args.lang)
    try:
        notify = transport.party_from_dict(_read(args.notify_file)) if args.notify_file else None
        marks = None if args.marks is None else transport.clean_text(args.marks, "--marks", multiline=True)
    except transport.TransportError as exc:
        raise _Blocked(exc.code, str(exc))
    profile = cli._load_profile(data_dir)
    try:
        with freight.held(data_dir, args.id):  # the reads and the writes, as one step
            s = shipment.load(data_dir, args.id)
            supplier_award = shipment.load_award(data_dir, s.id)
            freight_award = shipment.load_freight_award(data_dir, s.id)
            current, superseded = sourcing.current_replies(data_dir, s.id)
            refs, warnings = transport.document_references(s)
            sheet = transport.booking_sheet(s, profile, supplier_award, freight_award, contacts.load(data_dir),
                                            current + superseded, langs, issue, notify=notify, marks=marks,
                                            order_date=order, references=refs)
            warnings = warnings + shipment.stale_issues(s, supplier_award, data_dir)
            open_items = transport.to_confirm(sheet)
            if open_items:
                warnings.append(Issue("W_BOOKING_INCOMPLETE", "warning", "still to confirm on the sheet: %s"
                                      % ", ".join(open_items)))
            try:  # data for the forwarder, in the shipment folder; nothing goes to documents/
                html, xlsx = sheets.write(sheet, profile, shipment.folder(data_dir, s.id) / "sheets", "booking")
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": s.id, "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(warnings)})


def _cmd_log_add(args) -> int:
    data_dir = Path(args.data)
    on = parse_day(args.on, "--on")
    cancels = None if args.cancels is None else parse_whole(args.cancels, "--cancels")
    try:
        entry = statuslog.add(data_dir, args.id, args.event, on, place=args.place, note=args.note, ref=args.ref,
                              cancels=cancels)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": args.id, "entry": dataclasses.asdict(entry), "warnings": []})


def _cmd_log_show(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    try:
        with freight.held(data_dir, args.id):
            s = shipment.load(data_dir, args.id)
            entries = statuslog.load(data_dir, s.id)
        view = statuslog.view(entries, s.promised_date, as_of)
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    latest = view["latest"]
    return _emit({"shipment": s.id, "as_of": view["as_of"], "promised": view["promised"],
                  "latest": None if latest is None else dataclasses.asdict(latest), "days_since": view["days_since"],
                  "entries": view["entries"], "warnings": _dicts(view["issues"])})


def _cmd_kind(args) -> int:
    data_dir = Path(args.data)
    try:
        s = shipment.update(data_dir, args.id, lambda current: shipment.set_package_kind(current, args.line, args.kind))
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(_shown(data_dir, s))


def _load_doc(path: str):
    try:
        return docmodel.load_doc_input(Path(path))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as a document: %s' % (path, exc))


def _transport_sheet(args, stem: str, build) -> int:
    """The shared run of ``cmr``, ``bl`` and ``origin``: read and build under the folder lock, then write the two files to
    ``<shipment>/sheets/`` (never to documents/). ``build(s, profile, invoice, packing, langs, issue, supplier_award)``
    returns ``(sheet, warnings)``; nothing is written when it raises."""
    data_dir = Path(args.data)
    issue = parse_day(args.date, "--date") if args.date else datetime.date.today()
    langs = parse_langs(args.lang)
    packing = _load_doc(args.packing)
    invoice = _load_doc(args.invoice) if args.invoice else None
    profile = cli._load_profile(data_dir)
    try:
        with freight.held(data_dir, args.id):  # the reads and the writes, as one step
            s = shipment.load(data_dir, args.id)
            if invoice is None:
                invoice = transport.reference_document(s)  # the linked proforma: the sheet is then preliminary
            supplier_award = shipment.load_award(data_dir, s.id)
            sheet, warnings = build(s, profile, invoice, packing, langs, issue, supplier_award)
            warnings = list(transport.cross_check(s, invoice, packing)) + warnings
            warnings = [w for w in warnings if w.severity == "warning"]
            warnings += shipment.stale_issues(s, supplier_award, data_dir)
            open_items = transport.to_confirm(sheet)
            if open_items:
                warnings.append(Issue("W_TRANSPORT_INCOMPLETE", "warning", "still to confirm on the sheet: %s"
                                      % ", ".join(open_items)))
            try:  # data for its issuer, in the shipment folder; nothing goes to documents/
                html, xlsx = sheets.write(sheet, profile, shipment.folder(data_dir, s.id) / "sheets", stem)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"shipment": s.id, "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(warnings)})


def _cmd_cmr(args) -> int:
    def build(s, profile, invoice, packing, langs, issue, award):
        return transport.cmr_sheet(s, profile, invoice, packing, langs, issue, args.place_taken_over, args.taken_over_on,
                                   args.instructions, marks=args.marks, made_out_place=args.made_out_place,
                                   special_agreements=args.special_agreements), []
    return _transport_sheet(args, "cmr", build)


def _containers(values):
    out = []
    for text in values or []:
        number, _, seal = text.partition(":")
        out.append((number, seal or None))
    return out


def _cmd_bl(args) -> int:
    notify = None
    if args.notify_file:
        try:
            notify = transport.party_from_dict(_read(args.notify_file))
        except transport.TransportError as exc:
            raise _Blocked(exc.code, str(exc))

    def build(s, profile, invoice, packing, langs, issue, award):
        return transport.bl_sheet(s, profile, invoice, packing, langs, issue, args.consignee, args.port_loading,
                                  args.port_discharge, args.vessel, _containers(args.container), args.originals, notify,
                                  bill_type=args.bill_type, marks=args.marks, place_of_receipt=args.place_of_receipt,
                                  place_of_delivery=args.place_of_delivery, freight_terms=args.freight_terms), []
    return _transport_sheet(args, "bl", build)


def _cmd_origin(args) -> int:
    data_dir = Path(args.data)

    def build(s, profile, invoice, packing, langs, issue, award):
        try:  # the packs: the origin country's certificate text, and the destination's named agreements
            origin_pack = packs.load_pack(s.origin_country, data_dir)
            destination_pack = packs.load_pack(s.destination, data_dir)
        except packs.PackError as exc:
            raise _Blocked("E_PACK_INVALID", str(exc))
        sheet = transport.origin_sheet(s, profile, invoice, packing, award, origin_pack, langs, issue,
                                       destination_pack=destination_pack, marks=args.marks)
        return sheet, transport.origin_warnings(origin_pack, destination_pack, issue)
    return _transport_sheet(args, "origin", build)


def register(sub, common) -> None:
    group = sub.add_parser("shipment", help="the folder of one deal")
    cmds = group.add_subparsers(dest="shipment_command", required=True)
    p = cmds.add_parser("new", parents=[common], help="start a shipment folder from a document, a landed input or lines")
    p.add_argument("--id", required=True, help="the shipment id: letters, digits, - and _ (up to 40)")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-doc", dest="from_doc", help="a proforma or quotation JSON")
    src.add_argument("--from-landed", dest="from_landed", help="a landed-cost input JSON")
    src.add_argument("--from-lines", dest="from_lines", help="a JSON list of lines (or an object with 'lines')")
    p.add_argument("--rule", help="the Incoterms 2020 rule, such as CIP")
    p.add_argument("--place", help="the named place, such as Tashkent")
    p.add_argument("--mode", help="sea, road, rail, air or multimodal")
    p.add_argument("--currency", help="the shipment currency, such as USD")
    p.add_argument("--promised", help="the delivery date promised to the buyer, YYYY-MM-DD")
    p.set_defaults(func=_cmd_new)
    p = cmds.add_parser("show", parents=[common], help="show a shipment")
    p.add_argument("--id", required=True)
    p.set_defaults(func=_cmd_show)
    p = cmds.add_parser("link", parents=[common], help="link a document (such as the commercial invoice) to a shipment")
    p.add_argument("--id", required=True, help="the shipment id")
    p.add_argument("--doc", required=True, help="the document JSON to link")
    p.set_defaults(func=_cmd_link)
    p = cmds.add_parser("loading", parents=[common], help="set or clear where a line is loaded")
    p.add_argument("--id", required=True)
    p.add_argument("--line", required=True, type=int, help="the line number")
    p.add_argument("--place", help="the loading place (leave out to put the line back at the supplier)")
    p.set_defaults(func=_cmd_loading)
    p = cmds.add_parser("booking", parents=[common], help="build the booking data sheet for the awarded forwarder")
    p.add_argument("--id", required=True, help="the shipment id")
    p.add_argument("--lang", default="en", help="en, tr or ru, or two such as tr,en (default en)")
    p.add_argument("--notify-file", dest="notify_file", help="the notify party as JSON: name, address_lines, country")
    p.add_argument("--marks", help="marks and numbers, as written on the cartons")
    p.add_argument("--date", help="the issue date, YYYY-MM-DD (default today)")
    p.add_argument("--order-date", dest="order_date",
                   help="the date the order would be placed, YYYY-MM-DD (default today); ready dates count from it")
    p.set_defaults(func=_cmd_booking)
    p = cmds.add_parser("kind", parents=[common], help="set or clear the kind of package of a line (cartons, pallets, bags)")
    p.add_argument("--id", required=True)
    p.add_argument("--line", required=True, type=int, help="the line number")
    p.add_argument("--kind", help="the kind of package (leave out to clear it)")
    p.set_defaults(func=_cmd_kind)

    def sheet_args(p, what):
        p.add_argument("--id", required=True, help="the shipment id")
        p.add_argument("--packing", required=True, help="the packing list JSON")
        p.add_argument("--invoice", help="the commercial invoice JSON (leave out: the linked proforma, and the sheet is preliminary)")
        p.add_argument("--lang", default="en", help="en, tr or ru, or two such as tr,en (default en)")
        p.add_argument("--date", help="the issue date, YYYY-MM-DD (default today)")
        p.add_argument("--marks", help="marks and numbers, as written on the cartons")

    p = cmds.add_parser("cmr", parents=[common], help="build the CMR data sheet for the carrier (road)")
    sheet_args(p, "cmr")
    p.add_argument("--place-taken-over", dest="place_taken_over", required=True, help="where the carrier takes over the goods")
    p.add_argument("--taken-over-on", dest="taken_over_on", required=True, help="the date of taking over, YYYY-MM-DD")
    p.add_argument("--made-out-place", dest="made_out_place", help="where the note is made out (default: the place of taking over)")
    p.add_argument("--instructions", help="the sender's instructions, for example for customs")
    p.add_argument("--special-agreements", dest="special_agreements", help="special agreements, if any")
    p.set_defaults(func=_cmd_cmr)
    p = cmds.add_parser("bl", parents=[common], help="build the bill-of-lading shipping-instruction sheet (sea)")
    sheet_args(p, "bl")
    p.add_argument("--consignee", default="named", help="named, to_order or to_order_of_shipper (default named)")
    p.add_argument("--bill-type", dest="bill_type", default="bill_of_lading", help="bill_of_lading or sea_waybill")
    p.add_argument("--port-loading", dest="port_loading", required=True)
    p.add_argument("--port-discharge", dest="port_discharge", required=True)
    p.add_argument("--vessel", help="vessel and voyage, once booked")
    p.add_argument("--container", action="append", help="NUMBER or NUMBER:SEAL; repeat for each container")
    p.add_argument("--originals", type=int, help="the number of original bills (to confirm when left out)")
    p.add_argument("--notify-file", dest="notify_file", help="the notify party as JSON: name, address_lines, country")
    p.add_argument("--place-of-receipt", dest="place_of_receipt")
    p.add_argument("--place-of-delivery", dest="place_of_delivery")
    p.add_argument("--freight-terms", dest="freight_terms", help="prepaid or collect (default: from the Incoterms rule)")
    p.set_defaults(func=_cmd_bl)
    p = cmds.add_parser("origin", parents=[common], help="build the certificate-of-origin application data sheet")
    sheet_args(p, "origin")
    p.set_defaults(func=_cmd_origin)
    log = cmds.add_parser("log", help="the status log of a shipment (append-only)")
    log_cmds = log.add_subparsers(dest="log_command", required=True)
    p = log_cmds.add_parser("add", parents=[common], help="record an event (a wrong one is cancelled by a new entry)")
    p.add_argument("--id", required=True, help="the shipment id")
    p.add_argument("--event", required=True, help="%s, other, or cancel" % ", ".join(statuslog.STAGES))
    p.add_argument("--on", required=True, help="the date of the event, YYYY-MM-DD")
    p.add_argument("--place", help="where it happened")
    p.add_argument("--note", help="a note")
    p.add_argument("--ref", help="a reference: CMR number, container and seal number, bill-of-lading number")
    p.add_argument("--cancels", help="with --event cancel: the number of the earlier entry it takes back")
    p.set_defaults(func=_cmd_log_add)
    p = log_cmds.add_parser("show", parents=[common], help="the latest status, the days since it, and warnings")
    p.add_argument("--id", required=True, help="the shipment id")
    p.add_argument("--as-of", dest="as_of", help="the date to judge lateness and future dates from (default today)")
    p.set_defaults(func=_cmd_log_show)
