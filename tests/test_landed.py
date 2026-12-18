import contextlib
import copy
import csv
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal, Overflow
from unittest import mock

from tests.helpers import ROOT, temp_dir

from caravan import cli, fx, landed

FIX = ROOT / "tests" / "fixtures"
PACKS = FIX / "packs"
TODAY = date(2026, 12, 6)
GIVEN_DUTY = {"tax": "duty", "code": "6302", "regime": "standard", "valid_from": "2026-01-01", "valid_to": None,
              "ad_valorem_percent": "10", "min_per_kg": None, "min_currency": None, "proof_of_origin": None,
              "source": "broker e-mail 2026-12-01", "checked_on": "2026-12-01", "note": None}
BANDED = {"name": "Test banded fee", "kind": "banded", "percent": None, "amount": None, "currency": None,
          "min": None, "max": None, "basis": "customs_value", "band_currency": "USD", "unit": "BRV",
          "bands": [{"from": "0", "to": "10000", "amount": "1"}, {"from": "10000", "to": "20000", "amount": "1.5"},
                    {"from": "20000", "to": "40000", "amount": "2.5"}, {"from": "40000", "to": None, "amount": "4"}],
          "source": "Test source D", "checked_on": "2026-11-01"}
BRV = {"amount": "440000", "currency": "UZS", "valid_from": "2026-09-01", "source": "Test source E",
       "checked_on": "2026-11-01"}
PTA_ROW = {"tax": "duty", "code": "", "regime": "ZZ-TR PTA", "valid_from": "2026-01-01", "valid_to": "",
           "ad_valorem_percent": "", "min_per_kg": "", "min_currency": "",
           "proof_of_origin": "certificate of origin (test)", "source": "Test source C", "checked_on": "2026-11-01",
           "note": ""}


def load(name="zz-demo.json"):
    return json.loads((FIX / "landed" / name).read_text(encoding="utf-8"))


def run_data(data, today=TODAY, data_dir=None, roots=None):
    with temp_dir() as tmp:
        return landed.compute(data, today, data_dir=data_dir or tmp, roots=roots or [PACKS])


def run_landed(name="zz-demo.json", today=TODAY, data_dir=None, roots=None, **changes):
    data = load(name)
    data.update(changes)
    return run_data(data, today, data_dir, roots)


def with_line(data, index, **fields):
    data = copy.deepcopy(data)
    data["lines"][index].update(fields)
    return data


