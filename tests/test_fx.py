import contextlib
import hashlib
import io
import json
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, temp_dir

from caravan import cli, fetch, fx

FIX = ROOT / "tests" / "fixtures" / "fx"


def raw(name):
    return (FIX / name).read_bytes()


def self_tcmb():
    return fx.parse_tcmb(raw("tcmb_today.xml"))


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


class FxTest(unittest.TestCase):
    def test_load_table_refuses_infinite_units(self):
        with temp_dir() as tmp:
            path = fx.save_table(self_tcmb(), tmp)
            obj = json.loads(path.read_text(encoding="utf-8"))
            obj["units"]["USD"] = float("inf")
            path.write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(fx.RateFileInvalid):
                fx.load_table(path)

    def setUp(self):
        self.tcmb = fx.parse_tcmb(raw("tcmb_today.xml"))
        self.cbu = fx.parse_cbu(raw("cbu.json"))
        self.ecb = fx.parse_ecb(raw("ecb_daily.xml"))

    def test_tcmb_usd(self):
        self.assertEqual(fx.convert(2784000, "USD", "TRY", self.tcmb), 94999546)
        t = self.tcmb
        self.assertEqual((t.source, t.base, t.rate_date, t.rate_type, t.quote_style, t.manual),
                         ("tcmb", "TRY", "2026-12-05", "ForexBuying", "base_per_unit", False))
        self.assertEqual(t.file_sha256, hashlib.sha256(raw("tcmb_today.xml")).hexdigest())

    def test_tcmb_unit_100(self):
        self.assertEqual(fx.convert(100000, "JPY", "TRY", self.tcmb), 2254320)
        self.assertEqual(fx.rate_text(self.tcmb, "JPY", "TRY"), "100 JPY = 22.5432 TRY")
        self.assertEqual(fx.rate_text(self.tcmb, "TRY", "JPY"), "100 JPY = 22.5432 TRY")
        self.assertEqual(fx.rate_text(self.tcmb, "USD", "TRY"), "1 USD = 34.1234 TRY")

    def test_tcmb_selling(self):
        t = fx.parse_tcmb(raw("tcmb_today.xml"), rate_type="ForexSelling")
        self.assertEqual(t.quotes["USD"], D("34.2000"))
        self.assertEqual(t.rate_type, "ForexSelling")

    def test_tcmb_empty_field_left_out(self):
        data = raw("tcmb_today.xml").replace(b"<ForexSelling>22.6000</ForexSelling>", b"<ForexSelling/>")
        t = fx.parse_tcmb(data, rate_type="ForexSelling")
        self.assertNotIn("JPY", t.quotes)
        self.assertIn("USD", t.quotes)

    def test_cbu_nominal_10(self):
        self.assertEqual(fx.convert(1000, "JPY", "UZS", self.cbu), 8605000)
        self.assertEqual(self.cbu.rate_date, "2026-12-05")
        self.assertEqual(self.cbu.rate_type, "official")
        self.assertEqual(fx.rate_text(self.cbu, "JPY", "UZS"), "10 JPY = 860.50 UZS")

    def test_cbu_golden_uzs(self):
        self.assertEqual(fx.convert(3106472, "USD", "UZS", self.cbu), 39919563112)

    def test_ecb_cross(self):
        self.assertEqual(fx.convert(100000, "USD", "TRY", self.ecb), 3500000)
        self.assertEqual(fx.rate_text(self.ecb, "USD", "TRY"), "1 USD = 35.000000 TRY (via EUR)")
        self.assertTrue(fx.rate_text(self.ecb, "USD", "TRY").endswith("(via EUR)"))

    def test_ecb_direct(self):
        self.assertEqual(fx.convert(100000, "EUR", "USD", self.ecb), 105000)
        self.assertEqual(fx.rate_text(self.ecb, "EUR", "USD"), "1 EUR = 1.0500 USD")
        self.assertEqual(fx.rate_text(self.ecb, "USD", "EUR"), "1 EUR = 1.0500 USD")
        self.assertEqual(self.ecb.quote_style, "units_per_base")
        self.assertEqual(self.ecb.rate_type, "reference")

    def test_rate_is_exact_fraction(self):
        r = fx.rate(self.ecb, "USD", "EUR")
        self.assertEqual(r, fx.Fraction(100, 105))

    def test_half_up_rounding(self):
        # 1 JPY (0 decimals) -> TRY at 0.225432 TRY: 22.5432 kurus -> 23; and exactly half rounds up
        self.assertEqual(fx.convert(1, "JPY", "TRY", self.tcmb), 23)
        t = fx.parse_cbu(raw("cbu.json").replace(b"860.50", b"0.05"))
        self.assertEqual(fx.convert(1, "JPY", "UZS", t), 1)  # 1 JPY = 0.005 UZS = exactly half a tiyin, up

    def test_wrong_base_missing(self):
        with self.assertRaises(fx.RateMissing):
            fx.convert(100, "USD", "UZS", self.tcmb)
        with self.assertRaises(fx.RateMissing):
            fx.rate(self.ecb, "USD", "UZS")

    def test_html_page_invalid(self):
        for parse in (fx.parse_tcmb, fx.parse_cbu, fx.parse_ecb):
            with self.assertRaises(fx.RateFileInvalid):
                parse(raw("error_page.html"))

    def test_cbu_as_tcmb_invalid(self):
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_tcmb(raw("cbu.json"))
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_cbu(raw("tcmb_today.xml"))

    def test_zero_rate_invalid(self):
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_cbu(raw("cbu.json").replace(b"12850.45", b"0"))
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_tcmb(raw("tcmb_today.xml").replace(b"34.1234", b"-1"))

    def test_bad_values_invalid(self):
        for data in (raw("tcmb_today.xml").replace(b"34.1234", b"abc"),
                     raw("tcmb_today.xml").replace(b"05.12.2026", b""),
                     raw("tcmb_today.xml").replace(b"<Unit>100</Unit>", b"<Unit>0</Unit>")):
            with self.assertRaises(fx.RateFileInvalid):
                fx.parse_tcmb(data)
        with self.assertRaises(fx.RateFileInvalid):  # CBU entries with differing dates
            fx.parse_cbu(raw("cbu.json").replace(b'"Date": "05.12.2026"}]', b'"Date": "04.12.2026"}]'))
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_ecb(raw("ecb_daily.xml").replace(b"1.0500", b"x"))
        with self.assertRaises(fx.RateFileInvalid):
            fx.parse_ecb(raw("ecb_daily.xml").replace(b"2026-12-05", b"05.12.2026"))

    def test_rate_date_issue(self):
        t = self.tcmb
        for doc, want in ((date(2026, 12, 4), "W_RATE_DATE"), (date(2026, 12, 16), "W_RATE_DATE"),
                          (date(2026, 12, 8), None), (date(2026, 12, 15), None)):
            issue = fx.rate_age_issue(t, doc)
            self.assertEqual(issue.code if issue else None, want, doc)
            if issue:
                self.assertEqual(issue.severity, "warning")

    def test_save_and_load(self):
        with temp_dir() as tmp:
            path = fx.save_table(self.ecb, tmp)
            self.assertEqual(path, tmp / "rates" / "ecb_2026-12-05_reference.json")
            self.assertEqual(fx.load_table(path), self.ecb)
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(fx.RateFileInvalid):
                fx.load_table(path)


