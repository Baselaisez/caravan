"""The Uzbekistan destination pack: valid, sourced, with the facts from the Plan 2 research doc."""
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT

from caravan import packs

UZ = ROOT / "plugins" / "caravan" / "packs" / "uz"
D = date(2026, 12, 15)
RESEARCH_DATE = date(2026, 12, 12)  # the Plan 2 research (2026-12-06), re-checked 2026-12-12


def pack():
    return packs.load_pack("uz", roots=[UZ.parent])


class UzPackTest(unittest.TestCase):
    def test_pack_is_valid(self):
        self.assertEqual(packs.validate_pack(UZ), [])

    def test_pack_json_fields(self):
        p = pack()
        self.assertEqual((p.country, p.roles, p.currency, p.fx_source, p.languages),
                         ("UZ", ["destination"], "UZS", "cbu", ["ru", "en"]))
        dest = p.destination
        self.assertEqual(dest["customs_value_basis"], "cif")
        self.assertEqual(dest["vat_base"], ["customs_value", "duty", "excise"])
        self.assertIsNone(dest["min_per_kg_weight"])

    def test_duty_for_each_code_is_the_heading_row(self):
        p = pack()
        for code in ("630221", "630251", "630260"):
            with self.subTest(code):
                look = p.rate("duty", code, D)
                self.assertEqual(look.status, "found")
                row = look.row
                self.assertEqual(row.code, "6302")
                self.assertEqual(row.ad_valorem, Decimal("20"))
                self.assertEqual((row.min_per_kg, row.min_currency), (Decimal("2.00"), "USD"))
                self.assertEqual(row.regime, "standard")
                for flag in ("higher of the two", "[TO CONFIRM]", "300-1"):
                    self.assertIn(flag, row.note)

    def test_turkiye_mfn_is_settled_and_origin_proof_kept(self):
        note = pack().rate("duty", "630221", D).row.note
        self.assertNotIn("Assumes MFN treatment for Türkiye [TO CONFIRM]", note)
        for flag in ("No. 3267", "https://lex.uz/docs/4911947", "28.02.2026", "certificate of origin", "300-1",
                     "not modelled"):
            self.assertIn(flag, note)
        self.assertIn("[TO CONFIRM]", note.split("Weight basis", 1)[1].split(".", 1)[0] + ".")  # net or gross
        rules = (UZ / "rules" / "import.md").read_text(encoding="utf-8")
        origin = next(x for x in rules.split("\n- ") if x.startswith("**Origin.**"))
        self.assertNotIn("[TO CONFIRM]", origin)
        for flag in ("No. 3267", "28.02.2026", "300-1", "certificate of origin"):
            self.assertIn(flag, origin)
        # goods of a non-MFN origin, or without proof of origin, may pay the Art. 300-1 extra duty
        for text in (note, origin):
            self.assertIn("without most-favoured-nation treatment, or without proof of origin", text)

    def test_vat_is_twelve_percent(self):
        look = pack().rate("vat", "630221", D)
        self.assertEqual(look.status, "found")
        self.assertEqual(look.row.ad_valorem, Decimal("12"))

    def test_excise_is_not_levied_on_chapter_63(self):
        look = pack().rate("excise", "630221", D)
        self.assertEqual(look.status, "found")
        self.assertEqual(look.row.ad_valorem, Decimal("0"))  # a real 0: the source list names no textiles
        self.assertNotIn("[TO CONFIRM]", look.row.note)  # settled 2026-12-12: Tax Code arts. 289-1 to 289-3
        self.assertIn("289-3", look.row.note)
        rules = (UZ / "rules" / "import.md").read_text(encoding="utf-8")
        excise = next(x for x in rules.split("\n- ") if x.startswith("**Excise.**"))
        self.assertNotIn("[TO CONFIRM]", excise)

    def test_no_preferential_rows(self):
        self.assertEqual([r for r in pack().rows if r.regime != "standard"], [])

    def test_every_row_is_sourced_and_not_after_research(self):
        for r in pack().rows:
            with self.subTest(line=r.line):
                self.assertTrue(r.source.startswith("https://"))
                self.assertLessEqual(r.checked_on, RESEARCH_DATE)

    def test_clearance_fee_band(self):
        p = pack()
        self.assertEqual(len(p.fees), 1)
        fee = p.fees[0]
        self.assertEqual((fee.kind, fee.unit, fee.basis, fee.band_currency), ("banded", "BRV", "customs_value", "USD"))
        band, edge = fee.band_for(Decimal("25000"))
        self.assertEqual((band.amount, edge), (Decimal("2.5"), False))
        band, edge = fee.band_for(Decimal("10000"))
        self.assertEqual((band.amount, edge), (Decimal("1"), True))  # interior edges: still [TO CONFIRM]
        # the top band reads "1,000,000 and more": exactly USD 1,000,000 is 25 x BRV, not 20, and not an open edge
        band, edge = fee.band_for(Decimal("1000000"))
        self.assertEqual((band.amount, edge), (Decimal("25"), False))
        band, edge = fee.band_for(Decimal("999999.99"))
        self.assertEqual((band.amount, edge), (Decimal("20"), False))
        band, edge = fee.band_for(Decimal("500000"))
        self.assertEqual((band.amount, edge), (Decimal("15"), True))
        self.assertEqual([str(b.amount) for b in fee.bands],
                         ["1", "1.5", "2.5", "4", "7", "10", "15", "20", "25"])
        self.assertIsNone(fee.bands[-1].upper)
        self.assertEqual(p.base_amounts["BRV"].amount, Decimal("440000"))
        self.assertLessEqual(fee.checked_on, RESEARCH_DATE)
        self.assertLessEqual(p.base_amounts["BRV"].checked_on, RESEARCH_DATE)

    def test_brv_cites_the_decree(self):
        brv = pack().base_amounts["BRV"]
        self.assertEqual((brv.amount, brv.currency, brv.valid_from), (Decimal("440000"), "UZS", date(2026, 9, 1)))
        self.assertEqual(brv.source, "https://lex.uz/docs/8283656")  # Decree ПФ-115 of 23.06.2026, p. 3(б)(ii)
        self.assertEqual(brv.checked_on, date(2026, 12, 12))
        rules = (UZ / "rules" / "import.md").read_text(encoding="utf-8")
        self.assertIn("ПФ-115", rules)
        self.assertIn("https://lex.uz/docs/8283656", rules)
        self.assertNotIn("buxgalter", rules)

    def test_rules_file_is_listed_and_closes_with_disclaimer(self):
        raw = json.loads((UZ / "pack.json").read_text(encoding="utf-8"))
        self.assertIn("rules/import.md", raw["files"])
        text = (UZ / "rules" / "import.md").read_text(encoding="utf-8")
        self.assertTrue(text.rstrip().endswith("Not legal or tax advice; confirm with your customs broker."))


if __name__ == "__main__":
    unittest.main()
