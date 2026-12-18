"""Proforma numbers: one number per doc_id, never reused, revisions as "Rev. n"."""
from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Optional

from . import io_utf8
from .lock import FileLock

_REV = re.compile(r"^(.*?)(?: Rev\. \d+)?$")


def _base(number):
    return _REV.match(number.strip()).group(1)


def _serialised(method):
    """Run a Counter method that loads, changes and saves the state while holding the file lock."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._locked():
            return method(self, *args, **kwargs)
    return wrapper


class WrongDocument(ValueError):
    """A revision was asked for under a doc_id the number was not issued for."""


class ContentChanged(ValueError):
    """The same doc_id was issued before with different content (a ``ValueError``, so old callers still catch it)."""


class Counter:
    """State lives in counters.json: "next" (last serial per prefix-year), "docs" (doc_id -> number),
    "numbers" (number -> status, revision, doc_id, content_hash, revision_hashes). The content hash is the
    SHA-256 of the document the number was issued for; revision_hashes holds the hash of each revision
    ("1", "2", ...). A hash that is missing (an older file) is unknown: a finalize takes it over, and a
    revise with any hash then takes the next revision."""

    lock_timeout = 10.0  # seconds to wait for another Caravan command that is writing counters.json

    def __init__(self, data_dir: Path):
        self._path = Path(data_dir) / "counters.json"

    def _locked(self):
        """Held around every load-modify-save, so two commands never lose each other's update."""
        return FileLock(self._path, timeout=self.lock_timeout)

    def _load(self):
        if self._path.exists():
            return io_utf8.read_json(self._path)
        return {"next": {}, "docs": {}, "numbers": {}}

    def _save(self, state):
        io_utf8.atomic_write_json(self._path, state)

    @staticmethod
    def _full(number: str, revision: int) -> str:
        return number if revision == 0 else "%s Rev. %d" % (number, revision)

    @staticmethod
    def _latest_hash(entry) -> Optional[str]:
        if entry["revision"] == 0:
            return entry.get("content_hash")
        return entry.get("revision_hashes", {}).get(str(entry["revision"]))

    @_serialised
    def finalize(self, doc_id: str, prefix: str, year: int, content_hash: Optional[str] = None) -> str:
        """The number of a document: the same one every time for the same doc_id and content (the full
        "<number> Rev. n" when the content is that of the latest revision). A changed content under the same
        doc_id is refused (it needs `doc revise`); with no hash given nothing is compared. One doc_id keeps
        one series: a number of another prefix under it is refused."""
        state = self._load()
        existing = state["docs"].get(doc_id)
        if existing is not None:
            if not existing.startswith(prefix + "-"):
                raise ValueError("doc_id %r already holds %s, which is not a %s number; give the document "
                                 "a new doc_id" % (doc_id, existing, prefix))
            entry = state["numbers"][existing]
            if entry["status"] == "cancelled":
                raise ValueError("%s was cancelled and is never issued again; give the document a new doc_id"
                                 % existing)
            if content_hash is None:
                return existing
            stored = self._latest_hash(entry)
            if stored is None:
                if entry["revision"] == 0:
                    entry["content_hash"] = content_hash
                else:
                    entry.setdefault("revision_hashes", {})[str(entry["revision"])] = content_hash
                self._save(state)
            elif stored != content_hash:
                raise ContentChanged("%s was issued with different content; use doc revise"
                                 % self._full(existing, entry["revision"]))
            return self._full(existing, entry["revision"])
        key = "%s-%d" % (prefix, year)
        serial = state["next"].get(key, 0) + 1
        number = "%s-%04d" % (key, serial)
        state["next"][key] = serial
        state["docs"][doc_id] = number
        state["numbers"][number] = {"status": "issued", "revision": 0, "doc_id": doc_id}
        if content_hash is not None:
            state["numbers"][number]["content_hash"] = content_hash
        self._save(state)
        return number

    @_serialised
    def revise(self, number: str, doc_id: str, content_hash: str) -> str:
        """The next "<base> Rev. n" for the document the number was issued for. Asked again with the content
        of the latest revision, it returns that revision, so a re-run is safe."""
        state = self._load()
        base = _base(number)
        entry = state["numbers"].get(base)
        if entry is None:
            raise ValueError("%s was never issued" % base)
        if entry["status"] == "cancelled":
            raise ValueError("%s is cancelled and cannot be revised" % base)
        if entry.get("doc_id") != doc_id:
            raise WrongDocument("%s was issued for another document (doc_id %r), not %r"
                                % (base, entry.get("doc_id"), doc_id))
        if entry["revision"] > 0 and self._latest_hash(entry) == content_hash:
            return self._full(base, entry["revision"])
        entry["revision"] += 1
        entry.setdefault("revision_hashes", {})[str(entry["revision"])] = content_hash
        self._save(state)
        return self._full(base, entry["revision"])

    @_serialised
    def cancel(self, number: str) -> None:
        state = self._load()
        base = _base(number)
        entry = state["numbers"].get(base)
        if entry is None:
            raise ValueError("%s was never issued" % base)
        if entry["status"] != "cancelled":
            entry["status"] = "cancelled"
            self._save(state)

    def status(self, number: str) -> str:
        entry = self._load()["numbers"].get(_base(number))
        return "unknown" if entry is None else entry["status"]

    def number_of(self, doc_id: str) -> Optional[str]:
        """The number issued under ``doc_id`` (without a revision), or ``None`` when none was."""
        return self._load()["docs"].get(doc_id)

    def issued(self, doc_id: str):
        """(full number, status, issued content hash) of the document, read only; ``None`` when no number was issued.
        The full number carries " Rev. n" for a revised document; the hash is that of the latest revision (``None``
        when unknown, as in an older file)."""
        state = self._load()
        base = state["docs"].get(doc_id)
        if base is None:
            return None
        entry = state["numbers"][base]
        return self._full(base, entry["revision"]), entry["status"], self._latest_hash(entry)

    def knows(self, number: str) -> bool:
        """True when the number (with or without " Rev. n") was issued here, whatever its status."""
        return _base(number) in self._load()["numbers"]


def is_proforma_ref(ref: str, prefix: str, counter: Optional[Counter] = None) -> bool:
    """True when ref is a proforma number: one recorded in the counter, or one shaped like the proforma
    series "<prefix>-YYYY-NNNN" with an optional " Rev. n"."""
    if counter is not None and counter.knows(ref):
        return True
    return re.match(r"^%s-\d{4}-\d{4}(?: Rev\. \d+)?$" % re.escape(prefix), ref) is not None
