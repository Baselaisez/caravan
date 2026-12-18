"""Golden tests: the fictional demo company's documents, pinned to values worked out by hand
before any engine existed. If one fails, fix the demo data or the engine, never the golden values."""
import dataclasses
import json
import shutil
import subprocess
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

from tests.helpers import ROOT, demo_doc, demo_profile, run_cli, temp_dir, write_lf

from caravan import fx, labels, money, xlsx
from caravan.docmodel import compute_totals, load_doc_input
from caravan.products import import_products
from caravan.profile import load_profile
from caravan.readback import read_html

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"

GOLDEN = {"goods": "26,670.00", "freight": "1,050.00", "insurance": "120.00", "total": "27,840.00",
          "boxes": "210", "net": "3,480.00", "gross": "3,688.00"}
WORDS = {"en": "Twenty-seven thousand eight hundred forty US dollars and 00 cents",
         "tr": "Yaln\u0131z yirmi yedi bin sekiz y\u00fcz k\u0131rk ABD dolar\u0131 00 sent",
         "ru": "\u0414\u0432\u0430\u0434\u0446\u0430\u0442\u044c \u0441\u0435\u043c\u044c \u0442\u044b\u0441\u044f\u0447 \u0432\u043e\u0441\u0435\u043c\u044c\u0441\u043e\u0442 \u0441\u043e\u0440\u043e\u043a \u0434\u043e\u043b\u043b\u0430\u0440\u043e\u0432 \u0421\u0428\u0410 00 \u0446\u0435\u043d\u0442\u043e\u0432"}
# money.format_minor uses U+00A0 as the Russian thousands separator.
TOTAL = {"en": "27,840.00", "tr": "27.840,00", "ru": "27\u00a0840,00"}
LEGAL_NUMBER = "GIB2026000000123"
FX = ROOT / "tests" / "fixtures" / "fx"
CHPL = ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "chpl.json"
TCMB_RATE_LINE = "1 USD = 34.1234 TRY · Central Bank of the Republic of Türkiye (TCMB), forex buying, 05.12.2026"


def save_tcmb(tmp, rate_type="ForexBuying"):
    """Save the TCMB fixture table into <tmp>/caravan-data/rates; the path as a document names it."""
    table = fx.parse_tcmb((FX / "tcmb_today.xml").read_bytes(), rate_type=rate_type)
    return fx.save_table(table, tmp / "caravan-data").relative_to(tmp / "caravan-data").as_posix()


def build(input_name, langs=None, final=False, kind=None, edit=None):
    """Copy the demo company.json and the named demo input into a temp working folder, apply the
    overrides (langs, kind, then `edit(data)` on the parsed JSON) and run `doc build` there."""
    with temp_dir() as tmp:
        return build_in(tmp, input_name, langs, final, kind, edit)


def build_in(tmp, input_name, langs=None, final=False, kind=None, edit=None):
    (tmp / "caravan-data").mkdir(exist_ok=True)
    shutil.copyfile(DEMO / "company.json", tmp / "caravan-data" / "company.json")
    data = json.loads((DEMO / input_name).read_text(encoding="utf-8"))
    if langs is not None:
        data["langs"] = langs
    if kind is not None:
        data["kind"] = kind
    if edit is not None:
        edit(data)
    write_lf(tmp / "input.json", json.dumps(data, ensure_ascii=False))
    args = ["doc", "build", "input.json"] + (["--final"] if final else [])
    r = run_cli(*args, cwd=tmp)
    r.html = None
    if r.code == 0:
        r.html = Path(r.json["files"][0]).read_text(encoding="utf-8")
    return r


