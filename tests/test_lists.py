import contextlib
import io
import json
import os
import shutil
import tracemalloc
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, temp_dir

from caravan import cli, fetch, lists, textfold, translit

FIX = ROOT / "tests" / "fixtures" / "lists"
NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def make_zip(tmp: Path, member="sdn.xml", xml=None) -> Path:
    path = tmp / "SDN_XML.ZIP"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(member, xml if xml is not None else (FIX / "ofac_sdn.xml").read_bytes())
    return path


def raw_for(kind: str, tmp: Path) -> Path:
    return make_zip(tmp) if kind == "ofac" else FIX / (kind + ".xml")


def run(*args, download=None, env=None):
    out = io.StringIO()
    patches = [mock.patch.dict("os.environ", env or {}, clear=False)]
    if download is not None:
        patches.append(mock.patch.object(fetch, "download", download))
    with contextlib.ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        os.environ.pop("CARAVAN_EU_TOKEN", None) if not (env and "CARAVAN_EU_TOKEN" in env) else None
        stack.enter_context(contextlib.redirect_stdout(out))
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def names_of(entries):
    return {e.ref: e for e in entries}


class ParseTests(unittest.TestCase):
    def test_parse_each_kind(self):
        with temp_dir() as tmp:
            un = names_of(lists.parse("un", FIX / "un.xml"))
            self.assertEqual(set(un), {"TLI.001.01", "TLI.002.01", "TLE.001.01"})
            a = un["TLI.001.01"]
            self.assertEqual(a.kind, "individual")
            self.assertIn("Zorvak Pellimont", a.names)
            self.assertIn("Зорвак Пеллимонт", a.names)
            self.assertIn("Zorv Pellimar", a.names)
            self.assertEqual((a.list, a.listed_on, a.programme, a.countries),
                             ("un", "2020-03-15", "Testland Sanctions", ["Testland"]))
            self.assertEqual(un["TLI.002.01"].names, ["Quillon Marberry Dask"])
            self.assertEqual(un["TLE.001.01"].kind, "entity")
            self.assertIn("BVT Company", un["TLE.001.01"].names)

            of = names_of(lists.parse("ofac", make_zip(tmp)))
            self.assertEqual(set(of), {"800001", "800002", "800003"})
            self.assertEqual(of["800001"].names[0], "Orvelan Tamberkis")
            self.assertIn("Орвелан Тамберкис", of["800001"].names)
            self.assertIn("Orv Tamber", of["800001"].names)
            self.assertEqual(of["800001"].programme, "TESTPROG, TESTPROG2")
            self.assertEqual(of["800001"].countries, ["Testland"])
            self.assertEqual(of["800002"].names, ["Pellwick Harbour Logistics Ltd"])
            self.assertEqual(of["800002"].kind, "entity")

            eu = names_of(lists.parse("eu", FIX / "eu.xml"))
            self.assertEqual(set(eu), {"EU.9999.01", "EU.9999.02"})
            self.assertEqual(eu["EU.9999.01"].names, ["Velmora Kastrin", "Велмора Кастрин"])
            self.assertEqual((eu["EU.9999.01"].listed_on, eu["EU.9999.01"].programme, eu["EU.9999.01"].countries),
                             ("2022-02-25", "TESTREG", ["TL"]))
            self.assertEqual(eu["EU.9999.02"].kind, "entity")

            uk = names_of(lists.parse("uk", FIX / "uk.xml"))
            self.assertEqual(set(uk), {"TST0001", "TST0002"})
            self.assertEqual(uk["TST0001"].names, ["Hallbrook Ivor Spandrel", "Ivo Spandrel", "Хэлбрук Спандрел"])
            self.assertEqual((uk["TST0001"].listed_on, uk["TST0001"].programme, uk["TST0001"].countries),
                             ("2022-03-01", "Testland", ["Testland"]))
            self.assertEqual(uk["TST0002"].kind, "entity")

    def test_parse_returns_iterator(self):
        it = lists.parse("un", FIX / "un.xml")
        self.assertIs(iter(it), it)

    def test_wrong_kind_refused(self):
        with self.assertRaises(lists.ListInvalid):
            list(lists.parse("un", FIX / "uk.xml"))
        with temp_dir() as tmp:
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("eu", make_zip(tmp)))  # an OFAC ZIP is not an EU file

    def test_login_page_refused(self):
        for kind in ("un", "ofac", "eu", "uk"):
            with self.assertRaises(lists.ListInvalid, msg=kind):
                list(lists.parse(kind, FIX / "login.html"))

    def test_uk_csv_as_xml_refused(self):
        with self.assertRaises(lists.ListInvalid):
            list(lists.parse("uk", FIX / "uk.csv"))

    def test_doctype_refused(self):
        with temp_dir() as tmp:
            bad = tmp / "un.xml"
            text = (FIX / "un.xml").read_text(encoding="utf-8")
            bad.write_text(text.replace("<CONSOLIDATED_LIST", '<!DOCTYPE x [<!ENTITY a "b">]>\n<CONSOLIDATED_LIST', 1),
                           encoding="utf-8")
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("un", bad))
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("ofac", make_zip(tmp, xml=bad.read_bytes())))

    def test_zip_bomb_refused(self):
        with temp_dir() as tmp:
            zp = make_zip(tmp, xml=(FIX / "ofac_sdn.xml").read_bytes() + b"<!-- " + b"a" * 200000 + b" -->")
            with mock.patch.object(lists, "MAX_UNPACKED", 50000):
                with self.assertRaises(lists.ListInvalid):
                    list(lists.parse("ofac", zp))

    def test_zip_must_hold_one_member(self):
        with temp_dir() as tmp:
            zp = tmp / "two.zip"
            with zipfile.ZipFile(zp, "w") as z:
                z.writestr("a.xml", b"<x/>")
                z.writestr("b.xml", b"<x/>")
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("ofac", zp))

    def test_empty_list_refused(self):
        with temp_dir() as tmp:
            p = tmp / "un.xml"
            p.write_text('<CONSOLIDATED_LIST dateGenerated="2026-12-10"></CONSOLIDATED_LIST>', encoding="utf-8")
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("un", p))


