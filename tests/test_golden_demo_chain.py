"""Task 15 (Plan 3): the whole new chain on the fictional demo company, in-process and offline.

market fetch (Task 4's synthetic Comtrade fixtures, saved as fetches) -> market screen -> report market ->
lists indexed (Task 7's synthetic UN, OFAC and UK lists; the EU list is left out) -> buyer screen -> buyer masak ->
buyer report -> feasibility build. The landed input is the demo company's, run against the real UZ pack with a
synthetic CBU table, as in tests/test_golden_landed_demo.py.

Every figure below was worked out by hand before the run. ``today`` is fixed at 2026-12-11 throughout, and the
clock that ``buyer screen`` reads is fixed at 2026-12-11 09:00 UTC, the time the lists are indexed.

Market gate. The fixtures give UZ imports of HS 6302 for 2020-2025 (the six complete years before 2026-12-11) and
TR's 2025 exports to UZ. The screen is for HS 6302 (a prefix of 630221, 630251 and 630260), its reporter is UZ (the
landed input's destination), it is dated today (age 0 days, at most 400), and all five factors have a figure:
size 86.4, growth 71.1, origin position 65.0, fragmentation 65.0, price fit 29.5. Score: 69 (the Task 5 golden
case), at least 50. So the gate passes; no extra synthetic market fixture was needed.

Cost gate, rule CIP (cost parts goods, export clearance, main carriage, insurance):
    goods  1,200 x 11.90 = 14,280.00;  800 x 8.70 = 6,960.00;  600 x 9.05 = 5,430.00;  sum 26,670.00
    plus export clearance 150.00 + main carriage 1,050.00 + insurance 120.00 = 1,320.00
    cost   27,990.00 USD = 2,799,000 minor units (the figure tests/test_golden_feasibility.py pins)

Margin gate, at the demo buyer's prices (examples/demo-company/feasibility/buyer-prices.json, minor units):
    line 1   1,200 x 15.50 = 18,600.00   (1550)
    line 2     800 x 11.20 =  8,960.00   (1120)
    line 3     600 x 11.90 =  7,140.00   (1190)
    total                    34,700.00 = 3,470,000 minor units
    margin  (3,470,000 - 2,799,000) / 3,470,000 = 671,000 / 3,470,000 = 0.193371... -> 19.34 %, at least 18 %
    highest cost for 18 %: 3,470,000 x 0.82 = 2,845,400; cost gap 2,799,000 - 2,845,400 = -46,400 (room left)

Buyer gate. The demo buyer "Xayoliy Savdo MChJ" is on none of the synthetic lists, so UN, OFAC SDN and UK each say
"no match found in <list> dated <date>". The EU list is not indexed (no token), so it is "not checked". A MASAK
check is recorded (result none, checked today), so the EU list is the only list not checked. The findings file
proposes "proceed"; the engine caps it to "proceed with checks", and the feasibility buyer gate is "unknown".

Re-export gate: passes, because none of 630221, 630251 and 630260 is on the EU Common High Priority List shipped in
data/chpl.json.

Verdict: market pass, cost_complete pass, margin pass, re_export pass, buyer unknown -> "conditional".

Pilot (examples/demo-company/feasibility/pilot-input.json): line 1 only, 100 sets, groupage freight.
    cost   100 x 11.90 = 1,190.00 + 150.00 + 300.00 + 20.00 = 1,660.00 = 166,000 minor units
    price  unit = half-up(166,000 / 0.82 / 100) = half-up(2,024.39) = 2,024 -> 100 x 20.24 = 202,400
"""
import contextlib
import io
import json
import os
import shutil
import socket
import unittest
from datetime import datetime, timezone
from unittest import mock

from tests.helpers import ROOT, temp_dir
from tests.test_cmd_market import fake_download
from tests.test_golden_landed_demo import synthetic_cbu

from caravan import cli, cmd_buyer, fetch, lists, report

