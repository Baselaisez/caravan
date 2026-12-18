import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import codes, temp_dir
from tests.test_cmd_market import import_all, screen as market_screen

from caravan import cli, cmd_market, io_utf8, report

TEXTS = Path(report.__file__).parent / "data" / "report_texts.json"
SECTIONS = ["summary", "findings", "analysis", "recommendations", "limits"]


def mini(kind="buyer", lang="en", **over):
    rep = {"kind": kind, "lang": lang, "title": "Check: Vymyshlennaya Kompaniya", "date": "2026-12-11",
           "verdict": "proceed with checks",
           "sections": [{"key": k, "items": []} for k in SECTIONS]}
    rep["sections"][0]["items"].append({"text": "Hello"})
    rep.update(over)
    return rep


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def golden_report(lang="en"):
    # The import stamps retrieved_at from the real clock; pin it to the screen day so the golden holds on any day.
    with temp_dir() as tmp, mock.patch.object(cmd_market, "_now", return_value="2026-12-11T12:00:00Z"):
        import_all(tmp)
        code, out = market_screen(tmp, "--price-usd-per-kg", "5.2")
        assert code == 0, out
    return report.market_report(out, lang), out


class CheckTests(unittest.TestCase):
    def test_skeleton_enforced(self):
        rep = mini()
        self.assertEqual(report.check(rep), [])
        for bad in (rep["sections"][:-1], list(reversed(rep["sections"])),
                    rep["sections"] + [{"key": "extra", "items": []}], "nope", None):
            r = mini()
            r["sections"] = bad
            self.assertIn("E_REPORT_SKELETON", codes(report.check(r)))
        self.assertIn("E_REPORT_SKELETON", codes(report.check("not a dict")))
        self.assertIn("E_REPORT_SKELETON", codes(report.check(mini(lang="de"))))

    def test_unsourced_figure_is_an_error(self):
        rep = mini(kind="market", verdict="strong")
        rep["sections"][0]["items"].append({"text": "x", "figures": [{"label": "Size", "value": "60000000", "unit": "USD"}]})
        self.assertIn("E_REPORT_UNSOURCED", codes(report.check(rep)))
        rep["sections"][0]["items"][1]["figures"][0].update(source="UN Comtrade")  # no retrieved date
        self.assertIn("E_REPORT_UNSOURCED", codes(report.check(rep)))
        rep["sections"][0]["items"][1]["figures"][0].update(retrieved="2026-12-11")
        self.assertEqual(report.check(rep), [])
        rep["sections"][0]["items"][1]["figures"] = [{"label": "Size", "value": "1", "unit": "USD", "to_confirm": True}]
        self.assertEqual(report.check(rep), [])

    def test_float_figure_is_an_error(self):
        rep = mini(kind="market", verdict="strong")
        rep["sections"][0]["items"].append({"text": "x", "figures": [
            {"label": "Size", "value": 1.5, "unit": "USD", "source": "UN Comtrade", "retrieved": "2026-12-11"}]})
        self.assertIn("E_REPORT_FIGURE", codes(report.check(rep)))

    def test_finding_tier_checked(self):
        rep = mini()
        rep["sections"][1]["items"].append({"tier": "HIGH", "text": "t", "source": "s", "date": "2026-12-11"})
        self.assertIn("E_FINDING_TIER", codes(report.check(rep)))
        for tier in ("VERIFIED", "MEDIUM", "LOW", "DATA GAP"):
            rep["sections"][1]["items"][0]["tier"] = tier
            self.assertEqual(report.check(rep), [], tier)
        del rep["sections"][1]["items"][0]["tier"]
        self.assertIn("E_FINDING_TIER", codes(report.check(rep)))

    def test_question_needs_decision(self):
        rep = mini(questions=[{"question": "Who owns the firm?"}])
        self.assertIn("E_QUESTION_DECISION", codes(report.check(rep)))
        rep["questions"][0]["decision"] = "  "
        self.assertIn("E_QUESTION_DECISION", codes(report.check(rep)))
        rep["questions"][0]["decision"] = "whether to ask for a prepayment"
        self.assertEqual(report.check(rep), [])

    def test_buyer_proceed_needs_a_clean_gate(self):
        rep = mini(verdict="proceed", list_status={"un": "not checked: list not fetched"})
        self.assertIn("E_VERDICT_CAP", codes(report.check(rep)))
        rep = mini(verdict="proceed", list_status={k: "checked 2026-12-10" for k in ("un", "ofac", "eu", "uk", "national")}, unresolved=[{"list": "un", "ref": "U1"}])
        self.assertIn("E_VERDICT_CAP", codes(report.check(rep)))
        rep = mini(verdict="proceed", list_status={k: "checked 2026-12-10" for k in ("un", "ofac", "eu", "uk", "national")}, unresolved=[])
        self.assertEqual(report.check(rep), [])
        # a report written before Plan 4B says masak where it now says national; it stays valid
        rep = mini(verdict="proceed", list_status={k: "checked 2026-12-10" for k in ("un", "ofac", "eu", "uk", "masak")}, unresolved=[])
        self.assertEqual(report.check(rep), [])
        self.assertIn("E_REPORT_SKELETON", codes(report.check(mini(verdict="maybe"))))

    def test_check_never_crashes_on_odd_types(self):
        for rep in ({}, {"sections": [1, 2, 3, 4, 5]}, mini(questions="x"), mini(questions=[1]),
                    mini(red_lines="x"), mini(list_status=[1]), mini(unresolved="x")):
            report.check(rep)
        rep = mini()
        rep["sections"][0]["items"] = ["text", 5, None]
        self.assertIn("E_REPORT_SKELETON", codes(report.check(rep)))
        rep = mini()
        rep["sections"][0]["items"] = [{"text": "x", "figures": "bad"}]
        self.assertIn("E_REPORT_SKELETON", codes(report.check(rep)))