class FxCliTest(unittest.TestCase):
    def test_cli_fetch_failed(self):
        with temp_dir() as tmp:
            with mock.patch.object(fetch, "download", side_effect=fetch.FetchError("timed out")):
                code, out = run("--data", str(tmp), "fx", "fetch", "tcmb")
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_FETCH_FAILED")
            self.assertEqual(out["manual"]["url"], "https://www.tcmb.gov.tr/kurlar/today.xml")
            self.assertEqual(out["manual"]["then"], 'fx import tcmb "%s"' % out["manual"]["save_to"])
            self.assertTrue(out["manual"]["save_to"].endswith("manual.xml"))
            # Touch-ups A2: the hint names the folder downloads go to, caravan-data/fetches/<source>
            self.assertEqual(Path(out["manual"]["save_to"]).parent, tmp / "fetches" / "tcmb")
            self.assertFalse((tmp / "rates").exists() and any((tmp / "rates").iterdir()))

    def test_cli_fetch_ok(self):
        def fake(url, dest, timeout=20, opener=None):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw("ecb_daily.xml"))
            return dest
        with temp_dir() as tmp:
            with mock.patch.object(fetch, "download", side_effect=fake):
                code, out = run("--data", str(tmp), "fx", "fetch", "ecb")
            self.assertEqual(code, 0)
            self.assertFalse(out["manual"])
            self.assertEqual(out["source"], "ecb")
            self.assertIn("European Central Bank", out["credit"])
            self.assertTrue(out["file"].endswith(".xml"))
            self.assertTrue((tmp / "rates" / "ecb_2026-12-05_reference.json").is_file())

    def test_cli_fetch_invalid_file(self):
        def fake(url, dest, timeout=20, opener=None):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw("error_page.html"))
            return dest
        with temp_dir() as tmp:
            with mock.patch.object(fetch, "download", side_effect=fake):
                code, out = run("--data", str(tmp), "fx", "fetch", "tcmb")
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_RATE_FILE_INVALID")
            self.assertIn("manual", out)
            self.assertEqual(len(list((tmp / "fetches" / "tcmb").iterdir())), 1)  # the raw file is kept
            self.assertEqual(Path(out["manual"]["save_to"]).parent, tmp / "fetches" / "tcmb")  # the folder that exists
            self.assertFalse((tmp / "fetched").exists())
            self.assertFalse((tmp / "rates").exists())

    def test_cli_import(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "fx", "import", "tcmb", str(FIX / "tcmb_today.xml"))
            self.assertEqual(code, 0)
            self.assertTrue((tmp / "rates" / "tcmb_2026-12-05_ForexBuying.json").is_file())
            self.assertIn("Central Bank of the Republic of T", out["credit"])
            self.assertIs(out["manual"], True)
            self.assertEqual(out["file_sha256"], hashlib.sha256(raw("tcmb_today.xml")).hexdigest())

    def test_cli_import_invalid(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "fx", "import", "tcmb", str(FIX / "error_page.html"))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_RATE_FILE_INVALID")
            self.assertEqual(out["manual"]["url"], "https://www.tcmb.gov.tr/kurlar/today.xml")
            self.assertFalse((tmp / "rates").exists())

    def test_cli_import_bad_arguments(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "fx", "import", "tcmb", str(tmp / "nope.xml"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            code, out = run("--data", str(tmp), "fx", "import", "ecb", str(FIX / "ecb_daily.xml"),
                            "--rate-type", "ForexSelling")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))

    def test_cli_convert(self):
        with temp_dir() as tmp:
            run("--data", str(tmp), "fx", "import", "ecb", str(FIX / "ecb_daily.xml"))
            table = str(tmp / "rates" / "ecb_2026-12-05_reference.json")
            code, out = run("--data", str(tmp), "fx", "convert", "1000.00", "USD", "TRY", "--rates", table)
            self.assertEqual(code, 0)
            self.assertEqual((out["amount_minor"], out["currency"], out["source"], out["rate_date"],
                              out["rate_type"]), (3500000, "TRY", "ecb", "2026-12-05", "reference"))
            self.assertTrue(out["rate_text"].endswith("(via EUR)"))
            self.assertIn("credit", out)
            code, out = run("--data", str(tmp), "fx", "convert", "10", "USD", "UZS", "--rates", table)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_RATE_MISSING"))
            code, out = run("--data", str(tmp), "fx", "convert", "10.005", "USD", "TRY", "--rates", table)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))

    def test_cli_convert_non_finite_amount(self):
        with temp_dir() as tmp:
            run("--data", str(tmp), "fx", "import", "ecb", str(FIX / "ecb_daily.xml"))
            table = str(tmp / "rates" / "ecb_2026-12-05_reference.json")
            for amount in ("Infinity", "-Infinity", "1E999999"):
                with self.subTest(amount=amount):
                    code, out = run("--data", str(tmp), "fx", "convert", "--rates", table, "--",
                                    amount, "USD", "TRY")
                    self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
                    self.assertNotIn("amount_minor", out)

    def test_cli_convert_refuses_impossible_tables(self):
        edits = {"units 0": lambda o: o["units"].update(USD=0),
                 "units -1": lambda o: o["units"].update(USD=-1),
                 "unknown source": lambda o: o.update(source="xyz")}
        for name, edit in edits.items():
            with self.subTest(name), temp_dir() as tmp:
                path = fx.save_table(fx.parse_cbu(raw("cbu.json")), tmp)
                obj = json.loads(path.read_text(encoding="utf-8"))
                edit(obj)
                path.write_text(json.dumps(obj), encoding="utf-8")
                code, out = run("--data", str(tmp), "fx", "convert", "100", "USD", "UZS", "--rates", str(path))
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_RATE_FILE_INVALID"))
                self.assertNotIn("crash", out)
                self.assertNotIn("amount_minor", out)

    def test_rate_sources_are_only_the_fx_entries(self):
        self.assertEqual(sorted(fx.rate_sources()), ["cbu", "ecb", "file", "tcmb"])

    def test_non_fx_source_is_not_a_rate_source(self):
        with temp_dir() as tmp:
            path = fx.save_table(fx.parse_cbu(raw("cbu.json")), tmp)
            obj = json.loads(path.read_text(encoding="utf-8"))
            obj["source"] = "un"
            path.write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(fx.RateFileInvalid) as cm:
                fx.load_table(path)
            self.assertNotIn("ofac", str(cm.exception))
            code, out = run("--data", str(tmp), "fx", "convert", "100", "USD", "UZS", "--rates", str(path))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_RATE_FILE_INVALID"))

    def test_fx_fetch_un_is_refused_like_any_unknown_source(self):
        for source in ("un", "nope"):
            with temp_dir() as tmp, mock.patch.object(fetch, "download") as dl:
                code, out = run("--data", str(tmp), "fx", "fetch", source)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_USAGE"))
                self.assertIn("invalid choice", out["errors"][0]["message"])
                dl.assert_not_called()

    def test_load_table_refuses_a_huge_exponent_quickly(self):
        with temp_dir() as tmp:
            path = fx.save_table(self_tcmb(), tmp)
            obj = json.loads(path.read_text(encoding="utf-8"))
            for bad in ("1e999999999", "1e-999999999"):
                obj["quotes"]["USD"] = bad
                path.write_text(json.dumps(obj), encoding="utf-8")
                with self.assertRaises(fx.RateFileInvalid):
                    fx.load_table(path)
            self.assertRaises(fx.RateFileInvalid, fx.parse_cbu,
                              raw("cbu.json").replace(b"12850.45", b"1e999999999"))


if __name__ == "__main__":
    unittest.main()
