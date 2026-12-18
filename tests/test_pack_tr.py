"""The Turkiye origin pack: valid, sourced, with the facts from the Plan 2 research doc."""
import contextlib
import csv
import io
import json
import re
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, temp_dir

from caravan import cli, packs, xlsx

TR = ROOT / "plugins" / "caravan" / "packs" / "tr"
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


def texts():
    return json.loads((TR / "texts.json").read_text(encoding="utf-8"))


class TrPackFilesTest(unittest.TestCase):
    def test_pack_is_valid(self):
        self.assertEqual(packs.validate_pack(TR), [])

    def test_pack_json_fields(self):
        raw = json.loads((TR / "pack.json").read_text(encoding="utf-8"))
        self.assertEqual((raw["country"], raw["roles"], raw["currency"], raw["fx_source"], raw["languages"]),
                         ("TR", ["origin"], "TRY", "tcmb", ["tr"]))
        build = raw["codes_build"]
        self.assertEqual((build["sheet"], build["code_column"], build["description_column"]), (None, "A", "B"))
        self.assertTrue(build["source"].startswith("https://ticaret.gov.tr/"))
        self.assertRegex(build["checked_on"], ISO)

    def test_no_tariff_text_is_shipped(self):
        self.assertFalse((TR / "codes.csv").exists())

    def test_every_text_has_source_and_date(self):
        entries = texts()
        self.assertEqual(set(entries), {"invoice_notes", "export_declaration_note", "export_proceeds_deadline", "legal_invoice_rule",
                                 "national_lists", "vat_refund", "incentives", "export_control"})
        for key, entry in entries.items():
            with self.subTest(key):
                if key != "export_declaration_note":  # Caravan's own wording: its source says so, not a web address
                    self.assertTrue(entry["source"].startswith("https://"))
                self.assertRegex(entry["checked_on"], ISO)
                self.assertLessEqual(date.fromisoformat(entry["checked_on"]), date.today())

    def test_kdv_wording(self):
        e = texts()["invoice_notes"]
        self.assertEqual([n["key"] for n in e["notes"]], ["export_exemption"])
        self.assertEqual(e["notes"][0]["text"]["tr"], "11/1-a Mal İhracatı")
        self.assertEqual(e["notes"][0]["code"], "301")

    def test_export_declaration_note(self):
        self.assertEqual(texts()["export_declaration_note"]["text"]["en"], "the Turkish export declaration")

    def test_proceeds_deadline(self):
        e = texts()["export_proceeds_deadline"]
        self.assertEqual((e["value"], e["counted_from"]), ("180", "export_date"))
        self.assertNotIn("unit", e)
        self.assertTrue(e["text"]["en"] and e["text"]["tr"])

    def test_e_invoice_rule_asks_for_confirmation(self):
        e = texts()["legal_invoice_rule"]
        self.assertIn("accountant", e["text"]["en"])
        self.assertIn("müşavirinize", e["text"]["tr"])

    def test_e_invoice_rule_sets_no_start_date(self):
        # The start date and scope changed with Communiqué No. 550; the text names the rule and where to check it
        e = texts()["legal_invoice_rule"]
        en, tr = e["text"]["en"], e["text"]["tr"]
        self.assertTrue(en.startswith("[TO CONFIRM]") and tr.startswith("[TEYİT]"))
        self.assertIn("VUK General Communiqué No. 509, section IV.1.7.1, as amended by Communiqué No. 550 "
                      "(Official Gazette, 7 October 2023); check the current start date and scope on "
                      "ebelge.gib.gov.tr", en)
        self.assertIn("509 Sıra No.lu VUK Genel Tebliği IV.1.7.1, 550 Sıra No.lu Tebliğ ile değişik (Resmî Gazete, "
                      "7 Ekim 2023); güncel başlangıç tarihini ve kapsamı ebelge.gib.gov.tr'den kontrol edin", tr)
        rule = (TR / "rules" / "e-invoice.md").read_text(encoding="utf-8")
        for text in (en, tr, rule):
            self.assertNotIn("2017", text)
        gazette = "https://www.resmigazete.gov.tr/eskiler/2023/10/20231007-7.htm"
        self.assertEqual(e["also_source"], gazette)
        self.assertIn(gazette, rule)
        self.assertEqual(e["checked_on"], "2026-12-12")
        self.assertIn("[TO CONFIRM]", rule)

    def test_export_rules_file(self):
        lines = (TR / "rules" / "export.md").read_text(encoding="utf-8").splitlines()
        items = [x for x in lines if re.match(r"\d+\. ", x)]
        self.assertEqual(len(items), 8)
        for item in items:
            self.assertIn("https://", item)
            self.assertRegex(item, r"checked 2026-\d\d-\d\d")
        self.assertEqual([x for x in lines if x.strip()][-1],
                         "Not legal or tax advice; confirm with your customs broker or accountant.")

    def test_e_invoice_rules_file(self):
        text = (TR / "rules" / "e-invoice.md").read_text(encoding="utf-8")
        self.assertIn("[TO CONFIRM]", text)
        self.assertIn("e-Fatura", text)
        self.assertIn("https://", text)

    def test_tr_pack_lists_asset_freeze_rule(self):
        self.assertEqual(packs.validate_pack(TR), [])
        entry = json.loads((TR / "pack.json").read_text(encoding="utf-8"))["files"]["rules/asset-freeze.md"]
        self.assertEqual(entry["source"], "https://www.resmigazete.gov.tr/")
        self.assertEqual(entry["checked_on"], "2026-12-11")
        text = (TR / "rules" / "asset-freeze.md").read_text(encoding="utf-8")
        for needle in ("6415", "7262", "not legal advice", "https://www.resmigazete.gov.tr/", "https://masak.hmb.gov.tr/",
                       "could not be confirmed"):
            self.assertIn(needle, text)

    def test_files_are_listed_with_sources(self):
        raw = json.loads((TR / "pack.json").read_text(encoding="utf-8"))
        self.assertEqual(set(raw["files"]), {"texts.json", "rules/export.md", "rules/e-invoice.md",
                                                  "rules/asset-freeze.md"})


class TrBuildCodesTest(unittest.TestCase):
    def test_build_codes_from_a_chapter_layout(self):
        """A synthetic workbook laid out like an official chapter file; every description is invented."""
        rows = [["Invented schedule, chapter 63"], [None], ["POZİSYON NO", "EŞYANIN TANIMI"], [None],
                ["1", "2", "3", "4"],
                ["63.01", "Invented heading"],
                ["6302.21.00.00.11", "Invented item one"],
                [None, "continuation of the line above"],
                ["6302.60.00.00.00", "Invented item two"]]
        with temp_dir() as tmp:
            shutil.copytree(TR, tmp / "data" / "packs" / "tr")
            src = tmp / "chapter63.xlsx"
            xlsx.write_workbook(src, [("Sheet1", rows)])
            code, out = run("--data", str(tmp / "data"), "pack", "build-codes", "tr", str(src))
            self.assertEqual(code, 0, out)
            with open(tmp / "data" / "packs" / "tr" / "codes.csv", encoding="utf-8", newline="") as f:
                got = list(csv.reader(f))
        self.assertEqual(got, [["code", "description"], ["6301", "Invented heading"],
                               ["630221000011", "Invented item one"], ["630260000000", "Invented item two"]])
        twelve = [c for c, _ in got[1:] if len(c) == 12]
        self.assertEqual(twelve, ["630221000011", "630260000000"])


if __name__ == "__main__":
    unittest.main()
