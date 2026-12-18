"""Task 27: price and margin history (golden case G9) and its append-only log (C18)."""
import json
import shutil
import unittest
from decimal import Decimal as D
from pathlib import Path

from tests.helpers import ROOT, codes, demo_doc, temp_dir
from tests.test_pricing import quote_workspace, run_cli as run_inproc
from tests.test_quotation_doc import made_quotation

from caravan import history
from caravan.docmodel import compute_totals

FIX = ROOT / "tests" / "fixtures" / "global" / "history"
SKU = "BL-200220"


def rows_of(data):
    path = Path(data) / "workings" / "history.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def final(data, doc_id, number, date, price, costs=None, qty="100", **kw):
    """Append the demo doc (line 1 = BL-200220 at `price`) as a final document; `costs` is a fixture name."""
    if costs is not None:
        target = Path(data) / "workings"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(str(FIX / ("costs_%s.json" % costs)), str(history.costs_file(data, doc_id)))
    doc = demo_doc({0: {"unit_price": D(price), "qty": D(qty)}}, kind="quotation", doc_id=doc_id, issue_date=date)
    return history.append(data, doc, compute_totals(doc), number, kw.get("cost_from"))


def entries(shown, sku=SKU):
    return [e for s in shown["series"] if s["sku"] == sku for e in s["entries"]]


class HistoryTest(unittest.TestCase):
    def test_g9_margin_change(self):
        with temp_dir() as data:
            self.assertEqual(final(data, "q-june", "QT-2026-0001", "2026-06-10", "15.00", "june"), [])
            self.assertEqual(final(data, "q-dec", "QT-2026-0002", "2026-12-05", "15.00", "december"), [])
            shown = history.show(data, "Xayoliy Savdo MChJ", SKU)
            e = entries(shown)
            self.assertEqual([x["margin_pct"] for x in e], ["15.00", "18.00"])
            self.assertEqual([x["change_points"] for x in e], [None, "3.00"])
            self.assertEqual([x["unit_price"] for x in e], ["15.00", "15.00"])
            self.assertEqual([x["unit_cost"] for x in e], ["12.75", "12.30"])
            self.assertEqual(shown["warnings"], [])
            across = shown["by_sku"][SKU]
            self.assertEqual([x["margin_pct"] for x in across], ["15.00", "18.00"])

    def test_below_cost_warns(self):
        with temp_dir() as data:
            final(data, "q-june", "QT-2026-0001", "2026-06-10", "11.90", "june")  # cost 12.75
            shown = history.show(data, None, SKU)
            self.assertEqual(codes(shown["warnings"]), ["W_PRICE_BELOW_COST"])
            self.assertEqual(entries(shown)[0]["margin_pct"], "-7.14")
            self.assertIn(SKU, shown["warnings"][0].message)

    def test_cost_unknown_not_zero(self):
        with temp_dir() as data:
            final(data, "q-nocost", "QT-2026-0001", "2026-06-10", "15.00")
            self.assertTrue(all(r["cost_minor"] is None for r in rows_of(data)))
            shown = history.show(data, None, None)
            for x in entries(shown):
                self.assertIsNone(x["unit_cost"])
                self.assertIsNone(x["margin_pct"])
                self.assertIsNone(x["change_points"])
            self.assertEqual(shown["warnings"], [])

    def test_cost_in_another_currency_not_used(self):
        with temp_dir() as data:
            (data / "workings").mkdir()
            (data / "workings" / "costs_q-eur.json").write_text(
                json.dumps({"currency": "EUR", "lines": {SKU: {"qty": "100", "cost_minor": 1275}}}), encoding="utf-8")
            issues = final(data, "q-eur", "QT-2026-0001", "2026-06-10", "15.00")
            self.assertEqual(codes(issues), ["W_HISTORY_COST_CURRENCY"])
            self.assertTrue(all(r["cost_minor"] is None for r in rows_of(data)))

    def test_rebuild_final_no_duplicate(self):
        with temp_dir() as data:
            final(data, "q-june", "QT-2026-0001", "2026-06-10", "15.00", "june")
            n = len(rows_of(data))
            self.assertEqual(n, 3)  # one row per line
            final(data, "q-june", "QT-2026-0001", "2026-06-10", "15.00", "june")
            self.assertEqual(len(rows_of(data)), n)

    def test_revision_cancels_old_rows(self):
        with temp_dir() as data:
            final(data, "q-june", "QT-2026-0001", "2026-06-10", "15.00", "june")
            first = rows_of(data)
            final(data, "q-june", "QT-2026-0001 Rev. 1", "2026-06-12", "15.50", "june")
            rows = rows_of(data)
            self.assertEqual(len(rows), 3 + 3 + 3)  # the old rows stay; a cancelling entry for each; new rows
            cancels = [r for r in rows if r["cancels"] is not None]
            self.assertEqual(sorted(r["cancels"] for r in cancels), sorted(r["id"] for r in first))
            self.assertEqual({r["number"] for r in cancels}, {"QT-2026-0001"})
            self.assertEqual(rows[:3], first)  # append-only: nothing earlier was touched
            shown = history.show(data, None, SKU)
            self.assertEqual([(x["number"], x["unit_price"]) for x in entries(shown)],
                             [("QT-2026-0001 Rev. 1", "15.50")])
            # running the revision again adds nothing
            final(data, "q-june", "QT-2026-0001 Rev. 1", "2026-06-12", "15.50", "june")
            self.assertEqual(len(rows_of(data)), 9)


