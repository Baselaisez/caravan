"""Task 30: control-list import and the first-pass screen (G12). The list is invented and fictional; Caravan ships none."""
import contextlib
import dataclasses
import io
import json
import shutil
import unittest
from datetime import date, timedelta
from pathlib import Path

from tests.helpers import ROOT, temp_dir
from tests.test_receivables import DEMO, SID

from caravan import cli, controls, io_utf8, shipment

LIST_CSV = ROOT / "tests" / "fixtures" / "global" / "zz-control-list.csv"
PACKS = ROOT / "tests" / "fixtures" / "packs"
NAME = "ZZ control list"
IMPORTED = date(2026, 12, 1)
PUBLISHED = date(2026, 11, 20)
AS_OF = date(2026, 12, 17)


def _world(d, origin=True):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    if origin:
        shutil.copytree(str(PACKS / "zz"), str(Path(d) / "packs" / "zz"))
        io_utf8.atomic_write_json(Path(d) / "company.json", {"country": "ZZ"})


def _import(d, path=LIST_CSV, published=PUBLISHED, today=IMPORTED, name=NAME):
    return controls.import_list(d, path, name, "https://example.invalid/zz-list", published, today)


def _csv(d, text, name="own.csv"):
    path = Path(d) / name
    path.write_text(text, encoding="utf-8")
    return path


def _with(s, hs=None, description=None):
    ln = s.lines[0]
    ln = dataclasses.replace(ln, hs_code=hs or ln.hs_code, description=description or ln.description)
    return dataclasses.replace(s, lines=[ln] + list(s.lines[1:]))


def _screen(d, s=None, as_of=AS_OF):
    from caravan import seller
    s = s or shipment.load(d, SID)
    return controls.screen(d, s, as_of, seller.origin_pack(d))


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Import(unittest.TestCase):
    def test_import_stores_the_list(self):
        with temp_dir() as d:
            out = _import(d)
            got = controls.lists(d)
        self.assertEqual(out["entries"], 3)
        self.assertEqual([(x["name"], x["published"], x["imported_on"], len(x["entries"])) for x in got],
                         [(NAME, "2026-11-20", "2026-12-01", 3)])
        self.assertEqual(got[0]["entries"][1]["hs_codes"], ["901320", "9031"])

    def test_bad_files_are_refused(self):
        with temp_dir() as d:
            for text in ("", "entry,hs_codes\nA,8504\n", "entry,hs_codes,keywords,note\n,8504,,x\n",
                         "entry,hs_codes,keywords,note\nA,85x4,,x\n"):
                with self.assertRaises(controls.ControlsError) as cm:
                    _import(d, _csv(d, text))
                self.assertEqual(cm.exception.code, "E_CONTROLS_INVALID", text)
            self.assertEqual(controls.lists(d), [])