class RenderTests(unittest.TestCase):
    def fig_report(self, lang="en"):
        rep = mini(kind="market", lang=lang, verdict="strong")
        rep["sections"][0]["items"].append({"text": "x", "figures": [
            {"label": "Size", "value": "60000000", "unit": "USD", "source": "UN Comtrade", "retrieved": "2026-12-11"},
            {"label": "Guess", "value": "5", "unit": "%", "to_confirm": True}]})
        return rep

    def test_to_confirm_rendered(self):
        for fn in (report.render_markdown, report.render_html):
            self.assertIn("[TEYİT]", fn(self.fig_report("tr")))
            self.assertIn("[TO CONFIRM]", fn(self.fig_report("en")))
            self.assertNotIn("[TEYİT]", fn(self.fig_report("en")))

    def test_source_line_on_each_figure(self):
        md = report.render_markdown(self.fig_report())
        self.assertIn("Source: UN Comtrade, retrieved 2026-12-11", md)
        self.assertIn("Kaynak: UN Comtrade, alındığı tarih 2026-12-11", report.render_markdown(self.fig_report("tr")))

    def test_disclaimer_present(self):
        for lang, text in (("en", "Not legal or tax advice"), ("tr", "Hukuki veya vergi tavsiyesi değildir")):
            for kind in ("buyer", "feasibility"):
                rep = mini(kind=kind, lang=lang, verdict="stop")
                self.assertIn(text, report.render_markdown(rep))
                self.assertIn(text, report.render_html(rep))
        mk = mini(kind="market", verdict="weak")
        self.assertIn("Trend figures, not a forecast of your sales", report.render_markdown(mk))
        self.assertNotIn("Not legal or tax advice", report.render_markdown(mk))
        self.assertIn("Trend figures, not a forecast of your sales", report.render_html(mk))
        self.assertTrue(report.render_markdown(mini(kind="buyer", verdict="stop")).rstrip().endswith("Not legal or tax advice."))

    def test_html_has_no_brand(self):
        html = report.render_html(mini(title="Check", sources=[{"name": "A list", "retrieved": "2026-12-11"}]))
        self.assertNotIn("caravan", html.lower())
        self.assertNotIn("caravan", report.render_markdown(mini()).lower())
        rep, _ = golden_report()
        self.assertNotIn("caravan", report.render_html(rep).lower())

    def test_html_is_a4_self_contained(self):
        html = report.render_html(mini())
        self.assertIn("@page", html)
        self.assertIn("A4 portrait", html)
        low = html.lower()
        for bad in ("<script", "<link", "<img", "@import", "url(", "src="):
            self.assertNotIn(bad, low)
        self.assertNotIn("http", low)

    def test_html_escapes_everything(self):
        evil = '<script>alert(1)</script> & "q"'
        rep = mini(title=evil)
        rep["sections"][0]["items"].append({"text": evil, "figures": [
            {"label": evil, "value": evil, "unit": evil, "source": evil, "retrieved": evil}]})
        rep["sections"][1]["items"].append({"tier": "LOW", "text": evil, "source": evil, "date": evil})
        rep["questions"] = [{"question": evil, "decision": evil}]
        rep["red_flags"] = [evil]
        rep["red_lines"] = [{"condition": evil, "why": evil}]
        rep["sources"] = [{"name": evil, "retrieved": evil}]
        html = report.render_html(rep)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_only_http_sources_are_links(self):
        rep = mini(sources=[{"name": "ok", "url": "https://example.org/a?b=1&c=2", "retrieved": "2026-12-11"},
                            {"name": "js", "url": "javascript:alert(1)", "retrieved": "2026-12-11"},
                            {"name": "file", "url": "file:///etc/passwd", "retrieved": "2026-12-11"},
                            {"name": "quote", "url": 'https://x.org/"onmouseover="a', "retrieved": "2026-12-11"}])
        html = report.render_html(rep)
        self.assertIn('<a href="https://example.org/a?b=1&amp;c=2">', html)
        self.assertNotIn("javascript:alert(1)\"", html)
        self.assertNotIn('href="javascript', html)
        self.assertNotIn('href="file', html)
        self.assertEqual(html.count("<a href="), 1)
        self.assertIn("javascript:alert(1)", html)  # shown as text

    def test_markdown_table_cells_are_escaped(self):
        rep = mini(red_lines=[{"condition": "a | b\nc", "why": "x|y"}], questions=[{"question": "q|1", "decision": "d\nd"}])
        md = report.render_markdown(rep)
        self.assertIn("a \\| b c", md)
        self.assertIn("x\\|y", md)
        for line in md.splitlines():
            if line.startswith("|") and "a \\| b c" in line:
                self.assertEqual(line.replace("\\|", "").count("|"), 3)

    def test_sources_listed_at_the_end(self):
        md = report.render_markdown(self.fig_report())
        self.assertIn("## Sources", md)
        self.assertIn("UN Comtrade", md.split("## Sources")[1])
        html = report.render_html(self.fig_report())
        self.assertIn("UN Comtrade", html.split("Sources")[-1])


