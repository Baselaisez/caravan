"""The ``contract`` command group: the sales-contract draft for legal review (Task 25)."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import cli, contract, freight, docmodel, packs, receivables, seller, sheets, shipment
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs


def _cmd_build(args) -> int:
    data_dir = Path(args.data)
    issue = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    requested = parse_langs(args.lang) if args.lang else None
    profile = cli._load_profile(data_dir)
    try:
        doc = docmodel.load_doc_input(Path(args.proforma))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _Blocked("E_INPUT_INVALID", 'the proforma "%s" cannot be read as a document: %s' % (args.proforma, exc))
    langs = requested or [x for x in doc.langs if x in ("en", "tr", "ru")] or ["en"]
    try:
        with freight.held(data_dir, args.shipment):  # the reads and the write, as one step
            s = shipment.load(data_dir, args.shipment)
            number = contract.final_number(data_dir, doc, cli._content_hash(args.proforma))
            contract.check_matches(doc, s)
            terms = receivables.terms_for(data_dir, s.id, None)
            origin = seller.origin_pack(data_dir)
            destination = packs.load_pack(s.destination, data_dir)
            sheet, warnings = contract.contract_sheet(doc, docmodel.compute_totals(doc), profile, s, terms, langs, origin,
                                                      destination, args.exclude_cisg, args.law, args.disputes, issue,
                                                      number=number)
            try:
                html, xlsx = sheets.write(sheet, profile, shipment.folder(data_dir, s.id) / "contract", contract.stem(number))
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except (contract.ContractError, shipment.ShipmentError, receivables.ReceivablesError) as exc:
        raise _Blocked(exc.code, str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "a country pack cannot be loaded: %s" % exc)
    return _emit({"shipment": s.id, "number": number, "html": str(html), "xlsx": str(xlsx), "warnings": _dicts(warnings)})


def register(sub, common) -> None:
    group = sub.add_parser("contract", help="the sales-contract draft, for legal review")
    cmds = group.add_subparsers(dest="contract_command", required=True)
    p = cmds.add_parser("build", parents=[common], help="a draft from a final proforma; never a signed contract")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--proforma", required=True, help="the final proforma's input file")
    p.add_argument("--lang", help="one or two of en, tr, ru (default: the proforma's languages)")
    p.add_argument("--exclude-cisg", action="store_true", help="the parties exclude the CISG")
    p.add_argument("--law", help="the governing law, in the user's own words (Caravan never proposes one)")
    p.add_argument("--disputes", help="how disputes are settled, in the user's own words (Caravan never proposes one)")
    p.add_argument("--as-of", help="the draft's date, YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_build)
