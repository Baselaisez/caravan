"""The ``load`` command group: the pallet and container or trailer planner (Task 26). An estimate, never a loading order."""
from __future__ import annotations

import datetime
import json
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from . import cli, loadplan, sheets, shipment
from .cliutil import _Blocked, _emit, parse_day, parse_langs, parse_whole

_PALLET = re.compile(r"([0-9]{2,5})x([0-9]{2,5})", re.ASCII)
_DECIMAL = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", re.ASCII)


def _pallet(args) -> loadplan.Pallet:
    m = _PALLET.fullmatch(str(args.pallet))
    if not m:
        raise _Blocked("E_INPUT_INVALID", "--pallet must be the length and width in mm, such as 1200x800, got %r" % args.pallet)
    tare = str(args.tare)
    if not _DECIMAL.fullmatch(tare):
        raise _Blocked("E_INPUT_INVALID", "--tare must be a plain number of kg, such as 25, got %r" % args.tare)
    stack = parse_whole(str(args.stack), "--stack")
    if stack not in (1, 2):
        raise _Blocked("E_INPUT_INVALID", "--stack must be 1 or 2, got %r" % args.stack)
    return loadplan.Pallet(int(m.group(1)), int(m.group(2)), parse_whole(str(args.pallet_height), "--pallet-height"),
                           Decimal(tare), parse_whole(str(args.max_height), "--max-height"), stack)


def _boxes_file(path: str) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        out = {}
        for item in raw["lines"]:
            size = item["box_mm"]
            if (not isinstance(size, list) or len(size) != 3 or any(not isinstance(x, int) or isinstance(x, bool) for x in size)):
                raise ValueError("line %s: box_mm must be three whole numbers (length, width, height in mm)" % item["no"])
            if item["no"] in out:
                raise ValueError("line %s is listed twice" % item["no"])
            out[item["no"]] = tuple(size)
        return out
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise _Blocked("E_INPUT_INVALID", 'the boxes file "%s" cannot be read: %s (expected {"lines": [{"no": 1, "box_mm": '
                       '[600, 400, 400]}]})' % (path, exc))


def _from_cm(box_cm):
    if not box_cm:
        return None
    try:
        return tuple(int((Decimal(str(x)) * 10).quantize(Decimal(1), ROUND_HALF_UP)) for x in box_cm)
    except (InvalidOperation, ValueError, TypeError):
        return None


def _kg(d):
    return None if d is None else loadplan._kg(d)


def _cmd_plan(args) -> int:
    data_dir = Path(args.data)
    issue = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang) if args.lang else ["en"]
    profile = cli._load_profile(data_dir)
    pallet = _pallet(args)
    try:
        equipment = loadplan.load_equipment(Path(args.equipment_file) if args.equipment_file else None)
        s = shipment.load(data_dir, args.shipment)
        sizes = _boxes_file(args.boxes) if args.boxes else {}
        unknown = sorted(n for n in sizes if n not in {l.no for l in s.lines})
        if unknown:
            raise _Blocked("E_INPUT_INVALID", "the boxes file names line %s, which %s has no such line" % (
                ", ".join(str(n) for n in unknown), s.id))
        lines = []
        for l in s.lines:
            size = sizes.get(l.no) or _from_cm(l.box_cm)
            per_box = None if l.gross_kg is None or not l.boxes else l.gross_kg / l.boxes
            lines.append(loadplan.plan_line(l.no, size, l.boxes, per_box, pallet))
        result = loadplan.plan(lines, pallet, equipment)
        sh = loadplan.sheet(result, s.id, langs, issue.isoformat())
        with shipment.locked(data_dir, s.id):
            try:
                html, xlsx = sheets.write(sh, profile, shipment.folder(data_dir, s.id) / "loadplan", "loadplan")
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
    except loadplan.LoadPlanError as exc:
        raise _Blocked(exc.code, str(exc))
    except shipment.ShipmentError as exc:
        raise _Blocked(exc.code, str(exc))
    return _emit({
        "shipment": s.id, "pallets": result["pallets"], "cbm": loadplan._cbm(result["cbm"]),
        "goods_kg": _kg(result["goods_kg"]), "tare_kg": _kg(result["tare_kg"]), "gross_kg": _kg(result["gross_kg"]),
        "complete": result["complete"],
        "lines": [{"no": l.no, "boxes": l.boxes, "per_layer": l.per_layer, "layers": l.layers, "per_pallet": l.per_pallet,
                   "pallets": l.pallets} for l in result["lines"] if l.reason is None],
        "unplanned": [{"no": l.no, "code": l.reason, "reason": loadplan.reason_text(l)} for l in result["unplanned"]],
        "fits": [{"equipment": f.equipment, "places": f.places, "used": f.used,
                  "ldm": loadplan._ldm(f.ldm), "payload_kg": _kg(f.payload_kg), "fits": f.fits, "needs_code": f.needs, "needs": loadplan.needs_text(f)}
                 for f in result["fits"]],
        "note": "an estimate: a loader may fit more or less; your carrier's figures win",
        "html": str(html), "xlsx": str(xlsx)})


def register(sub, common) -> None:
    group = sub.add_parser("load", help="pallets and container or trailer: a load estimate")
    cmds = group.add_subparsers(dest="load_command", required=True)
    p = cmds.add_parser("plan", parents=[common], help="how many pallets, and which container or trailer (an estimate)")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--boxes", help='a JSON file {"lines": [{"no": 1, "box_mm": [l, w, h]}]}; else each line\'s box_cm')
    p.add_argument("--pallet", required=True, help="length and width in mm, such as 1200x800")
    p.add_argument("--pallet-height", required=True, help="the empty pallet's height in mm, such as 144")
    p.add_argument("--tare", required=True, help="one pallet's own weight in kg, such as 25")
    p.add_argument("--max-height", required=True, help="the load height in mm, pallet included, such as 1800")
    p.add_argument("--stack", default="1", help="2 when loaded pallets may be stacked two high (default 1)")
    p.add_argument("--equipment-file", help="your carrier's equipment sizes (default: the typical sizes shipped with Caravan)")
    p.add_argument("--lang", help="one or two of en, tr, ru (default en)")
    p.add_argument("--as-of", help="the sheet's date, YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_plan)
