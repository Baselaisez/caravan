"""Name matching for the sanctions screen: a name becomes one or more plain keys, and two names are a POSSIBLE match
when their keys are equal, when every word of a multi-word query is among the candidate's words, or when the
strings are 90 % alike. A match is something to check, never a verdict.

Everything runs on this computer; no name is sent anywhere."""
from __future__ import annotations

import difflib
import hashlib
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import FrozenSet, List, Optional

from . import io_utf8, textfold, translit

_LEGAL_FILE = Path(__file__).resolve().parent / "data" / "legal_forms.json"
_APOSTROPHE = re.compile("[’‘ʻʼ`'´]")  # apostrophes vanish
# A run of letters joined by dots: "a.s.", "m.ch.j." (every part one or two letters: one abbreviation, dots deleted)
# or "ltd.sti.", "co.ltd" (a longer part: separate words, dots become spaces so the legal forms can be dropped).
_DOTTED = re.compile(r"[^\W\d_]+(?:\.[^\W\d_]+)+\.?")
_TO_SPACE = re.compile(r"[\W_]+")  # every other punctuation mark and quote is a space
_MIN_NUM, _MIN_DEN = 9, 10  # a ratio of at least 0.90
_TWO = Decimal("0.01")
_ONE = Decimal("1.00")
_legal: Optional[FrozenSet[str]] = None


def _legal_forms() -> FrozenSet[str]:
    global _legal
    if _legal is None:
        _legal = frozenset(io_utf8.read_json(_LEGAL_FILE)["words"])
    return _legal


def _dots(match: "re.Match") -> str:
    parts = [p for p in match.group(0).split(".") if p]
    return "".join(parts) if all(len(p) <= 2 for p in parts) else " ".join(parts)


def key(name: str) -> List[str]:
    """One key per transliteration variant; a variant with nothing left after the legal-form words is left out."""
    legal = _legal_forms()
    out: List[str] = []
    text = str(name)
    for variant in ([text] if text.isascii() else translit.variants(text)):  # ASCII has no Cyrillic: skip the scan
        text = _TO_SPACE.sub(" ", _DOTTED.sub(_dots, _APOSTROPHE.sub("", textfold.fold(variant))))
        text = " ".join(w for w in text.split() if w not in legal)
        if text and text not in out:
            out.append(text)
    return out


def folder(name: str) -> str:
    """The buyer's folder: a readable slug of the first key (a-z0-9, runs of "-" collapsed, at most 51 characters)
    + "-" + the first 8 hex characters of the key's SHA-256. The same normalised name always gives the same folder
    and different keys never share one; the result has at most 60 characters and is never a reserved Windows name.
    A name with no key (only symbols or legal-form words) is hashed as its folded text."""
    keys = key(name)
    source = keys[0] if keys else " ".join(textfold.fold(name).split())
    slug = re.sub("-+", "-", re.sub("[^a-z0-9]", "-", source)).strip("-")[:51].strip("-") or "buyer"
    return slug + "-" + hashlib.sha256(source.encode("utf-8")).hexdigest()[:8]


def _ratio(matches: int, total: int) -> Decimal:
    return (Decimal(2 * matches) / Decimal(total)).quantize(_TWO, rounding=ROUND_HALF_UP)


class Query:
    """A name prepared once, to be compared with many candidates (the screen compares tens of thousands)."""

    def __init__(self, text: str):
        self.keys = key(text)
        self._prep = []
        for k in self.keys:
            sm = difflib.SequenceMatcher(None, autojunk=False)
            # Candidate is seq1 and the query seq2 so the query's index is built once, not per candidate; the 0.90
            # test uses integers (2*matches/total) so no float rounding decides a match.
            sm.set_seq2(k)
            self._prep.append((k, frozenset(k.split()), sm))

    def match_keys(self, candidate_keys: List[str]) -> Optional[Decimal]:
        """The best ratio over every query key and candidate key when any pair is a possible match, else None."""
        best: Optional[Decimal] = None
        for q, qtokens, sm in self._prep:
            for c in candidate_keys:
                if c == q:
                    return _ONE
                ctokens = frozenset(c.split())
                if len(qtokens) >= 2 and qtokens <= ctokens:
                    return _ONE
                # (b') controller ruling that goes beyond the brief: a listed name of 2+ words whose every word is in
                # the query matches ("Romashka Tekstil Group" finds "Romashka Tekstil"); a missed match costs more.
                if len(ctokens) >= 2 and ctokens <= qtokens:
                    return _ONE
                lq, lc = len(q), len(c)
                if _MIN_DEN * 2 * min(lq, lc) < _MIN_NUM * (lq + lc):
                    continue  # too different in length to reach 0.90
                sm.set_seq1(c)
                if sm.quick_ratio() < 0.89:
                    continue
                m = sum(b.size for b in sm.get_matching_blocks())
                if _MIN_DEN * 2 * m >= _MIN_NUM * (lq + lc):
                    r = _ratio(m, lq + lc)
                    if best is None or r > best:
                        best = r
        return best

    def match(self, candidate: str) -> Optional[Decimal]:
        return self.match_keys(key(candidate))


def match(query: str, candidate: str) -> Optional[Decimal]:
    """The ratio (two decimals) when ``candidate`` is a possible match for ``query``, else None."""
    return Query(query).match(candidate)
