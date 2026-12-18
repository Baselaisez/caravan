import contextlib
import io
import json
import unittest

from tests.helpers import temp_dir

from caravan import cli, fx

URL = "https://example.invalid/rates"
GOOD = ("date,currency,rate,units,source\n"
        "2026-12-10,USD,0.80,1,%s\n"
        "2026-12-10,JPY,0.50,100,%s\n" % (URL, URL))


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, json.loads(buf.getvalue())


class FxCsvTest(unittest.TestCase):
    def import_csv(self, tmp, text, base="GBP"):
        path = tmp / "rates.csv"
        path.write_text(text, encoding="utf-8")
        return run("--data", str(tmp), "fx", "import-csv", str(path), "--base", base)

    def test_import_gives_a_file_table_with_its_credit(self):
        with temp_dir() as tmp:
            code, out = self.import_csv(tmp, GOOD)
            self.assertEqual(code, 0)
            self.assertEqual((out["source"], out["base"], out["rate_type"]), ("file", "GBP", "imported"))
            self.assertEqual(out["rate_date"], "2026-12-10")
            self.assertEqual(out["credit"], "Rates imported from " + URL)
            self.assertTrue(out["manual"])
            code, conv = run("fx", "convert", "100.00", "USD", "GBP", "--rates", out["table_file"])
            self.assertEqual(code, 0)
            self.assertEqual((conv["amount_minor"], conv["credit"]), (8000, "Rates imported from " + URL))
            code, conv = run("fx", "convert", "1000", "JPY", "GBP", "--rates", out["table_file"])
            self.assertEqual(conv["amount_minor"], 500)

    def test_bad_files_are_E_RATE_FILE_INVALID(self):
        head = "date,currency,rate,units,source\n"
        bad = {"two dates": head + "2026-12-10,USD,0.80,1,x\n2026-12-11,EUR,0.85,1,x\n",
               "comma decimal": head + '2026-12-10,USD,"42,50",1,x\n',
               "unit of 0": head + "2026-12-10,USD,0.80,0,x\n",
               "no rows": head,
               "missing column": "date,currency,rate\n2026-12-10,USD,0.80\n"}
        for name, text in bad.items():
            with self.subTest(name), temp_dir() as tmp:
                code, out = self.import_csv(tmp, text)
                self.assertEqual(code, 2)
                self.assertEqual(out["errors"][0]["code"], "E_RATE_FILE_INVALID")

    def test_unknown_base_is_refused(self):
        with temp_dir() as tmp:
            code, out = self.import_csv(tmp, GOOD, base="QQQ")
            self.assertEqual(out["errors"][0]["code"], "E_RATE_FILE_INVALID")

    def test_fetch_file_is_refused_by_argparse(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "fx", "fetch", "file")
        self.assertEqual((code, out["errors"][0]["code"]), (2, "E_USAGE"))
        self.assertEqual(fx.FETCHABLE, ("tcmb", "cbu", "ecb"))

    def test_old_table_without_credit_still_loads(self):
        with temp_dir() as tmp:
            table = fx.parse_cbu(b'[{"Ccy":"USD","Rate":"12000","Nominal":"1","Date":"10.12.2026"}]')
            path = fx.save_table(table, tmp)
            obj = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("credit", obj)
            loaded = fx.load_table(path)
            self.assertIsNone(loaded.credit)
            self.assertEqual(fx.credit_of(loaded), "Central Bank of the Republic of Uzbekistan")


if __name__ == "__main__":
    unittest.main()
