"""HS codes as people type them, the Common High Priority List, and a small memory of past classifications."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Set

from . import io_utf8
from .packs import Pack
from .textfold import fold

_CHPL_FILE = Path(__file__).resolve().parent / "data" / "chpl.json"
_LENGTHS = (2, 4, 6, 8, 10, 12)
_STRIP = re.compile(r"[\s.\-]")
_DIGITS = re.compile(r"[0-9]+")
_TOKEN = re.compile(r"[^\W_]+")
_PAST_MIN_SIM = 0.3
_CLASSIFICATIONS = "classifications.json"


def normalize(text: str) -> str:
    """Spaces, dots and hyphens go; leading zeros stay. 2, 4, 6, 8, 10 or 12 ASCII digits, else ValueError."""
    digits = _STRIP.sub("", str(text))
    if not _DIGITS.fullmatch(digits):
        raise ValueError("%r is not an HS code: digits only (spaces, dots and hyphens are allowed)" % (text,))
    if len(digits) not in _LENGTHS:
        raise ValueError("%r has %d digits; an HS code has 2, 4, 6, 8, 10 or 12 (a leading zero lost? 0401 is "
                         "not 401)" % (text, len(digits)))
    return digits


def to_hs6(code: str) -> Optional[str]:
    digits = normalize(code)
    return digits[:6] if len(digits) >= 6 else None


# ------------------------------------------------------------------ the CHPL
def _chpl() -> dict:
    return io_utf8.read_json(_CHPL_FILE)


def chpl_match(code: str) -> Optional[dict]:
    """The CHPL item the code falls under, or None. ``partial`` is true when the code is shorter than the item
    and the item starts with it: the code is possibly listed, depending on the subheading."""
    digits = normalize(code)
    data = _chpl()
    found = None
    for item in data["items"]:
        if digits.startswith(item["code"]):
            partial = False
        elif len(digits) < len(item["code"]) and item["code"].startswith(digits):
            partial = True
        else:
            continue
        if not partial:
            found = (item, False)
            break
        if found is None:
            found = (item, True)
    if found is None:
        return None
    return {"code": found[0]["code"], "tier": found[0]["tier"], "version": data["version"],
            "source": data["source"], "partial": found[1]}


# ------------------------------------------------------------------ past classifications
def _load(data_dir) -> List[dict]:
    path = Path(data_dir) / _CLASSIFICATIONS
    if not path.is_file():
        return []
    try:
        data = io_utf8.read_json(path)
    except (OSError, ValueError) as exc:
        raise ValueError('"%s" cannot be read: %s' % (path, exc))
    if not isinstance(data, list):
        raise ValueError('"%s" must hold a list of past classifications' % path)
    return data


def record(data_dir, description: str, code: str, on: date) -> None:
    """Remember that ``description`` was classified as ``code``; the same pair again only updates the date."""
    digits = normalize(code)
    text = " ".join(str(description).split())
    if not _tokens(text):
        raise ValueError("a description with at least one word of 2 or more letters or digits is needed")
    items = _load(data_dir)
    key = fold(text)
    for item in items:
        if item.get("code") == digits and fold(item.get("description", "")) == key:
            item["description"], item["date"] = text, on.isoformat()
            break
    else:
        items.append({"description": text, "code": digits, "date": on.isoformat()})
    io_utf8.atomic_write_json(Path(data_dir) / _CLASSIFICATIONS, items)


@dataclass
class Candidate:
    code: str
    score: float
    reasons: List[str]
    origin: str  # "past" or "pack"


def _tokens(text: str) -> Set[str]:
    return {t for t in _TOKEN.findall(fold(text)) if len(t) >= 2}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def suggest(text: str, data_dir, on: date, pack: Optional[Pack] = None, limit: int = 5) -> List[Candidate]:
    """Codes for a description: past classifications first (newer counts more), then the pack's code list."""
    words = _tokens(text)
    best: Dict[str, Candidate] = {}
    for item in _load(data_dir):
        try:
            when = date.fromisoformat(item["date"])
            code, desc = item["code"], item["description"]
        except (KeyError, TypeError, ValueError):
            continue
        sim = _jaccard(words, _tokens(desc))
        if sim < _PAST_MIN_SIM:
            continue
        age = max(0, (on - when).days)
        score = 1 + sim * 0.5 ** (age / 365)
        if code not in best or score > best[code].score:
            best[code] = Candidate(code, score, ["you classified '%s' as %s on %s" % (desc, code, when.isoformat())],
                                   "past")
    if pack is not None:
        for code, desc in pack.codes().items():
            if code in best:
                continue
            theirs = _tokens(desc)
            sim = _jaccard(words, theirs)
            if sim > 0:
                best[code] = Candidate(code, sim, ["words in common with the %s code list: %s"
                                                   % (pack.country, ", ".join(sorted(words & theirs)))], "pack")
    return sorted(best.values(), key=lambda c: (-c.score, c.code))[:limit]