class TextsTests(unittest.TestCase):
    def test_every_key_in_both_languages(self):
        d = json.loads(TEXTS.read_text(encoding="utf-8"))
        self.assertEqual(set(d), {"en", "tr"})
        self.assertEqual(set(d["en"]), set(d["tr"]))
        for lang in d:
            for k, v in d[lang].items():
                self.assertTrue(isinstance(v, str) and v.strip(), (lang, k))
        import re
        for k in d["en"]:  # the same placeholders in both languages
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", d["en"][k])), sorted(re.findall(r"\{(\w+)\}", d["tr"][k])), k)

    def test_turkish_letters(self):
        tr = " ".join(json.loads(TEXTS.read_text(encoding="utf-8"))["tr"].values())
        for ch in "İışğçöü":
            self.assertIn(ch, tr)


class MarketReportTests(unittest.TestCase):
    def test_market_report_golden(self):
        rep, screen = golden_report()
        self.assertEqual(report.check(rep), [])
        self.assertEqual(rep["kind"], "market")
        self.assertEqual(rep["verdict"], "conditional")
        self.assertEqual([s["key"] for s in rep["sections"]], SECTIONS)
        summary = " ".join(i["text"] for i in rep["sections"][0]["items"])
        self.assertIn("69", summary)
        self.assertIn("conditional", summary)
        self.assertLess(summary.index("69"), summary.index("conditional"))
        figs = [f for s in rep["sections"] for i in s["items"] for f in i.get("figures", [])]
        hhi = [f for f in figs if "HHI" in f["label"]]
        self.assertEqual(len(hhi), 1)
        self.assertEqual(hhi[0]["value"], 3500)
        self.assertTrue(any("band high" in i["text"] for i in rep["sections"][2]["items"]))
        for f in figs:
            self.assertIn(type(f["value"]), (str, int))
            self.assertEqual(f["source"], "UN Comtrade")
            self.assertEqual(f["retrieved"], "2026-12-11")
        md = report.render_markdown(rep)
        self.assertIn("Source: UN Comtrade, retrieved 2026-12-11", md)
        self.assertIn("trend only", md.lower())
        self.assertIn("R²", md)
        self.assertIn("8.05", md)  # implied growth
        self.assertIn("0.934", md)
        self.assertIn("7.69", md)  # mirror gap
        self.assertIn("Not flagged", md)
        self.assertIn("0.25", md)  # factor weight
        self.assertIn("log10(latest import value in USD) / 9 * 100", md)
        self.assertIn("strong from 70", md)
        self.assertTrue(md.rstrip().endswith("Trend figures, not a forecast of your sales."))
        self.assertLess(md.index("69"), md.index("## Findings"))

    def test_market_report_turkish(self):
        rep, _ = golden_report("tr")
        self.assertEqual(report.check(rep), [])
        md = report.render_markdown(rep)
        self.assertIn("koşullu", md)
        self.assertIn("Kaynak: UN Comtrade, alındığı tarih 2026-12-11", md)
        self.assertIn("Eğilim rakamlarıdır", md)

    def test_gaps_under_limits(self):
        with temp_dir() as tmp:
            import_all(tmp)
            code, screen = market_screen(tmp)
        screen = copy.deepcopy(screen)
        screen["gaps"] = ["no usable import value for 2024"]
        screen["forecast"] = None
        screen["mirror"] = {"gap_percent": None, "flag": False}
        rep = report.market_report(screen, "en")
        self.assertEqual(report.check(rep), [])
        limits = " ".join(i["text"] for i in rep["sections"][4]["items"])
        self.assertIn("no usable import value for 2024", limits)
        md = report.render_markdown(rep)
        self.assertIn("No trend", md)
        self.assertIn("Mirror check not done", md)

    def test_market_report_bad_input_raises_value_error(self):
        for bad in ({}, {"reporter": "UZ"}, "x", None, {"reporter": "UZ", "origin": "TR", "hs": "6302", "score": []}):
            with self.assertRaises(ValueError):
                report.market_report(bad, "en")


