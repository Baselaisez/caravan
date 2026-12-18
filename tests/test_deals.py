"""Task 24: the deal page, the pipeline and the stage of a shipment (G7: the advance is in, the goods are on the road,
the balance falls due on the documents date)."""
import contextlib
import io
import json
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import temp_dir
from tests.test_receivables import DEMO, NUMBER, SID, _pay, _world

from caravan import cli, deals, sheets, shipment, statuslog

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "global" / "deals"
BEFORE_DOCS = date(2026, 12, 14)
DOCS_DAY = date(2026, 12, 17)


def _g7(d):
    """G7: terms 30/70, the advance of 8,352.00 paid on 2026-12-08, picked up 2026-12-12, documents dated 2026-12-17."""
    from caravan import receivables
    _world(d)
    receivables.set_documents_date(d, SID, DOCS_DAY)
    _pay(d)
    statuslog.add(d, SID, "picked_up", "2026-12-12")


def _check(d, rel, result="none_found", words="No discrepancy found in the checks Caravan ran."):
    path = shipment.folder(d, SID) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"result": result, "as_of": "2026-12-12", "words": words}), encoding="utf-8")


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Stage(unittest.TestCase):
    def test_g7_stage_shipped(self):
        with temp_dir() as d:
            _g7(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "shipped")
            page = deals.page(d, s, BEFORE_DOCS)
            self.assertEqual(page["stage"], "shipped")
            self.assertEqual((page["totals"][0]["open_minor"], page["next_due"]), (1948800, "2026-12-17"))

    def test_stage_documents_out_after_date(self):
        with temp_dir() as d:
            _g7(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.stage(d, s, DOCS_DAY), "documents_out")
            self.assertEqual(deals.stage(d, s, date(2026, 12, 16)), "shipped")  # the date is not reached yet

    def test_stage_contract_from_folder(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "none")
            folder = shipment.folder(d, SID) / "contract"
            folder.mkdir()
            (folder / "contract-draft.html").write_text("<html></html>", encoding="utf-8")
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "contract")

    def test_stage_advance_paid_and_closed(self):
        from caravan import receivables
        with temp_dir() as d:
            _world(d)
            _pay(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "advance_in")
            self.assertEqual(deals.stage(d, s, date(2026, 12, 1)), "advance_in")  # a recorded payment counts, as in pay status
            receivables.set_documents_date(d, SID, DOCS_DAY)
            _pay(d, on="2026-12-18", amount="19488.00", part=2)
            self.assertEqual(deals.stage(d, s, date(2026, 12, 20)), "paid")
            statuslog.add(d, SID, "delivered", "2026-12-19")
            self.assertEqual(deals.stage(d, s, date(2026, 12, 20)), "closed")
            self.assertEqual(deals.stage(d, s, date(2026, 12, 18)), "paid")  # not delivered yet on that day


