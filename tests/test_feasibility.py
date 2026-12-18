"""Task 11 (Plan 3): feasibility. The landed and pricing engines are the oracle; these tests check the wiring, the
gates, the verdict and the report."""
import copy
import json
import unittest
from datetime import date, timedelta
from decimal import Decimal

from tests.helpers import ROOT, temp_dir

from caravan import feasibility, landed, pricing, report

FIX = ROOT / "tests" / "fixtures"
PACKS = FIX / "packs"
TODAY = date(2026, 12, 6)
MARGIN = Decimal("18")
FIVE = ("un", "ofac", "eu", "uk", "national")


def load_input():
    return json.loads((FIX / "landed" / "zz-demo.json").read_text(encoding="utf-8"))


def market(score=62, missing=(), date_=None, **over):
    factors = {k: {"points": "10.0", "weight": "20", "input": "1", "missing": k in missing}
               for k in ("size", "growth", "origin_position", "fragmentation", "price_fit")}
    m = {"reporter": "ZZ", "origin": "TR", "hs": "6302", "date": date_ or TODAY.isoformat(),
         "sources": [{"retrieved_at": "2026-12-01T10:00:00+00:00"}], "figures": {"latest_year": 2025},
         "score": {"score": score, "verdict": "conditional", "factors": factors}}
    m.update(over)
    return m


def buyer(verdict="proceed", status=None, when=None, **over):
    st = {k: "checked 2026-12-05" for k in FIVE}
    st.update(status or {})
    sections = [{"key": k, "items": []} for k in report.SECTION_KEYS]
    sections[0]["items"].append({"text": "x"})
    rep = {"kind": "buyer", "lang": "en", "title": "Check: Vymyshlennaya Kompaniya", "date": when or "2026-12-05",
           "verdict": verdict, "sections": sections, "list_status": st,
           "buyer": {"name": "Vymyshlennaya Kompaniya", "country": "ZZ", "folder": "vymyshlennaya-kompaniya",
                     "screened_at": (when or "2026-12-05") + "T09:00:00Z"}}
    rep.update(over)
    return rep


def run(landed_input=None, rule="CIP", margin=MARGIN, mk=None, by=None, prices=None, pilot=None, roots=None):
    with temp_dir() as tmp:
        return feasibility.build(landed_input or load_input(), rule, margin, TODAY, mk, by, prices, pilot, tmp,
                                 roots or [PACKS])


def direct(data, rule="CIP", margin=MARGIN):
    with temp_dir() as tmp:
        res = landed.compute(data, TODAY, data_dir=tmp, roots=[PACKS])
    return pricing.quote(res, rule, margin)


GOOD = {1: 1500, 2: 1080, 3: 1150}


