"""Text folding for matching: Turkish and Uzbek Latin letters, by an explicit table, never by locale."""
from __future__ import annotations

import re
from typing import Any

_FOLD = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c",
})
# Uzbek Latin o' and g' (the apostrophe may be U+02BB, U+02BC, U+2018, U+2019, a backtick or a plain one).
_UZBEK = re.compile("([og])[\u02bb\u02bc\u2018\u2019`']")


def fold(text: Any) -> str:
    s = _UZBEK.sub(r"\1", str(text).translate(_FOLD).casefold()).replace("_", " ")
    return " ".join(s.split())
