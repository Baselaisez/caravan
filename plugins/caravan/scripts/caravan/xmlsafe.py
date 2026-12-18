"""One guard against XML that declares a DOCTYPE or entities, for every XML file the engine reads.

It refuses the keywords anywhere in the document (a DOCTYPE may follow any amount of comments), in any letter
case, in UTF-8 and in UTF-16 or UTF-32 with or without a byte order mark. ``check`` takes a whole body;
``guard`` wraps a file object for a streaming parse (``iterparse``) and scans each chunk as it passes."""
from __future__ import annotations

import re

_WORDS = ("<!doctype", "<!entity")
_ENCODINGS = ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")
_PATTERN = re.compile(b"|".join(re.escape(w.encode(enc)) for w in _WORDS for enc in _ENCODINGS), re.IGNORECASE)
_OVERLAP = 4 * len(_WORDS[0])  # longest keyword (UTF-32) so a keyword split across two chunks is still seen


def _refuse(data: bytes) -> None:
    if _PATTERN.search(data):
        raise ValueError("the file declares a DOCTYPE or XML entities, which are not accepted")


def check(data: bytes) -> None:
    """Raise ValueError when the document holds ``<!DOCTYPE`` or ``<!ENTITY`` anywhere, in any letter case."""
    _refuse(bytes(data))


class guard:
    """A read-only file wrapper: ``read`` scans every chunk (plus the tail of the one before) and raises ValueError."""

    def __init__(self, fileobj):
        self._f, self._tail = fileobj, b""

    def read(self, size=-1):
        chunk = self._f.read() if size is None or size < 0 else self._f.read(size)
        if chunk:
            window = self._tail + bytes(chunk)
            _refuse(window)
            self._tail = window[-_OVERLAP:]
        return chunk

    def close(self):
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
