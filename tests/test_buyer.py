import contextlib
import io
import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests.helpers import codes, temp_dir
from tests.test_cmd_buyer import write_index

from caravan import buyer, cli, cmd_buyer, feasibility, io_utf8, names, report
from caravan.cliutil import _Blocked

NAME = "Vymyshlennaya Kompaniya MChJ"
FOLDER = names.folder(NAME)
TODAY = date.today().isoformat()


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def latest_of(o):
    """masak.json's latest check, made the same object as the last entry of its checks: the report reads the checks
    (fix wave 4), so a test that edits the latest check edits both."""
    o["checks"][-1] = o["latest"]
    return o["latest"]


def setup(d, hit=None, kinds=("un", "ofac", "eu", "uk"), masak="none", lei=True, country="TR"):
    """A buyer folder as the earlier commands leave it: screen, LEI and national-list files. The seller is in
    ``country`` (TR: the TR pack names the list ``masak``); None leaves the profile out."""
    if country is not None:
        (Path(d) / "company.json").write_text(json.dumps({"country": country}), encoding="utf-8")
    for kind in kinds:
        entries = [("U1", ["Vymyshlennaya Kompaniya Ltd"], ["Uzbekistan"])] if hit == kind else [("X1", ["Zeytin Makina"], [])]
        write_index(d, kind, entries)
    code, res = run_cli("--data", str(d), "buyer", "screen", NAME, "--country", "UZ", "--hs", "6302")
    assert code == 0, res
    folder = Path(d) / "buyers" / FOLDER
    if lei:
        (folder / "lei.json").write_text(json.dumps({
            "name": NAME, "country": "UZ", "retrieved_at": TODAY + "T10:00:00Z", "records": [], "total": 0,
            "credit": "LEI data: GLEIF, CC0", "result": "no LEI found (many small firms have none); that is a gap in what Caravan could look up",
            "warnings": []}), encoding="utf-8")
    if masak:
        code, res = run_cli("--data", str(d), "buyer", "masak", NAME, "--checked-on", TODAY, "--result", masak,
                            "--today", TODAY)
        assert code == 0, res
    return folder


def findings(d, **over):
    base = {"verdict": "proceed", "findings": [{"tier": "MEDIUM", "text": "Trades under this name since 2019",
                                                "source": "company website", "date": TODAY}],
            "red_flags": [], "questions": [{"question": "Who owns the firm?", "decision": "whether to ask for prepayment"}],
            "red_lines": [{"condition": "the buyer refuses to name its owners", "why": "no one to hold to the contract", "met": False}],
            "resolutions": []}
    base.update(over)
    p = Path(d) / "findings.json"
    p.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    return p


def assemble(d, **over):
    return buyer.assemble(Path(d), FOLDER, findings(d, **over), today=date.fromisoformat(TODAY))


