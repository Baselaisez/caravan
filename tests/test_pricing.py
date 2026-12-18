"""Task 11: the quotation price from the landed cost and a margin, and the `cost quote` command.
Golden figures worked out by hand before the engine (zz-demo.json landed input, rule CIP, margin "18")."""
import contextlib
import io
import json
import shutil
import types
import unittest
from datetime import date
from decimal import Decimal

from tests.helpers import ROOT, demo_profile, temp_dir

from caravan import checks, cli, landed, xlsx
from caravan.pricing import QuoteError, parse_margin, quote
from caravan.profile import save_profile

FIX = ROOT / "tests" / "fixtures"
PACKS = FIX / "packs"
TODAY = date(2026, 12, 6)
INTERNAL = "INTERNAL — price workings, not for the buyer"


def load_input():
    return json.loads((FIX / "landed" / "zz-demo.json").read_text(encoding="utf-8"))


def landed_result(data=None, roots=None):
    with temp_dir() as tmp:
        return landed.compute(data or load_input(), TODAY, data_dir=tmp, roots=roots or [PACKS])


def codes(items):
    return [i["code"] if isinstance(i, dict) else i.code for i in items]


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


@contextlib.contextmanager
def quote_workspace(langs=("tr", "en")):
    """<tmp>/caravan-data with the demo profile and the zz pack, and the landed input at <tmp>/landed.json."""
    with temp_dir() as tmp:
        data = tmp / "caravan-data"
        data.mkdir()
        save_profile(data, demo_profile(default_langs=list(langs)))
        shutil.copytree(str(PACKS / "zz"), str(data / "packs" / "zz"))
        (tmp / "landed.json").write_text(json.dumps(load_input(), ensure_ascii=False), encoding="utf-8")
        yield tmp, data


def cost_quote(tmp, data, *extra, margin="18", rule="CIP", doc_id="doc-a"):
    return run_cli("--data", data, "cost", "quote", tmp / "landed.json", "--rule", rule, "--place", "Tashkent",
                   "--inland", "--margin", margin, "--doc-id", doc_id, "--today", "2026-12-06", *extra)


class QuoteOverwriteTest(unittest.TestCase):
    def test_cost_quote_refuses_to_overwrite(self):
        with quote_workspace() as (tmp, data):
            code, first = cost_quote(tmp, data)
            self.assertEqual(code, 0, first)
            out = data / "documents" / "quotation_doc-a.json"
            work = data / "workings" / "workings_doc-a.xlsx"
            before = (out.read_bytes(), work.read_bytes())
            code, second = cost_quote(tmp, data, margin="25")
            self.assertEqual((code, codes(second["errors"])), (2, ["E_QUOTE_EXISTS"]))
            self.assertIn('"%s" already exists' % out.name, second["errors"][0]["message"])  # fix wave 3: quoted
            self.assertEqual((out.read_bytes(), work.read_bytes()), before)  # nothing was written
            code, third = cost_quote(tmp, data, "--force", margin="25")
            self.assertEqual(code, 0, third)
            self.assertNotEqual(out.read_bytes(), before[0])

    def test_quotation_json_is_written_before_the_workings(self):
        order = []
        real_json, real_work = cli.io_utf8.atomic_write_json, xlsx.write_workbook
        with quote_workspace() as (tmp, data):
            from unittest import mock
            with mock.patch.object(cli.io_utf8, "atomic_write_json",
                                   side_effect=lambda *a, **k: (order.append("json"), real_json(*a, **k))[1]), \
                    mock.patch.object(xlsx, "write_workbook",
                                      side_effect=lambda *a, **k: (order.append("xlsx"), real_work(*a, **k))[1]):
                code, result = cost_quote(tmp, data)
            self.assertEqual(code, 0, result)
        self.assertEqual(order, ["json", "xlsx", "json"])  # the last is the internal costs file (Task 27)


