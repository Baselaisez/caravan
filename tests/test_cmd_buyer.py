import contextlib
import io
import json
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests.helpers import temp_dir

from caravan import cli, fetch, names

STAMP = "%Y-%m-%dT%H:%M:%SZ"


def recent(days=1):
    """A list date ``days`` before the real clock that ``buyer screen`` reads, so the tests do not age."""
    return (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()


def write_index(data, kind, entries, age_hours=1, source_date="recent", skipped=0, origin=None):
    """An index in the real format (invented names only). ``source_date`` defaults to yesterday."""
    if source_date == "recent":
        source_date = recent()
    got = (datetime.now(timezone.utc) - timedelta(hours=age_hours)).strftime(STAMP)
    path = Path(data) / "lists" / (kind + ".index.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"ref": r, "kind": "entity", "names": n, "countries": c, "listed_on": "2024-01-01", "programme": "TEST"}
            for r, n, c in entries]
    obj = {"entries": rows, "list": kind, "count": len(rows), "skipped": skipped, "source_date": source_date,
           "retrieved_at": got, "credit": "credit for " + kind}
    if origin is not None:
        obj["origin"] = origin
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def screen(data, *extra, name="Vymyshlennaya Kompaniya MChJ"):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(["--data", str(data), "buyer", "screen", name, "--country", "UZ"] + list(extra))
    return code, json.loads(out.getvalue())


def by_list(result):
    return {row["list"]: row for row in result["lists"]}


class ScreenTests(unittest.TestCase):
    def test_hit_is_possible_match_not_verdict(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya Ltd", "Other Name"], ["Uzbekistan"])])
            code, res = screen(d)
            self.assertEqual(code, 0)
            row = by_list(res)["un"]
            self.assertEqual(row["hits"][0]["ref"], "U1")
            self.assertEqual(row["hits"][0]["ratio"], "1.00")
            self.assertEqual(row["hits"][0]["verdict"], "possible match, check this")
            self.assertEqual(row["hits"][0]["matched_name"], "Vymyshlennaya Kompaniya Ltd")
            self.assertTrue(row["status"].startswith("checked "))
            self.assertFalse(res["namesake_warning"])

    def test_no_hit_wording_names_list_and_date(self):
        with temp_dir() as d:
            when = recent(2)
            write_index(d, "ofac", [("O1", ["Zeytin Makina"], [])], source_date=when)
            _, res = screen(d)
            row = by_list(res)["ofac"]
            self.assertEqual(row["hits"], [])
            self.assertEqual(row["result"], "no match found in OFAC SDN dated %s" % when)
            self.assertNotIn("clean", json.dumps(res).lower())

    def test_no_source_date_falls_back_to_retrieved(self):
        with temp_dir() as d:
            write_index(d, "uk", [("K1", ["Zeytin Makina"], [])], source_date=None)
            _, res = screen(d)
            r = by_list(res)["uk"]["result"]
            self.assertIn("no match found in UK Sanctions List", r)
            self.assertIn("retrieved", r)
            self.assertIn("no source date", r)

    def test_screen_stale_list_not_checked(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya"], [])], age_hours=30)
            _, res = screen(d)
            row = by_list(res)["un"]
            self.assertEqual(row["status"], "not checked: index older than 24 h")
            self.assertNotIn("result", row)
            self.assertEqual(row["hits"], [])
            self.assertNotIn("no match", json.dumps(row))

    def test_old_imported_list_not_checked(self):
        """Final review, Important 2: a UN file dated 2024-01-15, imported today, is not counted as checked."""
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Zeytin Makina"], [])], source_date="2024-01-15", origin="import")
            _, res = screen(d)
            row = by_list(res)["un"]
            self.assertEqual(row["status"], "not checked: list dated 2024-01-15, download a current copy")
            self.assertNotIn("result", row)
            write_index(d, "un", [("U1", ["Zeytin Makina"], [])], source_date=None, origin="import")
            _, res = screen(d)
            self.assertEqual(by_list(res)["un"]["status"], "not checked: list has no date, download a current copy")

    def test_list_45_days_old_warns_and_counts(self):
        with temp_dir() as d:
            when = (datetime.now(timezone.utc) - timedelta(days=45)).date().isoformat()
            write_index(d, "ofac", [("O1", ["Zeytin Makina"], [])], source_date=when)
            _, res = screen(d)
            row = by_list(res)["ofac"]
            self.assertTrue(row["status"].startswith("checked "), row)
            self.assertEqual(row["result"], "no match found in OFAC SDN dated %s" % when)
            stale = [w for w in res["warnings"] if w["code"] == "W_LIST_STALE"]
            self.assertEqual([w["message"] for w in stale],
                             ["OFAC SDN dated %s; check the publisher has no newer copy" % when])

    def test_not_fetched_not_checked(self):
        with temp_dir() as d:
            _, res = screen(d)
            rows = by_list(res)
            for kind in ("un", "ofac", "eu", "uk"):
                self.assertTrue(rows[kind]["status"].startswith("not checked: "), kind)
                self.assertNotIn("result", rows[kind])

    def test_skipped_records_noted(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Zeytin Makina"], [])], skipped=3)
            _, res = screen(d)
            row = by_list(res)["un"]
            self.assertTrue(row["status"].startswith("checked "))
            self.assertIn("3 records without a name could not be searched", row["status"])

    def test_screen_never_fetches(self):
        def boom(*a, **k):
            raise AssertionError("fetch.download was called")
        with temp_dir() as d, mock.patch.object(fetch, "download", boom), \
                mock.patch.object(fetch, "build_url", boom):
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya"], [])])
            code, _ = screen(d, "--hs", "8471")
            self.assertEqual(code, 0)

    def test_screen_namesake(self):
        with temp_dir() as d:
            write_index(d, "eu", [("E1", ["Vymyshlennaya Kompaniya"], []), ("E2", ["VYMYSHLENNAYA KOMPANIYA Ltd"], []),
                                  ("E3", ["Zeytin Makina"], [])])
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya"], [])])
            _, res = screen(d)
            self.assertTrue(res["namesake_warning"])
            self.assertEqual(len(by_list(res)["eu"]["hits"]), 2)
            self.assertEqual(len(by_list(res)["un"]["hits"]), 1)

    def test_alias_is_searched(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Falsh Alias Trading"], [])])
            _, res = screen(d, "--aliases", "Other One; Falsh Alias Trading")
            self.assertEqual(by_list(res)["un"]["hits"][0]["ref"], "U1")

    def test_screen_chpl_warning(self):
        with temp_dir() as d:
            _, res = screen(d, "--hs", "8471,630221")
            self.assertEqual([c["hs"] for c in res["chpl"]], ["8471"])
            self.assertIn("Common High Priority List", res["chpl"][0]["warning"])

    def test_bad_hs_exit_2_writes_nothing(self):
        with temp_dir() as d:
            code, res = screen(d, "--hs", "84")
            self.assertEqual(code, 0)  # 2 digits is a valid HS chapter
            code, res = screen(d, "--hs", "84x1")
            self.assertEqual(code, 2)
            self.assertEqual(res["errors"][0]["code"], "E_INPUT_INVALID")

    def test_bad_country_and_empty_name_exit_2(self):
        with temp_dir() as d:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["--data", str(d), "buyer", "screen", "X Y", "--country", "Uzbekistan"]), 2)
                self.assertEqual(cli.main(["--data", str(d), "buyer", "screen", "   ", "--country", "UZ"]), 2)
            self.assertFalse((Path(d) / "buyers").exists())

    def test_saved_to_folder(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Zeytin Makina"], [])])
            _, res = screen(d)
            path = Path(d) / "buyers" / names.folder("Vymyshlennaya Kompaniya MChJ") / "screen.json"
            self.assertTrue(path.is_file())
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["name"], "Vymyshlennaya Kompaniya MChJ")
            self.assertEqual(saved["country"], "UZ")
            self.assertEqual(saved["key"], "vymyshlennaya kompaniya")
            self.assertEqual(saved["lists"], res["lists"])
            self.assertEqual(res["saved"], str(path))

    def test_credits_for_lists_read(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Zeytin Makina"], [])])
            _, res = screen(d)
            self.assertEqual(res["credits"], ["credit for un"])

    def test_no_float_in_output(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya"], [])])
            _, res = screen(d)

            def walk(o):
                if isinstance(o, float):
                    self.fail("float in output")
                if isinstance(o, dict):
                    [walk(v) for v in o.values()]
                if isinstance(o, list):
                    [walk(v) for v in o]
            walk(res)

    def test_damaged_index_beside_good_one(self):
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya"], [])])
            write_index(d, "ofac", [("O1", ["Zeytin Makina"], [])])
            p = Path(d) / "lists" / "ofac.index.json"
            obj = json.loads(p.read_text(encoding="utf-8"))
            obj["retrieved_at"] = "2026-12-11"
            p.write_text(json.dumps(obj), encoding="utf-8")
            code, res = screen(d)
            self.assertEqual(code, 0)
            rows = by_list(res)
            self.assertTrue(rows["un"]["status"].startswith("checked "))
            self.assertEqual(rows["ofac"]["status"], "not checked: index unreadable, run lists fetch ofac again")
            self.assertNotIn("result", rows["ofac"])
            self.assertNotIn("no match", json.dumps(rows["ofac"]))

    def test_alias_of_legal_words_only_warns(self):
        with temp_dir() as d:
            code, res = screen(d, "--aliases", "LLC; Real Alias")
            self.assertEqual(code, 0)
            w = [x for x in res["warnings"] if x["code"] == "W_ALIAS_NOT_SEARCHABLE"]
            self.assertEqual(len(w), 1)
            self.assertIn("LLC", w[0]["message"])
            self.assertNotIn("Real Alias", w[0]["message"])

    def test_legal_words_only_name_message(self):
        with temp_dir() as d:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["--data", str(d), "buyer", "screen", "LLC", "--country", "UZ"])
            self.assertEqual(code, 2)
            self.assertIn("only legal-form words", json.loads(out.getvalue())["errors"][0]["message"])

    def test_large_index_is_fast(self):
        with temp_dir() as d:
            words = ["alfa", "bravo", "delta", "kappa", "sigma", "omega", "zeta", "tekstil", "makina", "grup"]
            entries = []
            for i in range(50000):
                nm = ["%s %s %d" % (words[i % 10], words[(i // 10) % 10], i),
                      "%s %s tic ltd %d" % (words[(i // 3) % 10], words[(i // 7) % 10], i % 977)]
                entries.append(("R%d" % i, nm, []))
            entries.append(("TARGET", ["Vymyshlennaya Kompaniya Tekstil"], []))
            write_index(d, "un", entries)
            t = time.time()
            _, res = screen(d)
            self.assertLess(time.time() - t, 10)
            self.assertIn("TARGET", [h["ref"] for h in by_list(res)["un"]["hits"]])



GLEIF_FIX = Path(__file__).resolve().parent / "fixtures" / "gleif" / "search.json"
PRIVACY = ("this sent only the company name and country (and a standard program header) to api.gleif.org "
           "(GLEIF's public LEI register)")


def run_cmd(*argv, download=None):
    out = io.StringIO()
    with contextlib.ExitStack() as stack:
        if download is not None:
            stack.enter_context(mock.patch.object(fetch, "download", download))
        stack.enter_context(contextlib.redirect_stdout(out))
        code = cli.main(list(argv))
    return code, json.loads(out.getvalue())


def serve(body, seen=None):
    def download(url, dest, **kw):
        if seen is not None:
            seen.append((url, kw))
        Path(dest).write_bytes(body)
        return Path(dest)
    return download


def buyer_dir(data, name):
    return Path(data) / "buyers" / names.folder(name)


class LeiTests(unittest.TestCase):
    NAME = "Ipak Yoli Savdo"

    def lei(self, d, body, name=None, seen=None, country="UZ"):
        return run_cmd("--data", str(d), "buyer", "lei", name or self.NAME, "--country", country,
                       download=serve(body, seen))

    def test_ranked_namesake_and_saved(self):
        with temp_dir() as d:
            seen = []
            code, res = self.lei(d, GLEIF_FIX.read_bytes(), seen=seen)
            self.assertEqual(code, 0, res)
            self.assertEqual(len(seen), 1)
            self.assertIn("filter%5Bfulltext%5D=Ipak%20Yoli%20Savdo", seen[0][0].replace("[", "%5B").replace("]", "%5D"))
            self.assertEqual(seen[0][1]["max_bytes"], 5 * 1024 * 1024)
            recs = res["records"]
            self.assertEqual([r["lei"] for r in recs], ["529900TESTFIXTURE001", "529900TESTFIXTURE002", "529900TESTFIXTURE003"])
            self.assertEqual(recs[0]["match"], {"ratio": "1.00", "matched_name": "Ipak Yoli Savdo MChJ"})
            self.assertEqual(recs[2]["match"], "name differs")
            self.assertTrue(res["namesake_warning"])
            self.assertEqual(res["credit"], "LEI data: GLEIF, CC0")
            self.assertIn(PRIVACY, res["note"])
            self.assertNotIn("verified", json.dumps(res).lower().replace("not verified", "").replace("not a verification", ""))
            saved = json.loads((buyer_dir(d, self.NAME) / "lei.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["name"], self.NAME)
            self.assertEqual(saved["key"], "ipak yoli savdo")
            self.assertEqual(saved["records"], recs)
            self.assertEqual(saved["country"], "UZ")

    def test_other_name_match_and_single_record_no_namesake(self):
        body = json.dumps({"data": [{"attributes": {"lei": "L1", "entity": {"legalName": {"name": "Boshqa Nom"},
                           "otherNames": [{"name": "Ipak Yoli Savdo"}]}}}]}).encode()
        with temp_dir() as d:
            code, res = self.lei(d, body)
            self.assertEqual(code, 0)
            self.assertEqual(res["records"][0]["match"]["matched_name"], "Ipak Yoli Savdo")
            self.assertFalse(res["namesake_warning"])

    def test_lei_no_result_is_gap(self):
        with temp_dir() as d:
            code, res = self.lei(d, b'{"data": []}')
            self.assertEqual(code, 0)
            self.assertEqual(res["records"], [])
            self.assertIn("no LEI found (many small firms have none)", res["result"])
            self.assertIn("not", res["result"].lower().split("none)")[1])
            self.assertFalse(res["namesake_warning"])
            self.assertNotIn("red flag", res["result"].replace("not a red flag", ""))
            self.assertTrue((buyer_dir(d, self.NAME) / "lei.json").exists())

    def test_no_name_match_wording(self):
        body = json.dumps({"data": [{"attributes": {"lei": "L1", "entity": {"legalName": {"name": "Tolqin Metall"}}}}]}).encode()
        with temp_dir() as d:
            code, res = self.lei(d, body)
            self.assertEqual(code, 0)
            self.assertEqual(res["result"], "LEI records were found, but none matches the name; check them yourself")

    def test_total_and_truncation_note(self):
        rows = [{"attributes": {"lei": "L%d" % i, "entity": {"legalName": {"name": "Ipak Yoli Savdo %d" % i}}}} for i in range(3)]
        body = json.dumps({"meta": {"pagination": {"total": 25}}, "data": rows}).encode()
        with temp_dir() as d:
            _, res = self.lei(d, body)
            self.assertEqual(res["total"], 25)
            self.assertIn("showing 3 of 25; narrow the name or check GLEIF's register yourself", res["note"])
            saved = json.loads((buyer_dir(d, self.NAME) / "lei.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["total"], 25)

    def test_missing_meta_is_not_an_error(self):
        with temp_dir() as d:
            code, res = self.lei(d, GLEIF_FIX.read_bytes().replace(b'"meta"', b'"xmeta"'))
            self.assertEqual(code, 0)
            self.assertIsNone(res["total"])
            self.assertNotIn("showing", res["note"])

    def test_full_page_with_unknown_total_notes_more(self):
        rows = [{"attributes": {"lei": "L%d" % i, "entity": {"legalName": {"name": "Ipak Yoli Savdo %d" % i}}}} for i in range(10)]
        with temp_dir() as d:
            _, res = self.lei(d, json.dumps({"data": rows}).encode())
            self.assertIsNone(res["total"])
            self.assertIn("showing 10; there may be more; narrow the name or check GLEIF's register yourself", res["note"])

    def test_tempdir_oserror_is_exit_2(self):
        with temp_dir() as d, mock.patch("tempfile.mkdtemp", side_effect=OSError("disk")):
            code, res = self.lei(d, GLEIF_FIX.read_bytes())
            self.assertEqual((code, res["errors"][0]["code"]), (2, "E_FETCH_FAILED"))

    def test_fetch_failure_writes_nothing(self):
        def boom(url, dest, **kw):
            raise fetch.FetchError("the server answered status 429")
        with temp_dir() as d:
            code, res = run_cmd("--data", str(d), "buyer", "lei", self.NAME, "--country", "UZ", download=boom)
            self.assertEqual(code, 2)
            self.assertEqual(res["errors"][0]["code"], "E_FETCH_FAILED")
            self.assertIn("try again in a minute", res["errors"][0]["message"])
            self.assertFalse((Path(d) / "buyers").exists())

    def test_invalid_body_writes_nothing(self):
        with temp_dir() as d:
            code, res = self.lei(d, b"<html>nope</html>")
            self.assertEqual(code, 2)
            self.assertEqual(res["errors"][0]["code"], "E_GLEIF_INVALID")
            self.assertFalse((Path(d) / "buyers").exists())

    def test_bad_input_sends_nothing(self):
        def never(*a, **k):
            raise AssertionError("fetched")
        with temp_dir() as d:
            for argv in (["buyer", "lei", "Ipak", "--country", "UZB"], ["buyer", "lei", "MChJ", "--country", "UZ"],
                         ["buyer", "lei", "  ", "--country", "UZ"]):
                with self.subTest(argv=argv):
                    code, res = run_cmd("--data", str(d), *argv, download=never)
                    self.assertEqual((code, res["errors"][0]["code"]), (2, "E_INPUT_INVALID"))


class MasakTests(unittest.TestCase):
    """``buyer masak``, the alias of ``buyer national --list masak``: it records into national.json."""
    NAME = "Ipak Yoli Savdo"

    def masak(self, d, *extra, name=None):
        return run_cmd("--data", str(d), "buyer", "masak", name or self.NAME, *extra, "--today", "2026-12-11")

    def test_masak_record_dated(self):
        with temp_dir() as d:
            (Path(d) / "company.json").write_text(json.dumps({"country": "TR"}), encoding="utf-8")  # the TR pack names the list
            code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none", "--note", "looked at both pages")
            self.assertEqual(code, 0, res)
            saved = json.loads((buyer_dir(d, self.NAME) / "national.json").read_text(encoding="utf-8"))
            self.assertEqual((saved["name"], saved["key"]), (self.NAME, "ipak yoli savdo"))
            latest = saved["latest"]
            self.assertEqual((latest["checked_on"], latest["result"], latest["note"], latest["list"]),
                             ("2026-12-10", "none", "looked at both pages", "masak"))
            self.assertRegex(latest["recorded_at"], r"^\d{4}-\d{2}-\d{2}T")
            self.assertEqual(saved["checks"], [latest])
            self.assertIn("by hand", saved["statement"])
            self.assertIn("did not read", saved["statement"])
            self.assertIn("https://masak.hmb.gov.tr/", json.dumps(saved))
            self.assertEqual(res["warnings"], [])

    def test_second_check_keeps_both(self):
        with temp_dir() as d:
            self.masak(d, "--checked-on", "2026-12-09", "--result", "none", "--note", "first")
            code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none", "--note", "second")
            self.assertEqual((code, res["warnings"]), (0, []))
            saved = json.loads((buyer_dir(d, self.NAME) / "national.json").read_text(encoding="utf-8"))
            self.assertEqual([c["note"] for c in saved["checks"]], ["first", "second"])
            self.assertEqual(saved["latest"], saved["checks"][-1])

    def test_possible_then_none_warns(self):
        with temp_dir() as d:
            self.masak(d, "--checked-on", "2026-12-09", "--result", "possible")
            code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none")
            self.assertEqual(code, 0)
            self.assertEqual(res["warnings"][0]["message"],
                             "an earlier check on 2026-12-09 found a possible match; make sure it was resolved")
            saved = json.loads((buyer_dir(d, self.NAME) / "national.json").read_text(encoding="utf-8"))
            self.assertEqual([c["result"] for c in saved["checks"]], ["possible", "none"])

    def _masak_path(self, d, file="national.json"):
        p = buyer_dir(d, self.NAME) / file
        p.parent.mkdir(parents=True)
        return p

    def test_old_masak_record_is_read_and_left_as_it_is(self):
        with temp_dir() as d:
            self._masak_path(d, "masak.json").write_text(json.dumps({"name": self.NAME, "checked_on": "2026-12-01", "result": "possible",
                                                       "note": "old", "recorded_at": "2026-12-01T09:00:00Z"}), encoding="utf-8")
            code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none")
            self.assertEqual(code, 0, res)
            saved = json.loads((buyer_dir(d, self.NAME) / "national.json").read_text(encoding="utf-8"))
            self.assertEqual([(c["checked_on"], c["result"], c["list"]) for c in saved["checks"]],
                             [("2026-12-10", "none", "masak")])  # the new check only: masak.json stays as it was
            self.assertEqual(json.loads((buyer_dir(d, self.NAME) / "masak.json").read_text(encoding="utf-8"))["note"], "old")
            self.assertIn("2026-12-01", res["warnings"][0]["message"])  # the old possible match still counts

    def test_unusable_earlier_record_is_refused_and_untouched(self):
        bad = [b"{not json", b"[1, 2]", b'"text"', b'{"checks": ["x"]}', b'{"checks": [null]}',
               b'{"checks": [{"result": "none"}]}', b'{"checks": [{"checked_on": "2026-12-01"}, 5]}',
               b'{"nothing": 1}', b"[" * 100000]
        for raw in bad:
            with self.subTest(raw=raw[:30]), temp_dir() as d:
                path = self._masak_path(d)
                path.write_bytes(raw)
                code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none")
                self.assertEqual((code, res["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
                self.assertIn("national.json", res["errors"][0]["message"])
                self.assertIn("move it aside", res["errors"][0]["message"])
                self.assertEqual(path.read_bytes(), raw)

    def test_empty_today_refused(self):
        with temp_dir() as d:
            code, res = run_cmd("--data", str(d), "buyer", "masak", self.NAME, "--checked-on", "2026-12-10",
                                "--result", "none", "--today", "")
            self.assertEqual((code, res["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            self.assertFalse((Path(d) / "buyers").exists())

    def test_possible_warns_and_is_not_legal_advice(self):
        with temp_dir() as d:
            code, res = self.masak(d, "--checked-on", "2026-12-11", "--result", "possible")
            self.assertEqual(code, 0)
            msg = res["warnings"][0]["message"]
            self.assertIn("do not proceed", msg)
            self.assertIn("not legal advice", msg)

    def test_bad_input_writes_nothing(self):
        cases = [("--checked-on", "2026-12-12", "--result", "none"), ("--checked-on", "2026-02-30", "--result", "none"),
                 ("--checked-on", "11.12.2026", "--result", "none"), ("--checked-on", "2026-12-10", "--result", "clean"),
                 ("--checked-on", "2026-12-10", "--result", "none", "--note", "x" * 2001)]
        with temp_dir() as d:
            for c in cases:
                with self.subTest(c=c):
                    code, res = self.masak(d, *c)
                    self.assertEqual((code, res["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            self.assertFalse((Path(d) / "buyers").exists())
            code, res = self.masak(d, "--checked-on", "2026-12-10", "--result", "none", name="MChJ")
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
