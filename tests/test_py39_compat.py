"""Caravan supports Python 3.9+. These scans catch calls that only exist from Python 3.10 on,
which the 3.9 CI jobs found in the first public run (2026-12-18)."""
import re
import unittest
from pathlib import Path

from tests.helpers import ROOT

# Path.write_text / read_text gained newline= in 3.10; traceback.format_exception(exc) with one argument is 3.10+.
PATTERNS = {
    "Path.write_text/read_text(newline=...) needs Python 3.10": re.compile(r"\.(write|read)_text\(.*\bnewline\s*="),
    "traceback.format_exception/format_exception_only/print_exception(exc) with one argument needs Python 3.10":
        re.compile(r"\b(format_exception|format_exception_only|print_exception)\(\s*[A-Za-z_][\w.]*\s*\)"),
}
FOLDERS = ("plugins", "tools", "tests")


def python_files():
    for folder in FOLDERS:
        yield from sorted((ROOT / folder).rglob("*.py"))


class Py39Compat(unittest.TestCase):
    def test_no_python_310_only_calls(self):
        hits = []
        me = Path(__file__).resolve()
        for path in python_files():
            if path.resolve() == me:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for why, pattern in PATTERNS.items():
                    if pattern.search(line):
                        hits.append("%s:%d: %s" % (path.relative_to(ROOT).as_posix(), n, why))
        self.assertEqual(hits, [])

    def test_the_scan_finds_files_and_catches_a_planted_call(self):
        self.assertTrue(any(True for _ in python_files()))
        planted = 'p.write_text("x", encoding="utf-8", newline="\\n")'
        self.assertTrue(any(p.search(planted) for p in PATTERNS.values()))
        self.assertTrue(any(p.search('p.write_text("\\n".join(x), newline="\\n")') for p in PATTERNS.values()))
        for call in ("traceback.format_exception(exc)", "traceback.format_exception_only(exc)",
                     "traceback.print_exception(exc)"):
            self.assertTrue(any(p.search(call) for p in PATTERNS.values()), call)
        self.assertFalse(any(p.search("traceback.format_exception(type(e), e, e.__traceback__)")
                             for p in PATTERNS.values()))


if __name__ == "__main__":
    unittest.main()
