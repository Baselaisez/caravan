import contextlib
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from tests.helpers import ROOT, temp_dir

from caravan import cli, fetch

FIX = ROOT / "tests" / "fixtures" / "comtrade"
KEY = "k3y-SECRET-0123456789abcdef"
TODAY = "2026-12-11"


def fake_download(calls=None, fail_on=None, mutate=None):
    """Stands in for fetch.download: writes the fixture for the asked year and flow, plus the meta file."""
    def download(url, dest, **kw):
        q = parse_qs(urlparse(url).query)
        if calls is not None:
            calls.append((url, Path(dest), kw))
        if fail_on is not None and q["period"][0] == fail_on:
            raise fetch.FetchError("the server answered status 429")
        name = "tr-6302-2025-exports.json" if q["flowCode"][0] == "X" else "uz-6302-%s.json" % q["period"][0]
        data = (FIX / name).read_bytes()
        if mutate:
            obj = json.loads(data.decode("utf-8"))
            mutate(obj)
            data = json.dumps(obj).encode("utf-8")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.with_name(dest.name + ".meta.json").write_text(json.dumps(
            {"url": url, "retrieved_at": "2026-12-11T10:00:00Z", "sha256": "0" * 64, "bytes": len(data)}),
            encoding="utf-8")
        return dest
    return download


def run(*args, download=None, env=None):
    out = io.StringIO()
    with mock.patch.object(fetch, "download", download or fake_download()), mock.patch("time.sleep") as sleep, \
            mock.patch.dict("os.environ", env or {}, clear=False), contextlib.redirect_stdout(out):
        if not (env and "COMTRADE_API_KEY" in env):
            os.environ.pop("COMTRADE_API_KEY", None)  # a key on this machine must not change the result
        code = cli.main(list(args))
    run.sleep = sleep
    return code, json.loads(out.getvalue())


def files(folder):
    return sorted(p for p in folder.rglob("*") if p.is_file())


def import_all(tmp, mutate=None):
    """Import the six import fixtures and the TR exports file through the command."""
    for y in range(2020, 2026):
        src = FIX / ("uz-6302-%d.json" % y)
        if mutate:
            data = json.loads(src.read_text(encoding="utf-8"))
            mutate(y, data)
            src = tmp / ("in-%d.json" % y)
            src.write_text(json.dumps(data), encoding="utf-8")
        code, out = run("--data", str(tmp), "market", "import", str(src), "--reporter", "UZ", "--hs", "6302",
                        "--flow", "M", "--year", str(y))
        assert code == 0, out
    code, out = run("--data", str(tmp), "market", "import", str(FIX / "tr-6302-2025-exports.json"),
                    "--reporter", "TR", "--hs", "6302", "--flow", "X", "--year", "2025")
    assert code == 0, out


def screen(tmp, *extra):
    return run("--data", str(tmp), "market", "screen", "UZ", "6302", "--origin", "TR", "--today", TODAY, *extra)


