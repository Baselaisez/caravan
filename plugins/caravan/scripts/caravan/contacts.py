"""The user's suppliers and forwarders: one file, ``<data>/contacts.json``."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from . import io_utf8
from .lock import FileLock

ROLES = ("supplier", "forwarder")
ID_PATTERN = r"[A-Za-z0-9_-]{1,40}"
_FIELDS = ("id", "role", "name", "address_lines", "country", "contact_person", "email", "phone", "tax_id")


class ContactError(Exception):
    """A contact cannot be stored; ``code`` is the error code the command prints."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Contact:
    id: str
    role: str  # "supplier" | "forwarder"
    name: str
    address_lines: List[str]
    country: str
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    tax_id: Optional[str] = None


def _path(data_dir) -> Path:
    return Path(data_dir) / "contacts.json"


def validate(c: Contact) -> None:
    """Raise E_CONTACT_INVALID, naming every problem."""
    bad = []
    if not isinstance(c.id, str) or not re.fullmatch(ID_PATTERN, c.id):
        bad.append("id must be 1-40 letters, digits, - or _")
    if c.role not in ROLES:
        bad.append("role must be one of %s" % ", ".join(ROLES))
    if not isinstance(c.name, str) or not c.name.strip():
        bad.append("name must be a non-empty text")
    if not isinstance(c.address_lines, list) or not all(isinstance(x, str) for x in c.address_lines):
        bad.append("address_lines must be a list of texts")
    if not isinstance(c.country, str) or not c.country.strip():
        bad.append("country must be a non-empty text")
    for field in ("contact_person", "email", "phone", "tax_id"):
        value = getattr(c, field)
        if value is not None and not isinstance(value, str):
            bad.append("%s must be a text or null" % field)
    if isinstance(c.email, str) and not re.fullmatch(r"[^@\s]+@[^@\s]+", c.email):
        bad.append("email must look like name@domain")
    if bad:
        raise ContactError("E_CONTACT_INVALID", "contact %r is invalid: %s" % (c.id, "; ".join(bad)))


def from_dict(data) -> Contact:
    """A Contact from a JSON object; an unknown key is refused so a typo is not lost."""
    if not isinstance(data, dict):
        raise ContactError("E_CONTACT_INVALID", "a contact must be a JSON object")
    unknown = sorted(set(data) - set(_FIELDS))
    if unknown:
        raise ContactError("E_CONTACT_INVALID", "unknown contact field(s): %s" % ", ".join(unknown))
    missing = [k for k in ("id", "role", "name", "country") if k not in data]
    if missing:
        raise ContactError("E_CONTACT_INVALID", "missing contact field(s): %s" % ", ".join(missing))
    c = Contact(id=data["id"], role=data["role"], name=data["name"], address_lines=data.get("address_lines", []),
                country=data["country"], contact_person=data.get("contact_person"), email=data.get("email"),
                phone=data.get("phone"), tax_id=data.get("tax_id"))
    validate(c)
    return c


def load(data_dir) -> Dict[str, Contact]:
    path = _path(data_dir)
    if not path.is_file():
        return {}
    try:
        raw = io_utf8.read_json(path)
        return {item["id"]: from_dict(item) for item in raw["contacts"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ContactError("E_CONTACT_INVALID", "%s cannot be read: %s" % (path.name, exc))


def add(data_dir, c: Contact, force: bool = False) -> None:
    """Store a contact. An id already taken is E_CONTACT_EXISTS unless ``force`` replaces it."""
    validate(c)
    path = _path(data_dir)
    with FileLock(path):
        stored = load(data_dir)
        if c.id in stored and not force:
            raise ContactError("E_CONTACT_EXISTS", "contact %r already exists; use --force to replace it" % c.id)
        stored[c.id] = c
        io_utf8.atomic_write_json(path, {"contacts": [asdict(stored[k]) for k in sorted(stored)]})
