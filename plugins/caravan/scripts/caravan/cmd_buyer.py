"""The ``buyer`` command group. ``buyer screen`` searches the local sanctions-list indexes on this computer; the
buyer's name is never put in a URL and nothing is fetched. ``buyer national`` only records the user's own check and
fetches nothing. ``buyer lei`` is the one command that goes online: it sends the company name and country to GLEIF's
public LEI register. A hit is a "possible match, check this", never a verdict;
a list that was read with no hit says "no match found in <list> dated <date>", never "clean"; a list that is stale or
not fetched is "not checked" and is never reported as "no match"."""
from __future__ import annotations

import re
import shutil
import tempfile
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from . import buyer, cmd_report, fetch, gleif, hscode, io_utf8, lists, msg, names, packs, report, seller
from .cliutil import _Blocked, _dicts, _emit
from .cmd_cost import _today
from .issues import Issue
from .lock import FileLock, LockTimeout

POSSIBLE = "possible match, check this"
# the user-facing name of each list; only the SDN part of OFAC is indexed, so it is never called just "OFAC"
LIST_NAMES = {"un": "UN Security Council Consolidated List", "ofac": "OFAC SDN", "eu": "EU Consolidated Financial Sanctions List",
              "uk": "UK Sanctions List"}
_COUNTRY = re.compile(r"^[A-Za-z]{2}$")


def _split(text, sep: str) -> List[str]:
    return [p.strip() for p in (text or "").split(sep) if p.strip()]


def _checked_date(index: lists.Index) -> str:
    return index.source_date or msg.en("msg_retrieved", day=index.retrieved_at[:10])


def _search(queries: List[names.Query], index: lists.Index) -> List[dict]:
    hits = []
    for entry in index.entries:
        best = None  # (ratio, candidate name)
        for cand in entry.names:
            ckeys = names.key(cand)
            if not ckeys:
                continue
            for q in queries:
                r = q.match_keys(ckeys)
                if r is not None and (best is None or r > best[0]):
                    best = (r, cand)
        if best is not None:
            hits.append({"ref": entry.ref, "matched_name": best[1], "ratio": str(best[0]), "kind": entry.kind,
                         "countries": entry.countries, "listed_on": entry.listed_on, "programme": entry.programme,
                         "verdict": POSSIBLE})
    hits.sort(key=lambda h: (-Decimal(h["ratio"]), h["ref"]))
    return hits


def _one_list(kind: str, data: Path, now: datetime, queries: List[names.Query]) -> dict:
    label = LIST_NAMES[kind]
    row = {"list": kind, "list_name": label, "hits": []}
    try:
        index = lists.load_index(kind, data, now)
    except lists.Stale:
        row["status"] = msg.en("msg_index_stale")
        return row
    except lists.Outdated as exc:
        row["status"] = str(exc)
        return row
    except lists.NotFetched:
        row["status"] = msg.en("msg_not_fetched_eu" if kind == "eu" else "msg_not_fetched")
        return row
    except lists.ListInvalid:
        row["status"] = msg.en("msg_index_unreadable", kind=kind)
        return row
    row["status"] = (msg.en("msg_checked_skipped", date=_checked_date(index), count=index.skipped) if index.skipped
                     else msg.en("msg_checked", date=_checked_date(index)))
    row["source_date"] = index.source_date
    row["retrieved_at"] = index.retrieved_at
    row["hits"] = _search(queries, index)
    if not row["hits"]:
        row["result"] = msg.en("msg_no_match" if index.source_date else "msg_no_match_undated", list=label,
                               date=_checked_date(index))
    else:
        row["result"] = msg.en("msg_possible", count=len(row["hits"]))
    said = lists.source_check(index, now, label)
    if said is not None:  # load_index refused an "old" list, so this is the 30-day warning; the list still counts
        row["warning"] = said[1]
    row["credit"] = index.credit
    return row


