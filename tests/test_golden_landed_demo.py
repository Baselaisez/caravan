"""Golden test: the demo landed-cost input against the real Uzbekistan pack (no network, synthetic rate table)."""
import contextlib
import csv
import io
import json
import shutil
import unittest

from tests.helpers import ROOT, demo_profile, temp_dir

from caravan import cli
from caravan.profile import save_profile

PLUGIN = ROOT / "plugins" / "caravan"
DEMO = PLUGIN / "examples" / "demo-company" / "landed-input.json"
UZ_PACK = PLUGIN / "packs" / "uz"
CBU_FIXTURE = ROOT / "tests" / "fixtures" / "fx" / "cbu.json"
TODAY = "2026-12-06"  # the date the UZ pack was researched (docs/research/2026-12-plan-2-sources.md)
LINES = ["BL-200220", "TC-160220", "TS-4"]


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


def pack_currencies():
    """Every currency the UZ pack names: base amounts, fee currencies and bands, and min_currency cells."""
    found = set()
    pack = json.loads((UZ_PACK / "pack.json").read_text(encoding="utf-8"))
    found.add(pack["currency"])
    found.update(b["currency"] for b in pack.get("base_amounts", {}).values())
    fees = json.loads((UZ_PACK / "fees.json").read_text(encoding="utf-8"))["fees"]
    for fee in fees:
        found.update(fee[k] for k in ("currency", "band_currency") if fee.get(k))
    with open(UZ_PACK / "rates.csv", encoding="utf-8", newline="") as f:
        found.update(r["min_currency"] for r in csv.DictReader(f) if r["min_currency"])
    return found


def synthetic_cbu(path, base):
    """A copy of the CBU fixture with a made-up entry for each pack currency it lacks (the base UZS is implicit)."""
    rows = json.loads(CBU_FIXTURE.read_text(encoding="utf-8"))
    have = {r["Ccy"] for r in rows}
    for n, ccy in enumerate(sorted(pack_currencies() - have - {base})):
        rows.append({"id": 900 + n, "Code": str(900 + n), "Ccy": ccy, "CcyNm_EN": "Synthetic " + ccy, "Nominal": "1",
                     "Rate": "1000.00", "Diff": "0", "Date": "05.12.2026"})
    path.write_text(json.dumps(rows), encoding="utf-8")


