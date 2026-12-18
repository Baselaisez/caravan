"""Assembles the buyer-check report from the files ``buyer screen``, ``buyer lei`` and ``buyer national`` leave, plus the
findings file the skill writes. The engine, not the findings file, decides the verdict: the file may propose one and
the engine caps it. A list that was not read, or a possible match nobody resolved, never allows ``proceed``."""
from __future__ import annotations

import dataclasses
import re
from datetime import date as _date
from pathlib import Path
from typing import Dict, List, Optional

from . import io_utf8, lists, msg, packs, report, seller, textfold
from .cliutil import _Blocked
from .issues import Issue

STALE_DAYS = 7
STALE_STATUS = msg.en("msg_screen_stale")
_ORDER = {"stop": 0, "proceed with checks": 1, "proceed": 2}


def _read(path: Path, what: str):
    try:
        obj = io_utf8.read_json(path)
    except (OSError, ValueError, RecursionError):
        raise _Blocked("E_BUYER_FILE_INVALID", '"%s" cannot be read as JSON; run the earlier buyer command again' % path.name) from None
    if not isinstance(obj, dict):
        raise _Blocked("E_BUYER_FILE_INVALID", '"%s" is not the expected %s file' % (path.name, what))
    return obj


def _bad(message: str) -> _Blocked:
    return _Blocked("E_FINDINGS_INVALID", "the findings file is not usable: " + message)


def _strs(obj: dict, key: str) -> List[str]:
    v = obj.get(key, [])
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise _bad("%s must be a list of texts" % key)
    return v


def _read_findings(path: Path) -> dict:
    try:
        f = io_utf8.read_json(Path(path))
    except (OSError, ValueError, RecursionError) as exc:
        raise _bad('"%s" cannot be read as JSON (%s)' % (path, exc.__class__.__name__)) from None
    if not isinstance(f, dict):
        raise _bad("the top level must be an object")
    out: dict = {}
    v = f.get("verdict")
    if v is not None and not (isinstance(v, str) and v in _ORDER):
        raise _bad("verdict must be proceed, proceed with checks or stop, got %r" % (v,))
    out["verdict"] = v
    if f.get("summary") is not None and not isinstance(f.get("summary"), str):
        raise _bad("summary must be text")
    out["summary"] = f.get("summary")
    items = f.get("findings", [])
    if not isinstance(items, list):
        raise _bad("findings must be a list")
    out["findings"] = []
    for n, it in enumerate(items, 1):
        if not (isinstance(it, dict) and isinstance(it.get("text"), str) and it["text"].strip()):
            raise _bad("finding %d needs a text" % n)
        for k in ("source", "date"):
            if it.get(k) is not None and not isinstance(it[k], str):
                raise _bad("finding %d: %s must be text" % (n, k))
        out["findings"].append({"tier": it.get("tier"), "text": it["text"], "source": it.get("source") or "", "date": it.get("date") or ""})
    for key in ("red_flags", "analysis", "recommendations", "limits"):
        out[key] = _strs(f, key)
    qs = f.get("questions", [])
    if not isinstance(qs, list):
        raise _bad("questions must be a list")
    out["questions"] = []
    for n, q in enumerate(qs, 1):
        if isinstance(q, str) and q.strip():
            out["questions"].append({"question": q})
        elif isinstance(q, dict) and isinstance(q.get("question"), str) and q["question"].strip():
            out["questions"].append({"question": q["question"], "decision": q.get("decision")})
        else:
            raise _bad("question %d needs a question text" % n)
    rl = f.get("red_lines", [])
    if not isinstance(rl, list):
        raise _bad("red_lines must be a list")
    out["red_lines"] = []
    for n, r in enumerate(rl, 1):
        if not isinstance(r, dict) or not isinstance(r.get("met", False), bool):
            raise _bad("red line %d must be an object with condition, why and, optionally, met: true or false" % n)
        out["red_lines"].append({"condition": r.get("condition"), "why": r.get("why"), "met": r.get("met", False)})
    rs = f.get("resolutions", [])
    if not isinstance(rs, list) or not all(isinstance(r, dict) for r in rs):
        raise _bad("resolutions must be a list of objects")
    out["resolutions"] = rs
    return out


