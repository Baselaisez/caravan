import unittest
from unittest import mock

from tests.helpers import PLUGIN_SCRIPTS  # noqa: F401
from caravan import money
from caravan.words import amount_in_words, WordsUnavailable

CASES = [
    (2784000, "USD", "en", "Twenty-seven thousand eight hundred forty US dollars and 00 cents"),
    (2784000, "USD", "tr", "Yalnız yirmi yedi bin sekiz yüz kırk ABD doları 00 sent"),
    (2784000, "USD", "ru", "Двадцать семь тысяч восемьсот сорок долларов США 00 центов"),
    (100, "USD", "en", "One US dollar and 00 cents"),
    (100105, "EUR", "en", "One thousand one euros and 05 cents"),
    (50, "USD", "en", "Zero US dollars and 50 cents"),
    (100000, "TRY", "tr", "Yalnız bin Türk lirası 00 kuruş"),
    (1100, "TRY", "tr", "Yalnız on bir Türk lirası 00 kuruş"),
    (2100, "RUB", "ru", "Двадцать один рубль 00 копеек"),
    (201, "RUB", "ru", "Два рубля 01 копейка"),
    (2200, "TRY", "ru", "Двадцать две турецкие лиры 00 курушей"),
    (100000, "TRY", "ru", "Одна тысяча турецких лир 00 курушей"),
    (1112, "RUB", "ru", "Одиннадцать рублей 12 копеек"),
    (100000000, "UZS", "ru", "Один миллион узбекских сумов 00 тийинов"),
    # decisions beyond the brief
    (101, "USD", "en", "One US dollar and 01 cent"),
    (100101, "USD", "en", "One thousand one US dollars and 01 cent"),
    (100000000, "USD", "tr", "Yalnız bir milyon ABD doları 00 sent"),
    (10000, "USD", "tr", "Yalnız yüz ABD doları 00 sent"),
    (50, "USD", "tr", "Yalnız sıfır ABD doları 50 sent"),
    (50, "RUB", "ru", "Ноль рублей 50 копеек"),
    (200000, "RUB", "ru", "Две тысячи рублей 00 копеек"),
    (100000000000, "RUB", "ru", "Один миллиард рублей 00 копеек"),
    (2112000, "RUB", "ru", "Двадцать одна тысяча сто двадцать рублей 00 копеек"),
    (100, "GBP", "en", "One British pound and 00 pence"),
    (101, "GBP", "en", "One British pound and 01 penny"),
    (99999999999999, "USD", "en",
     "Nine hundred ninety-nine billion nine hundred ninety-nine million "
     "nine hundred ninety-nine thousand nine hundred ninety-nine US dollars and 99 cents"),
]


class AmountInWords(unittest.TestCase):
    def test_cases(self):
        for minor, cur, lang, want in CASES:
            with self.subTest(cur=cur, lang=lang, minor=minor):
                self.assertEqual(amount_in_words(minor, cur, lang), want)

    def test_unavailable_is_an_error_not_a_guess(self):
        with self.assertRaises(WordsUnavailable):
            amount_in_words(1000, "KWD", "en")

    def test_no_words_for_currency_in_language(self):
        with self.assertRaises(WordsUnavailable):
            amount_in_words(1000, "GBP", "tr")
        with self.assertRaises(WordsUnavailable):
            amount_in_words(1000, "KZT", "ru")

    def test_unknown_lang(self):
        with self.assertRaises(WordsUnavailable):
            amount_in_words(1000, "USD", "de")

    def test_unknown_currency(self):
        with self.assertRaises(money.UnknownCurrency):
            amount_in_words(1000, "XXX", "en")

    def test_words_unavailable_is_value_error(self):
        self.assertTrue(issubclass(WordsUnavailable, ValueError))

    def test_negative(self):
        with self.assertRaises(ValueError):
            amount_in_words(-1, "USD", "en")

    def test_too_large(self):
        with self.assertRaises(ValueError):
            amount_in_words(10 ** 14, "USD", "en")

    def test_exponent_not_two_is_unavailable(self):
        fake = {"exponent": 0, "words": {"en": {"major": ["x", "xs"], "minor": ["y", "ys"]}}}
        with mock.patch.dict(money._currencies(), {"XTS": fake}):
            with self.assertRaises(WordsUnavailable):
                amount_in_words(100, "XTS", "en")


if __name__ == "__main__":
    unittest.main()
