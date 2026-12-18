"""The ``cost`` command group: landed cost, the quotation priced from it, shipment volume and chargeable weight."""
from __future__ import annotations

import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

from . import checks, history, io_utf8, landed, pricing, xlsx
from .cliutil import _Blocked, _dicts, _emit
from .docmodel import parse_decimal
from .issues import errors


def _today(text: Optional[str]) -> date:
    if text is None:
        return date.today()
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError(text)
        return date.fromisoformat(text)
    except ValueError:
        raise _Blocked("E_INPUT_INVALID", "--today must be a date as YYYY-MM-DD, got %r" % text) from None


def _number(text: str, name: str) -> Decimal:
    try:
        return parse_decimal(text.strip(), name)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc)) from None


def _read_input(path: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read as JSON: %s' % (path, exc))


def _cmd_landed(args) -> int:
    today = _today(args.today)
    data = _read_input(args.input)
    try:
        result = landed.compute(data, today, data_dir=Path(args.data))
    except landed.LandedError as exc:
        return _emit({"errors": _dicts(exc.issues), "warnings": []}, 2)
    return _emit(result)


def _write_workings(path: Path, rows) -> None:
    """The workbook under a temporary name in its folder, then moved into place (as `doc build` does)."""
    from . import cli  # late: cli imports this module
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cli._temp_name(path.parent, path.stem, ".xlsx")
    try:
        xlsx.write_workbook(tmp, [("workings", rows)])
        os.replace(str(tmp), str(path))
    except ValueError as exc:  # a text an xlsx cell cannot hold, such as a control character
        raise _Blocked("E_INPUT_INVALID", "the workings cannot be written: %s" % exc)
    except OSError:
        raise cli._locked(path)
    finally:
        cli._remove(tmp)


def _cmd_quote(args) -> int:
    """Price the landed input under one rule and margin; write the quotation input and the internal workings."""
    from . import cli  # late: cli imports this module
    today = _today(args.today)
    margin, margin_issues = pricing.parse_margin(args.margin)
    if errors(margin_issues):
        return _emit({"errors": _dicts(margin_issues), "warnings": []}, 2)
    data_dir = Path(args.data)
    data = _read_input(args.input)
    profile = cli._load_profile(data_dir)
    try:
        result = landed.compute(data, today, data_dir=data_dir)
        q = pricing.quote(result, args.rule, margin, args.separate_costs)
    except (landed.LandedError, pricing.QuoteError) as exc:
        return _emit({"errors": _dicts(exc.issues), "warnings": _dicts(margin_issues)}, 2)
    try:
        doc = pricing.quotation_input(result, q, args.doc_id, args.place, args.inland, data["mode"],
                                      today.isoformat(), profile.default_langs)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    warnings = (_dicts(margin_issues + checks.mode_warnings(args.rule, data["mode"], args.inland)) + q["warnings"]
                + result["issues"])
    stem = cli._UNSAFE_NAME.sub("_", args.doc_id).strip()
    out = Path(args.out) if args.out else data_dir / "documents" / ("quotation_%s.json" % stem)
    workings = data_dir / "workings" / ("workings_%s.xlsx" % stem)  # kept apart from the buyer's files
    if not args.force:
        taken = [p for p in (out, workings) if p.exists()]
        if taken:
            raise _Blocked("E_QUOTE_EXISTS", "\"%s\" already exists for doc id %r; give the quotation a new doc id, "
                           "or use --force to replace it" % (taken[0].name, args.doc_id))
    rows = pricing.workings_rows(result, q, args.doc_id, args.place, warnings)
    try:  # the quotation input first: it is the file other commands read, the workings are only for the owner
        io_utf8.atomic_write_json(out, doc)
    except OSError:
        raise cli._locked(out)
    _write_workings(workings, rows)
    try:  # the per-unit costs `doc build --final` reads for the price history; internal, under workings/
        history.write_costs(data_dir, args.doc_id, q["currency"], history.unit_costs(q, result))
    except OSError:
        raise cli._locked(history.costs_file(data_dir, args.doc_id))
    return _emit(dict(q, warnings=warnings, files=[str(out.resolve()), str(workings.resolve())]))


def _cmd_cbm(args) -> int:
    parts = re.split(r"[xX×*]", args.dims)
    if len(parts) != 3:
        raise _Blocked("E_INPUT_INVALID", "--dims must be length x width x height in cm, such as 60x40x30, got %r"
                       % args.dims)
    sizes = [_number(p, name) for p, name in zip(parts, ("length", "width", "height"))]
    try:
        volume = landed.cbm(*sizes, args.boxes)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    return _emit({"cbm": str(volume), "dims_cm": [str(s) for s in sizes], "boxes": args.boxes})


def _cmd_chargeable(args) -> int:
    gross, volume = _number(args.gross, "gross"), _number(args.volume, "volume")
    try:
        kg = landed.chargeable_kg(gross, volume, args.mode)
    except ValueError as exc:
        raise _Blocked("E_INPUT_INVALID", str(exc))
    return _emit({"chargeable_kg": str(kg), "mode": args.mode, "kg_per_m3": landed.chargeable_factor(args.mode),
                  "note": landed.chargeable_note()})


def register(sub, common) -> None:
    group = sub.add_parser("cost", help="landed cost, volume and chargeable weight")
    cmds = group.add_subparsers(dest="cost_command", required=True)
    p = cmds.add_parser("landed", parents=[common], help="landed cost from EXW to the buyer's door")
    p.add_argument("input", help="the landed-cost input JSON")
    p.add_argument("--today", help="the date staleness is judged on (default: today), YYYY-MM-DD")
    p.set_defaults(func=_cmd_landed)
    p = cmds.add_parser("quote", parents=[common], help="a quotation priced from the landed cost and a margin")
    p.add_argument("input", help="the landed-cost input JSON")
    p.add_argument("--rule", required=True, help="the Incoterms 2020 rule, such as CIP")
    p.add_argument("--place", required=True, help="the named place, such as Tashkent")
    p.add_argument("--margin", required=True, help="the margin on the price in percent, such as 18 or 18%%")
    p.add_argument("--doc-id", required=True, dest="doc_id", help="the quotation's document id")
    p.add_argument("--inland", action="store_true", help="the named place is inland, not a port")
    p.add_argument("--separate-costs", action="store_true", dest="separate_costs",
                   help="show the freight and insurance the rule includes apart, at cost")
    p.add_argument("--today", help="the issue date and the date staleness is judged on (default: today), YYYY-MM-DD")
    p.add_argument("--force", action="store_true", help="replace the files of an earlier quotation with this doc id")
    p.add_argument("--out", help="the quotation input file (default <data>/documents/quotation_<ID>.json)")
    p.set_defaults(func=_cmd_quote)
    p = cmds.add_parser("cbm", parents=[common], help="volume in m³ of a number of boxes")
    p.add_argument("--dims", required=True, help="outer box size in cm, LxWxH, e.g. 60x40x30")
    p.add_argument("--boxes", required=True, type=int)
    p.set_defaults(func=_cmd_cbm)
    p = cmds.add_parser("chargeable", parents=[common], help="chargeable weight by transport mode")
    p.add_argument("--gross", required=True, help="gross weight in kg")
    p.add_argument("--volume", required=True, help="volume in m³")
    p.add_argument("--mode", required=True, help="air, road or sea")
    p.set_defaults(func=_cmd_chargeable)