class IndexTests(unittest.TestCase):
    def build(self, kind, tmp, keep=False):
        raw = tmp / ("raw." + ("zip" if kind == "ofac" else "xml"))
        if kind == "ofac":
            make_zip(tmp).replace(raw)
        else:
            shutil.copy(FIX / (kind + ".xml"), raw)
        path = lists.build_index(kind, raw, tmp / "data", now=NOW)
        return raw, path

    def test_index_written_raw_deleted(self):
        for kind in ("un", "ofac", "eu", "uk"):
            with temp_dir() as tmp:
                raw, path = self.build(kind, tmp)
                self.assertEqual(path, tmp / "data" / "lists" / (kind + ".index.json"))
                self.assertFalse(raw.exists(), kind)
                self.assertEqual(sorted(p.name for p in (tmp / "data" / "lists").iterdir()), [kind + ".index.json"])
                obj = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(set(obj), {"entries", "source_date", "retrieved_at", "credit", "list", "count", "skipped",
                                            "origin"})
                self.assertEqual(obj["origin"], "fetch")
                self.assertEqual(obj["retrieved_at"], "2026-12-11T12:00:00Z")
                self.assertEqual(obj["count"], len(obj["entries"]))
                self.assertEqual(set(obj["entries"][0]),
                                 {"ref", "kind", "names", "countries", "listed_on", "programme"})
                self.assertTrue(obj["credit"])
                idx = lists.load_index(kind, tmp / "data", NOW)
                self.assertEqual(len(idx.entries), obj["count"])
                self.assertEqual(idx.entries[0].list, kind)

    def test_source_dates(self):
        want = {"un": "2026-12-10", "ofac": "2026-12-09", "eu": "2026-12-10", "uk": None}
        for kind, date in want.items():
            with temp_dir() as tmp:
                self.build(kind, tmp)
                self.assertEqual(lists.load_index(kind, tmp / "data", NOW).source_date, date, kind)

    def test_uk_credit_has_open_government_licence(self):
        with temp_dir() as tmp:
            self.build("uk", tmp)
            self.assertIn("Contains public sector information licensed under the Open Government Licence v3.0",
                          lists.load_index("uk", tmp / "data", NOW).credit)

    def test_load_index_with_unparseable_date_is_list_invalid(self):
        with temp_dir() as tmp:
            self.build("un", tmp)
            path = tmp / "data" / "lists" / "un.index.json"
            obj = json.loads(path.read_text(encoding="utf-8"))
            for bad in ("2026-12-11", None, 5):
                obj["retrieved_at"] = bad
                path.write_text(json.dumps(obj), encoding="utf-8")
                with self.assertRaises(lists.ListInvalid):
                    lists.load_index("un", tmp / "data", NOW)

    def test_index_stale_after_24h(self):
        with temp_dir() as tmp:
            self.build("un", tmp)
            lists.load_index("un", tmp / "data", NOW + timedelta(hours=23, minutes=59))
            with self.assertRaises(lists.Stale):
                lists.load_index("un", tmp / "data", NOW + timedelta(hours=24, minutes=1))

    def test_missing_index(self):
        with temp_dir() as tmp:
            with self.assertRaises(lists.NotFetched):
                lists.load_index("un", tmp, NOW)

    def test_failed_parse_keeps_previous_index(self):
        with temp_dir() as tmp:
            self.build("un", tmp)
            before = (tmp / "data" / "lists" / "un.index.json").read_bytes()
            bad = tmp / "bad.xml"
            bad.write_bytes((FIX / "un.xml").read_bytes()[:-60])  # cut off mid-document
            with self.assertRaises(lists.ListInvalid):
                lists.build_index("un", bad, tmp / "data", now=NOW)
            self.assertEqual((tmp / "data" / "lists" / "un.index.json").read_bytes(), before)
            self.assertEqual(sorted(p.name for p in (tmp / "data" / "lists").iterdir()), ["un.index.json"])
            self.assertTrue(bad.exists())  # a raw file that failed is kept for the user

    def test_large_file_streams(self):
        n = 50000
        with temp_dir() as tmp:
            raw = tmp / "big.xml"
            with open(raw, "w", encoding="utf-8") as f:
                f.write('<CONSOLIDATED_LIST dateGenerated="2026-12-10"><INDIVIDUALS>')
                for i in range(n):
                    f.write("<INDIVIDUAL><FIRST_NAME>Name%d</FIRST_NAME><SECOND_NAME>Family%d</SECOND_NAME>"
                            "<REFERENCE_NUMBER>R%d</REFERENCE_NUMBER><LISTED_ON>2020-01-01</LISTED_ON>"
                            "<INDIVIDUAL_ALIAS><ALIAS_NAME>Alias %d</ALIAS_NAME></INDIVIDUAL_ALIAS>"
                            "<COMMENTS1>%s</COMMENTS1></INDIVIDUAL>" % (i, i, i, i, "x" * 200))
                f.write("</INDIVIDUALS></CONSOLIDATED_LIST>")
            it = lists.parse("un", raw)
            self.assertIs(iter(it), it)
            tracemalloc.start()
            try:
                path = lists.build_index("un", raw, tmp / "data", now=NOW)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertLess(peak, 100 * 1024 * 1024)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["count"], n)
            self.assertFalse(raw.exists())