class Pipeline(unittest.TestCase):
    def test_g7_pipeline_sorted(self):
        from caravan import receivables
        with temp_dir() as d:
            _g7(d)
            shipment.create(d, "DEAL-2", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            shipment.link_doc(d, "DEAL-2", DEMO / "legal-invoice.json")
            receivables.save_terms(d, "DEAL-2", None, receivables.parse_terms(
                json.loads((FIXTURES / "terms-net-30.json").read_text(encoding="utf-8"))))
            shipment.create(d, "DEAL-3", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            rows = deals.pipeline(d, BEFORE_DOCS)
            self.assertEqual([r["id"] for r in rows], [SID, "DEAL-2", "DEAL-3"])
            self.assertEqual([r["next_due"] for r in rows], ["2026-12-17", "2027-01-09", None])
            sheet = deals.pipeline_sheet(rows, ["en"], BEFORE_DOCS)
            sheets.write(sheet, None, Path(d) / "desk", "pipeline")  # reads both files back

    def test_an_unreadable_shipment_is_a_row_not_a_crash(self):
        with temp_dir() as d:
            _g7(d)
            (shipment.folder(d, SID).parent / "BROKEN").mkdir()
            (shipment.folder(d, SID).parent / "BROKEN" / "shipment.json").write_text("{", encoding="utf-8")
            rows = deals.pipeline(d, BEFORE_DOCS)
            self.assertEqual([r["id"] for r in rows], [SID, "BROKEN"])
            self.assertIn("W_SHIPMENT_UNREADABLE", [w["code"] for w in rows[1]["warnings"]])


SUPPLIER = "Zeta Haulier Ltd"


def _stale_haulage(d):
    """An award that shared a haulage of 1,234.56 that is now 6,543.21: ``stale_issues`` names the supplier and both."""
    folder = shipment.folder(d, SID)
    entry = lambda minor: {SUPPLIER: {"amount_minor": minor, "currency": "USD"}}
    (folder / "award.json").write_text(json.dumps({"shipment": SID, "currency": "USD", "lines": {}, "haulage": entry(123456)}),
                                       encoding="utf-8")
    (folder / "haulage.json").write_text(json.dumps(entry(654321)), encoding="utf-8")


def _all_text(d, langs=(["en", "tr"], ["ru"])):
    s = shipment.load(d, SID)
    page = deals.page(d, s, BEFORE_DOCS)
    rows = deals.pipeline(d, BEFORE_DOCS)
    text = [json.dumps(page, ensure_ascii=False), json.dumps(rows, ensure_ascii=False)]
    for lg in langs:
        for sheet in (deals.page_sheet(page, lg), deals.pipeline_sheet(rows, lg, BEFORE_DOCS)):
            text += ["%s %s %s" % c for c in sheets._cells(sheet)]
    return page, rows, "\n".join(text)


class Award(unittest.TestCase):
    def test_stale_award_shows_a_neutral_sentence(self):
        with temp_dir() as d:
            _g7(d)
            _stale_haulage(d)
            self.assertTrue(shipment.stale_issues(shipment.load(d, SID), shipment.load_award(d, SID), d))  # planted for real
            page, rows, text = _all_text(d)
            self.assertIn("W_AWARD_STALE", [w["code"] for w in page["warnings"]])
            self.assertIn("W_AWARD_STALE", [w["code"] for w in rows[0]["warnings"]])
            for secret in (SUPPLIER, "Zeta", "1234.56", "6543.21", "1,234.56", "6,543.21"):
                self.assertNotIn(secret, text)


class Payments(unittest.TestCase):
    def test_page_agrees_with_pay_status(self):
        from caravan import receivables
        with temp_dir() as d:
            _g7(d)
            _pay(d, on="2026-12-20", amount="1000.00", part=2)  # dated after the as-of day
            s = shipment.load(d, SID)
            page = deals.page(d, s, BEFORE_DOCS)
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", BEFORE_DOCS.isoformat()])
            t = out["totals"]["USD"]
            self.assertEqual((page["totals"][0]["received_minor"], page["totals"][0]["open_minor"]),
                             (t["received_minor"], t["open_minor"]))
            self.assertEqual(t["received_minor"], 835200 + 100000)
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "shipped")
            warn = [w for w in page["warnings"] if w["code"] == "W_PAYMENT_AFTER_AS_OF"]
            self.assertEqual(len(warn), 1)
            self.assertIn("payment 2 ", warn[0]["message"])

    def test_a_late_dated_full_payment_counts_as_paid_with_a_warning(self):
        with temp_dir() as d:
            _g7(d)
            _pay(d, on="2026-12-20", amount="19488.00", part=2)
            s = shipment.load(d, SID)
            self.assertEqual(deals.stage(d, s, BEFORE_DOCS), "paid")
            self.assertIn("W_PAYMENT_AFTER_AS_OF", [w["code"] for w in deals.page(d, s, BEFORE_DOCS)["warnings"]])


def _files_text(paths):
    """The text of written sheets: the HTML as it is, and every XML part of the xlsx."""
    import zipfile
    out = []
    for path in paths:
        path = Path(path)
        if path.suffix == ".xlsx":
            with zipfile.ZipFile(str(path)) as z:
                out += [z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml")]
        else:  # the style sheet's CSS "margin" is layout, not a figure
            import re
            out.append(re.sub(r"(?s)<style>.*?</style>", "", path.read_text(encoding="utf-8")))
    return "\n".join(out)


class Confidential(unittest.TestCase):
    """Final review M12: the files the page could read hold distinctive costs; none reaches the page, the pipeline, or
    their HTML and xlsx files."""
    SECRETS = ("7731.42", "7,731.42", "773142", "8642.19", "8,642.19", "864219", "5317.29", "531729", "2718.28",
               "271828", "3141.59", "314159", "27.18", "zeta", "1234.56", "6543.21", "margin", "marj", "маржа")

    def _plant(self, d):
        folder = shipment.folder(d, SID)
        landed = json.loads((DEMO / "landed-input.json").read_text(encoding="utf-8"))
        landed["lines"][0]["exw_line_total"] = "7731.42"
        landed["costs"] = {k: "8642.19" for k in landed["costs"]}
        (folder / "landed-input.json").write_text(json.dumps(landed), encoding="utf-8")
        _stale_haulage(d)  # the page reads the award: its names and amounts must stay off it
        award = json.loads((folder / "award.json").read_text(encoding="utf-8"))
        award["lines"] = {"1": {"supplier": "sup-z", "reply": "RFQ-1_1", "qty": "1200", "total_minor": 531729,
                                "goods_minor": 531729, "haulage_minor": 0}}
        (folder / "award.json").write_text(json.dumps(award), encoding="utf-8")
        self.assertEqual(shipment.load_award(d, SID)["lines"]["1"]["total_minor"], 531729)  # a readable award
        workings = Path(d) / "workings"
        workings.mkdir(exist_ok=True)
        (workings / "costs_demo-proforma.json").write_text(json.dumps({"currency": "USD", "lines": {
            "BL-200220": {"qty": "1200", "cost_minor": 271828, "line_cost_minor": 314159}}}), encoding="utf-8")
        (workings / "history.jsonl").write_text(json.dumps({
            "id": "H0001", "date": "2026-12-01", "buyer": None, "sku": "BL-200220", "qty": "1200", "unit_price": 1190,
            "line_total": 1428000, "currency": "USD", "rule": "CIP", "number": "PF-1", "doc_id": "demo-proforma",
            "cost_minor": 271828, "line_cost_minor": 314159, "cancels": None}) + "\n", encoding="utf-8")

    def test_no_cost_or_margin_on_the_page_or_its_files(self):
        with temp_dir() as d:
            _g7(d)
            self._plant(d)
            page, rows, text = _all_text(d)
            written = []
            for argv in (["deal", "page", "--shipment", SID], ["deal", "pipeline"]):
                for lang in ("en,tr", "ru"):
                    code, out = _cli(["--data", str(d)] + argv + ["--as-of", BEFORE_DOCS.isoformat(), "--lang", lang])
                    self.assertEqual(code, 0, out)
                    written += [out["sheet"]["html"], out["sheet"]["xlsx"]]
                    text += "\n" + json.dumps(out, ensure_ascii=False)
            text += "\n" + _files_text(written)
            for word in self.SECRETS:
                self.assertNotIn(word, text.lower(), word)

    def test_the_check_sees_a_planted_figure(self):
        """The test above would catch a leak: a figure the page does show is found in the same text."""
        with temp_dir() as d:
            _g7(d)
            self._plant(d)
            code, out = _cli(["--data", str(d), "deal", "page", "--shipment", SID, "--as-of", BEFORE_DOCS.isoformat()])
            text = _files_text([out["sheet"]["html"], out["sheet"]["xlsx"]])
            self.assertIn("19,488.00", text)


class Checks(unittest.TestCase):
    def test_unrun_checks_say_not_run(self):
        with temp_dir() as d:
            _g7(d)
            page = deals.page(d, shipment.load(d, SID), BEFORE_DOCS)
            self.assertEqual(page["lc"]["state"], "not_run")
            self.assertEqual(page["requirements"]["state"], "not_run")
            self.assertEqual(page["controls"]["state"], "not_run")
            self.assertEqual(page["origin"], [])
            sheet = deals.page_sheet(page, ["en"])
            by_key = {k: v for k, _, v in sheets._cells(sheet)}
            for key in ("f:lc", "f:origin", "f:requirements", "f:controls"):
                self.assertEqual(by_key[key], "not run", key)

    def test_check_summary_shown(self):
        with temp_dir() as d:
            _g7(d)
            _check(d, "lc/last-check.json", "discrepancies_found", "2 discrepancies found")
            _check(d, "origin-check/line-1.json", words="origin words")
            _check(d, "requirements.json", words="requirements words")
            _check(d, "controls.json", words="controls words")
            page = deals.page(d, shipment.load(d, SID), BEFORE_DOCS)
            self.assertEqual((page["lc"]["state"], page["lc"]["result"], page["lc"]["words"]),
                             ("run", "discrepancies_found", "2 discrepancies found"))
            self.assertEqual((page["origin"][0]["file"], page["origin"][0]["words"]), ("line-1.json", "origin words"))
            self.assertEqual(page["requirements"]["words"], "requirements words")
            self.assertEqual(page["controls"]["as_of"], "2026-12-12")
            by_key = {k: v for k, _, v in sheets._cells(deals.page_sheet(page, ["en"]))}
            self.assertIn("2 discrepancies found", by_key["f:lc"])
            self.assertIn("origin words", by_key["f:origin"])

    def test_deal_page_shows_origin_result(self):
        with temp_dir() as d:
            _g7(d)
            s = shipment.load(d, SID)
            page = deals.page(d, s, BEFORE_DOCS)
            self.assertEqual(page["origin"], [])
            by_key = {k: v for k, _, v in sheets._cells(deals.page_sheet(page, ["en"]))}
            self.assertEqual(by_key["f:origin"], "not run")
            _check(d, "origin-check/BL-200220.json", "criterion_met", "origin words for BL-200220")
            page = deals.page(d, s, BEFORE_DOCS)
            self.assertEqual((page["origin"][0]["file"], page["origin"][0]["result"], page["origin"][0]["words"]),
                             ("BL-200220.json", "criterion_met", "origin words for BL-200220"))
            by_key = {k: v for k, _, v in sheets._cells(deals.page_sheet(page, ["en"]))}
            self.assertIn("origin words for BL-200220", by_key["f:origin"])

    def test_deal_page_shows_requirements_result(self):
        with temp_dir() as d:
            _g7(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.page(d, s, BEFORE_DOCS)["requirements"]["state"], "not_run")
            code, out = _cli(["requirements", "show", "--shipment", SID, "--as-of", "2026-12-12", "--data", str(d)])
            self.assertEqual(code, 0)
            page = deals.page(d, s, BEFORE_DOCS)
            self.assertEqual((page["requirements"]["state"], page["requirements"]["result"], page["requirements"]["words"]),
                             ("run", out["result"], out["words"]))
            by_key = {k: v for k, _, v in sheets._cells(deals.page_sheet(page, ["en"]))}
            self.assertIn(out["words"], by_key["f:requirements"])

    def test_deal_page_shows_controls_result(self):
        with temp_dir() as d:
            _g7(d)
            s = shipment.load(d, SID)
            self.assertEqual(deals.page(d, s, BEFORE_DOCS)["controls"]["state"], "not_run")
            code, out = _cli(["controls", "screen", "--shipment", SID, "--as-of", "2026-12-12", "--data", str(d)])
            self.assertEqual(code, 0)
            page = deals.page(d, s, BEFORE_DOCS)
            self.assertEqual((page["controls"]["state"], page["controls"]["result"], page["controls"]["words"]),
                             ("run", out["result"], out["words"]))
            by_key = {k: v for k, _, v in sheets._cells(deals.page_sheet(page, ["en"]))}
            self.assertIn(out["words"], by_key["f:controls"])

    def test_read_check_shape(self):
        with temp_dir() as d:
            good = Path(d) / "ok.json"
            good.write_text((FIXTURES / "check-summary.json").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(sorted(deals.read_check(good)), ["as_of", "result", "words"])
            for name, text in (("none.json", "{}"), ("broken.json", "{"), ("num.json", '{"result": 1, "as_of": "x", "words": "y"}')):
                path = Path(d) / name
                path.write_text(text, encoding="utf-8")
                self.assertIsNone(deals.read_check(path), name)
            self.assertIsNone(deals.read_check(Path(d) / "missing.json"))

    def test_a_file_without_the_summary_is_unreadable(self):
        with temp_dir() as d:
            _g7(d)
            path = shipment.folder(d, SID) / "controls.json"
            path.write_text("{}", encoding="utf-8")
            page = deals.page(d, shipment.load(d, SID), BEFORE_DOCS)
            self.assertEqual(page["controls"]["state"], "unreadable")
            self.assertIn("W_CHECK_UNREADABLE", [w["code"] for w in page["warnings"]])


class Page(unittest.TestCase):
    def test_page_content_and_next_steps(self):
        with temp_dir() as d:
            _g7(d)
            page = deals.page(d, shipment.load(d, SID), BEFORE_DOCS)
            self.assertEqual((page["destination"], page["rule"], page["named_place"], page["currency"]),
                             ("UZ", "CIP", "Tashkent", "USD"))
            self.assertEqual(page["latest_event"]["event"], "picked_up")
            self.assertIn(NUMBER, [x["number"] for x in page["documents"]])
            self.assertNotIn("margin", page)

    def test_no_terms_and_no_status_are_next_steps(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            page = deals.page(d, shipment.load(d, SID), BEFORE_DOCS)
            self.assertIn("terms", page["next_steps"])
            self.assertIn("status", page["next_steps"])
            self.assertEqual(page["stage"], "none")

    def test_cli_page_and_pipeline(self):
        with temp_dir() as d:
            _g7(d)
            code, out = _cli(["--data", str(d), "deal", "page", "--shipment", SID, "--as-of", "2026-12-14", "--lang", "en"])
            self.assertEqual((code, out["stage"], out["next_due"]), (0, "shipped", "2026-12-17"))
            self.assertTrue(Path(out["sheet"]["html"]).is_file() and Path(out["sheet"]["xlsx"]).is_file())
            self.assertEqual(Path(out["sheet"]["html"]).name, "deal_%s.html" % SID)
            code, out = _cli(["--data", str(d), "deal", "pipeline", "--as-of", "2026-12-14"])
            self.assertEqual((code, [r["id"] for r in out["rows"]]), (0, [SID]))
            self.assertEqual(Path(out["sheet"]["html"]).name, "pipeline.html")
            code, out = _cli(["--data", str(d), "deal", "page", "--shipment", "NOPE", "--as-of", "2026-12-14"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"))


if __name__ == "__main__":
    unittest.main()
