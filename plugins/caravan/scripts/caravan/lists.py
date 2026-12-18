"""Sanctions lists (UN, OFAC SDN, EU, UK): streaming parsers and a 24-hour local index.

Each list is downloaded whole and searched on this computer, so a buyer's name never leaves it. A parser reads the
file with ``iterparse`` and clears each entry after use; ``build_index`` writes the index as the entries stream by,
then keeps only the index and deletes the raw file.

The element names are DOCUMENTED names (see docs/research/2026-12-plan-3-sources.md), not checked against a live
file, so tags are matched on the local name (the XML namespace is ignored; OFAC changed its namespace in 2024) and
a list that gives no entries at all is refused rather than indexed empty."""
from __future__ import annotations

import json
import os
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional

from . import fetch, msg, xmlsafe

KINDS = ("un", "ofac", "eu", "uk")
MAX_UNPACKED = 300 * 1024 * 1024  # bytes read out of an OFAC ZIP member; counted, never taken from the ZIP header
MAX_AGE = timedelta(hours=24)
# the list's own date: older than SOURCE_WARN_DAYS warns (still counts); older than SOURCE_MAX_DAYS does not count
SOURCE_WARN_DAYS = 30
SOURCE_MAX_DAYS = 90
# the sources.json entry that each list is downloaded from
SOURCE_KEY = {"un": "un", "ofac": "ofac_sdn", "eu": "eu", "uk": "uk"}


class ListInvalid(Exception):
    """The file is not the expected sanctions list."""


class Stale(Exception):
    """The index is older than 24 hours."""


class IndexWriteFailed(Exception):
    """The index could not be written (for example the old index is open in another program); the old one is kept."""


class NotFetched(Exception):
    """There is no index for the list yet."""


class Outdated(Exception):
    """The list's own date is more than 90 days old, or an imported list gives no date: it does not count as
    checked. The message is the status text ("not checked: ...")."""


@dataclass
class Entry:
    list: str
    ref: str
    kind: str
    names: List[str]
    countries: List[str]
    listed_on: Optional[str]
    programme: Optional[str]


@dataclass
class Index:
    list: str
    source_date: Optional[str]
    retrieved_at: str
    credit: str
    entries: List[Entry] = field(default_factory=list)
    skipped: int = 0
    origin: str = "fetch"  # "fetch" (Caravan downloaded it) or "import" (a file the user downloaded)


# ------------------------------------------------------------------ element helpers
def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _clean(text: Optional[str]) -> str:
    return " ".join(text.split()) if text else ""


def _children(el, name: str):
    return [c for c in el if _local(c.tag) == name]


def _child_text(el, name: str) -> str:
    for c in _children(el, name):
        t = _clean(c.text) if len(c) == 0 else _clean("".join(c.itertext()))
        if t:
            return t
    return ""


def _descendants(el, name: str):
    return [d for d in el.iter() if d is not el and _local(d.tag) == name]


def _texts(el, name: str) -> List[str]:
    """Non-empty text of every descendant called ``name``; a ``VALUE`` child counts as the element's text."""
    out = []
    for d in _descendants(el, name):
        t = _clean(d.text) or _child_text(d, "VALUE")
        if t:
            out.append(t)
    return out


def _attrs(el) -> Dict[str, str]:
    return {_local(k).lower(): v for k, v in el.attrib.items()}


def _uniq(items) -> List[str]:
    seen, out = set(), []
    for i in items:
        i = _clean(i)
        if i and i not in seen:
            seen.add(i)
            out.append(i)
    return out


_MONTH_FIRST = ("%m/%d/%Y",)  # OFAC
_DAY_FIRST = ("%d/%m/%Y", "%d-%m-%Y", "%d %B %Y")  # UK; the UN and EU files use ISO dates (no format needed)


