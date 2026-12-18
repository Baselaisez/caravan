"""The ``report`` command group: ``report market`` turns a ``market screen`` file into a checked report, ``report render``
re-renders a report file. ``publish`` (also used by ``buyer report``) checks first and writes the JSON, Markdown and
HTML only when the check passes."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Tuple

from . import io_utf8, msg, report
from .cliutil import _Blocked, _dicts, _emit
from .cmd_cost import _today
from .issues import Issue, errors

_PART = re.compile(r"^[A-Za-z0-9]{1,12}$")


def blocked(issues: List[Issue], warnings=()) -> int:
    return _emit({"errors": _dicts(issues), "warnings": list(warnings)}, 2)


def publish(rep: dict, json_path: Path, write_json: bool = True) -> Tuple[List[str], List[Issue]]:
    """Check ``rep``; if it passes write <stem>.md, <stem>.html and (unless told not to) <stem>.json. Returns the files
    written and the errors (no files when there are errors)."""
    issues = errors(report.check(rep))
    if issues:
        return [], issues
    rep = msg.localize(rep, rep["lang"])  # the saved JSON says the engine's messages in the report's language too
    md, html = report.render_markdown(rep), report.render_html(rep)  # all made before anything is written
    items = [(json_path.with_suffix(".md"), md), (json_path.with_suffix(".html"), html)]
    if write_json:
        items.append((json_path, json.dumps(rep, ensure_ascii=False, indent=2, default=io_utf8._default) + "\n"))
    try:
        io_utf8.atomic_write_set(items)  # one set: a failed write leaves the old files as they were
    except OSError as exc:
        raise _Blocked("E_WRITE_FAILED", "the report could not be written to \"%s\", and the files there are "
                       "unchanged: %s" % (json_path.parent, exc)) from None
    return [str(p) for p, _ in items], []


def _load(path_text: str, what: str):
    path = Path(path_text)
    try:
        obj = io_utf8.read_json(path)
    except (OSError, ValueError, RecursionError):
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as a %s JSON file' % (path_text, what)) from None
    if not isinstance(obj, dict):
        raise _Blocked("E_INPUT_INVALID", '"%s" is not a %s file (the top level is not an object)' % (path_text, what))
    return obj


def _cmd_market(args) -> int:
    today = _today(args.today)
    screen = _load(args.screen, "market screen")
    for key, pattern in (("reporter", _PART), ("origin", _PART), ("hs", re.compile(r"^\d{2,6}$"))):
        if not (isinstance(screen.get(key), str) and pattern.match(screen[key])):
            raise _Blocked("E_INPUT_INVALID", '"%s" is not a market screen result: %s is missing or not usable' % (args.screen, key))
    try:
        rep = report.market_report(screen, args.lang, today.isoformat())
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s": %s' % (args.screen, exc)) from None
    path = Path(args.data) / "reports" / ("market-%s-%s-%s-report.json" % (screen["reporter"], screen["hs"], today.isoformat()))
    files, issues = publish(rep, path)
    if issues:
        return blocked(issues)
    return _emit({"files": files, "verdict": rep["verdict"], "score": rep["score"], "title": rep["title"], "warnings": []})


def _cmd_render(args) -> int:
    rep = _load(args.report, "report")
    files, issues = publish(rep, Path(args.report), write_json=False)
    if issues:
        return blocked(issues)
    return _emit({"files": files, "verdict": rep.get("verdict"), "warnings": []})


def register(sub, common) -> None:
    group = sub.add_parser("report", help="build and render checked reports")
    cmds = group.add_subparsers(dest="report_command", required=True)
    p = cmds.add_parser("market", parents=[common], help="the market report from a market screen file")
    p.add_argument("screen", help="the file market screen wrote")
    p.add_argument("--lang", choices=report.LANGS, default="en")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_market)
    p = cmds.add_parser("render", parents=[common], help="render a report JSON file to Markdown and HTML beside it")
    p.add_argument("report")
    p.set_defaults(func=_cmd_render)
