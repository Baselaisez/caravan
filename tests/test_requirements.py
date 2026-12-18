"""Task 29: product requirements by destination (G11). Caravan reports what the pack records; it never says a product
needs nothing, and it gives no legal opinion."""
import dataclasses
import json
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, temp_dir
from tests.test_receivables import DEMO, SID, _world
from caravan import cli, deals, packs, requirements, shipment

FIX = ROOT / "tests" / "fixtures" / "packs"
ASOF = date(2026, 12, 17)
HEADER = ",".join(packs.REQ_HEADER)


def zy_copy(tmp, csv_text=None):
    folder = Path(tmp) / "zy"
    shutil.copytree(str(FIX / "zy"), str(folder))
    if csv_text is not None:
        (folder / "requirements.csv").write_text(csv_text, encoding="utf-8")
    return folder


def problems(folder):
    return [i.message for i in packs.validate_pack(folder)]


def with_hs(s, hs):
    return dataclasses.replace(s, lines=[dataclasses.replace(ln, hs_code=hs) for ln in s.lines])


def demo(d, destination):
    return shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc",
                           {"rule": "CIP", "named_place": "Tashkent", "destination": destination})


class Rows(unittest.TestCase):
    def test_g11_both_rows_apply(self):
        pack = packs.load_pack("zy", roots=[FIX])
        rows = requirements.for_line(pack, "630221")
        self.assertEqual(sorted(r.kind for r in rows), ["label_language", "marking"])
        self.assertEqual(requirements.for_line(pack, "6302"), rows)
        self.assertEqual(requirements.for_line(pack, "630"), [])  # the row's code must prefix the line's code
        self.assertEqual(len(packs.requirements(pack)), 2)

    def test_g11_build_shows_both_rows(self):
        with temp_dir() as d:
            shutil.copytree(str(FIX / "zy"), str(Path(d) / "packs" / "zy"))
            out = requirements.build(d, demo(d, "ZY"), ASOF)
        self.assertEqual(out["result"], "recorded")
        self.assertEqual(len(out["lines"]), 3)
        for ln in out["lines"]:
            self.assertEqual(ln["state"], "rows")
            self.assertEqual([r["kind"] for r in ln["rows"]], ["label_language", "marking"])
            self.assertFalse(any(r["stale"] or r["to_confirm"] for r in ln["rows"]))
        self.assertIn("as the ZY pack records", out["words"])

    def test_uz_nothing_recorded(self):
        with temp_dir() as d:
            s = with_hs(demo(d, "UZ"), "850440")
            out = requirements.build(d, s, ASOF)
        self.assertEqual(out["result"], "nothing_recorded")
        self.assertEqual(out["words"], "nothing recorded in the UZ pack; check your rules")
        self.assertEqual({ln["state"] for ln in out["lines"]}, {"nothing_recorded"})
        self.assertNotIn("none", out["words"].lower())

    def test_uz_chapter_63_one_row_to_confirm(self):
        pack = packs.load_pack("uz")
        rows = packs.requirements(pack)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].code, rows[0].kind, rows[0].to_confirm), ("63", "marking", True))
        self.assertIn("state language", rows[0].requirement)
        self.assertIn("Latin", rows[0].requirement)
        with temp_dir() as d:
            out = requirements.build(d, demo(d, "UZ"), ASOF)
        self.assertEqual(out["result"], "recorded")
        self.assertTrue(out["lines"][0]["rows"][0]["to_confirm"])
        self.assertIn("[TO CONFIRM]", out["lines"][0]["rows"][0]["mark"])
        self.assertIn("to be confirmed", out["words"])

    def test_no_pack_nothing_recorded(self):
        with temp_dir() as d:
            out = requirements.build(d, demo(d, "QQ"), ASOF)
        self.assertEqual(out["result"], "no_pack")
        self.assertEqual(out["words"], "no QQ pack installed; nothing recorded; check your rules")
        self.assertEqual({ln["state"] for ln in out["lines"]}, {"no_pack"})

    def test_line_without_hs_is_not_a_hit(self):
        pack = packs.load_pack("zy", roots=[FIX])
        self.assertEqual(requirements.for_line(pack, None), [])
        self.assertEqual(requirements.for_line(None, "6302"), [])

    def test_to_confirm_row_marked(self):
        text = HEADER + "\n6302,marking,Fibre content (test),,,,to_confirm,scope not sure\n"
        with temp_dir() as d:
            shutil.copytree(str(zy_copy(d, text)), str(Path(d) / "packs" / "zy"))
            out = requirements.build(d, demo(d, "ZY"), ASOF)
        row = out["lines"][0]["rows"][0]
        self.assertTrue(row["to_confirm"])
        self.assertIsNone(row["checked_on"])
        self.assertIn("[TO CONFIRM]", row["mark"])
        self.assertFalse(row["stale"])
        self.assertIn("to be confirmed", out["words"])

    def test_bad_kind_refused(self):
        with temp_dir() as tmp:
            text = HEADER + "\n6302,licence,Needs a thing,,Test source F,2026-11-01,,\n"
            got = problems(zy_copy(tmp, text))
        self.assertEqual(len(got), 1)
        self.assertIn("requirements.csv line 2", got[0])
        self.assertIn("kind must be one of", got[0])

    def test_to_confirm_row_without_date(self):
        with temp_dir() as tmp:
            ok = HEADER + "\n6302,marking,Fibre content,,,,to_confirm,\n"
            self.assertEqual(problems(zy_copy(tmp, ok)), [])
        with temp_dir() as tmp:
            bad = HEADER + "\n6302,marking,Fibre content,,Test source F,,,\n"
            got = problems(zy_copy(tmp, bad))
            self.assertEqual(len(got), 1)
            self.assertIn("checked_on is required", got[0])
        with temp_dir() as tmp:
            bad = HEADER + "\n6302,marking,Fibre content,,,2026-11-01,,\n"
            self.assertIn("source is required", problems(zy_copy(tmp, bad))[0])

    def test_bad_header_code_and_empty_requirement_refused(self):
        with temp_dir() as tmp:
            self.assertIn("header", problems(zy_copy(tmp, "code,kind\n6302,marking\n"))[0])
        with temp_dir() as tmp:
            text = HEADER + "\nabc,marking,Fibre,,Test source F,2026-11-01,,\n6302,marking, ,,Test source F,2026-11-01,,\n"
            got = problems(zy_copy(tmp, text))
        self.assertEqual(len(got), 2)

    def test_stale_row_by_as_of(self):
        text = HEADER + "\n6302,marking,Fibre content,,Test source F,2025-12-16,,\n6302,label_language,Labels,zy,Test source F,2025-12-17,,\n"
        with temp_dir() as d:
            shutil.copytree(str(zy_copy(d, text)), str(Path(d) / "packs" / "zy"))
            out = requirements.build(d, demo(d, "ZY"), ASOF)
            before = requirements.build(d, demo(d, "ZY") if False else shipment.load(d, SID), date(2026, 12, 16))
        rows = {r["kind"]: r for r in out["lines"][0]["rows"]}
        self.assertTrue(rows["marking"]["stale"])
        self.assertFalse(rows["label_language"]["stale"])
        self.assertIn("older than 12 months", out["words"])
        self.assertFalse(any(r["stale"] for r in before["lines"][0]["rows"]))


