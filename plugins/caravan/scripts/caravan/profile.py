"""The exporter's company profile (letterhead, banks, brand colour) and its checks."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

from .checks import _CONTROL
from .io_utf8 import atomic_write_json, read_json
from .issues import Issue

LANGS = ("en", "tr", "ru")
_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SWIFT = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")  # ISO 9362 shape: 8 or 11 characters


@dataclass
class BankAccount:
    """An IBAN, or (where banks use no IBAN) an account number with a SWIFT/BIC, and an optional routing code
    with its own label, such as ABA, IFSC, MFO or Sort code."""
    bank: str
    branch: Optional[str]
    iban: Optional[str]
    swift: Optional[str]
    currency: str
    account_number: Optional[str] = None
    routing_code: Optional[str] = None
    routing_label: Optional[str] = None


@dataclass
class Profile:
    name: str
    address_lines: List[str]
    country: str
    tax_office: Optional[str]
    tax_id: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    website: Optional[str]
    banks: List[BankAccount]
    logo_path: Optional[str]
    brand_colour: str = "#2F3B45"
    default_langs: List[str] = field(default_factory=lambda: ["en"])
    proforma_prefix: str = "PI"
    quotation_prefix: str = "QT"
    rfq_prefix: str = "RFQ"
    freight_prefix: str = "FRQ"
    home_currency: Optional[str] = None  # the currency the exporter keeps books in; receivables exposure is shown in it


def iban_valid(iban: str) -> bool:
    s = "".join(iban.split()).upper()
    if not (15 <= len(s) <= 34) or not s.isascii() or not s.isalnum():
        return False
    if not (s[:2].isalpha() and s[2:4].isdigit()):
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(c, 36)) for c in moved)
    return int(digits) % 97 == 1


def swift_valid(swift: str) -> bool:
    return bool(_SWIFT.match(swift.strip().upper()))


def _given(text: Optional[str]) -> bool:
    return isinstance(text, str) and bool(text.strip())


def bank_issues(b: BankAccount) -> List[Issue]:
    """An IBAN is checked as before; without one, the account needs an account number and a SWIFT/BIC."""
    out: List[Issue] = []
    odd = [k for k in ("iban", "swift", "account_number", "routing_code", "routing_label")
           if getattr(b, k) is not None and not isinstance(getattr(b, k), str)]
    if odd:  # a number in company.json would otherwise be left off the documents without a word
        return [Issue("E_PROFILE_INVALID", "error", "Bank account at %s: %s must be text (in quotes), not a number "
                      "or other value." % (b.bank, ", ".join(odd)))]
    if _given(b.iban):
        if not iban_valid(b.iban):
            out.append(Issue("E_IBAN_CHECKSUM", "error", "IBAN %s fails the mod-97 check." % b.iban))
    elif not (_given(b.account_number) and _given(b.swift)):
        out.append(Issue("E_BANK_ACCOUNT", "error", "Bank account at %s needs an IBAN, or an account number with a "
                         "SWIFT/BIC code where the bank uses no IBAN." % (b.bank,)))
    if _given(b.swift) and not swift_valid(b.swift):  # with an IBAN too: a wrong SWIFT sends the payment astray
        out.append(Issue("E_SWIFT_FORMAT", "error", "SWIFT/BIC %r is not 8 or 11 letters and digits in the form "
                         "BBBBCCLL or BBBBCCLLXXX." % (b.swift,)))
    if _given(b.routing_code) != _given(b.routing_label):
        out.append(Issue("E_BANK_ROUTING", "error", "Bank account at %s: routing_code and routing_label go together "
                         "(for example \"ABA\" and the code)." % (b.bank,)))
    return out


def account_text(b: BankAccount, langs) -> str:
    """The bank line of a document: the fields the account has, in a fixed order; the account-number label in the
    document's languages."""
    from .labels import bilingual
    parts = [b.bank, b.branch, ("IBAN " + b.iban) if _given(b.iban) else None,
             ("%s %s" % (bilingual("account_number", langs), b.account_number)) if _given(b.account_number) else None,
             ("SWIFT " + b.swift.strip().upper()) if _given(b.swift) else None,
             ("%s %s" % (b.routing_label, b.routing_code)) if _given(b.routing_code) else None, b.currency]
    return " | ".join(x for x in parts if x)


