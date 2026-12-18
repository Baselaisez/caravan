"""The ``history`` command group: what past final documents sold for, and the margin where the cost is known."""
from __future__ import annotations

from pathlib import Path

from . import history
from .cliutil import _dicts, _emit


def _cmd_show(args) -> int:
    shown = history.show(Path(args.data), args.buyer, args.sku)
    shown["warnings"] = _dicts(shown["warnings"])
    return _emit(shown)


def register(sub, common) -> None:
    group = sub.add_parser("history", help="price and margin history of final documents")
    cmds = group.add_subparsers(dest="history_command", required=True)
    p = cmds.add_parser("show", parents=[common], help="prices, unit costs and margins over time (internal, never for the buyer)")
    p.add_argument("--buyer", help="only this buyer's rows")
    p.add_argument("--sku", help="only this SKU")
    p.set_defaults(func=_cmd_show)