def _real_date(text: str, today: _date) -> bool:
    try:
        return len(text) == 10 and _date.fromisoformat(text) <= today
    except ValueError:
        return False


def _screen_day(screen: dict) -> _date:
    """The local calendar day of the screen: ``screened_on``, or for a file written before it existed the UTC date of
    ``screened_at``. Raises _Blocked when neither can be read."""
    if "screened_on" in screen:
        on = screen["screened_on"]
        try:
            if isinstance(on, str) and len(on) == 10:
                return _date.fromisoformat(on)
        except ValueError:
            pass
        raise _Blocked("E_BUYER_FILE_INVALID", "screen.json has no readable screening day (screened_on); run buyer "
                       "screen again")
    try:
        return _date.fromisoformat(str(screen["screened_at"])[:10])
    except (KeyError, ValueError):
        raise _Blocked("E_BUYER_FILE_INVALID", "screen.json has no readable screening date; run buyer screen again") from None


def _text(x) -> str:
    return x.strip() if isinstance(x, str) else ""


def assemble(data_dir: Path, folded_name: str, findings_file: Path, today: Optional[_date] = None, lang: str = "en") -> dict:
    """The buyer report for the buyer in ``<data>/buyers/<folded_name>/``. Raises _Blocked (E_NO_SCREEN,
    E_BUYER_FILE_INVALID, E_FINDINGS_INVALID); the result is not yet checked: run report.check on it."""
    today = today or _date.today()
    t = report.texts(lang)
    today_s = today.isoformat()
    folder = Path(data_dir) / "buyers" / folded_name
    if not (folder / "screen.json").is_file():
        raise _Blocked("E_NO_SCREEN", "no screen.json for this buyer: run buyer screen first, then buyer report")
    screen = _read(folder / "screen.json", "screen")
    rows = screen.get("lists")
    if not (isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get("list"), str) and isinstance(r.get("status"), str)
                                           for r in rows) and isinstance(screen.get("name"), str)):
        raise _Blocked("E_BUYER_FILE_INVALID", "screen.json is not the expected screen file; run buyer screen again")
    screened = _screen_day(screen)
    if not isinstance(screen.get("warnings", []), list):
        raise _Blocked("E_BUYER_FILE_INVALID", "screen.json: warnings is not a list; run buyer screen again")
    lei = _read(folder / "lei.json", "LEI") if (folder / "lei.json").is_file() else None
    seller_code, seller_raw = seller.country(data_dir)
    try:
        pack = seller.origin_pack(data_dir)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", "the origin pack of your country cannot be used: %s" % exc) from None
    pack_lists = seller.national_lists(pack)
    # the pack may word some national-list texts itself; the messages are made known so they are said in any language
    msg.register({"%s@%s" % (k, nl.key): dict(nl.texts[k]) for nl in pack_lists for k in _MSG_OVERRIDES
                  if k in nl.texts})

    def template(nl, key, lang_):
        """The pack list's own wording of the display text ``key`` when it has one, else Caravan's generic text."""
        own = nl.display(key, lang_) if nl is not None else None
        if own is not None:
            return own
        return msg.template(key) if key.startswith("msg_") else report.texts(lang_)[key]

    def wording(nl, key, lang_, **kw):
        return template(nl, key, lang_).format(**kw)

    def first_own(key):
        return next((nl for nl in pack_lists if nl.display(key) is not None), None)
    # every hand check recorded, by list: an old masak.json is the list ``masak``. What satisfies the step: a check
    # of a list the origin pack names, or, when the pack names none (generic origin mode), a check of any list the
    # user named. What counts for possible matches: every recorded check.
    every_check = _hand_checks(folder, pack, today, lang)
    hand = [c for c in every_check if c["in_pack"]] if pack_lists else every_check
    f = _read_findings(findings_file)

    stale = (today - screened).days > STALE_DAYS
    future = screened > today
    warnings: List[Issue] = []
    if stale:
        warnings.append(Issue("W_SCREEN_OLD", "warning", msg.en("msg_screen_old", day=screened, days=STALE_DAYS,
                                                                 today=today_s)))

    resolved: Dict[tuple, dict] = {}
    for r in f["resolutions"]:
        complete = all(isinstance(r.get(k), str) and _text(r.get(k)) for k in ("list", "ref", "resolution", "source", "date"))
        if complete and _real_date(r["date"].strip(), today):
            resolved[(textfold.fold(r["list"]), textfold.fold(r["ref"]))] = r
        else:
            warnings.append(Issue("W_RESOLUTION_INCOMPLETE", "warning", t["resolution_incomplete"].format(
                list=r.get("list"), ref=r.get("ref"))))

    by_kind = {r["list"]: r for r in rows}
    status: Dict[str, str] = {}
    findings: List[dict] = []
    unresolved: List[dict] = []
    sources: List[dict] = []

    used_keys = set()

    def hit_item(kind, label, hit_ref, text_u, text_r, legacy_ref=None, **kw):
        key = (textfold.fold(kind), textfold.fold(hit_ref)) if isinstance(hit_ref, str) and hit_ref.strip() else None
        res = resolved.get(key) if key is not None else None
        if res is None and legacy_ref is not None:  # a resolution written before Plan 4B: list masak, the check's date
            key = (textfold.fold("masak"), textfold.fold(legacy_ref))
            res = resolved.get(key)
        if res is not None:
            used_keys.add(key)
        if res is None:
            unresolved.append({"list": kind, "ref": str(hit_ref), "text": text_u.format(**kw)})
        findings.append({"tier": "MEDIUM", "text": (text_r.format(resolution=res["resolution"].strip(), **kw) if res
                                                    else text_u.format(**kw)),
                         "source": (res["source"].strip() if res else label), "date": (res["date"].strip() if res else today_s)})

    for kind in lists.KINDS:
        row = by_kind.get(kind)
        if row is None:
            status[kind] = msg.en("msg_missing_from_screen")
            findings.append({"tier": "DATA GAP", "text": status[kind], "source": kind, "date": today_s})
            continue
        label = row.get("list_name") if isinstance(row.get("list_name"), str) else kind
        checked = row["status"].startswith("checked ")
        if future and checked:
            status[kind] = msg.en("msg_screen_future")
        elif stale and checked:
            status[kind] = STALE_STATUS
        else:
            status[kind] = row["status"]
        hits = [h for h in row.get("hits", []) if isinstance(h, dict)] if isinstance(row.get("hits"), list) else []
        if status[kind].startswith("checked "):
            when = row.get("source_date") or str(row.get("retrieved_at") or "")[:10] or str(screened)
            findings.append({"tier": "MEDIUM", "text": row.get("result") or row["status"],
                             "source": label, "date": when})
            sources.append({"name": label, "retrieved": when})
        else:
            findings.append({"tier": "DATA GAP", "text": status[kind], "source": label, "date": today_s})
        for h in hits:
            hit_item(kind, label, h.get("ref"), t["hit_unresolved"], t["hit_resolved"], matched=h.get("matched_name"),
                     ref=h.get("ref"), list=label, ratio=h.get("ratio"))
    for c in screen.get("credits", []) if isinstance(screen.get("credits"), list) else []:
        if isinstance(c, str):
            sources.append({"name": c})

    for c in screen.get("chpl", []) if isinstance(screen.get("chpl"), list) else []:
        if isinstance(c, dict) and isinstance(c.get("warning"), str):
            findings.append({"tier": "MEDIUM", "text": c["warning"],
                             "source": msg.en("msg_chpl_source", version=c.get("version", "")), "date": str(screened)})

    if lei is None:
        findings.append({"tier": "DATA GAP", "text": t["lei_missing"], "source": t["lei_source"], "date": today_s})
    else:
        recs = lei.get("records") if isinstance(lei.get("records"), list) else []
        matches = sum(1 for r in recs if isinstance(r, dict) and r.get("match") != "name differs")
        text, tier = ((t["lei_none"], "DATA GAP") if not recs else (t["lei_found"].format(count=len(recs)), "MEDIUM") if matches
                      else (t["lei_no_name_match"], "LOW"))
        when = str(lei.get("retrieved_at") or "")[:10] or today_s
        findings.append({"tier": tier, "text": text, "source": t["lei_source"], "date": when})
        sources.append({"name": t["lei_source"], "retrieved": when})
        if isinstance(lei.get("credit"), str):
            sources.append({"name": lei["credit"]})

    # ---- the hand check: the national list the seller's own rules require (the origin pack names it; with no pack
    # the user names it). The newest check sets the step's date; every list's own latest check is reported, and a
    # possible match on any of them stays an unresolved hit until resolved (a clean check of another list clears
    # nothing). A check of a list the pack does not name does not satisfy the step, but its possible match counts.
    possible_notes = []
    national_list = None
    date_text = None  # the pack's wording of the feasibility date line, kept in the report so no pack is needed later
    if seller_raw == seller.PROFILE_UNREAD:
        warnings.append(Issue("W_SELLER_COUNTRY_UNREAD", "warning", msg.en("msg_profile_unread")))
    elif seller_raw is not None and seller_code is None:
        warnings.append(Issue("W_SELLER_COUNTRY_UNREAD", "warning", msg.en("msg_seller_country_unread",
                                                                            text=seller_raw[:60])))
    if not hand:
        status["national"] = wording(first_own("msg_national_missing"), "msg_national_missing", "en")
        names_ = ", ".join(nl.label(lang) for nl in pack_lists)
        findings.append({"tier": "DATA GAP", "text": status["national"], "date": today_s,
                         "source": t["national_source"].format(list=names_) if names_ else t["national_source_none"]})
    else:
        national_list = ", ".join(c["list"] for c in hand)
        latest = max(hand, key=lambda c: c["checked_on"])
        if latest["nl"] is not None and "r_buyer_national_date" in latest["nl"].texts:
            date_text = dict(latest["nl"].texts["r_buyer_national_date"])
        status["national"] = msg.en("msg_checked", date=latest["checked_on"])
    # every check that counts toward a possible match, whether or not it satisfies the step, is date-checked. A list
    # with a check dated after today, or whose counting check is older than STALE_DAYS, leaves the hand-check row
    # not checked, so the verdict stays capped.
    future = [c for c in every_check if c["future"]]
    old = [c for c in every_check if (today - _date.fromisoformat(c["checked_on"])).days > STALE_DAYS]
    for c in old:
        warnings.append(Issue("W_NATIONAL_OLD", "warning", wording(c["nl"], "msg_national_old", "en", list=c["list"],
                                                                         day=c["checked_on"], days=STALE_DAYS,
                                                                         today=today_s)))
    if hand and future:
        status["national"] = msg.en("msg_national_future")
    elif hand and old:
        status["national"] = msg.en("msg_national_stale")
    for check in every_check:
        on, name_ = check["checked_on"], check["list"]
        src = t["national_source"].format(list=name_)
        if status["national"].startswith("checked "):
            sources.append({"name": src, "retrieved": on})
        ref = "%s %s" % (check["ref"], on)  # one ref per list; the pack's key, so it reads the same in every language
        if check["result"] == "possible":
            hit_item("national", src, ref, template(check["nl"], "national_hit_unresolved", lang),
                     template(check["nl"], "national_hit_resolved", lang),
                     legacy_ref=on if check["ref"] == "masak" else None, ref=ref, list=name_)
        else:
            findings.append({"tier": "MEDIUM", "text": wording(check["nl"], "national_none", lang, date=on, list=name_), "source": src,
                             "date": on})
        note = check.get("note")
        if isinstance(note, str) and note.strip():
            said = wording(check["nl"], "national_note", lang, note=note.strip(), list=name_)
            findings.append({"tier": "MEDIUM", "text": said, "source": src, "date": on})
            if check["result"] == "possible":
                possible_notes.append(said)

    for key, r in resolved.items():
        if key not in used_keys:
            warnings.append(Issue("W_RESOLUTION_UNMATCHED", "warning", wording(first_own("resolution_unmatched"), "resolution_unmatched", lang,
                                                                     list=r["list"].strip(), ref=r["ref"].strip())))

    findings += f["findings"]

    # ---- the verdict: the findings file proposes, the engine caps
    not_checked = [k for k, v in status.items() if not v.startswith("checked ")]
    red_met = sum(1 for r in f["red_lines"] if r["met"])
    ceiling, reasons = "proceed", []
    label_of = lambda v: t["verdict_" + v.replace(" ", "_")]  # noqa: E731
    if not_checked:
        ceiling = "proceed with checks"
        reasons.append(("proceed with checks", "rule_cap_lists", {"lists": ", ".join(t.get("list_key_" + k, k)
                                                                                      for k in not_checked)}))
    if unresolved:
        ceiling = "proceed with checks"
        reasons.append(("proceed with checks", "rule_cap_hits", {"count": len(unresolved)}))
    if red_met:
        ceiling = "stop"
        reasons.append(("stop", "rule_red_line", {"count": red_met}))
    proposed = f["verdict"]
    if proposed is None:
        final = ceiling if ceiling != "proceed" else "proceed with checks"
        rule = "; ".join([t["rule_none_proposed"]] + [t[k].format(verdict=label_of(v), **kw) for v, k, kw in reasons])
    else:
        final = proposed if _ORDER[proposed] <= _ORDER[ceiling] else ceiling
        if final == proposed:
            rule = t["rule_no_cap"]
        else:
            rule = "; ".join(t[k].format(verdict=label_of(v), **kw) for v, k, kw in reasons if _ORDER[v] < _ORDER[proposed])

    # ---- the sections
    name, country = screen["name"], str(screen.get("country") or "")
    summary = [{"text": t["buyer_summary_1"].format(name=name, country=country, date=today_s, verdict=label_of(final))},
               {"text": t["buyer_summary_2"].format(checked=len(status) - len(not_checked), total=len(status),
                                                    unresolved=len(unresolved))},
               {"text": t["buyer_summary_3"].format(date=screened)}]
    summary += [{"text": x} for x in possible_notes]
    if f["summary"] and f["summary"].strip():
        summary.append({"text": f["summary"]})
    recs = [{"text": x} for x in f["recommendations"]]
    if unresolved:
        recs.append({"text": t["rec_resolve"]})
    if not_checked:
        recs.append({"text": t["rec_run_lists"].format(lists=", ".join(t.get("list_key_" + k, k) for k in not_checked))})
    limits = [{"text": t["limits_scope"]}, {"text": t["limits_hits"]}]
    if stale:
        limits.append({"text": t["screen_old"].format(date=screened, today=today_s)})
    if screen.get("namesake_warning") is True or any(r.get("namesake_warning") is True for r in rows):
        limits.append({"text": t["namesake_warning"]})
    if lei is not None:
        if isinstance(lei.get("note"), str) and lei["note"].strip():
            limits.append({"text": lei["note"].strip()})
        lei_warnings = lei.get("warnings") if isinstance(lei.get("warnings"), list) else []
        limits += [{"text": w["message"]} for w in lei_warnings if isinstance(w, dict) and isinstance(w.get("message"), str)]
    limits += [{"text": w["message"]} for w in screen.get("warnings", []) if isinstance(w, dict) and isinstance(w.get("message"), str)]
    limits += [{"text": w.message} for w in warnings if w.code in ("W_RESOLUTION_INCOMPLETE", "W_RESOLUTION_UNMATCHED")]
    limits += [{"text": w.message} for w in warnings if w.code in ("W_NATIONAL_OLD", "W_SELLER_COUNTRY_UNREAD")]
    limits += [{"text": x} for x in f["limits"]]

    out = {"kind": "buyer", "lang": lang, "title": t["buyer_title"].format(name=name), "date": today_s,
            "verdict": final, "verdict_basis": {"proposed": proposed, "final": final, "rule": rule},
            "sections": [{"key": k, "items": v} for k, v in zip(report.SECTION_KEYS, (
                summary, findings, [{"text": x} for x in f["analysis"]], recs, limits))],
            "red_flags": f["red_flags"], "questions": f["questions"], "red_lines": f["red_lines"],
            "list_status": status, "unresolved": unresolved, "sources": sources,
            "warnings": [dataclasses.asdict(w) for w in warnings],
            "buyer": {"name": name, "country": country, "folder": folded_name, "screened_at": str(screen.get("screened_at")),
                      "screened_on": screened.isoformat()}}
    if national_list is not None:
        out["national_list"] = national_list  # the list behind list_status.national, shown in its row
    if date_text is not None:
        out["national_date_text"] = date_text
    return out