class FetchTest(unittest.TestCase):
    def test_fetch_writes_one_file_per_year(self):
        with temp_dir() as tmp:
            calls = []
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--today", TODAY,
                            download=fake_download(calls))
            self.assertEqual(code, 0, out)
            self.assertEqual(len(calls), 6)
            folder = tmp / "fetches" / "comtrade"
            names = sorted(p.name for p in folder.iterdir())
            self.assertEqual(names, sorted(["UZ-6302-M-%d.json%s" % (y, s) for y in range(2020, 2026)
                                            for s in ("", ".meta.json")]))
            for call, _, _ in calls:
                self.assertNotIn("subscription", call.lower())
            self.assertEqual(run.sleep.call_count, 5)
            self.assertEqual(out["files"], [str(folder / ("UZ-6302-M-%d.json" % y)) for y in range(2020, 2026)])

    def test_fetch_with_origin_adds_exports(self):
        with temp_dir() as tmp:
            calls = []
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--origin", "TR", "--years",
                            "2024-2025", "--today", TODAY, download=fake_download(calls))
            self.assertEqual(code, 0, out)
            self.assertEqual(len(calls), 4)
            q = [parse_qs(urlparse(c[0]).query) for c in calls]
            exports = [x for x in q if x["flowCode"] == ["X"]]
            self.assertEqual({(x["reporterCode"][0], x["partnerCode"][0]) for x in exports}, {("792", "860")})
            self.assertTrue((tmp / "fetches" / "comtrade" / "TR-6302-X-2025.json").is_file())

    def test_query_asks_totals_only(self):
        with temp_dir() as tmp:
            calls = []
            run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--origin", "TR", "--today", TODAY,
                download=fake_download(calls))
            self.assertEqual(len(calls), 12)
            for url, _, _ in calls:
                q = parse_qs(urlparse(url).query)
                self.assertEqual((q["partner2Code"], q["motCode"], q["customsCode"]), (["0"], ["0"], ["C00"]))
                self.assertIn("/public/v1/preview/", url)

    def test_key_sent_as_header_only(self):
        for how in ("env", "file"):
            with temp_dir() as tmp:
                calls = []
                args = ["--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2024-2025", "--today", TODAY]
                env = {}
                if how == "env":
                    env["COMTRADE_API_KEY"] = KEY
                else:
                    kf = tmp / "key.txt"
                    kf.write_text(KEY + "\n", encoding="utf-8")
                    args += ["--key-file", str(kf)]
                code, out = run(*args, download=fake_download(calls), env=env)
                self.assertEqual(code, 0, out)
                self.assertEqual(len(calls), 2)
                for url, dest, kw in calls:
                    self.assertEqual(kw["headers"], {"Ocp-Apim-Subscription-Key": KEY})
                    self.assertIn("/data/v1/get/", url)
                    self.assertNotIn(KEY, url)
                    self.assertEqual(kw["max_bytes"], 52428800)
                self.assertNotIn(KEY, json.dumps(out))
                for p in files(tmp):
                    if p.name != "key.txt":
                        self.assertNotIn(KEY, p.read_text(encoding="utf-8"), p)

    def test_no_key_no_header(self):
        with temp_dir() as tmp:
            calls = []
            if True:
                run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025", "--today", TODAY,
                    download=fake_download(calls))
            self.assertFalse(calls[0][2].get("headers"))

    def test_fetch_failure_manual_path(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--today", TODAY,
                            download=fake_download(fail_on="2022"))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_FETCH_FAILED")
            self.assertIn("market import", out["manual"]["then"])
            self.assertIn("2022", out["manual"]["then"])
            # Touch-ups A2: the same folder the fetched years went to, and the path quoted in the command
            self.assertEqual(Path(out["manual"]["save_to"]).parent, tmp / "fetches" / "comtrade")
            self.assertTrue((tmp / "fetches" / "comtrade").is_dir())
            self.assertIn('market import "%s" ' % out["manual"]["save_to"], out["manual"]["then"])
            self.assertEqual(out["failed"], {"reporter": "UZ", "flow": "M", "year": 2022})
            self.assertEqual(out["not_fetched"], ["UZ M 2023", "UZ M 2024", "UZ M 2025"])
            self.assertIn("2022", out["errors"][0]["message"])
            self.assertEqual(out["saved"], [str(tmp / "fetches" / "comtrade" / ("UZ-6302-M-%d.json" % y))
                                            for y in (2020, 2021)])

    def test_keyed_fetch_uses_the_keyed_cap(self):
        def count500(obj):
            obj["count"] = 500
        for key, expect in ((KEY, []), (None, ["W_COMTRADE_CAP"])):
            with temp_dir() as tmp:
                env = {"COMTRADE_API_KEY": KEY} if key else {}
                code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025", "--today",
                                TODAY, download=fake_download(mutate=count500), env=env)
                self.assertEqual((code, bool(out["capped"])), (0, key is None), out)
                code, out = screen(tmp)
                self.assertEqual([w["code"] for w in out["warnings"] if w["code"] == "W_COMTRADE_CAP"], expect)

    def test_non_ascii_digit_country(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "fetch", "\u00b2", "6302")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COUNTRY"))
            code, out = run("--data", str(tmp), "market", "fetch", "ZZ", "6302")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COUNTRY"))

    def test_monaco_is_not_a_destination(self):
        # Comtrade has no Monaco code of its own (492 is "Europe EU, nes"; Monaco is inside France 251)
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "fetch", "MC", "6302")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COUNTRY"))
            self.assertIn("MC", out["errors"][0]["message"])
            self.assertIn("use FR", out["errors"][0]["message"])  # final review M1

    def test_bad_years(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025-2020")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))


class KeyLeakTest(unittest.TestCase):
    """Final review, Important 1: a key file with two lines (primary and secondary, as Comtrade's portal shows them)
    must never put a key into the output. The real fetch.download runs; the socket is blocked."""
    PRIMARY = "0123456789abcdef0123456789abcdef"
    SECONDARY = "fedcba9876543210fedcba9876543210"

    def real_run(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()

        def no_socket(*a, **k):
            raise OSError("network blocked in tests")
        with mock.patch("socket.create_connection", no_socket), mock.patch("time.sleep"), \
                mock.patch.dict("os.environ", env or {}, clear=False), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            if not (env and "COMTRADE_API_KEY" in env):
                os.environ.pop("COMTRADE_API_KEY", None)
            try:
                code = cli.main(list(args))
            except SystemExit as exc:  # pragma: no cover - a crash is a failure below
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def assert_no_key(self, *texts):
        for text in texts:
            for k in (self.PRIMARY, self.SECONDARY):
                self.assertNotIn(k, text)
                self.assertNotIn(k[:16], text)

    def test_two_line_key_file_never_leaks(self):
        with temp_dir() as tmp:
            kf = tmp / "key.txt"
            kf.write_text("%s\n%s\n" % (self.PRIMARY, self.SECONDARY), encoding="utf-8")
            code, out, err = self.real_run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025",
                                           "--today", TODAY, "--key-file", str(kf))
            self.assert_no_key(out, err)
            self.assertEqual(code, 2, out + err)
            self.assertNotIn("Traceback", err)

    def test_two_line_key_file_sends_the_first_line(self):
        with temp_dir() as tmp:
            kf = tmp / "key.txt"
            kf.write_text("\ufeff\n%s\r\n%s\r\n" % (self.PRIMARY, self.SECONDARY), encoding="utf-8")
            calls = []
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025", "--today",
                            TODAY, "--key-file", str(kf), download=fake_download(calls))
            self.assertEqual(code, 0, out)
            self.assertEqual(calls[0][2]["headers"], {"Ocp-Apim-Subscription-Key": self.PRIMARY})

    def test_key_with_odd_characters_refused_without_echo(self):
        for bad in ("abc def", "abc\tdef0123", "abc\x00def", "ключ0123456789"):
            with temp_dir() as tmp:
                kf = tmp / "key.txt"
                kf.write_text(bad, encoding="utf-8")
                calls = []
                code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025", "--today",
                                TODAY, "--key-file", str(kf), download=fake_download(calls))
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), bad)
                self.assertEqual(calls, [])
                self.assertNotIn(bad, json.dumps(out, ensure_ascii=False))

    def test_env_key_with_newline_is_safe(self):
        env = {"COMTRADE_API_KEY": "%s\n%s" % (self.PRIMARY, self.SECONDARY)}
        with temp_dir() as tmp:
            code, out, err = self.real_run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025",
                                           "--today", TODAY, env=env)
            self.assert_no_key(out, err)
            self.assertEqual(code, 2, out + err)
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "fetch", "UZ", "6302", "--years", "2025", "--today",
                            TODAY, env={"COMTRADE_API_KEY": "bad key\x01"})
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            self.assertNotIn("bad key", json.dumps(out))


