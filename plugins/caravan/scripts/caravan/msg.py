"""Engine messages that reach a report, in one catalogue: the ``msg_*`` keys of ``data/report_texts.json``.

The engine builds each such message in English with ``en(key, **values)``; the English is what the screen, LEI and
other working files keep. A Turkish report says them in Turkish with ``say(text, "tr")``: the text is matched against
every English template (whole text only, the longest template first), and the values it holds are said again the
same way, so "checked retrieved 2026-12-11" becomes "kontrol edildi, liste tarihi belirtilmemiş, indirildiği gün
2026-12-11". A text that matches no template is returned as it is: the user's own findings are never touched.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_TEXTS = Path(__file__).parent / "data" / "report_texts.json"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_DAY = r"\d{4}-\d{2}-\d{2}"
_NUMBER = r"-?\d+(?:\.\d+)?(?:E[+-]?\d+)?"  # str(Decimal) can give the exponent form, e.g. 1E-7
# what a value of each name can look like; a name not listed takes any text
_VALUE = {"date": r"(?:retrieved )?" + _DAY, "day": _DAY, "today": _DAY, "year": r"\d{4}", "hs": r"\d+",
          "count": r"\d+", "days": r"\d+", "shown": r"\d+", "total": r"\d+", "points": _NUMBER, "price": _NUMBER,
          "percent": _NUMBER, "market": _NUMBER, "version": r".*?", "line": r"\d+", "rule": r"[A-Z]{3}"}
# values said through another family of texts, by their English: the factor label "size" is "büyüklük", the cost
# part "main_carriage" is "ana taşıma (navlun)"
_FAMILY = {"factor": "factor_", "part": "part_", "state": "state_", "tax": "part_"}

_cache: Dict[str, dict] = {}
_extra: Dict[str, Dict[str, str]] = {}  # messages an origin pack words itself: key -> {language: template}
_matchers: Optional[List[Tuple[str, "re.Pattern"]]] = None


def _texts() -> dict:
    if not _cache:
        with open(_TEXTS, encoding="utf-8") as f:
            _cache.update(json.load(f))
    return _cache


def register(extra: Dict[str, Dict[str, str]]) -> None:
    """Make ``say`` know the messages an origin pack words itself (replacing those of an earlier call), so a message
    built from such a template is said in the report language like any catalogue message."""
    global _matchers
    _extra.clear()
    _extra.update(extra)
    _matchers = None


def template(key: str) -> str:
    """The English template of the message ``key``, its values not yet filled in."""
    return _texts()["en"][key]


def en(key: str, **values) -> str:
    """The English message ``key`` with its values filled in."""
    return _texts()["en"][key].format(**values)


def _pattern(template: str) -> "re.Pattern":
    out, pos = [], 0
    for m in _PLACEHOLDER.finditer(template):
        out.append(re.escape(template[pos:m.start()]))
        out.append("(?P<%s>%s)" % (m.group(1), _VALUE.get(m.group(1), r".+?")))
        pos = m.end()
    out.append(re.escape(template[pos:]))
    return re.compile("".join(out), re.DOTALL)


def _all_matchers() -> List[Tuple[str, "re.Pattern"]]:
    global _matchers
    if _matchers is None:
        english = dict(_texts()["en"])
        english.update({k: v["en"] for k, v in _extra.items()})
        keys = [k for k in english if k.startswith("msg_")]
        literal = lambda k: len(_PLACEHOLDER.sub("", english[k]))  # noqa: E731
        _matchers = [(k, _pattern(english[k])) for k in sorted(keys, key=lambda k: (-literal(k), k))]
    return _matchers


def say(text, lang: str):
    """``text`` in ``lang``: a catalogue message is said in that language, any other text is returned unchanged."""
    if lang == "en" or not isinstance(text, str) or lang not in _texts():
        return text
    return _say(text, lang, 0)


def _say(text: str, lang: str, depth: int) -> str:
    for key, pattern in _all_matchers():
        m = pattern.fullmatch(text)
        if m:
            values = {name: _value(name, v, lang, depth) for name, v in m.groupdict().items()}
            template = _extra[key].get(lang) if key in _extra else _texts()[lang][key]
            return template.format(**values) if template else text
    return text


def _value(name: str, value: str, lang: str, depth: int) -> str:
    prefix = _FAMILY.get(name)
    if prefix is not None:
        english, other = _texts()["en"], _texts()[lang]
        for k, v in english.items():
            if k.startswith(prefix) and v == value:
                return other[k]
        return value
    return _say(value, lang, depth + 1) if depth < 3 else value


_KEYS = ("text", "source", "name", "message")


def localize(obj, lang: str):
    """A copy of a report (or part of one) with every catalogue message under the keys text, source, name and message
    said in ``lang``. ``list_status`` is left as it is: its English values are what the checks and the feasibility
    buyer gate read; the renderers say them in the report's language."""
    if lang == "en":
        return obj
    if isinstance(obj, list):
        return [localize(x, lang) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k == "list_status" else say(v, lang) if k in _KEYS and isinstance(v, str) else localize(v, lang))
                for k, v in obj.items()}
    return obj