def counting_check(entries: List[dict], today: Optional[_date] = None) -> Optional[dict]:
    """Of one list's recorded checks, the one that counts: the latest check date, not the record written last; on
    the same date a possible match over a clean check, else the one written later (fix wave 4, f2-m2). So a
    back-dated clean record never clears a newer possible match. Given ``today``, a check dated after it never
    counts while another does (fix wave 5, I-1). None when there are none."""
    if today is not None:
        entries = [e for e in entries if str(e.get("checked_on")) <= today.isoformat()] or entries
    best = None
    for e in entries:
        if best is not None:
            on, best_on = str(e.get("checked_on")), str(best.get("checked_on"))
            if on < best_on or (on == best_on and best.get("result") == "possible" and e.get("result") != "possible"):
                continue
        best = e
    return best


_MSG_OVERRIDES = ("msg_national_missing", "msg_national_old")  # the display texts said through the message catalogue


def list_identity(pack, text) -> Optional[str]:
    """What names one list: the key of the pack's list the text names (by key or by name), else the text folded.
    None for no text."""
    if not (isinstance(text, str) and text.strip()):
        return None
    found = seller.find_list(pack, text)
    return found.key if found is not None else textfold.fold(" ".join(text.split()))


def read_checks(path: Path, what: str) -> List[dict]:
    """The check entries of a hand-check file, each with a real ``checked_on`` and a ``result`` of none or possible.
    Every form the file has had reads: the checks list, and the single check written before checks were a list.
    Raises _Blocked (E_BUYER_FILE_INVALID) for a file or an entry that cannot be used."""
    rec = _read(path, what)
    checks = rec.get("checks") if isinstance(rec.get("checks"), list) else None
    if not checks:
        latest = rec.get("latest")
        if latest is None and "checked_on" in rec:
            latest = rec
        checks = [latest]
    for entry in checks:
        if not (isinstance(entry, dict) and isinstance(entry.get("checked_on"), str)
                and entry.get("result") in ("none", "possible")):
            raise _Blocked("E_BUYER_FILE_INVALID", "\"%s\" has a check that cannot be used; record the check again"
                           % path.name)
        on = entry["checked_on"]
        try:
            ok = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", on) is not None and _date.fromisoformat(on) is not None
        except ValueError:
            ok = False
        if not ok:
            raise _Blocked("E_BUYER_FILE_INVALID", "\"%s\" has no readable check date (%r); record the check again"
                           % (path.name, on))
    return checks


