"""Control-list import and a first-pass screen (Task 30, dual-use goods).

The user imports a control list they hold the right to use (CSV: entry, HS codes, keywords, note); no list ships with
Caravan. The screen reports a *possible hit* or "no hit in <lists>", always with what was not checked. It is a first
pass, not a legal opinion: it never says that goods are not controlled, cleared or free of a licence."""
from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path
from typing import List, Optional

from . import io_utf8, packs, shipment as shipment_mod
from .checks import _chpl_warning
from .labels import label
from .lock import FileLock
from .textfold import fold

DIR = "controls"
FILE_NAME = "controls.json"
OLD_AFTER_DAYS = 90
HEADER = ("entry", "hs_codes", "keywords", "note")
RESULTS = ("possible_hit", "no_hit", "partly_screened", "not_screened")


class ControlsError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _invalid(message: str) -> ControlsError:
    return ControlsError("E_CONTROLS_INVALID", message)


def _slug(name: str) -> str:
    return re.sub(r"[^0-9a-z]+", "-", fold(name)).strip("-")


def _path(data_dir, name: str) -> Path:
    slug = _slug(name)
    if not slug:
        raise _invalid("the list name %r has no letters or digits to name its file with" % (name,))
    return Path(data_dir) / DIR / (slug + ".json")


def _split(text: str) -> List[str]:
    return [p.strip() for p in (text or "").split(";") if p.strip()]