class GoldenDemoTest(unittest.TestCase):
    def test_demo_files_load(self):
        self.assertEqual(load_doc_input(DEMO / "proforma.json"), demo_doc())
        self.assertEqual(load_profile(DEMO), demo_profile())

    def test_hand_checked_totals(self):
        t = compute_totals(load_doc_input(DEMO / "proforma.json"))
        got = {"goods": money.format_minor(t.goods_minor, "USD", "en"),
               "freight": money.format_minor(t.freight_minor, "USD", "en"),
               "insurance": money.format_minor(t.insurance_minor, "USD", "en"),
               "total": money.format_minor(t.total_minor, "USD", "en"),
               "boxes": money.format_number(t.boxes, 0, "en"),
               "net": money.format_number(t.net_kg, 2, "en"),
               "gross": money.format_number(t.gross_kg, 2, "en")}
        self.assertEqual(got, GOLDEN)

    def test_proforma_each_language(self):
        for lang in ("en", "tr", "ru"):
            r = build("proforma.json", langs=[lang], final=True)
            self.assertEqual(r.code, 0, r.json)
            v = read_html(r.html)
            self.assertEqual(v["words-" + lang], WORDS[lang])
            self.assertEqual(v["total"], TOTAL[lang])
        en = read_html(build("proforma.json", langs=["en"], final=True).html)
        for key in ("boxes", "net", "gross"):
            self.assertEqual(en[key], GOLDEN[key])

    def test_bilingual_en_ru(self):
        r = build("proforma.json", langs=["en", "ru"], final=True)
        self.assertEqual(r.code, 0, r.json)
        v = read_html(r.html)
        self.assertEqual(v["total"], TOTAL["en"])
        self.assertEqual(v["words-en"], WORDS["en"])
        self.assertEqual(v["words-ru"], WORDS["ru"])
        self.assertEqual(v["net"], GOLDEN["net"])
        self.assertIn(labels.label("total", "en"), r.html)
        self.assertIn(labels.label("total", "ru"), r.html)

    def test_terms_line_incoterms_2020(self):
        self.assertIn("CIP Tashkent, Incoterms 2020", build("proforma.json").html)

    def test_commercial_invoice_from_legal_invoice(self):
        r = build("legal-invoice.json", final=True)
        self.assertEqual(r.code, 0, r.json)
        self.assertEqual(r.json["number"], LEGAL_NUMBER)
        self.assertEqual(read_html(r.html)["number"], LEGAL_NUMBER)
        self.assertNotIn("PI-2026", r.html)
        self.assertEqual(read_html(r.html)["total"], TOTAL["en"])

    def test_one_cent_off_legal_invoice_blocks(self):
        def edit(d):
            d["legal_invoice"]["total_minor"] = 2784001
        r = build("legal-invoice.json", final=True, edit=edit)
        self.assertEqual(r.code, 2)
        self.assertIn("E_LEGAL_MISMATCH", [e["code"] for e in r.json["errors"]])

    def test_packing_list_matches(self):
        with temp_dir() as tmp:
            for name in ("packing-list.json", "legal-invoice.json"):
                shutil.copyfile(DEMO / name, tmp / name)
            r = run_cli("doc", "match-packing", "packing-list.json", "legal-invoice.json", cwd=tmp)
            self.assertEqual((r.code, r.json), (0, {"issues": []}))
        pl = load_doc_input(DEMO / "packing-list.json")
        self.assertEqual((pl.kind, pl.ref), ("packing_list", LEGAL_NUMBER))
        r = build("packing-list.json", final=True)
        self.assertEqual((r.code, r.json["number"]), (0, LEGAL_NUMBER))

    def test_import_demo_products(self):
        expected = ["630221", "630251", "630260"]
        res = import_products(str(ROOT / "docs" / "samples" / "products.csv"))
        self.assertEqual(res.issues, [])
        self.assertEqual([p.hs_code for p in res.products], expected)
        self.assertEqual(len(res.products), 3)
        lines = load_doc_input(DEMO / "proforma.json").lines
        for p, line in zip(res.products, lines):
            self.assertEqual((p.sku, p.unit_price, p.pcs_per_box, p.currency, p.origin),
                             (line.sku, line.unit_price, line.pcs_per_box, "USD", "TR"))
        with temp_dir() as tmp:
            out = tmp / "demo.xlsx"
            proc = subprocess.run([sys.executable, str(ROOT / "tools" / "make_demo_xlsx.py"), str(out)],
                                  capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            res = import_products(str(out))
            self.assertEqual(res.issues, [])
            self.assertEqual(res.header_row, 2)
            self.assertEqual([p.hs_code for p in res.products], expected)
            self.assertEqual([p.sku for p in res.products], [p.sku for p in import_products(str(ROOT / "docs" / "samples" / "products.csv")).products])

    def test_golden_conversion(self):
        # 27,840.00 USD at the table's 34.1234 TRY: 949,995.456 -> 949,995.46
        with temp_dir() as tmp:
            rel = save_tcmb(tmp)
            self.assertEqual(rel, "rates/tcmb_2026-12-05_ForexBuying.json")
            r = build_in(tmp, "proforma.json", kind="invoice_data",
                         edit=lambda d: d.update(conversion={"to": "TRY", "rates_file": rel}))
            self.assertEqual((r.code, r.json.get("readback")), (0, "ok"), r.json)
            self.assertNotIn("W_RATE_DATE", [w["code"] for w in r.json["warnings"]])
            v = read_html(r.html)
            self.assertEqual((v["conv-total"], v["conv-rate"]), ("949,995.46", TCMB_RATE_LINE))
            self.assertEqual(v["total"], TOTAL["en"])  # the document's own figures do not move
            self.assertIn("949,995.46", r.html)
            self.assertIn("1 USD = 34.1234 TRY", r.html)
            rows = xlsx.read_sheet(r.json["files"][1])
            self.assertTrue(any(row and row[0] == labels.label("total_in", "en") and D(str(row[1])) == D("949995.46")
                                for row in rows))

    def test_conversion_with_the_selling_rate_names_its_type(self):
        with temp_dir() as tmp:
            rel = save_tcmb(tmp, "ForexSelling")
            r = build_in(tmp, "proforma.json", edit=lambda d: d.update(conversion={"to": "TRY", "rates_file": rel}))
            self.assertEqual(r.code, 0, r.json)
            self.assertEqual(read_html(r.html)["conv-total"], "952,128.00")  # 27,840.00 x 34.2000
            self.assertIn("forex selling, 05.12.2026", r.html)

    def test_golden_chpl(self):
        first = json.loads(CHPL.read_text(encoding="utf-8"))["items"][0]["code"].ljust(6, "0")
        r = build("proforma.json", edit=lambda d: d["lines"][2].update(hs_code=first))
        self.assertEqual(r.code, 0, r.json)
        found = [w for w in r.json["warnings"] if w["code"] == "W_CHPL"]
        self.assertEqual([w["line"] for w in found], [3])
        self.assertIn("HS %s is on the Common High Priority List" % first, found[0]["message"])
        plain = build("proforma.json")
        self.assertNotIn("W_CHPL", [w["code"] for w in plain.json["warnings"]])

    def test_end_use_clause(self):
        r = build("proforma.json", langs=["en", "ru"], edit=lambda d: d.update(end_use_clause=True))
        self.assertEqual(r.code, 0, r.json)
        for lang in ("en", "ru"):
            self.assertIn(labels.label("end_use_clause", lang), r.html)
        self.assertNotIn("Nihai kullan", r.html)
        self.assertNotIn("End use", build("proforma.json").html)
        bad = build("packing-list.json", edit=lambda d: d.update(end_use_clause=True))
        self.assertEqual(bad.code, 2)
        self.assertEqual([e["code"] for e in bad.json["errors"]], ["E_INPUT_INVALID"])
        self.assertIn("end_use_clause", bad.json["errors"][0]["message"])

    def test_kdv_note(self):
        with temp_dir() as tmp:
            r = build_in(tmp, "proforma.json", kind="invoice_data")
            self.assertEqual(r.code, 0, r.json)
            v = read_html(r.html)
            self.assertEqual((v["origin-note-1"], v["origin-note-code-1"]), ("11/1-a Mal İhracatı", "301"))
            self.assertIn(labels.label("for_e_invoice", "en"), r.html)
            self.assertEqual(r.json["readback"], "ok")
            self.assertNotIn("W_PACK_TEXT_MISSING", [w["code"] for w in r.json["warnings"]])
            rows = xlsx.read_sheet(r.json["files"][1])
            self.assertTrue(any(row and row[0] == labels.label("for_e_invoice", "en")
                                and row[1:3] == ["11/1-a Mal İhracatı", "301"] for row in rows))
        # Turkish whatever the document language: a Russian document gets the Turkish wording under a Russian label
        ru = build("proforma.json", kind="invoice_data", langs=["ru"])
        self.assertEqual(read_html(ru.html)["origin-note-1"], "11/1-a Mal İhracatı")
        self.assertIn(labels.label("for_e_invoice", "ru"), ru.html)

    def test_kdv_note_only_on_a_turkish_seller_invoice_data_sheet(self):
        self.assertNotIn("origin-note-1", read_html(build("proforma.json").html))
        self.assertNotIn("origin-note-1", read_html(build("legal-invoice.json", final=True).html))

    def test_kdv_note_stale(self):
        r = build("proforma.json", kind="invoice_data", edit=lambda d: d.update(issue_date="2028-01-06"))
        self.assertEqual(r.code, 0, r.json)
        stale = [w for w in r.json["warnings"] if w["code"] == "W_RATE_STALE"]
        self.assertEqual(len(stale), 1)
        self.assertIn("invoice_notes", stale[0]["message"])
        self.assertIn("2026-12-06", stale[0]["message"])
        self.assertIn("origin-note-1", read_html(r.html))  # stale is a warning: the note is still printed
        fresh = build("proforma.json", kind="invoice_data", edit=lambda d: d.update(issue_date="2027-12-06"))
        self.assertNotIn("W_RATE_STALE", [w["code"] for w in fresh.json["warnings"]])

    def test_draft_takes_no_number(self):
        with temp_dir() as tmp:
            r = build_in(tmp, "proforma.json")
            self.assertEqual((r.code, r.json["number"]), (0, None))
            self.assertFalse((tmp / "caravan-data" / "counters.json").exists())
            r = build_in(tmp, "proforma.json", final=True)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001"))

    def test_revision_keeps_number(self):
        with temp_dir() as tmp:
            self.assertEqual(build_in(tmp, "proforma.json", final=True).json["number"], "PI-2026-0001")
            r = run_cli("doc", "revise", "PI-2026-0001", "input.json", cwd=tmp)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001 Rev. 1"))
            docs = tmp / "caravan-data" / "documents"
            for name in ("proforma_PI-2026-0001.html", "proforma_PI-2026-0001 Rev. 1.html"):
                self.assertTrue((docs / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
