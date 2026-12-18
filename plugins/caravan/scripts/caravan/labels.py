"""Document labels in English, Turkish and Russian."""
from __future__ import annotations

import json
from pathlib import Path

_DATA = Path(__file__).parent / "data" / "labels.json"
_LABELS = None


def _labels():
    global _LABELS
    if _LABELS is None:
        with open(_DATA, encoding="utf-8") as f:
            _LABELS = json.load(f)
    return _LABELS


def label(key: str, lang: str) -> str:
    """The label for `key` in `lang`; an unknown key or language raises KeyError."""
    return _labels()[key][lang]


def bilingual(key: str, langs) -> str:
    """"English / Русский" for two languages, the plain label for one."""
    return " / ".join(label(key, lang) for lang in langs)


def all_texts(key: str):
    """Every language's text for `key` (used to find a row again when reading a workbook)."""
    return list(_labels()[key].values())