class VerdictTests(unittest.TestCase):
    def test_proceed_when_everything_is_read_and_resolved(self):
        with temp_dir() as d:
            setup(d)
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed")
            self.assertEqual(report.check(rep), [])
            self.assertTrue(all(v.startswith("checked ") for v in rep["list_status"].values()), rep["list_status"])
            self.assertEqual(set(rep["list_status"]), {"un", "ofac", "eu", "uk", "national"})
            self.assertIn("no cap", rep["verdict_basis"]["rule"])

    def test_buyer_never_proceed_with_hit(self):
        with temp_dir() as d:
            setup(d, hit="un")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual(rep["unresolved"][0]["list"], "un")
            self.assertEqual(rep["unresolved"][0]["ref"], "U1")
            self.assertIn("unresolved", rep["verdict_basis"]["rule"])
            self.assertEqual(rep["verdict_basis"]["proposed"], "proceed")

    def test_documented_resolution_allows_proceed(self):
        with temp_dir() as d:
            setup(d, hit="un")
            res = {"list": "un", "ref": "U1", "resolution": "different company: other tax number",
                   "source": "UN list entry and the buyer's registration", "date": TODAY}
            rep = assemble(d, resolutions=[res])
            self.assertEqual(rep["verdict"], "proceed")
            self.assertEqual(rep["unresolved"], [])
            self.assertIn("Resolved: different company", json.dumps(rep))
            for bad in ({"resolution": ""}, {"source": ""}, {"date": ""}, {"ref": "U2"}, {"list": "ofac"}):
                rep = assemble(d, resolutions=[dict(res, **bad)])
                self.assertEqual(rep["verdict"], "proceed with checks", bad)

    def test_resolution_matching_no_hit_warns(self):
        with temp_dir() as d:
            setup(d, hit="un")
            res = {"list": "UN Security Council Consolidated List", "ref": "U1", "resolution": "different company",
                   "source": "registry", "date": TODAY}
            rep = assemble(d, resolutions=[res])
            codes = [w["code"] for w in rep["warnings"]]
            self.assertIn("W_RESOLUTION_UNMATCHED", codes)
            w = [w for w in rep["warnings"] if w["code"] == "W_RESOLUTION_UNMATCHED"][0]
            self.assertIn("UN Security Council Consolidated List", w["message"])
            self.assertIn("U1", w["message"])
            self.assertEqual(rep["verdict"], "proceed with checks")
            good = assemble(d, resolutions=[dict(res, list="un")])
            self.assertNotIn("W_RESOLUTION_UNMATCHED", [w["code"] for w in good["warnings"]])

    def test_buyer_not_checked_list_blocks_proceed(self):
        with temp_dir() as d:
            setup(d, kinds=("un", "ofac", "uk"))  # no EU index
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertTrue(rep["list_status"]["eu"].startswith("not checked: "))
            self.assertIn("eu", rep["verdict_basis"]["rule"])
            self.assertEqual(report.check(rep), [])

    def test_masak_not_recorded_blocks_proceed(self):
        with temp_dir() as d:
            setup(d, masak=None)
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["national"], "not checked: no manual check recorded")
            self.assertEqual(rep["verdict"], "proceed with checks")

    def test_a_resolution_written_before_plan_4b_still_matches(self):
        """The list was called masak and the ref was the check's date; both forms resolve the hit."""
        with temp_dir() as d:
            setup(d, masak="possible")
            res = {"list": "masak", "ref": TODAY, "resolution": "namesake, different firm",
                   "source": "Resmi Gazete page read by hand", "date": TODAY}
            rep = assemble(d, resolutions=[res])
            self.assertNotIn("W_RESOLUTION_UNMATCHED", [w["code"] for w in rep["warnings"]])
            self.assertEqual(rep["unresolved"], [])
            self.assertEqual(rep["verdict"], "proceed")
            new = dict(res, list="national", ref="masak " + TODAY)
            rep = assemble(d, resolutions=[new])
            self.assertEqual((rep["unresolved"], rep["verdict"]), ([], "proceed"))
            self.assertNotIn("W_RESOLUTION_UNMATCHED", [w["code"] for w in rep["warnings"]])

    def test_masak_resolution_with_result_none_is_unmatched(self):
        with temp_dir() as d:
            setup(d, masak="none")
            res = {"list": "masak", "ref": TODAY, "resolution": "x", "source": "y", "date": TODAY}
            rep = assemble(d, resolutions=[res])
            self.assertIn("W_RESOLUTION_UNMATCHED", [w["code"] for w in rep["warnings"]])

    def test_masak_possible_is_an_unresolved_hit(self):
        with temp_dir() as d:
            setup(d, masak="possible")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual((rep["unresolved"][0]["list"], rep["unresolved"][0]["ref"]), ("national", "masak " + TODAY))
            res = {"list": "national", "ref": rep["unresolved"][0]["ref"], "resolution": "namesake, different firm",
                   "source": "Resmi Gazete page read by hand", "date": TODAY}
            self.assertEqual(assemble(d, resolutions=[res])["verdict"], "proceed")

    def test_stale_screen(self):
        with temp_dir() as d:
            folder = setup(d)
            path = folder / "screen.json"
            screen = json.loads(path.read_text(encoding="utf-8"))
            old = (date.fromisoformat(TODAY) - timedelta(days=8)).isoformat()
            screen["screened_at"] = old + "T09:00:00Z"
            screen["screened_on"] = old  # the local day is the one compared (Touch-ups A5)
            path.write_text(json.dumps(screen), encoding="utf-8")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            for kind in ("un", "ofac", "eu", "uk"):
                self.assertEqual(rep["list_status"][kind], "not checked: screen older than 7 days")
            self.assertIn("W_SCREEN_OLD", codes_of(rep["warnings"]))
            self.assertIn("screen again before you sign", json.dumps(rep["warnings"]))
            self.assertNotIn("no match found", json.dumps(rep["sections"][1]))
            # exactly 7 days old is still current
            screen["screened_on"] = (date.fromisoformat(TODAY) - timedelta(days=7)).isoformat()
            screen["screened_at"] = screen["screened_on"] + "T09:00:00Z"
            path.write_text(json.dumps(screen), encoding="utf-8")
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_stop_is_never_capped_upward_and_red_line_stops(self):
        with temp_dir() as d:
            setup(d)
            self.assertEqual(assemble(d, verdict="stop")["verdict"], "stop")
            rl = [{"condition": "the buyer refuses to name its owners", "why": "no one to hold", "met": True}]
            rep = assemble(d, red_lines=rl)
            self.assertEqual(rep["verdict"], "stop")
            self.assertIn("red line", rep["verdict_basis"]["rule"])
            rep = assemble(d, red_lines=rl, verdict="proceed with checks")
            self.assertEqual(rep["verdict"], "stop")
            setup(d, hit="un")
            self.assertEqual(assemble(d, verdict="stop")["verdict"], "stop")

    def test_no_proposal_picks_the_most_cautious(self):
        with temp_dir() as d:
            setup(d)
            f = findings(d)
            data = json.loads(f.read_text(encoding="utf-8"))
            del data["verdict"]
            f.write_text(json.dumps(data), encoding="utf-8")
            rep = buyer.assemble(Path(d), FOLDER, f, today=date.fromisoformat(TODAY))
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertIn("no verdict was proposed", rep["verdict_basis"]["rule"])
            data["red_lines"][0]["met"] = True
            f.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(buyer.assemble(Path(d), FOLDER, f, today=date.fromisoformat(TODAY))["verdict"], "stop")


def codes_of(dicts):
    return [x["code"] for x in dicts]