class CliTests(unittest.TestCase):
    def test_eu_without_token(self):
        with temp_dir() as tmp:
            calls = []
            code, out = run("lists", "fetch", "eu", "--data", str(tmp), download=lambda *a, **k: calls.append(a))
            self.assertEqual(code, 0)
            self.assertEqual(calls, [])
            self.assertIn("EU list: not checked (no token)", json.dumps(out))
            self.assertIn("https://webgate.ec.europa.eu/fsd/fsf", json.dumps(out))
            code, out = run("lists", "status", "--data", str(tmp))
            self.assertEqual(code, 0)
            eu = [x for x in out["lists"] if x["list"] == "eu"][0]
            self.assertEqual(eu["state"], "not fetched")
            self.assertIn("not checked", eu["note"])
            self.assertEqual({x["state"] for x in out["lists"] if x["list"] != "eu"}, {"not fetched"})

    def test_fetch_all_skips_eu_without_token(self):
        with temp_dir() as tmp:
            urls = []

            def download(url, dest, **kw):
                urls.append(url)
                dest = Path(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                name = "un.xml" if "scsanctions" in url else "uk.xml" if "fcdo" in url else None
                if name is None:
                    raise fetch.FetchError("the request was redirected to https://x, which is not https on an allowed host")
                shutil.copy(FIX / name, dest)
                return dest
            code, out = run("lists", "fetch", "all", "--data", str(tmp), download=download)
            self.assertFalse(any("webgate" in u for u in urls))
            states = {x["list"]: x for x in out["lists"]}
            self.assertEqual(states["un"]["entries"], 3)
            self.assertEqual(states["uk"]["entries"], 2)
            self.assertEqual(states["eu"]["state"], "not checked")
            self.assertEqual(code, 2)  # ofac redirect failed safe
            self.assertEqual(out["errors"][0]["code"], "E_FETCH_FAILED")
            self.assertTrue((tmp / "lists" / "un.index.json").exists())

    def test_eu_with_token_file_redacts(self):
        with temp_dir() as tmp:
            tok = tmp / "token.txt"
            tok.write_text("SECRET-TOKEN-123\n", encoding="utf-8")
            seen = {}

            def download(url, dest, **kw):
                seen.update(url=url, kw=kw)
                raise fetch.FetchError("the server answered status 403")
            code, out = run("lists", "fetch", "eu", "--eu-token-file", str(tok), "--data", str(tmp / "d"),
                            download=download)
            self.assertEqual(code, 2)
            self.assertIn("SECRET-TOKEN-123", seen["url"])
            self.assertEqual(tuple(seen["kw"]["secret_params"]), ("token",))
            self.assertNotIn("SECRET-TOKEN-123", json.dumps(out))
            self.assertEqual(out["errors"][0]["code"], "E_FETCH_FAILED")

    def test_eu_token_from_env(self):
        with temp_dir() as tmp:
            seen = []

            def download(url, dest, **kw):
                seen.append(url)
                dest = Path(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(FIX / "eu.xml", dest)
                return dest
            code, out = run("lists", "fetch", "eu", "--data", str(tmp), download=download,
                            env={"CARAVAN_EU_TOKEN": "ENV-TOKEN-9"})
            self.assertEqual(code, 0, out)
            self.assertIn("ENV-TOKEN-9", seen[0])
            self.assertNotIn("ENV-TOKEN-9", json.dumps(out))
            self.assertEqual(out["lists"][0]["entries"], 2)

    def test_eu_token_with_odd_characters_refused_without_echo(self):
        for how in ("env", "file"):
            for bad in ("tok en", "tok\x01en", "tok\ten"):
                with temp_dir() as tmp:
                    seen = []
                    args = ["lists", "fetch", "eu", "--data", str(tmp)]
                    env = {}
                    if how == "env":
                        env["CARAVAN_EU_TOKEN"] = bad
                    else:
                        tf = tmp / "t.txt"
                        tf.write_text(bad, encoding="utf-8")
                        args += ["--eu-token-file", str(tf)]
                    code, out = run(*args, download=lambda url, dest, **kw: seen.append(url), env=env)
                    self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), (how, bad))
                    self.assertEqual(seen, [])
                    self.assertNotIn(bad, json.dumps(out))

    def test_eu_token_file_first_line_used(self):
        with temp_dir() as tmp:
            seen = []

            def download(url, dest, **kw):
                seen.append(url)
                dest = Path(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(FIX / "eu.xml", dest)
                return dest
            tf = tmp / "t.txt"
            tf.write_text("\n FIRST-token_1 \nSECOND-token\n", encoding="utf-8")
            code, out = run("lists", "fetch", "eu", "--data", str(tmp), "--eu-token-file", str(tf), download=download)
            self.assertEqual(code, 0, out)
            self.assertIn("token=FIRST-token_1", seen[0])
            self.assertNotIn("SECOND", seen[0])

    def test_fetch_over_cap(self):
        with temp_dir() as tmp:
            def download(url, dest, **kw):
                raise fetch.FetchError("the file is larger than 104857600 bytes")
            code, out = run("lists", "fetch", "uk", "--data", str(tmp), download=download)
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_FETCH_FAILED")
            self.assertIn("https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml", out["manual"]["url"])
            self.assertTrue(out["manual"]["then"].startswith("lists import uk "))
            self.assertFalse((tmp / "lists" / "uk.index.json").exists())

    def test_import_and_status(self):
        with temp_dir() as tmp:
            src = un_dated(tmp, days_ago(1), name="mine.xml")  # a recent date of its own, so the test does not age
            code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["lists"][0]["entries"], 3)
            self.assertTrue((tmp / "d" / "lists" / "un.index.json").exists())
            code, out = run("lists", "status", "--data", str(tmp / "d"))
            un = [x for x in out["lists"] if x["list"] == "un"][0]
            self.assertEqual(un["source_date"], days_ago(1))
            self.assertIn("retrieved_at", un)
            self.assertIn("age_hours", un)
            self.assertEqual(un["state"], "fresh")

    def test_import_leaves_users_file_alone(self):
        with temp_dir() as tmp:
            src = tmp / "mine.xml"
            shutil.copy(FIX / "un.xml", src)
            before = src.read_bytes()
            code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual(code, 0, out)
            self.assertTrue(src.exists())
            self.assertEqual(src.read_bytes(), before)
            self.assertIs(out["lists"][0]["raw_deleted"], False)
            self.assertIn("left where it was", out["lists"][0]["note"])
            self.assertEqual([p.name for p in (tmp / "d").rglob("*") if p.is_file()], ["un.index.json"])

    def test_import_bad_file_exits_2_writes_nothing(self):
        with temp_dir() as tmp:
            code, out = run("lists", "import", "un", str(FIX / "login.html"), "--data", str(tmp / "d"))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_LIST_INVALID")
            self.assertFalse((tmp / "d" / "lists" / "un.index.json").exists())
            code, out = run("lists", "import", "un", str(tmp / "missing.xml"), "--data", str(tmp / "d"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))

    def test_status_stale(self):
        with temp_dir() as tmp:
            raw = tmp / "r.xml"
            shutil.copy(FIX / "un.xml", raw)
            lists.build_index("un", raw, tmp / "d", now=datetime.now(timezone.utc) - timedelta(hours=30))
            code, out = run("lists", "status", "--data", str(tmp / "d"))
            un = [x for x in out["lists"] if x["list"] == "un"][0]
            self.assertEqual(un["state"], "stale")
            self.assertGreaterEqual(un["age_hours"], 30)


