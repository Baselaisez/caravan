"""Read a column of numbers written as text, by measuring the whole column.

``1.234,56`` (dot groups, comma decimal) and ``1,234.56`` (the reverse) cannot
be told apart cell by cell: a lone ``1.234`` is one thousand in the first
format and one point two three four in the second. A wrong guess is a 1000x
error on a document. So the format is decided once for the whole column from
the evidence in all its cells, and a column without enough evidence raises
``AmbiguousColumn`` instead of guessing, unless the caller passes a ``prefer``
format (an origin pack's ``number_format``) to settle only that lone case.
"""
import re
from decimal import Decimal

_SPACES = " \u00a0\u2009\u202f"  # plain, non-breaking, thin, narrow no-break: group separators
_BODY = re.compile(r"^[0-9.,]+$")
_APOS = "'\u2019"  # apostrophe group separator (Swiss style)
_APOS_NUM = re.compile(r"^[0-9]{1,3}(?:[" + _APOS + r"][0-9]{3})+(?:\.[0-9]+)?$")

FORMATS = ("comma_dot", "dot_comma", "space_comma", "apostrophe_dot", "indian")
_COMMA_FAMILY = ("dot_comma", "space_comma")  # decimal comma
_DOT_FAMILY = ("comma_dot", "apostrophe_dot", "indian")  # decimal point


class AmbiguousColumn(ValueError):
    """The column does not say which separator is the decimal one."""

    def __init__(self, message, examples):
        ValueError.__init__(self, message)
        self.examples = list(examples)


def _check_space_groups(text, s):
    """A space inside the digits is only a thousands separator when the groups are 1-3 digits then 3 each;
    anything else (``1 2``) could be two numbers or one, so it is ambiguous, never silently joined."""
    parts = re.split("[" + _SPACES + "]+", s)
    last_int = re.split(r"[.,]", parts[-1])[0]
    ok = (parts[0].isdigit() and 1 <= len(parts[0]) <= 3
          and all(p.isdigit() and len(p) == 3 for p in parts[1:-1])
          and last_int.isdigit() and len(last_int) == 3)
    if not ok:
        raise AmbiguousColumn("a space inside the number %r: thousands separator or two values?" % (text,),
                              [text])


def _clean(text):
    """Strip spaces, keep an optional leading minus. Returns (sign, body, kind); kind is
    ``"space"`` or ``"apos"`` when that group separator was used, else ``""``."""
    s = text.strip()
    sign = ""
    if s[:1] in "-+":
        sign = "-" if s[0] == "-" else ""
        s = s[1:].lstrip(_SPACES)
    kind = ""
    if any(ch in s for ch in _SPACES):
        _check_space_groups(text, s)
        kind = "space"
        for ch in _SPACES:
            s = s.replace(ch, "")
    if any(ch in s for ch in _APOS):
        if kind or not _APOS_NUM.match(s):
            raise ValueError("not a number: %r" % (text,))
        kind = "apos"
        for ch in _APOS:
            s = s.replace(ch, "")
    elif not s or not _BODY.match(s) or not s[0].isdigit() or not s[-1].isdigit():
        raise ValueError("not a number: %r" % (text,))
    return sign, s, kind


def _grouped(groups):
    """True if groups (digit strings split on a separator) is a valid thousands grouping."""
    return bool(groups) and 1 <= len(groups[0]) <= 3 and groups[0] != "0" and all(len(g) == 3 for g in groups[1:])


def _grouped_indian(groups):
    """Indian grouping: last group 3 digits, the ones before it 2 digits, the first 1-2."""
    return (len(groups) >= 3 and groups[0] != "0" and 1 <= len(groups[0]) <= 2
            and all(len(g) == 2 for g in groups[1:-1]) and len(groups[-1]) == 3)


def _group_hint(groups):
    """A comma-grouped integer part: None when western (also fits indian), ``"indian"`` when
    only the Indian grouping fits. Raises ValueError when neither fits."""
    if _grouped(groups):
        return None
    if _grouped_indian(groups):
        return "indian"
    raise ValueError("bad grouping")


def _evidence(text):
    """One value's evidence: ``(family, hint)``. family is ``"comma"`` (decimal comma), ``"dot"``
    (decimal point), ``"ambiguous"`` or ``"plain"`` (no separators); hint names a format that only
    this value's marks fit (or None). Raises ValueError if malformed."""
    _, s, kind = _clean(text)
    if kind == "apos":
        return "dot", "apostrophe_dot"
    fam, hint = _evidence_body(text, s)
    if kind == "space" and fam == "comma":
        hint = "space_comma"
    return fam, hint