def _iso(text: Optional[str], formats: tuple = ()) -> Optional[str]:
    """A date as YYYY-MM-DD when it is ISO or matches one of ``formats`` (each list names its own, so a day-first
    UK date is never read month-first); the raw text otherwise; None when empty."""
    t = _clean(text)
    if not t:
        return None
    for fmt in formats:
        try:
            return datetime.strptime(t, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return t[:10] if len(t) >= 10 and t[4:5] == "-" and t[7:8] == "-" else t


# ------------------------------------------------------------------ per-list entry builders
def _un(el) -> Optional[Entry]:
    kind = "individual" if _local(el.tag) == "INDIVIDUAL" else "entity"
    alias = "INDIVIDUAL_ALIAS" if kind == "individual" else "ENTITY_ALIAS"
    own = " ".join(_child_text(el, n) for n in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")
                   if _child_text(el, n))
    names = [own, _child_text(el, "NAME_ORIGINAL_SCRIPT")]
    for a in _children(el, alias):
        names.append(_child_text(a, "ALIAS_NAME"))
    countries = _texts(el, "NATIONALITY") + _texts(el, "NATIONALITY2") + [
        c for addr in _descendants(el, "COUNTRY") for c in [_clean(addr.text)]]
    ref = _child_text(el, "REFERENCE_NUMBER") or _child_text(el, "DATAID")  # else the stream numbers it
    programme = _child_text(el, "UN_LIST_TYPE") or (_texts(el, "LIST_TYPE") or [None])[0]
    return Entry("un", ref, kind, _uniq(names), _uniq(countries), _iso(_child_text(el, "LISTED_ON")), programme)


def _ofac_name(el) -> str:
    return " ".join(n for n in (_child_text(el, "firstName"), _child_text(el, "lastName")) if n)


def _ofac(el) -> Optional[Entry]:
    names = [_ofac_name(el)]
    for aka in _descendants(el, "aka"):
        names.append(_ofac_name(aka))
    countries = _texts(el, "country")
    programmes = _uniq(t for p in _descendants(el, "program") for t in [p.text])
    return Entry("ofac", _child_text(el, "uid"), (_child_text(el, "sdnType") or "unknown").lower(), _uniq(names),
                 _uniq(countries), None, ", ".join(programmes) or None)


def _eu(el) -> Optional[Entry]:
    a = _attrs(el)
    names = []
    for n in _descendants(el, "nameAlias"):
        na = _attrs(n)
        whole = na.get("wholename") or " ".join(na[k] for k in ("firstname", "middlename", "lastname") if na.get(k))
        names.append(whole)
    countries = [_attrs(c).get("countryiso2code") or _attrs(c).get("countrydescription", "")
                 for tag in ("citizenship", "address", "birth", "birthdate") for c in _descendants(el, tag)]
    code = ""
    for s in _descendants(el, "subjectType"):
        sa = _attrs(s)
        code = (sa.get("classificationcode") or sa.get("code") or "").lower()
    kind = "individual" if code in ("p", "person") else "entity" if code in ("e", "enterprise", "entity") else code or "unknown"
    prog = ""
    for r in _descendants(el, "regulation"):
        ra = _attrs(r)
        prog = ra.get("programme") or ra.get("numbertitle") or prog
    return Entry("eu", a.get("eureferencenumber") or a.get("logicalid", ""), kind, _uniq(names),
                 _uniq(countries), _iso(a.get("designationdate")), prog or None)


def _uk(el) -> Optional[Entry]:
    names = []
    for n in _descendants(el, "Name"):
        parts = [_child_text(n, "Name%d" % i) for i in range(1, 7)]
        names.append(" ".join(p for p in parts if p) or _clean(n.text))
    for d in el.iter():
        if "nonlatin" in _local(d.tag).lower():
            names.append(_clean(d.text))
    countries = _texts(el, "Nationality") + _texts(el, "Country")
    kind = (_child_text(el, "IndividualEntityShip") or "unknown").lower()
    return Entry("uk", _child_text(el, "UniqueID"), kind, _uniq(names), _uniq(countries),
                 _iso(_child_text(el, "DateDesignated"), _DAY_FIRST), _child_text(el, "RegimeName") or None)


def _root_date(*keys: str, formats: tuple = ()) -> Callable:
    def on_root(el, meta):
        a = _attrs(el)
        for k in keys:
            if a.get(k):
                meta["source_date"] = _iso(a[k], formats)
                return
    return on_root


def _ofac_end(el, meta) -> None:
    if _local(el.tag) == "Publish_Date" and _clean(el.text):
        meta["source_date"] = _iso(el.text, _MONTH_FIRST)


@dataclass
class _Spec:
    root: str
    entries: tuple
    build: Callable
    on_root: Callable
    on_end: Optional[Callable] = None


_SPECS = {
    "un": _Spec("CONSOLIDATED_LIST", ("INDIVIDUAL", "ENTITY"), _un, _root_date("dategenerated")),
    "ofac": _Spec("sdnList", ("sdnEntry",), _ofac, lambda el, meta: None, _ofac_end),
    "eu": _Spec("export", ("sanctionEntity",), _eu, _root_date("generationdate")),
    "uk": _Spec("Designations", ("Designation",), _uk, _root_date("dategenerated", "generationdate", formats=_DAY_FIRST)),
}


# ------------------------------------------------------------------ reading
class _Capped:
    """Counts the bytes read and raises ListInvalid past ``MAX_UNPACKED``."""

    def __init__(self, fileobj):
        self._f, self._n = fileobj, 0

    def read(self, size=-1):
        chunk = self._f.read(size)
        self._n += len(chunk)
        if self._n > MAX_UNPACKED:
            raise ListInvalid("the file unpacks to more than %d MB; it is not a sanctions list" % (MAX_UNPACKED >> 20))
        return chunk

    def close(self):
        self._f.close()


@contextmanager
def _open(kind: str, path: Path):
    """A guarded byte stream of the XML: through ``zipfile`` for an OFAC ZIP, directly otherwise."""
    path = Path(path)
    try:
        if kind == "ofac" and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                members = [i for i in z.infolist() if not i.is_dir()]
                if len(members) != 1 or not members[0].filename.lower().endswith(".xml"):
                    raise ListInvalid("the ZIP must hold exactly one XML file, it holds %s"
                                      % (", ".join(i.filename for i in members) or "nothing"))
                with z.open(members[0]) as member:
                    yield xmlsafe.guard(_Capped(member))
        else:
            with open(path, "rb") as f:
                yield xmlsafe.guard(_Capped(f))
    except (OSError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as exc:
        raise ListInvalid('"%s" cannot be read: %s' % (path.name, exc))


def _stream(kind: str, path: Path, meta: dict) -> Iterator[Entry]:
    spec = _SPECS[kind]
    stack: list = []
    count = 0
    seen = 0
    meta["skipped"] = 0
    try:
        with _open(kind, path) as f:
            for event, el in ET.iterparse(f, events=("start", "end")):
                name = _local(el.tag)
                if event == "start":
                    if not stack:
                        if name != spec.root:
                            raise ListInvalid("this is not a %s list file: the top element is <%s>, expected <%s>"
                                              % (kind.upper(), name, spec.root))
                        spec.on_root(el, meta)
                    stack.append(el)
                    continue
                stack.pop()
                if spec.on_end:
                    spec.on_end(el, meta)
                if name in spec.entries:
                    seen += 1
                    entry = spec.build(el)
                    el.clear()
                    if stack:
                        stack[-1].remove(el)
                    if entry is None or not entry.names:
                        meta["skipped"] += 1  # a record with no name at all cannot be matched; it is counted
                        continue
                    if not entry.ref:
                        entry.ref = "%s-pos-%d" % (kind, seen)
                    count += 1
                    yield entry
    except ET.ParseError as exc:
        raise ListInvalid('"%s" is not a readable XML file: %s' % (Path(path).name, exc))
    except ValueError as exc:  # the DOCTYPE/ENTITY guard
        raise ListInvalid('"%s": %s' % (Path(path).name, exc))
    if count == 0:
        raise ListInvalid('no %s entries were found in "%s"' % (kind.upper(), Path(path).name))


def parse(kind: str, path: Path) -> Iterator[Entry]:
    """Stream the entries of a list file. Raises ``ListInvalid`` (when read) for a file that is not that list."""
    if kind not in _SPECS:
        raise ValueError("unknown list %r (one of %s)" % (kind, ", ".join(KINDS)))
    return _stream(kind, Path(path), {})


# ------------------------------------------------------------------ the index
def _index_path(kind: str, data_dir: Path) -> Path:
    return Path(data_dir) / "lists" / (kind + ".index.json")


def _stamp(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_index(kind: str, raw: Path, data_dir: Path, now: Optional[datetime] = None,
                delete_raw: bool = True, imported: bool = False) -> Path:
    """Index ``raw`` into ``<data>/lists/<kind>.index.json`` and delete ``raw`` (Caravan's own download) unless
    ``delete_raw`` is False (a file the user named: it is read where it is and left alone).

    ``retrieved_at`` is ``now`` for a list Caravan fetched. For an ``imported`` file it is the file's modification time
    in UTC (when the user downloaded it, never later than ``now``), so an old download is stale like an old fetch.

    The entries are written while they stream, to a temporary file that replaces the old index only when the whole
    file was read, so a failed parse leaves the previous index (and the raw file) untouched."""
    if kind not in _SPECS:
        raise ValueError("unknown list %r (one of %s)" % (kind, ", ".join(KINDS)))
    now = now or datetime.now(timezone.utc)
    raw = Path(raw)
    if imported:
        try:
            saved = datetime.fromtimestamp(os.stat(str(raw)).st_mtime, timezone.utc)
        except (OSError, OverflowError, ValueError) as exc:
            raise ListInvalid("%s cannot be read: %s" % (raw.name, exc.__class__.__name__))
        now = min(saved, now if now.tzinfo else now.replace(tzinfo=timezone.utc))
    meta: dict = {}
    target = _index_path(kind, data_dir)
    tmp: Optional[Path] = None
    count = 0
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=kind + ".index.", suffix=".tmp", dir=str(target.parent))
        tmp = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write('{"entries":[')
            for entry in _stream(kind, raw, meta):
                if count:
                    out.write(",")
                out.write(json.dumps({"ref": entry.ref, "kind": entry.kind, "names": entry.names,
                                      "countries": entry.countries, "listed_on": entry.listed_on,
                                      "programme": entry.programme}, ensure_ascii=False, separators=(",", ":")))
                count += 1
            tail = {"list": kind, "count": count, "skipped": meta.get("skipped", 0),
                    "source_date": meta.get("source_date"), "retrieved_at": _stamp(now),
                    "origin": "import" if imported else "fetch", "credit": fetch.source(SOURCE_KEY[kind])["credit"]}
            out.write("]," + json.dumps(tail, ensure_ascii=False, separators=(",", ":"))[1:])
        os.replace(tmp, target)
    except BaseException as exc:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
        if isinstance(exc, OSError):  # not a bad list: the index could not be written; the old one stays
            raise IndexWriteFailed("the %s index could not be written (%s); the earlier index was kept"
                                   % (kind.upper(), exc))
        raise
    for leftover in ((raw, raw.with_name(raw.name + ".meta.json")) if delete_raw else ()):
        try:
            leftover.unlink()
        except OSError:
            pass
    return target


def read_index(kind: str, data_dir: Path) -> Index:
    """Read the index without the age check (``load_index`` adds it)."""
    path = _index_path(kind, data_dir)
    if not path.is_file():
        raise NotFetched("the %s list has not been fetched" % kind.upper())
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        entries = [Entry(kind, e["ref"], e["kind"], e["names"], e["countries"], e["listed_on"], e["programme"])
                   for e in obj["entries"]]
        # an index written before the origin was recorded is a fetch; any other value counts as an import (the
        # stricter rule)
        origin = obj.get("origin", "fetch")
        return Index(kind, obj["source_date"], obj["retrieved_at"], obj["credit"], entries, int(obj.get("skipped", 0)),
                     origin if origin == "fetch" else "import")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ListInvalid("the %s index cannot be read (%s); fetch the list again" % (kind.upper(), exc))


def age(index: Index, now: datetime) -> timedelta:
    got = datetime.strptime(index.retrieved_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now - got


def checked_age(index: Index, now: datetime) -> timedelta:
    """``age``, with a damaged ``retrieved_at`` raised as ListInvalid (never a crash)."""
    try:
        return age(index, now)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ListInvalid("the %s index cannot be read (retrieved_at: %s); fetch the list again"
                          % (index.list.upper(), exc.__class__.__name__))


def _source_day(index: Index):
    """The list's own date as a date, or None when it gives none (or one that is not YYYY-MM-DD)."""
    text = index.source_date
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def source_check(index: Index, now: datetime, label: Optional[str] = None):
    """What the list's own date says, on the day of ``now``: None (nothing to say), ``("warn", text)`` when it is more
    than 30 days old (the list still counts as checked), or ``("old", status)`` when it is more than 90 days old or an
    imported list gives no date (the list does not count; ``status`` is the "not checked: ..." text). A fetched list
    with no date of its own has nothing to say here: it is named by the day it was retrieved."""
    label = label or "%s list" % index.list.upper()
    day = _source_day(index)
    if day is None:
        if index.origin == "import":
            return "old", msg.en("msg_list_no_date")
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    days = (now.astimezone(timezone.utc).date() - day).days
    if days > SOURCE_MAX_DAYS:
        return "old", msg.en("msg_list_old", day=day.isoformat())
    if days > SOURCE_WARN_DAYS:
        return "warn", msg.en("msg_list_warn", list=label, day=day.isoformat())
    return None


def load_index(kind: str, data_dir: Path, now: datetime) -> Index:
    """The index of a list; ``Stale`` when it was retrieved more than 24 hours ago, ``Outdated`` when its own date is
    more than 90 days old (or an imported list gives none), ``NotFetched`` when there is none. A list dated more than
    30 days ago is returned: ``source_check`` gives its warning."""
    index = read_index(kind, data_dir)
    how_old = checked_age(index, now)
    if how_old > MAX_AGE:
        raise Stale("the %s list was fetched %d hours ago; fetch it again" % (kind.upper(), how_old.total_seconds() // 3600))
    said = source_check(index, now)
    if said is not None and said[0] == "old":
        raise Outdated(said[1])
    return index
