"""Clean-data scan: finds deny-listed terms and credential shapes in tracked files.

Usage: python tools/clean_scan.py [--staged]
Reads the deny-list path from env CARAVAN_DENYLIST (one term per line, # comments). When CARAVAN_DENYLIST is
unset or empty it falls back to KERVAN_DENYLIST, the name from before the rename to Caravan (2026-12-18).
Output: one `path:line: deny-term #<n>` per hit (n = 1-based position among the deny-list terms; the term
itself is never printed) or `path:line: credential-shape`.
Exit codes: 0 clean, 1 hits found, 3 deny-list unset, missing or without terms (fail closed).
"""
import os
import re
import subprocess
import sys

_FOLD_MAP = str.maketrans({
    "İ": "i", "I": "i", "ı": "i",
    "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
    "Ç": "c", "ç": "c", "Ö": "o", "ö": "o", "Ü": "u", "ü": "u",
})

CREDENTIAL_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{20,}"),
]


def fold(text):
    """Casefold with explicit Turkish mapping, independent of the system locale."""
    return text.translate(_FOLD_MAP).casefold()


def scan_text(text, deny_terms):
    folded = fold(text)
    return [t for t in deny_terms if t and fold(t) in folded]


def credential_hits(text):
    return [m.group(0) for p in CREDENTIAL_PATTERNS for m in p.finditer(text)]


def load_deny_terms(path):
    terms = []
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                terms.append(fold(line))
    return terms


def _git(*args):
    return subprocess.run(["git", "-c", "core.quotepath=off", *args],
                          capture_output=True, check=True).stdout


def denylist_env():
    """(name, path) of the deny-list variable: CARAVAN_DENYLIST, else the old name KERVAN_DENYLIST."""
    for name in ("CARAVAN_DENYLIST", "KERVAN_DENYLIST"):
        path = os.environ.get(name)
        if path:
            return name, path
    return "CARAVAN_DENYLIST", None


def main(argv):
    staged = "--staged" in argv
    name, path = denylist_env()
    if not path or not os.path.isfile(path):
        print("clean_scan: %s is unset or the file is missing" % name, file=sys.stderr)
        return 3
    terms = load_deny_terms(path)
    if not terms:
        print("clean_scan: the deny-list has no terms (empty or truncated); failing closed", file=sys.stderr)
        return 3
    top = _git("rev-parse", "--show-toplevel").decode("utf-8").strip()
    if staged:
        listing = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        listing = _git("ls-files", "-z", "--full-name")
    names = [n for n in listing.decode("utf-8").split("\0") if n]
    hits = 0
    for name in names:
        if staged:
            try:
                data = _git("show", ":" + name)
            except subprocess.CalledProcessError:
                continue
        else:
            full = os.path.join(top, name)
            if not os.path.isfile(full):
                continue
            with open(full, "rb") as fh:
                data = fh.read()
        if b"\0" in data:
            continue
        text = data.decode("utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            folded = fold(line)
            found = ["deny-term #%d" % n for n, t in enumerate(terms, 1) if t in folded]
            found += ["credential-shape" for _ in credential_hits(line)]
            for term in found:
                print("%s:%d: %s" % (name, lineno, term))
                hits += 1
    return 1 if hits else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main(sys.argv[1:]))