def zz_copy(tmp, pack=None, fees=None, rates=None):
    """A temp copy of the zz fixture pack under <tmp>/packs/zz; returns the roots to pass. ``pack`` and ``fees``
    edit the parsed JSON in place; ``rates`` edits the list of rates.csv rows (dicts)."""
    folder = tmp / "packs" / "zz"
    shutil.copytree(str(PACKS / "zz"), str(folder))
    for name, edit in (("pack.json", pack), ("fees.json", fees)):
        if edit is not None:
            obj = json.loads((folder / name).read_text(encoding="utf-8"))
            edit(obj)
            (folder / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    if rates is not None:
        with open(folder / "rates.csv", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            header, rows = reader.fieldnames, list(reader)
        rates(rows)
        with open(folder / "rates.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return [tmp / "packs"]


def save_rates(tmp, name, parse):
    """Parse a fixture rate file, save it into <tmp>/rates; return its path relative to tmp."""
    table = parse((FIX / "fx" / name).read_bytes())
    return fx.save_table(table, tmp).relative_to(tmp).as_posix()


def codes(issues):
    return [i["code"] for i in issues]


def blocked(test, data, roots=None, today=TODAY):
    with test.assertRaises(landed.LandedError) as ctx:
        run_data(data, today=today, roots=roots)
    return ctx.exception.issues


def missing_reason(r, line, item):
    found = [m["reason"] for m in r["missing"] if m["line"] == line and m["item"] == item]
    assert len(found) == 1, (line, item, r["missing"])
    return found[0]


class LandedTest(unittest.TestCase):
    def test_golden_zz(self):
        r = run_landed("zz-demo.json")
        L = r["lines"]
        self.assertEqual([x["goods"] for x in L], [1428000, 696000, 543000])
        self.assertEqual([x["export_clearance"] for x in L], [8297, 3124, 3579])
        self.assertEqual([x["main_carriage"] for x in L], [58080, 21866, 25054])
        self.assertEqual([x["insurance"] for x in L], [6638, 2499, 2863])
        self.assertEqual([x["customs_value"] for x in L], [1501015, 723489, 574496])
        self.assertEqual([x["duty"] for x in L], [172800, 72349, 28725])           # line 1: minimum per kg wins
        self.assertEqual([x["duty_basis"] for x in L], ["min_per_kg", "ad_valorem", "ad_valorem"])
        self.assertEqual([x["excise"] for x in L], [0, 0, 0])
        self.assertEqual([x["fees"] for x in L], [4203, 1582, 1813])                # 5598 + 2000 allocated
        self.assertEqual([x["import_clearance"] for x in L], [11063, 4165, 4772])
        self.assertEqual([x["unloading_at_destination"] for x in L], [3319, 1249, 1432])
        self.assertEqual([x["vat"] for x in L], [200858, 95501, 72387])
        self.assertEqual([x["landed"] for x in L], [1692400, 802834, 611238])
        self.assertEqual([x["per_unit"] for x in L], [1410, 1004, 1019])
        self.assertEqual(r["totals"]["landed"], 3106472)
        self.assertEqual(r["totals"]["vat"], 368746)
        self.assertEqual(r["at_rule"], {"EXW": 2667000, "FCA": 2682000, "CPT": 2787000, "CIP": 2799000,
                                        "DAP": 2787000, "DPU": 2793000, "DDP": 3457218})   # DDP includes VAT 368746
        self.assertEqual([x["qty"] for x in L], ["1200", "800", "600"])                # echoed for Task 11
        self.assertEqual([x["lookup_code"] for x in L], ["630221", "630251", "630260"])
        self.assertIn("W_CUSTOMS_VALUE_FULL_CARRIAGE", [i["code"] for i in r["issues"]])  # cif basis, carriage above 0
        self.assertEqual(L[0]["alternatives"][0]["regime"], "ZZ-TR PTA")
        self.assertEqual(L[0]["alternatives"][0]["duty"], 30020)
        self.assertEqual(L[0]["alternatives"][0]["landed"], 1549620)
        self.assertEqual(L[0]["alternatives"][0]["vat"], 183724)
        self.assertEqual(r["landed_alternative"], 2963692)
        self.assertTrue(r["complete"]); self.assertEqual(r["missing"], [])

    def test_golden_shape(self):
        r = run_landed()
        self.assertEqual((r["ok"], r["doc_id"], r["currency"], r["show_in"]), (True, "zz-landed", "USD", None))
        line = r["lines"][1]
        self.assertEqual({k: line[k] for k in ("no", "sku", "description", "hs_code", "dest_code", "unit", "net_kg",
                                               "gross_kg", "boxes", "incomplete")},
                         {"no": 2, "sku": "TC-160220", "description": "Tablecloth, cotton, 160×220",
                          "hs_code": "630251", "dest_code": None, "unit": "pcs", "net_kg": "720",
                          "gross_kg": "768", "boxes": 40, "incomplete": []})
        self.assertEqual(r["lines"][1]["alternatives"], [])
        self.assertEqual(r["totals"]["incomplete"], [])
        self.assertEqual(r["totals"]["goods"], 2667000)
        self.assertEqual(r["totals"]["fees"], 7598)
        alt = r["lines"][0]["alternatives"][0]
        self.assertEqual((alt["proof_of_origin"], alt["source"], alt["checked_on"]),
                         ("certificate of origin (test)", "Test source C", "2026-11-01"))
        used = {(s["item"], s["from"]) for s in r["sources"]}
        self.assertEqual(used, {("duty 6302 (standard)", "pack ZZ"), ("duty 630260 (standard)", "pack ZZ"),
                                ("excise 63 (standard)", "pack ZZ"), ("vat * (standard)", "pack ZZ"),
                                ("duty 630221 (ZZ-TR PTA)", "pack ZZ"), ("fee Test percent fee", "pack ZZ"),
                                ("fee Test fixed fee", "pack ZZ")})
        self.assertEqual(len(r["sources"]), len(used))  # each listed once
        self.assertNotIn("W_RATE_STALE", codes(r["issues"]))
        json.dumps(r)  # plain JSON throughout

    def test_insurance_missing(self):
        costs = dict(load()["costs"], insurance=None)
        r = run_landed(costs=costs)
        self.assertFalse(r["complete"])
        self.assertIn((None, "insurance"), [(m["line"], m["item"]) for m in r["missing"]])
        for name in ("customs_value", "duty", "vat", "landed"):
            self.assertIn(name, r["totals"]["incomplete"])
        self.assertIsNone(r["at_rule"]["CIP"])
        self.assertIsNone(r["at_rule"]["DDP"])
        self.assertEqual(r["at_rule"]["CPT"], 2787000)
        self.assertIn("at_rule.CIP", r["totals"]["incomplete"])
        self.assertEqual([x["insurance"] for x in r["lines"]], [None, None, None])
        self.assertEqual(r["lines"][0]["customs_value"], 1501015 - 6638)  # computed from the known parts
        self.assertIn("per_unit", r["lines"][0]["incomplete"])
        self.assertIsNone(r["landed_alternative"])
        self.assertIn("landed_alternative", r["totals"]["incomplete"])

    def test_rate_missing_not_zero(self):
        r = run_data(with_line(load(), 0, hs_code="999911"))
        line = r["lines"][0]
        self.assertIsNone(line["duty"])
        self.assertIsNone(line["duty_basis"])
        reason = missing_reason(r, 1, "duty")
        self.assertIn("9999", reason)
        self.assertIn("rates.csv line 8", reason)
        self.assertIn("landed", line["incomplete"])
        self.assertIn("vat", line["incomplete"])
        self.assertNotIn("duty", line["incomplete"])
        self.assertIn("duty", r["totals"]["incomplete"])
        self.assertEqual(r["totals"]["duty"], 72349 + 28725)
        self.assertFalse(r["complete"])

    def test_national_code_needed(self):
        r = run_data(with_line(load(), 0, hs_code="850110"))
        self.assertIsNone(r["lines"][0]["duty"])
        self.assertIn("85011000", missing_reason(r, 1, "duty"))

    def test_origin_digits_not_used(self):
        r = run_data(with_line(load(), 0, hs_code="850110000011", dest_code=None))
        self.assertEqual(r["lines"][0]["lookup_code"], "850110")
        self.assertIsNone(r["lines"][0]["duty"])
        self.assertIn("85011000", missing_reason(r, 1, "duty"))
        r = run_data(with_line(load(), 0, hs_code="850110000011", dest_code="85011000"))
        line = r["lines"][0]
        self.assertEqual(line["lookup_code"], "85011000")
        self.assertEqual((line["duty"], line["duty_basis"]), (45030, "ad_valorem"))  # 3 % of 1501015

    def test_negative_input(self):
        costs = dict(load()["costs"], main_carriage="-1050.00")
        issues = blocked(self, dict(load(), costs=costs))
        self.assertEqual(codes(landed_dicts(issues)), ["E_INPUT_INVALID"])
        self.assertIn("main_carriage", issues[0].message)
        issues = blocked(self, with_line(load(), 1, gross_kg="-768"))
        self.assertEqual(codes(landed_dicts(issues)), ["E_INPUT_INVALID"])
        self.assertEqual(issues[0].line, 2)
        self.assertIn("gross_kg", issues[0].message)
        self.assertIn("line 2", issues[0].message)

    def test_input_keys(self):
        costs = dict(load()["costs"], freight="1050.00")
        issues = blocked(self, dict(load(), costs=costs))
        self.assertEqual(codes(landed_dicts(issues)), ["E_INPUT_INVALID"])
        self.assertIn("freight", issues[0].message)
        costs = dict(load()["costs"])
        del costs["insurance"]
        self.assertEqual(codes(landed_dicts(blocked(self, dict(load(), costs=costs)))), ["E_INPUT_INVALID"])
        self.assertEqual(codes(landed_dicts(blocked(self, dict(load(), allocate_by="volume")))), ["E_INPUT_INVALID"])
        issues = blocked(self, with_line(load(), 2, qty=600.0))  # a JSON float cannot carry an amount exactly
        self.assertTrue(issues)
        self.assertEqual(issues[0].line, 3)

    def test_input_too_large_or_unknown(self):
        issues = blocked(self, with_line(load(), 0, qty="1e40"))  # out of range: no traceback
        self.assertEqual([(i.code, i.line) for i in issues], [("E_INPUT_INVALID", 1)])
        # each within range, but the product is beyond line_minor's 28 digits: still no traceback
        issues = blocked(self, with_line(load(), 0, qty="1000000000000000", exw_unit_price="1000000000000000"))
        self.assertEqual([(i.code, i.line) for i in issues], [("E_INPUT_INVALID", 1)])
        self.assertIn("too large", issues[0].message)
        issues = blocked(self, dict(load(), currency="usd"))
        self.assertEqual(codes(landed_dicts(issues)), ["E_INPUT_INVALID"])
        self.assertIn("currency", issues[0].message)

    def test_pack_invalid(self):
        def broken(obj):
            obj["destination"]["customs_value_basis"] = "cfr"
        with temp_dir() as tmp:
            roots = zz_copy(tmp, pack=broken)
            self.assertEqual(codes(landed_dicts(blocked(self, load(), roots=roots))), ["E_PACK_INVALID"])

    def test_fee_currency_missing(self):
        with temp_dir() as tmp:
            def eur(obj):
                obj["fees"][1]["currency"] = "EUR"
            r = run_landed(roots=zz_copy(tmp, fees=eur))
        for line in r["lines"]:
            self.assertIn("fees", line["incomplete"])
        self.assertEqual([x["fees"] for x in r["lines"]], [3096, 1166, 1336])  # the percent fee 5598 alone
        self.assertIn("EUR", missing_reason(r, None, "fee Test fixed fee"))
        self.assertFalse(r["complete"])

    def test_min_in_eur(self):
        def eur(rows):
            rows[0]["min_currency"] = "EUR"  # duty 6302 standard, 0.90 per kg
        with temp_dir() as tmp:
            roots = zz_copy(tmp, rates=eur)
            r = run_landed(roots=roots)
            self.assertIsNone(r["lines"][0]["duty"])
            self.assertIn("EUR", missing_reason(r, 1, "duty"))
            rates_file = save_rates(tmp, "ecb_daily.xml", fx.parse_ecb)
            r = run_landed(roots=roots, data_dir=tmp, rates_file=rates_file)
        self.assertEqual((r["lines"][0]["duty"], r["lines"][0]["duty_basis"]), (181440, "min_per_kg"))
        self.assertIn(("rates " + rates_file), [s["from"] for s in r["sources"]])

    def test_show_in_uzs(self):
        with temp_dir() as tmp:
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            r = run_landed(data_dir=tmp, rates_file=rates_file, show_in="UZS")
        s = r["show_in"]
        self.assertEqual(s["landed"], 39919563112)
        self.assertEqual(s["rate_text"], "1 USD = 12850.45 UZS")
        self.assertEqual((s["currency"], s["source"], s["rate_date"], s["rate_type"]),
                         ("UZS", "cbu", "2026-12-05", "official"))
        self.assertEqual(s["credit"], "Central Bank of the Republic of Uzbekistan")
        self.assertEqual(s["vat"], 4738552036)  # 3687.46 USD x 12850.45 = 47385520.357 UZS, rounded once
        self.assertEqual(len(s["per_unit"]), 3)
        self.assertIn("rates " + rates_file, [x["from"] for x in r["sources"]])
        self.assertNotIn("W_RATE_DATE", codes(r["issues"]))

    def test_rate_date_far(self):
        with temp_dir() as tmp:
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            r = run_landed(data_dir=tmp, rates_file=rates_file, show_in="UZS", shipment_date="2026-12-20")
        self.assertIn("W_RATE_DATE", codes(r["issues"]))

    def test_show_in_needs_a_table(self):
        self.assertEqual(codes(landed_dicts(blocked(self, dict(load(), show_in="UZS")))), ["E_INPUT_INVALID"])
        with temp_dir() as tmp:
            rates_file = save_rates(tmp, "ecb_daily.xml", fx.parse_ecb)  # no UZS in the ECB table
            with self.assertRaises(landed.LandedError) as ctx:
                run_landed(data_dir=tmp, rates_file=rates_file, show_in="UZS")
        self.assertEqual(codes(landed_dicts(ctx.exception.issues)), ["E_RATE_MISSING"])

    def test_rates_file_invalid(self):
        with temp_dir() as tmp:
            with self.assertRaises(landed.LandedError) as ctx:
                run_landed(data_dir=tmp, rates_file="rates/none.json")
            self.assertEqual(codes(landed_dicts(ctx.exception.issues)), ["E_RATE_FILE_INVALID"])
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            obj = json.loads((tmp / rates_file).read_text(encoding="utf-8"))
            obj["units"]["USD"] = 0
            (tmp / rates_file).write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(landed.LandedError) as ctx:
                run_landed(data_dir=tmp, rates_file=rates_file, show_in="UZS")
            self.assertEqual(codes(landed_dicts(ctx.exception.issues)), ["E_RATE_FILE_INVALID"])

    def test_generic_mode(self):
        r = run_landed(destination="QQ")
        for line in r["lines"]:
            self.assertEqual((line["duty"], line["excise"], line["vat"]), (None, None, None))
        self.assertIn("W_CUSTOMS_BASIS_ASSUMED", codes(r["issues"]))
        self.assertFalse(r["complete"])
        self.assertEqual([x["customs_value"] for x in r["lines"]], [1501015, 723489, 574496])  # cif assumed
        r = run_landed(destination="QQ", extra_rates=[GIVEN_DUTY])
        self.assertEqual(r["lines"][1]["duty"], 72349)
        self.assertIn({"item": "duty 6302 (standard)", "source": "broker e-mail 2026-12-01",
                       "checked_on": "2026-12-01", "from": "given"}, r["sources"])

    def test_given_row_replaces_pack_row(self):
        given = dict(GIVEN_DUTY, ad_valorem_percent="8")
        r = run_landed(extra_rates=[given])
        self.assertEqual(r["lines"][1]["duty"], 57879)  # 8 % of 723489; the pack's minimum is gone with its row
        self.assertEqual(r["lines"][0]["duty_basis"], "ad_valorem")
        froms = {s["item"]: s["from"] for s in r["sources"]}
        self.assertEqual(froms["duty 6302 (standard)"], "given")
        bad = dict(GIVEN_DUTY, ad_valorem_percent=10)  # a JSON number, as in a pack file, is refused
        self.assertEqual(codes(landed_dicts(blocked(self, dict(load(), extra_rates=[bad])))), ["E_INPUT_INVALID"])

    def test_sea_rules(self):
        r = run_landed(mode="sea")
        self.assertEqual(r["at_rule"]["CIF"], 2799000)
        self.assertIn("FOB", r["at_rule"])
        r = run_landed(mode="road")
        self.assertNotIn("CIF", r["at_rule"])

    def test_stale_row(self):
        r = run_landed(today=date(2027, 12, 6))
        stale = [i["message"] for i in r["issues"] if i["code"] == "W_RATE_STALE"]
        for item in ("duty 6302 (standard)", "duty 630260 (standard)", "excise 63 (standard)", "vat * (standard)",
                     "duty 630221 (ZZ-TR PTA)", "fee Test percent fee", "fee Test fixed fee"):
            self.assertEqual(len([m for m in stale if item in m]), 1, item)
        self.assertTrue(all("2026-11-01" in m for m in stale))

    def test_alloc_basis_missing(self):
        issues = blocked(self, with_line(load(), 1, gross_kg=None))
        self.assertEqual([(i.code, i.line) for i in issues], [("E_ALLOC_BASIS", 2)])
        issues = blocked(self, dict(with_line(load(), 2, boxes=None), allocate_by="boxes"))
        self.assertEqual([(i.code, i.line) for i in issues], [("E_ALLOC_BASIS", 3)])

    def test_alloc_zero_sum(self):
        data = load()
        for line in data["lines"]:
            line["gross_kg"] = "0"
        self.assertEqual(codes(landed_dicts(blocked(self, data))), ["E_ALLOC_BASIS"])

    def test_allocate_by_value_and_boxes(self):
        r = run_landed(allocate_by="value")
        self.assertEqual([x["main_carriage"] for x in r["lines"]], [56220, 27402, 21378])
        r = run_landed(allocate_by="boxes")
        self.assertEqual([x["main_carriage"] for x in r["lines"]], [60000, 20000, 25000])

    def test_cli_blocked(self):
        with temp_dir() as tmp:
            shutil.copytree(str(PACKS / "zz"), str(tmp / "packs" / "zz"))
            path = tmp / "input.json"
            path.write_text(json.dumps(with_line(load(), 1, gross_kg=None), ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "cost", "landed", str(path), "--today", "2026-12-06")
        self.assertEqual(code, 2)
        self.assertEqual(codes(out["errors"]), ["E_ALLOC_BASIS"])

    def test_cli_landed(self):
        with temp_dir() as tmp:
            shutil.copytree(str(PACKS / "zz"), str(tmp / "packs" / "zz"))
            path = tmp / "input.json"
            path.write_text(json.dumps(load(), ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "cost", "landed", str(path), "--today", "2026-12-06")
            self.assertEqual((code, out["totals"]["landed"]), (0, 3106472))
            code, out = run_cli("--data", str(tmp), "cost", "landed", str(path), "--today", "6.12.2026")
            self.assertEqual((code, codes(out["errors"])), (2, ["E_INPUT_INVALID"]))

    def test_cli_cbm_chargeable(self):
        code, out = run_cli("cost", "cbm", "--dims", "60x40x30", "--boxes", "210")
        self.assertEqual((code, out["cbm"]), (0, "15.120"))
        code, out = run_cli("cost", "chargeable", "--gross", "3688", "--volume", "15.12", "--mode", "road")
        self.assertEqual((code, out["chargeable_kg"]), (0, "5034.96"))
        self.assertIn("forwarder", out["note"])
        code, out = run_cli("cost", "chargeable", "--gross", "3688", "--volume", "15.12", "--mode", "rail")
        self.assertEqual((code, codes(out["errors"])), (2, ["E_INPUT_INVALID"]))
        code, out = run_cli("cost", "cbm", "--dims", "60x40", "--boxes", "210")
        self.assertEqual((code, codes(out["errors"])), (2, ["E_INPUT_INVALID"]))

    def test_hs_typed_forms(self):
        r = run_data(with_line(load(), 0, hs_code="6302.21"))
        self.assertEqual((r["lines"][0]["lookup_code"], r["lines"][0]["duty"]), ("630221", 172800))
        for typed in ("63O2", "63022"):
            issues = blocked(self, with_line(load(), 0, hs_code=typed))
            self.assertEqual([(i.code, i.line) for i in issues], [("E_INPUT_INVALID", 1)])

    def test_preferential_chosen(self):
        r = run_landed(regime="ZZ-TR PTA")
        L = r["lines"]
        self.assertEqual(L[0]["duty"], 30020)
        self.assertEqual(L[0]["alternatives"][0]["regime"], "standard")
        self.assertEqual(L[0]["alternatives"][0]["duty"], 172800)
        self.assertEqual([x["duty"] for x in L[1:]], [72349, 28725])
        fallback = [i["line"] for i in r["issues"] if i["code"] == "W_REGIME_FALLBACK"]
        self.assertEqual(fallback, [2, 3])
        self.assertEqual([x["excise"] for x in L], [0, 0, 0])
        self.assertEqual([x["vat"] for x in L], [183724, 95501, 72387])
        self.assertEqual(r["totals"]["landed"], 2963692)

    def test_cbm_chargeable(self):
        self.assertEqual(landed.cbm(60, 40, 30, 210), Decimal("15.120"))
        self.assertEqual(landed.chargeable_kg(Decimal("3688"), Decimal("15.12"), "road"), Decimal("5034.96"))
        self.assertEqual(landed.chargeable_kg(Decimal("3688"), Decimal("1"), "sea"), Decimal("3688.00"))
        with self.assertRaises(ValueError):
            landed.chargeable_kg(Decimal("1"), Decimal("1"), "rail")

    # ------------------------------------------------------------ controller rulings (R5, R7)
    def _banded(self, tmp, bands=None, brv=None):
        def fees(obj):
            fee = copy.deepcopy(BANDED)
            if bands is not None:
                fee["bands"] = bands
            obj["fees"] = [fee]

        def pack(obj):
            obj["base_amounts"] = {"BRV": dict(BRV, **(brv or {}))}
        return zz_copy(tmp, pack=pack, fees=fees)

    def test_banded_fee(self):
        with temp_dir() as tmp:
            roots = self._banded(tmp)
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            r = run_landed(roots=roots, data_dir=tmp, rates_file=rates_file)
            self.assertEqual(r["totals"]["customs_value"], 2799000)
            self.assertEqual([x["fees"] for x in r["lines"]], [4735, 1783, 2042])  # 8560 by gross weight
            self.assertNotIn("W_FEE_BAND_EDGE", codes(r["issues"]))
            self.assertIn("base amount BRV", [s["item"] for s in r["sources"]])
            self.assertTrue(r["complete"])
            r = run_landed(roots=roots, data_dir=tmp)
        self.assertEqual([x["fees"] for x in r["lines"]], [None, None, None])
        self.assertIn("UZS", missing_reason(r, None, "fee Test banded fee"))

    def test_banded_fee_edge(self):
        bands = copy.deepcopy(BANDED["bands"])
        bands[1]["to"] = bands[2]["from"] = "27990"
        with temp_dir() as tmp:
            roots = self._banded(tmp, bands=bands)
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            r = run_landed(roots=roots, data_dir=tmp, rates_file=rates_file)
        edge = [i["message"] for i in r["issues"] if i["code"] == "W_FEE_BAND_EDGE"]
        self.assertEqual(len(edge), 1)
        self.assertIn("Test banded fee", edge[0])
        self.assertIn("27990", edge[0])
        self.assertEqual(r["totals"]["fees"], 5136)  # band 1.5: 660000 UZS

    def test_base_amount_not_yet_valid(self):
        with temp_dir() as tmp:
            roots = self._banded(tmp, brv={"valid_from": "2027-01-01"})
            rates_file = save_rates(tmp, "cbu.json", fx.parse_cbu)
            r = run_landed(roots=roots, data_dir=tmp, rates_file=rates_file)
        self.assertEqual([x["fees"] for x in r["lines"]], [None, None, None])
        self.assertIn("BRV", missing_reason(r, None, "fee Test banded fee"))

    def test_min_weight_assumed(self):
        def no_weight(obj):
            obj["destination"]["min_per_kg_weight"] = None
        with temp_dir() as tmp:
            r = run_landed(roots=zz_copy(tmp, pack=no_weight))
        L = r["lines"]
        self.assertEqual((L[0]["duty"], L[0]["duty_basis"]), (183600, "min_per_kg"))  # gross 2040 kg x 0.90
        self.assertEqual((L[1]["duty"], L[1]["duty_basis"]), (72349, "ad_valorem"))
        self.assertEqual(codes(r["issues"]).count("W_MIN_WEIGHT_ASSUMED"), 1)

    # ------------------------------------------------------------ review fix round 1 (I1, I2)
    def _pta_8501(self, tmp):
        """zz with PTA rows split by national subheading (8501 at 1 %, 85011000 at 0.5 %) and excise 85 at 0."""
        def rows(rs):
            rs.extend(dict(PTA_ROW, code=code, ad_valorem_percent=p)
                      for code, p in (("8501", "1"), ("85011000", "0.5")))
            rs.append(dict(PTA_ROW, tax="excise", code="85", regime="standard", ad_valorem_percent="0",
                           proof_of_origin="", source="Test source D"))
        return zz_copy(tmp, rates=rows)

    def test_alternative_national_code_needed(self):
        """Rule 4 binds the alternatives too: where the rate depends on the national subheading, no rate is guessed."""
        with temp_dir() as tmp:
            roots = self._pta_8501(tmp)
            r = run_data(with_line(load(), 0, hs_code="850110"), roots=roots)
            alt = r["lines"][0]["alternatives"]
            self.assertEqual([a["regime"] for a in alt], ["ZZ-TR PTA"])
            self.assertEqual((alt[0]["duty"], alt[0]["vat"], alt[0]["landed"]), (None, None, None))
            self.assertIn("85011000", missing_reason(r, 1, "duty (ZZ-TR PTA)"))
            self.assertIsNone(r["landed_alternative"])
            self.assertIn("landed_alternative", r["totals"]["incomplete"])
            self.assertFalse(r["complete"])
            # with the national code given, its own rows are found: standard 3 %, PTA 0.5 % of 1501015
            r = run_data(with_line(load(), 0, hs_code="850110", dest_code="85011000"), roots=roots)
            self.assertEqual(r["lines"][0]["duty"], 45030)
            self.assertEqual([(a["regime"], a["duty"]) for a in r["lines"][0]["alternatives"]], [("ZZ-TR PTA", 7505)])
            # on the preference, the standard alternative obeys the same rule
            r = run_data(with_line(dict(load(), regime="ZZ-TR PTA"), 0, hs_code="850110"), roots=roots)
        line = r["lines"][0]
        self.assertIsNone(line["duty"])
        self.assertIn("85011000", missing_reason(r, 1, "duty"))
        self.assertEqual([(a["regime"], a["duty"], a["landed"]) for a in line["alternatives"]],
                         [("standard", None, None)])
        self.assertIn("85011000", missing_reason(r, 1, "duty (standard)"))

    def test_extreme_numbers(self):
        """Every input number is bounded where it is parsed: below 1E+16 and, unless 0, at least 1E-9. Beyond that,
        Decimal overflows, Fraction hangs, or an integer prints past Python's 4300-digit limit."""
        costs = load()["costs"]
        probes = [
            ("line 2 gross_kg 1e999999999", with_line(load(), 1, gross_kg="1e999999999"), 2, "gross_kg"),
            ("line 1 qty 1e-999999999", with_line(load(), 0, qty="1e-999999999"), 1, "qty"),
            ("line 1 net_kg 1e5000", with_line(load(), 0, net_kg="1e5000"), 1, "net_kg"),
            ("costs.main_carriage 1e5000", dict(load(), costs=dict(costs, main_carriage="1e5000")), None,
             "costs.main_carriage"),
            ("costs.main_carriage 1e999999999", dict(load(), costs=dict(costs, main_carriage="1e999999999")), None,
             "costs.main_carriage"),
            ("extra_rates ad_valorem_percent 1e-999999999",
             dict(load(), extra_rates=[dict(GIVEN_DUTY, ad_valorem_percent="1e-999999999")]), None,
             "ad_valorem_percent"),
            ("line 3 boxes 10**16", with_line(load(), 2, boxes=10 ** 16), 3, "boxes"),
        ]
        for name, data, line, field in probes:
            with self.subTest(name):
                issues = blocked(self, data)
                self.assertEqual([(i.code, i.line) for i in issues], [("E_INPUT_INVALID", line)])
                self.assertIn(field, issues[0].message)
        # the edges are taken, and 0 stays valid at any exponent
        r = run_data(dict(with_line(load(), 0, net_kg="9999999999999999", exw_unit_price="0.000000001"),
                          costs=dict(costs, insurance="0E-999999999")))
        self.assertEqual((r["lines"][0]["goods"], r["totals"]["insurance"]), (0, 0))

    def test_arithmetic_error_names_field(self):
        """Decimal's own message is only its class, so check() puts the field in front. Within the bounds no input is
        known to get here; a stand-in to_minor raises as Decimal does."""
        def overflow(value, currency):
            raise Overflow([Overflow])
        with mock.patch.object(landed.money, "to_minor", overflow):
            issues = blocked(self, load())
        self.assertEqual(issues[0].code, "E_INPUT_INVALID")
        self.assertEqual(issues[0].message, "costs.export_clearance cannot be worked with (Overflow)")

    def test_cli_extreme_number(self):
        with temp_dir() as tmp:
            shutil.copytree(str(PACKS / "zz"), str(tmp / "packs" / "zz"))
            path = tmp / "input.json"
            path.write_text(json.dumps(with_line(load(), 1, gross_kg="1e999999999")), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "cost", "landed", str(path), "--today", "2026-12-06")
        self.assertEqual((code, codes(out["errors"])), (2, ["E_INPUT_INVALID"]))
        self.assertIn("gross_kg", out["errors"][0]["message"])

    def test_cbm_extreme(self):
        for args in (("1e999999999", 40, 30, 2), (60, 40, "1e-999999999", 2), (60, 40, 30, 10 ** 16)):
            with self.subTest(args), self.assertRaises(ValueError):
                landed.cbm(*args)
        with self.assertRaises(ValueError):
            landed.chargeable_kg("1e999999999", "1", "road")


def landed_dicts(issues):
    return [{"code": i.code, "line": i.line, "message": i.message} for i in issues]


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


class LineTotalTest(unittest.TestCase):
    def test_line_total_used(self):
        data = with_line(load(), 0, qty="3", exw_unit_price="3.3333333333", exw_line_total="10.00")
        r = run_data(data)
        self.assertEqual(r["lines"][0]["goods"], 1000)  # qty x unit price would give the same here; see next
        data = with_line(load(), 0, qty="3", exw_unit_price="3.3333333333", exw_line_total="10.01")
        self.assertEqual(run_data(data)["lines"][0]["goods"], 1001)

    def test_line_total_absent_unchanged(self):
        r = run_landed("zz-demo.json")
        self.assertEqual(r["at_rule"]["CIP"], 2799000)

    def test_line_total_invalid(self):
        issues = blocked(self, with_line(load(), 0, exw_line_total="10,00"))
        self.assertEqual(codes(landed_dicts(issues)), ["E_INPUT_INVALID"])
        self.assertEqual(issues[0].line, 1)
        self.assertIn("exw_line_total", issues[0].message)


if __name__ == "__main__":
    unittest.main()
