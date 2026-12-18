"""Helpers shared by cli.py and the cmd_<group>.py modules (kept apart to avoid a circular import)."""
from __future__ import annotations

import dataclasses
import datetime
import json
import re
from typing import Any, List

from .issues import Issue


class _Blocked(Exception):
    """Stops a command with one error; main prints it and exits 2."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.issue = Issue(code, "error", message)


def _dicts(issues) -> List[dict]:
    return [dataclasses.asdict(i) for i in issues]


def _emit(obj: Any, code: int = 0) -> int:
    print(json.dumps(obj, ensure_ascii=False))
    return code


_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_LANGS = ("en", "tr", "ru")


def parse_day(value, name: str) -> datetime.date:
    """A date given as YYYY-MM-DD (ASCII digits only, so not 20261214 and not full-width digits); else E_INPUT_INVALID."""
    if isinstance(value, str) and _ISO_DAY.fullmatch(value):
        try:
            return datetime.date.fromisoformat(value)
        except ValueError:
            pass
    raise _Blocked("E_INPUT_INVALID", "%s must be a date as YYYY-MM-DD, got %r" % (name, value))


def parse_whole(value, name: str) -> int:
    """A whole number from 1 written with ASCII digits only; else E_INPUT_INVALID."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,9}", value) and int(value) >= 1:
        return int(value)
    raise _Blocked("E_INPUT_INVALID", "%s must be a whole number from 1, got %r" % (name, value))


def parse_langs(text) -> List[str]:
    """One or two of en, tr, ru, separated by a comma; else E_INPUT_INVALID."""
    langs = [x.strip() for x in str(text).split(",")]
    if not 1 <= len(langs) <= 2 or any(x not in _LANGS for x in langs):
        raise _Blocked("E_INPUT_INVALID", "--lang must be one or two of en, tr, ru, such as tr,en; got %r" % (text,))
    return langs


def _secret(text, what: str, pattern: str) -> str:
    """The first non-empty line of ``text`` (a key or token file, or an environment value), stripped. A value with a
    character outside ``pattern`` (a regular expression for one character) is refused, and never echoed: it may be a
    secret, and a stray character (a second line, a tab, a control character) would otherwise travel into an error
    message by way of the HTTP library."""
    lines = [ln.strip() for ln in (text or "").lstrip("\ufeff").splitlines() if ln.strip()]
    value = lines[0] if lines else ""
    if not value:
        raise _Blocked("E_INPUT_INVALID", "%s is empty" % what)
    if not re.fullmatch("(?:%s)+" % pattern, value):
        raise _Blocked("E_INPUT_INVALID", "%s holds a character that cannot be in it (only %s are allowed); it is "
                       "not shown here. Copy the value again, on one line" % (what, _describe(pattern)))
    return value


def _describe(pattern: str) -> str:
    return {KEY_CHARS: "letters A-Z and a-z, digits, - and _",
            TOKEN_CHARS: "letters A-Z and a-z, digits and . _ ~ + / = -"}.get(pattern, "some characters")


KEY_CHARS = r"[A-Za-z0-9_-]"  # a Comtrade subscription key (32 hex digits today)
TOKEN_CHARS = r"[A-Za-z0-9._~+/=-]"  # an EU FSF token: URL-safe and base64 characters