class ContentTests(unittest.TestCase):
    def test_list_results_word_for_word_with_dates(self):
        with temp_dir() as d:
            setup(d)
            rep = assemble(d)
            texts = [i["text"] for i in rep["sections"][1]["items"]]
            # the date written into the lists themselves, so a run across UTC midnight cannot split it
            listed = json.loads((Path(d) / "lists" / "un.index.json").read_text(encoding="utf-8"))["source_date"]
            self.assertEqual(listed, json.loads((Path(d) / "lists" / "ofac.index.json").read_text(
                encoding="utf-8"))["source_date"])
            self.assertIn("no match found in UN Security Council Consolidated List dated " + listed, texts)
            self.assertIn("no match found in OFAC SDN dated " + listed, texts)
            blob = json.dumps(rep).lower()
            for word in ("clean", "safe to", "verified list", "cleared"):
                self.assertNotIn(word, blob.replace("not a check of the company", ""))

    def test_hit_is_possible_match_check_this(self):
        with temp_dir() as d:
            setup(d, hit="ofac")
            rep = assemble(d)
            blob = json.dumps(rep)
            self.assertIn("possible match, check this", blob.replace("Possible match, check this", "possible match, check this"))
            self.assertIn("U1", blob)

    def test_missing_lei_is_a_data_gap(self):
        with temp_dir() as d:
            setup(d, lei=False)
            rep = assemble(d)
            gap = [i for i in rep["sections"][1]["items"] if i["text"] == "no LEI lookup run"]
            self.assertEqual(gap[0]["tier"], "DATA GAP")
            self.assertEqual(report.check(rep), [])

    def test_report_shape(self):
        with temp_dir() as d:
            setup(d)
            rep = assemble(d)
            self.assertEqual(rep["kind"], "buyer")
            self.assertEqual([s["key"] for s in rep["sections"]], ["summary", "findings", "analysis", "recommendations", "limits"])
            self.assertEqual(rep["questions"][0]["decision"], "whether to ask for prepayment")
            self.assertEqual(rep["red_lines"][0]["condition"], "the buyer refuses to name its owners")
            self.assertIsInstance(rep["red_flags"], list)
            f = [i for i in rep["sections"][1]["items"] if i["text"].startswith("Trades under")][0]
            self.assertEqual((f["tier"], f["source"], f["date"]), ("MEDIUM", "company website", TODAY))
            self.assertEqual(rep["date"], TODAY)
            self.assertIn(NAME, rep["title"])
            self.assertNotIn("caravan", json.dumps(rep).lower())
            json.dumps(rep)

    def test_no_screen_is_an_error(self):
        with temp_dir() as d:
            with self.assertRaises(_Blocked) as cm:
                buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(TODAY))
            self.assertEqual(cm.exception.issue.code, "E_NO_SCREEN")
            self.assertIn("buyer screen", cm.exception.issue.message)

    def test_bad_findings_files(self):
        with temp_dir() as d:
            setup(d)
            f = Path(d) / "f.json"
            bad = ["{nope", "[]", '"x"', '{"verdict": "maybe"}', '{"findings": "x"}', '{"findings": [5]}',
                   '{"findings": [{"tier": "LOW"}]}', '{"questions": {"a": 1}}', '{"red_lines": [3]}',
                   '{"resolutions": [4]}', '{"red_flags": "x"}', '{"red_flags": [1]}', '{"verdict": 5}']
            for text in bad:
                f.write_text(text, encoding="utf-8")
                with self.assertRaises(_Blocked, msg=text) as cm:
                    buyer.assemble(Path(d), FOLDER, f, today=date.fromisoformat(TODAY))
                self.assertEqual(cm.exception.issue.code, "E_FINDINGS_INVALID", text)
            with self.assertRaises(_Blocked):
                buyer.assemble(Path(d), FOLDER, Path(d) / "missing.json", today=date.fromisoformat(TODAY))

    def test_damaged_buyer_files(self):
        with temp_dir() as d:
            folder = setup(d)
            (folder / "national.json").write_text("{bad", encoding="utf-8")
            with self.assertRaises(_Blocked) as cm:
                buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(TODAY))
            self.assertEqual(cm.exception.issue.code, "E_BUYER_FILE_INVALID")
            (folder / "screen.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(_Blocked):
                buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(TODAY))


class CommandTests(unittest.TestCase):
    def test_buyer_report_writes_three_files(self):
        with temp_dir() as d:
            setup(d)
            f = findings(d)
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", TODAY)
            self.assertEqual(code, 0, out)
            base = "buyer-%s-%s" % (FOLDER, TODAY)
            self.assertEqual(sorted(p.name for p in (Path(d) / "reports").iterdir()), [base + ".html", base + ".json", base + ".md"])
            saved = json.loads((Path(d) / "reports" / (base + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(saved["verdict"], "proceed")
            self.assertEqual(saved["list_status"]["un"][:8], "checked ")
            self.assertEqual(out["verdict"], "proceed")
            md = (Path(d) / "reports" / (base + ".md")).read_text(encoding="utf-8")
            self.assertIn("Not legal or tax advice", md)
            html = (Path(d) / "reports" / (base + ".html")).read_text(encoding="utf-8")
            self.assertNotIn("caravan", html.lower())
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", TODAY, "--lang", "tr")
            self.assertEqual(code, 0)
            self.assertIn("Hukuki veya vergi tavsiyesi değildir", (Path(d) / "reports" / (base + ".md")).read_text(encoding="utf-8"))

    def test_no_screen_exit_2(self):
        with temp_dir() as d:
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d)), "--today", TODAY)
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_NO_SCREEN")
            self.assertFalse((Path(d) / "reports").exists())

    def test_bad_tier_blocks_and_writes_nothing(self):
        with temp_dir() as d:
            setup(d)
            f = findings(d, findings=[{"tier": "HIGH", "text": "x", "source": "s", "date": TODAY}])
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", TODAY)
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_FINDING_TIER")
            self.assertFalse((Path(d) / "reports").exists())

    def test_question_without_decision_blocks(self):
        with temp_dir() as d:
            setup(d)
            f = findings(d, questions=[{"question": "Who owns the firm?"}, "a bare string"])
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", TODAY)
            self.assertEqual(code, 2)
            self.assertEqual(codes_of(out["errors"]).count("E_QUESTION_DECISION"), 2)
            self.assertFalse((Path(d) / "reports").exists())

    def test_bad_today_and_findings_exit_2(self):
        with temp_dir() as d:
            setup(d)
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d)), "--today", "tomorrow")
            self.assertEqual(code, 2)
            bad = Path(d) / "bad.json"
            bad.write_text("{", encoding="utf-8")
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(bad), "--today", TODAY)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_FINDINGS_INVALID"))

    def test_html_escapes_user_text(self):
        with temp_dir() as d:
            setup(d)
            evil = "<script>alert(1)</script>"
            f = findings(d, findings=[{"tier": "LOW", "text": evil, "source": evil, "date": TODAY}],
                         red_flags=[evil])
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", TODAY)
            self.assertEqual(code, 0, out)
            html = (Path(d) / "reports" / ("buyer-%s-%s.html" % (FOLDER, TODAY))).read_text(encoding="utf-8")
            self.assertNotIn("<script>", html)