def _chpl(codes: List[str]) -> List[dict]:
    out = []
    for code in codes:
        found = hscode.chpl_match(code)
        if found is None:
            continue
        warning = msg.en("msg_chpl_partial" if found["partial"] else "msg_chpl", hs=code, item=found["code"],
                         tier=found["tier"])
        out.append({"hs": code, "item": found["code"], "tier": found["tier"], "partial": found["partial"],
                    "version": found["version"], "warning": warning})
    return out


def _name(raw) -> str:
    name = (raw or "").strip()
    if not names.key(name):
        if re.search(r"[^\W_]", name):
            raise _Blocked("E_INPUT_INVALID", "the buyer name %r has only legal-form words (LLC, A.Ş., ...); give "
                           "the trading name" % raw)
        raise _Blocked("E_INPUT_INVALID", "the buyer name %r has no word to search for" % raw)
    return name


def _country(raw) -> str:
    if not _COUNTRY.match(raw or ""):
        raise _Blocked("E_INPUT_INVALID", "--country must be a two-letter country code such as UZ, got %r" % raw)
    return raw.upper()


def _cmd_screen(args) -> int:
    name = _name(args.name)
    _country(args.country)
    aliases = _split(args.aliases, ";")
    codes = []
    for raw in _split(args.hs, ","):
        try:
            codes.append(hscode.normalize(raw))
        except ValueError as exc:
            raise _Blocked("E_INPUT_INVALID", str(exc))
    warnings = [Issue("W_ALIAS_NOT_SEARCHABLE", "warning", msg.en("msg_alias", alias=repr(a))) for a in aliases if not names.key(a)]
    queries = [names.Query(n) for n in [name] + aliases]
    data = Path(args.data)
    now = datetime.now(timezone.utc)  # the list-index ages use this real clock; buyer screen takes no --today
    local_day = datetime.now().date().isoformat()  # the local calendar day, which buyer report compares
    rows = [_one_list(kind, data, now, queries) for kind in lists.KINDS]
    warnings += [Issue("W_LIST_STALE", "warning", r["warning"]) for r in rows if r.get("warning")]
    chpl = _chpl(codes)
    credits: List[str] = []
    for r in rows:
        if r.get("credit") and r["credit"] not in credits:
            credits.append(r["credit"])
    if chpl:
        credits.append("Common High Priority List %s, European Commission (CC BY 4.0)" % chpl[0]["version"])
    result = {"name": name, "key": (names.key(name) or [""])[0], "country": args.country.upper(), "aliases": aliases, "screened_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "screened_on": local_day, "lists": rows, "warnings": _dicts(warnings), "namesake_warning": any(len(r["hits"]) >= 2 for r in rows),
              "hs_codes": codes, "chpl": chpl, "credits": credits,
              "note": "Possible matches are for you to check, not findings. Only the UN, OFAC SDN, EU and UK lists "
                      "that show 'checked' were searched."}
    path = data / "buyers" / names.folder(name) / "screen.json"
    io_utf8.atomic_write_json(path, result)
    result["saved"] = str(path)
    return _emit(result)


LEI_CREDIT = "LEI data: GLEIF, CC0"
LEI_PRIVACY = msg.en("msg_lei_privacy")
LEI_NONE = ("no LEI found (many small firms have none); that is a gap in what Caravan could look up, not a red flag "
            "on its own")
LEI_FOUND = ("%d LEI record(s) found; an LEI record exists for the name, which is not a check of the company and "
             "does not show it is safe to trade with")
LEI_NO_NAME_MATCH = "LEI records were found, but none matches the name; check them yourself"
NOTE_MAX = 2000
LIST_NAME_MAX = 100
LOCK_TIMEOUT = 10.0  # seconds to wait for another command writing the same national.json


def _rank(name: str, records: List[dict]) -> List[dict]:
    query = names.Query(name)
    matched, other = [], []
    for rec in records:
        best = None
        for cand in [rec["legal_name"]] + rec["other_names"]:
            if not cand:
                continue
            r = query.match(cand)
            if r is not None and (best is None or r > best[0]):
                best = (r, cand)
        if best is None:
            rec["match"] = "name differs"
            other.append(rec)
        else:
            rec["match"] = {"ratio": str(best[0]), "matched_name": best[1]}
            matched.append(rec)
    matched.sort(key=lambda r: -Decimal(r["match"]["ratio"]))  # stable: equal ratios keep GLEIF's order
    return matched + other


