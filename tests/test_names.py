import unittest
from decimal import Decimal

from tests.helpers import ROOT  # noqa: F401  (puts the engine on sys.path)

from caravan import names


class NameKeyTests(unittest.TestCase):
    def test_cyrillic_latin_match(self):
        self.assertEqual(names.match("Romashka Tekstil MChJ", "ООО «Ромашка Текстиль»"), Decimal("1.00"))

    def test_spaces_and_quotes(self):
        self.assertEqual(names.match('  Romashka   "Tekstil" ', "Romashka Tekstil"), Decimal("1.00"))

    def test_turkish_letters(self):
        self.assertEqual(names.match("Kurmaca Ev Tekstili A.Ş.", "KURMACA EV TEKSTİLİ ANONİM ŞİRKETİ"),
                         Decimal("1.00"))

    def test_one_word_needs_close_ratio(self):
        self.assertIsNone(names.match("Tekstil", "Romashka Tekstil"))

    def test_typo_ratio(self):
        r = names.match("Romashka Tekstil", "Romashka Tekstl")
        self.assertIsNotNone(r)
        self.assertGreaterEqual(r, Decimal("0.90"))
        self.assertEqual(r.as_tuple().exponent, -2)

    def test_no_match(self):
        self.assertIsNone(names.match("Romashka Tekstil", "Zeytin Makina Sanayi"))

    def test_all_query_tokens_among_candidate_tokens(self):
        self.assertEqual(names.match("Romashka Tekstil", "Tekstil Romashka Group Holding"), Decimal("1.00"))

    def test_one_token_equal_after_legal_form_dropped(self):
        self.assertEqual(names.match("Romashka LLC", "ROMASHKA"), Decimal("1.00"))

    def test_apostrophes_deleted_punctuation_to_space(self):
        self.assertEqual(names.key("O'zbek-Tekstil, A.Ş."), ["ozbek tekstil"])

    def test_key_has_one_item_per_variant(self):
        self.assertGreaterEqual(len(names.key("Цветок")), 2)
        self.assertEqual(len(names.key("Flower")), 1)

    def test_only_legal_forms_gives_no_key_and_no_match(self):
        self.assertEqual(names.key("LLC"), [])
        self.assertIsNone(names.match("LLC", "LLC"))

    def test_ratio_is_decimal_half_up(self):
        r = names.match("abcdefghij", "abcdefghix")  # 9 of 10 letters: ratio 0.90
        self.assertEqual(r, Decimal("0.90"))
        self.assertIsInstance(r, Decimal)


class DotAndWordTests(unittest.TestCase):
    ONE = Decimal("1.00")

    def test_glued_legal_forms_are_dropped(self):
        self.assertEqual(names.match("Kurmaca Ltd. Şti.", "Kurmaca Ltd.Şti."), self.ONE)
        self.assertEqual(names.match("Kurmaca Tekstil Ltd.Şti.", "Kurmaca Tekstil"), self.ONE)
        self.assertEqual(names.match("Kurmaca Co.Ltd", "Kurmaca Co., Ltd."), self.ONE)

    def test_dotted_abbreviations_stay_one_token(self):
        self.assertEqual(names.key("Kurmaca A.Ş."), ["kurmaca"])  # a.s. is "as", a legal form
        self.assertEqual(names.key("Romashka M.Ch.J."), ["romashka"])  # m.ch.j. is "mchj"
        self.assertEqual(names.key("Romashka J.S.C."), ["romashka"])
        self.assertEqual(names.key("X.Y. Savdo"), ["xy savdo"])
        self.assertEqual(names.key("Ltd.Şti."), [])

    def test_longer_query_matches_listed_two_word_name(self):
        # controller ruling beyond the brief: rule (b) works both ways for 2+ token candidates
        self.assertEqual(names.match("Romashka Tekstil Group", "Romashka Tekstil"), self.ONE)
        self.assertEqual(names.match("Romashka Tekstil Trading Export", "Romashka Tekstil"), self.ONE)

    def test_one_token_listed_name_does_not_match_longer_query(self):
        self.assertIsNone(names.match("Romashka Tekstil", "Tekstil"))
        self.assertIsNone(names.match("Romashka Tekstil Group", "Tekstil"))


class FolderTests(unittest.TestCase):
    HEX = r"[0-9a-f]{8}"

    def test_folder_name_safe(self):
        import re
        self.assertRegex(names.folder("CON"), r"^con-" + self.HEX + "$")
        self.assertRegex(names.folder("com1"), r"^com1-" + self.HEX + "$")
        self.assertLessEqual(len(names.folder("a" * 200)), 60)
        self.assertLessEqual(len(names.folder("ab " * 100)), 60)
        self.assertRegex(names.folder("Romashka Tekstil MChJ"), r"^romashka-tekstil-" + self.HEX + "$")
        self.assertRegex(names.folder("Ромашка / Текстиль"), r"^romashka-tekstil-" + self.HEX + "$")
        self.assertTrue(re.fullmatch("[a-z0-9-]+", names.folder("Ab Savdoé 中")))

    def test_same_name_same_folder_different_keys_different_folders(self):
        self.assertEqual(names.folder("A.B. Savdo"), names.folder("AB Savdo!"))  # the same key
        a, b = names.folder("Ab Savdo"), names.folder("Ab Savdoé")  # same slug, different keys
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("ab-savdo-") and b.startswith("ab-savdo-"))
        self.assertNotEqual(names.folder("!!!"), names.folder("???"))

    def test_symbols_only_gives_buyer(self):
        self.assertRegex(names.folder("!!!"), r"^buyer-" + self.HEX + "$")


if __name__ == "__main__":
    unittest.main()
