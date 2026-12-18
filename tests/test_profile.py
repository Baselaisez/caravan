import unittest

from tests.helpers import bank, demo_profile, temp_dir
from caravan.profile import iban_valid, load_profile, save_profile, validate_profile


class ProfileTests(unittest.TestCase):
    def test_iban(self):
        self.assertTrue(iban_valid("TR24 0000 0000 0000 0000 0123 45"))
        self.assertFalse(iban_valid("TR24 0000 0000 0000 0000 0123 46"))

    def test_demo_profile_is_clean(self):
        self.assertEqual(validate_profile(demo_profile()), [])

    def test_validate_profile_codes(self):
        p = demo_profile(brand_colour="#EEEEEE", banks=[bank(iban="TR240000000000000000012346")])
        self.assertEqual(sorted(i.code for i in validate_profile(p)), ["E_IBAN_CHECKSUM", "W_COLOUR_CONTRAST"])

    def test_other_codes(self):
        p = demo_profile(name=" ", brand_colour="red", default_langs=["en", "de"])
        self.assertEqual(sorted(i.code for i in validate_profile(p)), ["E_COLOUR_FORMAT", "E_LANG", "E_NO_NAME"])

    def test_profile_control_char(self):
        self.assertIn("E_CONTROL_CHAR", [i.code for i in validate_profile(demo_profile(name="Kurmaca\x07 Ev"))])
        for p in (demo_profile(address_lines=["Cad.\x01 1"]), demo_profile(banks=[bank(bank="Orn\x07ek")]),
                  demo_profile(banks=[bank(branch="Sube\x00")]), demo_profile(email="a\x1f@example.invalid")):
            self.assertIn("E_CONTROL_CHAR", [i.code for i in validate_profile(p)])
        self.assertNotIn("E_CONTROL_CHAR", [i.code for i in validate_profile(demo_profile(name="Tab	ok"))])

    def test_profile_empty_langs(self):
        self.assertIn("E_LANG", [i.code for i in validate_profile(demo_profile(default_langs=[]))])

    def test_profile_no_bank_warns(self):
        issues = validate_profile(demo_profile(banks=[]))
        self.assertEqual([(i.code, i.severity) for i in issues], [("W_NO_BANK", "warning")])

    def test_profile_round_trip_turkish_text(self):
        with temp_dir() as d:
            save_profile(d, demo_profile(name="Kurmaca Ev Tekstili A.Ş."))
            p = load_profile(d)
            self.assertEqual(p.name, "Kurmaca Ev Tekstili A.Ş.")
            self.assertEqual(p.banks[0].iban, "TR24 0000 0000 0000 0000 0123 45")


US_ACCOUNT = dict(bank="Example Bank", iban=None, account_number="000123456789", swift="EXMPUS33",
                  routing_code="021000021", routing_label="ABA")  # fictional; the US has no IBAN


class NonIbanAccountTests(unittest.TestCase):
    def test_account_number_with_swift_is_valid(self):
        self.assertEqual(validate_profile(demo_profile(banks=[bank(**US_ACCOUNT)])), [])
        self.assertEqual(validate_profile(demo_profile(banks=[bank(iban=None, account_number="40702840000000000001",
                                                                   swift="EXMPUZ2TXXX")])), [])

    def test_neither_iban_nor_account_and_swift_is_refused(self):
        for over in (dict(iban=None), dict(iban=""), dict(iban=None, account_number="000123", swift=None),
                     dict(iban=None, account_number=" ", swift="EXMPUS33"), dict(iban=None, swift="EXMPUS33")):
            with self.subTest(over):
                codes = [i.code for i in validate_profile(demo_profile(banks=[bank(**over)]))]
                self.assertEqual(codes, ["E_BANK_ACCOUNT"])

    def test_swift_shape(self):
        for bad in ("EXMPUS3", "EXMPUS33X", "EXMP US33", "EXMPU533", "EXMPUS3$"):
            with self.subTest(bad):
                p = demo_profile(banks=[bank(**dict(US_ACCOUNT, swift=bad))])
                self.assertEqual([i.code for i in validate_profile(p)], ["E_SWIFT_FORMAT"])
        self.assertEqual(validate_profile(demo_profile(banks=[bank(**dict(US_ACCOUNT, swift="exmpus33"))])), [])

    def test_routing_code_needs_its_label(self):
        for over in (dict(routing_label=None), dict(routing_label=" "), dict(routing_code=None)):
            with self.subTest(over):
                p = demo_profile(banks=[bank(**dict(US_ACCOUNT, **over))])
                self.assertEqual([i.code for i in validate_profile(p)], ["E_BANK_ROUTING"])

    def test_control_char_in_new_fields(self):
        for over in (dict(account_number="0001\x07"), dict(routing_label="AB\x00A")):
            p = demo_profile(banks=[bank(**dict(US_ACCOUNT, **over))])
            self.assertIn("E_CONTROL_CHAR", [i.code for i in validate_profile(p)])

    def test_company_json_without_iban_key_loads(self):
        import json
        with temp_dir() as d:
            save_profile(d, demo_profile())
            raw = json.loads((d / "company.json").read_text(encoding="utf-8"))
            raw["banks"] = [{"bank": "Example Bank", "branch": None, "account_number": "000123456789",
                             "swift": "EXMPUS33", "routing_code": "021000021", "routing_label": "ABA",
                             "currency": "USD"}]
            (d / "company.json").write_text(json.dumps(raw), encoding="utf-8")
            p = load_profile(d)
            self.assertIsNone(p.banks[0].iban)
            self.assertEqual((p.banks[0].account_number, p.banks[0].routing_label), ("000123456789", "ABA"))
            self.assertEqual(validate_profile(p), [])


class BankFieldTests(unittest.TestCase):
    """Final wave: Task B N1 and the final review's M5."""

    def test_swift_shape_is_checked_next_to_an_iban(self):
        p = demo_profile(banks=[bank(swift="EXMP US33")])
        self.assertEqual([i.code for i in validate_profile(p)], ["E_SWIFT_FORMAT"])

    def test_swift_prints_in_capitals(self):
        from caravan.profile import account_text
        self.assertIn("SWIFT EXMPUS33", account_text(bank(**dict(US_ACCOUNT, swift=" exmpus33 ")), ["en"]))

    def test_a_bank_field_that_is_not_text_is_refused(self):
        for over in (dict(account_number=123456789), dict(swift=12345678), dict(routing_code=21000021),
                     dict(iban=24)):
            with self.subTest(over):
                p = demo_profile(banks=[bank(**dict(US_ACCOUNT, **over))])
                self.assertIn("E_PROFILE_INVALID", [i.code for i in validate_profile(p)])
        p = demo_profile(banks=[bank(account_number=123)])  # next to a valid IBAN: still refused, not dropped
        self.assertIn("E_PROFILE_INVALID", [i.code for i in validate_profile(p)])

    def test_request_prefixes_default_and_distinct(self):
        p = demo_profile()
        self.assertEqual((p.rfq_prefix, p.freight_prefix), ("RFQ", "FRQ"))
        for kw in ({"rfq_prefix": "PI"}, {"freight_prefix": "QT"}, {"freight_prefix": "RFQ"},
                   {"rfq_prefix": "PI-X"}):
            self.assertEqual([i.code for i in validate_profile(demo_profile(**kw))], ["E_PROFILE_PREFIX"], kw)


if __name__ == "__main__":
    unittest.main()
