"""The ``controls`` command group (Task 30): import a control list, its age, and the first-pass screen of a shipment."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import controls, packs, seller, shipment
from .cliutil import _Blocked, _emit, parse_day, parse_langs
from .freight import held


def _day(value, name):
    return parse_day(value, name) if value else datetime.date.today()


def _cmd_import(args) -> int:
    data_dir = Path(args.data)
    try:
        out = controls.import_list(data_dir, Path(args.file), args.list, args.source,
                                   parse_day(args.published, "--published"), _day(args.today, "--today"))
    except controls.ControlsError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(out)


def _cmd_status(args) -> int:
    try:
        out = controls.status(Path(args.data), _day(args.as_of, "--as-of"))
    except controls.ControlsError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(out)


def _cmd_screen(args) -> int:
    data_dir = Path(args.data)
    as_of = _day(args.as_of, "--as-of")
    lang = parse_langs(args.lang)[0]
    try:
        s = shipment.load(data_dir, args.shipment)
        origin = seller.origin_pack(data_dir)
        with held(data_dir, s.id):
            out = controls.screen(data_dir, s, as_of, origin, lang)
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    except controls.ControlsError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("controls", help="dual-use control lists you import, and a first-pass screen of a shipment")
    cmds = group.add_subparsers(dest="controls_command", required=True)
    p = cmds.add_parser("import", parents=[common], help="import a control list from CSV (entry,hs_codes,keywords,note; "
                                                         'codes and keywords separated by ";")')
    p.add_argument("file", help="the CSV file")
    p.add_argument("--list", required=True, help="the list's name")
    p.add_argument("--source", required=True, help="where the list was published (a URL)")
    p.add_argument("--published", required=True, help="the day the list was published, YYYY-MM-DD")
    p.add_argument("--today", help="the day of the import, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_import)
    p = cmds.add_parser("status", parents=[common], help="the age of each imported list; older than 90 days warns")
    p.add_argument("--as-of", help="the day to count from, YYYY-MM-DD (default today)")
    p.set_defaults(func=_cmd_status)
    p = cmds.add_parser("screen", parents=[common], help="screen each line against the imported lists and the CHPL, and "
                                                         "save controls.json in the shipment")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--as-of", help="the day of the screen, YYYY-MM-DD (default today)")
    p.add_argument("--lang", default="en", help="the words of the summary: en, tr or ru (default en)")
    p.set_defaults(func=_cmd_screen)
