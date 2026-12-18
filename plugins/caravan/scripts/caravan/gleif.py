"""Read a GLEIF ``lei-records`` search reply (JSON:API). Pure parsing: no network, no files.

An LEI record shows that a legal-entity identifier was issued to a name; it does not show that the company is
sound or safe, and many small firms have none."""
from __future__ import annotations

import json
from typing import Any, List, Optional


class GleifInvalid(Exception):
    """The reply is not the expected JSON:API shape."""


def _get(obj: Any, *path: str) -> Any:
    for p in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(p)
    return obj


def _text(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _other_names(raw: Any) -> List[str]:
    out: List[str] = []
    for item in raw if isinstance(raw, list) else []:
        name = _text(item.get("name") if isinstance(item, dict) else item)
        if name and name not in out:
            out.append(name)
    return out


def parse(data: bytes, retrieved_at: str) -> List[dict]:
    """The records of a search reply, each with ``lei``, ``legal_name``, ``other_names``, ``country``,
    ``entity_status``, ``registration_status``, ``last_update``, ``gaps`` (the missing fields) and
    ``retrieved_at``. A missing nested key is None and listed in ``gaps``; a wrong shape is GleifInvalid."""
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise GleifInvalid("the reply is not JSON") from None
    rows = doc.get("data") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        raise GleifInvalid("the reply has no data list")
    out = []
    for row in rows:
        attrs = row.get("attributes") if isinstance(row, dict) else None
        if not isinstance(attrs, dict):
            raise GleifInvalid("a record has no attributes")
        entity, reg = attrs.get("entity"), attrs.get("registration")
        if (entity is not None and not isinstance(entity, dict)) or (reg is not None and not isinstance(reg, dict)):
            raise GleifInvalid("a record has an entity or registration that is not an object")
        rec = {"lei": _text(attrs.get("lei")), "legal_name": _text(_get(entity, "legalName", "name")),
               "other_names": _other_names(_get(entity, "otherNames")),
               "country": _text(_get(entity, "legalAddress", "country")), "entity_status": _text(_get(entity, "status")),
               "registration_status": _text(_get(reg, "status")), "last_update": _text(_get(reg, "lastUpdateDate"))}
        rec["gaps"] = [k for k in ("lei", "legal_name", "country", "entity_status", "registration_status",
                                   "last_update") if rec[k] is None]
        rec["retrieved_at"] = retrieved_at
        out.append(rec)
    return out


def total(data: bytes) -> Optional[int]:
    """``meta.pagination.total`` when the reply gives one; a missing or odd meta is None, never an error."""
    try:
        value = _get(json.loads(data.decode("utf-8-sig")), "meta", "pagination", "total")
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