PLUGIN = ROOT / "plugins" / "caravan"
DEMO = PLUGIN / "examples" / "demo-company"
FEAS = DEMO / "feasibility"
UZ_PACK = PLUGIN / "packs" / "uz"
LISTS = ROOT / "tests" / "fixtures" / "lists"
LIST_FILES = {"un": "un.xml", "ofac": "ofac_sdn.xml", "uk": "uk.xml"}  # Task 7's synthetic lists; no EU file
TODAY = "2026-12-11"
NOW = datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)
BUYER = "Xayoliy Savdo MChJ"


class _Clock(datetime):
    """``datetime`` with ``now`` fixed at NOW, for the clock ``buyer screen`` reads."""

    @classmethod
    def now(cls, tz=None):
        return NOW if tz is not None else NOW.replace(tzinfo=None)


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


def read(path):
    with open(str(path), encoding="utf-8") as f:
        return json.load(f)


class GoldenDemoChainTest(unittest.TestCase):
    LANG = "en"  # the reports' language; tests/test_turkish_reports.py runs the same chain with "tr"

    @classmethod
    def setUpClass(cls):
        cls._stack = contextlib.ExitStack()
        try:
            cls._run_chain()
        except BaseException:
            cls._stack.close()
            raise

    @classmethod
    def tearDownClass(cls):
        cls._stack.close()

    @classmethod
    def _run_chain(cls):
        stack = cls._stack
        cls.tmp = stack.enter_context(temp_dir())
        cls.sockets = []

        def no_network(*args, **kwargs):
            cls.sockets.append(args)
            raise RuntimeError("the demo chain must not open a network connection")

        stack.enter_context(mock.patch.object(socket, "socket", no_network))
        stack.enter_context(mock.patch.object(socket, "getaddrinfo", no_network))
        stack.enter_context(mock.patch.object(fetch, "download", fake_download()))
        stack.enter_context(mock.patch("time.sleep"))
        stack.enter_context(mock.patch.dict("os.environ", {}, clear=False))
        os.environ.pop("COMTRADE_API_KEY", None)  # a key on this machine must not change the endpoint
        os.environ.pop("CARAVAN_EU_TOKEN", None)
        stack.enter_context(mock.patch.object(cmd_buyer, "datetime", _Clock))

        data = cls.data = cls.tmp / "caravan-data"
        data.mkdir()
        shutil.copytree(str(UZ_PACK), str(data / "packs" / "uz"))
        synthetic_cbu(cls.tmp / "cbu.json", "UZS")
        cls.step("fx", "import", "cbu", cls.tmp / "cbu.json")
        rates = sorted((data / "rates").glob("*.json"))
        assert len(rates) == 1, rates
        rates_file = rates[0].relative_to(data).as_posix()
        for src, name in ((DEMO / "landed-input.json", "demo-landed.json"), (FEAS / "pilot-input.json", "demo-pilot.json")):
            obj = read(src)
            assert obj["rates_file"] is None, src  # the demo files ship with no table
            obj["rates_file"] = rates_file
            (cls.tmp / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

        # market: fetch (synthetic fixtures through the patched download), screen, report
        cls.step("market", "fetch", "UZ", "6302", "--today", TODAY)
        cls.step("market", "fetch", "UZ", "6302", "--origin", "TR", "--years", "2025", "--today", TODAY)
        cls.screen = cls.step("market", "screen", "UZ", "6302", "--origin", "TR", "--today", TODAY)
        cls.market_out = cls.step("report", "market", cls.screen["report_file"], "--today", TODAY, "--lang", cls.LANG)

        # buyer: index three lists (never EU), screen, record a MASAK check, report
        for kind, name in LIST_FILES.items():
            lists.build_index(kind, LISTS / name, data, now=NOW, delete_raw=False)
        cls.buyer_screen = cls.step("buyer", "screen", BUYER, "--country", "UZ", "--hs", "630221,630251,630260")
        cls.masak = cls.step("buyer", "masak", BUYER, "--checked-on", TODAY, "--result", "none", "--today", TODAY)
        cls.buyer_out = cls.step("buyer", "report", BUYER, FEAS / "buyer-findings.json", "--today", TODAY,
                                 "--lang", cls.LANG)

        # feasibility
        cls.feas_out = cls.step("feasibility", "build", "--landed", cls.tmp / "demo-landed.json", "--rule", "CIP",
                                "--margin", "18", "--market", cls.screen["report_file"],
                                "--buyer", cls.buyer_out["files"][2], "--buyer-prices", FEAS / "buyer-prices.json",
                                "--pilot", cls.tmp / "demo-pilot.json", "--today", TODAY, "--lang", cls.LANG)

    @classmethod
    def step(cls, *argv):
        code, out = run_cli("--data", cls.data, *argv)
        assert code == 0, (argv, out)
        return out

    # ------------------------------------------------------------------ the chain ran offline
    def test_no_network(self):
        self.assertEqual(self.sockets, [])
        for name in LIST_FILES.values():  # indexing never deletes a file it was given
            self.assertTrue((LISTS / name).is_file())

    def test_every_report_passes_the_check(self):
        for out in (self.market_out, self.buyer_out, self.feas_out):
            self.assertEqual(len(out["files"]), 3, out)
            rep = read([f for f in out["files"] if f.endswith(".json")][0])
            self.assertEqual(report.check(rep), [], rep["kind"])

    # ------------------------------------------------------------------ market
    def test_market_screen_matches_the_deal(self):
        s = self.screen
        self.assertEqual((s["reporter"], s["origin"], s["hs"], s["date"]), ("UZ", "TR", "6302", TODAY))
        self.assertEqual(s["years"], [2020, 2021, 2022, 2023, 2024, 2025])
        self.assertEqual(s["score"]["score"], 69)
        factors = s["score"]["factors"]
        self.assertEqual(sorted(factors), sorted(["size", "growth", "origin_position", "fragmentation", "price_fit"]))
        self.assertEqual({k: (f["points"], f["missing"]) for k, f in factors.items()},
                         {"size": ("86.4", False), "growth": ("71.1", False), "origin_position": ("65.0", False),
                          "fragmentation": ("65.0", False), "price_fit": ("29.5", False)})
        self.assertEqual(s["gaps"], [])
        self.assertEqual(self.market_out["score"], 69)

    # ------------------------------------------------------------------ buyer
    def test_buyer_screen_wording(self):
        rows = {r["list"]: r for r in self.buyer_screen["lists"]}
        self.assertEqual(sorted(rows), ["eu", "ofac", "uk", "un"])
        self.assertEqual(rows["ofac"]["list_name"], "OFAC SDN")
        for kind in ("un", "ofac", "uk"):
            self.assertEqual(rows[kind]["hits"], [], kind)
        self.assertEqual(rows["un"]["result"],
                         "no match found in UN Security Council Consolidated List dated 2026-12-10")
        self.assertEqual(rows["ofac"]["result"], "no match found in OFAC SDN dated 2026-12-09")
        # the synthetic UK list gives no date of its own, so the engine names the day it was indexed
        self.assertEqual(rows["uk"]["result"],
                         "no match found in UK Sanctions List dated retrieved 2026-12-11 (no source date given)")
        self.assertEqual(rows["eu"]["status"], "not checked: list not fetched (needs your own EU token)")
        self.assertNotIn("result", rows["eu"])
        self.assertEqual(self.buyer_screen["chpl"], [])
        self.assertFalse(self.buyer_screen["namesake_warning"])

    def test_buyer_report_caps_the_proposed_proceed(self):
        out = self.buyer_out
        self.assertEqual(out["list_status"], {
            "un": "checked 2026-12-10", "ofac": "checked 2026-12-09", "uk": "checked retrieved 2026-12-11",
            "eu": "not checked: list not fetched (needs your own EU token)", "national": "checked 2026-12-11"})
        self.assertEqual(out["verdict"], "proceed with checks")
        self.assertEqual(out["verdict_basis"], {"proposed": "proceed", "final": "proceed with checks",
                                                "rule": "capped to proceed with checks: not checked: eu"})
        self.assertEqual(out["unresolved"], [])
        self.assertEqual(out["warnings"], [])

    def test_findings_file_is_the_documented_shape(self):
        f = read(FEAS / "buyer-findings.json")
        self.assertEqual(f["verdict"], "proceed")
        self.assertEqual([x["tier"] for x in f["findings"]], ["VERIFIED", "MEDIUM", "LOW", "DATA GAP"])
        for x in f["findings"]:
            self.assertTrue(x["source"].strip(), x)
            self.assertEqual(x["date"], TODAY, x)
        self.assertEqual(f["resolutions"], [])  # no hit to resolve
        self.assertIn(BUYER, f["summary"])

    # ------------------------------------------------------------------ feasibility
    def feasibility(self):
        rep = read(self.feas_out["files"][2])
        return rep, rep["feasibility"]

    def test_feasibility_verdict_and_gates(self):
        rep, res = self.feasibility()
        self.assertEqual(self.feas_out["verdict"], "conditional")
        self.assertEqual(rep["verdict"], "conditional")
        self.assertEqual(self.feas_out["gates"], {"market": "pass", "cost_complete": "pass", "margin": "pass",
                                                  "buyer": "unknown", "re_export": "pass"})
        g = res["gates"]
        self.assertEqual(g["market"]["reason"], "Market score 69, and every factor has a figure.")
        self.assertEqual(g["cost_complete"]["reason"], "Every cost part under CIP is known.")
        self.assertEqual(g["margin"]["reason"], "The margin at the buyer's price is 19.34 %, at or above the 18 % target.")
        self.assertEqual(g["re_export"]["reason"], "No line falls under the EU Common High Priority List.")
        # the EU list is the only reason the buyer gate is unknown
        self.assertEqual(g["buyer"]["lists"], ["eu"])
        self.assertEqual(g["buyer"]["reason"],
                         "These lists are not checked: eu. The buyer check says proceed with checks.")
        # the buyer report is tied to the deal: the buyer's name and country (UZ, the destination) are carried over
        self.assertEqual(res["buyer"], {"verdict": "proceed with checks", "date": TODAY, "name": BUYER, "country": "UZ"})
        self.assertIn("Buyer: %s (UZ). The buyer check dated %s says proceed with checks." % (BUYER, TODAY),
                      [i["text"] for i in rep["sections"][1]["items"]])
        self.assertEqual(res["market"], {"score": 69, "date": TODAY, "retrieved": TODAY})

    def test_feasibility_figures_equal_the_hand_figures(self):
        _, res = self.feasibility()
        base = res["scenarios"][0]
        self.assertEqual((base["key"], base["complete"], base["cost"]), ("base", True, 2799000))
        self.assertEqual(read(FEAS / "buyer-prices.json"), {"1": 1550, "2": 1120, "3": 1190})
        wb = res["worked_back"]
        self.assertEqual([(x["no"], x["unit_price"], x["price"]) for x in wb["lines"]],
                         [(1, 1550, 1860000), (2, 1120, 896000), (3, 1190, 714000)])
        self.assertEqual((wb["price"], wb["cost"], wb["margin"]), (3470000, 2799000, "19.34"))
        self.assertEqual((wb["max_cost_for_target"], wb["cost_gap"], wb["meets_target"]), (2845400, -46400, True))
        pilot = res["pilot"]
        self.assertEqual((pilot["complete"], pilot["cost"], pilot["price"]), (True, 166000, 202400))
        self.assertEqual(pilot["lines"], [{"no": 1, "unit_price": 2024}])


if __name__ == "__main__":
    unittest.main()
