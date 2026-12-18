"""Task 11: the quotation document (numbered QT-, read back, revisable) and costs included in unit prices."""
import json
import unittest
from decimal import Decimal as D
from html import escape
from pathlib import Path

from tests.helpers import codes, codes_for, demo_doc, demo_profile, temp_dir
from tests.test_pricing import codes as codes_of, cost_quote, quote_workspace, run_cli

from caravan import labels, xlsx
from caravan.checks import check
from caravan.docmodel import compute_totals, load_doc_input
from caravan.profile import validate_profile
from caravan.readback import compare, expected_values, expected_xlsx_values, read_doc_xlsx, read_html
from caravan.render_html import render_html
from caravan.render_xlsx import render_xlsx

FILLED = dict(buyer=dict(name="Xayoliy Savdo MChJ", address_lines=["Tashkent"], country="UZ"),
              payment_terms="30 % advance, 70 % against documents", validity_days=30, lead_time="30 days")


def quotation(**kw):
    """The demo lines as a quotation with costs in the unit prices and every quotation field filled."""
    fields = dict(kind="quotation", doc_id="demo-quote", freight=None, insurance=None, costs_in_unit_prices=True,
                  lead_time="30 days")
    fields.update(kw)
    return demo_doc(**fields)


def made_quotation(tmp, data, name="q.json", fill=True, edit=None):
    """`cost quote` for doc-a, then the skill's part (the text fields) filled in; the path of the input."""
    code, out = cost_quote(tmp, data, "--force")  # a test may make the same quotation again
    assert code == 0, out
    doc = json.loads((data / "documents" / "quotation_doc-a.json").read_text(encoding="utf-8"))
    if fill:
        doc.update(FILLED)
    if edit is not None:
        edit(doc)
    path = tmp / name
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