def _luminance(colour: str) -> float:
    def lin(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_with_white(colour: str) -> float:
    return 1.05 / (_luminance(colour) + 0.05)


def _text_fields(p: Profile):
    """(field name, text) for every text the profile carries; banks and address lines included."""
    for name in ("name", "country", "tax_office", "tax_id", "phone", "email", "website", "logo_path",
                 "brand_colour", "proforma_prefix", "quotation_prefix",
                 "rfq_prefix", "freight_prefix", "home_currency"):
        yield name, getattr(p, name)
    for i, line in enumerate(p.address_lines):
        yield "address_lines[%d]" % i, line
    for i, b in enumerate(p.banks):
        for name in ("bank", "branch", "iban", "swift", "currency", "account_number", "routing_code",
                     "routing_label"):
            yield "banks[%d].%s" % (i, name), getattr(b, name)


def validate_profile(p: Profile) -> List[Issue]:
    out: List[Issue] = []
    for name, text in _text_fields(p):
        if isinstance(text, str) and _CONTROL.search(text):
            out.append(Issue("E_CONTROL_CHAR", "error", "Profile field %s contains a control character; remove it."
                             % name))
    if p.home_currency is not None:
        from .money import exponent, UnknownCurrency
        try:
            if not isinstance(p.home_currency, str):
                raise UnknownCurrency(p.home_currency)
            exponent(p.home_currency)
        except UnknownCurrency:
            out.append(Issue("E_PROFILE_INVALID", "error", "home_currency %r is not a known currency code (such as EUR); "
                             "leave it out if you keep no home currency." % (p.home_currency,)))
    if not p.banks:
        out.append(Issue("W_NO_BANK", "warning", "The profile has no bank account; documents will show no bank details."))
    if not p.name or not p.name.strip():
        out.append(Issue("E_NO_NAME", "error", "The company name is empty."))
    for b in p.banks:
        out.extend(bank_issues(b))
    if not _COLOUR.match(p.brand_colour or ""):
        out.append(Issue("E_COLOUR_FORMAT", "error",
                         "Brand colour %r is not in #RRGGBB form." % (p.brand_colour,)))
    else:
        ratio = contrast_with_white(p.brand_colour)
        if ratio < 4.5:
            out.append(Issue("W_COLOUR_CONTRAST", "warning",
                             "Brand colour %s has contrast %.2f with white; below 4.5 it is hard to read."
                             % (p.brand_colour, ratio)))
    names = ("proforma_prefix", "quotation_prefix", "rfq_prefix", "freight_prefix")
    for i, na in enumerate(names):
        for nb in names[i + 1:]:
            a, b = str(getattr(p, na)), str(getattr(p, nb))
            if a == b or a.startswith(b + "-") or b.startswith(a + "-"):  # numbers are "<prefix>-YYYY-NNNN"
                out.append(Issue("E_PROFILE_PREFIX", "error", "%s %r and %s %r would share a number series; give "
                                 "them prefixes that differ and neither starts with the other and a hyphen."
                                 % (na, a, nb, b)))
    if not p.default_langs:
        out.append(Issue("E_LANG", "error", "default_langs is empty; use one or two of en, tr, ru."))
    for lang in p.default_langs:
        if lang not in LANGS:
            out.append(Issue("E_LANG", "error", "Language %r is not one of en, tr, ru." % (lang,)))
    return out


def save_profile(data_dir: Path, p: Profile) -> None:
    atomic_write_json(Path(data_dir) / "company.json", asdict(p))


def load_profile(data_dir: Path) -> Profile:
    d = read_json(Path(data_dir) / "company.json")
    d["banks"] = [BankAccount(**dict({"iban": None, "swift": None}, **b)) for b in d.get("banks", [])]
    return Profile(**d)
