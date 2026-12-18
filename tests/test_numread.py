from tests.helpers import PLUGIN_SCRIPTS, temp_dir  # noqa: F401
import unittest
from decimal import Decimal as D

from caravan.numread import AmbiguousColumn, detect_format, read_number_column


class NumReadTest(unittest.TestCase):
    def test_tr_column(self):
        self.assertEqual(read_number_column(["1.234,56", "12,5", "3.000"]), [D("1234.56"), D("12.5"), D("3000")])

    def test_us_column(self):
        self.assertEqual(read_number_column(["1,234.56", "3,000"]), [D("1234.56"), D("3000")])

    def test_trap_1000x(self):  # a lone "1.234" in a TR column is one thousand, not one point two
        self.assertEqual(read_number_column(["1.234", "7,25"])[0], D("1234"))

    def test_trap_1000x_us(self):
        self.assertEqual(read_number_column(["1,234", "7.25"])[0], D("1234"))

    def test_grouping_only(self):
        self.assertEqual(read_number_column(["1.234.567"]), [D("1234567")])
        self.assertEqual(read_number_column(["1,234,567"]), [D("1234567")])

    def test_ambiguous(self):
        with self.assertRaises(AmbiguousColumn) as cm:
            read_number_column(["3.000", "4.500"])
        self.assertEqual(cm.exception.examples, ["3.000", "4.500"])
        with self.assertRaises(AmbiguousColumn) as cm:
            read_number_column(["1.234,56", "1,234.56"])
        self.assertEqual(cm.exception.examples, ["1.234,56", "1,234.56"])
        self.assertIsInstance(cm.exception, ValueError)

    def test_lone_three_digit_is_ambiguous(self):
        with self.assertRaises(AmbiguousColumn):
            read_number_column(["1.234"])

    def test_numeric_cells_and_blanks(self):
        self.assertEqual(read_number_column([12.5, None, ""]), [D("12.5"), None, None])
        self.assertEqual(read_number_column([3, "  "]), [D("3"), None])

    def test_numeric_cells_do_not_vote(self):
        self.assertEqual(read_number_column([1.5, "3.000", "7,25"]), [D("1.5"), D("3000"), D("7.25")])

    def test_plain(self):
        self.assertEqual(detect_format(["12", "3456"]), "plain")
        self.assertEqual(read_number_column(["12", "3456"]), [D("12"), D("3456")])

    def test_detect_format(self):
        self.assertEqual(detect_format(["1.234,56"]), "dot_comma")
        self.assertEqual(detect_format(["1,234.56"]), "comma_dot")
        self.assertEqual(detect_format(["12,5"]), "dot_comma")
        self.assertEqual(detect_format(["12.5"]), "comma_dot")
        self.assertEqual(detect_format(["1.2345"]), "comma_dot")

    def test_leading_zero_is_decimal(self):
        self.assertEqual(read_number_column(["0.125"]), [D("0.125")])
        self.assertEqual(read_number_column(["0,125"]), [D("0.125")])

    def test_minus_and_spaces(self):
        self.assertEqual(read_number_column([" -1.234,50 ", "-7,5"]), [D("-1234.50"), D("-7.5")])

    def test_space_group_separators(self):
        for sep in (" ", "\u00a0", "\u202f", "\u2009"):
            self.assertEqual(read_number_column(["27%s840,00" % sep]), [D("27840.00")])
        self.assertEqual(read_number_column(["27 840", "1 000 000"]), [D("27840"), D("1000000")])

    def test_not_a_number_names_cell(self):
        with self.assertRaises(ValueError) as cm:
            read_number_column(["1,5", "n/a"])
        self.assertIn("n/a", str(cm.exception))
        self.assertNotIsInstance(cm.exception, AmbiguousColumn)

    def test_space_inside_number_is_ambiguous(self):
        for bad in (["1 2", "3"], ["12 34"], ["1 2345,6"], ["1 23"]):
            with self.assertRaises(AmbiguousColumn, msg=bad):
                read_number_column(bad)

    def test_space_grouping_with_decimals_still_reads(self):
        self.assertEqual(read_number_column(["1 234,56", "-2 000,5"]), [D("1234.56"), D("-2000.5")])

    def test_malformed_grouping(self):
        for bad in ("1.23.456", "12,34,56.8", "1.234,56,7", "--5", "1,,5", "."):
            with self.assertRaises(ValueError, msg=bad):
                read_number_column([bad])


    def test_other_formats(self):
        self.assertEqual(detect_format(["1 234,56"]), "space_comma")
        self.assertEqual(detect_format(["1'234.56"]), "apostrophe_dot")
        self.assertEqual(detect_format(["1,23,456.78"]), "indian")
        self.assertEqual(read_number_column(["1,23,456.78", "5.5"]), [D("123456.78"), D("5.5")])
        self.assertEqual(read_number_column(["1'234.56", "2'000"]), [D("1234.56"), D("2000")])
        self.assertEqual(read_number_column(["1,234.56"]), [D("1234.56")])

    def test_prefer_settles_only_the_lone_ambiguous_column(self):
        with self.assertRaises(AmbiguousColumn):
            read_number_column(["1.234"])
        self.assertEqual(read_number_column(["1.234"], prefer="dot_comma"), [D("1234")])
        self.assertEqual(read_number_column(["1.234"], prefer="comma_dot"), [D("1.234")])
        for prefer in ("dot_comma", "comma_dot", "indian"):
            with self.assertRaises(AmbiguousColumn):
                read_number_column(["1.234,56", "1,234.56"], prefer=prefer)
        self.assertEqual(read_number_column(["12,5", "1.234"], prefer="comma_dot"), [D("12.5"), D("1234")])

    def test_unknown_prefer_is_refused(self):
        with self.assertRaises(ValueError):
            read_number_column(["1.5"], prefer="xx")


if __name__ == "__main__":
    unittest.main()
