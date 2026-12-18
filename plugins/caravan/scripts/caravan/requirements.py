"""Product requirements by destination (Task 29): what the destination pack records for a line's HS code, such as
certification, label language and marking. Caravan reports the rows the pack holds; it never says a product needs
nothing, and it gives no legal opinion. No row means "nothing recorded in the <CC> pack; check your rules"."""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from . import packs
from .labels import label

FILE_NAME = "requirements.json"
RESULTS = ("recorded", "partly_recorded", "nothing_recorded", "no_pack", "not_run")


def for_line(pack: Optional[packs.Pack], hs: Optional[str]) -> List[packs.Requirement]:
    """Every row of ``pack`` whose code is a prefix of ``hs`` (they add up), longest code first; file order within a
    code. An empty list for no pack, no HS code or no row: that is "nothing recorded", never "nothing required"."""
    if pack is None or not hs:
        return []
    try:
        digits = packs.normalise_code(hs)
    except ValueError:
        return []
    hits = [r for r in packs.requirements(pack) if digits.startswith(r.code)]
    return sorted(hits, key=lambda r: -len(r.code))


def _row(r: packs.Requirement, as_of: date) -> dict:
    stale = r.checked_on is not None and packs.stale(r.checked_on, as_of)
    return {"code": r.code, "kind": r.kind, "requirement": r.requirement, "language": r.language, "source": r.source,
            "checked_on": r.checked_on.isoformat() if r.checked_on else None, "to_confirm": r.to_confirm,
            "stale": stale, "note": r.note, "mark": packs.TO_CONFIRM_MARK if r.to_confirm else ""}


def words(result: str, cc: str, lang: str = "en", to_confirm: bool = False, stale: bool = False, why: str = "",
          no_hs: str = "") -> str:
    """The summary phrase of ``result`` (one of RESULTS) in ``lang``, with the to-confirm and stale notes added."""
    if result == "not_run":
        return label("rq_v_not_run", lang).format(why=why)
    key = {"recorded": "rq_v_recorded", "partly_recorded": "rq_v_partly", "nothing_recorded": "rq_v_nothing",
           "no_pack": "rq_v_no_pack"}[result]
    parts = [label(key, lang).format(cc=cc)]
    if no_hs:
        parts.append(label("rq_note_no_hs", lang).format(lines=no_hs))
    if to_confirm:
        parts.append(label("rq_note_to_confirm", lang))
    if stale:
        parts.append(label("rq_note_stale", lang))
    return "; ".join(parts)


def build(data_dir, s, as_of: date, lang: str = "en", roots: Optional[list] = None) -> dict:
    """The content of ``shipments/<id>/requirements.json``: per line its rows, or "nothing recorded", and the check
    summary ``{"result", "as_of", "words"}`` the deal page reads (C21). A row checked more than 12 months before
    ``as_of`` is marked stale. Raises packs.PackError when the destination pack does not validate."""
    cc = (s.destination or "").strip().upper()
    pack = packs.load_pack(cc, data_dir, roots) if cc else None
    lines = []
    for ln in s.lines:
        entry = {"line": ln.no, "sku": ln.sku, "hs": ln.hs_code, "rows": []}
        if not cc:
            entry["state"] = "not_run"
            entry["reason"] = label("rq_why_no_destination", lang)
        elif not ln.hs_code:
            entry["state"] = "no_hs"
            entry["reason"] = label("rq_why_no_hs", lang).format(lines=ln.no)
        elif pack is None:
            entry["state"] = "no_pack"
            entry["reason"] = label("rq_v_no_pack", lang).format(cc=cc)
        else:
            rows = [_row(r, as_of) for r in for_line(pack, ln.hs_code)]
            entry["rows"] = rows
            entry["state"] = "rows" if rows else "nothing_recorded"
            if not rows:
                entry["reason"] = label("rq_v_nothing", lang).format(cc=cc)
        lines.append(entry)
    missing = [str(e["line"]) for e in lines if e["state"] == "no_hs"]
    looked_up = [e for e in lines if e["state"] not in ("no_hs", "not_run")]
    with_rows = [e for e in lines if e["rows"]]
    why = ""
    if not lines:
        result, why = "not_run", label("rq_why_no_lines", lang)
    elif not cc:
        result, why = "not_run", label("rq_why_no_destination", lang)
    elif not looked_up:
        result, why = "not_run", label("rq_why_no_hs", lang).format(lines=", ".join(missing))
    elif pack is None:
        result = "no_pack"
    elif not with_rows:
        result = "nothing_recorded"
    elif len(with_rows) == len(looked_up):
        result = "recorded"
    else:
        result = "partly_recorded"
    every = [r for e in lines for r in e["rows"]]
    return {"result": result, "as_of": as_of.isoformat(),
            "words": words(result, cc, lang, any(r["to_confirm"] for r in every), any(r["stale"] for r in every), why,
                           ", ".join(missing)),
            "shipment": s.id, "destination": cc, "lines": lines,
            "note": "Caravan lists what the pack records; it gives no legal opinion, and a line with no row is not a line "
                    "that needs nothing"}