class CommandTests(unittest.TestCase):
    def test_report_market_command_writes_three_files(self):
        with temp_dir() as tmp:
            import_all(tmp)
            code, screen = market_screen(tmp)
            code, out = run_cli("--data", str(tmp), "report", "market", screen["report_file"], "--today", "2026-12-11")
            self.assertEqual(code, 0, out)
            folder = tmp / "reports"
            names = sorted(p.name for p in folder.iterdir())
            self.assertEqual(names, ["market-UZ-6302-2026-12-11-report.html", "market-UZ-6302-2026-12-11-report.json",
                                     "market-UZ-6302-2026-12-11-report.md", "market-UZ-6302-2026-12-11.json"])
            saved = json.loads((folder / "market-UZ-6302-2026-12-11-report.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["verdict"], "conditional")
            self.assertEqual(json.loads((folder / "market-UZ-6302-2026-12-11.json").read_text(encoding="utf-8")), screen)
            code, out = run_cli("--data", str(tmp), "report", "market", screen["report_file"], "--lang", "tr",
                                "--today", "2026-12-11")
            self.assertEqual(code, 0)
            self.assertIn("koşullu", (folder / "market-UZ-6302-2026-12-11-report.md").read_text(encoding="utf-8"))

    def test_report_market_bad_input_writes_nothing(self):
        with temp_dir() as tmp:
            bad = tmp / "screen.json"
            for text in ("{not json", "[]", '{"reporter": "UZ"}', '{"reporter": "../x", "origin": "TR", "hs": "6302"}'):
                bad.write_text(text, encoding="utf-8")
                code, out = run_cli("--data", str(tmp), "report", "market", str(bad))
                self.assertEqual(code, 2, text)
                self.assertTrue(out["errors"])
            code, out = run_cli("--data", str(tmp), "report", "market", str(tmp / "nope.json"))
            self.assertEqual(code, 2)
            self.assertFalse((tmp / "reports").exists())

    def test_unsourced_figure_blocks(self):
        with temp_dir() as tmp:
            rep = mini(kind="feasibility", verdict="go")
            rep["sections"][0]["items"].append({"text": "x", "figures": [{"label": "L", "value": "1", "unit": "USD"}]})
            src = tmp / "r.json"
            src.write_text(json.dumps(rep), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "report", "render", str(src))
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_REPORT_UNSOURCED")
            self.assertEqual([p.name for p in tmp.iterdir()], ["r.json"])

    def test_report_render_writes_beside_json(self):
        with temp_dir() as tmp:
            rep = mini(kind="feasibility", verdict="go")
            src = tmp / "r.json"
            src.write_text(json.dumps(rep), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "report", "render", str(src))
            self.assertEqual(code, 0, out)
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["r.html", "r.json", "r.md"])
            for text in ("{bad", "[]", '"x"'):
                src.write_text(text, encoding="utf-8")
                code, out = run_cli("--data", str(tmp), "report", "render", str(src))
                self.assertEqual(code, 2)


class ReportSetTests(unittest.TestCase):
    """Touch-ups A7: the Markdown, HTML and JSON of a report are written as one set."""

    def test_a_failed_third_write_leaves_the_old_set(self):
        with temp_dir() as tmp:
            import_all(tmp)
            code, screen = market_screen(tmp)
            code, out = run_cli("--data", str(tmp), "report", "market", screen["report_file"], "--today", "2026-12-11")
            self.assertEqual(code, 0, out)
            folder = tmp / "reports"
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            real, calls = io_utf8._write_temp, []

            def third_fails(path, text):
                calls.append(Path(path).name)
                if len(calls) == 3:
                    raise OSError("disk full")
                return real(path, text)

            with mock.patch.object(io_utf8, "_write_temp", third_fails):
                code, out = run_cli("--data", str(tmp), "report", "market", screen["report_file"], "--lang", "tr",
                                    "--today", "2026-12-11")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_WRITE_FAILED"))
            self.assertEqual(len(calls), 3)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)  # no new file, none changed

    def test_a_failed_replace_puts_the_old_files_back(self):
        with temp_dir() as tmp:
            a, b, c = tmp / "r.md", tmp / "r.html", tmp / "r.json"
            a.write_text("old md", encoding="utf-8")
            c.write_text("old json", encoding="utf-8")
            real, calls = io_utf8.os.replace, []

            def second_fails(src, dst):
                calls.append(dst)
                if len(calls) == 2:
                    raise OSError("locked")
                return real(src, dst)

            with mock.patch.object(io_utf8.os, "replace", second_fails):
                with self.assertRaises(OSError):
                    io_utf8.atomic_write_set([(a, "new md"), (b, "new html"), (c, "new json")])
            self.assertEqual(a.read_text(encoding="utf-8"), "old md")
            self.assertFalse(b.exists())
            self.assertEqual(c.read_text(encoding="utf-8"), "old json")
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["r.json", "r.md"])

    def test_an_old_file_that_cannot_be_read_leaves_no_temp(self):
        """Fix round 1 (M-2): reading an old target fails (a sync tool holds it): no temp file is left behind."""
        with temp_dir() as tmp:
            a, b = tmp / "r.md", tmp / "r.json"
            a.write_text("old md", encoding="utf-8")
            with mock.patch.object(io_utf8.Path, "read_bytes", side_effect=OSError("held")):
                with self.assertRaises(OSError):
                    io_utf8.atomic_write_set([(a, "new md"), (b, "new json")])
            self.assertEqual(a.read_text(encoding="utf-8"), "old md")
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["r.md"])


