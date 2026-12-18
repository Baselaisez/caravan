"""The ``market`` command group: fetch or import UN Comtrade responses, then screen a market from the saved files."""
from __future__ import annotations

import dataclasses
import hashlib
import os
import re
import shutil
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import comtrade, fetch, hscode, io_utf8, market, msg
from .cliutil import KEY_CHARS, _Blocked, _dicts, _emit, _secret
from .cmd_cost import _number, _today
from .issues import Issue

_PACE_SECONDS = 1  # the free tier allows one call per second
_PREVIEW_CAP = 500
_KEYED_CAP = 100000
_YEARS = 6
_KEY_ENV = "COMTRADE_API_KEY"
_FIRST_IMPORT_YEAR = 1988  # the first year of HS-coded data


# ---------------------------------------------------------------- inputs
def _country(text: str) -> Tuple[str, str]:
    """(label, Comtrade numeric code): an ISO alpha-2 country, or a Comtrade numeric code given directly."""
    raw = (text or "").strip()
    try:
        code = str(int(raw)) if raw.isascii() and raw.isdigit() else comtrade.m49(raw)
    except (KeyError, ValueError):
        raise _Blocked("E_COUNTRY", "%r is not a country: use a two-letter ISO code such as UZ%s"
                       % (text, comtrade.MONACO if raw.upper() == "MC" else "")) from None
    return (comtrade.iso2_of(code) or code), code


def _hs(text: str) -> str:
    try:
        digits = hscode.normalize(text)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc)) from None
    if len(digits) > 6:
        raise _Blocked("E_INPUT_INVALID", "Comtrade works at HS 2, 4 or 6 digits; %r has %d" % (text, len(digits)))
    return digits


def _years(text: Optional[str], today) -> List[int]:
    last = today.year - 1
    if text is None:
        return list(range(last - _YEARS + 1, last + 1))
    out: List[int] = []
    try:
        for part in text.split(","):
            m = re.fullmatch(r"\s*(\d{4})\s*(?:-\s*(\d{4}))?\s*", part)
            if not m:
                raise ValueError(part)
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            if b < a:
                raise ValueError(part)
            out.extend(range(a, b + 1))
    except ValueError:
        raise _Blocked("E_INPUT_INVALID", "--years must be a year, a range such as 2020-2025, or a comma list; got %r"
                       % text) from None
    out = sorted(set(out))
    if out[0] < 1962 or out[-1] > today.year:
        raise _Blocked("E_INPUT_INVALID", "--years %r: Comtrade years run from 1962 to %d" % (text, today.year))
    if len(out) > 20:
        raise _Blocked("E_INPUT_INVALID", "--years %r asks for %d calls per flow; ask for 20 years at most" % (text, len(out)))
    return out


