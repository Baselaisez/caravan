"""The ``contacts`` command group: the user's suppliers and forwarders."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from . import contacts, io_utf8
from .cliutil import _Blocked, _emit


def _cmd_add(args) -> int:
    try:
        raw = io_utf8.read_json(Path(args.file))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (args.file, exc))
    try:
        c = contacts.from_dict(raw)
        contacts.add(Path(args.data), c, force=args.force)
    except contacts.ContactError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({"added": c.id, "role": c.role, "file": str((Path(args.data) / "contacts.json").resolve()),
                  "warnings": []})


def _cmd_list(args) -> int:
    try:
        found = contacts.load(Path(args.data))
    except contacts.ContactError as exc:
        raise _Blocked(exc.code, str(exc))
    rows = [dataclasses.asdict(found[k]) for k in sorted(found) if args.role in (None, found[k].role)]
    return _emit({"contacts": rows, "warnings": []})


def register(sub, common) -> None:
    group = sub.add_parser("contacts", help="your suppliers and forwarders")
    cmds = group.add_subparsers(dest="contacts_command", required=True)
    p = cmds.add_parser("add", parents=[common], help="add a supplier or forwarder from a JSON file")
    p.add_argument("--file", required=True, help="a JSON object: id, role, name, address_lines, country, ...")
    p.add_argument("--force", action="store_true", help="replace the contact with the same id")
    p.set_defaults(func=_cmd_add)
    p = cmds.add_parser("list", parents=[common], help="list the contacts")
    p.add_argument("--role", choices=contacts.ROLES, help="only suppliers or only forwarders")
    p.set_defaults(func=_cmd_list)
