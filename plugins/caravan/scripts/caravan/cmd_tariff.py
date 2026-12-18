"""The ``tariff`` command group: HS-6 duty rates from World Bank WITS, as ``extra_rates`` rows for the landed cost."""
from __future__ import annotations

import dataclasses
from datetime import date
from pathlib import Path

from . import comtrade, fetch, hscode, io_utf8, packs, wits
from .cliutil import _Blocked, _dicts, _emit
from .cmd_cost import _today
from .issues import Issue

_MANUAL_URL = "https://wits.worldbank.org/tariff/trains/country-details.aspx"


def _numeric(text: str, what: str) -> str:
    """WITS' ISO numeric code (not Comtrade's, which differs for a few countries); WORLD is 000."""
    raw = (text or "").strip().upper()
    if raw in ("WORLD", "000"):
        return "000"
    try:
        return comtrade.m49_table()[raw]["iso_numeric"]
    except KeyError:
        raise _Blocked("E_COUNTRY", "%s %r is not a country: use a two-letter ISO code such as UZ%s"
                       % (what, text, comtrade.MONACO if raw == "MC" else "")) from None


def _warn(code: str, message: str) -> dict:
    return dataclasses.asdict(Issue(code, "warning", message))


def _discard(dest: Path) -> None:
    """Remove a fetched body that held no usable data, with its meta file."""
    for p in (dest, dest.with_name(dest.name + ".meta.json")):
        try:
            p.unlink()
        except OSError:
            pass


def _cmd_wits(args) -> int:
    today = _today(args.today)
    data = Path(args.data)
    reporter = _numeric(args.reporter, "reporter")
    partner = _numeric(args.partner, "--partner")
    try:
        hs6 = hscode.normalize(args.hs6)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc)) from None
    if len(hs6) != 6:
        raise _Blocked("E_INPUT_INVALID", "tariff wits takes an HS-6 code; %r has %d digits" % (args.hs6, len(hs6)))
    year = args.year.strip() if args.year else "All"
    if year != "All" and not (year.isdigit() and len(year) == 4):
        raise _Blocked("E_INPUT_INVALID", "--year must be a four-digit year or All, got %r" % args.year)
    info = fetch.source("wits")
    url = fetch.build_url("wits", reporter=reporter, partner=partner, product=hs6, year=year)
    dest = data / fetch.FETCHES / "wits" / ("%s-%s-%s-%s.json" % (reporter, hs6, partner, year))
    manual = {"url": url, "save_to": str(dest),
              "then": "download it in a browser (or from %s), then give the rates to `landed` as extra_rates rows "
                      "by hand" % _MANUAL_URL}

    def failed(code: str, message: str) -> int:
        return _emit({"errors": _dicts([Issue(code, "error", message)]), "warnings": [], "manual": manual}, 2)

    try:
        fetch.download(url, dest, max_bytes=info["max_bytes"], redirect_hosts=info["redirect_hosts"])
    except fetch.FetchError as exc:
        return failed("E_FETCH_FAILED", "the WITS tariff call failed: %s" % exc)
    try:
        meta = io_utf8.read_json(dest.with_name(dest.name + ".meta.json"))
        retrieved = meta["retrieved_at"]
    except (OSError, ValueError, KeyError):
        retrieved = today.isoformat()
    try:
        records = wits.parse(dest.read_bytes(), retrieved)
    except (OSError, wits.WitsInvalid) as exc:
        _discard(dest)
        return failed("E_WITS_INVALID", "the WITS answer is not usable tariff data: %s" % exc)
    if not records:
        _discard(dest)
        return failed("E_WITS_NO_DATA", "WITS has no tariff data for reporter %s, partner %s, HS %s, year %s"
                      % (args.reporter.upper(), args.partner.upper(), hs6, year))
    rows = wits.rate_rows(records, hs6, today)
    data_year = max(r["year"] for r in records)
    warnings = [_warn("W_TARIFF_AVERAGE", "these rates are the simple average of the ad valorem rates over the national "
                      "tariff lines inside the HS-6 code %s, not the rate of one national line; confirm the line's "
                      "rate with a customs broker" % hs6)]
    if packs.stale(date(data_year, 12, 31), today):
        warnings.append(_warn("W_RATE_STALE", "the latest WITS data for this code is for %d, more than 12 months "
                              "before %s; the rate may have changed" % (data_year, today.isoformat())))
    result = {"reporter": args.reporter.upper(), "partner": args.partner.upper(), "hs6": hs6, "year": data_year,
              "extra_rates": rows, "warnings": warnings, "credit": info["credit"], "file": str(dest)}
    report = data / "reports" / ("tariff-wits-%s-%s-%s.json" % (args.reporter.upper(), hs6, today.isoformat()))
    result["report_file"] = str(report)
    io_utf8.atomic_write_json(report, result)
    return _emit(result)


def register(sub, common) -> None:
    group = sub.add_parser("tariff", help="duty rates from World Bank WITS")
    cmds = group.add_subparsers(dest="tariff_command", required=True)
    p = cmds.add_parser("wits", parents=[common], help="the HS-6 average duty as extra_rates rows for `cost landed`")
    p.add_argument("reporter", help="the importing country, ISO alpha-2 such as UZ")
    p.add_argument("hs6", help="HS-6 code, as text")
    p.add_argument("--partner", required=True, help="the exporting country, as a two-letter code (WORLD for all)")
    p.add_argument("--year", help="a year, or All (default): the latest year with data is used")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_wits)
