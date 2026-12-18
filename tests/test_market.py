import json
import unittest
from decimal import Decimal as D

from tests.helpers import ROOT

from caravan import comtrade, market

FIX = ROOT / "tests" / "fixtures" / "comtrade"
YEARS = range(2020, 2026)


def load(year):
    return json.loads((FIX / ("uz-6302-%d.json" % year)).read_text(encoding="utf-8"))


def fetches(mutate=None):
    out = []
    for y in YEARS:
        data = load(y)
        if mutate:
            mutate(y, data)
            data["count"] = len(data["data"])
        out.append(comtrade.parse(json.dumps(data).encode("utf-8"), "2026-12-11T10:00:00Z"))
    return out


def figs(mutate=None, origin="TR"):
    return market.figures(fetches(mutate), "UZ", origin, "6302")


def codes(f):
    return [w["code"] for w in f["warnings"]]


def drop(year, partner):
    def mut(y, data):
        if y == year:
            data["data"] = [r for r in data["data"] if r["partnerCode"] != partner]
    return mut


class GoldenTest(unittest.TestCase):
    def test_golden_figures(self):
        f = figs()
        self.assertEqual(f["size_usd"], D("60000000"))
        self.assertEqual(f["size_basis"], "world")
        self.assertEqual(f["cagr_percent"], D("8.45"))
        self.assertEqual(f["cagr_years"], [2020, 2025])
        self.assertEqual(f["years"], [2020, 2021, 2022, 2023, 2024, 2025])
        self.assertEqual(f["series"][2020], D("40000000"))
        self.assertEqual(f["series"][2025], D("60000000"))
        self.assertEqual(f["shares"], {"TR": D("35.00"), "CN": D("45.00"), "IN": D("15.00"), "PK": D("5.00")})
        self.assertEqual(f["hhi"], 3500)
        self.assertEqual(f["hhi_band"], "high")
        self.assertEqual(f["unit_prices"]["TR"], D("6.0000"))
        self.assertEqual(f["market_unit_price"], D("4.9793"))
        self.assertEqual(f["origin_position_percent"], D("20.50"))
        self.assertEqual(f["warnings"], [])
        self.assertEqual(f["gaps"], [])

    def test_cagr_exact_is_decimal_and_matches(self):
        c = figs()["cagr"]
        self.assertIsInstance(c, D)
        self.assertAlmostEqual(float(c), 1.5 ** 0.2 - 1, places=12)

    def test_types_are_decimal_not_float(self):
        f = figs()
        for v in list(f["shares"].values()) + list(f["unit_prices"].values()) + [f["size_usd"], f["cagr"]]:
            self.assertIsInstance(v, D)
        self.assertIsInstance(f["hhi"], int)

    def test_world_missing_uses_partner_sum(self):
        def mut(y, data):
            if y == 2025:
                data["data"] = [r for r in data["data"] if r["partnerCode"] != 0]
        f = figs(mut)
        self.assertEqual(f["size_usd"], D("60000000"))
        self.assertEqual(f["size_basis"], "partner_sum")
        self.assertEqual(codes(f), ["W_WORLD_MISSING"])
        self.assertIn("2025", f["warnings"][0]["message"])
        self.assertEqual(f["series"][2025], D("60000000"))

    def test_world_missing_in_old_year_names_that_year(self):
        def mut(y, data):
            if y == 2022:
                data["data"] = [r for r in data["data"] if r["partnerCode"] != 0]
        f = figs(mut)
        self.assertEqual(f["size_basis"], "world")
        self.assertEqual(codes(f), ["W_WORLD_MISSING"])
        self.assertIn("2022", f["warnings"][0]["message"])
        self.assertEqual(f["series"][2022], D("50000000"))

    def test_zero_first_year_skipped(self):
        def mut(y, data):
            if y == 2020:
                for r in data["data"]:
                    if r["partnerCode"] == 0:
                        r["primaryValue"] = 0
        f = figs(mut)
        self.assertEqual(f["cagr_years"], [2021, 2025])
        self.assertEqual(f["cagr_percent"], D("8.06"))  # (60/44)^(1/4) - 1
        self.assertEqual(f["series"][2020], D("0"))

    def test_single_positive_year_has_no_cagr(self):
        f = market.figures([fetches()[-1]], "UZ", "TR", "6302")
        self.assertIsNone(f["cagr"])
        self.assertIsNone(f["cagr_percent"])
        self.assertIsNone(f["cagr_years"])
        self.assertTrue(any("growth" in g for g in f["gaps"]))

    def test_missing_net_weight(self):
        def mut(y, data):
            if y == 2025:
                for r in data["data"]:
                    if r["partnerCode"] == 586:
                        r.pop("netWgt")
        f = figs(mut)
        self.assertIsNone(f["unit_prices"]["PK"])
        self.assertTrue(any("PK" in g for g in f["gaps"]))
        # 57,000,000 / 11,300,000 kg
        self.assertEqual(f["market_unit_price"], D("5.0442"))
        self.assertEqual(f["unit_prices"]["TR"], D("6.0000"))
        self.assertEqual(f["shares"]["PK"], D("5.00"))

    def test_zero_net_weight_is_none(self):
        def mut(y, data):
            if y == 2025:
                for r in data["data"]:
                    if r["partnerCode"] == 586:
                        r["netWgt"] = 0
        f = figs(mut)
        self.assertIsNone(f["unit_prices"]["PK"])

    def test_breakdown_and_duplicate_rows_dropped(self):
        def mut(y, data):
            if y == 2025:
                tr = [r for r in data["data"] if r["partnerCode"] == 792][0]
                data["data"].append(dict(tr, motCode=2100, primaryValue=999999999))
                data["data"].append(dict(tr, primaryValue=1))
        f = figs(mut)
        self.assertEqual(f["shares"]["TR"], D("35.00"))
        self.assertEqual(f["hhi"], 3500)
        self.assertEqual(codes(f), ["W_COMTRADE_DUPLICATE"])

    def test_origin_without_row(self):
        f = figs(drop(2025, 792))
        self.assertNotIn("TR", f["shares"])
        self.assertIsNone(f["origin_share_percent"])
        self.assertIsNone(f["origin_position_percent"])
        self.assertTrue(any("no Comtrade row for TR in 2025" in g for g in f["gaps"]))
        # denominator is the partner sum (39M), World stays 60M
        self.assertEqual(f["size_usd"], D("60000000"))
        self.assertEqual(f["shares"]["CN"], D("69.23"))

    def test_partner_value_none_in_fallback_year_is_marked_incomplete(self):
        def mut(y, data):
            if y == 2022:
                data["data"] = [r for r in data["data"] if r["partnerCode"] != 0]
                for r in data["data"]:
                    if r["partnerCode"] == 586:
                        r["primaryValue"] = r["cifvalue"] = None
        f = figs(mut)
        self.assertEqual(f["series"][2022], D("47500000"))
        self.assertIn("partner sum for 2022 incomplete: no value for PK", f["gaps"])
        self.assertEqual(codes(f), ["W_WORLD_MISSING"])

    def test_partner_value_none_in_latest_year_is_marked(self):
        def mut(y, data):
            if y == 2025:
                for r in data["data"]:
                    if r["partnerCode"] == 586:
                        r["primaryValue"] = r["cifvalue"] = None
        f = figs(mut)
        self.assertIn("shares and HHI for 2025 exclude PK: value missing", f["gaps"])
        self.assertEqual(f["shares"]["TR"], D("36.84"))
        self.assertNotIn("PK", f["shares"])

    def test_messages_for_world_value_none_and_origin_value_none(self):
        def mut(y, data):
            if y == 2025:
                for r in data["data"]:
                    if r["partnerCode"] in (0, 792):
                        r["primaryValue"] = r["cifvalue"] = None
        f = figs(mut)
        w = [w for w in f["warnings"] if w["code"] == "W_WORLD_MISSING"][0]
        self.assertIn("World value missing for 2025", w["message"])
        self.assertNotIn("no World row", w["message"])
        self.assertIn("no value for TR in 2025", f["gaps"])
        self.assertFalse(any("no Comtrade row for TR" in g for g in f["gaps"]))
        self.assertIsNone(f["origin_share_percent"])

    def test_origin_share_present(self):
        self.assertEqual(figs()["origin_share_percent"], D("35.00"))

    def test_aggregate_partner_rows_dropped(self):
        def mut(y, data):
            if y == 2025:
                tr = [r for r in data["data"] if r["partnerCode"] == 792][0]
                data["data"].append(dict(tr, partnerCode=899, primaryValue=50000000))
        f = figs(mut)
        self.assertEqual(f["hhi"], 3500)
        self.assertEqual(len(f["shares"]), 4)

    def test_unknown_partner_kept_with_warning(self):
        def mut(y, data):
            if y == 2025:
                tr = [r for r in data["data"] if r["partnerCode"] == 792][0]
                data["data"].append(dict(tr, partnerCode=12345, primaryValue=60000000, netWgt=10000000))
        f = figs(mut)
        self.assertEqual(f["shares"]["12345"], D("50.00"))
        self.assertEqual(f["shares"]["TR"], D("17.50"))
        self.assertEqual(codes(f), ["W_COMTRADE_PARTNER_UNKNOWN"])
        self.assertIn("12345", f["warnings"][0]["message"])

    def test_other_asia_nes_is_a_partner(self):
        def mut(y, data):
            if y == 2025:
                tr = [r for r in data["data"] if r["partnerCode"] == 792][0]
                data["data"].append(dict(tr, partnerCode=490, primaryValue=3000000))
        f = figs(mut)
        self.assertEqual(f["shares"]["490"], D("4.76"))

    def test_only_reporter_hs_and_imports(self):
        exports = comtrade.parse((FIX / "tr-6302-2025-exports.json").read_bytes(), "t")
        f = market.figures(fetches() + [exports], "UZ", "TR", "6302")
        self.assertEqual(f["size_usd"], D("60000000"))
        self.assertEqual(f["hhi"], 3500)
        other = market.figures(fetches(), "UZ", "TR", "9999")
        self.assertIsNone(other["size_usd"])
        self.assertTrue(other["gaps"])

    def test_hhi_bands(self):
        for shares, band in (((50, 50), "high"), ((10,) * 10, "low"), ((20, 20, 20, 20, 20), "moderate"), ((60, 20, 20), "high"),
                             ((25, 25, 25, 25), "moderate"), ((45, 45, 10), "high")):
            self.assertEqual(market.hhi_band(sum(s * s for s in shares)), band, shares)
        self.assertEqual(market.hhi_band(1499), "low")
        self.assertEqual(market.hhi_band(1500), "moderate")
        self.assertEqual(market.hhi_band(2500), "moderate")
        self.assertEqual(market.hhi_band(2501), "high")

    def test_hhi_rounds_half_up_from_exact_shares(self):
        rows = [comtrade.Row("860", p, 2025, "M", "6302", D(v), None) for p, v in (("156", 1), ("792", 2))]
        f = market.figures([comtrade.Fetch(rows, 2, False, "t")], "UZ", "TR", "6302")
        # shares 1/3 and 2/3: (1/9 + 4/9) * 10000 = 5555.555...
        self.assertEqual(f["hhi"], 5556)

    def latest_rows(self, values):
        partners = ("156", "792", "356", "586", "643", "398", "276")
        rows = [comtrade.Row("860", p, 2025, "M", "6302", D(v), None) for p, v in zip(partners, values)]
        return market.figures([comtrade.Fetch(rows, len(rows), False, "t")], "UZ", "TR", "6302")

    def test_hhi_band_from_the_unrounded_hhi(self):
        # Touch-ups A3: shares 26, 24, 38, 21, 28, 34, 40 (of 211) give an HHI of 1499.74..., which shows as 1500 but
        # is below the 1500 edge, so the band is low (the old rule banded the rounded 1500 as moderate)
        f = self.latest_rows((26, 24, 38, 21, 28, 34, 40))
        self.assertEqual(f["hhi"], 1500)  # the display figure is still rounded half-up
        self.assertEqual(f["hhi_band"], "low")
        self.assertTrue(str(f["hhi_exact"]).startswith("1499.74"))

    def test_fragmentation_points_from_the_unrounded_hhi(self):
        # 17, 25, 8, 20, 7, 28 (of 105): HHI 2005.44...; points 100 - 20.0544 = 79.9456 -> 79.9. From the rounded 2005
        # the old rule gave 100 - 20.05 = 79.95 -> 80.0
        f = self.latest_rows((17, 25, 8, 20, 7, 28))
        self.assertEqual(f["hhi"], 2005)
        frag = market.score(f)["factors"]["fragmentation"]
        self.assertEqual(frag["points"], D("79.9"))
        self.assertEqual(frag["input"], 2005)

    def test_capped_fetch_warns(self):
        data = load(2025)
        data["count"] = 500
        capped = comtrade.parse(json.dumps(data).encode("utf-8"), "t")
        f = market.figures(fetches()[:-1] + [capped], "UZ", "TR", "6302")
        self.assertIn("W_COMTRADE_CAP", codes(f))
        cap = [w for w in f["warnings"] if w["code"] == "W_COMTRADE_CAP"][0]
        self.assertIn("2025", cap["message"])

    def test_numeric_codes_accepted(self):
        f = market.figures(fetches(), "860", "792", "6302")
        self.assertEqual(f["origin_position_percent"], D("20.50"))

    def test_unknown_country_is_key_error(self):
        with self.assertRaises(KeyError):
            market.figures(fetches(), "UZ", "XX", "6302")

    def test_no_rows(self):
        f = market.figures([], "UZ", "TR", "6302")
        self.assertIsNone(f["size_usd"])
        self.assertEqual(f["years"], [])
        self.assertTrue(f["gaps"])


