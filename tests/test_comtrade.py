import json
import unittest
from decimal import Decimal as D

from tests.helpers import ROOT

from caravan import comtrade

FIX = ROOT / "tests" / "fixtures" / "comtrade"


def raw(name):
    return (FIX / name).read_bytes()


def body(rows, count=None, **extra):
    obj = {"count": len(rows) if count is None else count, "data": rows, "error": ""}
    obj.update(extra)
    return json.dumps(obj).encode("utf-8")


def base(**fields):
    row = {"refYear": 2025, "reporterCode": 860, "flowCode": "M", "partnerCode": 792, "cmdCode": "6302",
           "partner2Code": 0, "motCode": 0, "customsCode": "C00", "primaryValue": 100, "netWgt": 20}
    row.update(fields)
    return row


class ParseTest(unittest.TestCase):
    def test_fixture_rows(self):
        f = comtrade.parse(raw("uz-6302-2025.json"), "2026-12-11T10:00:00Z")
        self.assertEqual((f.count, f.capped, f.retrieved_at), (5, False, "2026-12-11T10:00:00Z"))
        self.assertEqual(len(f.rows), 5)
        tr = [r for r in f.rows if r.partner == "792"][0]
        self.assertEqual((tr.reporter, tr.year, tr.flow, tr.cmd), ("860", 2025, "M", "6302"))
        self.assertEqual((tr.value, tr.net_kg), (D("21000000"), D("3500000")))
        self.assertIsInstance(tr.value, D)

    def test_cap_flag(self):
        data = json.loads(raw("uz-6302-2025.json"))
        data["count"] = 500
        blob = json.dumps(data).encode("utf-8")
        self.assertTrue(comtrade.parse(blob, "t").capped)
        self.assertFalse(comtrade.parse(blob, "t", cap=100000).capped)
        self.assertFalse(comtrade.parse(blob, "t", cap=None).capped)

    def test_error_envelope(self):
        with self.assertRaises(comtrade.ComtradeInvalid):
            comtrade.parse(raw("error-envelope.json"), "t")
        for bad in (b"", b"<html>no</html>", b"[]", b'{"data": 3}', b'{"statusCode": 401, "message": "denied"}',
                    b'{"error": "boom", "data": []}', b"\xff\xfe"):
            with self.assertRaises(comtrade.ComtradeInvalid, msg=bad):
                comtrade.parse(bad, "t")

    def test_empty_error_string_is_fine(self):
        self.assertEqual(comtrade.parse(body([]), "t").rows, [])

    def test_field_names_ignore_case_and_fallbacks(self):
        r = comtrade.parse(body([{"REFYEAR": 2025, "ReporterCode": "860", "FLOWCODE": "M", "PARTNERCODE": "0792",
                                  "CmdCode": "6302", "PRIMARYVALUE": 5, "NETWGT": 2}]), "t").rows[0]
        self.assertEqual((r.reporter, r.partner, r.value, r.net_kg), ("860", "792", D("5"), D("2")))
        r = comtrade.parse(body([base(primaryValue=None, cifvalue=7)]), "t").rows[0]
        self.assertEqual(r.value, D("7"))
        r = comtrade.parse(body([base(primaryValue=None, CIFvalue=None, fobValue=9)]), "t").rows[0]
        self.assertEqual(r.value, D("9"))

    def test_missing_or_non_numeric_is_none_not_zero(self):
        for v in (None, "n/a", "", True, [], float("nan")):
            row = base(primaryValue=v)
            row.pop("netWgt")
            r = comtrade.parse(body([row]).replace(b"NaN", b"null"), "t").rows[0]
            self.assertIsNone(r.value, v)
            self.assertIsNone(r.net_kg)

    def test_decimal_exact(self):
        blob = b'{"count": 1, "error": "", "data": [{"refYear": 2025, "reporterCode": 860, "flowCode": "M", ' \
               b'"partnerCode": 1, "cmdCode": "6302", "primaryValue": 0.1, "netWgt": 1e3}]}'
        r = comtrade.parse(blob, "t").rows[0]
        self.assertEqual((r.value, r.net_kg), (D("0.1"), D("1000")))

    def test_breakdown_rows_dropped(self):
        rows = [base(), base(partnerCode=156, motCode=2100), base(partnerCode=156, partner2Code=156),
                base(partnerCode=156, customsCode="C01"), base(partnerCode=699, motCode="0", customsCode="c00")]
        f = comtrade.parse(body(rows), "t")
        self.assertEqual([r.partner for r in f.rows], ["792", "699"])

    def test_missing_breakdown_fields_are_totals(self):
        row = base()
        for k in ("partner2Code", "motCode", "customsCode"):
            row.pop(k)
        self.assertEqual(len(comtrade.parse(body([row]), "t").rows), 1)

    def test_aggregate_partners_dropped_world_kept(self):
        rows = [base(partnerCode=0), base(partnerCode=899), base(partnerCode=97), base(partnerCode=156),
                base(partnerCode=490)]
        f = comtrade.parse(body(rows), "t")
        self.assertEqual([r.partner for r in f.rows], ["0", "156", "490"])

    def test_492_europe_eu_nes_is_an_aggregate(self):
        # Comtrade 492 is "Europe EU, nes", not Monaco (Monaco is reported within France, 251)
        self.assertIn("492", comtrade._aggregate_codes())
        self.assertIsNone(comtrade.iso2_of("492"))
        f = comtrade.parse(body([base(partnerCode=492), base(partnerCode=251)]), "t")
        self.assertEqual([r.partner for r in f.rows], ["251"])

    def test_isaggregate_field_ignored(self):
        rows = [base(partnerCode=156, isAggregate=True), base(partnerCode=792, ISAGGREGATE="true"),
                base(partnerCode=699, isAggregate=False)]
        f = comtrade.parse(body(rows), "t")
        self.assertEqual([r.partner for r in f.rows], ["156", "792", "699"])

    def test_unknown_partner_code_is_kept(self):
        f = comtrade.parse(body([base(partnerCode=12345)]), "t")
        self.assertEqual([r.partner for r in f.rows], ["12345"])

    def test_duplicate_dropped_with_warning(self):
        rows = [base(), base(primaryValue=1), base(flowCode="X"), base(refYear=2024)]
        f = comtrade.parse(body(rows), "t")
        self.assertEqual(len(f.rows), 3)
        self.assertEqual(f.rows[0].value, D("100"))
        self.assertEqual([w["code"] for w in f.warnings], ["W_COMTRADE_DUPLICATE"])
        self.assertEqual(f.warnings[0]["severity"], "warning")

    def test_unusable_rows_dropped(self):
        rows = [base(refYear=None), base(partnerCode="x"), {"partnerCode": 1}, "junk", base(partnerCode=156)]
        f = comtrade.parse(body(rows), "t")
        self.assertEqual([r.partner for r in f.rows], ["156"])

    def test_year_from_period(self):
        row = base()
        row.pop("refYear")
        row["period"] = "2024"
        self.assertEqual(comtrade.parse(body([row]), "t").rows[0].year, 2024)


