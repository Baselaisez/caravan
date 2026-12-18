"""The load planner: how many pallets, and which container or trailer (Plan 4B, Task 26).

An estimate for the user, never a statement that a load is allowed. Each line is planned on its own (no mixed
pallets), the box in the better of its two floor orientations with its height upright; the pallets then go into
the equipment in the better of two uniform grids. A real loader may fit more. A missing value stays ``None``: a
box with no size is "not planned", and a payload that is not known is never treated as 0."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import sheets
from .labels import bilingual, label

_DATA = Path(__file__).parent / "data" / "equipment.json"
_KG = Decimal("0.001")
DASH = None


class LoadPlanError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass
class Pallet:
    length_mm: int
    width_mm: int
    height_mm: int  # the empty pallet's own height
    tare_kg: Decimal
    max_height_mm: int  # the load height, pallet included
    stack: int = 1  # 1, or 2 when loaded pallets may be stacked two high


@dataclass
class LinePlan:
    no: int
    boxes: int
    per_layer: int
    layers: int
    per_pallet: int
    pallets: int
    pallet_height_mm: int
    gross_kg: Optional[Decimal]
    cbm: Decimal
    reason: Optional[str]  # a code when the line is not planned: size_missing, no_boxes, too_long, too_tall
    reason_args: Dict[str, object] = field(default_factory=dict)  # the figures its text shows


@dataclass
class Fit:
    equipment: str
    places: int
    used: int
    ldm: Optional[Decimal]
    payload_kg: Optional[Decimal]
    fits: bool
    needs: Optional[str]  # a code when it does not fit: none_planned, too_high, short, payload
    needs_args: Dict[str, object] = field(default_factory=dict)


def _check_pallet(p: Pallet) -> None:
    if min(p.length_mm, p.width_mm, p.height_mm, p.max_height_mm) <= 0 or p.tare_kg < 0 or p.stack not in (1, 2):
        raise LoadPlanError("E_INPUT_INVALID", "the pallet needs a positive length, width, height and load height, "
                            "a tare of 0 or more, and a stack of 1 or 2")


def _unplanned(no: int, boxes, reason: str, **args) -> LinePlan:
    return LinePlan(no, boxes if isinstance(boxes, int) and boxes > 0 else 0, 0, 0, 0, 0, 0, None, Decimal(0), reason,
                    dict(args, no=no))


def _grid(a: int, b: int, length: int, width: int) -> int:
    return (length // a) * (width // b)


def plan_line(no: int, box_mm: Optional[Tuple[int, int, int]], boxes: Optional[int], gross_kg_per_box: Optional[Decimal],
              pallet: Pallet) -> LinePlan:
    """One line on its own pallets. The layers are (load height - pallet height) // box height."""
    _check_pallet(pallet)
    if (box_mm is None or len(box_mm) != 3 or any(not isinstance(x, int) or isinstance(x, bool) or x <= 0 for x in box_mm)):
        return _unplanned(no, boxes, "size_missing")
    if not isinstance(boxes, int) or isinstance(boxes, bool) or boxes <= 0:
        return _unplanned(no, boxes, "no_boxes")
    a, b, h = box_mm
    per_layer = max(_grid(a, b, pallet.length_mm, pallet.width_mm), _grid(b, a, pallet.length_mm, pallet.width_mm))
    if per_layer == 0:
        return _unplanned(no, boxes, "too_long", a=a, b=b, l=pallet.length_mm, w=pallet.width_mm)
    free = pallet.max_height_mm - pallet.height_mm
    layers = free // h if free > 0 else 0
    if layers == 0:
        return _unplanned(no, boxes, "too_tall", h=h, free=max(free, 0), max=pallet.max_height_mm)
    per_pallet = per_layer * layers
    gross = None if gross_kg_per_box is None else (gross_kg_per_box * boxes).quantize(_KG, ROUND_HALF_UP)
    return LinePlan(no, boxes, per_layer, layers, per_pallet, -(-boxes // per_pallet), pallet.height_mm + layers * h,
                    gross, Decimal(a * b * h) * boxes / Decimal(10 ** 9), None)


def _payload(equipment: dict) -> Optional[Decimal]:
    value = equipment.get("payload_kg")
    return None if value is None else Decimal(str(value))


def fit(pallets: int, pallet: Pallet, equipment: dict, total_kg: Optional[Decimal]) -> Fit:
    """The pallets in one equipment: the better of two uniform grids. LDM (road only) is the rows the floor places
    take, times the pallet side along the length. Two high only when two loaded pallets fit under the roof."""
    _check_pallet(pallet)
    name = equipment["name"]
    length, width, height = equipment["inner_mm"]
    payload = _payload(equipment)
    # grid A: the pallet's length along the equipment's length; grid B: turned
    grids = [(_grid(pallet.length_mm, pallet.width_mm, length, width), width // pallet.width_mm, pallet.length_mm),
             (_grid(pallet.width_mm, pallet.length_mm, length, width), width // pallet.length_mm, pallet.width_mm)]
    floor, across, side = max(grids, key=lambda g: g[0])
    high = 2 if pallet.stack == 2 and 2 * pallet.max_height_mm <= height else 1
    places = floor * high if pallet.max_height_mm <= height else 0
    road = bool(equipment.get("road"))
    ldm = None
    if road and pallets > 0 and across > 0:
        floor_pallets = -(-pallets // high)
        rows = -(-floor_pallets // across)
        ldm = Decimal(rows * side) / 1000
    needs, args = None, {}
    if pallets <= 0:
        needs = "none_planned"
    elif pallet.max_height_mm > height:
        needs, args = "too_high", {"max": pallet.max_height_mm, "inside": height}
    elif pallets > places:
        needs, args = "short", {"needed": pallets, "places": places, "short": pallets - places}
    elif payload is not None and total_kg is not None and total_kg > payload:
        needs, args = "payload", {"kg": _kg(total_kg), "payload": _kg(payload)}
    return Fit(name, places, pallets, ldm, payload, needs is None, needs, args)


def plan(lines: Sequence[LinePlan], pallet: Pallet, equipment_list: Sequence[dict]) -> dict:
    planned = [l for l in lines if l.reason is None]
    pallets = sum(l.pallets for l in planned)
    cbm = sum((l.cbm for l in planned), Decimal(0))
    known = all(l.gross_kg is not None for l in planned) and bool(planned)
    goods = sum((l.gross_kg for l in planned), Decimal(0)) if known else None
    tare = pallet.tare_kg * pallets
    gross = goods + tare if goods is not None else None
    return {"lines": list(lines), "unplanned": [l for l in lines if l.reason is not None], "pallets": pallets,
            "cbm": cbm, "goods_kg": goods, "tare_kg": tare, "gross_kg": gross, "pallet": pallet,
            "complete": all(l.reason is None for l in lines) and bool(lines),
            "fits": [fit(pallets, pallet, e, gross) for e in equipment_list]}


# ---------------------------------------------------------------- equipment data
def _bad(message: str) -> LoadPlanError:
    return LoadPlanError("E_INPUT_INVALID", message)


def load_equipment(path: Optional[Path] = None) -> List[dict]:
    """The equipment list: ``data/equipment.json``, or the user's own file (their carrier's figures)."""
    where = str(path) if path else "data/equipment.json"
    try:
        with open(path or _DATA, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as exc:
        raise _bad("the equipment file %s cannot be read: %s" % (where, exc))
    items = raw.get("equipment") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise _bad("%s must hold a list of equipment" % where)
    seen = set()
    for e in items:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not e["name"]:
            raise _bad("%s: every equipment needs a name" % where)
        inner = e.get("inner_mm")
        if (not isinstance(inner, list) or len(inner) != 3
                or any(not isinstance(x, int) or isinstance(x, bool) or x <= 0 for x in inner)):
            raise _bad('%s: "%s" needs inner_mm as three whole numbers (length, width, height)' % (where, e["name"]))
        pay = e.get("payload_kg")
        if pay is not None and (isinstance(pay, bool) or not isinstance(pay, (int, float)) or pay <= 0):
            raise _bad('%s: "%s" payload_kg must be a positive number or null' % (where, e["name"]))
        key = e.get("id", e["name"])
        if key in seen:
            raise _bad("%s: %s is listed twice" % (where, key))
        seen.add(key)
    return items


def equipment_note() -> str:
    with open(_DATA, encoding="utf-8") as f:
        return json.load(f)["note"]


# ---------------------------------------------------------------- the sheet
LABEL_KEYS = ["lp_r_size_missing", "lp_r_no_boxes", "lp_r_too_long", "lp_r_too_tall", "lp_n_none_planned", "lp_n_too_high",
              "lp_n_short", "lp_n_payload", "lp_pallet_desc", "lp_title", "lp_banner", "lp_pallet", "lp_pallets", "lp_cbm", "lp_goods_kg", "lp_tare_kg", "lp_gross_kg",
              "lp_lines_title", "lp_fit_title", "lp_line", "lp_per_layer", "lp_layers", "lp_per_pallet", "lp_height",
              "lp_remark", "lp_equipment", "lp_places", "lp_used", "lp_ldm", "lp_payload", "lp_fits", "lp_needs",
              "lp_yes", "lp_no", "lp_note_estimate", "lp_note_payload", "lp_note_typical", "lp_note_unplanned",
              "lp_shipment", "lp_not_known"]


def say(prefix: str, code: Optional[str], args: dict, langs: Sequence[str]) -> Optional[str]:
    """The text of a reason or needs code (``lp_r_*`` / ``lp_n_*``) in each language, joined like a bilingual label."""
    if code is None:
        return None
    return " / ".join(label("%s_%s" % (prefix, code), lang).format(**args) for lang in langs)


def reason_text(line: LinePlan, langs: Sequence[str] = ("en",)) -> Optional[str]:
    return say("lp_r", line.reason, line.reason_args, langs)


def needs_text(f: Fit, langs: Sequence[str] = ("en",)) -> Optional[str]:
    return say("lp_n", f.needs, f.needs_args, langs)


def _kg(value: Optional[Decimal]) -> Optional[str]:
    if value is None:
        return None
    return format(Decimal(value).quantize(_KG).normalize(), "f")


def _cbm(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), ROUND_HALF_UP))


def _ldm(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else format(value.normalize(), "f")


def sheet(result: dict, s: str, langs: List[str], issue_date: str) -> sheets.Sheet:
    p: Pallet = result["pallet"]
    langs = list(langs)
    yes, no = bilingual("lp_yes", langs), bilingual("lp_no", langs)
    unk = bilingual("lp_not_known", langs)
    fields = [
        sheets.Field("shipment", "lp_shipment", s),
        sheets.Field("pallet", "lp_pallet", say("lp", "pallet_desc", {
            "l": p.length_mm, "w": p.width_mm, "h": p.height_mm, "tare": _kg(p.tare_kg), "max": p.max_height_mm,
            "stack": p.stack}, langs)),
        sheets.Field("pallets", "lp_pallets", str(result["pallets"])),
        sheets.Field("cbm", "lp_cbm", _cbm(result["cbm"])),
        sheets.Field("goods_kg", "lp_goods_kg", _kg(result["goods_kg"])),
        sheets.Field("tare_kg", "lp_tare_kg", _kg(result["tare_kg"])),
        sheets.Field("gross_kg", "lp_gross_kg", _kg(result["gross_kg"])),
    ]
    line_cols = [sheets.Column(k, l) for k, l in (
        ("no", "lp_line"), ("boxes", "boxes"), ("per_layer", "lp_per_layer"), ("layers", "lp_layers"),
        ("per_pallet", "lp_per_pallet"), ("pallets", "lp_pallets"), ("height", "lp_height"),
        ("gross_kg", "gross_weight"), ("cbm", "lp_cbm"), ("remark", "lp_remark"))]
    rows = []
    for l in result["lines"]:
        ok = l.reason is None
        rows.append({"no": str(l.no), "boxes": str(l.boxes) if l.boxes else None,
                     "per_layer": str(l.per_layer) if ok else None, "layers": str(l.layers) if ok else None,
                     "per_pallet": str(l.per_pallet) if ok else None, "pallets": str(l.pallets) if ok else None,
                     "height": str(l.pallet_height_mm) if ok else None, "gross_kg": _kg(l.gross_kg) if ok else None,
                     "cbm": _cbm(l.cbm) if ok else None, "remark": reason_text(l, langs)})
    fit_cols = [sheets.Column(k, l) for k, l in (
        ("equipment", "lp_equipment"), ("places", "lp_places"), ("used", "lp_used"), ("ldm", "lp_ldm"),
        ("payload", "lp_payload"), ("fits", "lp_fits"), ("needs", "lp_needs"))]
    fit_rows = [{"equipment": f.equipment, "places": str(f.places), "used": str(f.used), "ldm": _ldm(f.ldm),
                 "payload": _kg(f.payload_kg) if f.payload_kg is not None else unk, "fits": yes if f.fits else no,
                 "needs": needs_text(f, langs)} for f in result["fits"]]
    notes = [bilingual("lp_note_estimate", langs), bilingual("lp_note_typical", langs)]
    if any(f.payload_kg is None for f in result["fits"]):
        notes.append(bilingual("lp_note_payload", langs))
    if result["unplanned"]:
        notes.append(bilingual("lp_note_unplanned", langs))
    return sheets.Sheet(kind="loadplan", title="lp_title", langs=langs, issue_date=issue_date, number=None,
                        banner="lp_banner", fields=fields,
                        tables=[sheets.Table("lines", "lp_lines_title", line_cols, rows),
                                sheets.Table("fit", "lp_fit_title", fit_cols, fit_rows)],
                        notes=notes)
