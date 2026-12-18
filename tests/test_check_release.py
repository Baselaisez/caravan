"""Task 14: tools/check_release.py names every release problem and exits 1, or exits 0 on a clean tree."""
import subprocess
import sys
import unittest

from tests.helpers import ROOT, temp_dir
from tools.check_release import check

SCRIPT = ROOT / "tools" / "check_release.py"
WORDS = " ".join(["word"] * 45)


def make_tree(root):
    """A small clean repo tree: a plugin with its icon, a README with a real image, a 3.9-clean script."""
    plugin = root / "plugins" / "caravan"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / ".claude-plugin" / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (plugin / "README.md").write_text("# Caravan\n\n" + WORDS + "\n", encoding="utf-8")
    (plugin / "scripts").mkdir()
    (plugin / "scripts" / "ok.py").write_text("def f(x):\n    return x + 1\n", encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools" / "tool.py").write_text("import sys\nprint(sys.argv)\n", encoding="utf-8")
    (root / "docs" / "images").mkdir(parents=True)
    (root / "docs" / "images" / "here.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "README.md").write_text(
        "[Türkçe](README.tr.md)\n\n![Banner](docs/images/here.png)\n\n"
        '<img src="docs/images/here.png" alt="x">\n\n'
        "![licence](https://img.shields.io/badge/licence-MIT-blue)\n", encoding="utf-8")


def run_script(root):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)], capture_output=True, text=True,
                          encoding="utf-8")


class CheckReleaseTest(unittest.TestCase):
    def test_clean_tree_passes(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            self.assertEqual(check(tmp), [])
            r = run_script(tmp)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_cache_files_are_not_counted_as_binaries(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            cache = tmp / "plugins" / "caravan" / "scripts" / "__pycache__"
            cache.mkdir()
            (cache / "ok.cpython-313.pyc").write_bytes(b"\x00\x01\x02")
            self.assertEqual(check(tmp), [])

    def test_each_problem_is_named(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "plugins" / "caravan" / "scripts" / "stray.dat").write_bytes(b"abc\x00def")
            (tmp / "tools" / "new_syntax.py").write_text(
                "def f(x):\n    match x:\n        case 1:\n            return 1\n", encoding="utf-8")
            (tmp / "README.tr.md").write_text("![Örnek](docs/images/missing-sample.png)\n", encoding="utf-8")
            problems = check(tmp)
            text = "\n".join(problems)
            self.assertEqual(len(problems), 3, text)
            self.assertIn("stray.dat", text)
            self.assertIn("new_syntax.py", text)
            self.assertIn("missing-sample.png", text)
            r = run_script(tmp)
            self.assertEqual(r.returncode, 1)
            lines = r.stdout.strip().splitlines()
            for name in ("stray.dat", "new_syntax.py", "missing-sample.png"):
                self.assertEqual(len([ln for ln in lines if name in ln]), 1, r.stdout)

    def test_short_plugin_readme(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "plugins" / "caravan" / "README.md").write_text("# Caravan\n\nToo short.\n", encoding="utf-8")
            problems = check(tmp)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("README.md", problems[0])
            self.assertIn("words", problems[0])

    def test_missing_plugin_readme(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "plugins" / "caravan" / "README.md").unlink()
            self.assertEqual(len(check(tmp)), 1)

    def test_too_many_files(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            many = tmp / "plugins" / "caravan" / "many"
            many.mkdir()
            for i in range(509):  # 3 files already: 512 in all, the limit
                (many / ("f%03d.txt" % i)).write_text("x", encoding="utf-8")
            self.assertEqual(check(tmp), [])
            (many / "one-more.txt").write_text("x", encoding="utf-8")
            problems = check(tmp)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("513", problems[0])

    def test_nested_readme_image_is_resolved_from_its_folder(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "docs" / "images" / "README.md").write_text("![ok](here.png) ![bad](gone.svg)\n",
                                                               encoding="utf-8")
            problems = check(tmp)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("gone.svg", problems[0])

    def test_data_src_is_not_an_image(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "README.md").write_text('<img data-src="gone-lazy.png" src="docs/images/here.png">\n'
                                           '<div data-src="also-gone.png"></div>\n', encoding="utf-8")
            self.assertEqual(check(tmp), [])

    def test_image_titles_in_single_quotes_and_parentheses(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "README.md").write_text("![a](docs/images/here.png 'Title')\n"
                                           "![b](docs/images/here.png (Title))\n"
                                           "![c](docs/images/missing-quoted.png 'Title')\n"
                                           "![d](docs/images/missing-paren.png (Title))\n", encoding="utf-8")
            problems = check(tmp)
            text = "\n".join(problems)
            self.assertEqual(len(problems), 2, text)
            self.assertIn("missing-quoted.png", text)
            self.assertIn("missing-paren.png", text)

    def test_fenced_code_blocks_are_skipped(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "README.md").write_text("```\n![x](docs/images/in-backticks.png)\n```\n"
                                           "~~~md\n<img src=\"in-tildes.png\">\n~~~\n"
                                           "![y](docs/images/outside.png)\n", encoding="utf-8")
            problems = check(tmp)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("outside.png", problems[0])

    def test_unreadable_file_is_a_named_problem(self):
        with temp_dir() as tmp:
            make_tree(tmp)
            (tmp / "tools" / "latin1.py").write_bytes(b"# caf\xe9\nx = 1\n")
            (tmp / "README.tr.md").write_bytes(b"![x](docs/images/here.png) \xff\xfe\n")
            problems = check(tmp)
            text = "\n".join(problems)
            self.assertEqual(len(problems), 2, text)
            self.assertIn("latin1.py", text)
            self.assertIn("README.tr.md", text)
            self.assertIn("UTF-8", text)
            r = run_script(tmp)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_the_repo_itself_passes(self):
        self.assertEqual(check(ROOT), [])


class CiWorkflowTest(unittest.TestCase):
    """The CI matrix the owner settled on 2026-12-12; it stays unproven until the first real run."""

    def test_actions_and_runners(self):
        text = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        self.assertIn("uses: actions/checkout@v7", text)
        self.assertIn("uses: actions/setup-python@v7", text)
        self.assertIn("os: [windows-latest, ubuntu-24.04]", text)  # ubuntu-latest (26.04) has no Python 3.9
        self.assertNotIn("ubuntu-latest", text.split("os:", 1)[1].splitlines()[0])
        self.assertIn('python-version: ["3.9", "3.12"]', text)


if __name__ == "__main__":
    unittest.main()
