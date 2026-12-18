import contextlib
import io
import json
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, temp_dir

from caravan import cli, fetch, landed, packs, wits

FIX = ROOT / "tests" / "fixtures" / "wits" / "tr-uz-630221.json"
TODAY = date(2026, 12, 11)


def records():
    return wits.parse(FIX.read_bytes(), "2026-12-11T10:00:00Z")


def fake_download(body=None, calls=None):
    def download(url, dest, **kw):
        (calls if calls is not None else []).append((url, Path(dest), kw))
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = FIX.read_bytes() if body is None else body
        dest.write_bytes(data)
        dest.with_name(dest.name + ".meta.json").write_text(json.dumps(
            {"url": url, "retrieved_at": "2026-12-11T10:00:00Z", "sha256": "0" * 64, "bytes": len(data)}), encoding="utf-8")
        return dest
    return download


def run(*args, download=None):
    out = io.StringIO()
    with mock.patch.object(fetch, "download", download or fake_download()), contextlib.redirect_stdout(out):
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


class ParseTest(unittest.TestCase):
    def test_sdmx_records(self):
        recs = records()
        self.assertEqual(len(recs), 4)
        got = {(r["tariff_type"], r["year"]): r["rate"] for r in recs}
        self.assertEqual(got, {("MFN", 2020): D("15.0"), ("MFN", 2021): D("15.0"),
                               ("PREF", 2020): D("5.0"), ("PREF", 2021): D("4.5")})
        self.assertEqual({r["lines"] for r in recs}, {12})
        self.assertEqual({r["nomen"] for r in recs}, {"H5"})

    def test_flat_records(self):
        body = json.dumps({"x": [{"TARIFFTYPE": "MFN", "SimpleAverage": 7.5, "TOTALNOOFLINES": 3,
                                  "NOMENCODE": "H4", "Year": 2019}]}).encode()
        recs = wits.parse(body, "t")
        self.assertEqual([(r["tariff_type"], r["rate"], r["lines"], r["year"]) for r in recs],
                         [("MFN", D("7.5"), 3, 2019)])

    def test_not_json_and_empty(self):
        with self.assertRaises(wits.WitsInvalid):
            wits.parse(b"<xml/>", "t")
        self.assertEqual(wits.parse(b"{}", "t"), [])


class RowsTest(unittest.TestCase):
    def test_wits_rows_shape(self):
        rows = wits.rate_rows(records(), "630221", TODAY)
        self.assertEqual([(r["regime"], r["ad_valorem_percent"], r["valid_from"]) for r in rows],
                         [("standard", "15", "2021-01-01"), ("wits-pref", "4.5", "2021-01-01")])
        self.assertEqual(rows[0]["source"], "WITS (UNCTAD TRAINS), HS-6 simple average of 12 national lines, 2021")
        self.assertEqual(rows[1]["proof_of_origin"], "[TO CONFIRM] which agreement and proof")
        self.assertEqual(rows[0]["note"], "HS-6 average; the national line may differ \u2014 confirm with a customs broker")
        for i, row in enumerate(rows, 1):
            got = landed._given_row(row, "extra_rates row %d" % i, i, TODAY)
            self.assertEqual((got.tax, got.code, got.valid_to), ("duty", "630221", None))
            self.assertEqual(got.checked_on, TODAY)
            self.assertEqual(set(row), set(packs.RATES_HEADER))


