"""A small cross-process lock: the lock is the exclusive creation of ``<file>.lock``."""
from __future__ import annotations

import itertools
import logging
import os
import time
from pathlib import Path

_log = logging.getLogger("caravan.lock")
_counter = itertools.count()


class LockTimeout(Exception):
    """The lock stayed taken for the whole timeout."""


class FileLock:
    """Context manager. Takes the lock by creating ``<path>.lock`` (failing if it exists) and writing the pid and
    the time into it; retries every 0.1 s until ``timeout``, then raises ``LockTimeout``. A lock file older than
    ``stale_after`` seconds is taken to be left by a crashed command: it is removed, with a warning in the log."""

    poll = 0.1

    def __init__(self, path: Path, timeout: float = 10.0, stale_after: float = 120.0):
        path = Path(path)
        self._lock = path.with_name(path.name + ".lock")
        self._timeout = timeout
        self._stale_after = stale_after
        self._held = False

    def _try_create(self) -> bool:
        try:
            fd = os.open(str(self._lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        except PermissionError:  # on Windows a lock file being deleted by its owner answers like this
            return False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("%d %f\n" % (os.getpid(), time.time()))
        except BaseException:  # an empty lock file would block every command until it goes stale
            try:
                os.close(fd)  # still open when fdopen itself failed (Windows cannot delete an open file)
            except OSError:
                pass
            try:
                os.unlink(str(self._lock))
            except OSError:
                pass
            raise
        return True

    def _what(self) -> str:
        """What the lock guards, for a message: the file's name, or for a folder's own lock (``<folder>/.lock``) the
        folder."""
        guarded = self._lock.with_name(self._lock.name[:-len(".lock")])
        return str(guarded.parent) if guarded.name.startswith(".") else guarded.name

    def _stat(self):
        return self._lock.stat()

    def _remove_if_stale(self) -> None:
        """Take a stale lock away. The file is first renamed to a name of its own (only one waiter's rename can
        succeed), then checked to be the very file that was judged stale; if a fresh lock took its place in the
        meantime, it is put back, never deleted."""
        try:
            seen = self._stat()
        except OSError:
            return
        age = time.time() - seen.st_mtime
        if age <= self._stale_after:
            return
        mine = self._lock.with_name("%s.stale.%d.%d" % (self._lock.name, os.getpid(), next(_counter)))
        try:
            os.replace(str(self._lock), str(mine))
        except OSError:
            return
        try:
            got = mine.stat()
            if (got.st_mtime_ns, got.st_size) != (seen.st_mtime_ns, seen.st_size):
                try:
                    os.link(str(mine), str(self._lock))  # fails if yet another lock exists: then it stays theirs
                except OSError:
                    pass
                return
            _log.warning("removed the stale lock %s (%.0f s old)", self._lock, age)
        except OSError:
            return
        finally:
            try:
                os.unlink(str(mine))
            except OSError:
                pass

    def __enter__(self):
        self._lock.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self._timeout
        while not self._try_create():
            self._remove_if_stale()
            if time.monotonic() >= deadline:
                raise LockTimeout("another Caravan command is writing %s" % self._what())
            time.sleep(self.poll)
        self._held = True
        return self

    def __exit__(self, *exc):
        if self._held:
            self._held = False
            try:
                os.unlink(str(self._lock))
            except OSError:
                pass
        return False
