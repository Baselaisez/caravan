"""HS codes: normalising, the CHPL, past classifications, suggestions and the hs commands."""
import contextlib
import dataclasses
import io
import json
import re
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, temp_dir

from caravan import cli, hscode, packs, textfold

FIXTURES = ROOT / "tests" / "fixtures" / "packs"
CHPL = json.loads((ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "chpl.json")
                  .read_text(encoding="utf-8"))
ITEM = next(i for i in CHPL["items"] if len(i["code"]) >= 6)
TIERS = {"1", "2", "3.A", "3.B", "4.A", "4.B"}


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


def zz():
    return packs.load_pack("ZZ", roots=[FIXTURES])


def with_zz(data):
    shutil.copytree(FIXTURES / "zz", Path(data) / "packs" / "zz")


class NormalizeTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(hscode.normalize("6302.21.00.00.11"), "630221000011")
        self.assertEqual(hscode.normalize(" 0401 10 "), "040110")
        self.assertEqual(hscode.normalize("6302-21"), "630221")
        for bad in ("63O2", "1234567890123", "40110", "", "٤٠١١", "６３０２", "63a2"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                hscode.normalize(bad)

    def test_hs6(self):
        self.assertEqual(hscode.to_hs6("630221000011"), "630221")
        self.assertIsNone(hscode.to_hs6("6302"))


class ChplFileTest(unittest.TestCase):
    def test_fifty_items(self):
        items = CHPL["items"]
        self.assertEqual(len(items), 50)
        codes = [i["code"] for i in items]
        self.assertEqual(len(set(codes)), 50)
        for i in items:
            self.assertEqual(set(i), {"code", "tier"})
            self.assertRegex(i["code"], r"^[0-9]{6}$")
            self.assertTrue(i["code"].isascii())
            self.assertIn(i["tier"], TIERS)
        for key in ("title", "version", "source", "reuse", "checked_on", "cross_checked"):
            self.assertTrue(CHPL[key])
        self.assertIn("50 codes, tiers match", CHPL["cross_checked"])  # a partial check: the EU PDF was not read
        self.assertIn("EU PDF itself was not read", CHPL["cross_checked"])


class ChplMatchTest(unittest.TestCase):
    def test_chpl_first_item(self):
        m = hscode.chpl_match(ITEM["code"] + "0" * (12 - len(ITEM["code"])))
        self.assertEqual(m["code"], ITEM["code"])
        self.assertEqual(m["tier"], ITEM["tier"])
        self.assertIs(m["partial"], False)
        self.assertEqual(m["version"], CHPL["version"])
        self.assertEqual(m["source"], CHPL["source"])

    def test_chpl_partial(self):
        m = hscode.chpl_match(ITEM["code"][:4])
        self.assertIs(m["partial"], True)

    def test_chpl_textiles_clear(self):
        self.assertIsNone(hscode.chpl_match("630221"))

    def test_exact_beats_partial_and_bad_code(self):
        self.assertIs(hscode.chpl_match("854231")["partial"], False)
        with self.assertRaises(ValueError):
            hscode.chpl_match("63O2")


class ClassificationTest(unittest.TestCase):
    def test_past_beats_pack(self):
        with temp_dir() as d:
            hscode.record(d, "Nevresim takımı pamuk 200x220", "630221", date(2026, 11, 1))
            top = hscode.suggest("nevresim takımı pamuk", d, date(2026, 12, 6), pack=zz())[0]
            self.assertEqual(top.code, "630221")
            self.assertEqual(top.origin, "past")
            self.assertIn("2026-11-01", top.reasons[0])
            self.assertGreater(top.score, 1)

    def test_pack_only(self):
        with temp_dir() as d:
            out = hscode.suggest("test nevresim pamuklu", d, date(2026, 12, 6), pack=zz())
            self.assertEqual(out[0].code, "630221000011")
            self.assertEqual(out[0].origin, "pack")
            self.assertLessEqual(out[0].score, 1)
            self.assertIn("ZZ", out[0].reasons[0])

    def test_recent_past_first(self):
        with temp_dir() as d:
            hscode.record(d, "Nevresim takımı pamuk", "630221", date(2024, 1, 1))
            hscode.record(d, "Nevresim takımı pamuk", "630231", date(2026, 11, 1))
            out = hscode.suggest("nevresim takımı pamuk", d, date(2026, 12, 6))
            self.assertEqual([c.code for c in out[:2]], ["630231", "630221"])

    def test_same_description_and_code_updates_date(self):
        with temp_dir() as d:
            hscode.record(d, "Nevresim takımı", "630221", date(2025, 1, 1))
            hscode.record(d, "NEVRESİM TAKIMI", "6302.21", date(2026, 1, 1))
            saved = json.loads((Path(d) / "classifications.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["date"], "2026-01-01")

    def test_turkish_fold(self):
        with temp_dir() as d:
            hscode.record(d, "Nevresim takımı pamuk", "630221", date(2026, 11, 1))
            out = hscode.suggest("NEVRESİM TAKIMI PAMUK", d, date(2026, 12, 6))
            self.assertEqual(out[0].code, "630221")

    def test_unrelated_text_finds_nothing(self):
        with temp_dir() as d:
            hscode.record(d, "Nevresim takımı pamuk", "630221", date(2026, 11, 1))
            self.assertEqual(hscode.suggest("çelik boru", d, date(2026, 12, 6), pack=zz()), [])

    def test_limit(self):
        with temp_dir() as d:
            out = hscode.suggest("test nevresim", d, date(2026, 12, 6), pack=zz(), limit=1)
            self.assertEqual(len(out), 1)

    def test_corrupt_file_is_not_overwritten(self):
        with temp_dir() as d:
            (Path(d) / "classifications.json").write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                hscode.record(d, "x y", "630221", date(2026, 11, 1))
            self.assertEqual((Path(d) / "classifications.json").read_text(encoding="utf-8"), "{not json")


class FoldTest(unittest.TestCase):
    def test_turkish_and_uzbek(self):
        self.assertEqual(textfold.fold("NEVRESİM Işık ğüşöç"), "nevresim isik gusoc")
        self.assertEqual(textfold.fold("O\u02bbzbekiston"), "ozbekiston")
        self.assertEqual(textfold.fold("o'zbek g'isht"), "ozbek gisht")
        self.assertEqual(textfold.fold("  A_b   C "), "a b c")


class CliTest(unittest.TestCase):
    def test_cli_national_and_children(self):
        with temp_dir() as d:
            with_zz(d)
            code, out = run("hs", "check", "630221", "--country", "ZZ", "--data", str(d))
            self.assertEqual(code, 0)
            self.assertEqual(out["normalized"], "630221")
            self.assertEqual(out["hs6"], "630221")
            self.assertIn("630221000011", [c["code"] for c in out["children"]])
            self.assertIsNone(out["national"])
            code, out = run("hs", "check", "630221000011", "--country", "ZZ", "--data", str(d))
            self.assertEqual(out["national"], {"code": "630221000011", "description": "Test nevresim pamuklu"})

    def test_cli_no_codes(self):
        with temp_dir() as d:
            code, out = run("hs", "check", "630221", "--country", "QQ", "--data", str(d))
            self.assertEqual(code, 0)
            self.assertIsNone(out["national"])
            self.assertEqual(out["children"], [])
            w = [x for x in out["warnings"] if x["code"] == "W_NO_CODES"]
            self.assertEqual(len(w), 1)
            self.assertIn("pack build-codes qq", w[0]["message"])

    def test_cli_no_codes_names_official_source(self):
        with temp_dir() as d:
            code, out = run("hs", "check", "630221", "--country", "TR", "--data", str(d))
            w = [x for x in out["warnings"] if x["code"] == "W_NO_CODES"]
            self.assertEqual(len(w), 1)
            self.assertIn("ticaret.gov.tr", w[0]["message"])

    def test_cli_country_from_profile(self):
        from tests.helpers import demo_profile
        with temp_dir() as d:
            (Path(d) / "company.json").write_text(json.dumps(dataclasses.asdict(demo_profile(country="ZZ"))),
                                                  encoding="utf-8")
            with_zz(d)
            code, out = run("hs", "check", "630221", "--data", str(d))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["country"], "ZZ")

    def test_cli_check_chpl(self):
        with temp_dir() as d:
            code, out = run("hs", "check", ITEM["code"], "--country", "QQ", "--data", str(d))
            self.assertEqual(code, 0)
            self.assertEqual(out["chpl"]["code"], ITEM["code"])
            w = [x for x in out["warnings"] if x["code"] == "W_CHPL"]
            self.assertEqual(len(w), 1)
            self.assertIn(ITEM["tier"], w[0]["message"])
            self.assertNotIn("possibly", w[0]["message"])
            code, out = run("hs", "check", ITEM["code"][:4], "--country", "QQ", "--data", str(d))
            w = [x for x in out["warnings"] if x["code"] == "W_CHPL"]
            self.assertIn("possibly", w[0]["message"])
            code, out = run("hs", "check", "63O2", "--country", "QQ", "--data", str(d))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_INPUT_INVALID")

    def test_cli_record_and_suggest(self):
        with temp_dir() as d:
            with_zz(d)
            code, out = run("hs", "record", "630221", "Nevresim takımı pamuk", "--data", str(d))
            self.assertEqual(code, 0)
            code, out = run("hs", "suggest", "nevresim pamuk", "--country", "ZZ", "--data", str(d))
            self.assertEqual(code, 0)
            self.assertEqual(out["candidates"][0]["code"], "630221")
            self.assertEqual(out["candidates"][0]["origin"], "past")
            code, out = run("hs", "record", "63O2", "x y", "--data", str(d))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_INPUT_INVALID")


if __name__ == "__main__":
    unittest.main()
