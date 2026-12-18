import json
import unittest
from decimal import Decimal as D

from tests.helpers import codes, codes_for, demo_doc, temp_dir
from caravan.checks import check
from caravan.docmodel import LegalInvoice, Party, compute_totals, load_doc_input
from caravan.issues import errors


class ChecksTest(unittest.TestCase):
    def test_default_demo_is_clean(self):
        d = demo_doc()
        self.assertEqual(check(d, compute_totals(d)), [])

    def test_language_not_in_destination_pack_warns(self):
        # the UZ pack lists ru and en; a proforma in tr alone to a UZ buyer is unusual, but still builds
        issues = check(demo_doc(langs=["tr"]), compute_totals(demo_doc(langs=["tr"])))
        self.assertIn("W_LANG_UNUSUAL", codes(issues))
        self.assertFalse(errors(issues))
        for langs in (["en"], ["ru"], ["tr", "ru"]):
            self.assertNotIn("W_LANG_UNUSUAL", codes_for(demo_doc(langs=langs)), langs)

    def test_language_check_needs_a_pack(self):
        from caravan.docmodel import Party
        buyer = Party("Example Buyer", ["Somewhere"], "ZZ")  # no pack for it: nothing to compare with
        self.assertNotIn("W_LANG_UNUSUAL", codes_for(demo_doc(langs=["tr"], buyer=buyer)))

    def test_exw_with_freight_blocks(self):
        d = demo_doc(incoterm="EXW", named_place="Istanbul", freight=D("1050"))
        self.assertIn("E_COST_NOT_IN_RULE", codes(check(d, compute_totals(d))))

    def test_cpt_with_insurance_blocks_cip_without_insurance_warns(self):
        self.assertIn("E_COST_NOT_IN_RULE", codes_for(demo_doc(incoterm="CPT", insurance=D("120"))))
        self.assertIn("W_INSURANCE_MISSING", codes_for(demo_doc(incoterm="CIP", insurance=None)))

    def test_cif_tashkent_warns_only(self):
        c = codes_for(demo_doc(incoterm="CIF", mode="road", place_is_inland=True))
        self.assertIn("W_SEA_RULE_INLAND", c)
        self.assertFalse(any(x.startswith("E_") for x in c))

    def test_qty_boxes_and_net_gross_are_warnings(self):
        c = codes_for(demo_doc(line_overrides={0: dict(qty=D(1199)), 1: dict(net_kg=D(800), gross_kg=D(768))}))
        self.assertIn("W_QTY_BOXES", c)
        self.assertIn("W_NET_GT_GROSS", c)

    def test_commercial_invoice_needs_and_matches_legal_invoice(self):
        self.assertIn("E_LEGAL_MISSING", codes_for(demo_doc(kind="commercial_invoice")))
        li = LegalInvoice("GIB2026000000123", "2026-12-10", 2784001, [1428000, 696000, 543000], "USD")  # 1 cent off
        self.assertIn("E_LEGAL_MISMATCH", codes_for(demo_doc(kind="commercial_invoice", legal_invoice=li)))

    def test_matching_legal_invoice_passes(self):
        li = LegalInvoice("GIB2026000000123", "2026-12-10", 2784000, [1428000, 696000, 543000], "USD")
        self.assertEqual(codes_for(demo_doc(kind="commercial_invoice", legal_invoice=li)), [])

    def test_legal_currency_mismatch(self):
        li = LegalInvoice("GIB2026000000123", "2026-12-10", 2784000, [1428000, 696000, 543000], "EUR")
        self.assertIn("E_LEGAL_MISMATCH", codes_for(demo_doc(kind="commercial_invoice", legal_invoice=li)))

    def test_legal_invoice_line_or_count_differs(self):
        one_line = LegalInvoice("X", "2026-12-10", 2784000, [1428000, 696000, 542999], "USD")
        self.assertIn("E_LEGAL_MISMATCH", codes_for(demo_doc(kind="commercial_invoice", legal_invoice=one_line)))
        short = LegalInvoice("X", "2026-12-10", 2784000, [1428000, 696000], "USD")
        self.assertIn("E_LEGAL_MISMATCH", codes_for(demo_doc(kind="commercial_invoice", legal_invoice=short)))

    def test_demo_totals(self):
        t = compute_totals(demo_doc())
        self.assertEqual((t.goods_minor, t.total_minor, t.boxes, t.net_kg, t.gross_kg),
                         (2667000, 2784000, 210, D("3480"), D("3688")))
        self.assertEqual(t.line_minor, [1428000, 696000, 543000])
        self.assertEqual((t.freight_minor, t.insurance_minor), (105000, 12000))

    def test_basic_errors(self):
        self.assertIn("E_NO_BUYER", codes_for(demo_doc(buyer=None)))
        self.assertIn("E_NO_LINES", codes_for(demo_doc(lines=[])))
        self.assertIn("E_QTY_NOT_POSITIVE", codes_for(demo_doc(line_overrides={0: dict(qty=D(0))})))
        self.assertIn("E_PRICE_NEGATIVE", codes_for(demo_doc(line_overrides={0: dict(unit_price=D("-1"))})))
        self.assertIn("E_WEIGHT_NEGATIVE", codes_for(demo_doc(line_overrides={0: dict(net_kg=D("-1"))})))
        self.assertIn("W_MISSING_HS", codes_for(demo_doc(line_overrides={0: dict(hs_code=None)})))

    def test_line_issue_carries_line_number(self):
        d = demo_doc(line_overrides={1: dict(qty=D(0))})
        issue = [i for i in check(d, compute_totals(d)) if i.code == "E_QTY_NOT_POSITIVE"][0]
        self.assertEqual(issue.line, 2)

    def test_gate_never_crashes_on_bad_input(self):
        for kw, code in [
            (dict(currency="XXX"), "E_UNKNOWN_CURRENCY"),
            (dict(incoterm="ABC"), "E_UNKNOWN_INCOTERM"),
            (dict(mode="pigeon"), "E_UNKNOWN_MODE"),
            (dict(kind="poster"), "E_UNKNOWN_KIND"),
            (dict(langs=[]), "E_LANGS"),
            (dict(langs=["en", "tr", "ru"]), "E_LANGS"),
            (dict(langs=["de"]), "E_LANGS"),
        ]:
            with self.subTest(kw=kw):
                self.assertIn(code, codes_for(demo_doc(**kw)))

    def test_unknown_currency_totals_use_two_decimals(self):
        t = compute_totals(demo_doc(currency="XXX"))
        self.assertEqual(t.goods_minor, 2667000)

    def test_packing_list_without_ref_is_preliminary(self):
        self.assertIn("W_PL_PRELIMINARY", codes_for(demo_doc(kind="packing_list", ref=None)))
        self.assertNotIn("W_PL_PRELIMINARY", codes_for(demo_doc(kind="packing_list", ref="GIB2026000000123")))

    def test_packing_list_citing_a_proforma_is_preliminary(self):
        d = demo_doc(kind="packing_list", ref="PI-2026-0001")
        self.assertIn("W_PL_PRELIMINARY", codes(check(d, compute_totals(d), preliminary=True)))
        d = demo_doc(kind="packing_list", ref="GIB2026000000123")
        self.assertNotIn("W_PL_PRELIMINARY", codes(check(d, compute_totals(d), preliminary=False)))

    def test_negative_freight_or_insurance_is_blocked(self):
        got = codes_for(demo_doc(incoterm="EXW", freight=D("-100.00"), insurance=None))
        self.assertIn("E_AMOUNT_NEGATIVE", got)
        self.assertIn("E_COST_NOT_IN_RULE", got)  # a negative amount is still a freight the rule cannot carry
        got = codes_for(demo_doc(incoterm="CIF", mode="sea", place_is_inland=False, freight=D("1050.00"),
                                 insurance=D("-1.00")))
        self.assertIn("E_AMOUNT_NEGATIVE", got)
        self.assertIn("E_AMOUNT_NEGATIVE", codes_for(demo_doc(freight=D("-0.01"))))
        self.assertNotIn("E_AMOUNT_NEGATIVE", codes_for(demo_doc()))

    def test_control_character_in_any_text_field_is_blocked(self):
        for kw in (dict(doc_id="a\x0bb"), dict(named_place="Tash\x00kent"), dict(payment_terms="30 %\x1f"),
                   dict(notes=["ok", "bad\x0c"]), dict(line_overrides={0: dict(description="Bed linen\x0bset")}),
                   dict(line_overrides={1: dict(sku="A\x08")}), dict(buyer=Party("Xayoliy\x0b", ["Tashkent"], "UZ"))):
            with self.subTest(kw=kw):
                self.assertIn("E_CONTROL_CHAR", codes_for(demo_doc(**kw)))
        self.assertNotIn("E_CONTROL_CHAR", codes_for(demo_doc(notes=["tab\there", "new\nline"])))

    def test_total_too_large_for_words_is_blocked(self):
        big = demo_doc(line_overrides={0: dict(unit_price=D("1000000000000"))})
        self.assertIn("E_AMOUNT_TOO_LARGE", codes_for(big))
        self.assertNotIn("E_AMOUNT_TOO_LARGE", codes_for(demo_doc()))

    def test_chpl_warns_for_each_matching_line(self):
        d = demo_doc(line_overrides={2: dict(hs_code="854231")})
        found = [i for i in check(d, compute_totals(d)) if i.code == "W_CHPL"]
        self.assertEqual([(i.severity, i.line) for i in found], [("warning", 3)])
        self.assertEqual(found[0].message, "line 3: HS 854231 is on the Common High Priority List (version "
                         "2024-02-22): re-export risk; the end-use clause can be added; a specialist should check.")
        self.assertNotIn("W_CHPL", codes_for(demo_doc()))

    def test_chpl_partial_match_says_possibly(self):
        d = demo_doc(line_overrides={0: dict(hs_code="8542")})
        found = [i for i in check(d, compute_totals(d)) if i.code == "W_CHPL"]
        self.assertEqual(len(found), 1)
        self.assertIn("line 1: HS 8542 is possibly on the Common High Priority List (version 2024-02-22)",
                      found[0].message)

    def test_a_malformed_hs_code_is_warned_not_silently_skipped(self):
        for bad in ("63O2", "8542,31", "85423", "854Z31"):
            with self.subTest(bad):
                d = demo_doc(line_overrides={0: dict(hs_code=bad), 1: dict(hs_code=None)})
                found = [i for i in check(d, compute_totals(d)) if i.code == "W_HS_CODE_FORMAT"]
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0].severity, "warning")
                self.assertIn("line 1", found[0].message)
                self.assertIn(repr(bad), found[0].message)
                self.assertIn("CHPL", found[0].message)
                self.assertNotIn("W_CHPL", codes(check(d, compute_totals(d))))

    def test_errors_helper_sees_blocking_issue(self):
        d = demo_doc(buyer=None)
        self.assertTrue(errors(check(d, compute_totals(d))))