class QuotationCliTest(unittest.TestCase):
    def test_quotation_final_number(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            code, out = run_cli("--data", data, "doc", "build", path, "--final")
            self.assertEqual(code, 0, out)
            self.assertEqual((out["number"], out["readback"]), ("QT-2026-0001", "ok"))
            names = [Path(p).name for p in out["files"]]
            self.assertEqual(names, ["quotation_QT-2026-0001.html", "quotation_QT-2026-0001.xlsx"])
            html = (data / "documents" / names[0]).read_text(encoding="utf-8")
            self.assertIn("15.25", html)
            self.assertIn("34,132.00", html)
            self.assertIn("QUOTATION", html)
            self.assertIn(escape(labels.label("costs_in_prices", "en")), html)
            self.assertIn("30 days", html)
            self.assertIn("05.01.2027", html)  # valid until: 30 days after 06.12.2026
            self.assertNotIn("caravan", html.lower())
            cells = [c for row in xlsx.read_sheet(data / "documents" / names[1]) for c in row]
            self.assertFalse(any(isinstance(c, str) and "caravan" in c.lower() for c in cells))
            self.assertEqual(codes_of(out["warnings"]), ["W_COSTS_IN_PRICES"])

    def test_unfilled_quotation_is_blocked_once_per_missing_field(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data, fill=False)
            code, out = run_cli("--data", data, "doc", "build", path)
            self.assertEqual(code, 2)
            self.assertEqual(codes_of(out["errors"]), ["E_QUOTE_FIELD"] * 4)
            self.assertEqual(sorted(name for name in ("buyer", "validity_days", "payment_terms", "lead_time")
                                    if any(name in e["message"] for e in out["errors"])),
                             ["buyer", "lead_time", "payment_terms", "validity_days"])

    def test_proforma_reusing_quote_id(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            self.assertEqual(run_cli("--data", data, "doc", "build", path, "--final")[1]["number"], "QT-2026-0001")
            proforma = made_quotation(tmp, data, "p.json", True, lambda d: d.update(kind="proforma"))
            code, out = run_cli("--data", data, "doc", "build", proforma, "--final")
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_NUMBER"]))
            self.assertIn("QT-2026-0001", out["errors"][0]["message"])
            code, out = run_cli("--data", data, "doc", "revise", "QT-2026-0001", proforma)  # nor through revise
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_NUMBER"]))
            self.assertFalse(any(p.name.startswith("proforma_") and "QT" in p.name
                                 for p in (data / "documents").iterdir()))
            renamed = made_quotation(tmp, data, "p2.json", True, lambda d: d.update(kind="proforma", doc_id="doc-b"))
            code, out = run_cli("--data", data, "doc", "build", renamed, "--final")
            self.assertEqual((code, out["number"]), (0, "PI-2026-0001"))

    def test_quotation_revise(self):
        with quote_workspace(langs=("en",)) as (tmp, data):
            path = made_quotation(tmp, data)
            run_cli("--data", data, "doc", "build", path, "--final")
            changed = made_quotation(tmp, data, "q2.json", True,
                                     lambda d: d["lines"][0].update(unit_price="15.50"))
            code, out = run_cli("--data", data, "doc", "revise", "QT-2026-0001", changed)
            self.assertEqual((code, out["number"]), (0, "QT-2026-0001 Rev. 1"))
            html = (data / "documents" / "quotation_QT-2026-0001 Rev. 1.html").read_text(encoding="utf-8")
            self.assertIn("15.50", html)


class QuotationDocTest(unittest.TestCase):
    def test_quotation_readback(self):
        d = quotation()
        t = compute_totals(d)
        html = render_html(d, t, demo_profile(), "QT-2026-0001")
        self.assertEqual(compare(expected_values(d, t, "QT-2026-0001"), read_html(html)), [])
        self.assertIn("line_prices", expected_values(d, t, "QT-2026-0001"))
        planted = html.replace('<span data-k="total">26,670.00</span>', '<span data-k="total">26,760.00</span>')
        self.assertNotEqual(planted, html)
        self.assertEqual(codes(compare(expected_values(d, t, "QT-2026-0001"), read_html(planted))),
                         ["E_READBACK_MISMATCH"])
        with temp_dir() as tmp:
            render_xlsx(tmp / "q.xlsx", d, t, demo_profile(), "QT-2026-0001")
            self.assertEqual(compare(expected_xlsx_values(d, t, "QT-2026-0001"), read_doc_xlsx(tmp / "q.xlsx")), [])
            self.assertEqual(xlsx.read_sheet(tmp / "q.xlsx")[0][0], "QUOTATION")

    def test_quotation_fields(self):
        self.assertNotIn("E_QUOTE_FIELD", codes_for(quotation()))
        for field in ("lead_time", "payment_terms", "validity_days", "buyer"):
            found = [i for i in check(quotation(**{field: None}), compute_totals(quotation(**{field: None})))
                     if i.severity == "error"]
            self.assertEqual(codes(found), ["E_QUOTE_FIELD"], field)
            self.assertIn(field, found[0].message)
        self.assertIn("E_QUOTE_FIELD", codes_for(quotation(lead_time="  ")))
        self.assertNotIn("E_QUOTE_FIELD", codes_for(demo_doc(lead_time=None)))  # a proforma needs none of them

    def test_costs_twice(self):
        self.assertIn("E_COSTS_TWICE", codes_for(quotation(freight=D("1050.00"))))
        self.assertIn("E_COSTS_TWICE", codes_for(quotation(insurance=D("120.00"))))
        self.assertIn("E_COSTS_TWICE", codes_for(demo_doc(costs_in_unit_prices=True)))  # a proforma too
        self.assertNotIn("E_COSTS_TWICE", codes_for(quotation(costs_in_unit_prices=False, freight=D("1050.00"),
                                                              insurance=D("120.00"))))

    def test_cip_no_insurance_warning_when_in_prices(self):
        c = codes_for(quotation())
        self.assertNotIn("W_INSURANCE_MISSING", c)
        self.assertIn("W_COSTS_IN_PRICES", c)
        self.assertIn("W_INSURANCE_MISSING", codes_for(quotation(costs_in_unit_prices=False)))
        self.assertNotIn("W_COSTS_IN_PRICES", codes_for(quotation(incoterm="FCA", named_place="Istanbul")))
        msg = [i.message for i in check(quotation(), compute_totals(quotation())) if i.code == "W_COSTS_IN_PRICES"]
        self.assertIn("cost quote --separate-costs", msg[0])

    def test_terms_line_says_costs_are_in_the_prices(self):
        for langs in (["en"], ["tr", "ru"]):
            d = quotation(langs=langs)
            html = render_html(d, compute_totals(d), demo_profile(), None)
            for lang in langs:
                self.assertIn(escape(labels.label("costs_in_prices", lang)), html)
                self.assertIn(labels.label("lead_time", lang), html)
        d = quotation(costs_in_unit_prices=False, freight=D("1050.00"), insurance=D("120.00"))
        self.assertNotIn(escape(labels.label("costs_in_prices", "en")), render_html(d, compute_totals(d), demo_profile(), None))

    def test_labels(self):
        want = {"quotation": ("QUOTATION", "FİYAT TEKLİFİ", "КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ"),
                "lead_time": ("Lead time", "Teslim süresi", "Срок поставки"),
                "costs_in_prices": ("Seller's costs under this rule are included in the unit prices",
                                    "Bu kurala göre satıcı masrafları birim fiyatlara dahildir",
                                    "Расходы продавца по этому условию включены в цены за единицу")}
        for key, texts in want.items():
            self.assertEqual(tuple(labels.label(key, lang) for lang in ("en", "tr", "ru")), texts)

    def test_loading_the_new_fields(self):
        base = dict(kind="quotation", doc_id="q", buyer=None, currency="USD", incoterm="CIP", named_place="Tashkent",
                    mode="road", lines=[], langs=["en"], issue_date="2026-12-06")
        with temp_dir() as tmp:
            def load(**kw):
                path = tmp / "d.json"
                path.write_text(json.dumps(dict(base, **kw)), encoding="utf-8")
                return load_doc_input(path)
            doc = load(costs_in_unit_prices=True, lead_time="4 weeks", end_use_clause=True)
            self.assertEqual((doc.costs_in_unit_prices, doc.lead_time, doc.end_use_clause), (True, "4 weeks", True))
            doc = load()
            self.assertEqual((doc.costs_in_unit_prices, doc.lead_time), (False, None))
            self.assertTrue(load(kind="proforma", costs_in_unit_prices=True).costs_in_unit_prices)
            self.assertFalse(load(kind="packing_list", costs_in_unit_prices=False).costs_in_unit_prices)
            for kw in (dict(kind="packing_list", costs_in_unit_prices=True), dict(costs_in_unit_prices="yes"),
                       dict(costs_in_unit_prices=1), dict(lead_time=30)):
                with self.assertRaises(ValueError, msg=kw):
                    load(**kw)

    def test_quotation_prefix(self):
        self.assertEqual(demo_profile().quotation_prefix, "QT")
        self.assertEqual(validate_profile(demo_profile()), [])
        self.assertEqual(codes(validate_profile(demo_profile(quotation_prefix="PI"))), ["E_PROFILE_PREFIX"])
        self.assertEqual(codes(validate_profile(demo_profile(quotation_prefix="PI-Q"))), ["E_PROFILE_PREFIX"])
        self.assertEqual(codes(validate_profile(demo_profile(quotation_prefix="PIQ"))), [])
        self.assertEqual(codes(validate_profile(demo_profile(quotation_prefix="Q\x01"))), ["E_CONTROL_CHAR"])


if __name__ == "__main__":
    unittest.main()