def edit_json(path, fn):
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    fn(obj)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class FixRound1Tests(unittest.TestCase):
    def test_masak_old_check_blocks_proceed(self):
        with temp_dir() as d:
            folder = setup(d)
            edit_json(folder / "national.json", lambda o: latest_of(o).update(checked_on="2020-01-01"))
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["national"], "not checked: manual check older than 7 days")
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertIn("W_NATIONAL_OLD", codes_of(rep["warnings"]))
            edit_json(folder / "national.json", lambda o: latest_of(o).update(
                checked_on=(date.fromisoformat(TODAY) - timedelta(days=7)).isoformat()))
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_masak_future_check(self):
        with temp_dir() as d:
            folder = setup(d)
            edit_json(folder / "national.json", lambda o: latest_of(o).update(checked_on="2999-01-01"))
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["national"], "not checked: manual check dated in the future")
            self.assertEqual(rep["verdict"], "proceed with checks")

    def test_masak_bad_date_is_exit_2(self):
        with temp_dir() as d:
            folder = setup(d)
            for bad in ("", "not a date", "2026-13-45", " "):
                edit_json(folder / "national.json", lambda o: latest_of(o).update(checked_on=bad))
                code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d)), "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BUYER_FILE_INVALID"), bad)

    def test_screen_dated_in_the_future(self):
        with temp_dir() as d:
            folder = setup(d)
            edit_json(folder / "screen.json", lambda o: o.update(screened_at="2999-01-01T00:00:00Z",
                                                                  screened_on="2999-01-01"))
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["un"], "not checked: screen dated in the future")
            self.assertEqual(rep["verdict"], "proceed with checks")

    def test_verdict_of_wrong_type_is_exit_2(self):
        with temp_dir() as d:
            setup(d)
            for bad in ([], {}, ["proceed"], 5):
                code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d, verdict=bad)), "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_FINDINGS_INVALID"), bad)

    def test_resolution_needs_a_real_date_not_in_the_future(self):
        with temp_dir() as d:
            setup(d, hit="un")
            res = {"list": "un", "ref": "U1", "resolution": "different company", "source": "registry", "date": TODAY}
            self.assertEqual(assemble(d, resolutions=[res])["verdict"], "proceed")
            for bad in ("soon", "2999-01-01", "2026-13-01", ""):
                rep = assemble(d, resolutions=[dict(res, date=bad)])
                self.assertEqual(rep["verdict"], "proceed with checks", bad)
            rep = assemble(d, resolutions=[dict(res, list="UN", ref="u1")])  # folded comparison
            self.assertEqual(rep["verdict"], "proceed")

    def test_null_ref_is_never_resolvable(self):
        with temp_dir() as d:
            folder = setup(d, hit="un")
            edit_json(folder / "screen.json", lambda o: [h.update(ref=None) for r in o["lists"] for h in r["hits"]])
            for ref in ("None", "null", None, ""):
                res = {"list": "un", "ref": ref, "resolution": "x", "source": "y", "date": TODAY}
                rep = assemble(d, resolutions=[res])
                self.assertEqual(rep["verdict"], "proceed with checks", ref)
                self.assertTrue(rep["unresolved"])

    def test_dropped_information_is_carried(self):
        with temp_dir() as d:
            folder = setup(d, masak="possible")
            edit_json(folder / "national.json", lambda o: latest_of(o).update(note="Saw a name like it on page 3 | check"))
            edit_json(folder / "lei.json", lambda o: o.update(
                note="showing 10 of 40; narrow the name", warnings=[{"code": "W_LEI_NAMESAKES", "severity": "warning",
                                                                      "message": "two or more LEI records match the name"}]))
            edit_json(folder / "screen.json", lambda o: o.update(namesake_warning=True))
            rep = assemble(d)
            blob = json.dumps(rep["sections"], ensure_ascii=False)
            for text in ("Saw a name like it on page 3 | check", "showing 10 of 40; narrow the name",
                         "two or more LEI records match the name"):
                self.assertIn(text, blob)
            self.assertIn("different companies", json.dumps(rep["sections"][4]))
            self.assertIn("Saw a name like it", json.dumps(rep["sections"][0]))  # prominent when possible
            md = report.render_markdown(rep)
            self.assertIn("- Your note on the MASAK check: Saw a name like it on page 3 | check", md)
            self.assertIn("showing 10 of 40; narrow the name", md)