FIVE ={k: "checked 2026-12-10" for k in ("un", "ofac", "eu", "uk", "national")}


class FixRound1Tests(unittest.TestCase):
    def test_proceed_needs_all_five_lists(self):
        rep = mini(verdict="proceed", list_status=dict(FIVE), unresolved=[])
        self.assertEqual(report.check(rep), [])
        for k in FIVE:
            r = mini(verdict="proceed", list_status={x: v for x, v in FIVE.items() if x != k}, unresolved=[])
            self.assertIn("E_VERDICT_CAP", codes(report.check(r)), k)

    def test_proceed_refused_with_a_red_line_met(self):
        rep = mini(verdict="proceed", list_status=dict(FIVE), unresolved=[],
                   red_lines=[{"condition": "c", "why": "w", "met": True}])
        self.assertIn("E_VERDICT_CAP", codes(report.check(rep)))
        rep["red_lines"][0]["met"] = False
        self.assertEqual(report.check(rep), [])

    def test_finding_source_or_date_not_text(self):
        for field in ("source", "date"):
            for bad in ([1], {"a": 1}, 5):
                rep = mini()
                item = {"tier": "LOW", "text": "t", "source": "s", "date": "2026-12-11"}
                item[field] = bad
                rep["sections"][1]["items"].append(item)
                self.assertIn("E_REPORT_SKELETON", codes(report.check(rep)), (field, bad))
                report._sources(rep)  # must not raise

    def test_render_cli_exit_2_for_odd_finding_fields(self):
        with temp_dir() as tmp:
            rep = mini()
            rep["sections"][1]["items"].append({"tier": "LOW", "text": "t", "source": ["x"], "date": {"a": 1}})
            src = tmp / "r.json"
            src.write_text(json.dumps(rep), encoding="utf-8")
            code, out = run_cli("--data", str(tmp), "report", "render", str(src))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_REPORT_SKELETON"))
            self.assertEqual([p.name for p in tmp.iterdir()], ["r.json"])

    def test_market_score_must_be_an_int(self):
        for bad in (True, 69.0, "69", None):
            rep = mini(kind="market", verdict="strong", score=bad)
            self.assertIn("E_REPORT_FIGURE", codes(report.check(rep)), bad)
        self.assertEqual(report.check(mini(kind="market", verdict="strong", score=69)), [])
        screen = golden_report()[1]
        screen["score"]["score"] = 69.0
        self.assertIn("E_REPORT_FIGURE", codes(report.check(report.market_report(screen, "en"))))

    def test_url_with_trailing_newline_is_not_a_link(self):
        rep = mini(sources=[{"name": "x", "url": "https://example.org/a\n", "retrieved": "2026-12-11"}])
        self.assertNotIn("<a href", report.render_html(rep))
        rep = mini(sources=[{"name": "https://example.org/a\n"}])
        self.assertNotIn("<a href", report.render_html(rep))

    def test_markdown_neutralises_html_and_links(self):
        evil = "<script>alert(1)</script> [x](javascript:alert(1)) ![i](http://e.org/a.png)"
        rep = mini(title=evil, red_flags=[evil], red_lines=[{"condition": evil, "why": evil}])
        rep["sections"][0]["items"].append({"text": evil})
        md = report.render_markdown(rep)
        self.assertNotIn("<script>", md)
        self.assertNotIn("[x](", md)
        self.assertNotIn("![", md)
        self.assertIn("&lt;script&gt;", md)

    def test_marker_stays_readable_in_markdown(self):
        md = report.render_markdown(RenderTests().fig_report("tr"))
        self.assertIn("[TEYİT]", md)

    def test_turkish_band_label(self):
        rep, _ = golden_report("tr")
        text = " ".join(i["text"] for i in rep["sections"][2]["items"])
        self.assertIn("bant yüksek", text)
        self.assertNotIn("bant high", text)
        rep, _ = golden_report("en")
        self.assertIn("band high", " ".join(i["text"] for i in rep["sections"][2]["items"]))