def un_dated(tmp: Path, source_date, name="un.xml") -> Path:
    """The synthetic UN list with its own date set to ``source_date`` (YYYY-MM-DD), or with no date at all (None)."""
    text = (FIX / "un.xml").read_text(encoding="utf-8")
    old = 'dateGenerated="2026-12-10T08:15:00.000Z"'
    assert old in text
    text = text.replace(old, 'dateGenerated="%sT08:15:00.000Z"' % source_date if source_date else "")
    p = tmp / name
    p.write_text(text, encoding="utf-8")
    return p


def days_ago(n: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).date().isoformat()


class SourceDateTests(unittest.TestCase):
    """Final review, Important 2 (controller ruling): an imported list counts from the file's own time and date."""

    def status_of(self, data, kind="un"):
        code, out = run("lists", "status", "--data", str(data))
        return code, out, [x for x in out["lists"] if x["list"] == kind][0]

    def test_import_retrieved_at_is_the_file_time(self):
        with temp_dir() as tmp:
            src = un_dated(tmp, days_ago(1))
            three_days = (datetime.now(timezone.utc) - timedelta(days=3)).timestamp()
            os.utime(str(src), (three_days, three_days))
            code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual(code, 0, out)  # the index is still built
            self.assertIn("W_LIST_FILE_OLD", [w["code"] for w in out["warnings"]])
            got = datetime.strptime(out["lists"][0]["retrieved_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            self.assertLess(abs((got - datetime.fromtimestamp(three_days, timezone.utc)).total_seconds()), 2)
            self.assertEqual(out["lists"][0]["origin"], "import")
            _, _, un = self.status_of(tmp / "d")
            self.assertEqual(un["state"], "stale")
            with self.assertRaises(lists.Stale):
                lists.load_index("un", tmp / "d", datetime.now(timezone.utc))

    def test_old_imported_un_file_not_checked(self):
        with temp_dir() as tmp:
            src = un_dated(tmp, "2024-01-15")
            code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual(code, 0, out)
            self.assertIn("W_LIST_OUTDATED", [w["code"] for w in out["warnings"]])
            code, out, un = self.status_of(tmp / "d")
            self.assertEqual(code, 0, out)
            self.assertNotEqual(un["state"], "fresh")
            self.assertEqual(un["note"], "not checked: list dated 2024-01-15, download a current copy")
            with self.assertRaises(lists.Outdated) as cm:
                lists.load_index("un", tmp / "d", datetime.now(timezone.utc))
            self.assertEqual(str(cm.exception), "not checked: list dated 2024-01-15, download a current copy")

    def test_imported_list_without_a_date_not_checked(self):
        with temp_dir() as tmp:
            src = un_dated(tmp, None)
            code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual(code, 0, out)
            with self.assertRaises(lists.Outdated) as cm:
                lists.load_index("un", tmp / "d", datetime.now(timezone.utc))
            self.assertEqual(str(cm.exception), "not checked: list has no date, download a current copy")

    def test_source_date_45_days_warns_and_still_counts(self):
        with temp_dir() as tmp:
            d = days_ago(45)
            raw = un_dated(tmp, d)
            lists.build_index("un", raw, tmp / "d")  # a fetch: retrieved now
            now = datetime.now(timezone.utc)
            idx = lists.load_index("un", tmp / "d", now)  # still counts
            self.assertEqual(lists.source_check(idx, now),
                             ("warn", "UN list dated %s; check the publisher has no newer copy" % d))
            code, out, un = self.status_of(tmp / "d")
            self.assertEqual((code, un["state"]), (0, "fresh"))
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_LIST_STALE"])
            self.assertIn("dated %s; check the publisher has no newer copy" % d, out["warnings"][0]["message"])

    def test_source_date_over_90_days_not_checked_even_when_fetched(self):
        with temp_dir() as tmp:
            d = days_ago(91)
            lists.build_index("un", un_dated(tmp, d), tmp / "d")
            with self.assertRaises(lists.Outdated):
                lists.load_index("un", tmp / "d", datetime.now(timezone.utc))
            lists.build_index("un", un_dated(tmp, days_ago(90)), tmp / "d")
            lists.load_index("un", tmp / "d", datetime.now(timezone.utc))  # 90 days is still usable

    def test_fresh_fetch_unchanged(self):
        with temp_dir() as tmp:
            src = un_dated(tmp, days_ago(1), name="src.xml")
            old = (datetime.now(timezone.utc) - timedelta(days=5)).timestamp()
            os.utime(str(src), (old, old))  # a fetch keeps retrieved_at = now, whatever the file time

            def download(url, dest, **kw):
                dest = Path(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(dest))
                return dest
            before = datetime.now(timezone.utc).replace(microsecond=0)
            code, out = run("lists", "fetch", "un", "--data", str(tmp / "d"), download=download)
            self.assertEqual(code, 0, out)
            got = datetime.strptime(out["lists"][0]["retrieved_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            self.assertGreaterEqual(got, before)
            self.assertEqual(out["lists"][0]["origin"], "fetch")
            self.assertEqual(out["warnings"], [])
            _, out, un = self.status_of(tmp / "d")
            self.assertEqual(un["state"], "fresh")
            self.assertEqual(out["warnings"], [])

    def test_fetched_list_without_date_still_counts(self):
        with temp_dir() as tmp:
            lists.build_index("uk", FIX / "uk.xml", tmp / "d", delete_raw=False)
            idx = lists.load_index("uk", tmp / "d", datetime.now(timezone.utc))
            self.assertIsNone(idx.source_date)
            self.assertIsNone(lists.source_check(idx, datetime.now(timezone.utc)))


class FixtureHygieneTests(unittest.TestCase):
    @staticmethod
    def _names(obj, out):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "name" and isinstance(v, str):
                    out.append(v)
                else:
                    FixtureHygieneTests._names(v, out)
        elif isinstance(obj, list):
            for v in obj:
                FixtureHygieneTests._names(v, out)
        return out

    def test_no_demo_company_names_in_fixtures(self):
        demo = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
        names = []
        for p in demo.glob("*.json"):
            self._names(json.loads(p.read_text(encoding="utf-8")), names)
        self.assertGreaterEqual(len(names), 2)  # the company and the buyer
        needles = set()
        for n in names:
            needles.add(textfold.fold(n))
            needles.update(w for w in textfold.fold(n).split() if len(w) >= 5)
        for p in FIX.iterdir():
            text = p.read_text(encoding="utf-8")
            haystacks = [textfold.fold(v) for v in translit.variants(text)]
            for needle in needles:
                for h in haystacks:
                    self.assertNotIn(needle, h, "%s holds %r" % (p.name, needle))


class RoundOneTests(unittest.TestCase):
    def test_dates_use_each_lists_own_order(self):
        self.assertEqual(lists._iso("05/03/2022", lists._DAY_FIRST), "2022-03-05")
        self.assertEqual(lists._iso("05/03/2022", lists._MONTH_FIRST), "2022-05-03")
        self.assertEqual(lists._iso("2022-03-05"), "2022-03-05")
        with temp_dir() as tmp:
            xml = (FIX / "uk.xml").read_text(encoding="utf-8").replace("2022-03-01", "05/03/2022")
            p = tmp / "uk.xml"
            p.write_text(xml, encoding="utf-8")
            got = names_of(lists.parse("uk", p))
            self.assertEqual(got["TST0001"].listed_on, "2022-03-05")

    def _odd_un(self, tmp):
        text = (FIX / "un.xml").read_text(encoding="utf-8")
        text = text.replace("<REFERENCE_NUMBER>TLI.002.01</REFERENCE_NUMBER>", "")  # no reference number: DATAID
        text = text.replace("<DATAID>900002</DATAID>", "")  # ... and no DATAID either
        text = text.replace("</ENTITIES>", "<ENTITY><DATAID>900102</DATAID><LISTED_ON>2020-01-01</LISTED_ON></ENTITY></ENTITIES>")
        p = tmp / "odd.xml"
        p.write_text(text, encoding="utf-8")
        return p

    def test_missing_ref_gets_position_and_nameless_is_counted(self):
        with temp_dir() as tmp:
            p = self._odd_un(tmp)
            got = list(lists.parse("un", p))
            self.assertEqual(len(got), 3)
            self.assertIn("un-pos-2", [e.ref for e in got])
            keep = tmp / "keep.xml"
            shutil.copy(p, keep)
            path = lists.build_index("un", keep, tmp / "d", now=NOW)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["skipped"], 1)
            code, out = run("lists", "import", "un", str(p), "--data", str(tmp / "d2"))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["lists"][0]["skipped"], 1)
            skipped = [w for w in out["warnings"] if w["code"] == "W_LIST_ENTRIES_SKIPPED"]
            self.assertEqual(len(skipped), 1)  # (a W_LIST_STALE for the fixture's own date may come as well)
            self.assertIn("1 record", skipped[0]["message"])

    def test_clean_list_has_no_skipped_warning(self):
        with temp_dir() as tmp:
            code, out = run("lists", "import", "un", str(FIX / "un.xml"), "--data", str(tmp))
            skipped = [w for w in out["warnings"] if w["code"] == "W_LIST_ENTRIES_SKIPPED"]
            self.assertEqual((skipped, out["lists"][0]["skipped"]), ([], 0))

    def test_damaged_zip_is_list_invalid_not_a_crash(self):
        import random
        rnd = random.Random(7)
        noise = "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz0123456789 ") for _ in range(60000))
        xml = (FIX / "ofac_sdn.xml").read_bytes().replace(b"</sdnList>", ("<!-- " + noise + " -->").encode() + b"</sdnList>")
        with temp_dir() as tmp:
            zp = make_zip(tmp, xml=xml)
            data = bytearray(zp.read_bytes())
            data[30 + len("sdn.xml")] |= 0x07  # first deflate block header: reserved block type -> zlib.error
            zp.write_bytes(bytes(data))
            with self.assertRaises(lists.ListInvalid):
                list(lists.parse("ofac", zp))
            code, out = run("lists", "import", "ofac", str(zp), "--data", str(tmp / "d"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_LIST_INVALID"))

    def test_manual_instructions_never_name_a_data_folder_path(self):
        with temp_dir() as tmp:
            code, out = run("lists", "fetch", "uk", "--data", str(tmp), download=lambda *a, **k: (_ for _ in ()).throw(
                fetch.FetchError("the server answered status 500")))
            self.assertEqual(code, 2)
            text = json.dumps(out)
            self.assertNotIn(str(tmp).replace("\\", "\\\\"), text)
            self.assertNotIn("save_to", out["manual"])
            self.assertIn("Downloads folder", out["manual"]["instructions"])
            self.assertIn("lists import uk", out["manual"]["then"])

    def test_replace_failure_keeps_old_index_and_exits_2(self):
        with temp_dir() as tmp:
            raw = tmp / "a.xml"
            shutil.copy(FIX / "un.xml", raw)
            lists.build_index("un", raw, tmp / "d", now=NOW)
            before = (tmp / "d" / "lists" / "un.index.json").read_bytes()
            src = tmp / "b.xml"
            shutil.copy(FIX / "un.xml", src)
            with mock.patch.object(os, "replace", side_effect=PermissionError("in use")):
                with self.assertRaises(lists.IndexWriteFailed):
                    lists.build_index("un", src, tmp / "d", now=NOW)
                code, out = run("lists", "import", "un", str(src), "--data", str(tmp / "d"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INDEX_WRITE_FAILED"))
            self.assertEqual((tmp / "d" / "lists" / "un.index.json").read_bytes(), before)
            self.assertEqual([p.name for p in (tmp / "d" / "lists").iterdir()], ["un.index.json"])
            self.assertTrue(src.exists())


if __name__ == "__main__":
    unittest.main()