class LoadTest(unittest.TestCase):
    def _write(self, d, data):
        p = d / "doc.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def _data(self, **extra):
        data = dict(kind="proforma", doc_id="x", buyer=dict(name="Xayoliy Savdo MChJ", address_lines=["Tashkent"],
                    country="UZ"), currency="USD", incoterm="CIP", named_place="Tashkent", mode="road",
                    place_is_inland=True, freight="1050.00", insurance=120, langs=["en"], issue_date="2026-12-05",
                    lines=[dict(no=1, sku=None, description="Item", hs_code="630221", qty="10", unit="pcs",
                                unit_price="2.50", boxes=None, pcs_per_box=None, net_kg=None, gross_kg=None,
                                origin="TR")])
        data.update(extra)
        return data

    def test_load_string_and_int_decimals(self):
        with temp_dir() as d:
            doc = load_doc_input(self._write(d, self._data()))
        self.assertEqual(doc.freight, D("1050.00"))
        self.assertEqual(doc.insurance, D(120))
        self.assertEqual(doc.lines[0].unit_price, D("2.50"))
        self.assertEqual(doc.buyer.name, "Xayoliy Savdo MChJ")
        self.assertEqual(doc.notes, [])
        self.assertIsNone(doc.legal_invoice)

    def test_load_refuses_float(self):
        with temp_dir() as d:
            with self.assertRaises(ValueError) as cm:
                load_doc_input(self._write(d, self._data(freight=1050.5)))
        self.assertIn("freight", str(cm.exception))

    def _refuses(self, field, data):
        with temp_dir() as d:
            with self.assertRaises(ValueError) as cm:
                load_doc_input(self._write(d, data))
        self.assertIn(field, str(cm.exception))

    def _line(self, **extra):
        line = dict(no=1, sku=None, description="Item", hs_code="630221", qty="10", unit="pcs", unit_price="2.50",
                    boxes=None, pcs_per_box=None, net_kg=None, gross_kg=None, origin="TR")
        line.update(extra)
        return [line]

    def test_load_refuses_non_string_text_ids(self):
        self._refuses("doc_id", self._data(doc_id=7))
        self._refuses("ref", self._data(ref=7))
        self._refuses("hs_code", self._data(lines=self._line(hs_code=40110)))
        self._refuses("sku", self._data(lines=self._line(sku=12)))

    def test_load_refuses_non_bool_place_is_inland(self):
        self._refuses("place_is_inland", self._data(place_is_inland="false"))
        self._refuses("place_is_inland", self._data(place_is_inland=0))

    def test_load_refuses_non_integer_counts(self):
        self._refuses("boxes", self._data(lines=self._line(boxes="12")))
        self._refuses("boxes", self._data(lines=self._line(boxes=True)))
        self._refuses("pcs_per_box", self._data(lines=self._line(pcs_per_box=2.5)))
        self._refuses("no", self._data(lines=self._line(no="1")))
        self._refuses("validity_days", self._data(validity_days="30"))

    def test_load_accepts_good_types(self):
        with temp_dir() as d:
            doc = load_doc_input(self._write(d, self._data(ref="PI-2026-0001", validity_days=30,
                                                           lines=self._line(sku="A1", boxes=3, pcs_per_box=10))))
        self.assertEqual((doc.ref, doc.validity_days, doc.lines[0].boxes), ("PI-2026-0001", 30, 3))

    def test_load_legal_invoice(self):
        li = dict(number="N1", date="2026-12-10", total_minor=5, line_totals_minor=[5], currency="USD")
        with temp_dir() as d:
            doc = load_doc_input(self._write(d, self._data(legal_invoice=li)))
        self.assertEqual(doc.legal_invoice.line_totals_minor, [5])

    def test_duplicate_langs(self):
        self.assertIn("E_LANGS", codes_for(demo_doc(langs=["en", "en"])))
        self.assertNotIn("E_LANGS", codes_for(demo_doc(langs=["en", "tr"])))

    def test_freight_precision(self):
        self.assertIn("E_AMOUNT_PRECISION", codes_for(demo_doc(freight=D("1050.005"))))

    def test_notes_string_refused(self):
        self._refuses("notes", self._data(notes="Deliver fast"))
        self._refuses("notes", self._data(notes=["ok", 5]))

    def test_non_finite_decimal_refused(self):
        for bad in ("NaN", "Infinity", "-Infinity", "sNaN"):
            self._refuses("qty", self._data(lines=self._line(qty=bad)))
        self._refuses("unit_price", self._data(lines=self._line(unit_price="Infinity")))

    def test_parse_decimal_public(self):
        from caravan.docmodel import parse_decimal
        self.assertIsNone(parse_decimal(None, "x"))
        self.assertEqual(parse_decimal("1.50", "x"), D("1.50"))
        with self.assertRaises(ValueError) as cm:
            parse_decimal(1.5, "weight")
        self.assertIn("weight", str(cm.exception))

    def test_legal_total_float_refused(self):
        li = dict(number="N1", date="2026-12-10", total_minor=2784000.0, line_totals_minor=[5], currency="USD")
        self._refuses("total_minor", self._data(legal_invoice=li))
        li = dict(number="N1", date="2026-12-10", total_minor=5, line_totals_minor=[5.0], currency="USD")
        self._refuses("line_totals_minor", self._data(legal_invoice=li))
        li = dict(number="N1", date="2026-12-10", total_minor=True, line_totals_minor=[5], currency="USD")
        self._refuses("total_minor", self._data(legal_invoice=li))

    def test_legal_currency_required_and_text(self):
        li = dict(number="N1", date="2026-12-10", total_minor=5, line_totals_minor=[5])
        self._refuses("currency", self._data(legal_invoice=li))
        self._refuses("currency", self._data(legal_invoice=dict(li, currency=None)))
        self._refuses("currency", self._data(legal_invoice=dict(li, currency=840)))

    def test_description_number_refused(self):
        self._refuses("description", self._data(lines=self._line(description=123)))
        self._refuses("unit", self._data(lines=self._line(unit=5)))
        self._refuses("payment_terms", self._data(payment_terms=30))
        self._refuses("named_place", self._data(named_place=7))
        self._refuses("name", self._data(buyer=dict(name=5, address_lines=["x"], country="UZ")))
        self._refuses("address_lines", self._data(buyer=dict(name="B", address_lines=["x", 2], country="UZ")))

    def test_doc_id_trailing_dot_refused(self):
        self._refuses("doc_id", self._data(doc_id="demo."))
        self._refuses("doc_id", self._data(doc_id="demo "))
        self._refuses("doc_id", self._data(doc_id=""))
        self._refuses("doc_id", self._data(doc_id="a" * 81))

    def test_doc_id_ok_at_80(self):
        with temp_dir() as d:
            doc = load_doc_input(self._write(d, self._data(doc_id="a" * 80)))
        self.assertEqual(len(doc.doc_id), 80)

    def test_conversion_only_on_priced_kinds(self):
        conv = dict(to="TRY", rates_file="rates/x.json")
        for kind in ("proforma", "invoice_data", "commercial_invoice"):
            with temp_dir() as d:
                doc = load_doc_input(self._write(d, self._data(kind=kind, conversion=conv)))
            self.assertEqual((doc.conversion.to, doc.conversion.rates_file), ("TRY", "rates/x.json"))
        with temp_dir() as d:
            with self.assertRaises(ValueError) as cm:
                load_doc_input(self._write(d, self._data(kind="packing_list", conversion=conv)))
        self.assertIn("conversion", str(cm.exception))

    def test_conversion_fields_must_be_text(self):
        for bad in ("TRY", dict(to="TRY"), dict(to="TRY", rates_file=5), dict(to=None, rates_file="a.json"),
                    dict(to="TRY", rates_file="a.json", extra="x")):
            with temp_dir() as d:
                with self.assertRaises(ValueError, msg=bad) as cm:
                    load_doc_input(self._write(d, self._data(conversion=bad)))
            self.assertIn("conversion", str(cm.exception))

    def test_end_use_clause_only_on_a_proforma_and_only_as_a_boolean(self):
        with temp_dir() as d:
            self.assertTrue(load_doc_input(self._write(d, self._data(end_use_clause=True))).end_use_clause)
            self.assertFalse(load_doc_input(self._write(d, self._data())).end_use_clause)
        for kw in (dict(kind="packing_list", end_use_clause=True), dict(kind="commercial_invoice", end_use_clause=True),
                   dict(end_use_clause="yes"), dict(end_use_clause=1)):
            with temp_dir() as d:
                with self.assertRaises(ValueError, msg=kw) as cm:
                    load_doc_input(self._write(d, self._data(**kw)))
            self.assertIn("end_use_clause", str(cm.exception))
        with temp_dir() as d:  # false is allowed on any kind
            load_doc_input(self._write(d, self._data(kind="packing_list", end_use_clause=False)))


if __name__ == "__main__":
    unittest.main()