class Scenarios(unittest.TestCase):
    def test_scenarios_match_direct_runs(self):
        out = run()
        by_key = {s["key"]: s for s in out["scenarios"]}
        self.assertEqual(list(by_key), ["base", "freight_plus_20", "volume_half"])
        data = load_input()
        freight = copy.deepcopy(data)
        freight["costs"]["main_carriage"] = "1260.00"
        half = copy.deepcopy(data)
        for ln in half["lines"]:
            ln["qty"] = str(int(ln["qty"]) // 2)
            ln["net_kg"] = str(int(ln["net_kg"]) // 2)
            ln["gross_kg"] = str(int(ln["gross_kg"]) // 2)
            ln["boxes"] //= 2
        for key, inp in (("base", data), ("freight_plus_20", freight), ("volume_half", half)):
            q = direct(inp)
            s = by_key[key]
            self.assertTrue(s["complete"], key)
            self.assertEqual((s["cost"], s["price"]), (q["totals"]["cost"], q["totals"]["price"]), key)
            self.assertEqual([x["unit_price"] for x in s["lines"]], [x["unit_price"] for x in q["lines"]], key)
        self.assertGreater(by_key["freight_plus_20"]["cost"], by_key["base"]["cost"])

    def test_freight_rounds_half_up_to_the_minor_unit(self):
        data = load_input()
        data["costs"]["main_carriage"] = "0.05"  # 0.05 * 1.2 = 0.06
        data["costs"]["insurance"] = "0.00"
        s = {x["key"]: x for x in run(data)["scenarios"]}["freight_plus_20"]
        want = copy.deepcopy(data)
        want["costs"]["main_carriage"] = "0.06"
        self.assertEqual(s["cost"], direct(want)["totals"]["cost"])
        data["costs"]["main_carriage"] = "0.125"  # not a minor-unit amount: the input is refused by landed
        with self.assertRaises(landed.LandedError):
            run(data)

    def test_halving_rounds_half_up(self):
        data = load_input()
        data["lines"][0]["qty"] = "1201"  # 600.5 -> 601
        data["lines"][0]["boxes"] = 121  # 60.5 -> 61
        data["lines"][0]["net_kg"] = "1921"  # weights are halved exactly: 960.5
        data["lines"][1]["net_kg"] = "1.5"  # 0.75, one decimal more
        s = {x["key"]: x for x in run(data)["scenarios"]}["volume_half"]
        want = copy.deepcopy(data)
        want["lines"][0].update(qty="601", boxes=61, net_kg="960.5", gross_kg="1020")
        want["lines"][1].update(net_kg="0.75")
        for ln in want["lines"][1:]:
            ln.update(qty=str(int(ln["qty"]) // 2), gross_kg=str(int(ln["gross_kg"]) // 2), boxes=ln["boxes"] // 2)
        want["lines"][2]["net_kg"] = "420"
        self.assertEqual(s["price"], direct(want)["totals"]["price"])
        spec = [x for x in feasibility.scenario_defs() if x["key"] == "volume_half"][0]
        got = feasibility._change(data, spec)["lines"]
        self.assertEqual([ln["net_kg"] for ln in got], ["960.5", "0.75", "420"])

    def test_input_is_not_mutated(self):
        data = load_input()
        before = copy.deepcopy(data)
        pilot = load_input()
        pilot_before = copy.deepcopy(pilot)
        run(data, pilot=pilot, prices=GOOD)
        self.assertEqual(data, before)
        self.assertEqual(pilot, pilot_before)

    def test_quote_error_caught(self):
        data = load_input()
        data["costs"]["main_carriage"] = None
        out = run(data)
        for s in out["scenarios"]:
            self.assertFalse(s["complete"], s["key"])
            self.assertIsNone(s["price"])
            self.assertTrue(s["items"])
            self.assertEqual(s["items"][0]["code"], "E_COST_MISSING")

    def test_bad_rule_and_margin_raise_quote_error(self):
        with self.assertRaises(pricing.QuoteError):
            run(rule="cif")
        with self.assertRaises(pricing.QuoteError):
            run(margin=Decimal("100"))


class Gates(unittest.TestCase):
    def all_pass(self, **kw):
        args = dict(mk=market(), by=buyer(), prices=GOOD)
        args.update(kw)
        return run(**args)

    def test_incomplete_landed_gate_unknown(self):
        data = load_input()
        data["costs"]["main_carriage"] = None
        out = run(data, mk=market(), by=buyer(), prices=GOOD)
        g = out["gates"]["cost_complete"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("main_carriage", g["missing"])
        self.assertEqual(out["gates"]["margin"]["status"], "unknown")
        self.assertEqual(out["verdict"], "conditional")

    def test_market_gate(self):
        self.assertEqual(self.all_pass()["gates"]["market"]["status"], "pass")
        self.assertEqual(run(mk=market(score=49))["gates"]["market"]["status"], "fail")
        self.assertEqual(run(mk=market(score=50))["gates"]["market"]["status"], "pass")
        self.assertEqual(run()["gates"]["market"]["status"], "unknown")

    def test_market_missing_factor_unknown(self):
        g = run(mk=market(score=70, missing=("growth",)))["gates"]["market"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("growth", g["reason"])
        nopts = market()
        nopts["score"]["factors"]["size"]["points"] = None
        self.assertEqual(run(mk=nopts)["gates"]["market"]["status"], "unknown")

    def test_market_old_screen_unknown(self):
        old = (TODAY - timedelta(days=401)).isoformat()
        edge = (TODAY - timedelta(days=400)).isoformat()
        self.assertEqual(run(mk=market(date_=old))["gates"]["market"]["status"], "unknown")
        self.assertEqual(run(mk=market(date_=edge))["gates"]["market"]["status"], "pass")

    def test_market_absent_factors_unknown(self):
        full = market(score=70)
        none = market(score=70)
        none["score"]["factors"] = {}
        one = market(score=70)
        del one["score"]["factors"]["price_fit"]
        self.assertEqual(run(mk=full)["gates"]["market"]["status"], "pass")
        for mk, absent in ((none, "size"), (one, "price_fit")):
            out = run(mk=mk, by=buyer(), prices={1: 1600, 2: 1200, 3: 1300})
            g = out["gates"]["market"]
            self.assertEqual(g["status"], "unknown")
            self.assertIn(absent, g["factors"])
            self.assertEqual(out["verdict"], "conditional")
        self.assertEqual(len(run(mk=none)["gates"]["market"]["factors"]), 5)

    def test_market_for_another_product_or_market_unknown(self):
        for over in ({"hs": "6109"}, {"reporter": "UZ"}, {"hs": None}):
            g = run(mk=market(**over))["gates"]["market"]
            self.assertEqual(g["status"], "unknown", over)
            self.assertIn("market screen is for another product/market", g["reason"])
        ok = run(mk=market(hs="63", reporter="zz"))["gates"]["market"]
        self.assertEqual(ok["status"], "pass")

    def test_market_hs_must_cover_every_line(self):
        """Touch-ups A4a: the screen's HS is a prefix of every line's HS, or the gate is unknown and names the lines."""
        data = load_input()
        data["lines"][1]["hs_code"] = "630399"
        g = run(data, mk=market())["gates"]["market"]
        self.assertEqual(g["status"], "unknown")
        self.assertEqual(g["lines"], [2])
        self.assertIn("line(s) 2", g["reason"])
        self.assertNotIn("1", g["reason"].replace("HS 6302", ""))
        self.assertEqual(run(data, mk=market(hs="63"))["gates"]["market"]["status"], "pass")
        for short in ("6", "", "x"):  # fewer than two digits never covers a line
            g = run(mk=market(hs=short))["gates"]["market"]
            self.assertEqual(g["status"], "unknown", short)

    def test_market_data_older_than_three_years_unknown(self):
        """Touch-ups A4b: the screen's latest_year must be at least today's year - 3 (2023 on 2026-12-06)."""
        self.assertEqual(run(mk=market(figures={"latest_year": 2023}))["gates"]["market"]["status"], "pass")
        g = run(mk=market(figures={"latest_year": 2022}))["gates"]["market"]
        self.assertEqual(g["status"], "unknown")
        self.assertEqual(g["reason"], "The market data ends in 2022, more than three years before 2026; run the screen "
                                      "again with newer data.")
        for figs in ({}, {"latest_year": None}, {"latest_year": "2025"}, None, [2025]):
            g = run(mk=market(figures=figs))["gates"]["market"]
            self.assertEqual(g["status"], "unknown", figs)

    def test_market_other_never_prints_none(self):
        """Touch-ups A4c."""
        g = run(mk=market(hs=None))["gates"]["market"]
        self.assertIn("(screen: no HS code, ZZ)", g["reason"])
        g = run(mk=market(reporter=None, hs=None))["gates"]["market"]
        self.assertIn("(screen: no HS code, no reporter)", g["reason"])
        g = run(mk=market(reporter="UZ"))["gates"]["market"]
        self.assertIn("(screen: HS 6302, UZ)", g["reason"])
        for over in ({"hs": None}, {"reporter": None}, {"hs": None, "reporter": None}):
            g = run(mk=market(**over))["gates"]["market"]
            self.assertNotIn("None", g["reason"], over)
            self.assertNotIn("None", feasibility.reason_text(g, "tr"), over)

    def test_market_malformed_refused(self):
        for bad in ({}, market(score=None), market(date_="soon"), market(score="62")):
            with self.assertRaises(feasibility.FeasibilityError) as cm:
                run(mk=bad)
            self.assertEqual(cm.exception.code, "E_MARKET_INVALID")

    def test_buyer_gate(self):
        self.assertEqual(self.all_pass()["gates"]["buyer"]["status"], "pass")
        self.assertEqual(run(by=buyer("stop"))["gates"]["buyer"]["status"], "fail")
        self.assertEqual(run(by=buyer("proceed with checks"))["gates"]["buyer"]["status"], "unknown")
        self.assertEqual(run()["gates"]["buyer"]["status"], "unknown")

    def test_buyer_not_checked_unknown(self):
        by = buyer("proceed with checks", {"national": "not checked"})
        g = run(by=by)["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("national", g["reason"])
        by = buyer("proceed")
        by["list_status"]["eu"] = "not checked"
        with self.assertRaises(feasibility.FeasibilityError):  # report.check refuses proceed with an unchecked list
            run(by=by)

    def test_buyer_older_than_seven_days_unknown(self):
        week = (TODAY - timedelta(days=7)).isoformat()
        older = (TODAY - timedelta(days=8)).isoformat()
        self.assertEqual(run(by=buyer(when=week))["gates"]["buyer"]["status"], "pass")
        g = run(by=buyer(when=older))["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("run it again", g["reason"])

    def test_stacked_windows_age_from_the_oldest_date(self):
        """Final review, Important 3: screen and national-list check on 12-01, report on 12-08, feasibility on 12-15."""
        by = buyer(when="2026-12-08", status={"national": "checked 2026-12-01"})
        by["buyer"]["screened_at"] = "2026-12-01T09:00:00Z"
        with temp_dir() as tmp:
            g = feasibility.build(load_input(), "CIP", MARGIN, date(2026, 12, 15), market(date_="2026-12-15"), by,
                                  GOOD, None, tmp, [PACKS])["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("screen", g["reason"])
        self.assertIn("2026-12-01", g["reason"])
        self.assertIn("national-list check", g["reason"])

    def test_each_old_date_names_itself(self):
        today = TODAY.isoformat()
        old = (TODAY - timedelta(days=8)).isoformat()
        by = buyer(when=today, status={"national": "checked " + old})
        g = run(by=by)["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("national-list check", g["reason"])
        self.assertIn(old, g["reason"])
        by = buyer(when=today)
        by["buyer"]["screened_at"] = old + "T09:00:00Z"
        g = run(by=by)["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("list screen", g["reason"])
        for bad_screen, bad_national in (("soon", None), (None, "checked someday"), (5, None)):
            by = buyer(when=today)
            if bad_screen is not None:
                by["buyer"]["screened_at"] = bad_screen
            if bad_national is not None:
                by["list_status"]["national"] = bad_national
            g = run(by=by)["gates"]["buyer"]
            self.assertEqual(g["status"], "unknown", (bad_screen, bad_national))
        # all three within the week: pass
        week = (TODAY - timedelta(days=7)).isoformat()
        by = buyer(when=week, status={"national": "checked " + week})
        self.assertEqual(run(by=by)["gates"]["buyer"]["status"], "pass")

    def test_buyer_report_without_a_screen_date_unknown(self):
        """Touch-ups A8: a buyer report that records neither screened_on nor screened_at is unknown, not skipped."""
        by = buyer()
        del by["buyer"]["screened_at"]
        g = run(by=by)["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("screen date not recorded", g["reason"])
        by = buyer()
        by["buyer"]["screened_on"] = "2026-12-05"
        del by["buyer"]["screened_at"]
        self.assertEqual(run(by=by)["gates"]["buyer"]["status"], "pass")

    def test_buyer_gate_compares_the_local_screen_day(self):
        """Touch-ups A5: screened_on (local day) wins over screened_at (UTC)."""
        by = buyer(when="2026-12-06")
        by["buyer"]["screened_at"] = "2026-12-07T04:30:00Z"  # 23:30 on 12-06 at UTC-5
        by["buyer"]["screened_on"] = "2026-12-06"
        self.assertEqual(run(by=by)["gates"]["buyer"]["status"], "pass")
        del by["buyer"]["screened_on"]  # an older file: the UTC date, which is after today here
        self.assertEqual(run(by=by)["gates"]["buyer"]["status"], "unknown")

    def test_buyer_report_for_another_country_unknown(self):
        """Final review, Important 4: the buyer report is tied to the deal by the buyer's country."""
        by = buyer()
        by["buyer"]["country"] = "KZ"
        g = run(by=by)["gates"]["buyer"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("another country", g["reason"])
        by["buyer"]["country"] = "zz"  # casefolded
        self.assertEqual(run(by=by)["gates"]["buyer"]["status"], "pass")

    def test_buyer_country_missing_unknown(self):
        for change in (lambda b: b["buyer"].pop("country"), lambda b: b["buyer"].update(country=""),
                       lambda b: b["buyer"].update(country=None), lambda b: b.pop("buyer")):
            by = buyer()
            change(by)
            g = run(by=by)["gates"]["buyer"]
            self.assertEqual(g["status"], "unknown")
            self.assertIn("country not recorded", g["reason"])

    def test_buyer_name_and_country_in_result_and_report(self):
        out = run(mk=market(), by=buyer(), prices=GOOD)
        self.assertEqual(out["buyer"], {"verdict": "proceed", "date": "2026-12-05", "name": "Vymyshlennaya Kompaniya",
                                        "country": "ZZ"})
        for lang in ("en", "tr"):
            rep = feasibility.make_report(out, lang, "in.json")
            text = json.dumps(rep["sections"][:2], ensure_ascii=False)
            self.assertIn("Vymyshlennaya Kompaniya", text, lang)
            self.assertIn("ZZ", text, lang)
            self.assertEqual(report.check(rep), [], lang)

    def test_buyer_impossible_date_refused(self):
        for when in ("2026-02-30", "2026-13-01"):
            with self.assertRaises(feasibility.FeasibilityError) as cm:
                run(by=buyer(when=when))
            self.assertEqual(cm.exception.code, "E_BUYER_REPORT_INVALID")

    def test_buyer_report_invalid(self):
        broken = buyer()
        del broken["list_status"]["uk"]
        for bad in ({"kind": "buyer"}, broken, buyer(kind="market"), market()):
            with self.assertRaises(feasibility.FeasibilityError) as cm:
                run(by=bad)
            self.assertEqual(cm.exception.code, "E_BUYER_REPORT_INVALID")

    def test_no_buyer_price_conditional(self):
        out = self.all_pass(prices=None)
        st = {k: g["status"] for k, g in out["gates"].items()}
        self.assertEqual(st, {"market": "pass", "cost_complete": "pass", "margin": "unknown", "buyer": "pass",
                              "re_export": "pass"})
        self.assertEqual(out["verdict"], "conditional")
        self.assertIsNone(out["worked_back"])

    def test_all_pass_is_go(self):
        out = self.all_pass(prices={1: 1600, 2: 1200, 3: 1300})
        self.assertEqual(out["gates"]["margin"]["status"], "pass")
        self.assertEqual(out["verdict"], "go")

    def test_any_fail_is_no_go(self):
        self.assertEqual(self.all_pass(by=buyer("stop"), prices={1: 1600, 2: 1200, 3: 1300})["verdict"], "no-go")
        self.assertEqual(self.all_pass(mk=market(score=10))["verdict"], "no-go")

    def test_chpl_gate_unknown(self):
        data = load_input()
        data["lines"][1]["hs_code"] = "854231"
        g = run(data, mk=market(), by=buyer(), prices=GOOD)["gates"]["re_export"]
        self.assertEqual(g["status"], "unknown")
        self.assertIn("specialist check", g["reason"])
        self.assertIn("2", g["reason"])

    def test_malformed_hs_gate_unknown_not_skipped(self):
        res = {"lines": [{"no": 1, "hs_code": "630221"}, {"no": 2, "hs_code": "63026"}, {"no": 3, "hs_code": None}]}
        g = feasibility._re_export_gate(res)
        self.assertEqual(g["status"], "unknown")
        self.assertEqual(g["bad_lines"], [2, 3])
        self.assertIn("specialist check", g["reason"])


class WorkedBack(unittest.TestCase):
    def test_partial_and_bad_prices_refused(self):
        for bad in ({1: 1500, 2: 1080}, {1: 1500, 2: 1080, 3: 1150, 4: 5}, {1: 1500.0, 2: 1080, 3: 1150},
                    {1: True, 2: 1080, 3: 1150}, {1: -1, 2: 1080, 3: 1150}, {1: 0, 2: 1080, 3: 1150},
                    {"1": 1500, 2: 1080, 3: 1150}):
            with self.assertRaises(feasibility.FeasibilityError) as cm:
                run(prices=bad)
            self.assertEqual(cm.exception.code, "E_BUYER_PRICES_INVALID", bad)

    def test_prices_json(self):
        self.assertEqual(feasibility.parse_buyer_prices({"1": 1, "2": 5}), {1: 1, 2: 5})
        for bad in ([], {"a": 1}, {"1": 1.5}, {"1": True}, {"1": "5"}, {"0": 5}, {"01": 5}, {"1": -2}, {}):
            with self.assertRaises(feasibility.FeasibilityError, msg=repr(bad)) as cm:
                feasibility.parse_buyer_prices(bad)
            self.assertEqual(cm.exception.code, "E_BUYER_PRICES_INVALID")

    def test_zero_price_total_refused(self):
        data = load_input()
        for ln in data["lines"]:
            ln["qty"] = "0.000000001"
        with self.assertRaises(feasibility.FeasibilityError) as cm:
            run(data, prices=GOOD)
        self.assertEqual(cm.exception.code, "E_BUYER_PRICES_INVALID")

    def test_incomplete_cost_no_margin(self):
        data = load_input()
        data["costs"]["main_carriage"] = None
        wb = run(data, prices=GOOD)["worked_back"]
        self.assertEqual(wb["price"], 3354000)
        self.assertIsNone(wb["margin"])


class Pilot(unittest.TestCase):
    def test_pilot_errors_name_the_pilot_input(self):
        """Final review, Minor 9: an error in the pilot input says it comes from the pilot input, not the deal's."""
        for change in ({"lines": []}, {"currency": "XXX"}):
            pilot = load_input()
            pilot.update(change)
            with self.assertRaises(landed.LandedError) as ctx:
                run(pilot=pilot)
            msgs = [i.message for i in ctx.exception.issues]
            self.assertTrue(msgs and all(m.startswith("pilot input (--pilot): ") for m in msgs), msgs)
            self.assertTrue(str(ctx.exception).startswith("pilot input (--pilot): "))
        bad = load_input()
        bad["lines"] = []
        with self.assertRaises(landed.LandedError) as ctx:  # the deal's own input is not relabelled
            run(landed_input=bad)
        self.assertFalse(ctx.exception.issues[0].message.startswith("pilot input"))

    def test_pilot_priced_at_target_margin(self):
        pilot = load_input()
        pilot["lines"] = pilot["lines"][:1]
        pilot["lines"][0].update(qty="100", net_kg="160", gross_kg="170", boxes=10)
        out = run(pilot=pilot)
        want = direct(pilot)
        self.assertTrue(out["pilot"]["complete"])
        self.assertEqual(out["pilot"]["price"], want["totals"]["price"])
        self.assertEqual(out["pilot"]["cost"], want["totals"]["cost"])

    def test_no_pilot_says_so(self):
        out = run()
        self.assertIsNone(out["pilot"])
        rep = feasibility.make_report(out, "en", "landed.json")
        limits = " ".join(i["text"] for i in rep["sections"][4]["items"])
        self.assertIn("no pilot proposal: give a pilot lot to get one", limits)


class ReportTests(unittest.TestCase):
    def rep(self, lang="en", **kw):
        out = run(mk=market(score=70, missing=("growth",)), by=buyer("proceed with checks"), prices=GOOD, **kw)
        return out, feasibility.make_report(out, lang, "landed.json", "prices.json", "pilot.json")

    def test_report_has_disclaimer_and_verdict_first(self):
        for lang in ("en", "tr"):
            out, rep = self.rep(lang)
            self.assertEqual(report.check(rep), [], lang)
            self.assertEqual(rep["kind"], "feasibility")
            self.assertEqual(rep["verdict"], out["verdict"])
            md = report.render_markdown(rep)
            self.assertLess(md.index(report.texts(lang)["label_verdict"]), md.index("## " + report.texts(lang)["section_summary"]))
            self.assertIn(report._verdict_label(rep), md.split("## ")[1])  # the first section opens with the verdict
            self.assertTrue(rep["sections"][0]["items"][0]["text"].startswith(report._verdict_label(rep)))
            limits = " ".join(i["text"] for i in rep["sections"][4]["items"])
            self.assertIn(report.texts(lang)["disclaimer_legal"], limits)
            for name, g in out["gates"].items():
                if g["status"] == "unknown":
                    self.assertIn(report.texts(lang)["gate_" + name], limits)
            report.render_html(rep)

    def test_figures_are_sourced(self):
        out, rep = self.rep()
        srcs = {f["source"] for sec in rep["sections"] for i in sec["items"] for f in i.get("figures", [])
                if "source" in f}
        self.assertIn("landed cost input landed.json", srcs)
        self.assertIn("buyer's prices prices.json", srcs)
        self.assertIn("UN Comtrade", srcs)

    def test_max_cost_and_gap_cite_both_sources(self):
        out, rep = self.rep()
        figs = {f["label"]: f for sec in rep["sections"] for i in sec["items"] for f in i.get("figures", [])}
        t = report.texts("en")
        for key in ("lbl_max_cost", "lbl_cost_gap", "lbl_margin_buyer"):
            src = figs[t[key]]["source"]
            self.assertIn("landed cost input landed.json", src, key)
            self.assertIn("buyer's prices prices.json", src, key)

    def test_report_with_everything_missing_checks(self):
        out = run()
        rep = feasibility.make_report(out, "en", "x.json")
        self.assertEqual(report.check(rep), [])
        self.assertEqual(rep["verdict"], "conditional")


PRICES = {1: 1600, 2: 1200, 3: 1300}


def checked_pack(tmp, origins=("TR",)):
    """The fixture pack, copied, with base duty rates checked for ``origins`` only."""
    import shutil
    shutil.copytree(str(PACKS / "zz"), str(tmp / "zz"))
    meta = json.loads((tmp / "zz" / "pack.json").read_text(encoding="utf-8"))
    meta["destination"]["base_rate_origins"] = list(origins)
    (tmp / "zz" / "pack.json").write_text(json.dumps(meta), encoding="utf-8")
    return [tmp]


def with_origin(origin, today=TODAY):
    data = load_input()
    data["origin"] = origin
    with temp_dir() as tmp:
        roots = checked_pack(tmp)
        return feasibility.build(data, "CIP", MARGIN, today, market(), buyer(), PRICES, None, tmp, roots)


class LandedWarnings(unittest.TestCase):
    """Final wave I1: the landed-cost warnings reach the study, and those that mean the cost may be understated
    stop a go."""

    def test_checked_origin_is_go(self):
        out = with_origin("TR")
        self.assertEqual(out["verdict"], "go")
        self.assertNotIn("W_ORIGIN_TREATMENT", [w["code"] for w in out["landed_warnings"]])

    def test_origin_warning_stops_a_go(self):
        out = with_origin("CN")
        self.assertEqual(out["verdict"], "conditional")
        gate = out["gates"]["cost_complete"]
        self.assertEqual(gate["status"], "unknown")
        self.assertIn("W_ORIGIN_TREATMENT", gate["reason"])
        warned = [w for w in out["landed_warnings"] if w["code"] == "W_ORIGIN_TREATMENT"]
        self.assertEqual(len(warned), 1)
        self.assertIn("the input gives origin CN", warned[0]["message"])
        self.assertNotIn("300-1", warned[0]["message"])  # M2: the UZ law is named for the UZ pack only
        rep = feasibility.make_report(out, "en", "landed.json")
        limits = [i["text"] for i in rep["sections"][4]["items"]]
        self.assertTrue(any("W_ORIGIN_TREATMENT" in x and "most-favoured-nation" in x for x in limits), limits)

    def test_origin_names_and_codes_are_read(self):
        for origin in ("TR", "tr", " TR ", "Turkey", "Türkiye", "Turkiye", "TÜRKİYE", "Republic of Türkiye"):
            with self.subTest(origin):
                out = with_origin(origin)
                self.assertNotIn("W_ORIGIN_TREATMENT", [w["code"] for w in out["landed_warnings"]])
                self.assertEqual(out["verdict"], "go")

    def test_origin_that_cannot_be_read_warns_so(self):
        out = with_origin("Atlantis")
        warned = [w["message"] for w in out["landed_warnings"] if w["code"] == "W_ORIGIN_TREATMENT"]
        self.assertEqual(len(warned), 1)
        self.assertIn('"Atlantis"', warned[0])
        self.assertIn("could not be read", warned[0])
        self.assertEqual(out["verdict"], "conditional")

    def test_stale_rate_stops_a_go(self):
        out = with_origin("TR", today=date(2028, 6, 1))
        self.assertIn("W_RATE_STALE", [w["code"] for w in out["landed_warnings"]])
        gate = out["gates"]["cost_complete"]
        self.assertEqual(gate["status"], "unknown")
        self.assertIn("W_RATE_STALE", gate["reason"])

    def test_turkish_report_says_the_warning_in_turkish(self):
        out = with_origin("CN")
        out["scenarios"][1]["items"] = [{"code": "E_SOMETHING", "message": "an English engine message", "line": None}]
        rep = feasibility.make_report(out, "tr", "landed.json")
        text = json.dumps(rep, ensure_ascii=False)
        for english in ("most-favoured-nation", "the input gives", "an English engine message"):
            self.assertNotIn(english, text)
        self.assertIn("W_ORIGIN_TREATMENT", text)
        self.assertIn("E_SOMETHING", text)
        said = rep["feasibility"]["landed_warnings"]
        self.assertIn("en çok kayrılan ülke", said[[w["code"] for w in said].index("W_ORIGIN_TREATMENT")]["message"])
        self.assertIn("W_ORIGIN_TREATMENT", rep["feasibility"]["gates"]["cost_complete"]["reason"])

    def test_rate_date_warning_is_said_in_turkish(self):
        """Fix wave 2, m1: W_RATE_DATE comes from the catalogue; a Turkish limit names the code once."""
        from caravan import fx, msg
        for doc in (date(2026, 11, 1), date(2027, 1, 30)):
            table = fx.RateTable(source="cbu", base="UZS", rate_date="2026-12-10", rate_type="official",
                                 retrieved_at="2026-12-10T00:00:00Z", quotes={}, units={},
                                 quote_style="base_per_unit", file_sha256="")
            issue = fx.rate_age_issue(table, doc)
            said = msg.say(issue.message, "tr")
            self.assertNotEqual(said, issue.message)
            self.assertIn("2026-12-10", said)
        out = with_origin("CN")
        out["landed_warnings"].append({"code": "W_X", "message": "not in the catalogue", "line": None})
        limits = [i["text"] for i in feasibility.make_report(out, "tr", "landed.json")["sections"][4]["items"]]
        self.assertTrue(any(x.count("W_X") == 1 for x in limits if "W_X" in x), limits)

    def test_pilot_landed_warnings_are_carried(self):
        """Fix wave 2, m4: the pilot's landed warnings are kept with the pilot."""
        data = load_input()
        pilot = load_input()
        pilot["origin"] = "CN"
        with temp_dir() as tmp:
            roots = checked_pack(tmp)
            out = feasibility.build(data, "CIP", MARGIN, TODAY, market(), buyer(), PRICES, pilot, tmp, roots)
        self.assertIn("W_ORIGIN_TREATMENT", [w["code"] for w in out["pilot"]["landed_warnings"]])
        self.assertEqual(out["verdict"], "go")  # the pilot does not drive the verdict

    def test_uz_pack_still_names_its_law(self):
        from caravan import landed as landed_mod
        self.assertIn("300-1", landed_mod.msg.en("msg_origin_treatment_uz", country="UZ", origins="TR",
                                                  given="the input gives no origin"))


class FileStem(unittest.TestCase):
    def test_stem(self):
        self.assertEqual(feasibility.file_stem("Zz Demo_Ürün.JSON"), "zz-demo-r-n")
        self.assertEqual(feasibility.file_stem("..."), "input")
        self.assertLessEqual(len(feasibility.file_stem("a" * 200 + ".json")), 60)


if __name__ == "__main__":
    unittest.main()