class TariffCommandTest(unittest.TestCase):
    def test_prints_and_saves_rows(self):
        with temp_dir() as tmp:
            calls = []
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", "--partner", "TR", "--today", "2026-12-11",
                            download=fake_download(calls=calls))
            self.assertEqual(code, 0)
            url, dest, kw = calls[0]
            self.assertIn("reporter/860/partner/792/product/630221/year/All/", url)
            self.assertEqual(dest.parent, tmp / "fetches" / "wits")
            self.assertEqual(out["year"], 2021)
            self.assertEqual([r["regime"] for r in out["extra_rates"]], ["standard", "wits-pref"])
            codes = [w["code"] for w in out["warnings"]]
            self.assertIn("W_TARIFF_AVERAGE", codes)
            self.assertIn("W_RATE_STALE", codes)  # 2021 data, 2026 today
            self.assertEqual(out["credit"], "World Bank WITS, UNCTAD TRAINS tariff data")
            saved = json.loads(Path(out["report_file"]).read_text(encoding="utf-8"))
            self.assertEqual(saved["extra_rates"], out["extra_rates"])
            self.assertEqual(Path(out["report_file"]).parent, tmp / "reports")

    def test_fresh_year_no_stale_warning(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", "--partner", "TR", "--today", "2022-03-01")
            self.assertEqual(code, 0)
            self.assertNotIn("W_RATE_STALE", [w["code"] for w in out["warnings"]])

    def test_no_data_exits_2_with_manual_path(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", "--partner", "TR",
                            download=fake_download(body=b'{"dataSets": []}'))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_WITS_NO_DATA")
            self.assertIn("wits.worldbank.org", out["manual"]["url"])
            self.assertEqual(Path(out["manual"]["save_to"]).parent, tmp / "fetches" / "wits")  # Touch-ups A2
            self.assertEqual(list((tmp / "fetches").rglob("*")) if (tmp / "fetches").exists() else [],
                             [tmp / "fetches" / "wits"] if (tmp / "fetches" / "wits").exists() else [])

    def test_malformed_sdmx_exits_2_and_leaves_nothing(self):
        bodies = [b'{"dataSets": [5]}', b'{"dataSets": [{"series": {"0:0": 7}}], "structure": {"dimensions": 3}}',
                  b'{"dataSets": [{"series": {"x:y": {"attributes": ["a"], "observations": {"0": [1]}}}}], '
                  b'"structure": {"dimensions": {"series": [5], "observation": [7]}}}', b"<xml/>"]
        for body in bodies:
            with temp_dir() as tmp:
                code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", "--partner", "TR", download=fake_download(body=body))
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_WITS_INVALID"), body)
                self.assertEqual([p for p in (tmp / "fetches").rglob("*") if p.is_file()], [], body)

    def test_fetch_failure(self):
        def boom(url, dest, **kw):
            raise fetch.FetchError("the server answered status 400")
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", "--partner", "TR", download=boom)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_FETCH_FAILED"))
            self.assertIn("manual", out)

    def test_partner_is_required(self):
        """Final review M6: no silent default to Türkiye's rates for a seller elsewhere."""
        def no_fetch(*a, **k):
            raise AssertionError("nothing may be fetched")
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "630221", download=no_fetch)
            self.assertEqual(code, 2)
            self.assertIn("--partner", json.dumps(out))

    def test_monaco_says_use_france(self):
        """Final review M1: MC is not a code of its own; the message says to use FR."""
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "MC", "630221", "--partner", "TR")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COUNTRY"))
            self.assertIn("use FR", out["errors"][0]["message"])

    def test_bad_inputs(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "tariff", "wits", "ZZ", "630221", "--partner", "TR")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COUNTRY"))
            code, out = run("--data", str(tmp), "tariff", "wits", "UZ", "6302", "--partner", "TR")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))


class LandedWithWitsTest(unittest.TestCase):
    def _input(self, destination):
        data = json.loads((ROOT / "tests" / "fixtures" / "landed" / "zz-demo.json").read_text(encoding="utf-8"))
        data["destination"] = destination
        data["extra_rates"] = [row for hs in ("630221", "630251", "630260")
                               for row in wits.rate_rows(records(), hs, TODAY)[:1]]  # MFN: regime standard
        return data

    def _compute(self, data):
        with temp_dir() as tmp:
            return landed.compute(data, TODAY, data_dir=tmp, roots=[ROOT / "tests" / "fixtures" / "packs"])

    def test_landed_with_wits_rows(self):
        """No pack for QQ: the WITS rows give the duty; with VAT and excise given too, only the customs fees
        (which a pack alone can give) are missing, so `complete` stays false for that reason alone."""
        data = self._input("QQ")
        first = data["extra_rates"][0]
        data["extra_rates"] += [dict(first, tax="vat", code="*", ad_valorem_percent="12", source="given by the broker",
                                     note=""),
                                dict(first, tax="excise", code="*", ad_valorem_percent="0", source="given by the broker",
                                     note="")]
        r = self._compute(data)
        self.assertEqual([x["duty"] is not None for x in r["lines"]], [True, True, True])
        self.assertIn("WITS (UNCTAD TRAINS), HS-6 simple average of 12 national lines, 2021",
                      [s["source"] for s in r["sources"]])
        self.assertEqual([m["item"] for m in r["missing"]], ["fees"])
        self.assertFalse(r["complete"])

    def test_landed_complete_with_a_pack_and_wits_duty(self):
        r = self._compute(self._input("ZZ"))
        self.assertIn("WITS (UNCTAD TRAINS), HS-6 simple average of 12 national lines, 2021",
                      [s["source"] for s in r["sources"]])
        self.assertTrue(r["complete"], r["missing"])
