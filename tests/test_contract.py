"""The sales-contract draft (Plan 4B, Task 25). Golden figures: the demo proforma, 3 lines, total 27,840.00 USD
(2,784,000 minor), CIP Tashkent. The CISG line follows both packs (owner decision Q3); the governing law and the court are
never filled in by Caravan."""
import contextlib
import dataclasses
import io
import json
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, demo_profile, temp_dir

from caravan import cli, contract, docmodel, labels, numbering, packs, receivables, sheets, shipment

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
SID = "DEMO-1"
ISSUE = date(2026, 12, 14)
MARK = packs.TO_CONFIRM_MARK


def _doc():
    return docmodel.load_doc_input(DEMO / "proforma.json")


def _world(d, final=True, terms=True, link=True):
    shutil.copy(DEMO / "company.json", d / "company.json")
    s = shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {})
    if link:
        s = shipment.link_doc(d, SID, DEMO / "proforma.json")
    if final:
        numbering.Counter(d).finalize("demo-proforma", "PI", 2026, cli._content_hash(str(DEMO / "proforma.json")))
    if terms:
        receivables.save_terms(d, SID, None, receivables.parse_terms([
            {"part": 1, "percent": "30", "due": "before_shipment"},
            {"part": 2, "percent": "70", "due": "against_documents"}]))
    return s


def _sheet(d=None, langs=("en",), origin="TR", dest="UZ", exclude=False, law=None, disputes=None, terms="default", doc=None):
    doc = doc or _doc()
    with temp_dir() as tmp:
        s = _world(tmp)
        parts = receivables.terms_for(tmp, SID, None) if terms == "default" else terms
        return contract.contract_sheet(
            doc, docmodel.compute_totals(doc), demo_profile(), s, parts, list(langs),
            packs.load_pack(origin) if origin else None, packs.load_pack(dest) if dest else None, exclude, law, disputes,
            ISSUE)


def _value(sheet, key):
    return {f.key: f.value for f in sheet.fields}[key]


def _codes(issues):
    return [i.code for i in issues]


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Golden(unittest.TestCase):
    def test_g6_three_lines_total(self):
        sheet, issues = _sheet()
        rows = sheet.tables[0].rows
        self.assertEqual(len(rows), 3)
        self.assertIn("27,840.00", _value(sheet, "total"))
        self.assertEqual(_value(sheet, "rule"), "CIP Tashkent, Incoterms® 2020")
        pay = _value(sheet, "payment")
        self.assertIn("30 % before shipment", pay)
        self.assertIn("70 % against documents", pay)
        self.assertEqual(sheet.banner, "draft_for_legal_review")
        self.assertEqual(_value(sheet, "risk"), labels.label("ct_risk_text", "en"))

    def test_payment_from_proforma_text_without_terms(self):
        sheet, _ = _sheet(terms=None)
        self.assertEqual(_value(sheet, "payment"), "30 % advance, 70 % against documents")

    def test_readback_equal(self):
        sheet, _ = _sheet(langs=("en", "ru"))
        with temp_dir() as out:
            html, xlsx = sheets.write(sheet, demo_profile(), out, "contract_PI-2026-0001")
            want = sheets.expected(sheet)
            self.assertEqual(sheets.read_html(html.read_text(encoding="utf-8")), want)
            self.assertEqual(sheets.read_xlsx(xlsx), want)

    def test_three_languages_have_labels(self):
        for lang in ("en", "tr", "ru"):
            sheet, _ = _sheet(langs=(lang,))
            self.assertTrue(_value(sheet, "cisg"))

    def test_langs_other_than_en_tr_ru_refused(self):
        code, out = _cli(["contract", "build", "--shipment", SID, "--proforma", "x.json", "--lang", "de", "--data", "."])
        self.assertEqual(code, 2)
        self.assertEqual(out["errors"][0]["code"], "E_INPUT_INVALID")


class Blanks(unittest.TestCase):
    def test_law_blank_warns(self):
        sheet, issues = _sheet()
        self.assertIsNone(_value(sheet, "law"))
        self.assertIsNone(_value(sheet, "disputes"))
        blank = [i for i in issues if i.code == "W_CONTRACT_BLANK"]
        self.assertTrue(blank)
        self.assertIn("law", blank[0].message)
        self.assertIn("disputes", blank[0].message)

    def test_given_law_is_printed_as_given(self):
        sheet, issues = _sheet(law="the user's own words", disputes="as the user wrote it")
        self.assertEqual(_value(sheet, "law"), "the user's own words (%s)" % labels.label("ct_entered_by_user", "en"))
        self.assertTrue(_value(sheet, "disputes").startswith("as the user wrote it ("))
        self.assertNotIn("W_CONTRACT_BLANK", _codes(issues))

    def test_never_fills_law(self):
        sheet, _ = _sheet()
        text = " ".join(str(v) for f in sheet.fields for v in [f.value] if v).lower()
        for word in ("arbitration", "tribunal", "court of", "courts of", "icc", "governed by the law", "laws of"):
            self.assertNotIn(word, text)