class LocalDateTests(unittest.TestCase):
    """Touch-ups A5: ``buyer screen`` records the local calendar day (``screened_on``) beside the UTC time, and
    ``buyer report`` and the feasibility buyer gate compare local days. The clock is patched to 23:30 on 2026-12-11
    on a machine at UTC-5 (04:30 UTC on 2026-12-12); the machine's own time zone plays no part."""

    UTC_NOW = datetime(2026, 12, 12, 4, 30, 0, tzinfo=timezone.utc)
    LOCAL_NOW = datetime(2026, 12, 11, 23, 30, 0)  # naive, as datetime.now() gives it
    DAY = "2026-12-11"

    def clock(self):
        utc_now, local_now = self.UTC_NOW, self.LOCAL_NOW

        class _Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return utc_now.astimezone(tz) if tz is not None else local_now

        return mock.patch.object(cmd_buyer, "datetime", _Clock)

    def indexes(self, d):
        for kind in ("un", "ofac", "eu", "uk"):
            write_index(d, kind, [("X1", ["Zeytin Makina"], [])], source_date="2026-12-10")
            path = Path(d) / "lists" / (kind + ".index.json")
            obj = json.loads(path.read_text(encoding="utf-8"))
            obj["retrieved_at"] = "2026-12-12T03:00:00Z"  # 90 minutes before the screen, on the UTC clock
            path.write_text(json.dumps(obj), encoding="utf-8")

    def test_late_evening_screen_is_not_dated_in_the_future(self):
        with temp_dir() as d:
            self.indexes(d)
            with self.clock():
                code, scr = run_cli("--data", str(d), "buyer", "screen", NAME, "--country", "UZ")
            self.assertEqual(code, 0, scr)
            self.assertEqual((scr["screened_at"], scr["screened_on"]), ("2026-12-12T04:30:00Z", self.DAY))
            code, res = run_cli("--data", str(d), "buyer", "masak", NAME, "--checked-on", self.DAY, "--result", "none",
                                "--today", self.DAY)
            self.assertEqual(code, 0, res)
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d)), "--today", self.DAY)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["list_status"]["un"], "checked 2026-12-10")
            self.assertEqual(out["verdict"], "proceed")
            rep = json.loads(Path(out["files"][2]).read_text(encoding="utf-8"))
            self.assertEqual(rep["buyer"]["screened_on"], self.DAY)
            g = feasibility._buyer_gate(rep, date.fromisoformat(self.DAY), "UZ")
            self.assertEqual(g["status"], "pass", g["reason"])

    def test_old_screen_file_falls_back_to_the_utc_date(self):
        with temp_dir() as d:
            folder = setup(d)
            edit_json(folder / "screen.json", lambda o: (o.pop("screened_on"), o.update(screened_at=TODAY + "T09:00:00Z")))
            self.assertEqual(assemble(d)["buyer"]["screened_on"], TODAY)
            edit_json(folder / "screen.json", lambda o: o.update(screened_at="2999-01-01T00:00:00Z"))
            self.assertEqual(assemble(d)["list_status"]["un"], "not checked: screen dated in the future")

    def test_unreadable_screened_on_is_refused(self):
        with temp_dir() as d:
            folder = setup(d)
            for bad in ("", "soon", "2026-13-45", 5, None):
                edit_json(folder / "screen.json", lambda o: o.update(screened_on=bad))
                with self.assertRaises(_Blocked) as cm:
                    assemble(d)
                self.assertEqual(cm.exception.issue.code, "E_BUYER_FILE_INVALID", bad)

    def test_buyer_screen_takes_no_today(self):
        """The 24-hour age of a list index is measured on the real clock; no --today can move it."""
        with temp_dir() as d:
            code, out = run_cli("--data", str(d), "buyer", "screen", NAME, "--country", "UZ", "--today", "2030-01-01")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_USAGE"))


class MasakLockTests(unittest.TestCase):
    """Touch-ups A6: buyer masak (the alias of buyer national) reads, adds to and writes national.json while holding national.json.lock."""

    def masak(self, d, day, result="none"):
        return run_cli("--data", str(d), "buyer", "masak", NAME, "--checked-on", day, "--result", result,
                       "--today", TODAY)

    def test_read_and_write_happen_under_the_lock(self):
        seen = []
        real_read, real_write = cmd_buyer._earlier_checks, io_utf8.atomic_write_json

        def read(path):
            seen.append(("read", Path(str(path) + ".lock").exists()))
            return real_read(path)

        def write(path, obj):
            if Path(path).name == "national.json":
                seen.append(("write", Path(str(path) + ".lock").exists()))
            return real_write(path, obj)

        with temp_dir() as d, mock.patch.object(cmd_buyer, "_earlier_checks", read), \
                mock.patch.object(io_utf8, "atomic_write_json", write):
            yesterday = (date.fromisoformat(TODAY) - timedelta(days=1)).isoformat()
            self.assertEqual(self.masak(d, yesterday)[0], 0)
            code, out = self.masak(d, TODAY, "possible")
            self.assertEqual(code, 0, out)
            self.assertEqual([c["checked_on"] for c in out["checks"]], [yesterday, TODAY])  # each keeps the other's
            self.assertFalse((Path(d) / "buyers" / FOLDER / "national.json.lock").exists())
        self.assertEqual(seen, [("read", True), ("write", True)] * 2)

    def test_a_held_lock_is_exit_2_named_and_writes_nothing(self):
        with temp_dir() as d:
            folder = Path(d) / "buyers" / FOLDER
            folder.mkdir(parents=True)
            (folder / "national.json.lock").write_text("1 0\n", encoding="utf-8")
            with mock.patch.object(cmd_buyer, "LOCK_TIMEOUT", 0.2):
                code, out = self.masak(d, TODAY)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_DATA_BUSY"))
            self.assertIn('"%s"' % (folder / "national.json"), out["errors"][0]["message"])
            self.assertFalse((folder / "national.json").exists())