def put_costs(data, doc_id, content):
    path = history.costs_file(data, doc_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


def wcodes(issues):
    return [i.code if hasattr(i, "code") else i["code"] for i in issues]


class HistoryRobustTest(unittest.TestCase):
    def test_bad_costs_values_refused(self):
        bad = [1275.5, -1275, True, "1275", None]
        for value in bad:
            with temp_dir() as data:
                put_costs(data, "q-bad", {"currency": "USD", "lines": {SKU: {"qty": "100", "cost_minor": value,
                                                                              "line_cost_minor": 127500}}})
                issues = final(data, "q-bad", "QT-2026-0001", "2026-06-10", "15.00")
                self.assertIn("W_HISTORY_COST_INVALID", wcodes(issues), value)
                self.assertTrue(all(r["cost_minor"] is None and r["line_cost_minor"] is None for r in rows_of(data)), value)
        with temp_dir() as data:
            put_costs(data, "q-bad", {"currency": "USD", "lines": {SKU: {"qty": "100", "cost_minor": 1275,
                                                                          "line_cost_minor": 127500.0}}})
            self.assertIn("W_HISTORY_COST_INVALID", wcodes(final(data, "q-bad", "QT-2026-0001", "2026-06-10", "15.00")))

    def test_show_survives_corrupt_line(self):
        with temp_dir() as data:
            final(data, "q-june", "QT-2026-0001", "2026-06-10", "15.00", "june")
            with open(str(history.history_file(data)), "ab") as f:
                f.write(b"{not json\n[1, 2]\n{\"id\": \"H9\"}\n")
            shown = history.show(data, None, SKU)
            self.assertEqual(len(entries(shown)), 1)
            self.assertEqual(wcodes(shown["warnings"]), ["W_HISTORY_LINE_SKIPPED"])
            final(data, "q-dec", "QT-2026-0002", "2026-12-05", "15.00", "december")  # appending still works
            self.assertEqual(len(entries(history.show(data, None, SKU))), 2)

    def test_old_costs_file_without_line_cost_still_used(self):
        with temp_dir() as data:
            put_costs(data, "q-old", {"currency": "USD", "lines": {SKU: {"qty": "100", "cost_minor": 1275}}})
            final(data, "q-old", "QT-2026-0001", "2026-06-10", "15.00")
            self.assertEqual(entries(history.show(data, None, SKU))[0]["margin_pct"], "15.00")


class HistoryCliTest(unittest.TestCase):
    def build(self, data, path, *extra):
        return run_inproc("--data", data, "doc", "build", path, *extra)

    def test_final_build_appends(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            code, out = self.build(data, path)  # a draft
            self.assertEqual(code, 0, out)
            self.assertEqual(rows_of(data), [])
            code, out = self.build(data, path, "--final", "--cost-from", "doc-a")
            self.assertEqual((code, out["number"]), (0, "QT-2026-0001"))
            rows = rows_of(data)
            self.assertEqual(len(rows), 3)
            self.assertEqual({r["number"] for r in rows}, {"QT-2026-0001"})
            self.assertTrue(all(r["cost_minor"] is not None and r["cost_minor"] > 0 for r in rows))
            code, shown = run_inproc("--data", data, "history", "show", "--sku", SKU)
            self.assertEqual(code, 0, shown)
            self.assertEqual(entries(shown)[0]["margin_pct"], "17.98")  # the quote's own margin, rounded once
            self.assertNotIn("W_HISTORY_NOT_WRITTEN", [w["code"] for w in out["warnings"]])

    def test_history_internal(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            self.build(data, path, "--final")
            self.assertTrue((data / "workings" / "history.jsonl").exists())
            self.assertTrue(history.costs_file(data, "doc-a").exists())
            self.assertEqual(history.costs_file(data, "doc-a").parent, data / "workings")
            for f in (data / "documents").iterdir():
                self.assertNotIn("history", f.name)
                self.assertNotIn("costs_", f.name)
                if f.suffix == ".html":
                    self.assertNotIn("cost_minor", f.read_text(encoding="utf-8"))

    def test_rebuild_final_no_duplicate(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            self.build(data, path, "--final")
            self.build(data, path, "--final")
            self.assertEqual(len(rows_of(data)), 3)

    def test_revision_cancels_old_rows(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            self.build(data, path, "--final")
            changed = made_quotation(tmp, data, "q2.json", True, lambda d: d["lines"][0].update(unit_price="15.50"))
            code, out = run_inproc("--data", data, "doc", "revise", "QT-2026-0001", changed)
            self.assertEqual((code, out["number"]), (0, "QT-2026-0001 Rev. 1"))
            rows = rows_of(data)
            self.assertEqual(len([r for r in rows if r["cancels"] is not None]), 3)
            code, shown = run_inproc("--data", data, "history", "show")
            self.assertEqual({x["number"] for s in shown["series"] for x in s["entries"]}, {"QT-2026-0001 Rev. 1"})

    def test_history_failure_warns_not_blocks(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            (data / "workings" / "history.jsonl").mkdir()  # cannot be appended to
            code, out = self.build(data, path, "--final")
            self.assertEqual(code, 0, out)
            self.assertIn("W_HISTORY_NOT_WRITTEN", [w["code"] for w in out["warnings"]])
            self.assertTrue(out["number"])

    def test_bad_costs_file_never_crashes_a_build(self):
        for content in ('{"lines": []}', "null", "[]", '{"currency": "USD", "lines": null}', "{broken",
                        '{"currency": "USD", "lines": {"BL-200220": 5}}'):
            with quote_workspace(langs=("en",)) as (tmp, data):
                path = made_quotation(tmp, data)
                put_costs(data, "doc-a", content)
                code, out = self.build(data, path, "--final")
                self.assertEqual((code, out["number"]), (0, "QT-2026-0001"), content)
                self.assertTrue(set(["W_HISTORY_COST_INVALID"]) & {w["code"] for w in out["warnings"]}, content)
                self.assertTrue((data / "documents" / "quotation_QT-2026-0001.html").exists())
                code, out = self.build(data, path, "--final")  # a rebuild does not crash either
                self.assertEqual(code, 0, content)
                self.assertTrue(all(r["cost_minor"] is None for r in rows_of(data)), content)

    def test_history_margin_equals_the_quote(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            code, q = run_inproc("--data", data, "cost", "quote", tmp / "landed.json", "--rule", "CIP", "--place",
                                 "Tashkent", "--inland", "--margin", "18", "--doc-id", "doc-a", "--today", "2026-12-06")
            self.assertEqual(code, 0, q)
            path = made_quotation(tmp, data)
            self.build(data, path, "--final")
            code, shown = run_inproc("--data", data, "history", "show")
            got = {e["sku"]: e["margin_pct"] for s in shown["series"] for e in s["entries"]}
            self.assertEqual(got, {x["sku"]: x["margin_actual"] for x in q["lines"]})
            self.assertEqual(got[SKU], "17.98")

    def test_cancel_drops_the_rows(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            self.build(data, path, "--final")
            code, out = run_inproc("--data", data, "doc", "cancel", "QT-2026-0001")
            self.assertEqual(code, 0, out)
            rows = rows_of(data)
            self.assertEqual(len([r for r in rows if r["cancels"] is not None]), 3)
            code, shown = run_inproc("--data", data, "history", "show")
            self.assertEqual(shown["series"], [])
            run_inproc("--data", data, "doc", "cancel", "QT-2026-0001")  # nothing more to cancel, nothing added
            self.assertEqual(len(rows_of(data)), 6)

    def test_cost_quote_writes_costs_per_unit(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            made_quotation(tmp, data)
            costs = json.loads(history.costs_file(data, "doc-a").read_text(encoding="utf-8"))
            self.assertEqual(costs["currency"], "USD")
            self.assertTrue(costs["lines"])
            for sku, v in costs["lines"].items():
                self.assertIsInstance(v["cost_minor"], int)
                self.assertIn("qty", v)


if __name__ == "__main__":
    unittest.main()
