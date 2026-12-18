"""The ``feasibility`` command group: ``feasibility build`` works the scenarios, the price worked back from the buyer's
prices, the gates, the verdict and a pilot, and writes the checked report (JSON, Markdown, HTML) to <data>/reports.
Every file is read as untrusted; any error exits 2 and writes nothing."""
from __future__ import annotations

from pathlib import Path

from . import cmd_report, feasibility, landed, pricing, report
from .cliutil import _Blocked, _dicts, _emit
from .cmd_cost import _today
from .issues import errors


def _cmd_build(args) -> int:
    today = _today(args.today)
    margin, margin_issues = pricing.parse_margin(args.margin)
    if errors(margin_issues):
        raise _Blocked("E_INPUT_INVALID", margin_issues[0].message)
    warnings = _dicts(margin_issues)
    data_dir = Path(args.data)
    load = cmd_report._load
    landed_input = load(args.landed, "landed cost input")
    market = load(args.market, "market screen") if args.market else None
    buyer = load(args.buyer, "buyer report") if args.buyer else None
    pilot = load(args.pilot, "pilot input") if args.pilot else None
    prices = None
    try:
        if args.buyer_prices:
            prices = feasibility.parse_buyer_prices(load(args.buyer_prices, "buyer prices"))
        result = feasibility.build(landed_input, args.rule, margin, today, market, buyer, prices, pilot, data_dir, None)
    except feasibility.FeasibilityError as exc:
        raise _Blocked(exc.code, exc.message) from None
    except (landed.LandedError, pricing.QuoteError) as exc:
        return _emit({"errors": _dicts(exc.issues), "warnings": warnings}, 2)
    rep = feasibility.make_report(result, args.lang, Path(args.landed).name,
                                  Path(args.buyer_prices).name if args.buyer_prices else None,
                                  Path(args.pilot).name if args.pilot else None)
    name = "feasibility-%s-%s.json" % (feasibility.file_stem(Path(args.landed).name), today.isoformat())
    files, issues = cmd_report.publish(rep, data_dir / "reports" / name)
    if issues:
        return cmd_report.blocked(issues, warnings)
    warnings += [dict(w, severity="warning") for w in result["landed_warnings"]]  # the landed-cost warnings, carried
    return _emit({"files": files, "verdict": result["verdict"], "gates": {k: g["status"] for k, g in result["gates"].items()},
                  "title": rep["title"], "warnings": warnings})


def register(sub, common) -> None:
    group = sub.add_parser("feasibility", help="the feasibility study: scenarios, price worked back, gates, verdict")
    cmds = group.add_subparsers(dest="feasibility_command", required=True)
    p = cmds.add_parser("build", parents=[common], help="work the feasibility study and write the report")
    p.add_argument("--landed", required=True, help="the landed cost input file (as for cost landed)")
    p.add_argument("--rule", required=True, help="the Incoterms rule the price is quoted under, such as CIP")
    p.add_argument("--margin", required=True, help="the target margin on the price in percent, such as 18")
    p.add_argument("--market", help="the file market screen wrote")
    p.add_argument("--buyer", help="the buyer report JSON that buyer report wrote")
    p.add_argument("--buyer-prices", help="JSON of line number to the buyer's unit price in minor units")
    p.add_argument("--pilot", help="a landed cost input for a pilot lot")
    p.add_argument("--lang", choices=report.LANGS, default="en")
    p.add_argument("--today", help="today as YYYY-MM-DD (tests and replays)")
    p.set_defaults(func=_cmd_build)
