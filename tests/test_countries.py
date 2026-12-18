"""countries.code_of: a country as the user writes it, read to its two-letter code (final wave B N3; fix wave 2)."""
import unittest

import tests.helpers  # noqa: F401  (puts the engine on the path)

from caravan import countries


class CodeOf(unittest.TestCase):
    def test_codes_names_and_aliases(self):
        for text, want in (("TR", "TR"), (" tr ", "TR"), ("Turkey", "TR"), ("Türkiye", "TR"), ("TÜRKİYE", "TR"),
                           ("TUR", "TR"), ("Oʻzbekiston", "UZ"), ("Deutschland", "DE"), ("usa", "US")):
            with self.subTest(text):
                self.assertEqual(countries.code_of(text), want)

    def test_unreadable_and_ambiguous_names_give_none(self):
        """m7: a bare "Korea" or "Congo" names two countries, so it reads as none and keeps the warning."""
        for text in ("Atlantis", "MC", "", "  ", None, 5, "Korea", "Congo"):
            with self.subTest(text):
                self.assertIsNone(countries.code_of(text))


if __name__ == "__main__":
    unittest.main()