class FixRound2Tests(unittest.TestCase):
    BS = chr(92)

    def test_backslash_cannot_unescape_a_link(self):
        import re
        bs = self.BS
        for evil in (bs + "[x" + bs + "](javascript:alert(1))", bs + "<script>alert(1)</script>",
                     bs + bs + "[x](javascript:alert(1))"):
            rep = mini(title=evil, red_flags=[evil], red_lines=[{"condition": evil, "why": evil}])
            rep["sections"][0]["items"].append({"text": evil})
            md = report.render_markdown(rep)
            self.assertNotIn("<script>", md)
            # every bracket must be escaped, i.e. preceded by an odd number of backslashes
            for m in re.finditer("(" + re.escape(bs) + "*)([" + re.escape("[]") + "])", md):
                self.assertEqual(len(m.group(1)) % 2, 1, (evil, m.group(0)))

    def test_cell_escapes_pipe_and_backslash_once(self):
        bs = self.BS
        rep = mini(red_lines=[{"condition": "a" + bs + "b|c", "why": "w"}])
        self.assertIn("| a" + bs + bs + "b" + bs + "|c |", report.render_markdown(rep))

    def test_markers_still_read_after_backslash_escape(self):
        md = report.render_markdown(RenderTests().fig_report("en"))
        self.assertIn("[TO CONFIRM]", md)
        self.assertIn("[TEYİT]", report.render_markdown(RenderTests().fig_report("tr")))


if __name__ == "__main__":
    unittest.main()
