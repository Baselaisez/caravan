"""Cyrillic to Latin for name matching: a Russian table and an Uzbek/Kazakh table, by explicit mapping.

Sanctions lists write the same name in Cyrillic and in several Latin spellings, so a search tries the text
under both tables. Latin text, digits and punctuation pass through unchanged."""
from __future__ import annotations

from typing import Dict, List

_COMMON = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "ч": "ch", "ш": "sh", "ъ": "", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ы": "y",
}
_RUSSIAN = dict(_COMMON, **{
    "ж": "zh", "х": "kh", "ц": "ts", "щ": "shch", "ҳ": "kh",
    # Kazakh and Uzbek letters met in Russian-script names
    "ғ": "gh", "қ": "q", "ў": "u", "ң": "ng", "ү": "u", "ұ": "u", "ө": "o", "һ": "h", "ә": "a", "і": "i",
})
_UZBEK = dict(_COMMON, **{
    "ж": "j", "х": "x", "ц": "s", "щ": "sh", "ы": "i",
    "ғ": "g", "қ": "q", "ў": "o", "ҳ": "h", "ң": "ng", "ү": "u", "ұ": "u", "ө": "o", "һ": "h", "ә": "a", "і": "i",
})


def _apply(text: str, table: Dict[str, str]) -> str:
    out = []
    for ch in text:
        low = ch.lower()
        if low in table:
            latin = table[low]
            out.append(latin.capitalize() if ch != low and latin else latin)
        else:
            out.append(ch)
    return "".join(out)


def _has_cyrillic(text: str) -> bool:
    return any(c.lower() in _RUSSIAN for c in text)


def variants(text: str) -> List[str]:
    """The text with Cyrillic letters written in Latin under the Russian table and the Uzbek/Kazakh table.

    One variant when the text has no Cyrillic (or when both tables give the same spelling)."""
    if not _has_cyrillic(text):
        return [text]
    seen: List[str] = []
    for table in (_RUSSIAN, _UZBEK):
        v = _apply(text, table)
        if v not in seen:
            seen.append(v)
    return seen
