"""Country packs: format, validation, rate lookup and the code-list builder."""
import contextlib
import copy
import csv
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, codes, temp_dir

from caravan import cli, packs, xlsx

FIXTURES = ROOT / "tests" / "fixtures" / "packs"
D0 = date(2026, 12, 15)

BANDED = {
    "name": "Test clearance fee", "kind": "banded", "basis": "customs_value", "band_currency": "USD",
    "bands": [{"from": "0", "to": "10000", "amount": "1"},
              {"from": "10000", "to": "20000", "amount": "1.5"},
              {"from": "20000", "to": None, "amount": "2.5"}],
    "currency": None, "unit": "BRV", "source": "Test source F", "checked_on": "2026-11-01"}
BASE = {"BRV": {"amount": "440000", "currency": "UZS", "valid_from": "2026-09-01",
                "source": "Test source F", "checked_on": "2026-11-01"}}


def zz():
    return packs.load_pack("ZZ", roots=[FIXTURES])


def edit_json(path, change):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    change(data)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def copy_zz(into):
    dest = Path(into) / "zz"
    shutil.copytree(FIXTURES / "zz", dest)
    return dest


def append_row(pack_dir, line):
    with open(Path(pack_dir) / "rates.csv", "a", encoding="utf-8", newline="") as f:
        f.write(line + "\n")


def add_banded(pack_dir, fee_change=None, base=True):
    fee = copy.deepcopy(BANDED)
    if fee_change:
        fee_change(fee)
    edit_json(Path(pack_dir) / "fees.json", lambda d: d["fees"].append(fee))
    if base:
        edit_json(Path(pack_dir) / "pack.json", lambda d: d.update(base_amounts=copy.deepcopy(BASE)))


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


def codes_of(items):
    return [i["code"] for i in items]