class Screen(unittest.TestCase):
    def test_g12_no_hit(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            out = _screen(d)
        self.assertEqual(out["result"], "no_hit")
        self.assertIn("no hit in ZZ control list imported 2026-12-01", out["words"])
        self.assertIn("not checked", out["words"])
        for banned in ("not controlled", "cleared", "no licence needed", "compliant"):
            self.assertNotIn(banned, out["words"])

    def test_g12_850440_possible_hit(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            out = _screen(d, _with(shipment.load(d, SID), hs="850440"))
        self.assertEqual(out["result"], "possible_hit")
        self.assertIn("possible hit: ZZ control list ZZ-C-01 Power conversion units (fictional)", out["words"])
        self.assertEqual({h["source"] for h in out["lines"][0]["hits"]}, {"ZZ control list", "CHPL"})

    def test_prefix_works_both_ways(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            s = shipment.load(d, SID)
            for hs in ("85", "8504", "9013"):  # the line's code starts a list code, or a list code starts it
                got = _screen(d, _with(s, hs=hs))["lines"][0]["hits"]
                self.assertTrue(any(h["source"] == NAME for h in got), hs)

    def test_no_list_not_screened(self):
        with temp_dir() as d:
            _world(d)
            out = _screen(d)
            saved = json.loads((shipment.folder(d, SID) / "controls.json").read_text(encoding="utf-8"))
        self.assertEqual(out["result"], "not_screened")
        self.assertTrue(out["words"].startswith("not screened"))
        self.assertEqual(sorted(k for k in saved if k in ("result", "as_of", "words")), ["as_of", "result", "words"])

    def test_91_days_warns(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            as_of = PUBLISHED + timedelta(days=91)
            old = _screen(d, as_of=as_of)
            fresh = _screen(d, as_of=PUBLISHED + timedelta(days=90))
        self.assertEqual([w["code"] for w in old["warnings"]], ["W_CONTROL_LIST_OLD"])
        self.assertEqual(fresh["warnings"], [])

    def test_keyword_folded_whole_word(self):
        csv = "entry,hs_codes,keywords,note\nK-1 Fictional optics,,laser;ISIK ayirici,invented\n"
        with temp_dir() as d:
            _world(d)
            _import(d, _csv(d, csv))
            s = shipment.load(d, SID)
            hit = _screen(d, _with(s, description="Industrial LASER, 20 W"))
            folded = _screen(d, _with(s, description="Işık Ayırıcı unit"))
            part = _screen(d, _with(s, description="Lasersharp pencils"))
        self.assertEqual(hit["result"], "possible_hit")
        self.assertEqual(hit["lines"][0]["hits"][0]["via"], "keyword")
        self.assertEqual(folded["result"], "possible_hit")
        self.assertEqual(part["result"], "no_hit")

    def test_authority_from_pack(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            s = _with(shipment.load(d, SID), hs="850440")
            self.assertIn("check with ZZ Export Control Office", _screen(d, s)["words"])
        with temp_dir() as d:
            _world(d, origin=False)
            _import(d)
            s = _with(shipment.load(d, SID), hs="850440")
            self.assertIn("check with your export-control authority", _screen(d, s)["words"])

    def test_to_confirm_authority_is_marked_not_filled(self):
        with temp_dir() as d:
            _world(d)
            path = Path(d) / "packs" / "zz" / "texts.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["export_control"]["status"] = "to_confirm"
            for k in ("source", "checked_on"):
                data["export_control"].pop(k, None)
            path.write_text(json.dumps(data), encoding="utf-8")
            _import(d)
            out = _screen(d, _with(shipment.load(d, SID), hs="850440"))
        self.assertIn("[TO CONFIRM]", out["words"])


class Status(unittest.TestCase):
    def test_status_age_uses_as_of(self):
        with temp_dir() as d:
            _import(d)
            a = controls.status(d, date(2026, 12, 1))
            b = controls.status(d, PUBLISHED + timedelta(days=91))
            code, out = _cli(["controls", "status", "--as-of", "2027-03-01", "--data", str(d)])
        self.assertEqual(a["lists"][0]["age_days"], 11)
        self.assertFalse(a["lists"][0]["old"])
        self.assertEqual(b["lists"][0]["age_days"], 91)
        self.assertTrue(b["lists"][0]["old"])
        self.assertEqual((code, out["lists"][0]["age_days"], out["as_of"]), (0, 101, "2027-03-01"))

    def test_status_with_no_list(self):
        with temp_dir() as d:
            self.assertEqual(controls.status(d, AS_OF)["lists"], [])


class Command(unittest.TestCase):
    def test_import_and_screen_by_cli(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["controls", "import", str(LIST_CSV), "--list", NAME, "--source", "https://example.invalid/x",
                              "--published", "2026-11-20", "--today", "2026-12-01", "--data", str(d)])
            self.assertEqual((code, out["entries"]), (0, 3))
            code, out = _cli(["controls", "screen", "--shipment", SID, "--as-of", "2026-12-17", "--data", str(d)])
        self.assertEqual((code, out["result"]), (0, "no_hit"))

    def test_bad_import_exits_2(self):
        with temp_dir() as d:
            bad = _csv(d, "entry\nA\n")
            code, out = _cli(["controls", "import", str(bad), "--list", NAME, "--source", "u", "--published", "2026-11-20",
                              "--data", str(d)])
        self.assertEqual(code, 2)


class FixRound1(unittest.TestCase):
    def _lines(self, d, hs_list, desc="Cotton towels"):
        s = shipment.load(d, SID)
        lines = [dataclasses.replace(ln, hs_code=hs, description=desc if i != 1 else "") for i, (ln, hs) in
                 enumerate(zip(s.lines, hs_list))]
        return dataclasses.replace(s, lines=lines)

    def test_unscreenable_lines_never_no_hit(self):
        for hs, cause in ((None, "no_hs"), ("85x4", "bad_hs")):
            with temp_dir() as d:
                _world(d)
                _import(d)
                s = shipment.load(d, SID)
                s = dataclasses.replace(s, lines=[dataclasses.replace(s.lines[0], hs_code=hs)] + list(s.lines[1:]))
                out = _screen(d, s)
            self.assertEqual(out["result"], "partly_screened", hs)
            self.assertEqual(out["lines"][0]["state"], "not_screened")
            self.assertEqual(out["lines"][0]["cause"], cause)
            self.assertIn("not screened", out["words"])
            self.assertIn("1", out["words"])
            self.assertNotEqual(out["lines"][1]["state"], "not_screened")

    def test_no_description_is_not_screened(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            s = shipment.load(d, SID)
            s = dataclasses.replace(s, lines=[dataclasses.replace(s.lines[0], description="")] + list(s.lines[1:]))
            out = _screen(d, s)
        self.assertEqual((out["result"], out["lines"][0]["cause"]), ("partly_screened", "no_description"))

    def test_all_unscreened_is_not_screened(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            s = shipment.load(d, SID)
            s = dataclasses.replace(s, lines=[dataclasses.replace(ln, hs_code=None) for ln in s.lines])
            self.assertEqual(_screen(d, s)["result"], "not_screened")

    def test_bad_hs_warns_about_chpl(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            s = shipment.load(d, SID)
            s = dataclasses.replace(s, lines=[dataclasses.replace(s.lines[0], hs_code="85x4")] + list(s.lines[1:]))
            out = _screen(d, s)
        self.assertIn("W_HS_CODE_FORMAT", [w["code"] for w in out["warnings"]])

    def test_row_without_code_or_keyword_refused(self):
        with temp_dir() as d:
            for text in ("entry,hs_codes,keywords,note\nX,,,\n",
                         "entry,hs_codes,keywords,note\nA,8504,,\nX,,,note\n"):
                with self.assertRaises(controls.ControlsError) as cm:
                    _import(d, _csv(d, text))
                self.assertEqual(cm.exception.code, "E_CONTROLS_INVALID")
                self.assertIn("X", str(cm.exception))
            self.assertEqual(controls.lists(d), [])

    def test_to_confirm_entry_without_body_keeps_mark(self):
        with temp_dir() as d:
            _world(d)
            path = Path(d) / "packs" / "zz" / "texts.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["export_control"] = {"status": "to_confirm"}
            path.write_text(json.dumps(data), encoding="utf-8")
            _import(d)
            out = _screen(d, _with(shipment.load(d, SID), hs="850440"))
        self.assertIn("[TO CONFIRM]", out["words"])

    def test_turkish_no_hit_wording(self):
        with temp_dir() as d:
            _world(d)
            _import(d)
            code, out = _cli(["controls", "screen", "--shipment", SID, "--as-of", "2026-12-17", "--lang", "tr", "--data", str(d)])
        self.assertTrue(out["words"].startswith("eşleşme yok: ZZ control list ("), out["words"])


class FinalReview(unittest.TestCase):
    """Plan 4B final review: I1 (zero lines), M5 (two names, one file), M6 (the result list and the BOM wording)."""

    def test_zero_lines_are_not_screened(self):
        for lang, start in (("en", "not screened: the shipment has no lines"), ("tr", "taranmadı:"), ("ru", "не проверено:")):
            with temp_dir() as d:
                _world(d)
                _import(d)
                out = controls.screen(d, dataclasses.replace(shipment.load(d, SID), lines=[]), AS_OF, None, lang)
            self.assertEqual(out["result"], "not_screened", lang)
            self.assertTrue(out["words"].startswith(start), out["words"])
            self.assertNotIn("no hit", out["words"])

    def test_a_name_with_the_same_file_name_is_refused(self):
        with temp_dir() as d:
            _import(d)
            with self.assertRaises(controls.ControlsError) as cm:
                _import(d, name="ZZ-control-list")
            self.assertEqual(cm.exception.code, "E_CONTROLS_INVALID")
            self.assertIn("ZZ control list", str(cm.exception))
            self.assertEqual([x["name"] for x in controls.lists(d)], [NAME])
            _import(d, today=date(2026, 12, 2))  # the same name replaces, as before
            self.assertEqual([x["imported_on"] for x in controls.lists(d)], ["2026-12-02"])

    def test_partly_screened_is_listed_and_bom_wording(self):
        rules = (ROOT / "plugins" / "caravan" / "skills" / "rules-check" / "references" / "rules.md").read_text(encoding="utf-8")
        skill = (ROOT / "plugins" / "caravan" / "skills" / "rules-check" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("partly_screened", rules)
        self.assertIn("partly_screened", controls.screen.__doc__)
        self.assertNotIn("minor units as text", skill)


if __name__ == "__main__":
    unittest.main()
