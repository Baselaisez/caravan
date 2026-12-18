"""What Anthropic's plugin directory refused in the first validation (2026-12-18), for a submitter that is not a
Verified organization: a CSV file among the examples, and eval graders whose frontmatter has keys outside its
allowed list (`input_match`). The evals now live at the repo root, outside the plugin folder."""
import unittest

from tests.helpers import ROOT

PLUGIN = ROOT / "plugins" / "caravan"


class DirectoryReady(unittest.TestCase):
    def test_no_evals_inside_the_plugin(self):
        self.assertFalse((PLUGIN / "evals").exists())
        self.assertTrue((ROOT / "evals").is_dir())

    def test_examples_hold_no_csv(self):
        self.assertEqual(sorted(p.relative_to(PLUGIN).as_posix() for p in (PLUGIN / "examples").rglob("*.csv")), [])


if __name__ == "__main__":
    unittest.main()