def _hand_checks(folder: Path, pack, today: Optional[_date] = None, lang: str = "en") -> List[dict]:
    """The hand checks recorded for the buyer, from national.json (each entry names its list) and from the masak.json
    an earlier Caravan wrote (its entries are checks of the list ``masak``), as {checked_on, result, note, list,
    ref, in_pack, future}: for each list the check that counts (``counting_check``), lists in the order first
    recorded; [] when there is no file. ``list`` is the name shown (the pack's name for a list it names), ``ref`` the
    pack's key for such a list (else the name), ``in_pack`` says the pack names the list, and ``future`` says the
    list has a check dated after ``today``."""
    entries: List[dict] = []
    if (folder / "masak.json").is_file():
        entries += [dict(e, list="masak") for e in read_checks(folder / "masak.json", "hand-check")]
    if (folder / "national.json").is_file():
        for entry in read_checks(folder / "national.json", "national-list"):
            if not (isinstance(entry.get("list"), str) and entry["list"].strip()):
                raise _Blocked("E_BUYER_FILE_INVALID", "\"national.json\": a check names no list; record the check "
                               "again")
            entries.append(entry)
    by_list: Dict[str, List[dict]] = {}
    shown: Dict[str, str] = {}
    for entry in entries:
        name = " ".join(entry["list"].split())
        key = list_identity(pack, name)
        shown.setdefault(key, name)
        by_list.setdefault(key, []).append(entry)
    out = []
    for key, group in by_list.items():
        c = counting_check(group, today)
        future = today is not None and any(e["checked_on"] > today.isoformat() for e in group)
        found = seller.find_list(pack, shown[key])
        out.append({"checked_on": c["checked_on"], "result": c["result"], "note": c.get("note"),
                    "list": found.label(lang) if found is not None else shown[key],
                    "ref": found.key if found is not None else shown[key], "in_pack": found is not None,
                    "nl": found,
                    "future": future})
    return out