class QuoteTest(unittest.TestCase):
    def test_margin_magnitude_is_bounded(self):
        for text in ("1e-999999999", "1e-10", "1e999999999"):
            with self.subTest(text):
                m, issues = parse_margin(text)
                self.assertEqual((m, [x.code for x in issues]), (None, ["E_MARGIN"]))
        self.assertEqual(parse_margin("0")[0], Decimal("0"))

    def test_golden_quote(self):
        r = landed_result()
        q = quote(r, "CIP", Decimal("18"))
        self.assertEqual([x["cost"] for x in q["lines"]], [1501015, 723489, 574496])
        self.assertEqual([x["unit_price"] for x in q["lines"]], [1525, 1103, 1168])
        self.assertEqual([x["line_total"] for x in q["lines"]], [1830000, 882400, 700800])
        self.assertEqual(q["totals"], {"cost": 2799000, "price": 3413200})
        self.assertEqual([x["margin_actual"] for x in q["lines"]], ["17.98", "18.01", "18.02"])
        self.assertEqual(q["margin_actual"], "17.99")
        self.assertEqual((q["rule"], q["separate_costs"], q["freight"], q["insurance"]), ("CIP", False, None, None))
        self.assertEqual([x["description"] for x in q["lines"]][0], "Bed linen set, cotton, 200×220")
        self.assertEqual([(x["no"], x["sku"], x["hs_code"], x["qty"], x["unit"]) for x in q["lines"]][2],
                         (3, "TS-4", "630260", "600", "pcs"))
        self.assertEqual(q["warnings"], [])

    def test_ddp_includes_vat(self):
        r = landed_result()
        q = quote(r, "DDP", Decimal("18"))
        self.assertEqual([x["cost"] for x in q["lines"]], [1883301, 894587, 679330])  # VAT 200858, 95501, 72387 in
        self.assertEqual(q["totals"]["cost"], 3457218)
        self.assertEqual([x["unit_price"] for x in q["lines"]], [1914, 1364, 1381])
        self.assertIn("W_DDP_TAX_ON_COST", codes(q["warnings"]))
        self.assertIn("Have the customs broker check duty and VAT on the sale price", q["warnings"][0]["message"])
        self.assertNotIn("W_DDP_TAX_ON_COST", codes(quote(r, "CIP", Decimal("18"))["warnings"]))
        with temp_dir() as tmp:  # the vat row's rate blanked: the VAT is missing, so no DDP price
            shutil.copytree(str(PACKS / "zz"), str(tmp / "packs" / "zz"))
            rates = tmp / "packs" / "zz" / "rates.csv"
            text = rates.read_text(encoding="utf-8")
            self.assertIn("vat,*,standard,2026-01-01,,12,", text)
            rates.write_text(text.replace("vat,*,standard,2026-01-01,,12,", "vat,*,standard,2026-01-01,,,"),
                             encoding="utf-8")
            blank = landed_result(roots=[tmp / "packs"])
        self.assertEqual([x["vat"] for x in blank["lines"]], [None, None, None])
        with self.assertRaises(QuoteError) as cm:
            quote(blank, "DDP", Decimal("18"))
        self.assertEqual(set(codes(cm.exception.issues)), {"E_COST_MISSING"})
        self.assertEqual([(i.line, "vat" in i.message) for i in cm.exception.issues], [(1, True), (2, True), (3, True)])
        self.assertEqual(quote(blank, "CIP", Decimal("18"))["totals"]["cost"], 2799000)  # CIP needs no VAT

    def test_separate_costs(self):
        r = landed_result()
        q = quote(r, "CIP", Decimal("18"), separate_costs=True)
        self.assertEqual([x["unit_price"] for x in q["lines"]], [1471, 1072, 1121])
        self.assertEqual([x["line_total"] for x in q["lines"]], [1765200, 857600, 672600])
        self.assertEqual((q["freight"], q["insurance"]), (105000, 12000))  # at cost
        self.assertEqual(q["totals"], {"cost": 2799000, "price": 3412400})
        self.assertEqual([x["margin_actual"] for x in q["lines"]], ["17.97", "17.97", "17.99"])
        self.assertEqual(q["margin_actual"], "17.98")
        self.assertTrue(q["separate_costs"])

    def test_separate_costs_only_for_the_parts_the_rule_includes(self):
        r = landed_result()
        q = quote(r, "CPT", Decimal("18"), separate_costs=True)  # carriage in, insurance not
        self.assertEqual((q["freight"], q["insurance"]), (105000, None))
        self.assertEqual(q["totals"]["cost"], 2787000)
        q = quote(r, "FCA", Decimal("18"), separate_costs=True)  # neither
        self.assertEqual((q["freight"], q["insurance"]), (None, None))
        self.assertEqual(q["lines"], quote(r, "FCA", Decimal("18"))["lines"])

    def test_margin_forms(self):
        for text in ("18", "18%", "%18", " 18 ", "18 %"):
            self.assertEqual(parse_margin(text), (Decimal("18"), []), text)
        self.assertEqual(parse_margin("18,5"), (Decimal("18.5"), []))
        self.assertEqual(parse_margin("0"), (Decimal("0"), []))
        m, issues = parse_margin("0.18")
        self.assertEqual((m, codes(issues)), (Decimal("0.18"), ["W_MARGIN_SMALL"]))
        self.assertIn("18", issues[0].message)
        for bad in ("100", "-5", "abc", "NaN", "Infinity", "", "%18%", "18,5,0", "1,000.5", "100.5"):
            m, issues = parse_margin(bad)
            self.assertEqual((m, codes(issues)), (None, ["E_MARGIN"]), bad)

    def test_margin_out_of_range_is_refused_by_quote_too(self):
        r = landed_result()
        for bad in (Decimal("100"), Decimal("-1")):
            with self.assertRaises(QuoteError) as cm:
                quote(r, "CIP", bad)
            self.assertEqual(codes(cm.exception.issues), ["E_MARGIN"])
        with self.assertRaises(QuoteError) as cm:
            quote(r, "XYZ", Decimal("18"))
        self.assertEqual(codes(cm.exception.issues), ["E_UNKNOWN_INCOTERM"])

    def test_cost_missing(self):
        data = load_input()
        data["costs"]["insurance"] = None
        r = landed_result(data)
        self.assertFalse(r["complete"])
        with self.assertRaises(QuoteError) as cm:
            quote(r, "CIP", Decimal("18"))
        self.assertEqual(set(codes(cm.exception.issues)), {"E_COST_MISSING"})
        self.assertEqual([i.line for i in cm.exception.issues], [1, 2, 3])
        self.assertTrue(all("insurance" in i.message and "line %d" % i.line in i.message
                            for i in cm.exception.issues))
        with self.assertRaises(QuoteError) as cm:  # duty is a number here, but worked from a short customs value
            quote(r, "DDP", Decimal("18"))
        self.assertEqual(r["lines"][1]["duty"], 72099)
        named = [i.message for i in cm.exception.issues if i.line == 2]
        self.assertTrue(any("duty" in m and "incomplete" in m for m in named), named)
        self.assertFalse(any("insurance" in i.message for i in cm.exception.issues))  # DDP leaves insurance out
        q = quote(r, "CPT", Decimal("18"))
        self.assertEqual(q["totals"]["cost"], 2787000)

    def test_chpl_warning_per_matching_line_in_the_checks_wording(self):
        r = landed_result()
        r["lines"][1]["hs_code"] = "8542.31"
        q = quote(r, "CIP", Decimal("18"))
        want = checks._chpl_warning(types.SimpleNamespace(no=2, hs_code="8542.31"))[0]
        self.assertEqual([(w["code"], w["line"], w["message"]) for w in q["warnings"]],
                         [("W_CHPL", 2, want.message)])


