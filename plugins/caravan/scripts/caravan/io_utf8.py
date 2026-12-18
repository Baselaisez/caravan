"""UTF-8 file helpers: every file is opened with an explicit encoding, writes are atomic."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any, List, Tuple, Union


def setup_stdout() -> None:
    """Print Unicode safely on a Windows console (cp1254 and others)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError("not JSON serialisable: %r" % (type(obj).__name__,))


def atomic_write_text(path: Path, text: str) -> None:
    """Write to a temp file in the same folder, then replace the target."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_temp(path: Path, text) -> str:
    """Write ``text`` (a str, or bytes for a binary file such as a workbook) to a new temp file beside ``path`` and
    return the temp file's name."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        if isinstance(text, bytes):
            with os.fdopen(fd, "wb") as f:
                f.write(text)
        else:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    except BaseException:
        _remove(tmp)
        raise
    return tmp


def _remove(name: str) -> None:
    try:
        os.unlink(name)
    except OSError:
        pass


def atomic_write_set(items: List[Tuple[Path, Union[str, bytes]]]) -> None:
    """Write several files as one set: every text goes to a temp file in its target's folder first; only when all
    are written are the targets replaced. If a temp write (or reading an old target) fails, the temps are removed
    and no target is touched.
    If a replace fails, the targets already replaced get their old content back (or are removed if they did not
    exist), so the old set stays whole. Raises the OSError either way."""
    items = [(Path(p), t) for p, t in items]
    temps: List[str] = []
    try:
        for path, text in items:
            path.parent.mkdir(parents=True, exist_ok=True)
            temps.append(_write_temp(path, text))
        old = [path.read_bytes() if path.is_file() else None for path, _ in items]  # inside: a failed read cleans up
    except BaseException:
        for tmp in temps:
            _remove(tmp)
        raise
    done = 0
    try:
        for (path, _), tmp in zip(items, temps):
            os.replace(tmp, path)
            done += 1
    except BaseException:
        for tmp in temps[done:]:
            _remove(tmp)
        for (path, _), before in zip(items[:done], old[:done]):
            try:
                if before is None:
                    os.unlink(path)
                else:
                    with open(path, "wb") as f:
                        f.write(before)
            except OSError:
                pass
        raise


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, default=_default) + "\n")