def _read_csv(path) -> List[dict]:
    try:
        with open(str(path), encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise _invalid('the file "%s" cannot be read as UTF-8 CSV: %s' % (path, exc))
    if not rows:
        raise _invalid('the file "%s" is empty; the header is entry,hs_codes,keywords,note' % (path,))
    head = tuple(c.strip().lower() for c in rows[0])
    if head != HEADER:
        raise _invalid('the header of "%s" must be exactly entry,hs_codes,keywords,note (found %s)' % (path, ",".join(head)))
    out = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        if len(row) != 4:
            raise _invalid("line %d of the list has %d columns, not 4" % (n, len(row)))
        entry, codes, words, note = (c.strip() for c in row)
        if not entry:
            raise _invalid("line %d of the list has no entry name" % n)
        if not _split(codes) and not _split(words):
            raise _invalid("line %d (%s): the entry has no HS code and no keyword, so it could never match; give it one or "
                           "leave the row out" % (n, entry))
        norm = []
        for c in _split(codes):
            try:
                digits = packs.normalise_code(c)
            except ValueError:
                raise _invalid("line %d: %r is not an HS code (digits and dots only)" % (n, c))
            if not 2 <= len(digits) <= 12:
                raise _invalid("line %d: the HS code %r must have 2 to 12 digits" % (n, c))
            norm.append(digits)
        out.append({"entry": entry, "hs_codes": norm, "keywords": _split(words), "note": note})
    if not out:
        raise _invalid('the file "%s" has a header but no entries' % (path,))
    return out


def import_list(data_dir, path, name: str, source: str, published: date, today: date) -> dict:
    """Read a CSV into ``<data>/controls/<slug>.json``. Importing the same name again replaces the earlier import.
    Raises ControlsError (E_CONTROLS_INVALID), writing nothing."""
    if not (isinstance(name, str) and name.strip()):
        raise _invalid("the list needs a name")
    if not (isinstance(source, str) and source.strip()):
        raise _invalid("the list needs its source (where it was published)")
    entries = _read_csv(path)
    target = _path(data_dir, name)
    record = {"name": name.strip(), "source": source.strip(), "published": published.isoformat(),
              "imported_on": today.isoformat(), "entries": entries}
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(target):
        if target.is_file():
            try:
                stored = io_utf8.read_json(target).get("name")
            except (OSError, ValueError, AttributeError):
                stored = None
            if isinstance(stored, str) and stored != record["name"]:
                raise _invalid('the name %r gives the same file as the stored list %r; import with %r to replace that list, '
                               "or choose a name that differs in its letters or digits" % (record["name"], stored, stored))
        io_utf8.atomic_write_json(target, record)
    return {"name": record["name"], "file": str(target), "entries": len(entries), "published": record["published"],
            "imported_on": record["imported_on"],
            "note": "Caravan screens against this list as you imported it; it does not check that the list is complete or current"}


def lists(data_dir) -> List[dict]:
    """Every imported list (name, source, published, imported_on, entries), in file-name order."""
    folder = Path(data_dir) / DIR
    out = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            rec = io_utf8.read_json(path)
            date.fromisoformat(rec["published"])
            date.fromisoformat(rec["imported_on"])
            if not (isinstance(rec["name"], str) and isinstance(rec["entries"], list)):
                raise TypeError("shape")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise _invalid('the imported list "%s" cannot be read; import it again' % path)
        out.append(rec)
    return out


def _old(rec: dict, as_of: date) -> bool:
    return (as_of - date.fromisoformat(rec["published"])).days > OLD_AFTER_DAYS


def _old_warning(rec: dict, as_of: date) -> dict:
    age = (as_of - date.fromisoformat(rec["published"])).days
    return {"code": "W_CONTROL_LIST_OLD", "severity": "warning",
            "message": 'the list "%s" was published %d days before %s (more than %d); look for a newer one and import it'
                       % (rec["name"], age, as_of.isoformat(), OLD_AFTER_DAYS)}


def status(data_dir, as_of: date) -> dict:
    """Each imported list's age against ``as_of`` (never today), and a warning for each one older than 90 days."""
    got = lists(data_dir)
    rows = [{"name": r["name"], "source": r["source"], "published": r["published"], "imported_on": r["imported_on"],
             "entries": len(r["entries"]), "age_days": (as_of - date.fromisoformat(r["published"])).days,
             "old": _old(r, as_of)} for r in got]
    return {"as_of": as_of.isoformat(), "lists": rows, "warnings": [_old_warning(r, as_of) for r in got if _old(r, as_of)],
            "note": "No list ships with Caravan; the lists here are the ones you imported"}


def _hs_hit(line_code: str, list_code: str) -> bool:
    return line_code.startswith(list_code) or list_code.startswith(line_code)


def _word_in(keyword: str, text: str) -> bool:
    k = fold(keyword)
    return bool(k) and re.search(r"(?<!\w)%s(?!\w)" % re.escape(k), text) is not None


def _line_hits(ln, recs: List[dict]):
    """(hits, cause): ``cause`` is why the line cannot be fully screened (no_hs, bad_hs or no_description), else None."""
    hits = []
    digits = None
    cause = None
    if not ln.hs_code or not str(ln.hs_code).strip():
        cause = "no_hs"
    else:
        try:
            digits = packs.normalise_code(ln.hs_code)
        except ValueError:
            cause = "bad_hs"
    if cause is None and not (ln.description or "").strip():
        cause = "no_description"
    text = fold(ln.description or "")
    for rec in recs:
        for e in rec["entries"]:
            via = None
            if digits and any(_hs_hit(digits, c) for c in e["hs_codes"]):
                via = "hs"
            elif any(_word_in(k, text) for k in e["keywords"]):
                via = "keyword"
            if via:
                hits.append({"source": rec["name"], "entry": e["entry"], "via": via, "note": e["note"]})
    if ln.hs_code and any(i.code == "W_CHPL" for i in _chpl_warning(ln)):
        hits.append({"source": "CHPL", "entry": "HS %s on the Common High Priority List" % ln.hs_code, "via": "chpl", "note": ""})
    return hits, cause


def _authority(origin: Optional[packs.Pack], lang: str):
    """(the authority's name in ``lang`` or the pack's words, whether the pack marks it to confirm, the pack text)."""
    ec = packs.export_control(origin) if origin is not None else None
    if ec is None:
        entry = packs._entry(origin, "export_control") if origin is not None else None
        return label("ct_generic_authority", lang), bool(entry and packs.is_to_confirm(entry)), ""
    name = ec.authority.get(lang) or ec.authority.get("en") or next(iter(ec.authority.values()))
    text = ec.text.get(lang) or ec.text.get("en") or (next(iter(ec.text.values())) if ec.text else "")
    return name, ec.to_confirm, text


def screen(data_dir, s, as_of: date, origin: Optional[packs.Pack] = None, lang: str = "en") -> dict:
    """Screen every line of ``s`` against the imported lists and the CHPL; write ``shipments/<id>/controls.json``. The
    summary ``{"result", "as_of", "words"}`` is what the deal page reads (C21); ``result`` is ``possible_hit``, ``no_hit``,
    ``partly_screened`` (some lines could not be screened) or ``not_screened`` (no list, no line, or no line screenable).
    A first pass: no result says goods are not controlled."""
    recs = lists(data_dir)
    lines = []
    warnings = [_old_warning(r, as_of) for r in recs if _old(r, as_of)]
    for ln in s.lines:
        hits, cause = _line_hits(ln, recs)
        state = "possible_hit" if hits else ("not_screened" if cause else "no_hit")
        lines.append({"line": ln.no, "sku": ln.sku, "hs": ln.hs_code, "hits": hits, "state": state, "cause": cause})
        if cause == "bad_hs":
            warnings += [{"code": i.code, "severity": i.severity, "message": i.message + " (the CHPL check did not run)"}
                         for i in _chpl_warning(ln)]
    every = [h for e in lines for h in e["hits"]]
    unscreened = [e for e in lines if e["cause"]]
    authority, to_confirm, pack_text = _authority(origin, lang)
    gaps = ""
    if unscreened:
        gaps = label("ct_unscreened", lang).format(lines="; ".join(
            label("ct_cause_" + e["cause"], lang).format(n=e["line"]) for e in unscreened))
    if every:
        result = "possible_hit"
        who = authority + (" " + packs.TO_CONFIRM_MARK if to_confirm else "")
        first = every[0]
        words = label("ct_possible", lang).format(list=first["source"], entry=first["entry"], authority=who)
        if len(every) > 1:
            words += " " + label("ct_more", lang).format(n=len(every) - 1)
        if not recs:
            words += "; " + label("ct_no_list_chpl", lang)
        if gaps:
            words += "; " + gaps
    elif not lines:  # nothing to screen is never a clean result (nothing is inferred from silence)
        result = "not_screened"
        words = label("ct_no_lines", lang)
    elif not recs:
        result = "not_screened"
        words = label("ct_not_screened", lang)
    elif unscreened and len(unscreened) == len(lines):
        result = "not_screened"
        words = gaps
    else:
        shown = ", ".join(label("ct_imported", lang).format(name=r["name"], on=r["imported_on"]) for r in recs)
        words = label("ct_no_hit", lang).format(lists=shown)
        if unscreened:
            result = "partly_screened"
            words = label("ct_partly", lang) + ": " + words + "; " + gaps
        else:
            result = "no_hit"
        words += "; " + label("ct_not_checked", lang)
    if warnings and any(w["code"] == "W_CONTROL_LIST_OLD" for w in warnings):
        words += "; " + label("ct_old_note", lang)
    out = {"result": result, "as_of": as_of.isoformat(), "words": words, "shipment": s.id,
           "lists": [{"name": r["name"], "published": r["published"], "imported_on": r["imported_on"]} for r in recs],
           "lines": lines, "authority": authority, "authority_to_confirm": to_confirm, "pack_text": pack_text,
           "warnings": warnings,
           "note": "A first pass against the lists you imported and the CHPL. It is not a legal opinion; a line with no hit "
                   "is not a line that needs no licence"}
    with shipment_mod.locked(data_dir, s.id):
        io_utf8.atomic_write_json(shipment_mod.folder(data_dir, s.id) / FILE_NAME, out)
    return out