def _cmd_lei(args) -> int:
    name = _name(args.name)
    country = _country(args.country)
    src = fetch.source("gleif")
    url = fetch.build_url("gleif", name=name, country=country)
    tmp = None
    try:
        try:
            tmp = Path(tempfile.mkdtemp(prefix="caravan-gleif-"))
            dest = tmp / "lei.json"
            fetch.download(url, dest, max_bytes=src["max_bytes"], redirect_hosts=tuple(src["redirect_hosts"]))
            body = dest.read_bytes()
        except fetch.FetchError as exc:
            hint = "; GLEIF allows 60 requests a minute, try again in a minute" if "429" in str(exc) else ""
            raise _Blocked("E_FETCH_FAILED", "the GLEIF lookup failed: %s%s" % (exc, hint))
        except OSError as exc:
            raise _Blocked("E_FETCH_FAILED", "the GLEIF reply could not be read: %s" % exc.__class__.__name__)
    finally:
        if tmp is not None:
            shutil.rmtree(str(tmp), ignore_errors=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        records = gleif.parse(body, now)
    except gleif.GleifInvalid as exc:
        raise _Blocked("E_GLEIF_INVALID", "the GLEIF reply is not the expected shape (%s); nothing was saved" % exc)
    records = _rank(name, records)
    matches = sum(1 for r in records if r["match"] != "name differs")
    namesake = matches >= 2
    total = gleif.total(body)
    note = LEI_PRIVACY
    if total is not None and total > len(records):
        note = msg.en("msg_lei_showing_of", shown=len(records), total=total, note=note)
    elif total is None and len(records) >= 10:
        note = msg.en("msg_lei_showing", shown=len(records), note=note)
    if not records:
        text = LEI_NONE
    elif matches:
        text = LEI_FOUND % len(records)
    else:
        text = LEI_NO_NAME_MATCH
    result = {"name": name, "key": (names.key(name) or [""])[0], "country": country, "retrieved_at": now,
              "records": records, "namesake_warning": namesake,
              "total": total, "result": text, "credit": LEI_CREDIT, "note": note,
              "warnings": []}
    if namesake:
        result["warnings"].append(_dicts([Issue("W_LEI_NAMESAKES", "warning", msg.en("msg_lei_namesakes"))])[0])
    path = Path(args.data) / "buyers" / names.folder(name) / "lei.json"
    io_utf8.atomic_write_json(path, result)
    result["saved"] = str(path)
    return _emit(result)


def _date(text, label: str, today: date) -> date:
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text or ""):
            raise ValueError(text)
        got = date.fromisoformat(text)
    except ValueError:
        raise _Blocked("E_INPUT_INVALID", "%s must be a real date as YYYY-MM-DD, got %r" % (label, text)) from None
    if got > today:
        raise _Blocked("E_INPUT_INVALID", "%s %s is in the future" % (label, text))
    return got


def _plain_day(text: str) -> bool:
    """A check date as Caravan writes it: YYYY-MM-DD, a real day (fix wave 5, m-1: no ISO week dates)."""
    try:
        return re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is not None and date.fromisoformat(text) is not None
    except ValueError:
        return False


def _earlier_checks(path: Path) -> List[dict]:
    """The checks already recorded for this buyer, oldest first. None is ever dropped: a record with any entry that
    is not an object with a ``checked_on`` is refused and left untouched."""
    if not path.exists():
        return []
    try:
        old = io_utf8.read_json(path)
        if isinstance(old, dict) and isinstance(old.get("checks"), list):
            if all(isinstance(c, dict) and isinstance(c.get("checked_on"), str) and _plain_day(c["checked_on"])
                   for c in old["checks"]):
                return list(old["checks"])
        elif (isinstance(old, dict) and isinstance(old.get("checked_on"), str)  # written before checks were a list
              and _plain_day(old["checked_on"])):
            return [{k: old.get(k) for k in ("checked_on", "result", "note", "recorded_at")}]
    except (OSError, ValueError, RecursionError):
        pass
    raise _Blocked("E_INPUT_INVALID", "the earlier record \"%s\" cannot be used as it is; it is left untouched. Fix it "
                   "or move it aside to start a new one" % path)


