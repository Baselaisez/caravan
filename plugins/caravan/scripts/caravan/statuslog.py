"""The status log of a shipment (design 6.9): events the user records, one JSON line each, in
``<data>/shipments/<id>/status.jsonl``.

The log is append-only. An entry is never changed, removed or moved: a wrong one is answered by a new entry of the
event ``cancel`` that names it. Every read and every append runs under the shipment folder's lock. Nothing is fetched
from a carrier."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from . import shipment as shipment_mod
from .freight import held
from .issues import Issue

STAGES = ("booked", "picked_up", "export_cleared", "departed", "border_crossed", "arrived", "import_cleared",
          "delivered")
EVENTS = STAGES + ("other", "cancel")
FILE_NAME = "status.jsonl"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_LIMITS = {"place": 200, "note": 1000, "ref": 200}
_KEYS = ("id", "event", "on", "place", "note", "ref", "cancels")


class StatusError(Exception):
    """An entry cannot be added, or the log cannot be read; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Entry:
    id: int
    event: str
    on: str  # ISO date
    place: Optional[str]
    note: Optional[str]
    ref: Optional[str]  # a CMR number, a container and seal number, a bill-of-lading number ...
    cancels: Optional[int]  # for the event "cancel": the id of the earlier entry it takes back


def _text(value, name: str) -> Optional[str]:
    """A one-line text, or ``None`` for nothing: not blank, not too long, no control character and no lone surrogate."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("%s must be a text, not %r" % (name, value))
    value = value.strip()
    if not value:
        raise ValueError("%s cannot be blank (leave it out for nothing)" % name)
    if len(value) > _LIMITS[name]:
        raise ValueError("%s is longer than %d characters" % (name, _LIMITS[name]))
    for ch in value:
        if unicodedata.category(ch) in ("Cc", "Cs") or ch in "￾￿":
            raise ValueError("%s holds a character that cannot be stored (%r)" % (name, ch))
    return value


def _day(value, name: str) -> date:
    """A date given as ``date`` or as text YYYY-MM-DD (ASCII digits); a date and time or any other text is refused."""
    if isinstance(value, datetime):
        raise ValueError("%s must be a date, not a date and time" % name)
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("%s must be a date as YYYY-MM-DD, got %r" % (name, value))


def _whole(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("%s must be a whole number from 1, not %r" % (name, value))
    return value


def _invalid(message: str) -> StatusError:
    return StatusError("E_LOG_INVALID", message)


def _path(data_dir, sid: str):
    return shipment_mod.folder(data_dir, sid) / FILE_NAME


# ------------------------------------------------------------------ reading
def _entry_from(rec: Any, number: int) -> Entry:
    if not isinstance(rec, dict) or set(rec) != set(_KEYS):
        raise ValueError("an entry must be an object with exactly %s" % ", ".join(_KEYS))
    if rec["id"] != number or isinstance(rec["id"], bool):
        raise ValueError("its id is %r, expected %d" % (rec["id"], number))
    event = rec["event"]
    if event not in EVENTS:
        raise ValueError("event %r is not one of %s" % (event, ", ".join(EVENTS)))
    cancels = rec["cancels"]
    if event == "cancel":
        _whole(cancels, "cancels")
        if cancels >= number:
            raise ValueError("it cancels entry %d, which is not an earlier entry" % cancels)
    elif cancels is not None:
        raise ValueError("only a cancel entry names an entry to cancel")
    if not isinstance(rec["on"], str):
        raise ValueError("on must be a date as YYYY-MM-DD, not %r" % (rec["on"],))
    return Entry(id=number, event=event, on=_day(rec["on"], "on").isoformat(), place=_text(rec["place"], "place"),
                 note=_text(rec["note"], "note"), ref=_text(rec["ref"], "ref"), cancels=cancels)


def _cancelled(entries: List[Entry]) -> set:
    return {e.cancels for e in entries if e.event == "cancel"}


def load(data_dir, sid: str) -> List[Entry]:
    """Every entry of the shipment's log, in the order recorded (cancelled ones too); ``[]`` before the first. A damaged
    file is ``E_LOG_CORRUPT``, never a crash."""
    with held(data_dir, sid):
        path = _path(data_dir, sid)
        if not path.is_file():
            return []
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise StatusError("E_LOG_CORRUPT", "%s of shipment %r cannot be read: %s" % (FILE_NAME, sid, exc))
    if not text:
        return []
    if not text.endswith("\n"):
        raise StatusError("E_LOG_CORRUPT", "%s of shipment %r ends in the middle of an entry" % (FILE_NAME, sid))
    entries: List[Entry] = []
    for number, raw in enumerate(text[:-1].split("\n"), start=1):
        try:
            entry = _entry_from(json.loads(raw), number)
            if entry.event == "cancel":
                target = entries[entry.cancels - 1]
                if target.event == "cancel" or target.id in _cancelled(entries):
                    raise ValueError("it cancels entry %d, which is a cancel or already cancelled" % entry.cancels)
        except (ValueError, TypeError, KeyError, IndexError, RecursionError) as exc:
            raise StatusError("E_LOG_CORRUPT", "%s of shipment %r, line %d: %s" % (FILE_NAME, sid, number, exc))
        entries.append(entry)
    return entries


# ------------------------------------------------------------------ adding
def add(data_dir, sid: str, event: str, on, place=None, note=None, ref=None, cancels=None) -> Entry:
    """Append one entry and return it (its ``id`` counts up from 1). ``on`` is a date (or YYYY-MM-DD text). A ``cancel``
    names an earlier entry that is not itself a cancel and not cancelled yet. The read and the append are one step under
    the folder lock; a log that cannot be read is left alone."""
    try:
        if not isinstance(event, str) or event not in EVENTS:
            raise ValueError("event %r is not one of %s" % (event, ", ".join(EVENTS)))
        day = _day(on, "on")
        fields = {name: _text(value, name) for name, value in (("place", place), ("note", note), ("ref", ref))}
        if event == "cancel":
            _whole(cancels, "cancels")
        elif cancels is not None:
            raise ValueError("cancels is only for the event cancel")
    except ValueError as exc:
        raise _invalid(str(exc))
    with held(data_dir, sid):
        entries = load(data_dir, sid)
        if event == "cancel":
            target = next((e for e in entries if e.id == cancels), None)
            if target is None:
                raise _invalid("there is no entry %d to cancel" % cancels)
            if target.event == "cancel":
                raise _invalid("entry %d is itself a cancel; record a new entry instead" % cancels)
            if target.id in _cancelled(entries):
                raise _invalid("entry %d is already cancelled" % cancels)
        entry = Entry(id=len(entries) + 1, event=event, on=day.isoformat(), cancels=cancels, **fields)
        line = json.dumps(dataclasses.asdict(entry), ensure_ascii=False) + "\n"
        with open(_path(data_dir, sid), "ab") as f:  # appended, never rewritten
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
    return entry


# ------------------------------------------------------------------ viewing
def view(entries: List[Entry], promised, as_of) -> Dict[str, Any]:
    """The state of the log on ``as_of``: ``{"latest", "days_since", "promised", "as_of", "entries", "issues"}``.

    ``latest`` is the newest entry that is neither cancelled nor dated after ``as_of`` (a cancel entry is not a status);
    ``days_since`` counts from it. ``entries`` lists every entry with a ``cancelled`` flag. Warnings:
    ``W_SHIPMENT_LATE`` (``as_of`` is after ``promised`` and no delivery is dated on or before ``as_of``), ``W_STATUS_ORDER`` (an entry's stage
    and date contradict an entry recorded before it: a later stage dated earlier), ``W_STATUS_FUTURE`` (dated after
    ``as_of``)."""
    try:
        today = _day(as_of, "as_of")
        due = None if promised is None else _day(promised, "promised")
    except ValueError as exc:
        raise _invalid(str(exc))
    cancelled = _cancelled(entries)
    active = [e for e in entries if e.event != "cancel" and e.id not in cancelled]
    known = [e for e in active if e.on <= today.isoformat()]
    latest = max(known, key=lambda e: (e.on, e.id), default=None)
    issues: List[Issue] = []
    if due is not None and today > due and not any(e.event == "delivered" for e in known):  # a delivery dated later
        # than as_of has not happened yet on as_of
        issues.append(Issue("W_SHIPMENT_LATE", "warning", "the promised delivery date %s has passed (%d day(s) ago) and "
                            "nothing is recorded as delivered" % (due.isoformat(), (today - due).days)))
    before: List[Entry] = []
    for e in active:
        if e.event in STAGES:
            for p in before:
                a, b = STAGES.index(p.event), STAGES.index(e.event)
                if (a < b and e.on < p.on) or (a > b and e.on > p.on):
                    issues.append(Issue("W_STATUS_ORDER", "warning", "entry %d (%s, %s) is out of order with entry %d (%s, "
                                        "%s): the stages follow each other as %s" % (
                                            e.id, e.event, e.on, p.id, p.event, p.on, ", ".join(STAGES)), e.id))
                    break
            before.append(e)
    for e in active:
        if e.on > today.isoformat():
            issues.append(Issue("W_STATUS_FUTURE", "warning", "entry %d (%s) is dated %s, after %s" % (
                e.id, e.event, e.on, today.isoformat()), e.id))
    return {"latest": latest, "days_since": None if latest is None else (today - date.fromisoformat(latest.on)).days,
            "promised": None if due is None else due.isoformat(), "as_of": today.isoformat(),
            "entries": [dict(dataclasses.asdict(e), cancelled=e.id in cancelled) for e in entries], "issues": issues}
