"""The ``hs`` command group: check a code, suggest codes for a description, remember a classification."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import List, Optional

from . import hscode, io_utf8, packs
from .cliutil import _Blocked, _dicts, _emit
from .issues import Issue

_CHILDREN_MAX = 50


def _country(args, required: bool) -> Optional[str]:
    """--country, else the company profile's country (loaded the way every other command loads it)."""
    if args.country:
        return args.country
    if not required and not (Path(args.data) / "company.json").exists():
        return None
    from . import cli  # late: cli imports this module
    return cli._load_profile(Path(args.data)).country


def _pack(country: Optional[str], data: Path) -> Optional[packs.Pack]:
    if country is None:
        return None
    try:
        return packs.load_pack(country, data)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "pack %s cannot be loaded: %s" % (country, exc))


def _no_codes(country: str, pack: Optional[packs.Pack]) -> Issue:
    cc = country.lower()
    if pack is None:
        text = ("there is no country pack for %s, so no national code list; with a pack, `pack build-codes %s "
                "<file>` builds it from the official file" % (country.upper(), cc))
    else:
        text = "the %s pack has no national code list; run `pack build-codes %s <file>`" % (pack.country, cc)
        raw = io_utf8.read_json(pack.path / "pack.json") if (pack.path / "pack.json").is_file() else {}
        build = raw.get("codes_build") if isinstance(raw, dict) else None
        if isinstance(build, dict) and build.get("source"):
            text += " with the official file from %s" % build["source"]
    return Issue("W_NO_CODES", "warning", text)


def _chpl_warning(match: dict) -> Issue:
    if match["partial"]:
        head = "this code is possibly on the Common High Priority List (tier %s, subheading %s, depending on the " \
               "subheading)" % (match["tier"], match["code"])
    else:
        head = "this code is on the Common High Priority List (tier %s, subheading %s)" % (match["tier"], match["code"])
    return Issue("W_CHPL", "warning", head + "; goods on it need extra care for Russia and Belarus related "
                 "trade. Check before you ship; this is not legal advice.")


def _normalised(text: str) -> str:
    try:
        return hscode.normalize(text)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))


def _cmd_check(args) -> int:
    digits = _normalised(args.code)
    country = _country(args, required=True)
    data = Path(args.data)
    pack = _pack(country, data)
    codes = pack.codes() if pack is not None else {}
    warnings: List[Issue] = []
    hs6 = hscode.to_hs6(digits)
    national = None
    children: List[dict] = []
    if codes:
        if digits in codes:
            national = {"code": digits, "description": codes[digits]}
        prefix = hs6 or digits
        children = [{"code": c, "description": d} for c, d in sorted(codes.items()) if c.startswith(prefix)]
        children = children[:_CHILDREN_MAX]
    else:
        warnings.append(_no_codes(country, pack))
    match = hscode.chpl_match(digits)
    if match is not None:
        warnings.append(_chpl_warning(match))
    return _emit({"normalized": digits, "hs6": hs6, "country": country.upper(), "national": national,
                  "children": children, "chpl": match, "warnings": _dicts(warnings)})


def _cmd_suggest(args) -> int:
    data = Path(args.data)
    country = _country(args, required=False)
    pack = _pack(country, data)
    warnings: List[Issue] = []
    if country is not None and not (pack is not None and pack.codes()):
        warnings.append(_no_codes(country, pack))
    try:
        found = hscode.suggest(args.text, data, date.today(), pack, args.limit)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    return _emit({"text": args.text, "country": country.upper() if country else None,
                  "candidates": [{"code": c.code, "score": round(c.score, 4), "reasons": c.reasons,
                                  "origin": c.origin} for c in found],
                  "warnings": _dicts(warnings)})


def _cmd_record(args) -> int:
    digits = _normalised(args.code)
    try:
        hscode.record(Path(args.data), args.description, digits, date.today())
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    return _emit({"code": digits, "description": " ".join(args.description.split()),
                  "date": date.today().isoformat()})


def _positive(value: str) -> int:
    n = int(value)
    if n < 1:
        raise ValueError("must be 1 or more")
    return n


def register(sub, common) -> None:
    group = sub.add_parser("hs", help="HS codes: check, suggest, remember")
    cmds = group.add_subparsers(dest="hs_command", required=True)
    p = cmds.add_parser("check", parents=[common], help="normalise a code and look it up")
    p.add_argument("code")
    p.add_argument("--country", help="two-letter country (default: the profile's)")
    p.set_defaults(func=_cmd_check)
    p = cmds.add_parser("suggest", parents=[common], help="codes for a description")
    p.add_argument("text")
    p.add_argument("--country")
    p.add_argument("--limit", type=_positive, default=5)
    p.set_defaults(func=_cmd_suggest)
    p = cmds.add_parser("record", parents=[common], help="remember how a description was classified")
    p.add_argument("code")
    p.add_argument("description")
    p.set_defaults(func=_cmd_record)
