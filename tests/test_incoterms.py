import unittest

from tests.helpers import PLUGIN_SCRIPTS  # noqa: F401
from caravan.incoterms import is_rule, includes, mode_warnings

ALL_RULES = ["EXW", "FCA", "FAS", "FOB", "CFR", "CPT", "CIF", "CIP", "DAP", "DPU", "DDP"]
SEA_ONLY = {"FAS", "FOB", "CFR", "CIF"}
EXPECTED_SELLER_PAYS = {
    "EXW": set(),
    "FCA": {"export_clearance"},
    "FAS": {"export_clearance"},
    "FOB": {"export_clearance"},
    "CFR": {"export_clearance", "main_carriage"},
    "CPT": {"export_clearance", "main_carriage"},
    "CIF": {"export_clearance", "main_carriage", "insurance"},
    "CIP": {"export_clearance", "main_carriage", "insurance"},
    "DAP": {"export_clearance", "main_carriage"},
    "DPU": {"export_clearance", "main_carriage", "unloading_at_destination"},
    "DDP": {"export_clearance", "main_carriage", "import_clearance"},
}
COMPONENTS = ["export_clearance", "main_carriage", "insurance",
              "unloading_at_destination", "import_clearance"]


class IncotermsTests(unittest.TestCase):
    def test_exw_excludes_freight_and_insurance(self):
        self.assertFalse(includes("EXW", "main_carriage"))
        self.assertFalse(includes("EXW", "insurance"))

    def test_cip_includes_insurance_cpt_does_not(self):
        self.assertTrue(includes("CIP", "insurance"))
        self.assertFalse(includes("CPT", "insurance"))
        self.assertTrue(includes("CPT", "main_carriage"))

    def test_unloading_is_seller_cost_only_under_dpu(self):
        self.assertTrue(includes("DPU", "unloading_at_destination"))
        self.assertFalse(includes("DDP", "unloading_at_destination"))

    def test_cif_tashkent_warns(self):
        self.assertEqual(mode_warnings("CIF", "road", True), ["W_SEA_RULE_INLAND"])
        self.assertEqual(mode_warnings("CIP", "road", True), [])
        self.assertEqual(mode_warnings("FOB", "sea", False), [])

    def test_unknown_rule(self):
        self.assertFalse(is_rule("CNF"))

    def test_lowercase_rule_is_not_a_rule(self):
        self.assertFalse(is_rule("cif"))
        self.assertTrue(is_rule("CIF"))

    def test_whole_table_matches_brief(self):
        from caravan.incoterms import _table
        table = _table()
        self.assertEqual(sorted(table), sorted(ALL_RULES))
        for rule in ALL_RULES:
            with self.subTest(rule=rule):
                self.assertEqual({c for c in COMPONENTS if includes(rule, c)},
                                 EXPECTED_SELLER_PAYS[rule])
                self.assertEqual(table[rule]["sea_only"], rule in SEA_ONLY)

    def test_unknown_rule_raises(self):
        with self.assertRaises(ValueError):
            includes("CNF", "insurance")
        with self.assertRaises(ValueError):
            mode_warnings("CNF", "sea", False)

    def test_unknown_component_raises(self):
        with self.assertRaises(ValueError):
            includes("CIF", "freight")

    def test_unknown_mode_raises(self):
        with self.assertRaises(ValueError):
            mode_warnings("CIF", "canal", False)

    def test_multimodal_is_valid_and_warns_for_sea_rule(self):
        self.assertEqual(mode_warnings("CIF", "multimodal", False), ["W_SEA_RULE_INLAND"])
        self.assertEqual(mode_warnings("DAP", "multimodal", False), [])


if __name__ == "__main__":
    unittest.main()
