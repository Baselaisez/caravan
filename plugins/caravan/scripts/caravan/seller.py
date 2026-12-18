"""The origin side: who the seller is, which pack holds the seller's national rules, and which national lists the
buyer is checked against by hand. Nothing here names a country: a list, its name and its links come from the origin
pack's ``texts.json`` (key ``national_lists``). With no origin pack the seller runs in generic origin mode: there are
no national lists, and the user names the list they checked."""
from __future__ import annotations

import re
from datetime import date
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import countries, io_utf8, packs, textfold
from .issues import Issue
from .readback import OriginNote

PROFILE_UNREAD = "<company.json unreadable>"  # country()'s text for a profile file that is there but cannot be read


def country(data_dir) -> Tuple[Optional[str], Optional[str]]:
    """(the seller's two-letter country from the profile, company.json, read as a country: a country name or a
    code gives the code, and a user-assigned code such as ZZ is kept as written; the text as written). The code is
    None when there is no profile country or it cannot be read; the text is None when there is none."""
    path = Path(data_dir) / "company.json"
    try:
        value = io_utf8.read_json(path).get("country")
    except (OSError, ValueError, RecursionError, AttributeError):
        return None, (PROFILE_UNREAD if path.is_file() else None)  # a file that is there is said, not passed over
    if value is not None and not isinstance(value, str):
        return None, str(value)  # a number or a list: said, not passed over
    if not (isinstance(value, str) and value.strip()):
        return None, None
    text = value.strip()
    return countries.code_of(text) or (text if re.fullmatch(r"[A-Z]{2}", text) else None), text


def origin_pack(data_dir, roots=None) -> Optional[packs.Pack]:
    """The origin pack of the seller's country, or None: generic origin mode (no profile country, a country with no
    pack, or a pack that is not for origins). A pack that fails its check raises ``packs.PackError``; callers turn it
    into E_PACK_INVALID."""
    code, _ = country(data_dir)
    if code is None:
        return None
    pack = packs.load_pack(code, Path(data_dir), roots)
    return pack if pack is not None and "origin" in pack.roles else None


@dataclass
class NationalList:
    """A national list the origin pack names for the buyer check. ``text`` is the statement shown when the user
    records a check of it (``{date}`` stands for the day of the latest check)."""
    key: str
    name: Dict[str, str]
    links: List[str] = field(default_factory=list)
    text: Dict[str, str] = field(default_factory=dict)
    to_confirm: bool = False
    texts: Dict[str, Dict[str, str]] = field(default_factory=dict)  # display texts that replace the generic ones

    def display(self, key: str, lang: str = "en") -> Optional[str]:
        """The pack's own wording for the display text ``key`` in ``lang`` (English when it has none in that language),
        or None when the pack gives none: the caller then uses Caravan's generic text."""
        by_lang = self.texts.get(key)
        return _pick(by_lang, lang) if by_lang else None

    def label(self, lang: str = "en") -> str:
        return _pick(self.name, lang) or self.key

    def statement(self, day: str, lang: str = "en") -> str:
        return (_pick(self.text, lang) or "").replace("{date}", day)


def _pick(by_lang: Dict[str, str], lang: str) -> Optional[str]:
    if lang in by_lang:
        return by_lang[lang]
    if "en" in by_lang:
        return by_lang["en"]
    return next(iter(by_lang.values()), None)


def national_lists(pack: Optional[packs.Pack]) -> List[NationalList]:
    """The pack's national lists, in the order the pack gives them; [] in generic mode or when the pack names none."""
    entry = pack.texts.get("national_lists") if pack is not None else None
    items = entry.get("lists") if isinstance(entry, dict) else None
    out: List[NationalList] = []
    for item in items if isinstance(items, list) else []:
        out.append(NationalList(item["key"], dict(item["name"]), list(item.get("links", [])),
                                dict(item.get("text", {})),
                                item.get("to_confirm", False) is True or packs.is_to_confirm(entry),
                                {k: dict(v) for k, v in item.get("texts", {}).items()}))
    return out


def _same(a: str, b: str) -> bool:
    return textfold.fold(" ".join(a.split())) == textfold.fold(" ".join(b.split()))


def find_list(pack: Optional[packs.Pack], key_or_name: str) -> Optional[NationalList]:
    """The pack's list with this key, else the one with this name in any language (compared folded, spaces
    collapsed); None when the pack has no such list or there is no pack."""
    if not isinstance(key_or_name, str):
        return None
    lists = national_lists(pack)
    for nl in lists:
        if _same(nl.key, key_or_name):
            return nl
    for nl in lists:
        if any(_same(n, key_or_name) for n in nl.name.values()):
            return nl
    return None


def _pack_lang_text(pack: packs.Pack, by_lang: Dict[str, str]) -> str:
    """The text in the pack's first language that has one, else English, else the first text there is."""
    for lang in pack.languages:
        if lang in by_lang:
            return by_lang[lang]
    return _pick(by_lang, "en") or ""


def invoice_notes(pack: Optional[packs.Pack], on: date) -> Tuple[List[OriginNote], List[Issue]]:
    """The notes the origin pack asks the seller's invoice data sheet to carry (each in the pack's first language
    that has a text, with its code when it has one), and ``W_RATE_STALE`` when the entry was last checked more
    than 12 months before ``on``. In generic mode (no pack): nothing. A pack with no row says so, as a warning
    (``W_PACK_TEXT_MISSING``): silence is never read as "nothing required"."""
    if pack is None:
        return [], []
    entry = pack.texts.get("invoice_notes")
    items = entry.get("notes") if isinstance(entry, dict) else None
    confirm = packs.is_to_confirm(entry)
    if confirm and not isinstance(items, list) or confirm and not items:  # to_confirm with no body (C4)
        return [], [packs.confirm_issue(pack, "invoice_notes")]
    if not isinstance(items, list) or not items:
        return [], [Issue("W_PACK_TEXT_MISSING", "warning", "nothing recorded in the %s pack for invoice_notes; "
                          "check your rules" % pack.country)]
    mark = packs.TO_CONFIRM_MARK + " " if confirm else ""
    notes = [OriginNote(key=i["key"], text=mark + _pack_lang_text(pack, i["text"]), code=i.get("code"))
             for i in items]
    warnings: List[Issue] = [packs.confirm_issue(pack, "invoice_notes")] if confirm else []
    checked = date.fromisoformat(entry["checked_on"]) if entry.get("checked_on") else None
    if checked is not None and packs.stale(checked, on):
        warnings.append(Issue("W_RATE_STALE", "warning", "invoice_notes from %s was last checked on %s, more than 12 "
                              "months before %s" % (entry["source"], checked.isoformat(), on.isoformat())))
    return notes, warnings


def declaration_note(pack: Optional[packs.Pack], lang: str = "en") -> Optional[str]:
    """The pack's short wording for its export declaration (it fills "destination customs and ... may need ..."), in
    ``lang`` (English when the pack has none in that language); None in generic mode or when the pack gives none."""
    entry = pack.texts.get("export_declaration_note") if pack is not None else None
    by_lang = entry.get("text") if isinstance(entry, dict) else None
    text = _pick(by_lang, lang) if isinstance(by_lang, dict) and by_lang else None
    return text + " " + packs.TO_CONFIRM_MARK if text and packs.is_to_confirm(entry) else text