class QuoteCliTest(unittest.TestCase):
    def test_quote_cli_writes_input(self):
        with quote_workspace() as (tmp, data):
            code, out = cost_quote(tmp, data)
            self.assertEqual(code, 0, out)
            path = data / "documents" / "quotation_doc-a.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((doc["kind"], doc["doc_id"], doc["currency"]), ("quotation", "doc-a", "USD"))
            self.assertEqual([x["unit_price"] for x in doc["lines"]], ["15.25", "11.03", "11.68"])
            self.assertEqual((doc["costs_in_unit_prices"], doc["freight"], doc["insurance"]), (True, None, None))
            self.assertEqual((doc["issue_date"], doc["langs"]), ("2026-12-06", ["tr", "en"]))
            self.assertEqual((doc["incoterm"], doc["named_place"], doc["place_is_inland"], doc["mode"]),
                             ("CIP", "Tashkent", True, "road"))
            for name in ("buyer", "payment_terms", "validity_days", "lead_time"):
                self.assertIsNone(doc[name], name)
            line = doc["lines"][0]
            self.assertEqual((line["no"], line["sku"], line["hs_code"], line["qty"], line["unit"], line["boxes"],
                              line["net_kg"], line["gross_kg"]),
                             (1, "BL-200220", "630221", "1200", "pcs", 120, "1920", "2040"))
            workings = data / "workings" / "workings_doc-a.xlsx"
            rows = xlsx.read_sheet(workings)
            self.assertEqual(rows[0][0], INTERNAL)
            self.assertTrue(rows[0][0].startswith("INTERNAL"))
            self.assertEqual([p.name for p in (data / "documents").iterdir()], ["quotation_doc-a.json"])
            self.assertFalse(any("workings" in p.name for p in (data / "documents").iterdir()))
            self.assertEqual(out["totals"], {"cost": 2799000, "price": 3413200})
            self.assertEqual(out["files"], [str(path.resolve()), str(workings.resolve())])
            cells = [c for row in rows for c in row]
            self.assertIn(Decimal("15.25"), [Decimal(str(c)) for c in cells if isinstance(c, (int, float))])
            code, out = cost_quote(tmp, data, "--force", "--out", tmp / "elsewhere" / "q.json")  # --out moves the input only
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads((tmp / "elsewhere" / "q.json").read_text(encoding="utf-8"))["doc_id"],
                             "doc-a")

    def test_quote_cli_separate(self):
        with quote_workspace() as (tmp, data):
            code, out = cost_quote(tmp, data, "--separate-costs")
            self.assertEqual(code, 0, out)
            doc = json.loads((data / "documents" / "quotation_doc-a.json").read_text(encoding="utf-8"))
            self.assertEqual((doc["freight"], doc["insurance"], doc["costs_in_unit_prices"]),
                             ("1050.00", "120.00", False))
            self.assertEqual([x["unit_price"] for x in doc["lines"]], ["14.71", "10.72", "11.21"])
            self.assertEqual((out["freight"], out["insurance"]), (105000, 12000))

    def test_quote_cli_blocked_writes_nothing(self):
        with quote_workspace() as (tmp, data):
            code, out = cost_quote(tmp, data, margin="100")
            self.assertEqual((code, codes(out["errors"])), (2, ["E_MARGIN"]))
            code, out = cost_quote(tmp, data, doc_id="bad.")
            self.assertEqual((code, codes(out["errors"])), (2, ["E_INPUT_INVALID"]))
            landed_in = load_input()
            landed_in["costs"]["insurance"] = None
            (tmp / "landed.json").write_text(json.dumps(landed_in, ensure_ascii=False), encoding="utf-8")
            code, out = cost_quote(tmp, data)
            self.assertEqual((code, set(codes(out["errors"]))), (2, {"E_COST_MISSING"}))
            self.assertFalse((data / "documents").exists())
            self.assertFalse((data / "workings").exists())

    def test_quote_cli_small_margin_and_sea_rule_inland_warn(self):
        with quote_workspace() as (tmp, data):
            code, out = cost_quote(tmp, data, margin="0.18")
            self.assertEqual(code, 0, out)
            self.assertIn("W_MARGIN_SMALL", codes(out["warnings"]))
            code, out = cost_quote(tmp, data, "--force", rule="CIF")  # a sea rule for an inland place, by road
            self.assertEqual(code, 0, out)
            self.assertIn("W_SEA_RULE_INLAND", codes(out["warnings"]))
            self.assertEqual(out["totals"]["cost"], 2799000)

    def test_quote_cli_needs_a_profile(self):
        with quote_workspace() as (tmp, data):
            (data / "company.json").unlink()
            code, out = cost_quote(tmp, data)
            self.assertEqual((code, codes(out["errors"])), (2, ["E_NO_PROFILE"]))
            self.assertFalse((data / "documents").exists())


if __name__ == "__main__":
    unittest.main()
