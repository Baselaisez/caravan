"""The ``lists`` command group: fetch, import and show the local sanctions-list indexes."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from . import fetch, lists
from .cliutil import TOKEN_CHARS, _Blocked, _dicts, _emit, _secret
from .issues import Issue

EU_LINK = "https://webgate.ec.europa.eu/fsd/fsf"
EU_NOT_CHECKED = "EU list: not checked (no token)"
EU_HELP = ("the EU list needs your own EU FSF token: save it in a file and run lists fetch eu --eu-token-file PATH "
           "(or set CARAVAN_EU_TOKEN); get one at " + EU_LINK)


def _eu_token(args) -> Optional[str]:
    """The EU FSF token from --eu-token-file or CARAVAN_EU_TOKEN: the first non-empty line, refused (never echoed) when
    it holds a character a token cannot have."""
    path = getattr(args, "eu_token_file", None)
    if path:
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise _Blocked("E_INPUT_INVALID", 'the token file "%s" cannot be read: %s' % (path, exc.__class__.__name__))
        return _secret(text, 'the token in "%s"' % path, TOKEN_CHARS)
    env = os.environ.get("CARAVAN_EU_TOKEN", "")
    if not env.strip():
        return None
    return _secret(env, "the token in CARAVAN_EU_TOKEN", TOKEN_CHARS)


def _manual(kind: str, data: Path) -> dict:
    """Where to download the list by hand. The file goes wherever the browser saves it; it is never put in the
    data folder, which holds only the index."""
    src = fetch.source(lists.SOURCE_KEY[kind])
    url = EU_LINK if kind == "eu" else src["url"]
    then = "lists import %s <the file you downloaded>" % kind
    where = "download the full XML list from %s with your FSF account" % url if kind == "eu" else "download %s in your browser" % url
    return {"url": url, "then": then,
            "instructions": "%s (it goes to your Downloads folder), then run: %s" % (where, then)}


def _result(kind: str, path: Path, index: lists.Index) -> dict:
    return {"list": kind, "state": "indexed", "entries": len(index.entries), "source_date": index.source_date,
            "retrieved_at": index.retrieved_at, "origin": index.origin, "credit": index.credit,
            "skipped": index.skipped, "index_file": str(path)}


def _index(kind: str, raw: Path, data: Path, delete_raw: bool = True, imported: bool = False) -> dict:
    path = lists.build_index(kind, raw, data, delete_raw=delete_raw, imported=imported)
    return _result(kind, path, lists.read_index(kind, data))


def _date_warnings(kind: str, data: Path, now: datetime) -> List[Issue]:
    """What a freshly written index's own date says: W_LIST_STALE (dated more than 30 days ago; it still counts) or
    W_LIST_OUTDATED (more than 90 days, or an imported list with no date; it will not count as checked)."""
    said = lists.source_check(lists.read_index(kind, data), now)
    if said is None:
        return []
    if said[0] == "warn":
        return [Issue("W_LIST_STALE", "warning", said[1])]
    return [Issue("W_LIST_OUTDATED", "warning", "the %s list was indexed, but a buyer screen will say \"%s\""
                  % (kind.upper(), said[1]))]


def _fetch_one(kind: str, data: Path, token: Optional[str]):
    """(result, error) for one list; exactly one of them is set."""
    src = fetch.source(lists.SOURCE_KEY[kind])
    if kind == "eu":
        if not token:
            return {"list": "eu", "state": "not checked", "message": EU_NOT_CHECKED, "link": EU_LINK,
                    "help": EU_HELP}, None
        url = fetch.build_url("eu", token=token)
    else:
        url = fetch.build_url(lists.SOURCE_KEY[kind])
    raw = data / "lists" / "_download" / ("%s.%s" % (kind, "zip" if src["format"] == "zip" else "xml"))
    try:
        fetch.download(url, raw, max_bytes=src["max_bytes"], redirect_hosts=tuple(src["redirect_hosts"]),
                       secret_params=tuple(src.get("secret_params", ())))
    except fetch.FetchError as exc:
        _cleanup(raw)
        _cleanup(raw.parent)
        return None, ("E_FETCH_FAILED", "the %s list could not be downloaded: %s" % (kind.upper(), exc), kind)
    try:
        result = _index(kind, raw, data)
    except lists.ListInvalid as exc:
        _cleanup(raw)
        _cleanup(raw.parent)
        return None, ("E_LIST_INVALID", "the downloaded %s file is not a usable list: %s" % (kind.upper(), exc), kind)
    except lists.IndexWriteFailed as exc:
        _cleanup(raw)
        _cleanup(raw.parent)
        return None, ("E_INDEX_WRITE_FAILED", str(exc), kind)
    _cleanup(raw.parent)
    return result, None


def _cleanup(path: Path) -> None:
    """Remove a leftover download (and its meta file), or the then-empty download folder."""
    try:
        if path.is_dir():
            path.rmdir()
        else:
            for p in (path, path.with_name(path.name + ".meta.json")):
                if p.exists():
                    p.unlink()
    except OSError:
        pass


def _skipped_warnings(results: List[dict]) -> List[Issue]:
    return [Issue("W_LIST_ENTRIES_SKIPPED", "warning",
                  "%d record(s) of the %s list had no name and were skipped; a party on them cannot be found by name"
                  % (r["skipped"], r["list"].upper())) for r in results if r.get("skipped")]


def _cmd_fetch(args) -> int:
    data = Path(args.data)
    kinds = list(lists.KINDS) if args.which == "all" else [args.which]
    token = _eu_token(args) if "eu" in kinds else None
    results, errors, manuals = [], [], {}
    for kind in kinds:
        result, err = _fetch_one(kind, data, token)
        if err:
            errors.append(Issue(err[0], "error", err[1]))
            manuals[kind] = _manual(kind, data)
            results.append({"list": kind, "state": "failed"})
        else:
            results.append(result)
    now = datetime.now(timezone.utc)
    dated = [w for r in results if r.get("state") == "indexed" for w in _date_warnings(r["list"], data, now)]
    out = {"lists": results, "errors": _dicts(errors), "warnings": _dicts(_skipped_warnings(results) + dated)}
    if len(manuals) == 1:
        out["manual"] = next(iter(manuals.values()))
    elif manuals:
        out["manual"] = manuals
    return _emit(out, 2 if errors else 0)


def _cmd_import(args) -> int:
    path = Path(args.file)
    if not path.is_file():
        raise _Blocked("E_INPUT_INVALID", '"%s" does not exist' % args.file)
    data = Path(args.data)
    try:
        result = _index(args.kind, path, data, delete_raw=False, imported=True)
    except lists.ListInvalid as exc:
        raise _Blocked("E_LIST_INVALID", '"%s" is not a usable %s list file: %s' % (args.file, args.kind.upper(), exc))
    except lists.IndexWriteFailed as exc:
        raise _Blocked("E_INDEX_WRITE_FAILED", str(exc))
    result["raw_deleted"] = False
    result["note"] = "your file was left where it was; Caravan keeps only the index"
    now = datetime.now(timezone.utc)
    warnings = _skipped_warnings([result])
    age = lists.checked_age(lists.read_index(args.kind, data), now)
    if age > lists.MAX_AGE:
        warnings.append(Issue("W_LIST_FILE_OLD", "warning", '"%s" was saved %d hours ago (its file time is taken as the '
                              "day you downloaded it), more than 24 hours: the %s list counts as stale, the same as an "
                              "old fetch. Download a current copy and import it again"
                              % (path.name, age.total_seconds() // 3600, args.kind.upper())))
    warnings += _date_warnings(args.kind, data, now)
    return _emit({"lists": [result], "errors": [], "warnings": _dicts(warnings)})


def _status_one(kind: str, data: Path, now: datetime) -> dict:
    try:
        index = lists.read_index(kind, data)
    except lists.NotFetched:
        row = {"list": kind, "state": "not fetched"}
        if kind == "eu":
            row["note"] = EU_NOT_CHECKED + "; " + EU_HELP
        return row
    except lists.ListInvalid as exc:
        return {"list": kind, "state": "unreadable", "note": str(exc)}
    try:
        age = lists.checked_age(index, now)
    except lists.ListInvalid as exc:
        return {"list": kind, "state": "unreadable", "note": str(exc)}
    row = {"list": kind, "state": "stale" if age > lists.MAX_AGE else "fresh", "entries": len(index.entries),
           "skipped": index.skipped, "source_date": index.source_date, "retrieved_at": index.retrieved_at,
           "origin": index.origin, "age_hours": round(age.total_seconds() / 3600, 1), "credit": index.credit}
    said = lists.source_check(index, now)
    if said is not None and said[0] == "old":
        row["state"] = "outdated"  # a buyer screen does not count it as checked, however recently it was retrieved
        row["note"] = said[1]
    elif said is not None:
        row["warning"] = said[1]
    return row


def _cmd_status(args) -> int:
    now = datetime.now(timezone.utc)
    rows = [_status_one(k, Path(args.data), now) for k in lists.KINDS]
    warnings = [Issue("W_LIST_STALE", "warning", r["warning"]) for r in rows if r.get("warning")]
    warnings += [Issue("W_LIST_OUTDATED", "warning", "%s: %s" % (r["list"].upper(), r["note"])) for r in rows
                 if r.get("state") == "outdated"]
    # a damaged index is named and the command exits 2, after showing every list's status
    errors = [Issue("E_LIST_INDEX_INVALID", "error", r["note"]) for r in rows if r.get("state") == "unreadable"]
    return _emit({"lists": rows, "errors": _dicts(errors), "warnings": _dicts(warnings)}, 2 if errors else 0)


def register(sub, common) -> None:
    group = sub.add_parser("lists", help="sanctions lists (UN, OFAC, EU, UK) kept as a local index")
    cmds = group.add_subparsers(dest="lists_command", required=True)
    p = cmds.add_parser("fetch", parents=[common], help="download the list(s) and index them on this computer")
    p.add_argument("which", nargs="?", default="all", choices=lists.KINDS + ("all",))
    p.add_argument("--eu-token-file", help="a file holding your own EU FSF token (or set CARAVAN_EU_TOKEN)")
    p.set_defaults(func=_cmd_fetch)
    p = cmds.add_parser("import", parents=[common], help="index a list file you downloaded yourself")
    p.add_argument("kind", choices=lists.KINDS)
    p.add_argument("file")
    p.set_defaults(func=_cmd_import)
    cmds.add_parser("status", parents=[common], help="each list's source date and age").set_defaults(func=_cmd_status)