class RateLookupTest(unittest.TestCase):
    def setUp(self):
        self.pack = zz()

    def test_longest_prefix_valid_on_date(self):
        r = self.pack.rate("duty", "630221", D0)
        self.assertEqual(r.status, "found")
        self.assertEqual(r.row.code, "6302")
        self.assertEqual(r.row.ad_valorem, D("10"))
        self.assertEqual(r.row.min_per_kg, D("0.90"))
        self.assertEqual(r.row.min_currency, "USD")

    def test_old_row_before_its_end(self):
        self.assertEqual(self.pack.rate("duty", "630221", date(2025, 6, 1)).row.ad_valorem, D("20"))

    def test_longer_prefix_wins(self):
        self.assertEqual(self.pack.rate("duty", "630260", D0).row.ad_valorem, D("5"))

    def test_longer_row_not_yet_valid_is_ignored(self):
        r = self.pack.rate("duty", "630260", date(2025, 6, 1))
        self.assertEqual((r.status, r.row.code, r.row.ad_valorem), ("found", "6302", D("20")))

    def test_preferential_separate(self):
        self.assertEqual(self.pack.rate("duty", "630221", D0, regime="ZZ-TR PTA").row.ad_valorem, D("2"))
        alt = self.pack.alternatives("duty", "630221", D0)
        self.assertEqual(alt[0].proof_of_origin, "certificate of origin (test)")
        self.assertEqual([a.regime for a in alt], ["ZZ-TR PTA"])
        self.assertEqual(self.pack.alternatives("duty", "630260", D0), [])

    def test_missing_rate_is_none(self):
        r = self.pack.rate("duty", "999911", D0)
        self.assertEqual(r.status, "found")
        self.assertIsNone(r.row.ad_valorem)

    def test_zero_rate_is_zero(self):
        self.assertEqual(self.pack.rate("excise", "630221", D0).row.ad_valorem, D("0"))

    def test_no_row(self):
        r = self.pack.rate("duty", "010121", D0)
        self.assertEqual((r.status, r.row, r.candidates), ("no_row", None, []))

    def test_national_code_needed(self):
        r = self.pack.rate("duty", "850110", D0)
        self.assertEqual(r.status, "national_code_needed")
        self.assertEqual(r.candidates, ["85011000"])
        self.assertEqual(r.row.code, "8501")  # applies to the subheadings not in candidates
        self.assertIn("not listed", r.reason)

    def test_vat_star(self):
        self.assertEqual(self.pack.rate("vat", "630221", D0).row.ad_valorem, D("12"))

    def test_heading_row_kept(self):
        r = self.pack.rate("duty", "8501", D0)
        self.assertEqual((r.status, r.candidates, r.row.code), ("national_code_needed", ["85011000"], "8501"))

    def test_code_is_normalised(self):
        self.assertEqual(self.pack.rate("duty", "6302.60.00.00.00", D0).row.ad_valorem, D("5"))
        self.assertEqual(self.pack.rate("duty", " 6302 60 ", D0).row.ad_valorem, D("5"))

    def test_bad_code_is_refused(self):
        for bad in ("63O2", "", "*", "6302-60"):
            with self.assertRaises(ValueError, msg=bad):
                self.pack.rate("duty", bad, D0)

    def test_stale(self):
        self.assertTrue(packs.stale(date(2025, 11, 6), date(2026, 12, 6)))
        self.assertFalse(packs.stale(date(2025, 12, 6), date(2026, 12, 6)))
        self.assertFalse(packs.stale(date(2026, 1, 6), date(2026, 12, 6)))
        self.assertFalse(packs.stale(date(2023, 2, 28), date(2024, 2, 29)))  # Feb 29 counts as Feb 28
        self.assertTrue(packs.stale(date(2023, 2, 27), date(2024, 2, 29)))

    def test_generic_mode(self):
        self.assertIsNone(packs.load_pack("QQ", roots=[FIXTURES]))

    def test_loaded_fields(self):
        p = self.pack
        self.assertEqual((p.country, p.roles, p.currency, p.fx_source), ("ZZ", ["origin", "destination"], "USD", "file"))
        self.assertEqual(p.destination["customs_value_basis"], "cif")
        self.assertEqual([f.kind for f in p.fees], ["percent", "fixed"])
        self.assertEqual((p.fees[0].percent, p.fees[1].amount, p.fees[1].currency), (D("0.2"), D("20.00"), "USD"))
        self.assertEqual(p.base_amounts, {})
        self.assertEqual(p.codes()["630260000000"], "Test havlu takımı")
        self.assertEqual(len(p.codes()), 3)

    def test_roots_and_data_dir(self):
        with temp_dir() as tmp:
            copy_zz(tmp / "data" / "packs")
            self.assertIsNone(packs.load_pack("zz", roots=[tmp / "none"]))
            self.assertEqual(packs.load_pack("zz", data_dir=tmp / "data", roots=[tmp / "data" / "packs"]).country, "ZZ")
            with mock.patch.object(packs, "PLUGIN_PACKS", tmp / "empty"):
                self.assertIsNotNone(packs.load_pack("zz", data_dir=tmp / "data"))  # default roots: plugin, then <data>/packs
                self.assertIsNone(packs.load_pack("zz"))

    def test_codes_fall_back_to_data_folder(self):
        with temp_dir() as tmp:
            plugin_root = tmp / "plugin"
            d = copy_zz(plugin_root)
            (d / "codes.csv").unlink()
            edit_json(d / "pack.json", lambda j: j["files"].pop("codes.csv"))
            self.assertEqual(packs.load_pack("zz", roots=[plugin_root]).codes(), {})
            (tmp / "data" / "packs" / "zz").mkdir(parents=True)
            shutil.copy(FIXTURES / "zz" / "codes.csv", tmp / "data" / "packs" / "zz" / "codes.csv")
            pack = packs.load_pack("zz", data_dir=tmp / "data", roots=[plugin_root])
            self.assertEqual(len(pack.codes()), 3)

    def test_load_refuses_a_broken_pack(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            append_row(d, "duty,63,standard,2026-01-01,,1,,,,,2026-11-01,")
            with self.assertRaises(packs.PackError):
                packs.load_pack("zz", roots=[tmp])


class ValidateTest(unittest.TestCase):
    def check(self, change=None, today=D0):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            if change:
                change(d)
            return packs.validate_pack(d, today=today)

    def assertInvalid(self, issues, *fragments):
        self.assertTrue(issues, "expected issues")
        self.assertEqual(set(codes(issues)), {"E_PACK_INVALID"})
        text = " | ".join(i.message for i in issues)
        for fragment in fragments:
            self.assertIn(fragment, text)

    def test_fixture_is_valid(self):
        self.assertEqual(packs.validate_pack(FIXTURES / "zz", today=D0), [])

    def test_validate_unsourced_row(self):
        def change(d):
            text = (d / "rates.csv").read_text(encoding="utf-8")
            (d / "rates.csv").write_text(text.replace("duty,630260,standard,2026-01-01,,5,,,,Test source B",
                                                      "duty,630260,standard,2026-01-01,,5,,,,"), encoding="utf-8")
        self.assertInvalid(self.check(change), "rates.csv", "line 4", "source")

    def test_validate_unlisted_file(self):
        issues = self.check(lambda d: (d / "extra.txt").write_text("x", encoding="utf-8"))
        self.assertInvalid(issues, "extra.txt")

    def test_validate_listed_file_missing(self):
        self.assertInvalid(self.check(lambda d: (d / "fees.json").unlink()), "fees.json")

    def test_codes_csv_may_be_unlisted_or_listed_but_absent(self):
        self.assertEqual(self.check(lambda d: (d / "codes.csv").unlink()), [])
        self.assertEqual(self.check(lambda d: edit_json(d / "pack.json", lambda j: j["files"].pop("codes.csv"))), [])
        issues = self.check(lambda d: ((d / "codes.csv").write_text("code,description\nabc,x\n", encoding="utf-8"),
                                       edit_json(d / "pack.json", lambda j: j["files"].pop("codes.csv"))))
        self.assertInvalid(issues, "codes.csv")  # present codes.csv is still checked

    def test_validate_overlap(self):
        issues = self.check(lambda d: append_row(d, "duty,6302,standard,2026-06-01,,15,,,,Test source A,2026-11-01,"))
        self.assertInvalid(issues, "rates.csv", "lines 2 and 11")

    def test_no_overlap_across_regimes(self):
        issues = self.check(lambda d: append_row(d, "duty,6302,ZZ-X PTA,2026-06-01,,1,,,proof,Test source A,2026-11-01,"))
        self.assertEqual(issues, [])

    def test_validate_dates(self):
        def bad_range(d):
            append_row(d, "duty,6301,standard,2026-01-01,2025-01-01,5,,,,Test source A,2026-11-01,")
        self.assertInvalid(self.check(bad_range), "rates.csv", "valid_to")

        def future(d):
            append_row(d, "duty,6301,standard,2026-01-01,,5,,,,Test source A,2026-12-20,")
        self.assertInvalid(self.check(future, today=date(2026, 12, 15)), "rates.csv", "checked_on")

    def test_validate_odd_code(self):
        issues = self.check(lambda d: append_row(d, "duty,63022,standard,2026-01-01,,5,,,,Test source A,2026-11-01,"))
        self.assertInvalid(issues, "rates.csv", "63022")

    def test_validate_row_fields(self):
        cases = {
            "tax": "levy,6301,standard,2026-01-01,,5,,,,S,2026-11-01,",
            "regime": "duty,6301,,2026-01-01,,5,,,,S,2026-11-01,",
            "proof_of_origin": "duty,6301,ZZ-X PTA,2026-01-01,,5,,,,S,2026-11-01,",
            "valid_from": "duty,6301,standard,,,5,,,,S,2026-11-01,",
            "ad_valorem_percent": "duty,6301,standard,2026-01-01,,five,,,,S,2026-11-01,",
            "min_currency": "duty,6301,standard,2026-01-01,,5,0.5,,,S,2026-11-01,",
            "code": "duty,630,standard,2026-01-01,,5,,,,S,2026-11-01,",
        }
        for field, line in cases.items():
            with self.subTest(field):
                self.assertInvalid(self.check(lambda d, line=line: append_row(d, line)), "rates.csv", field)

    def test_validate_rates_header(self):
        def change(d):
            text = (d / "rates.csv").read_text(encoding="utf-8")
            (d / "rates.csv").write_text(text.replace("ad_valorem_percent", "rate"), encoding="utf-8")
        self.assertInvalid(self.check(change), "rates.csv", "header")

    def test_validate_json_number(self):
        issues = self.check(lambda d: edit_json(d / "fees.json", lambda j: j["fees"][0].update(percent=0.2)))
        self.assertInvalid(issues, "fees.json", "Test percent fee")

    def test_validate_fee_rules(self):
        cases = [
            ("kind", lambda f: f.update(kind="weird")),
            ("percent", lambda f: f.update(percent=None)),
            ("source", lambda f: f.update(source="")),
            ("checked_on", lambda f: f.update(checked_on="2026-12-20")),
        ]
        for what, change in cases:
            with self.subTest(what):
                issues = self.check(lambda d, change=change: edit_json(d / "fees.json", lambda j: change(j["fees"][0])))
                self.assertInvalid(issues, "fees.json", "Test percent fee", what)

    def test_validate_pack_json(self):
        cases = {
            "roles": lambda j: j.update(roles=["importer"]),
            "fx_source": lambda j: j.update(fx_source="xyz"),
            "country": lambda j: j.update(country="zz"),
            "destination": lambda j: j.pop("destination"),
            "customs_value_basis": lambda j: j["destination"].update(customs_value_basis="exw"),
            "vat_base": lambda j: j["destination"].update(vat_base=["duty", "freight"]),
            "files": lambda j: j.update(files={}),
            "currency": lambda j: j.update(currency="usd"),
        }
        for what, change in cases.items():
            with self.subTest(what):
                issues = self.check(lambda d, change=change: edit_json(d / "pack.json", change))
                self.assertInvalid(issues, "pack.json", what)

    def test_validate_missing_or_broken_pack_json(self):
        self.assertInvalid(self.check(lambda d: (d / "pack.json").unlink()), "pack.json")
        self.assertInvalid(self.check(lambda d: (d / "pack.json").write_text("{", encoding="utf-8")), "pack.json")

    def test_validate_min_weight(self):
        def weight(value):
            return lambda d: edit_json(d / "pack.json", lambda j: j["destination"].update(min_per_kg_weight=value))
        self.assertEqual(self.check(weight(None)), [])
        self.assertEqual(self.check(weight("gross")), [])
        self.assertInvalid(self.check(weight("tare")), "pack.json", "min_per_kg_weight")

    def test_validate_base_rate_origins(self):
        def origins(value):
            return lambda d: edit_json(d / "pack.json", lambda j: j["destination"].update(base_rate_origins=value))
        self.assertEqual(self.check(origins(["TR"])), [])
        for bad in ("TR", [], ["tr"], ["TUR"], [None], ["TR", "TR"]):
            with self.subTest(bad):
                self.assertInvalid(self.check(origins(bad)), "pack.json", "base_rate_origins")

    def test_validate_codes_build_names_may_be_null(self):
        def nulls(j):
            j["codes_build"].update(sheet=None, code_column=None, description_column=None)
        self.assertEqual(self.check(lambda d: edit_json(d / "pack.json", nulls)), [])
        self.assertInvalid(self.check(lambda d: edit_json(d / "pack.json", lambda j: j["codes_build"].update(source=""))),
                           "pack.json", "codes_build")

    def test_validate_texts(self):
        good = {"export_proceeds_deadline": {"value": "180", "counted_from": "export_date",
                                             "text": {"en": "x", "tr": "y"}, "source": "Test source T", "checked_on": "2026-11-01"}}

        def with_texts(entries):
            def change(d):
                (d / "texts.json").write_text(json.dumps(entries), encoding="utf-8")
                edit_json(d / "pack.json", lambda j: j["files"].update(
                    {"texts.json": {"source": "Test source T", "checked_on": "2026-11-01"}}))
            return change
        self.assertEqual(self.check(with_texts(good)), [])
        self.assertInvalid(self.check(with_texts({"k": {"text": {"en": "x"}, "checked_on": "2026-11-01"}})),
                           "texts.json", "source")
        self.assertInvalid(self.check(with_texts({"k": {"source": "S", "checked_on": "2026-11-01"}})), "texts.json", "k")
        self.assertInvalid(self.check(with_texts({"k": {"value": 180, "source": "S", "checked_on": "2026-11-01"}})),
                           "texts.json", "value")
        also = dict(good["export_proceeds_deadline"], also_source="Test source U")
        self.assertEqual(self.check(with_texts({"k": also})), [])
        for bad in ("", " ", None, 7):
            with self.subTest(also_source=bad):
                self.assertInvalid(self.check(with_texts({"k": dict(also, also_source=bad)})), "texts.json",
                                   "also_source")
        pack = None
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            with_texts(good)(d)
            pack = packs.load_pack("zz", roots=[tmp])
        self.assertEqual(pack.texts["export_proceeds_deadline"]["value"], "180")

    def test_validate_base_amounts(self):
        def base(**change):
            def go(d):
                entry = dict(BASE["BRV"], **change)
                edit_json(d / "pack.json", lambda j: j.update(base_amounts={"BRV": entry}))
            return go
        self.assertEqual(self.check(base()), [])
        self.assertInvalid(self.check(base(amount="0")), "pack.json", "BRV")
        self.assertInvalid(self.check(base(amount=440000)), "pack.json", "BRV")
        self.assertInvalid(self.check(base(source="")), "pack.json", "BRV")
        self.assertInvalid(self.check(base(checked_on="2026-12-20")), "pack.json", "BRV")
        self.assertInvalid(self.check(base(valid_from="soon")), "pack.json", "BRV")

    def test_banded_fee_loads(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d)
            self.assertEqual(packs.validate_pack(d, today=D0), [])
            pack = packs.load_pack("zz", roots=[tmp])
        fee = pack.fees[-1]
        self.assertEqual(fee.kind, "banded")
        self.assertEqual(fee.bands[1].amount, D("1.5"))
        self.assertEqual((fee.unit, fee.band_currency, fee.basis), ("BRV", "USD", "customs_value"))
        self.assertIsNone(fee.bands[2].upper)
        self.assertEqual(pack.base_amounts["BRV"].amount, D("440000"))
        self.assertEqual(pack.base_amounts["BRV"].currency, "UZS")
        self.assertEqual(pack.base_amounts["BRV"].valid_from, date(2026, 9, 1))

    def test_band_for(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d)
            fee = packs.load_pack("zz", roots=[tmp]).fees[-1]
        b = fee.bands
        self.assertEqual(fee.band_for(D("10000")), (b[0], True))
        self.assertEqual(fee.band_for(D("10000.01")), (b[1], False))
        self.assertEqual(fee.band_for(D("0")), (b[0], False))
        self.assertEqual(fee.band_for(D("50000")), (b[2], False))
        self.assertEqual(fee.band_for(D("20000")), (b[1], True))
        self.assertEqual(fee.band_for(D("5")), (b[0], False))
        with self.assertRaises(ValueError):
            fee.band_for(D("-1"))

    def test_band_from_included(self):
        # a band whose source says "X and more" takes X itself; the edge is then settled, not flagged
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d, lambda f: f["bands"][2].update(from_included=True))
            fee = packs.load_pack("zz", roots=[tmp]).fees[-1]
        b = fee.bands
        self.assertEqual(fee.band_for(D("20000")), (b[2], False))
        self.assertEqual(fee.band_for(D("19999.99")), (b[1], False))
        self.assertEqual(fee.band_for(D("10000")), (b[0], True))
        self.assertEqual(fee.band_for(D("20000.01")), (b[2], False))

    def test_validate_banded_gap(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d, lambda fee: fee["bands"][1].update({"from": "12000"}))
            self.assertInvalid(packs.validate_pack(d, today=D0), "fees.json", "Test clearance fee")

    def test_validate_banded_unknown_unit(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d, lambda fee: fee.update(unit="XYZ"))
            self.assertInvalid(packs.validate_pack(d, today=D0), "fees.json", "XYZ")

    def test_validate_banded_rules(self):
        cases = {
            "first band": lambda f: f["bands"][0].update({"from": "1"}),
            "to above from": lambda f: f["bands"][1].update(to="10000"),
            "amount": lambda f: f["bands"][0].update(amount="0"),
            "open band": lambda f: f["bands"][0].update(to=None),
            "both currency and unit": lambda f: f.update(currency="USD"),
            "neither currency nor unit": lambda f: f.update(unit=None),
            "basis": lambda f: f.update(basis="weight"),
            "band_currency": lambda f: f.update(band_currency="usd"),
            "no bands": lambda f: f.update(bands=[]),
            "percent present": lambda f: f.update(percent="1"),
            "json number": lambda f: f["bands"][0].update(amount=1),
            "from_included not a boolean": lambda f: f["bands"][2].update(from_included="yes"),
            "from_included on the first band": lambda f: f["bands"][0].update(from_included=True),
        }
        for what, change in cases.items():
            with self.subTest(what), temp_dir() as tmp:
                d = copy_zz(tmp)
                add_banded(d, change)
                self.assertInvalid(packs.validate_pack(d, today=D0), "fees.json", "Test clearance fee")

    def test_banded_with_currency_instead_of_unit(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            add_banded(d, lambda f: f.update(currency="UZS", unit=None), base=False)
            self.assertEqual(packs.validate_pack(d, today=D0), [])


class CliPackTest(unittest.TestCase):
    def test_list_check_lookup(self):
        with temp_dir() as tmp:
            copy_zz(tmp / "data" / "packs")
            data = str(tmp / "data")
            code, out = run("--data", data, "pack", "list")
            self.assertEqual(code, 0)
            self.assertEqual([p for p in out["packs"] if p["country"] == "ZZ"], [{"country": "ZZ", "name": "Zedland (test fixture)",
                                             "roles": ["origin", "destination"], "version": "test-1"}])
            code, out = run("--data", data, "pack", "check", "zz")
            self.assertEqual((code, out["issues"]), (0, []))
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "6302.21", "--date", "2026-12-15")
            self.assertEqual(code, 0)
            self.assertEqual((out["status"], out["row"]["ad_valorem"], out["row"]["source"], out["row"]["checked_on"]),
                             ("found", "10", "Test source A", "2026-11-01"))
            self.assertEqual(out["warnings"], [])
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "630221", "--date", "2026-12-15",
                            "--regime", "ZZ-TR PTA")
            self.assertEqual(out["row"]["proof_of_origin"], "certificate of origin (test)")
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "850110", "--date", "2026-12-15")
            self.assertEqual((out["status"], out["candidates"]), ("national_code_needed", ["85011000"]))
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "999911", "--date", "2026-12-15")
            self.assertIsNone(out["row"]["ad_valorem"])

    def test_lookup_stale_and_errors(self):
        with temp_dir() as tmp:
            d = copy_zz(tmp / "data" / "packs")
            data = str(tmp / "data")
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "630260", "--date", "2027-12-15")
            self.assertEqual((code, [w["code"] for w in out["warnings"]]), (0, ["W_RATE_STALE"]))
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "63O2")
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "6302", "--date", "tomorrow")
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
            code, out = run("--data", data, "pack", "lookup", "qq", "duty", "6302")
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_PACK_NOT_FOUND"]))
            self.assertIn('"%s"' % (Path(data) / "packs"), out["errors"][0]["message"])  # fix wave 2: quoted path
            append_row(d, "duty,63,standard,2026-01-01,,1,,,,,2026-11-01,")
            code, out = run("--data", data, "pack", "check", "zz")
            self.assertEqual((code, set(codes_of(out["issues"]))), (2, {"E_PACK_INVALID"}))
            code, out = run("--data", data, "pack", "lookup", "zz", "duty", "6302")
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_PACK_INVALID"]))

    def test_lookup_refuses_a_malformed_code(self):
        with temp_dir() as tmp:
            copy_zz(tmp / "data" / "packs")
            data = str(tmp / "data")
            for bad in ("40110", "630", "6302211", "٦٣٠٢٢١"):
                with self.subTest(bad):
                    code, out = run("--data", data, "pack", "lookup", "zz", "duty", bad)
                    self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))

    def test_number_format_and_legacy_encoding_are_checked(self):
        for key, bad in (("number_format", "us"), ("legacy_encoding", "no-such-codec"), ("legacy_encoding", 5)):
            with self.subTest(key), temp_dir() as tmp:
                d = copy_zz(tmp)
                raw = json.loads((d / "pack.json").read_text(encoding="utf-8"))
                raw[key] = bad
                (d / "pack.json").write_text(json.dumps(raw), encoding="utf-8")
                issues = packs.validate_pack(d, today=D0)
                self.assertEqual({i.code for i in issues}, {"E_PACK_INVALID"})
                self.assertIn(key, issues[0].message)
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            raw = json.loads((d / "pack.json").read_text(encoding="utf-8"))
            raw.update(number_format="space_comma", legacy_encoding="cp1251")
            (d / "pack.json").write_text(json.dumps(raw), encoding="utf-8")
            self.assertEqual(packs.validate_pack(d, today=D0), [])

    def test_pack_codes_are_ascii_digits(self):
        arabic_indic = "٦٣٠٢"
        with self.assertRaises(ValueError):
            packs.normalise_code(arabic_indic)
        with temp_dir() as tmp:
            d = copy_zz(tmp)
            append_row(d, "duty,%s,standard,2026-01-01,,1,,,,,2026-11-01," % arabic_indic)
            self.assertEqual({i.code for i in packs.validate_pack(d, today=D0)}, {"E_PACK_INVALID"})

    def test_pack_numbers_are_bounded(self):
        for bad in ("1e999999999", "1e-999999999", "1e16"):
            with self.subTest(bad), temp_dir() as tmp:
                d = copy_zz(tmp)
                append_row(d, "duty,61,standard,2026-01-01,,%s,,,,Test source A,2026-11-01," % bad)
                self.assertEqual({i.code for i in packs.validate_pack(d, today=D0)}, {"E_PACK_INVALID"})
        with temp_dir() as tmp:  # zero stays allowed
            d = copy_zz(tmp)
            append_row(d, "duty,61,standard,2026-01-01,,0,,,,Test source A,2026-11-01,")
            self.assertEqual(packs.validate_pack(d, today=D0), [])


