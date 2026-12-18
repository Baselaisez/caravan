"""Task 11 (Plan 3): golden figures for the feasibility study, worked by hand from the Plan 2 zz landed fixture
(rule CIP, margin 18) and the buyer prices 1500, 1080 and 1150 for quantities 1200, 800 and 600; and the command."""
import contextlib
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal

from tests.helpers import ROOT, temp_dir
from tests.test_cmd_market import import_all, screen as market_screen

from caravan import cli, feasibility, report

FIX = ROOT / "tests" / "fixtures"
PACKS = FIX / "packs"
TODAY = date(2026, 12, 6)


def load_input():
    return json.loads((FIX / "landed" / "zz-demo.json").read_text(encoding="utf-8"))


def cli_run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


class Golden(unittest.TestCase):
    def test_golden_base_and_worked_back(self):
        with temp_dir() as tmp:
            out = feasibility.build(load_input(), "CIP", Decimal("18"), TODAY, None, None,
                                    {1: 1500, 2: 1080, 3: 1150}, None, tmp, [PACKS])
        base = out["scenarios"][0]
        self.assertEqual(base["key"], "base")
        self.assertEqual((base["cost"], base["price"]), (2799000, 3413200))
        self.assertEqual([x["unit_price"] for x in base["lines"]], [1525, 1103, 1168])
        wb = out["worked_back"]
        self.assertEqual(wb["price"], 3354000)
        self.assertEqual(wb["margin"], "16.55")
        self.assertEqual([x["margin"] for x in wb["lines"]], ["16.61", "16.26", "16.74"])
        self.assertEqual(wb["max_cost_for_target"], 2750280)
        self.assertEqual(wb["cost_gap"], 48720)
        self.assertEqual(out["gates"]["margin"]["status"], "fail")
        self.assertEqual(out["verdict"], "no-go")


class Command(unittest.TestCase):
    def workspace(self, tmp):
        data = tmp / "caravan-data"
        data.mkdir()
        shutil.copytree(str(PACKS / "zz"), str(data / "packs" / "zz"))
        (tmp / "Zz Demo.json").write_text(json.dumps(load_input()), encoding="utf-8")
        return data

    def build(self, tmp, data, *extra, margin="18"):
        return cli_run("--data", data, "feasibility", "build", "--landed", tmp / "Zz Demo.json", "--rule", "CIP",
                       "--margin", margin, "--today", "2026-12-06", *extra)

    def test_writes_three_files_and_nothing_on_error(self):
        with temp_dir() as tmp:
            data = self.workspace(tmp)
            (tmp / "prices.json").write_text(json.dumps({"1": 1500, "2": 1080, "3": 1150}), encoding="utf-8")
            code, out = self.build(tmp, data, "--buyer-prices", tmp / "prices.json", "--lang", "tr")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["verdict"], "no-go")
            names = sorted(p.name for p in (data / "reports").iterdir())
            self.assertEqual(names, ["feasibility-zz-demo-2026-12-06.html", "feasibility-zz-demo-2026-12-06.json",
                                     "feasibility-zz-demo-2026-12-06.md"])
            rep = json.loads((data / "reports" / names[1]).read_text(encoding="utf-8"))
            self.assertEqual(report.check(rep), [])
            self.assertEqual(rep["lang"], "tr")
            shutil.rmtree(str(data / "reports"))
            for margin in ("100", "-1", "abc", "NaN"):
                code, out = self.build(tmp, data, margin=margin)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), margin)
            (tmp / "prices.json").write_text(json.dumps({"1": 1500, "2": 1080}), encoding="utf-8")
            code, out = self.build(tmp, data, "--buyer-prices", tmp / "prices.json")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BUYER_PRICES_INVALID"))
            (tmp / "prices.json").write_text("{not json", encoding="utf-8")
            code, out = self.build(tmp, data, "--buyer-prices", tmp / "prices.json")
            self.assertEqual(code, 2)
            code, out = self.build(tmp, data, "--market", tmp / "missing.json")
            self.assertEqual(code, 2)
            (tmp / "b.json").write_text(json.dumps({"kind": "buyer"}), encoding="utf-8")
            code, out = self.build(tmp, data, "--buyer", tmp / "b.json")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BUYER_REPORT_INVALID"))
            code, out = cli_run("--data", data, "feasibility", "build", "--landed", tmp / "Zz Demo.json", "--rule",
                                "cif", "--margin", "18", "--today", "2026-12-06")
            self.assertEqual(code, 2)
            self.assertFalse((data / "reports").exists())

    def test_real_market_screen_and_pilot(self):
        with temp_dir() as tmp:
            data = self.workspace(tmp)
            import_all(data)
            code, screen = market_screen(data, "--price-usd-per-kg", "5.2")
            self.assertEqual(code, 0, screen)
            (tmp / "screen.json").write_text(json.dumps(screen), encoding="utf-8")
            pilot = load_input()
            pilot["lines"] = pilot["lines"][:1]
            pilot["lines"][0].update(qty="100", net_kg="160", gross_kg="170", boxes=10)
            (tmp / "pilot.json").write_text(json.dumps(pilot), encoding="utf-8")
            code, out = self.build(tmp, data, "--market", tmp / "screen.json", "--pilot", tmp / "pilot.json")
            self.assertEqual(code, 0, out)
            # the screen is for UZ and dated 2026-12-11, the deal goes to ZZ and today is 2026-12-06: unknown
            self.assertEqual(out["gates"]["market"], "unknown")
            self.assertEqual(out["verdict"], "conditional")


if __name__ == "__main__":
    unittest.main()