class NotRun(unittest.TestCase):
    def test_no_hs_on_any_line_is_not_run(self):
        with temp_dir() as d:
            shutil.copytree(str(FIX / "zy"), str(Path(d) / "packs" / "zy"))
            out = requirements.build(d, with_hs(demo(d, "ZY"), None), ASOF)
        self.assertEqual(out["result"], "not_run")
        self.assertIn("no HS code on line 1, 2, 3", out["words"])
        self.assertNotIn("nothing recorded", out["words"])
        self.assertEqual({ln["state"] for ln in out["lines"]}, {"no_hs"})

    def test_no_lines_is_not_run(self):
        with temp_dir() as d:
            s = dataclasses.replace(demo(d, "ZY"), lines=[])
            out = requirements.build(d, s, ASOF)
        self.assertEqual(out["result"], "not_run")
        self.assertIn("no lines", out["words"])

    def test_some_lines_without_hs_are_named(self):
        with temp_dir() as d:
            shutil.copytree(str(FIX / "zy"), str(Path(d) / "packs" / "zy"))
            s = demo(d, "ZY")
            s = dataclasses.replace(s, lines=[s.lines[0], dataclasses.replace(s.lines[1], hs_code=None), s.lines[2]])
            out = requirements.build(d, s, ASOF)
        self.assertEqual(out["result"], "recorded")
        self.assertEqual([ln["state"] for ln in out["lines"]], ["rows", "no_hs", "rows"])
        self.assertIn("no HS code on line 2: not looked up", out["words"])

    def test_blank_destination_says_what_is_missing(self):
        with temp_dir() as d:
            out = requirements.build(d, dataclasses.replace(demo(d, "UZ"), destination=""), ASOF)
        self.assertEqual(out["result"], "not_run")
        self.assertIn("no destination country", out["words"])
        self.assertNotIn("no  pack", out["words"])


class Command(unittest.TestCase):
    def _run(self, argv):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(argv)
        return code, json.loads(buf.getvalue())

    def test_show_writes_requirements_json(self):
        with temp_dir() as d:
            shutil.copytree(str(FIX / "zy"), str(Path(d) / "packs" / "zy"))
            demo(d, "ZY")
            code, out = self._run(["requirements", "show", "--shipment", SID, "--as-of", "2026-12-17", "--data", str(d)])
            saved = json.loads((shipment.folder(d, SID) / "requirements.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(out["result"], "recorded")
        self.assertEqual(sorted(k for k in saved if k in ("result", "as_of", "words")), ["as_of", "result", "words"])
        self.assertEqual(saved["as_of"], "2026-12-17")

    def test_show_needs_a_real_date(self):
        with temp_dir() as d:
            demo(d, "ZY")
            code, out = self._run(["requirements", "show", "--shipment", SID, "--as-of", "17.12.2026", "--data", str(d)])
        self.assertNotEqual(code, 0)


class DealPage(unittest.TestCase):
    def test_deal_page_shows_requirements_result_via_cli(self):
        from tests import test_deals
        with temp_dir() as d:
            _world(d)
            code, out = Command()._run(["requirements", "show", "--shipment", SID, "--as-of", "2026-12-17", "--data", str(d)])
            page = deals.page(d, shipment.load(d, SID), date(2026, 12, 17))
        self.assertEqual(page["requirements"]["state"], "run")
        self.assertEqual(page["requirements"]["result"], out["result"])
        self.assertEqual(page["requirements"]["words"], out["words"])


if __name__ == "__main__":
    unittest.main()