def _evidence_body(text, s):
    dots, commas = s.count("."), s.count(",")
    if not dots and not commas:
        return "plain", None
    try:
        if dots and commas:
            dec = "." if s.rindex(".") > s.rindex(",") else ","
            grp = "," if dec == "." else "."
            head, _, tail = s.rpartition(dec)
            if dec in head or not tail:
                raise ValueError("bad")
            if dec == ".":
                return "dot", _group_hint(head.split(grp))
            if not _grouped(head.split(grp)):
                raise ValueError("bad")
            return "comma", "dot_comma"
        sep = "." if dots else ","
        parts = s.split(sep)
        if "" in parts:
            raise ValueError("bad")
        if len(parts) > 2:  # repeated separator: grouping, so the other character is the decimal one
            if sep == ".":
                if not _grouped(parts):
                    raise ValueError("bad")
                return "comma", "dot_comma"
            return "dot", _group_hint(parts)
    except ValueError:
        raise ValueError("not a number: %r" % (text,))
    head, tail = parts
    if len(tail) == 3 and head != "0" and len(head) <= 3:
        return "ambiguous", None
    return ("dot" if sep == "." else "comma"), None


def detect_format(texts, prefer=None):
    """Decide the number format of a whole column of text cells: one of ``FORMATS`` or ``"plain"``.

    Rules per value: both separators present, the rightmost is the decimal one;
    one separator repeated is grouping (evidence for the other character as
    decimal); one separator followed by exactly 3 digits is no evidence (a
    leading ``0`` before it, as in ``0,125``, is decimal evidence since grouping
    never starts with 0); one separator followed by 1-2 or 4+ digits is the
    decimal one. Spaces (plain, non-breaking, thin) group thousands in
    ``space_comma``; ``'`` groups in ``apostrophe_dot``; ``1,23,456.78`` is ``indian``.
    Whole column: one-sided evidence wins; conflicting evidence raises
    ``AmbiguousColumn`` whatever ``prefer`` says. With no evidence but ambiguous
    values (a lone ``1.234``) the column is ambiguous unless ``prefer`` is a
    format name, which then settles it. ``prefer`` also picks within a family when
    the evidence fixes only the decimal character. All-integer text is
    ``"plain"``. Text that is not a number raises ``ValueError`` naming it.
    """
    if prefer is not None and prefer not in FORMATS:
        raise ValueError("unknown number format %r (use one of %s)" % (prefer, ", ".join(FORMATS)))
    fams = {"comma": [], "dot": []}
    hints = {}
    ambiguous = []
    for t in texts:
        fam, hint = _evidence(t)
        if fam in fams:
            fams[fam].append(t)
            if hint:
                hints.setdefault(hint, t)
        elif fam == "ambiguous":
            ambiguous.append(t)
    if fams["comma"] and fams["dot"]:
        raise AmbiguousColumn("column mixes number formats", [fams["comma"][0], fams["dot"][0]])
    for fam, members, default in (("comma", _COMMA_FAMILY, "dot_comma"), ("dot", _DOT_FAMILY, "comma_dot")):
        if not fams[fam]:
            continue
        found = [h for h in hints if h in members]
        if len(found) > 1:
            raise AmbiguousColumn("column mixes number formats", [hints[h] for h in found])
        if found:
            return found[0]
        return prefer if prefer in members else default
    if ambiguous:
        if prefer:
            return prefer
        raise AmbiguousColumn("cannot tell thousands from decimals (e.g. %r)" % (ambiguous[0],),
                              ambiguous[:5])
    return "plain"


def _parse(text, fmt):
    sign, s, _ = _clean(text)
    if fmt in _COMMA_FAMILY:
        s = s.replace(".", "").replace(",", ".")
    elif fmt != "plain":
        s = s.replace(",", "")
    return Decimal(sign + s)


def read_number_column(cells, prefer=None):
    """Read one column. Numbers are taken as they are (floats via ``repr``), empty
    cells (``None``, ``""``, spaces only) become ``None``, text cells are read with
    the format measured over all text cells of the column (``prefer`` settles only
    a column that has no evidence either way)."""
    texts = [c for c in cells if isinstance(c, str) and c.strip()]
    fmt = detect_format(texts, prefer) if texts else "plain"
    out = []
    for c in cells:
        if c is None:
            out.append(None)
        elif isinstance(c, str):
            out.append(_parse(c, fmt) if c.strip() else None)
        elif isinstance(c, bool):
            raise ValueError("not a number: %r" % (c,))
        elif isinstance(c, float):
            out.append(Decimal(repr(c)))
        else:
            out.append(Decimal(c))
    return out
