import unittest

from tests.helpers import ROOT  # noqa: F401  (puts the engine on sys.path)

from caravan import textfold, translit


class TranslitTests(unittest.TestCase):
    def test_variants_cyrillic(self):
        got = [textfold.fold(v) for v in translit.variants("Хаёлий")]
        self.assertIn("khayoliy", got)
        self.assertIn("xayoliy", got)

    def test_one_variant_without_cyrillic(self):
        self.assertEqual(translit.variants("Plain Name"), ["Plain Name"])

    def test_russian_digraphs(self):
        got = [textfold.fold(v) for v in translit.variants("Жуков Цой")]
        self.assertIn("zhukov tsoy", got)
        self.assertIn("jukov soy", got)

    def test_uzbek_kazakh_letters(self):
        got = [textfold.fold(v) for v in translit.variants("Қўрғон Ңұр")]
        joined = " | ".join(got)
        self.assertIn("qorgon", joined)

    def test_uzbek_ha_is_mapped(self):
        for text in ("Ҳамидов Тошкент", "ҲАМИДОВ"):
            got = [textfold.fold(v) for v in translit.variants(text)]
            self.assertEqual(len(got), 2)
            for g in got:
                self.assertFalse(any("\u0400" <= c <= "\u04ff" for c in g), g)
        got = [textfold.fold(v) for v in translit.variants("Ҳамидов Тошкент")]
        self.assertIn("khamidov toshkent", got)
        self.assertIn("hamidov toshkent", got)

    def test_mixed_script_keeps_latin(self):
        got = [textfold.fold(v) for v in translit.variants("Ali Хан")]
        self.assertTrue(all(g.startswith("ali ") for g in got))


if __name__ == "__main__":
    unittest.main()