class GoldenLandedDemoTest(unittest.TestCase):
    def setUp(self):
        self._ctx = temp_dir()
        self.tmp = self._ctx.__enter__()
        self.addCleanup(self._ctx.__exit__, None, None, None)
        self.data = self.tmp / "caravan-data"
        self.data.mkdir()
        shutil.copytree(str(UZ_PACK), str(self.data / "packs" / "uz"))
        synthetic_cbu(self.tmp / "cbu.json", "UZS")
        code, out = run_cli("--data", self.data, "fx", "import", "cbu", self.tmp / "cbu.json")
        self.assertEqual(code, 0, out)
        save_profile(self.data, demo_profile(default_langs=["en"]))
        data = json.loads(DEMO.read_text(encoding="utf-8"))
        self.assertIsNone(data["rates_file"])  # the file ships with no table; the walk-through fetches it
        rates = sorted((self.data / "rates").glob("*.json"))
        self.assertEqual(len(rates), 1, rates)
        data["rates_file"] = rates[0].relative_to(self.data).as_posix()
        self.input = self.tmp / "landed.json"
        self.input.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def landed(self):
        code, out = run_cli("--data", self.data, "cost", "landed", self.input, "--today", TODAY)
        self.assertEqual(code, 0, out)
        return out

    def quote(self, rule, *extra):
        return run_cli("--data", self.data, "cost", "quote", self.input, "--rule", rule, "--place", "Tashkent",
                       "--inland", "--margin", "18", "--doc-id", "demo-" + rule.lower(), "--today", TODAY, *extra)

    def test_demo_input_is_the_demo_company_to_uz(self):
        data = json.loads(DEMO.read_text(encoding="utf-8"))
        self.assertEqual((data["destination"], data["shipment_date"], data["mode"]), ("UZ", "2026-12-15", "road"))
        self.assertEqual([x["sku"] for x in data["lines"]], LINES)
        self.assertEqual([x["dest_code"] for x in data["lines"]], [None, None, None])  # R10: no national row found

    def test_origin_treatment_warning(self):
        # the UZ base duty rate assumes most-favoured-nation origin with a certificate of origin; checked for TR only
        self.assertNotIn("W_ORIGIN_TREATMENT", [i["code"] for i in self.landed()["issues"]])
        data = json.loads(self.input.read_text(encoding="utf-8"))
        for origin in ("CN", None, "tr"):
            data["origin"] = origin
            self.input.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            found = [i["message"] for i in self.landed()["issues"] if i["code"] == "W_ORIGIN_TREATMENT"]
            if origin == "tr":
                self.assertEqual(found, [])
                continue
            self.assertEqual(len(found), 1, origin)
            for flag in ("most-favoured-nation", "certificate of origin", "300-1", "TR"):
                self.assertIn(flag, found[0])
            self.assertIn("CN" if origin else "no origin", found[0])

    def test_fee_at_exactly_one_million_usd(self):
        # the top band starts at USD 1,000,000 inclusive (from_included): 25 BRV there, and no band-edge warning
        data = json.loads(self.input.read_text(encoding="utf-8"))
        data["lines"][0].update(qty="1")
        fees = {}
        for goods_line_1 in ("986290.00", "986289.99", "1486290.00"):  # customs value 1,000,000.00 / 999,999.99 / 1.5M
            data["lines"][0]["exw_unit_price"] = goods_line_1
            self.input.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            r = self.landed()
            fees[goods_line_1] = (r["totals"]["customs_value"], r["totals"]["fees"],
                                  "W_FEE_BAND_EDGE" in [i["code"] for i in r["issues"]])
        self.assertEqual(fees["986290.00"][0], 100000000)
        self.assertEqual(fees["986290.00"][1:], fees["1486290.00"][1:])  # both 25 BRV, no edge warning
        self.assertFalse(fees["986290.00"][2])
        self.assertLess(fees["986289.99"][1], fees["986290.00"][1])  # 20 BRV just below
        self.assertEqual(fees["986289.99"][1] * 25, fees["986290.00"][1] * 20)

    def test_landed_with_the_real_uz_pack(self):
        r = self.landed()
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["at_rule"]["CIP"], 2799000)  # rates do not enter the sum up to CIP
        lines = r["lines"]
        self.assertEqual([x["sku"] for x in lines], LINES)
        # Branch that holds: Task 1 found UZ_DUTY for 630221, 630251 and 630260 (heading 6302, 20% or USD 2 per kg),
        # so every line has a duty; none has a "missing" entry for it.
        for line in lines:
            self.assertIsInstance(line["duty"], int, line)
            self.assertEqual(line["incomplete"], [], line)
        self.assertEqual(r["missing"], [])
        self.assertTrue(r["complete"])
        # Branch that holds: Task 1 found the clearance-fee bands, so fees carry a value on every line.
        for line in lines:
            self.assertIsInstance(line["fees"], int, line)
            self.assertGreater(line["fees"], 0)
        # Every rate used names its source and the day it was checked, and the CBU table is listed.
        self.assertTrue(r["sources"])
        for s in r["sources"]:
            self.assertTrue(s["source"], s)
            self.assertTrue(s["checked_on"], s)
        items = [s["item"] for s in r["sources"]]
        for needed in ("duty 6302 (standard)", "vat * (standard)", "base amount BRV",
                       "fee Customs clearance fee (per declaration)"):
            self.assertIn(needed, items)
        cbu = [s for s in r["sources"] if s["item"].startswith("CBU rates")]
        self.assertEqual(len(cbu), 1, items)
        self.assertEqual(cbu[0]["checked_on"], "2026-12-05")
        # VAT is shown but is not part of the landed cost (it is recoverable).
        self.assertEqual(r["totals"]["landed"], sum(x["landed"] for x in lines))
        for line in lines:
            parts = ("goods", "export_clearance", "main_carriage", "insurance", "duty", "excise", "fees",
                     "import_clearance", "unloading_at_destination")
            self.assertEqual(line["landed"], sum(line[p] for p in parts), line["sku"])
            self.assertGreater(line["vat"], 0)
        self.assertGreater(r["at_rule"]["DDP"], r["at_rule"]["CIP"])  # DDP adds duty, fees and import VAT
        codes = [i["code"] for i in r["issues"]]
        self.assertIn("W_MIN_WEIGHT_ASSUMED", codes)  # the weight basis is still [TO CONFIRM]

    def test_quote_cip_prices_every_line(self):
        code, out = self.quote("CIP")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["totals"]["cost"], 2799000)
        self.assertEqual(len(out["lines"]), 3)
        for line in out["lines"]:
            self.assertGreater(line["unit_price"], 0, line)

    def test_quote_ddp_prices_every_line_because_duty_fees_and_vat_were_found(self):
        code, out = self.quote("DDP")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(out["lines"]), 3)
        for line in out["lines"]:
            self.assertGreater(line["unit_price"], 0, line)
        self.assertGreater(out["totals"]["cost"], 2799000)
        # the quote's cost is the landed run's DDP figure: both read the same cost parts
        self.assertEqual(out["totals"]["cost"], self.landed()["at_rule"]["DDP"])
        self.assertNotIn("E_COST_MISSING", json.dumps(out))

    def test_rule_parts_is_the_one_source_of_a_rules_cost_parts(self):
        from caravan import landed, pricing
        self.assertEqual(landed.rule_parts("DDP")[-4:], ["duty", "excise", "fees", "vat"])
        self.assertNotIn("vat", landed.rule_parts("CIP"))
        for rule in ("EXW", "CIP", "CPT", "DAP", "DDP"):
            self.assertEqual(pricing.cost_parts(rule), landed.rule_parts(rule))


if __name__ == "__main__":
    unittest.main()