def _cmd_masak(args) -> int:
    """``buyer masak``: the alias of ``buyer national --list masak``, kept for old data and old habits. It records
    into national.json like any other national list."""
    args.list = "masak"
    return _cmd_national(args)


def _origin_pack(data):
    try:
        return seller.origin_pack(data)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "the origin pack of your country cannot be used: %s" % exc) from None


def _cmd_national(args) -> int:
    """``buyer national``: the user's own check of a national list. ``--list`` is a key of the origin pack's
    ``national_lists`` (or its name); with no such list in the pack, or no pack, it is the list's name as the user
    writes it."""
    list_name = " ".join((args.list or "").split())
    if not list_name or len(list_name) > LIST_NAME_MAX:
        raise _Blocked("E_INPUT_INVALID", "--list must name the list you checked, in at most %d characters"
                       % LIST_NAME_MAX)
    pack = _origin_pack(args.data)
    return _hand_check(args, pack, list_name)


def _hand_check(args, pack, list_name: str) -> int:
    name = _name(args.name)
    today = date.today() if args.today is None else _date(args.today, "--today", date.max)
    checked = _date(args.checked_on, "--checked-on", today)
    if args.result not in ("none", "possible"):
        raise _Blocked("E_INPUT_INVALID", "--result must be none or possible, got %r" % args.result)
    note = (args.note or "").strip()
    if len(note) > NOTE_MAX:
        raise _Blocked("E_INPUT_INVALID", "--note is longer than %d characters" % NOTE_MAX)
    path = Path(args.data) / "buyers" / names.folder(name) / "national.json"
    try:
        with FileLock(path, timeout=LOCK_TIMEOUT):  # the read, the new entry and the write, as one step
            return _record_national(args, name, checked, note, path, pack, list_name, today)
    except LockTimeout:
        raise _Blocked("E_DATA_BUSY", "another Caravan command is writing \"%s\"; wait for it to finish and run this "
                       "again" % path) from None


def _legacy_checks(folder: Path) -> List[dict]:
    """The checks of a masak.json an earlier Caravan wrote: its entries, read as checks of the list ``masak``."""
    try:
        return [dict(c, list="masak") for c in buyer.read_checks(folder / "masak.json", "an old hand-check")]
    except _Blocked:
        return []