class BuildCodesTest(unittest.TestCase):
    def setUp(self):
        ctx = temp_dir()
        self.tmp = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        self.pack_dir = copy_zz(self.tmp / "data" / "packs")
        self.data = str(self.tmp / "data")

    def written(self):
        with open(self.pack_dir / "codes.csv", encoding="utf-8", newline="") as f:
            return list(csv.reader(f))

    def build(self, *args):
        return run("--data", self.data, "pack", "build-codes", "zz", *[str(a) for a in args])

    def test_build_codes_keeps_zeros(self):
        rows = [["Official title"], ["Code", "Description"], ["1", "2"],
                ["040110000000", "Test milk"],        # text cell, leading zero kept
                [40110000000, "Test milk again"],      # number cell, the zero was lost: same code, first description wins
                [40120000000, "Test cream"],           # number cell, the zero was lost
                ["6301.10.00.00.00", "Test blanket"],  # dots go
                ["63.01", "Test heading"],
                [None, "continuation of the line above"],
                ["", "x"], ["Notes", "x"], ["12", "short"], [6301.5, "float"]]
        src = self.tmp / "codes.xlsx"
        xlsx.write_workbook(src, [("Sheet1", rows)])
        code, out = self.build(src)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.written(), [["code", "description"], ["040110000000", "Test milk"],
                                          ["040120000000", "Test cream"], ["630110000000", "Test blanket"],
                                          ["6301", "Test heading"]])
        warn = [w for w in out["warnings"] if w["code"] == "W_HS_LEADING_ZERO"]
        self.assertEqual([w["line"] for w in warn], [5, 6])
        self.assertIn("40110000000", warn[0]["message"])
        self.assertEqual(out["count"], 4)
        self.assertEqual(out["files"][0]["sheet"], "Sheet1")

    def test_build_codes_from_csv_and_several_files(self):
        a = self.tmp / "a.csv"
        a.write_text("Code,Desc\n6301.10,First A\n6302,Only A\n", encoding="utf-8")
        b = self.tmp / "b.xlsx"
        xlsx.write_workbook(b, [("Other", [["6301.10", "First B"], ["8501", "Only B"]])])
        code, out = self.build(a, b, "--sheet", "Other")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.written(), [["code", "description"], ["630110", "First A"], ["6302", "Only A"],
                                          ["8501", "Only B"]])

    def test_build_codes_first_sheet_when_none_named(self):
        edit_json(self.pack_dir / "pack.json", lambda j: j["codes_build"].update(sheet=None))
        src = self.tmp / "c.xlsx"
        xlsx.write_workbook(src, [("Sayfa1", [["8501", "First sheet"]]), ("Old", [["9999", "Other sheet"]])])
        code, out = self.build(src)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.written()[1:], [["8501", "First sheet"]])
        self.assertEqual(out["files"][0]["sheet"], "Sayfa1")

    def test_build_codes_needs_names(self):
        def nulls(j):
            j["codes_build"].update(sheet=None, code_column=None, description_column=None)
        edit_json(self.pack_dir / "pack.json", nulls)
        src = self.tmp / "n.xlsx"
        xlsx.write_workbook(src, [("Sheet1", [["8501", "Test motor"]])])
        before = (self.pack_dir / "codes.csv").read_bytes()
        code, out = self.build(src)
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
        self.assertIn("--code-column", out["errors"][0]["message"])
        self.assertEqual((self.pack_dir / "codes.csv").read_bytes(), before)  # no file written on an error
        code, out = self.build(src, "--code-column", "A")
        self.assertIn("--description-column", out["errors"][0]["message"])
        code, out = self.build(src, "--sheet", "Sheet1", "--code-column", "A", "--description-column", "B")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.written()[1:], [["8501", "Test motor"]])

    def test_build_codes_sheet_name_needed_for_the_named_option(self):
        src = self.tmp / "n.xlsx"
        xlsx.write_workbook(src, [("Sheet1", [["8501", "Test motor"]])])
        code, out = self.build(src, "--sheet", "Nope")
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
        self.assertIn("Nope", out["errors"][0]["message"])

    def test_build_codes_refuses_xls(self):
        before = (self.pack_dir / "codes.csv").read_bytes()
        by_name = self.tmp / "old.xls"
        by_name.write_bytes(b"whatever")
        sneaky = self.tmp / "old.dat"
        sneaky.write_bytes(bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 64)
        for path in (by_name, sneaky):
            with self.subTest(path.name):
                code, out = self.build(path)
                self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
                self.assertIn(".xlsx", out["errors"][0]["message"])
                self.assertIn("CSV", out["errors"][0]["message"])
        self.assertEqual((self.pack_dir / "codes.csv").read_bytes(), before)

    def test_build_codes_never_breaks_its_pack(self):
        edit_json(self.pack_dir / "pack.json", lambda j: j["files"].pop("codes.csv"))
        (self.pack_dir / "codes.csv").unlink()
        src = self.tmp / "p.csv"
        src.write_text("8501,Test motor\n", encoding="utf-8")
        code, out = self.build(src)
        self.assertEqual(code, 0, out)
        code, out = run("--data", self.data, "pack", "check", "zz")
        self.assertEqual((code, out["issues"]), (0, []))
        pack = packs.load_pack("zz", data_dir=self.data, roots=[self.tmp / "data" / "packs"])
        self.assertEqual(pack.codes(), {"8501": "Test motor"})

    def test_build_codes_errors(self):
        code, out = self.build(self.tmp / "missing.xlsx")
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
        bad = self.tmp / "bad.xlsx"
        bad.write_bytes(b"not a zip")
        code, out = self.build(bad)
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))
        empty = self.tmp / "empty.csv"
        empty.write_text("Code,Desc\n", encoding="utf-8")
        code, out = self.build(empty)
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_INPUT_INVALID"]))  # nothing to write
        code, out = run("--data", self.data, "pack", "build-codes", "qq", str(empty))
        self.assertEqual((code, codes_of(out["errors"])), (2, ["E_PACK_NOT_FOUND"]))

    def test_build_codes_writes_to_data_when_pack_is_in_plugin(self):
        # the pack folder is found in the plugin root; codes.csv still goes to <data>/packs/<cc>/
        plugin_root = self.tmp / "plugin"
        copy_zz(plugin_root)
        shutil.rmtree(self.pack_dir)
        src = self.tmp / "p.csv"
        src.write_text("8501,Test motor\n", encoding="utf-8")
        with mock.patch.object(packs, "PLUGIN_PACKS", plugin_root):
            code, out = self.build(src)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.written()[1:], [["8501", "Test motor"]])


class ShippedPackDates(unittest.TestCase):
    """Final review M4: a shipped pack's metadata keeps up with its files. Each file's checked_on in pack.json is not
    older than the latest check date written inside the file, and the pack version (a date) is not older than any of
    them, so that pack list shows a new version when a file changed."""

    def test_checked_on_and_version_follow_the_files(self):
        import re
        root = Path(__file__).resolve().parents[1] / "plugins" / "caravan" / "packs"
        for meta_path in sorted(root.glob("*/pack.json")):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            for name, entry in meta["files"].items():
                text = (meta_path.parent / name).read_text(encoding="utf-8")
                inside = re.findall(r'checked(?:_on"?:? "| on | )(\d{4}-\d{2}-\d{2})', text)
                with self.subTest(pack=meta_path.parent.name, file=name):
                    if inside:
                        self.assertGreaterEqual(entry["checked_on"], max(inside))
                    self.assertGreaterEqual(meta["version"], entry["checked_on"])

if __name__ == "__main__":
    unittest.main()