class ImportTest(unittest.TestCase):
    def test_import_year_out_of_range_refused(self):
        """Final review, Minor 6: --year must be 1988 up to this year."""
        for year in ("1987", "2027", "0", "-5"):
            with temp_dir() as tmp:
                code, out = run("--data", str(tmp), "market", "import", str(FIX / "uz-6302-2025.json"), "--reporter",
                                "UZ", "--hs", "6302", "--flow", "M", "--year", year, "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), year)
                self.assertIn("1988", out["errors"][0]["message"])
                self.assertEqual(files(tmp), [])
        with temp_dir() as tmp:  # the edges are allowed (the file's rows must still match)
            code, out = run("--data", str(tmp), "market", "import", str(FIX / "uz-6302-2025.json"), "--reporter",
                            "UZ", "--hs", "6302", "--flow", "M", "--year", "2025", "--today", "2025-01-01")
            self.assertEqual(code, 0, out)

    def test_import_empty_data_refused(self):
        for body in ({"data": []}, {"count": 0, "data": [], "error": ""}, {"data": [{"x": 1}]}):
            with temp_dir() as tmp:
                src = tmp / "in" / "empty.json"
                src.parent.mkdir()
                src.write_text(json.dumps(body), encoding="utf-8")
                code, out = run("--data", str(tmp / "d"), "market", "import", str(src), "--reporter", "UZ", "--hs",
                                "6302", "--flow", "M", "--year", "2025", "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMTRADE_INVALID"), body)
                self.assertFalse((tmp / "d" / "fetches").exists())

    def test_import_error_envelope_manual_path(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "import", str(FIX / "error-envelope.json"),
                            "--reporter", "UZ", "--hs", "6302", "--flow", "M", "--year", "2025")
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_COMTRADE_INVALID")
            self.assertIn("manual", out)
            self.assertFalse((tmp / "fetches").exists())

    def test_import_wrong_flags_rejected(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "import", str(FIX / "uz-6302-2025.json"),
                            "--reporter", "UZ", "--hs", "6302", "--flow", "M", "--year", "2024")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMTRADE_INVALID"))

    def test_import_messages_quote_the_path(self):
        """Touch-ups A fix round 1: a path with spaces is quoted in every import failure, so it reads as one path."""
        with temp_dir() as tmp:
            src = tmp / "Ad Soyad" / "my file.json"
            src.parent.mkdir()
            for body in ("not json", {"data": []}, None):
                if body is None:
                    src.write_bytes((FIX / "uz-6302-2025.json").read_bytes())
                else:
                    src.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
                code, out = run("--data", str(tmp / "d"), "market", "import", str(src), "--reporter", "UZ", "--hs",
                                "6302", "--flow", "M", "--year", "2024", "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMTRADE_INVALID"), body)
                self.assertIn('"%s"' % src, out["errors"][0]["message"], body)

    def test_import_saves_with_meta(self):
        with temp_dir() as tmp:
            code, out = run("--data", str(tmp), "market", "import", str(FIX / "uz-6302-2025.json"),
                            "--reporter", "UZ", "--hs", "6302", "--flow", "M", "--year", "2025")
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(out["file"]).is_file())
            meta = json.loads(Path(out["file"] + ".meta.json").read_text(encoding="utf-8"))
            self.assertEqual((meta["reporter"], meta["hs"], meta["flow"], meta["year"]), ("UZ", "6302", "M", 2025))


