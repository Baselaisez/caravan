"""The ``requirements`` command group (Task 29): product requirements by destination pack."""
from __future__ import annotations

import datetime
from pathlib import Path

from . import io_utf8, packs, requirements, shipment
from .cliutil import _Blocked, _emit, parse_day, parse_langs
from .freight import held


def _cmd_show(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    lang = parse_langs(args.lang)[0]
    try:
        s = shipment.load(data_dir, args.shipment)
        with held(data_dir, s.id):
            out = requirements.build(data_dir, s, as_of, lang)
            io_utf8.atomic_write_json(shipment.folder(data_dir, s.id) / requirements.FILE_NAME, out)
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("requirements", help="what the destination pack records for each line: certificates, label "
                                                "language, marking")
    cmds = group.add_subparsers(dest="requirements_command", required=True)
    p = cmds.add_parser("show", parents=[common], help="list the requirement rows the destination pack records per line "
                                                      "and save requirements.json in the shipment")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--as-of", help="the day of the check, YYYY-MM-DD (default today); a row checked more than 12 months "
                                   "before it is marked stale")
    p.add_argument("--lang", default="en", help="the words of the summary: en, tr or ru (default en)")
    p.set_defaults(func=_cmd_show)
