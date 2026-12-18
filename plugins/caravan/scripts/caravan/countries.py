"""A country as the user writes it ("TR", "Turkey", "Türkiye", "Turkiye") read to its two-letter code. The codes
are those of data/m49.json; the names are data/country_names.json. A two-letter code is still the best input."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, Optional

from . import comtrade, textfold

_NAMES = Path(__file__).parent / "data" / "country_names.json"
_index: Optional[Dict[str, Optional[str]]] = None


def _key(text: str) -> str:
    """Folded (Turkish and Uzbek letters, then casefold), accents dropped, punctuation read as space."""
    folded = unicodedata.normalize("NFKD", textfold.fold(text))
    plain = "".join(c for c in folded if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", plain).split())


def _names() -> Dict[str, Optional[str]]:
    global _index
    if _index is None:
        with open(_NAMES, encoding="utf-8") as f:
            names = json.load(f)["names"]
        index: Dict[str, Optional[str]] = {}
        for code, spelled in names.items():
            for name in spelled:
                k = _key(name)
                index[k] = code if index.get(k, code) == code else None  # a name two countries share reads as none
        _index = index
    return _index


def code_of(text) -> Optional[str]:
    """The two-letter code for ``text``, or None when it cannot be read as one country."""
    if not isinstance(text, str) or not text.strip():
        return None
    plain = text.strip()
    if len(plain) == 2 and plain.isascii() and plain.upper() in comtrade.m49_table():
        return plain.upper()
    return _names().get(_key(plain))