def _record_national(args, name: str, checked: date, note: str, path: Path, pack, list_name: str,
                     today: Optional[date] = None) -> int:
    """Add the check to national.json, as a check of the pack's list when the pack has it, else of the list named."""
    found = seller.find_list(pack, list_name)
    recorded = found.key if found is not None else list_name
    shown = found.label() if found is not None else list_name
    checks = _earlier_checks(path)
    entry = {"checked_on": checked.isoformat(), "result": args.result, "note": note,
             "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "list": recorded}
    ident = buyer.list_identity(pack, recorded)
    same = [c for c in checks + _legacy_checks(path.parent) if buyer.list_identity(pack, c.get("list")) == ident]
    counting = buyer.counting_check(same + [entry], today)  # the check the report reads for this list
    warnings = []
    if args.result == "possible":
        own = found.display("possible_warning") if found is not None else None
        warnings.append(Issue("W_NATIONAL_POSSIBLE", "warning", (own or "you found a possible match on {list}: do not "
                              "proceed with this buyer until it is resolved. This is not legal advice; ask your lawyer.")
                              .format(list=shown)))
        if counting is not entry:
            found_text = "found a possible match" if counting.get("result") == "possible" else "found no match"
            warnings.append(Issue("W_NATIONAL_NOT_LATEST", "warning", "this check is dated before the check of %s, "
                                  "which %s and is the one the report reads; if this match stands, record it again "
                                  "with the date you checked" % (counting.get("checked_on"), found_text)))
    else:
        earlier = [c for c in same if c.get("result") == "possible"]
        if counting is not entry and counting.get("result") == "possible":
            warnings.append(Issue("W_NATIONAL_EARLIER_POSSIBLE", "warning", "the possible match found on %s still "
                                  "counts: a check dated the same day or earlier does not clear it; record the new "
                                  "check with the date you made it" % counting.get("checked_on")))
        elif earlier:
            warnings.append(Issue("W_NATIONAL_EARLIER_POSSIBLE", "warning", "an earlier check on %s found a possible "
                                  "match; make sure it was resolved" % earlier[-1].get("checked_on")))
    checks.append(entry)
    statement = (found.statement(counting["checked_on"]) if found is not None and found.text else
                 "You checked %s by hand (latest check %s); Caravan did not read it and does not check it. This only "
                 "records that you did." % (shown, counting["checked_on"]))
    result = {"name": name, "key": (names.key(name) or [""])[0], "checks": checks, "latest": counting,
              "statement": statement, "links": list(found.links) if found is not None else [],
              "warnings": _dicts(warnings)}
    io_utf8.atomic_write_json(path, result)
    result["saved"] = str(path)
    return _emit(result)


def _cmd_report(args) -> int:
    name = _name(args.name)
    today = _today(args.today)
    rep = buyer.assemble(Path(args.data), names.folder(name), Path(args.findings), today=today, lang=args.lang)
    path = Path(args.data) / "reports" / ("buyer-%s-%s.json" % (names.folder(name), today.isoformat()))
    files, issues = cmd_report.publish(rep, path)
    if issues:
        return cmd_report.blocked(issues, rep["warnings"])
    return _emit({"files": files, "verdict": rep["verdict"], "verdict_basis": rep["verdict_basis"],
                  "list_status": rep["list_status"], "unresolved": rep["unresolved"], "warnings": rep["warnings"]})


def register(sub, common) -> None:
    group = sub.add_parser("buyer", help="check a buyer before you ship")
    cmds = group.add_subparsers(dest="buyer_command", required=True)
    p = cmds.add_parser("screen", parents=[common], help="search the local sanctions-list indexes for a buyer's name")
    p.add_argument("name")
    p.add_argument("--country", required=True, help="the buyer's country, two letters (UZ)")
    p.add_argument("--aliases", help="other names, separated by ;")
    p.add_argument("--hs", help="HS codes of the goods, separated by commas; checked against the EU CHPL")
    p.set_defaults(func=_cmd_screen)
    p = cmds.add_parser("lei", parents=[common], help="look up the buyer's LEI at GLEIF (sends the name and country)")
    p.add_argument("name")
    p.add_argument("--country", required=True, help="the buyer's country, two letters (UZ)")
    p.set_defaults(func=_cmd_lei)
    p = cmds.add_parser("masak", parents=[common], help="old name of buyer national --list masak; it records the same way")
    p.add_argument("name")
    p.add_argument("--checked-on", required=True, help="the day you checked, YYYY-MM-DD")
    p.add_argument("--result", required=True, help="none or possible")
    p.add_argument("--note", help="what you looked at or found")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_masak)
    p = cmds.add_parser("national", parents=[common], help="record your own check of a national list your rules "
                        "require (the lists your origin pack names; with no pack, any list you name)")
    p.add_argument("name")
    p.add_argument("--list", required=True, help="the list you checked: a key from your origin pack, or its name")
    p.add_argument("--checked-on", required=True, help="the day you checked, YYYY-MM-DD")
    p.add_argument("--result", required=True, help="none or possible")
    p.add_argument("--note", help="what you looked at or found")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_national)
    p = cmds.add_parser("report", parents=[common], help="the buyer-check report from the screen, LEI and national-list files and "
                        "your findings file")
    p.add_argument("name")
    p.add_argument("findings", help="the findings JSON file")
    p.add_argument("--lang", choices=report.LANGS, default="en")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_report)