def _key(args) -> Optional[str]:
    """The Comtrade key from --key-file or the environment: the first non-empty line, refused (never echoed) when it
    holds a character a key cannot have. It is only ever sent as a header: never saved or shown."""
    if args.key_file:
        try:
            text = Path(args.key_file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            raise _Blocked("E_INPUT_INVALID", 'the key file "%s" cannot be read' % args.key_file) from None
        return _secret(text, 'the key in "%s"' % args.key_file, KEY_CHARS)
    env = os.environ.get(_KEY_ENV, "")
    if not env.strip():
        return None
    return _secret(env, "the key in %s" % _KEY_ENV, KEY_CHARS)


def _folder(data: Path) -> Path:
    return data / fetch.FETCHES / "comtrade"


def _stem(label: str, hs: str, flow: str, year: int) -> str:
    return "%s-%s-%s-%d" % (label, hs, flow, year)


def _manual(data: Path, label: str, code: str, partner: str, hs: str, flow: str, year: int) -> dict:
    url = fetch.build_url("comtrade_preview", reporter=code, partner=partner, cmd=hs, period=year, flow=flow)
    save_to = _folder(data) / ("manual-" + _stem(label, hs, flow, year) + ".json")
    return {"url": url, "save_to": str(save_to),
            "then": 'market import "%s" --reporter %s --hs %s --flow %s --year %d' % (save_to, label, hs, flow, year)}


def _failed(code: str, message: str, manual: dict, **extra) -> int:
    return _emit(dict({"errors": _dicts([Issue(code, "error", message)]), "warnings": [], "manual": manual}, **extra), 2)


def _credit() -> str:
    return fetch.source("comtrade_preview")["credit"]


# ---------------------------------------------------------------- fetch and import
def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tag_meta(path: Path, **fields) -> None:
    meta_path = path.with_name(path.name + ".meta.json")
    try:
        meta = io_utf8.read_json(meta_path)
    except (OSError, ValueError):
        raw = path.read_bytes()
        meta = {"url": None, "retrieved_at": _now(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    meta.update(fields)
    io_utf8.atomic_write_json(meta_path, meta)


def _remove(path: Path) -> None:
    for p in (path, path.with_name(path.name + ".meta.json")):
        try:
            p.unlink()
        except OSError:
            pass


def _cmd_fetch(args) -> int:
    today = _today(args.today)
    data = Path(args.data)
    label, rep = _country(args.reporter)
    hs = _hs(args.hs)
    years = _years(args.years, today)
    origin = _country(args.origin) if args.origin else None
    key = _key(args)
    src_name = "comtrade_keyed" if key else "comtrade_preview"
    info = fetch.source(src_name)
    headers = {info["key_header"]: key} if key else None
    cap = _KEYED_CAP if key else _PREVIEW_CAP
    jobs = []  # (reporter label, reporter code, partner code, flow, year); partner "" is every partner
    for y in years:
        jobs.append((label, rep, "", "M", y))
        if origin:
            jobs.append((origin[0], origin[1], rep, "X", y))
    saved: List[str] = []
    capped: List[str] = []
    for n, (jlabel, jcode, partner, flow, year) in enumerate(jobs):
        if n:
            time.sleep(_PACE_SECONDS)
        url = fetch.build_url(src_name, reporter=jcode, partner=partner, cmd=hs, period=year, flow=flow)
        dest = _folder(data) / (_stem(jlabel, hs, flow, year) + ".json")
        manual = _manual(data, jlabel, jcode, partner, hs, flow, year)
        try:
            fetch.download(url, dest, max_bytes=info["max_bytes"], redirect_hosts=info["redirect_hosts"],
                           headers=headers)
        except fetch.FetchError as exc:
            return _failed("E_FETCH_FAILED", "the Comtrade call for %s HS %s flow %s %d failed: %s; the calls after it "
                           "were not made (the files already saved are complete and stay)" %
                           (jlabel, hs, flow, year, exc), manual, saved=saved,
                           failed={"reporter": jlabel, "flow": flow, "year": year},
                           not_fetched=["%s %s %d" % (j[0], j[3], j[4]) for j in jobs[n + 1:]])
        try:
            meta = io_utf8.read_json(dest.with_name(dest.name + ".meta.json"))
            got = comtrade.parse(dest.read_bytes(), meta["retrieved_at"], cap=cap)
        except (OSError, ValueError, KeyError) as exc:
            _remove(dest)
            return _failed("E_COMTRADE_INVALID", "the answer for %s HS %s flow %s %d is not usable Comtrade data: %s"
                           % (jlabel, hs, flow, year, exc), manual, saved=saved)
        _tag_meta(dest, reporter=jlabel, reporter_code=jcode, hs=hs, flow=flow, year=year, endpoint=src_name)
        saved.append(str(dest))
        if got.capped:
            capped.append(str(dest))
    return _emit({"files": saved, "years": years, "source": src_name, "keyed": bool(key), "capped": capped,
                  "credit": info["credit"]})


def _unique(folder: Path, stem: str) -> Path:
    path = folder / (stem + "-import.json")
    n = 1
    while path.exists() or path.with_name(path.name + ".meta.json").exists():
        n += 1
        path = folder / ("%s-import-%d.json" % (stem, n))
    return path


def _cmd_import(args) -> int:
    today = _today(args.today)
    data = Path(args.data)
    label, rep = _country(args.reporter)
    hs = _hs(args.hs)
    flow = args.flow
    year = args.year
    if not _FIRST_IMPORT_YEAR <= year <= today.year:
        raise _Blocked("E_INPUT_INVALID", "--year %d: Comtrade's HS data runs from %d to this year, %d"
                       % (year, _FIRST_IMPORT_YEAR, today.year))
    src = Path(args.file)
    if not src.is_file():
        raise _Blocked("E_INPUT_INVALID", '"%s" does not exist' % args.file)
    manual = _manual(data, label, rep, "" if flow == "M" else "?", hs, flow, year)
    if flow == "X":  # the partner of an export file is the importing country, which this command is not told
        manual["url"] = fetch.source("comtrade_preview")["url"].split("?")[0]
    try:
        raw = src.read_bytes()
        got = comtrade.parse(raw, _now(), cap=_PREVIEW_CAP)
    except OSError as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read: %s' % (args.file, exc)) from None
    except comtrade.ComtradeInvalid as exc:
        return _failed("E_COMTRADE_INVALID", '"%s" is not a usable Comtrade response: %s' % (args.file, exc), manual)
    if not got.rows:
        return _failed("E_COMTRADE_INVALID", "\"%s\" holds no Comtrade rows that can be used (an empty data list, or "
                       "no row with a reporter, partner, year, flow and HS code); download the file again" % args.file,
                       manual)
    if not any(r.reporter == rep and r.cmd == hs and r.flow == flow and r.year == year for r in got.rows):
        return _failed("E_COMTRADE_INVALID", "\"%s\" has no rows for reporter %s, HS %s, flow %s, %d: check the "
                       "--reporter, --hs, --flow and --year you gave" % (args.file, label, hs, flow, year), manual)
    dest = _unique(_folder(data), _stem(label, hs, flow, year))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(src), str(dest))
    io_utf8.atomic_write_json(dest.with_name(dest.name + ".meta.json"), {
        "url": None, "imported_from": src.name, "retrieved_at": got.retrieved_at,
        "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "reporter": label, "reporter_code": rep,
        "hs": hs, "flow": flow, "year": year, "endpoint": "import"})
    warnings = list(got.warnings)
    return _emit({"file": str(dest), "rows": len(got.rows), "count": got.count, "capped": got.capped,
                  "warnings": warnings, "credit": _credit()})


# ---------------------------------------------------------------- screen
def _warn(code: str, message: str) -> dict:
    return dataclasses.asdict(Issue(code, "warning", message))


def _load_saved(data: Path, warnings: List[dict], skipped: Optional[List[str]] = None) -> List[dict]:
    """Every saved Comtrade file with its meta and parsed rows; a file that cannot be read is skipped with a warning
    (and its name added to ``skipped``)."""
    out: List[dict] = []
    folder = _folder(data)
    if not folder.is_dir():
        return out
    for meta_path in sorted(folder.glob("*.json.meta.json")):
        path = meta_path.with_name(meta_path.name[:-len(".meta.json")])
        try:
            meta = io_utf8.read_json(meta_path)
            cap = _KEYED_CAP if meta.get("endpoint") == "comtrade_keyed" else _PREVIEW_CAP
            got = comtrade.parse(path.read_bytes(), meta["retrieved_at"], cap=cap)
            entry = {"path": path, "meta": meta, "fetch": got, "year": int(meta["year"]),
                     "reporter_code": str(meta["reporter_code"]), "hs": str(meta["hs"]), "flow": str(meta["flow"])}
        except (OSError, ValueError, KeyError, TypeError):
            warnings.append(_warn("W_COMTRADE_FILE_SKIPPED", msg.en("msg_w_file_skipped", file=path.name)))
            if skipped is not None:
                skipped.append(path.name)
            continue
        try:
            entry["order"] = (meta["retrieved_at"], os.stat(str(meta_path)).st_mtime_ns, path.name)
        except OSError:
            entry["order"] = (meta["retrieved_at"], 0, path.name)
        out.append(entry)
    return out


def _by_year(saved: List[dict], code: str, hs: str, flow: str, warnings: List[dict], what: str) -> Dict[int, dict]:
    """One file per year: the newest by retrieved_at; a year covered twice is named in a warning."""
    groups: Dict[int, List[dict]] = {}
    for e in saved:
        if e["reporter_code"] == code and e["hs"] == hs and e["flow"] == flow:
            groups.setdefault(e["year"], []).append(e)
    chosen: Dict[int, dict] = {}
    for year, items in sorted(groups.items()):
        items.sort(key=lambda e: e["order"])
        chosen[year] = items[-1]
        if len(items) > 1:
            warnings.append(_warn("W_COMTRADE_DUPLICATE", msg.en(
                "msg_w_duplicate_files", count=len(items), what=what, year=year,
                files=", ".join(e["path"].name for e in items), when=items[-1]["meta"]["retrieved_at"])))
    return chosen


def _plain(obj):
    """JSON-ready: Decimal as its exact text, every key a string."""
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    return obj


def _row_value(entry: Optional[dict], partner: str, code: str, hs: str, flow: str, year: int) -> Optional[Decimal]:
    if entry is None:
        return None
    for r in entry["fetch"].rows:
        if r.reporter == code and r.partner == partner and r.cmd == hs and r.flow == flow and r.year == year:
            return r.value
    return None


def _source(entry: dict) -> dict:
    meta = entry["meta"]
    out = {"file": entry["path"].name, "reporter": meta["reporter"], "flow": meta["flow"], "year": meta["year"],
           "url": meta.get("url"), "retrieved_at": meta["retrieved_at"], "credit": _credit()}
    if meta.get("imported_from"):
        out["imported_from"] = meta["imported_from"]
    return out


def _cmd_screen(args) -> int:
    today = _today(args.today)
    data = Path(args.data)
    label, rep = _country(args.reporter)
    olabel, org = _country(args.origin)
    hs = _hs(args.hs)
    price = None
    if args.price_usd_per_kg is not None:
        price = _number(args.price_usd_per_kg, "--price-usd-per-kg")
        if price <= 0:
            raise _Blocked("E_INPUT_INVALID", "--price-usd-per-kg must be above zero")
    warnings: List[dict] = []
    skipped: List[str] = []
    saved = _load_saved(data, warnings, skipped)
    imports = _by_year(saved, rep, hs, "M", warnings, msg.en("msg_what_imports", reporter=label, hs=hs))
    window = range(today.year - _YEARS, today.year)  # the last six complete calendar years
    years = [y for y in window if y in imports]
    if not years:
        message = ("no saved Comtrade imports for %s HS %s in %d-%d; run `market fetch %s %s` or `market import "
                   "<file> --reporter %s --hs %s --flow M --year <year>`"
                   % (label, hs, window[0], window[-1], label, hs, label, hs))
        if skipped:  # files exist, but could not be read: say so, and which
            message += (". %d saved file(s) could not be read and were skipped: %s; fetch or import them again"
                        % (len(skipped), ", ".join(skipped)))
        return _emit({"errors": _dicts([Issue("E_NO_FETCHES", "error", message)]), "warnings": warnings}, 2)
    fig = market.figures([imports[y]["fetch"] for y in years], label, olabel, hs)
    series = fig["series"]
    fc = market.forecast(series) if series else None
    gaps = list(fig["gaps"]) + [msg.en("msg_gap_no_saved", year=y) for y in window if y not in imports]
    if fc is None:
        gaps.append(msg.en("msg_gap_no_forecast"))
    latest = fig["latest_year"]
    exports = _by_year(saved, org, hs, "X", warnings, msg.en("msg_what_exports", origin=olabel, hs=hs))
    exp_entry = exports.get(latest) if latest is not None else None
    imp_value = _row_value(imports.get(latest), org, rep, hs, "M", latest) if latest is not None else None
    exp_value = _row_value(exp_entry, rep, org, hs, "X", latest) if latest is not None else None
    mir = market.mirror(imp_value, exp_value)
    sc = market.score(fig, price)
    gaps += mir["gaps"] + sc["gaps"]
    used = [imports[y] for y in years] + ([exp_entry] if exp_entry is not None else [])
    report = {"reporter": label, "origin": olabel, "hs": hs, "date": today.isoformat(), "years": years,
              "figures": {k: v for k, v in fig.items() if k not in ("gaps", "warnings")},
              "forecast": fc, "mirror": {k: v for k, v in mir.items() if k != "gaps"},
              "score": {k: v for k, v in sc.items() if k != "gaps"},
              "sources": [_source(e) for e in used], "credit": _credit(),
              "warnings": warnings + fig["warnings"], "gaps": gaps}
    path = Path(args.out) if args.out else data / "reports" / ("market-%s-%s-%s.json" % (label, hs, today.isoformat()))
    report["report_file"] = str(path)
    report = _plain(report)
    io_utf8.atomic_write_json(path, report)
    return _emit(report)


# ---------------------------------------------------------------- wiring
def register(sub, common) -> None:
    group = sub.add_parser("market", help="market research from UN Comtrade: fetch, import and screen")
    cmds = group.add_subparsers(dest="market_command", required=True)
    p = cmds.add_parser("fetch", parents=[common], help="download yearly import (and export) totals and save them")
    p.add_argument("reporter", help="the importing country, ISO alpha-2 such as UZ")
    p.add_argument("hs", help="HS code of 2, 4 or 6 digits, as text")
    p.add_argument("--years", help="a range such as 2020-2025 (default: the last six complete years)")
    p.add_argument("--origin", help="also fetch this country's exports to the reporter, for the mirror check")
    p.add_argument("--key-file", help="a file holding your Comtrade key (or set COMTRADE_API_KEY); sent as a header only")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_fetch)
    p = cmds.add_parser("import", parents=[common], help="read a Comtrade response you saved yourself")
    p.add_argument("file")
    p.add_argument("--reporter", required=True)
    p.add_argument("--hs", required=True)
    p.add_argument("--flow", required=True, choices=("M", "X"), help="M imports, X exports")
    p.add_argument("--year", required=True, type=int)
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_import)
    p = cmds.add_parser("screen", parents=[common], help="figures, forecast, mirror check and score from saved files")
    p.add_argument("reporter")
    p.add_argument("hs")
    p.add_argument("--origin", required=True, help="the exporting country, ISO alpha-2 such as TR")
    p.add_argument("--price-usd-per-kg", help="your price, compared with the market unit price (not scored)")
    p.add_argument("--out", help="report file (default <data>/reports/market-<reporter>-<hs>-<date>.json)")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_screen)
