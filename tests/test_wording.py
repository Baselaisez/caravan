"""Final review, Minor 8: the user-facing words match what the engine does."""
import re
import unittest
from datetime import datetime, timezone

from tests.helpers import ROOT, temp_dir

from caravan import cmd_buyer, names, report

PLUGIN = ROOT / "plugins" / "caravan"


def read(path):
    return path.read_text(encoding="utf-8")


class WordingTests(unittest.TestCase):
    def test_readmes_quote_the_eu_text_the_engine_shows(self):
        with temp_dir() as d:
            row = cmd_buyer._one_list("eu", d, datetime.now(timezone.utc), [names.Query("Zeytin Makina")])
        shown = row["status"]  # what buyer screen, and so the buyer report, says without a token
        self.assertTrue(shown.startswith("not checked"))
        for readme in ("README.md", "README.tr.md"):
            text = read(ROOT / readme)
            self.assertIn('"%s"' % shown, text, readme)
            self.assertNotIn('"EU list: not checked (no token)"', text, readme)

    def test_market_research_says_the_origin_is_sent(self):
        text = read(PLUGIN / "skills" / "market-research" / "SKILL.md")
        said = re.search(r"`market fetch` sends only (.+?)over https", text, re.S)
        self.assertIsNotNone(said)
        self.assertIn("origin country", " ".join(said.group(1).split()))

    def test_market_old_reason_has_no_repeated_phrase(self):
        for lang in report.LANGS:
            words = re.findall(r"\w+", report.texts(lang)["r_market_old"].casefold())
            grams = [tuple(words[i:i + 3]) for i in range(len(words) - 2)]
            self.assertEqual(len(grams), len(set(grams)), (lang, report.texts(lang)["r_market_old"]))


if __name__ == "__main__":
    unittest.main()