class M49Test(unittest.TestCase):
    def test_m49_exceptions(self):
        self.assertEqual(comtrade.m49("US"), "842")
        self.assertEqual(comtrade.m49("UZ"), "860")
        self.assertEqual(comtrade.m49("TR"), "792")
        self.assertEqual(comtrade.m49("tr"), "792")
        for iso2, code in (("FR", "251"), ("IN", "699"), ("CH", "757"), ("NO", "579"), ("AF", "4")):
            self.assertEqual(comtrade.m49(iso2), code)

    def test_unknown_is_key_error(self):
        for bad in ("XX", "", "WORLD", "AREA_NES", "USA", "842", "MC", "AREA_EUROPE_EU_NES"):
            with self.assertRaises(KeyError, msg=bad):
                comtrade.m49(bad)

    def test_table_shape(self):
        table = comtrade.m49_table()
        self.assertEqual(len(table), 192)  # the 193 UN members less Monaco, which Comtrade reports within France
        self.assertNotIn("MC", table)
        self.assertTrue(all(len(k) == 2 for k in table))
        self.assertEqual(len({v["comtrade"] for v in table.values()}), 192)
        self.assertTrue(all(not v["aggregate"] and len(v["iso_numeric"]) == 3 for v in table.values()))
        full = comtrade._full_table()
        self.assertEqual(full["WORLD"]["comtrade"], "0")
        self.assertTrue(full["AREA_NES"]["aggregate"])
        self.assertNotIn("490", comtrade._aggregate_codes())

    def test_iso2_of(self):
        self.assertEqual(comtrade.iso2_of("842"), "US")
        self.assertEqual(comtrade.iso2_of("0792"), "TR")
        self.assertIsNone(comtrade.iso2_of("899"))
        self.assertIsNone(comtrade.iso2_of("999999"))


if __name__ == "__main__":
    unittest.main()