class Cisg(unittest.TestCase):
    def test_cisg_both_true(self):
        sheet, issues = _sheet()
        self.assertEqual(_value(sheet, "cisg"), labels.label("ct_cisg_applies", "en"))
        self.assertNotIn("W_PACK_TO_CONFIRM", _codes(issues))

    def test_cisg_unknown_to_confirm(self):
        sheet, issues = _sheet(dest=None)
        self.assertIn(MARK, _value(sheet, "cisg"))
        self.assertIn("W_PACK_TO_CONFIRM", _codes(issues))
        one = packs.load_pack("UZ")
        text, found = contract.cisg_line(packs.load_pack("TR"), dataclasses.replace(one, cisg_to_confirm=True), False)
        self.assertEqual(text, MARK)
        self.assertEqual(_codes(found), ["W_PACK_TO_CONFIRM"])
        text, found = contract.cisg_line(packs.load_pack("TR"), dataclasses.replace(one, cisg=None), False)
        self.assertEqual(text, MARK)
        text, found = contract.cisg_line(packs.load_pack("TR"), dataclasses.replace(one, cisg=False), False)
        self.assertEqual(text, MARK)

    def test_cisg_excluded(self):
        sheet, issues = _sheet(exclude=True)
        self.assertEqual(_value(sheet, "cisg"), labels.label("ct_cisg_excluded", "en"))
        self.assertEqual(contract.cisg_line(None, None, True)[0], "cisg_excluded")
        self.assertEqual(contract.cisg_line(packs.load_pack("TR"), packs.load_pack("UZ"), False),
                         ("cisg_applies", []))


class Refusals(unittest.TestCase):
    def test_not_final_refused(self):
        with temp_dir() as d:
            _world(d, final=False)
            code, out = _cli(["contract", "build", "--shipment", SID, "--proforma", str(DEMO / "proforma.json"),
                              "--data", str(d)])
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_NOT_FINAL")
            self.assertFalse((d / "shipments" / SID / "contract").exists())

    def test_mismatch_refused(self):
        with temp_dir() as d:
            _world(d)
            raw = json.loads((DEMO / "proforma.json").read_text(encoding="utf-8"))
            raw["lines"][0]["unit_price"] = "12.90"
            other = d / "other.json"
            other.write_text(json.dumps(raw), encoding="utf-8")
            shipment.update(d, SID, lambda x: dataclasses.replace(x, linked_docs=[]))
            shipment.link_doc(d, SID, other)  # the shipment holds different figures than the issued proforma
            code, out = _cli(["contract", "build", "--shipment", SID, "--proforma", str(DEMO / "proforma.json"),
                              "--data", str(d)])
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_MISMATCH")

    def test_no_linked_proforma_is_a_mismatch(self):
        with temp_dir() as d:
            s = _world(d)
            shipment.update(d, SID, lambda x: dataclasses.replace(x, linked_docs=[]))
            code, out = _cli(["contract", "build", "--shipment", SID, "--proforma", str(DEMO / "proforma.json"),
                              "--data", str(d)])
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_MISMATCH")

    def _edited(self, d, price="999"):
        raw = json.loads((DEMO / "proforma.json").read_text(encoding="utf-8"))
        raw["lines"][0]["unit_price"] = price
        path = d / "edited.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    def _build(self, d, path):
        return _cli(["contract", "build", "--shipment", SID, "--proforma", str(path), "--data", str(d)])

    def test_edited_after_issue_refused(self):
        with temp_dir() as d:
            _world(d)
            path = self._edited(d)
            shipment.link_doc(d, SID, path)  # the edit is linked too: only the issued content may build
            code, out = self._build(d, path)
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_CHANGED")
            self.assertIn("doc revise", out["errors"][0]["message"])

    def test_cancelled_refused(self):
        with temp_dir() as d:
            _world(d)
            numbering.Counter(d).cancel("PI-2026-0001")
            code, out = self._build(d, DEMO / "proforma.json")
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_CANCELLED")
            self.assertIn("doc build --final", out["errors"][0]["message"])

    def test_revised_uses_the_latest_revision(self):
        with temp_dir() as d:
            _world(d)
            path = self._edited(d, "12.50")
            numbering.Counter(d).revise("PI-2026-0001", "demo-proforma", cli._content_hash(str(path)))
            shipment.update(d, SID, lambda x: dataclasses.replace(x, linked_docs=[]))
            shipment.link_doc(d, SID, path)
            code, out = self._build(d, path)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["number"], "PI-2026-0001 Rev. 1")
            self.assertIn("Rev", Path(out["html"]).name)
            code, out = self._build(d, DEMO / "proforma.json")  # the first issue is no longer the one in force
            self.assertEqual(out["errors"][0]["code"], "E_CONTRACT_CHANGED")


class Command(unittest.TestCase):
    def test_build_writes_to_the_contract_folder(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["contract", "build", "--shipment", SID, "--proforma", str(DEMO / "proforma.json"),
                              "--lang", "en,ru", "--data", str(d)])
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(out["html"]).name.startswith("contract_PI-2026-0001"))
            self.assertEqual(Path(out["html"]).parent, d / "shipments" / SID / "contract")
            self.assertTrue(Path(out["xlsx"]).exists())
            self.assertIn("W_CONTRACT_BLANK", [w["code"] for w in out["warnings"]])


if __name__ == "__main__":
    unittest.main()
