"""The ``draft`` command group: fact blocks and the check of correspondence drafts (Task 22).

Caravan never sends a draft; it builds the facts a letter may carry and checks the finished text against them."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from . import contacts, drafts, freight, io_utf8, packs, receivables, shipment, sourcing, statuslog
from .cliutil import _Blocked, _dicts, _emit, parse_day
from .issues import Issue

_DRAFT_NAME = re.compile(r"([a-z_]+)-(\d{4}-\d{2}-\d{2})-([a-z]{2,3})\.md")
_ERRORS = (drafts.DraftError, shipment.ShipmentError, receivables.ReceivablesError, statuslog.StatusError,
           sourcing.SourcingError, freight.FreightError, contacts.ContactError)


def _extras(pairs) -> dict:
    out = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise _Blocked("E_INPUT_INVALID", "--extra must be key=value, got %r" % (pair,))
        if key in out:
            raise _Blocked("E_INPUT_INVALID", "--extra %s is given twice" % key)
        out[key] = value
    return out


def _cmd_facts(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    try:
        s = shipment.load(data_dir, args.shipment)
        block = drafts.facts(data_dir, s, args.kind, args.lang, as_of, _extras(args.extra))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    path = drafts.facts_path(data_dir, s.id, args.kind, as_of, args.lang)
    return _emit(dict(block, file=str(path)))


def _facts_file(data_dir, sid: str, draft: Path) -> Path:
    name = draft.name[:-3] if draft.suffix == ".md" else draft.stem
    for folder in (draft.parent, shipment.folder(data_dir, sid) / "drafts"):
        found = folder / (name + ".facts.json")
        if found.is_file():
            return found
    raise _Blocked("E_DRAFT_FACTS", "there is no fact block %s.facts.json for this draft; build it first with "
                   "draft facts" % name)


def _cmd_check(args) -> int:
    data_dir = Path(args.data)
    try:
        s = shipment.load(data_dir, args.shipment)
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    given = Path(args.file)
    draft = given if given.is_absolute() else shipment.folder(data_dir, s.id) / given
    if not draft.is_file():
        raise _Blocked("E_INPUT_INVALID", 'the draft "%s" does not exist' % draft)
    try:
        text = draft.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _Blocked("E_INPUT_INVALID", 'the draft "%s" cannot be read as UTF-8 text: %s' % (draft, exc))
    match = _DRAFT_NAME.fullmatch(draft.name)
    if match is None:
        raise _Blocked("E_INPUT_INVALID", 'a draft is named <kind>-<YYYY-MM-DD>-<lang>.md, as in "payment_reminder-2027-01-20-ru.md", '
                       "got %r" % draft.name)
    kind, day, lang = match.groups()
    facts_file = _facts_file(data_dir, s.id, draft)
    try:
        block = io_utf8.read_json(facts_file)
        if not isinstance(block, dict):
            raise TypeError("not an object")
        mine = (block.get("kind"), block.get("as_of"), block.get("lang"))
    except (OSError, ValueError, TypeError) as exc:
        raise _Blocked("E_DRAFT_FACTS", 'the fact block "%s" cannot be read: %s' % (facts_file.name, exc))
    if mine != (kind, day, lang):
        raise _Blocked("E_DRAFT_FACTS", 'the fact block "%s" is for %s, not for the draft %s' % (facts_file.name, mine, draft.name))
    try:
        block = drafts.rebuild(data_dir, s, block)  # the reader comes from the kind, never from a file on disk
        audience = block["audience"]
        issues = drafts.check(text, block, drafts.secrets(data_dir, s, audience))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    except _ERRORS as exc:
        raise _Blocked(exc.code, str(exc))
    failed = [i for i in issues if i.severity == "error"]
    out = {"shipment": s.id, "file": str(draft), "facts": str(facts_file), "audience": audience, "ok": not failed,
           "issues": _dicts(issues)}
    return _emit(out, 2 if failed else 0)


def register(sub, common) -> None:
    group = sub.add_parser("draft", help="fact blocks and the figure check of correspondence drafts")
    cmds = group.add_subparsers(dest="draft_command", required=True)
    p = cmds.add_parser("facts", parents=[common], help="build the fact block a draft may use")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--kind", required=True, help="one of %s" % ", ".join(drafts.KINDS))
    p.add_argument("--lang", required=True, help="the draft's language, a code such as en, tr, ru or sw")
    p.add_argument("--as-of", help="the date of the draft, YYYY-MM-DD (default today)")
    p.add_argument("--extra", action="append", metavar="KEY=VALUE",
                   help="a fact the user gives (repeat it); audience=forwarder and supplier=<id> steer a supplier follow-up")
    p.set_defaults(func=_cmd_facts)
    p = cmds.add_parser("check", parents=[common], help="check a finished draft against its fact block")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--file", required=True, help="the draft, drafts/<kind>-<date>-<lang>.md in the shipment folder")
    p.set_defaults(func=_cmd_check)