def seller(d, country):
    """The seller's profile as far as the buyer report reads it: its country."""
    (Path(d) / "company.json").write_text(json.dumps({"country": country}), encoding="utf-8")


def national(d, list_name, result="none", when=TODAY):
    code, res = run_cli("--data", str(d), "buyer", "national", NAME, "--list", list_name, "--checked-on", when,
                        "--result", result, "--today", TODAY)
    assert code == 0, res
    return res


def masak_check(d, result="none", when=TODAY):
    code, res = run_cli("--data", str(d), "buyer", "masak", NAME, "--checked-on", when, "--result", result,
                        "--today", TODAY)
    assert code == 0, res
    return res


class NationalListTests(unittest.TestCase):
    """Final wave I2: the national-list step for a seller outside Türkiye; MASAK stays the step for a Turkish one."""

    def test_us_seller_with_a_recorded_list_can_proceed(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed", rep["verdict_basis"])
            self.assertEqual(report.check(rep), [])
            self.assertEqual(set(rep["list_status"]), {"un", "ofac", "eu", "uk", "national"})
            self.assertEqual(rep["national_list"], "BIS Entity List")
            self.assertIn("BIS Entity List", report.render_markdown(rep))
            gate = feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")
            self.assertEqual(gate["status"], "pass", gate["reason"])

    def test_us_seller_without_a_record_is_capped(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual(rep["list_status"]["national"], "not checked: no national-list check recorded")
            self.assertNotEqual(feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")["status"], "pass")

    def test_tr_seller_with_another_list_is_still_capped(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "TR")
            national(d, "BIS Entity List")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual(rep["list_status"]["national"], "not checked: no manual check recorded")

    def test_no_profile_any_named_list_satisfies_the_step(self):
        """No profile country is generic origin mode: the user names the list, and any named list satisfies the step."""
        with temp_dir() as d:
            setup(d, masak=None, country=None)
            self.assertEqual(assemble(d)["verdict"], "proceed with checks")
            national(d, "BIS Entity List")
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_national_with_masak_is_the_masak_step(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "TR")
            res = national(d, "MASAK")
            self.assertTrue(res["saved"].endswith("national.json"))
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_old_masak_history_still_reads(self):
        with temp_dir() as d:
            folder = setup(d, masak=None)
            # the oldest form: one check, written before the checks were a list, in the file an earlier Caravan used
            (folder / "masak.json").write_text(json.dumps({"name": NAME, "checked_on": TODAY, "result": "none",
                                                           "note": "", "recorded_at": TODAY + "T09:00:00Z"}),
                                               encoding="utf-8")
            self.assertEqual(assemble(d)["verdict"], "proceed")
            national(d, "MASAK")  # a new check goes to national.json; the old file is read, never rewritten
            checks = json.loads((folder / "national.json").read_text(encoding="utf-8"))["checks"]
            self.assertEqual([c["list"] for c in checks], ["masak"])
            self.assertNotIn("checks", json.loads((folder / "masak.json").read_text(encoding="utf-8")))
            seller(d, "IN")  # a recorded MASAK check is a named national list for any seller
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_the_hand_check_row_says_the_check_date_in_turkish(self):
        """Task A N-3/N-4: the MASAK and national rows give the user's check date, not a list date."""
        with temp_dir() as d:
            setup(d)
            rep = buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(TODAY), lang="tr")
            md = report.render_markdown(rep)
            self.assertIn("kontrol tarihi " + TODAY, md)
            self.assertNotIn("liste tarihi " + TODAY + " |", md.split("MASAK ve Resm\u00ee Gazete listeleri", 1)[1].splitlines()[0] + " |")

    def test_a_possible_match_is_not_cleared_by_another_list(self):
        """Fix wave 2, N-I1: every list's latest check counts; a clean check of another list clears nothing."""
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible")
            national(d, "Other List", result="none")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual([u["list"] for u in rep["unresolved"]], ["national"])
            self.assertIn("BIS Entity List", rep["unresolved"][0]["text"])
            self.assertIn("BIS Entity List", rep["national_list"])
            self.assertNotEqual(feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")["status"], "pass")

    def test_a_clean_masak_check_does_not_clear_a_national_match(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible")
            national(d, "MASAK", result="none")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")
            self.assertEqual(len(rep["unresolved"]), 1)

    def test_a_recheck_of_the_same_list_supersedes_it(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible", when=day(1))
            national(d, "bis entity list", result="none")  # a later check date: on the same day the match counts
            self.assertEqual(assemble(d)["verdict"], "proceed")

    def test_a_turkish_seller_written_as_a_name_takes_masak(self):
        """Fix wave 2, N-I2: the profile country is read as a country; TR in any spelling means MASAK."""
        for country in ("Türkiye", "Turkey", "Turkiye", "TUR", "tr", "TÜRKİYE"):
            with self.subTest(country), temp_dir() as d:
                setup(d, masak=None)
                seller(d, country)
                national(d, "BIS Entity List")
                rep = assemble(d)
                self.assertEqual(rep["verdict"], "proceed with checks")
                self.assertIn("national", rep["list_status"])
                self.assertNotIn("W_SELLER_COUNTRY_UNREAD", [w["code"] for w in rep["warnings"]])

    def test_a_seller_country_that_cannot_be_read_is_said_and_the_user_names_the_list(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "Narnia")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks")  # no list recorded yet
            national(d, "BIS Entity List")  # generic origin mode: the list the user names satisfies the step
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed")
            self.assertIn("national", rep["list_status"])
            self.assertIn("W_SELLER_COUNTRY_UNREAD", [w["code"] for w in rep["warnings"]])
            self.assertIn("Narnia", report.render_markdown(rep))
            self.assertIn("cannot tell which national list applies", report.render_markdown(rep))

    def test_the_national_key_is_said_in_turkish(self):
        """Fix wave 2, m5: no raw key "national" in a Turkish buyer report."""
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible")
            rep = buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(TODAY), lang="tr")
            md = report.render_markdown(rep)
            self.assertNotIn("national", md.replace("national_list", ""))

    def test_a_national_match_counts_on_the_masak_path(self):
        """Fix wave 3, F2-I1: a possible match recorded on one list is not dropped by a clean check of another: for a
        seller whose pack names the list (TR), and for one whose country cannot be read ("U.S.": generic mode)."""
        for country in ("TR", "U.S."):
            with self.subTest(country), temp_dir() as d:
                setup(d, masak=None)
                seller(d, country)
                national(d, "BIS Entity List", result="possible")
                masak_check(d, "none")
                rep = assemble(d)
                self.assertEqual(rep["verdict"], "proceed with checks", rep["verdict_basis"])
                self.assertEqual([u["list"] for u in rep["unresolved"]], ["national"])
                self.assertIn("BIS Entity List", rep["unresolved"][0]["text"])
                self.assertEqual(rep["list_status"]["national"], "checked " + TODAY)
                self.assertIn("BIS Entity List", report.render_markdown(rep))
                self.assertNotEqual(feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")["status"], "pass")

    def test_a_clean_masak_check_alone_still_proceeds_for_a_turkish_seller(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "TR")
            masak_check(d, "none")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed", rep["verdict_basis"])
            gate = feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")
            self.assertEqual(gate["status"], "pass", gate["reason"])

    def test_a_national_match_on_the_masak_path_clears_on_a_recheck(self):
        for country in ("TR", "U.S."):
            with self.subTest(country), temp_dir() as d:
                setup(d, masak=None)
                seller(d, country)
                national(d, "BIS Entity List", result="possible", when=day(1))
                masak_check(d, "none")
                national(d, "BIS Entity List", result="none")
                rep = assemble(d)
                self.assertEqual(rep["verdict"], "proceed", rep["verdict_basis"])
                self.assertEqual(rep["unresolved"], [])

    def test_a_check_of_another_list_does_not_satisfy_the_step_when_the_pack_names_one(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "TR")
            national(d, "BIS Entity List", result="possible")
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["national"], "not checked: no manual check recorded")
            self.assertEqual([u["list"] for u in rep["unresolved"]], ["national"])

    def test_the_record_time_hint_folds_the_list_name(self):
        """Fix wave 3, f2-m1: a re-check written in another spelling still hears about the earlier match."""
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible")
            res = national(d, "bis  entity LIST", result="none")
            self.assertIn("W_NATIONAL_EARLIER_POSSIBLE", [w["code"] for w in res["warnings"]])

    def test_a_profile_country_that_is_not_text_is_said(self):
        """Fix wave 3, f2-m5: a number or a list as the country is not passed over in silence."""
        with temp_dir() as d:
            setup(d)
            seller(d, 90)
            rep = assemble(d)
            self.assertIn("national", rep["list_status"])
            self.assertIn("W_SELLER_COUNTRY_UNREAD", [w["code"] for w in rep["warnings"]])

    def test_findings_path_is_quoted(self):
        """Task A N-1: the findings file's path is quoted in the error."""
        with temp_dir() as d:
            setup(d)
            bad = Path(d) / "my findings.json"
            bad.write_text("not json", encoding="utf-8")
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(bad), "--today", TODAY)
            self.assertEqual(code, 2)
            self.assertIn('"%s"' % bad, out["errors"][0]["message"])


def day(n):
    return (date.fromisoformat(TODAY) - timedelta(days=n)).isoformat()


class CountingCheckTests(unittest.TestCase):
    """Fix wave 4, f2-m2: per list, the record with the latest check date counts, not the last one written; on a
    tie a possible match counts. MASAK (a Turkish seller) and a national list (a US seller) alike."""

    PATHS = (("TR", lambda d, result, when: masak_check(d, result, when)),
             ("US", lambda d, result, when: national(d, "BIS Entity List", result, when)))

    def outcome(self, country, records):
        rec = dict(self.PATHS)[country]
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, country)
            last = None
            for result, when in records:
                last = rec(d, result, when)
            rep = assemble(d)
            gate = feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")["status"]
            return rep, gate, last

    def assert_possible(self, records):
        for country, _ in self.PATHS:
            with self.subTest(country):
                rep, gate, _ = self.outcome(country, records)
                self.assertEqual(rep["verdict"], "proceed with checks", rep["verdict_basis"])
                self.assertEqual(len(rep["unresolved"]), 1)
                self.assertNotEqual(gate, "pass")

    def test_a_back_dated_clean_record_does_not_clear_a_newer_match(self):
        self.assert_possible([("possible", day(1)), ("none", day(10))])

    def test_a_newer_match_counts_over_an_older_clean_record(self):
        self.assert_possible([("none", day(10)), ("possible", day(1))])

    def test_on_the_same_day_a_possible_match_counts(self):
        self.assert_possible([("possible", day(1)), ("none", day(1))])
        self.assert_possible([("none", day(1)), ("possible", day(1))])

    def test_a_newer_clean_record_clears_an_older_match(self):
        for country, _ in self.PATHS:
            with self.subTest(country):
                rep, gate, _ = self.outcome(country, [("possible", day(10)), ("none", day(1))])
                self.assertEqual(rep["verdict"], "proceed", rep["verdict_basis"])
                self.assertEqual(rep["unresolved"], [])
                self.assertEqual(gate, "pass")

    def test_the_check_date_is_the_counting_record(self):
        rep, _, _ = self.outcome("TR", [("none", day(1)), ("none", day(10))])
        self.assertEqual(rep["list_status"]["national"], "checked " + day(1))

    def test_the_record_time_hint_says_a_back_dated_clean_record_does_not_clear(self):
        for country, _ in self.PATHS:
            with self.subTest(country):
                _, _, res = self.outcome(country, [("possible", day(1)), ("none", day(10))])
                said = [w for w in res["warnings"] if w["code"].endswith("_EARLIER_POSSIBLE")]
                self.assertEqual(len(said), 1, res["warnings"])
                self.assertIn("still", said[0]["message"])
                self.assertEqual(res["latest"]["result"], "possible")

    def test_the_record_time_hint_says_a_back_dated_match_does_not_count(self):
        for country, _ in self.PATHS:
            with self.subTest(country):
                _, _, res = self.outcome(country, [("none", day(1)), ("possible", day(10))])
                self.assertTrue([w for w in res["warnings"] if w["code"].endswith("_NOT_LATEST")], res["warnings"])
                self.assertEqual(res["latest"]["result"], "none")

    def test_an_unreadable_profile_is_said(self):
        """Fix wave 4, f2-m5: a company.json that cannot be read is said, and the user names the list."""
        for text in ("not json", "[1, 2]"):
            with self.subTest(text), temp_dir() as d:
                setup(d)
                (Path(d) / "company.json").write_text(text, encoding="utf-8")
                rep = assemble(d)
                self.assertIn("national", rep["list_status"])
                self.assertEqual(rep["verdict"], "proceed")
                self.assertIn("W_SELLER_COUNTRY_UNREAD", [w["code"] for w in rep["warnings"]])
                self.assertIn("company.json", report.render_markdown(rep))


def later(n):
    return (date.fromisoformat(TODAY) + timedelta(days=n)).isoformat()


class DateSanityTests(unittest.TestCase):
    """Fix wave 5: every check that counts toward a possible match is date-checked, on either path."""

    def test_a_future_clean_record_never_clears_a_match(self):
        """I-1, the reviewer's probe: BIS possible today, BIS none dated +30 days, then MASAK none."""
        for country in ("TR", "U.S.", None):
            with self.subTest(country), temp_dir() as d:
                setup(d, masak=None)
                if country:
                    seller(d, country)
                national(d, "BIS Entity List", result="possible")
                code, res = run_cli("--data", str(d), "buyer", "national", NAME, "--list", "BIS Entity List",
                                    "--checked-on", later(30), "--result", "none", "--today", later(30))
                self.assertEqual(code, 0, res)
                masak_check(d, "none")
                rep = assemble(d)
                self.assertEqual(rep["verdict"], "proceed with checks", rep["verdict_basis"])
                self.assertEqual(rep["list_status"]["national"], "not checked: manual check dated in the future")
                self.assertEqual([u["list"] for u in rep["unresolved"]], ["national"])
                self.assertNotEqual(feasibility._buyer_gate(rep, date.fromisoformat(TODAY), "UZ")["status"], "pass")

    def test_a_future_record_on_the_national_path_is_capped_too(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible")
            run_cli("--data", str(d), "buyer", "national", NAME, "--list", "BIS Entity List", "--checked-on",
                    later(30), "--result", "none", "--today", later(30))
            national(d, "Other List")
            rep = assemble(d)
            self.assertEqual(rep["list_status"]["national"], "not checked: manual check dated in the future")
            self.assertEqual(len(rep["unresolved"]), 1)

    def test_an_old_national_record_on_the_masak_path_is_stale(self):
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "TR")
            national(d, "BIS Entity List", result="none", when=day(10))
            masak_check(d, "none")
            rep = assemble(d)
            self.assertEqual(rep["verdict"], "proceed with checks", rep["verdict_basis"])
            self.assertEqual(rep["list_status"]["national"], "not checked: manual check older than 7 days")
            self.assertIn("W_NATIONAL_OLD", [w["code"] for w in rep["warnings"]])

    def test_a_check_date_must_be_plain_year_month_day(self):
        """m-1: an ISO week date (read by Python 3.11+) is refused when read and when recording again."""
        for file_, rec in (("national.json", lambda d: masak_check(d, "none")),
                           ("national.json", lambda d: national(d, "BIS Entity List"))):
            with self.subTest(file_), temp_dir() as d:
                folder = setup(d, masak=None)
                rec(d)
                edit_json(folder / file_, lambda o: [c.update(checked_on="2026-W50-1") for c in o["checks"]])
                code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(findings(d)), "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BUYER_FILE_INVALID"))
                verb = ["masak"] if file_ == "national.json" else ["national", "--list", "BIS Entity List"]
                code, out = run_cli("--data", str(d), "buyer", verb[0], NAME, *verb[1:], "--checked-on", TODAY,
                                    "--result", "none", "--today", TODAY)
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))

    def test_the_not_latest_hint_names_a_counting_match_as_a_match(self):
        """m-2: possible on day -1, then possible on day -5: the day -1 match counts, and the hint says so."""
        with temp_dir() as d:
            setup(d, masak=None)
            seller(d, "US")
            national(d, "BIS Entity List", result="possible", when=day(1))
            res = national(d, "BIS Entity List", result="possible", when=day(5))
            said = [w["message"] for w in res["warnings"] if w["code"].endswith("_NOT_LATEST")]
            self.assertEqual(len(said), 1, res["warnings"])
            self.assertNotIn("no match", said[0])
            self.assertIn("possible match", said[0])


if __name__ == "__main__":
    unittest.main()
