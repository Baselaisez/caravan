"""The load planner (Plan 4B, Task 26). Golden G8: boxes 600x400x400 (120), 600x400x300 (40), 500x400x400 (50) on an
EUR pallet 1200x800, 144 mm, tare 25 kg, max height 1,800 mm: 16 / 20 / 16 per pallet, 8 + 2 + 4 = 14 pallets, CBM 18.40,
LDM 5.6, 4,038 kg; trailer 14 of 34 (fits), 20' 8 places (does not fit), 40' 20 places (fits). An estimate, never a
statement that a load is allowed."""
import contextlib
import io
import json
import shutil
import unittest
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT, demo_profile, temp_dir

from caravan import cli, labels, loadplan, shipment, sheets

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
FIX = ROOT / "tests" / "fixtures" / "global"
SID = "DEMO-1"
D = Decimal


def pallet(**kw):
    base = dict(length_mm=1200, width_mm=800, height_mm=144, tare_kg=D(25), max_height_mm=1800, stack=1)
    base.update(kw)
    return loadplan.Pallet(**base)


def equipment():
    return {e["id"]: e for e in loadplan.load_equipment()}


def g8_lines(p=None):
    p = p or pallet()
    return [loadplan.plan_line(1, (600, 400, 400), 120, D(2040) / 120, p),
            loadplan.plan_line(2, (600, 400, 300), 40, D(768) / 40, p),
            loadplan.plan_line(3, (500, 400, 400), 50, D(880) / 50, p)]


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Golden(unittest.TestCase):
    def test_g8_pallets(self):
        lines = g8_lines()
        self.assertEqual([l.per_pallet for l in lines], [16, 20, 16])
        self.assertEqual([l.pallets for l in lines], [8, 2, 4])
        self.assertEqual(sum(l.pallets for l in lines), 14)
        self.assertEqual([l.layers for l in lines], [4, 5, 4])
        self.assertEqual([l.per_layer for l in lines], [4, 4, 4])
        self.assertEqual([l.pallet_height_mm for l in lines], [144 + 4 * 400, 144 + 5 * 300, 144 + 4 * 400])
        self.assertTrue(all(l.reason is None for l in lines))

    def test_g8_cbm_ldm_weight(self):
        eq = [equipment()["trailer-13.6m"]]
        result = loadplan.plan(g8_lines(), pallet(), eq)
        self.assertEqual(result["pallets"], 14)
        self.assertEqual(result["cbm"], D("18.40"))
        self.assertEqual(result["goods_kg"], D(3688))
        self.assertEqual(result["tare_kg"], D(350))
        self.assertEqual(result["gross_kg"], D(4038))
        self.assertEqual(result["fits"][0].ldm, D("5.6"))

    def test_g8_equipment(self):
        eq = equipment()
        result = loadplan.plan(g8_lines(), pallet(), [eq["trailer-13.6m"], eq["20dv"], eq["40dv"]])
        trailer, c20, c40 = result["fits"]
        self.assertEqual((trailer.places, trailer.used, trailer.fits), (34, 14, True))
        self.assertEqual((c20.places, c20.fits), (8, False))
        self.assertEqual((c20.needs, c20.needs_args["needed"], c20.needs_args["places"]), ("short", 14, 8))
        self.assertEqual((c40.places, c40.fits), (20, True))
        self.assertIsNone(c20.ldm)  # LDM is a road measure only
        self.assertIsNone(c40.ldm)
        self.assertIsNone(trailer.needs)

    def test_trailer_payload_is_not_invented(self):
        e = equipment()["trailer-13.6m"]
        self.assertIsNone(e["payload_kg"])
        self.assertEqual(e["payload_status"], "to_confirm")
        self.assertEqual(e["second_source_status"], "to_confirm")
        result = loadplan.plan(g8_lines(), pallet(), [e])
        self.assertIsNone(result["fits"][0].payload_kg)
        self.assertTrue(result["fits"][0].fits)  # places only; the weight is not checked, and the sheet says so

    def test_equipment_data_carries_source_and_date(self):
        for e in loadplan.load_equipment():
            self.assertTrue(e["sources"], e["id"])
            self.assertRegex(e["checked"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("carrier", loadplan.equipment_note().lower())

    def test_payload_exceeded(self):
        tiny = {"id": "tiny", "name": "tiny", "road": False, "inner_mm": [5896, 2350, 2390], "payload_kg": 3000}
        fit = loadplan.fit(2, pallet(), tiny, D(4038))
        self.assertFalse(fit.fits)
        self.assertEqual(fit.needs, "payload")


class TwoHigh(unittest.TestCase):
    def test_two_high_allowed(self):
        eq = equipment()
        low = pallet(max_height_mm=1100, stack=2)
        one = pallet(max_height_mm=1100, stack=1)
        self.assertEqual(loadplan.fit(14, one, eq["trailer-13.6m"], D(4038)).places, 34)
        two = loadplan.fit(14, low, eq["trailer-13.6m"], D(4038))
        self.assertEqual(two.places, 68)
        self.assertEqual(loadplan.fit(14, low, eq["20dv"], D(4038)).places, 16)
        # LDM counts floor places: 14 pallets stacked two high are 7 floor places, 4 rows of 2
        self.assertEqual(two.ldm, D("3.2"))

    def test_two_high_refused_when_too_tall(self):
        eq = equipment()
        tall = pallet(stack=2)  # 1,800 mm loaded: two high would be 3,600 mm
        self.assertEqual(loadplan.fit(14, tall, eq["trailer-13.6m"], D(4038)).places, 34)


class Unplaceable(unittest.TestCase):
    def test_unplaceable_boxes(self):
        p = pallet()
        long = loadplan.plan_line(7, (1300, 900, 300), 10, D(10), p)
        self.assertEqual((long.pallets, long.per_pallet), (0, 0))
        self.assertEqual(long.reason, "too_long")
        tall = loadplan.plan_line(8, (600, 400, 1700), 10, D(10), p)  # 1,656 mm of room above the pallet
        self.assertEqual(tall.reason, "too_tall")
        zero = loadplan.plan_line(9, (600, 400, 300), 0, D(10), p)
        self.assertEqual(zero.reason, "no_boxes")
        self.assertEqual(zero.pallets, 0)
        none = loadplan.plan_line(10, None, 10, D(10), p)
        self.assertEqual(none.reason, "size_missing")
        zero_size = loadplan.plan_line(11, (600, 0, 300), 10, D(10), p)
        self.assertEqual(zero_size.reason, "size_missing")
        for bad in (long, tall, zero, none, zero_size):
            self.assertEqual((bad.per_pallet, bad.pallets, bad.layers), (0, 0, 0))

    def test_one_bad_line_does_not_stop_the_others(self):
        lines = g8_lines() + [loadplan.plan_line(4, (1300, 900, 300), 10, D(10), pallet())]
        result = loadplan.plan(lines, pallet(), [equipment()["40dv"]])
        self.assertEqual(result["pallets"], 14)
        self.assertEqual([u.no for u in result["unplanned"]], [4])
        self.assertFalse(result["complete"])

    def test_nothing_planned_never_fits(self):
        lines = [loadplan.plan_line(1, None, 10, D(10), pallet())]
        result = loadplan.plan(lines, pallet(), [equipment()["40dv"]])
        self.assertEqual(result["pallets"], 0)
        self.assertFalse(result["fits"][0].fits)
        self.assertEqual(loadplan.fit(0, pallet(), equipment()["40dv"], D(0)).fits, False)

    def test_missing_weight_is_not_zero(self):
        line = loadplan.plan_line(1, (600, 400, 400), 120, None, pallet())
        self.assertIsNone(line.gross_kg)
        result = loadplan.plan([line], pallet(), [equipment()["40dv"]])
        self.assertIsNone(result["gross_kg"])
        self.assertTrue(result["fits"][0].fits)

    def test_pallet_taller_than_the_equipment(self):
        e = {"id": "low", "name": "low", "road": False, "inner_mm": [5896, 2350, 1500], "payload_kg": 9000}
        fit = loadplan.fit(4, pallet(), e, D(500))
        self.assertFalse(fit.fits)
        self.assertEqual(fit.places, 0)


class Sheet(unittest.TestCase):
    def test_sheet_says_a_loader_may_fit_more(self):
        result = loadplan.plan(g8_lines(), pallet(), [equipment()["trailer-13.6m"]])
        sheet = loadplan.sheet(result, "DEMO-1", ["en"], "2026-12-17")
        text = json.dumps([sheet.notes, [f.value for f in sheet.fields]])
        self.assertIn("loader may fit more", text)
        self.assertNotIn("legal", text.lower())
        with temp_dir() as d:
            html, xlsx = sheets.write(sheet, demo_profile(), d, "loadplan")
            self.assertTrue(html.exists() and xlsx.exists())

    def test_labels_in_three_languages(self):
        for lang in ("en", "tr", "ru"):
            for key in loadplan.LABEL_KEYS:
                self.assertTrue(labels.label(key, lang), (key, lang))


class Cli(unittest.TestCase):
    def _world(self, d):
        shutil.copy(DEMO / "company.json", d / "company.json")
        shipment.create(d, SID, {"path": str(DEMO / "packing-list.json")}, "doc", {})

    def test_load_plan_writes_the_sheet(self):
        with temp_dir() as d:
            self._world(d)
            code, out = _cli(["load", "plan", "--data", str(d), "--shipment", SID,
                              "--boxes", str(DEMO / "loadplan" / "boxes.json"), "--pallet", "1200x800",
                              "--pallet-height", "144", "--tare", "25", "--max-height", "1800",
                              "--equipment-file", str(FIX / "equipment.json"), "--lang", "en", "--as-of", "2026-12-17"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["pallets"], 14)
            self.assertEqual(out["gross_kg"], "4038")
            self.assertEqual(out["cbm"], "18.40")
            self.assertEqual({f["equipment"]: f["places"] for f in out["fits"]},
                             {"20' dry": 8, "40' dry": 20, "13.6 m trailer": 34})
            self.assertTrue(Path(out["html"]).exists() and Path(out["xlsx"]).exists())
            self.assertIn("loadplan", Path(out["html"]).parts)

    def test_missing_size_is_one_line_only(self):
        with temp_dir() as d:
            self._world(d)
            boxes = d / "boxes.json"
            boxes.write_text(json.dumps({"lines": [{"no": 1, "box_mm": [600, 400, 400]}]}), encoding="utf-8")
            code, out = _cli(["load", "plan", "--data", str(d), "--shipment", SID, "--boxes", str(boxes),
                              "--pallet", "1200x800", "--pallet-height", "144", "--tare", "25", "--max-height", "1800",
                              "--as-of", "2026-12-17"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["pallets"], 8)
            self.assertEqual(sorted(u["no"] for u in out["unplanned"]), [2, 3])
            self.assertTrue(all(u["reason"] == "not planned: size missing" for u in out["unplanned"]))

    def test_bad_pallet_is_refused(self):
        with temp_dir() as d:
            self._world(d)
            code, out = _cli(["load", "plan", "--data", str(d), "--shipment", SID, "--pallet", "12x",
                              "--pallet-height", "144", "--tare", "25", "--max-height", "1800"])
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_INPUT_INVALID")


class Translated(unittest.TestCase):
    ENGLISH = ("does not fit on a pallet", "not planned", "places needed", "no pallet was planned", "payload", "tare ",
               "load height", "higher than")

    def _cells(self, sheet):
        return " | ".join(str(v) for v in sheets.expected(sheet).values())

    def _result(self):
        p = pallet()
        lines = g8_lines() + [loadplan.plan_line(4, (1300, 900, 300), 10, D(10), p),
                              loadplan.plan_line(5, (600, 400, 1700), 10, D(10), p),
                              loadplan.plan_line(6, None, 10, D(10), p), loadplan.plan_line(7, (600, 400, 300), 0, D(1), p)]
        eq = equipment()
        tiny = {"id": "tiny", "name": "tiny", "road": False, "inner_mm": [5896, 2350, 2390], "payload_kg": 3000}
        low = {"id": "low", "name": "low", "road": False, "inner_mm": [5896, 2350, 1500], "payload_kg": 9000}
        return loadplan.plan(lines, p, [eq["20dv"], tiny, low])

    def test_tr_and_ru_sheets_carry_no_english_reason_text(self):
        for lang in ("tr", "ru"):
            text = self._cells(loadplan.sheet(self._result(), "S", [lang], "2026-12-17")).lower()
            for phrase in self.ENGLISH:
                self.assertNotIn(phrase, text, (lang, phrase))
        en = self._cells(loadplan.sheet(self._result(), "S", ["en"], "2026-12-17"))
        self.assertIn("does not fit on a pallet: line 4 (", en)
        self.assertIn("not planned: size missing", en)

    def test_engine_returns_codes_and_figures(self):
        p = pallet()
        long = loadplan.plan_line(4, (1300, 900, 300), 10, D(10), p)
        self.assertEqual(long.reason, "too_long")
        self.assertEqual(long.reason_args["a"], 1300)
        self.assertEqual(loadplan.plan_line(6, None, 10, D(10), p).reason, "size_missing")
        f = loadplan.fit(20, p, equipment()["20dv"], D(100))
        self.assertEqual((f.needs, f.needs_args["needed"], f.needs_args["places"]), ("short", 20, 8))


if __name__ == "__main__":
    unittest.main()
