import unittest
from decimal import Decimal as D

from tests.helpers import PLUGIN_SCRIPTS  # noqa: F401
from caravan.money import (UnknownCurrency, allocate, exponent, format_minor,
                          format_number, line_minor, to_minor)


class MoneyTests(unittest.TestCase):
    def test_demo_lines(self):
        self.assertEqual([line_minor(D(q), D(p), "USD") for q, p in [(1200, "11.90"), (800, "8.70"), (600, "9.05")]],
                         [1428000, 696000, 543000])

    def test_four_decimal_unit_price_rounds_half_up(self):
        self.assertEqual(line_minor(D(333), D("0.1255"), "USD"), 4179)

    def test_allocate_freight_by_gross_weight(self):
        self.assertEqual(allocate(105000, [D(2040), D(768), D(880)]), [58080, 21866, 25054])

    def test_allocate_ties_lower_index_first(self):
        self.assertEqual(allocate(100, [D(1)] * 3), [34, 33, 33])
        self.assertEqual(allocate(1000, [D(3)] * 3), [334, 333, 333])

    def test_allocate_rejects_zero_weights(self):
        with self.assertRaises(ValueError):
            allocate(100, [D(0), D(0)])

    def test_allocate_rejects_negative_weights(self):
        with self.assertRaises(ValueError):
            allocate(100, [D(1), D(-1)])

    def test_to_minor_rejects_extra_decimals(self):
        with self.assertRaises(ValueError):
            to_minor("1050.005", "USD")
        self.assertEqual(to_minor("1050", "USD"), 105000)

    def test_format(self):
        self.assertEqual(format_minor(2784000, "USD", "en"), "27,840.00")
        self.assertEqual(format_minor(2784000, "USD", "tr"), "27.840,00")
        self.assertEqual(format_minor(2784000, "USD", "ru"), "27\u00a0840,00")
        self.assertEqual(format_number(D("3480"), 2, "en"), "3,480.00")
        self.assertEqual(format_number(D("210"), 0, "tr"), "210")

    def test_unknown_lang(self):
        with self.assertRaises(ValueError):
            format_number(D(1), 2, "de")

    def test_other_exponents(self):
        self.assertEqual(format_minor(1234567, "KWD", "tr"), "1.234,567")
        self.assertEqual(format_minor(150000, "JPY", "en"), "150,000")
        with self.assertRaises(UnknownCurrency):
            exponent("XYZ")


if __name__ == "__main__":
    unittest.main()