class ScreenTest(unittest.TestCase):
    def test_screen_golden(self):
        with temp_dir() as tmp:
            import_all(tmp)
            code, out = screen(tmp, "--price-usd-per-kg", "5.2")
            self.assertEqual(code, 0, out)
            self.assertEqual((out["score"]["score"], out["score"]["verdict"]), (69, "conditional"))
            self.assertEqual(out["mirror"]["gap_percent"], "7.69")
            self.assertFalse(out["mirror"]["flag"])
            self.assertEqual(out["figures"]["size_usd"], "60000000")
            self.assertEqual(out["forecast"]["years"].keys(), {"2026", "2027", "2028"})
            self.assertEqual(out["warnings"], [])
            self.assertEqual(len(out["sources"]), 7)
            self.assertEqual(out["sources"][0]["credit"], "Source: UN Comtrade")
            self.assertIn("retrieved_at", out["sources"][0])
            self.assertIn("user_price_note", out["score"])
            report = Path(out["report_file"])
            self.assertEqual(report, tmp / "reports" / "market-UZ-6302-2026-12-11.json")
            self.assertEqual(json.loads(report.read_text(encoding="utf-8")), out)

    def test_no_fetches_names_the_skipped_files(self):
        """Final review, Minor 7: E_NO_FETCHES says that files exist but could not be read."""
        with temp_dir() as tmp:
            import_all(tmp)
            for meta in (tmp / "fetches" / "comtrade").glob("UZ-*.meta.json"):
                meta.write_text("{not json", encoding="utf-8")
            code, out = screen(tmp)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_NO_FETCHES"))
            skipped = [w for w in out["warnings"] if w["code"] == "W_COMTRADE_FILE_SKIPPED"]
            self.assertEqual(len(skipped), 6)
            self.assertIn("could not be read", out["errors"][0]["message"])
            self.assertIn("UZ-6302-M-2020-import.json", out["errors"][0]["message"])
            self.assertFalse((tmp / "reports").exists())

    def test_screen_out_path(self):
        with temp_dir() as tmp:
            import_all(tmp)
            target = tmp / "x" / "r.json"
            code, out = screen(tmp, "--out", str(target))
            self.assertEqual((code, out["report_file"]), (0, str(target)))
            self.assertTrue(target.is_file())

    def test_screen_gaps_merged(self):
        with temp_dir() as tmp:
            for y in range(2023, 2026):
                run("--data", str(tmp), "market", "import", str(FIX / ("uz-6302-%d.json" % y)), "--reporter", "UZ",
                    "--hs", "6302", "--flow", "M", "--year", str(y))
            code, out = screen(tmp)
            self.assertEqual(code, 0, out)
            self.assertTrue(any("mirror check" in g for g in out["gaps"]))  # no exports file
            self.assertIsNone(out["mirror"]["gap_percent"])
            self.assertEqual(out["figures"]["years"], [2023, 2024, 2025])

    def test_screen_capped_year_warns(self):
        def mut(y, data):
            if y == 2023:
                data["count"] = 500
        with temp_dir() as tmp:
            import_all(tmp, mut)
            code, out = screen(tmp)
            self.assertEqual(code, 0, out)
            caps = [w for w in out["warnings"] if w["code"] == "W_COMTRADE_CAP"]
            self.assertEqual(len(caps), 1)
            self.assertIn("2023", caps[0]["message"])

    def test_screen_duplicate_uses_newest(self):
        with temp_dir() as tmp:
            import_all(tmp)
            older = sorted((tmp / "fetches" / "comtrade").glob("UZ-6302-M-2025*.json.meta.json"))
            self.assertEqual(len(older), 1)
            meta = json.loads(older[0].read_text(encoding="utf-8"))
            meta["retrieved_at"] = "2026-01-01T00:00:00Z"
            older[0].write_text(json.dumps(meta), encoding="utf-8")
            data = json.loads((FIX / "uz-6302-2025.json").read_text(encoding="utf-8"))
            for r in data["data"]:
                if r["partnerCode"] == 0:
                    r["primaryValue"] = r["cifvalue"] = 61000000
            newer = tmp / "again.json"
            newer.write_text(json.dumps(data), encoding="utf-8")
            code, out = run("--data", str(tmp), "market", "import", str(newer), "--reporter", "UZ", "--hs", "6302",
                            "--flow", "M", "--year", "2025")
            self.assertEqual(code, 0, out)
            code, out = screen(tmp)
            self.assertEqual(code, 0, out)
            dups = [w for w in out["warnings"] if w["code"] == "W_COMTRADE_DUPLICATE"]
            self.assertEqual(len(dups), 1)
            self.assertIn("2025", dups[0]["message"])
            self.assertEqual(out["figures"]["size_usd"], "61000000")
            self.assertEqual(out["figures"]["shares"]["TR"], "35.00")  # partner rows counted once

    def test_only_the_newest_six_years_used(self):
        with temp_dir() as tmp:
            import_all(tmp)
            data = json.loads((FIX / "uz-6302-2020.json").read_text(encoding="utf-8"))
            for r in data["data"]:
                r["refYear"], r["period"] = 2019, "2019"
            old = tmp / "old.json"
            old.write_text(json.dumps(data), encoding="utf-8")
            code, out = run("--data", str(tmp), "market", "import", str(old), "--reporter", "UZ", "--hs", "6302",
                            "--flow", "M", "--year", "2019")
            self.assertEqual(code, 0, out)
            code, out = screen(tmp)
            self.assertEqual(out["figures"]["years"], [2020, 2021, 2022, 2023, 2024, 2025])
            code, out = run("--data", str(tmp), "market", "screen", "UZ", "6302", "--origin", "TR", "--today",
                            "2025-06-01")  # 2025 is not complete yet: the last six complete years are 2019-2024
            self.assertEqual(out["figures"]["years"], [2019, 2020, 2021, 2022, 2023, 2024])

    def test_only_out_of_window_files_is_no_fetches(self):
        with temp_dir() as tmp:
            for y in (2015, 2016, 2017, 2018):
                data = json.loads((FIX / "uz-6302-2020.json").read_text(encoding="utf-8"))
                for r in data["data"]:
                    r["refYear"], r["period"] = y, str(y)
                f = tmp / ("o%d.json" % y)
                f.write_text(json.dumps(data), encoding="utf-8")
                code, out = run("--data", str(tmp), "market", "import", str(f), "--reporter", "UZ", "--hs", "6302",
                                "--flow", "M", "--year", str(y))
                self.assertEqual(code, 0, out)
            code, out = screen(tmp)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_NO_FETCHES"))
            self.assertFalse((tmp / "reports").exists())

    def test_missing_window_years_are_gaps(self):
        with temp_dir() as tmp:
            for y in (2020, 2021, 2024, 2025):
                run("--data", str(tmp), "market", "import", str(FIX / ("uz-6302-%d.json" % y)), "--reporter", "UZ",
                    "--hs", "6302", "--flow", "M", "--year", str(y))
            code, out = screen(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["figures"]["years"], [2020, 2021, 2024, 2025])
            missing = [g for g in out["gaps"] if g.startswith("no saved Comtrade imports for")]
            self.assertEqual(missing, ["no saved Comtrade imports for 2022", "no saved Comtrade imports for 2023"])

    def test_screen_no_files(self):
        with temp_dir() as tmp:
            code, out = screen(tmp)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_NO_FETCHES"))
            self.assertIn("market fetch", out["errors"][0]["message"])