class ForecastScoreTest(unittest.TestCase):
    def test_golden_forecast(self):
        r = market.forecast(figs()["series"])
        self.assertEqual(r["years"], {2026: 64521416, 2027: 69715695, 2028: 75328139})
        self.assertEqual(r["implied_growth_percent"], D("8.05"))
        self.assertEqual(r["r2"], D("0.934"))

    def test_forecast_needs_three_years(self):
        self.assertIsNone(market.forecast({2024: D(10), 2025: D(20)}))
        self.assertIsNone(market.forecast({2023: D(0), 2024: D(10), 2025: D(20)}))

    def test_golden_mirror(self):
        m = market.mirror(D(21000000), D(19500000))
        self.assertEqual(m["gap_percent"], D("7.69"))
        self.assertFalse(m["flag"])
        m = market.mirror(D(21000000), D(18000000))
        self.assertEqual(m["gap_percent"], D("16.67"))
        self.assertTrue(m["flag"])

    def test_mirror_missing_side(self):
        m = market.mirror(None, D(1))
        self.assertIsNone(m["gap_percent"])
        self.assertFalse(m["flag"])
        self.assertTrue(m["gaps"])
        self.assertIsNone(market.mirror(D(1), D(0))["gap_percent"])

    def test_golden_score(self):
        s = market.score(figs())
        pts = {k: v["points"] for k, v in s["factors"].items()}
        self.assertEqual(pts, {"size": D("86.4"), "growth": D("71.1"), "origin_position": D("65.0"),
                               "fragmentation": D("65.0"), "price_fit": D("29.5")})
        self.assertEqual(s["score"], 69)
        self.assertEqual(s["verdict"], "conditional")
        self.assertTrue(str(s["unrounded"]).startswith("68.6413"))
        self.assertEqual(s["factors"]["size"]["weight"], D("0.25"))
        self.assertFalse(any(v["missing"] for v in s["factors"].values()))
        self.assertNotIn("user_price_note", s)

    def test_missing_factor_neutral(self):
        f = figs()
        f["origin_position"] = f["origin_position_percent"] = None
        s = market.score(f)
        self.assertEqual(s["factors"]["price_fit"]["points"], D("50.0"))
        self.assertTrue(s["factors"]["price_fit"]["missing"])
        self.assertTrue(any("price fit" in g for g in s["gaps"]))

    def test_cutoffs(self):
        for n, v in ((70, "strong"), (69, "conditional"), (50, "conditional"), (49, "weak")):
            self.assertEqual(market.verdict(n), v)

    def test_clamp(self):
        f = figs()
        f["cagr"] = D("-0.3")
        self.assertEqual(market.score(f)["factors"]["growth"]["points"], D("0.0"))
        f["cagr"] = D("0.5")
        self.assertEqual(market.score(f)["factors"]["growth"]["points"], D("100.0"))

    def test_user_price_does_not_change_score(self):
        a, b = market.score(figs()), market.score(figs(), D("3.2"))
        self.assertEqual((a["score"], a["unrounded"]), (b["score"], b["unrounded"]))
        self.assertIn("user_price_note", b)


if __name__ == "__main__":
    unittest.main()
