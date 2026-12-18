from tests.helpers import codes, demo_doc, demo_profile, temp_dir
import unittest
from decimal import Decimal as D

from caravan import labels, xlsx
from caravan.docmodel import compute_totals
from caravan.readback import (Converted, OriginNote, compare, expected_values, expected_xlsx_values,
                             match_packing_to_invoice, rate_line, read_doc_xlsx, read_html)
from caravan.render_html import render_html
from caravan.render_xlsx import render_xlsx

NUMBER = "PI-2026-0001"


def build(**kw):
    d = demo_doc(**kw)
    return d, compute_totals(d)


class LabelsTest(unittest.TestCase):
    def test_required_keys_in_three_languages(self):
        keys = ("proforma_invoice commercial_invoice packing_list invoice_data_sheet draft draft_not_invoice seller "
                "buyer number date valid_until terms payment description hs_code qty unit unit_price amount goods "
                "freight insurance total say boxes net_weight gross_weight bank preliminary ref").split()
        for k in keys:
            for lang in ("en", "tr", "ru"):
                self.assertTrue(labels.label(k, lang), (k, lang))

    def test_draft_not_invoice_copy(self):
        self.assertEqual(labels.label("draft_not_invoice", "en"), "DRAFT — NOT AN INVOICE")
        self.assertEqual(labels.label("draft_not_invoice", "tr"), "TASLAK — FATURA DEĞİLDİR")
        self.assertEqual(labels.label("draft_not_invoice", "ru"), "ПРОЕКТ — НЕ ЯВЛЯЕТСЯ СЧЁТОМ")


class HtmlTest(unittest.TestCase):
    def test_html_values_read_back(self):
        d, t = build(langs=["en"])
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])
        self.assertIn("27,840.00", html)
        self.assertIn("Twenty-seven thousand eight hundred forty US dollars and 00 cents", html)

    def test_turkish_values_read_back(self):
        d, t = build(langs=["tr", "en"])
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])
        self.assertIn("27.840,00", html)
        self.assertIn("Proforma Fatura / Proforma Invoice".upper(), html.upper())

    def test_planted_wrong_line_is_caught(self):
        d, t = build(langs=["en"])
        html = render_html(d, t, demo_profile(), NUMBER)
        planted = html.replace('data-k="line-amount" data-line="2">6,960.00', 'data-k="line-amount" data-line="2">6,690.00')
        self.assertNotEqual(planted, html)
        self.assertEqual(codes(compare(expected_values(d, t, NUMBER), read_html(planted))), ["E_READBACK_MISMATCH"])

    def test_readback_catches_wrong_qty(self):
        d, t = build(langs=["en"])
        html = render_html(d, t, demo_profile(), NUMBER)
        planted = html.replace('<span data-k="line-qty">800</span>', '<span data-k="line-qty">80</span>')
        self.assertNotEqual(planted, html)
        self.assertEqual(codes(compare(expected_values(d, t, NUMBER), read_html(planted))), ["E_READBACK_MISMATCH"])

    def test_readback_catches_wrong_price_hs_and_freight_in_html(self):
        d, t = build(langs=["en"])
        html = render_html(d, t, demo_profile(), NUMBER)
        for old, new in (('data-k="line-price">8.70<', 'data-k="line-price">8.07<'),
                         ('data-k="line-hs">630251<', 'data-k="line-hs">630252<'),
                         ('data-k="freight">1,050.00<', 'data-k="freight">1,500.00<'),
                         ('data-k="insurance">120.00<', 'data-k="insurance">210.00<')):
            with self.subTest(old=old):
                planted = html.replace(old, new)
                self.assertNotEqual(planted, html)
                self.assertEqual(codes(compare(expected_values(d, t, NUMBER), read_html(planted))),
                                 ["E_READBACK_MISMATCH"])
        dropped = html.replace('data-k="freight"', 'data-k="x"')  # a freight row that cannot be read back
        found = compare(expected_values(d, t, NUMBER), read_html(dropped))
        self.assertTrue(any(i.message.startswith("freight ") for i in found), found)

    def test_words_in_both_languages(self):
        from caravan import words
        d, t = build(langs=["en", "ru"])
        html = render_html(d, t, demo_profile(), NUMBER)
        for lang in ("en", "ru"):
            self.assertIn(words.amount_in_words(2784000, "USD", lang), html)
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])

    def test_words_unavailable_drops_only_that_language(self):
        d, t = build(langs=["en", "tr"], currency="GBP")  # GBP has English words, no Turkish
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertEqual(sorted(k for k in expected_values(d, t, NUMBER) if k.startswith("words-")), ["words-en"])
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])

    def test_terms_line_incoterms_2020(self):
        d, t = build()
        self.assertIn("CIP Tashkent, Incoterms 2020", render_html(d, t, demo_profile(), NUMBER))

    def test_escaping(self):
        d = demo_doc(line_overrides={0: dict(description='Towel <set> & "Co"')})
        html = render_html(d, compute_totals(d), demo_profile(), None)
        self.assertIn("Towel &lt;set&gt; &amp; &quot;Co&quot;", html)
        self.assertNotIn("<set>", html)

    def test_no_caravan_or_owner_in_output(self):
        for kind in ("proforma", "invoice_data", "packing_list", "commercial_invoice"):
            extra = {}
            if kind == "commercial_invoice":
                from caravan.docmodel import LegalInvoice
                t0 = compute_totals(demo_doc())
                extra["legal_invoice"] = LegalInvoice("GIB2026000000123", "2026-12-05", t0.total_minor, t0.line_minor, "USD")
            d = demo_doc(kind=kind, **extra)
            html = render_html(d, compute_totals(d), demo_profile(), None)
            self.assertNotIn("caravan", html.lower())
            self.assertNotIn("beyazit", html.lower())

    def test_invoice_data_is_draft_without_number(self):
        d, t = build(kind="invoice_data", langs=["tr"])
        html = render_html(d, t, demo_profile(), None)
        self.assertIn("TASLAK — FATURA DEĞİLDİR", html)
        self.assertNotIn('data-k="number"', html)
        html = render_html(d, t, demo_profile(), "PI-2026-0009")
        self.assertNotIn('data-k="number"', html)
        self.assertNotIn("PI-2026-0009", html)

    def test_draft_banner_only_without_number(self):
        d, t = build(langs=["en"])
        self.assertIn('class="banner"', render_html(d, t, demo_profile(), None))
        self.assertNotIn('class="banner"', render_html(d, t, demo_profile(), NUMBER))

    def test_bilingual_labels(self):
        d, t = build(langs=["en", "ru"])
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertIn("Description / Наименование", html)

    def test_packing_list_shows_no_prices(self):
        d, t = build(kind="packing_list", ref="GIB2026000000123")
        html = render_html(d, t, demo_profile(), "GIB2026000000123")
        found = read_html(html)
        for key in ("total", "words-en", "line_amounts", "line_prices", "freight", "insurance"):
            self.assertNotIn(key, found)
        self.assertNotIn("27,840.00", html)
        self.assertNotIn("6,960.00", html)
        self.assertNotIn("Unit price", html)
        self.assertEqual(set(expected_values(d, t, "GIB2026000000123")), {"number", "boxes", "net", "gross", "line_qty", "line_hs"})
        self.assertEqual(compare(expected_values(d, t, "GIB2026000000123"), found), [])

    def test_words_unavailable_leaves_row_out(self):
        d, t = build(langs=["tr"], currency="GBP")  # no Turkish words for GBP
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertNotIn("words-tr", read_html(html))
        self.assertNotIn("words-tr", expected_values(d, t, NUMBER))
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])

    def test_demo_bank_is_usd_and_only_matching_banks_shown(self):
        from tests.helpers import bank
        d, t = build()
        self.assertEqual(demo_profile().banks[0].currency, "USD")
        prof = demo_profile(banks=[bank(), bank(currency="EUR", iban="DE89 3704 0044 0532 0130 00")])
        html = render_html(d, t, prof, NUMBER)
        self.assertIn("TR24 0000", html)
        self.assertNotIn("DE89", html)

    def test_us_account_without_iban_on_a_proforma(self):
        # account number + SWIFT + ABA routing: printed in every document language, and the readback still holds
        from tests.helpers import bank
        from tests.test_profile import US_ACCOUNT
        prof = demo_profile(banks=[bank(**US_ACCOUNT)])
        for langs in (["en"], ["tr"], ["ru"], ["en", "ru"]):
            with self.subTest(langs=langs):
                d, t = build(langs=langs)
                html = render_html(d, t, prof, NUMBER)
                line = "Example Bank | %s 000123456789 | SWIFT EXMPUS33 | ABA 021000021 | USD" % (
                    labels.bilingual("account_number", langs))
                self.assertIn(line, html)
                self.assertNotIn("IBAN", html)
                self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])
                with temp_dir() as tmp:
                    render_xlsx(tmp / "a.xlsx", d, t, prof, NUMBER)
                    cells = [c for row in xlsx.read_sheet(tmp / "a.xlsx") for c in row if isinstance(c, str)]
                    self.assertEqual(compare(expected_xlsx_values(d, t, NUMBER), read_doc_xlsx(tmp / "a.xlsx")), [])
                self.assertIn(line, cells)
        self.assertEqual([labels.label("account_number", x) for x in ("en", "tr", "ru")],
                         ["Account No.", "Hesap No.", "Номер счёта"])

    def test_us_account_without_iban_on_a_commercial_invoice(self):
        """Final wave, Task B N2: the commercial invoice prints a bank account that has no IBAN too."""
        from caravan.docmodel import LegalInvoice
        from tests.helpers import bank
        from tests.test_profile import US_ACCOUNT
        t0 = compute_totals(demo_doc())
        d = demo_doc(kind="commercial_invoice", langs=["en"],
                     legal_invoice=LegalInvoice("GIB2026000000123", "2026-12-05", t0.total_minor, t0.line_minor, "USD"))
        html = render_html(d, compute_totals(d), demo_profile(banks=[bank(**US_ACCOUNT)]), None)
        self.assertIn("Example Bank | Account No. 000123456789 | SWIFT EXMPUS33 | ABA 021000021 | USD", html)
        self.assertNotIn("IBAN", html)

    def test_iban_bank_line_unchanged(self):
        d, t = build(langs=["en"])
        self.assertIn("Örnek Banka | IBAN TR24 0000 0000 0000 0000 0123 45 | USD", render_html(d, t, demo_profile(),
                                                                                                NUMBER))

    def test_header_cells_may_wrap(self):
        import re
        from caravan.render_html import _CSS
        for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", _CSS):
            if re.search(r"\bth\b", selector) or selector.strip() == ".num":
                self.assertNotIn("nowrap", body, selector)
        html = render_html(*build(langs=["en", "tr"]), demo_profile(), NUMBER)
        self.assertIn("<colgroup>", html)

    def test_wrapping_cells_and_nowrap_value_cells(self):
        import re
        from caravan.render_html import _CSS
        rules = {sel.strip(): body for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", _CSS)}
        for sel in (".lines td:nth-child(2)", ".lines td:nth-child(3)"):  # description and HS code
            self.assertTrue(any(sel in k and "overflow-wrap: anywhere" in v for k, v in rules.items()), sel)
        self.assertIn("nowrap", rules["td.num"])

    def test_long_values_render_and_read_back(self):
        d = demo_doc(line_overrides={0: dict(hs_code="630221000000", sku="S" * 30, qty=D("120000"),
                                              unit_price=D("11.90"), boxes=10000, pcs_per_box=12)})
        t = compute_totals(d)
        html = render_html(d, t, demo_profile(), NUMBER)
        self.assertIn("630221000000", html)
        self.assertIn("S" * 30, html)
        self.assertIn("1,428,000.00", html)
        self.assertEqual(compare(expected_values(d, t, NUMBER), read_html(html)), [])

    def test_hostile_text_survives_html_parsing(self):
        from html.parser import HTMLParser
        from caravan.docmodel import Party

        class Text(HTMLParser):
            def __init__(self):
                super().__init__()
                self.text, self.tags = [], set()

            def handle_starttag(self, tag, attrs):
                self.tags.add(tag)

            def handle_data(self, data):
                self.text.append(data)

        bad = 'Towel <set> & "Co" <script>x()</script>'
        d = demo_doc(line_overrides={0: dict(description=bad)}, buyer=Party(bad, [bad], "UZ"),
                     notes=[bad], payment_terms=bad)
        html = render_html(d, compute_totals(d), demo_profile(name=bad), NUMBER)
        parser = Text()
        parser.feed(html)
        text = " | ".join(parser.text)
        self.assertEqual(text.count(bad), 7)  # seller name x2, buyer name and address, description, notes, payment terms
        self.assertNotIn("script", parser.tags)
        self.assertNotIn("set", parser.tags)
        self.assertEqual(compare(expected_values(d, compute_totals(d), NUMBER), read_html(html)), [])

    def test_brand_colour_and_logo(self):
        with temp_dir() as tmp:
            logo = tmp / "logo.png"
            logo.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            d, t = build()
            html = render_html(d, t, demo_profile(logo_path=str(logo)), NUMBER)
            self.assertIn("#6B2E4F", html)
            self.assertIn("data:image/png;base64,", html)
            html = render_html(d, t, demo_profile(logo_path=str(tmp / "missing.png")), NUMBER)
            self.assertNotIn("data:image", html)


class XlsxTest(unittest.TestCase):
    def test_xlsx_values(self):
        d, t = build()
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), NUMBER)
            v = read_doc_xlsx(p)
        self.assertEqual((v["total"], v["line_amounts"]), (D("27840.00"), [D("14280.00"), D("6960.00"), D("5430.00")]))
        self.assertEqual(v["number"], NUMBER)
        self.assertEqual(compare(expected_xlsx_values(d, t, NUMBER), v), [])

    def test_readback_catches_wrong_freight_in_xlsx(self):
        from caravan import xlsx
        d, t = build()
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), NUMBER)
            rows = xlsx.read_sheet(p)
            freight_label = labels.bilingual("freight", ["en"])
            planted = [([r[0], D("1500.00")] + r[2:]) if r and r[0] == freight_label else r for r in rows]
            self.assertNotEqual(planted, rows)
            q = tmp / "b.xlsx"
            xlsx.write_workbook(q, [("proforma", [[None if c is None else (D(str(c)) if isinstance(c, float) else c)
                                                   for c in r] for r in planted])])
            found = read_doc_xlsx(q)
        self.assertEqual(codes(compare(expected_xlsx_values(d, t, NUMBER), found)), ["E_READBACK_MISMATCH"])

    def test_readback_catches_wrong_qty_price_and_hs_in_xlsx(self):
        from caravan import xlsx
        d, t = build()
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), NUMBER)
            rows = xlsx.read_sheet(p)
            first = next(i for i, r in enumerate(rows) if r and r[0] == 1)
            for col, new in ((4, 1199), (6, D("11.91")), (3, "630222")):
                with self.subTest(col=col):
                    edited = [list(r) for r in rows]
                    edited[first][col] = new
                    q = tmp / ("c%d.xlsx" % col)
                    xlsx.write_workbook(q, [("proforma", [[D(str(c)) if isinstance(c, float) else c for c in r]
                                                          for r in edited])])
                    self.assertEqual(codes(compare(expected_xlsx_values(d, t, NUMBER), read_doc_xlsx(q))),
                                     ["E_READBACK_MISMATCH"])

    def test_xlsx_terms_and_words_per_language(self):
        from caravan import words, xlsx
        d, t = build(langs=["en", "ru"])
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), NUMBER)
            cells = [c for row in xlsx.read_sheet(p) for c in row]
            self.assertEqual(compare(expected_xlsx_values(d, t, NUMBER), read_doc_xlsx(p)), [])
        self.assertIn("CIP Tashkent, Incoterms 2020", cells)
        for lang in ("en", "ru"):
            self.assertIn(words.amount_in_words(2784000, "USD", lang), cells)

    def test_xlsx_packing_list_has_no_prices(self):
        d, t = build(kind="packing_list", ref="GIB2026000000123")
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), "GIB2026000000123")
            v = read_doc_xlsx(p)
        self.assertNotIn("total", v)
        self.assertNotIn("line_amounts", v)
        self.assertEqual(compare(expected_xlsx_values(d, t, "GIB2026000000123"), v), [])

    def test_preliminary_mark_in_html_and_xlsx(self):
        from caravan import labels
        for ref, flag, shown in (("PI-2026-0001", True, True), (None, True, False), ("GIB2026000000123", False, True)):
            with self.subTest(ref=ref):
                d, t = build(kind="packing_list", ref=ref)
                html = render_html(d, t, demo_profile(), ref, preliminary=flag)
                self.assertEqual('class="prelim"' in html, flag)
                with temp_dir() as tmp:
                    render_xlsx(tmp / "a.xlsx", d, t, demo_profile(), ref, preliminary=flag)
                    from caravan.xlsx import read_sheet
                    cells = [c for row in read_sheet(tmp / "a.xlsx") for c in row]
                self.assertEqual(labels.bilingual("preliminary", ["en"]) in cells, flag)

    def test_xlsx_sheet_named_after_kind(self):
        from caravan.xlsx import sheet_names
        d, t = build()
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            render_xlsx(p, d, t, demo_profile(), None)
            self.assertEqual(sheet_names(p), ["proforma"])
            self.assertNotIn("number", read_doc_xlsx(p))


CONV = Converted(to="TRY", minor=94999546, rate_text="1 USD = 34.1234 TRY",
                 credit="Central Bank of the Republic of T\u00fcrkiye (TCMB)", rate_type_key="fx_forexbuying",
                 rate_date="2026-12-05")
KDV = OriginNote(key="export_exemption", text="11/1-a Mal \u0130hracat\u0131", code="301")


class ConversionReadbackTest(unittest.TestCase):
    def _both(self, d, t, number=None, **extra):
        with temp_dir() as tmp:
            p = tmp / "a.xlsx"
            html = render_html(d, t, demo_profile(), number, **extra)
            render_xlsx(p, d, t, demo_profile(), number, **extra)
            return html, read_html(html), read_doc_xlsx(p)

    def test_rate_line_text(self):
        self.assertEqual(rate_line(CONV, ["en"]), "1 USD = 34.1234 TRY \u00b7 Central Bank of the Republic of "
                         "T\u00fcrkiye (TCMB), forex buying, 05.12.2026")
        self.assertEqual(rate_line(CONV, ["tr"]), "1 USD = 34.1234 TRY \u00b7 Central Bank of the Republic of "
                         "T\u00fcrkiye (TCMB), d\u00f6viz al\u0131\u015f, 05.12.2026")
        self.assertIn("forex buying / \u043f\u043e\u043a\u0443\u043f\u043a\u0430", rate_line(CONV, ["en", "ru"]))

    def test_conversion_read_back_in_html_and_xlsx(self):
        d, t = build(kind="invoice_data")
        html, h, x = self._both(d, t, conv=CONV)
        self.assertIn(labels.label("total_in", "en"), html)
        self.assertEqual((h["conv-total"], h["conv-rate"]), ("949,995.46", rate_line(CONV, ["en"])))
        self.assertEqual(compare(expected_values(d, t, None, conv=CONV), h), [])
        self.assertEqual((x["conv-total"], x["conv-to"], x["conv-rate"]),
                         (D("949995.46"), "TRY", rate_line(CONV, ["en"])))
        self.assertEqual(compare(expected_xlsx_values(d, t, None, conv=CONV), x), [])

    def test_conversion_uses_the_first_language_for_its_figures(self):
        d, t = build(kind="invoice_data", langs=["tr", "ru"])
        _, h, x = self._both(d, t, conv=CONV)
        self.assertEqual(h["conv-total"], "949.995,46")
        self.assertEqual(compare(expected_values(d, t, None, conv=CONV), h), [])
        self.assertEqual(compare(expected_xlsx_values(d, t, None, conv=CONV), x), [])

    def test_wrong_converted_total_or_rate_line_is_caught(self):
        d, t = build(kind="invoice_data")
        _, h, x = self._both(d, t, conv=CONV)
        wrong_total = Converted(**dict(vars(CONV), minor=94999547))
        wrong_rate = Converted(**dict(vars(CONV), rate_text="1 USD = 34.1235 TRY"))
        wrong_date = Converted(**dict(vars(CONV), rate_date="2026-12-04"))
        for other in (wrong_total, wrong_rate, wrong_date):
            self.assertEqual(codes(compare(expected_values(d, t, None, conv=other), h)), ["E_READBACK_MISMATCH"])
            self.assertEqual(codes(compare(expected_xlsx_values(d, t, None, conv=other), x)), ["E_READBACK_MISMATCH"])
        self.assertEqual(codes(compare(expected_values(d, t, None), h)), ["E_READBACK_MISMATCH"] * 2)
        self.assertEqual(codes(compare(expected_xlsx_values(d, t, None), x)), ["E_READBACK_MISMATCH"] * 3)

    def test_no_conversion_prints_nothing(self):
        d, t = build()
        html, h, x = self._both(d, t, NUMBER)
        self.assertNotIn(labels.label("total_in", "en"), html)
        self.assertFalse([k for k in list(h) + list(x) if k.startswith(("conv", "origin-note", "end-use"))])

    def test_kdv_note_read_back_in_html_and_xlsx(self):
        d, t = build(kind="invoice_data", langs=["en", "ru"])
        html, h, x = self._both(d, t, notes=[KDV])
        self.assertIn(labels.bilingual("for_e_invoice", ["en", "ru"]), html)
        self.assertIn('(<span data-k="origin-note-code-1">301</span>)', html)
        self.assertEqual((h["origin-note-1"], h["origin-note-code-1"]), (KDV.text, "301"))
        self.assertEqual((x["origin-note-1"], x["origin-note-code-1"]), (KDV.text, "301"))
        self.assertEqual(compare(expected_values(d, t, None, notes=[KDV]), h), [])
        self.assertEqual(compare(expected_xlsx_values(d, t, None, notes=[KDV]), x), [])
        for other in (OriginNote("export_exemption", KDV.text, "302"), OriginNote("export_exemption", "11/1-b", "301"),
                      OriginNote("export_exemption", KDV.text, None)):
            self.assertEqual(codes(compare(expected_values(d, t, None, notes=[other]), h)), ["E_READBACK_MISMATCH"])
            self.assertEqual(codes(compare(expected_xlsx_values(d, t, None, notes=[other]), x)), ["E_READBACK_MISMATCH"])

    def test_kdv_note_without_a_code(self):
        d, t = build(kind="invoice_data")
        note = OriginNote("export_exemption", KDV.text, None)
        html, h, x = self._both(d, t, notes=[note])
        self.assertNotIn("origin-note-code-1", html)
        self.assertNotIn("origin-note-code-1", h)
        self.assertNotIn("origin-note-code-1", x)
        self.assertEqual(compare(expected_values(d, t, None, notes=[note]), h), [])
        self.assertEqual(compare(expected_xlsx_values(d, t, None, notes=[note]), x), [])

    def test_end_use_clause_in_each_language_and_read_back(self):
        d, t = build(end_use_clause=True, langs=["en", "ru"])
        html, h, x = self._both(d, t, NUMBER)
        for lang in ("en", "ru"):
            self.assertIn(labels.label("end_use_clause", lang), html)
            self.assertEqual(h["end-use-" + lang], labels.label("end_use_clause", lang))
            self.assertEqual(x["end-use-" + lang], labels.label("end_use_clause", lang))
        self.assertNotIn("end-use-tr", h)
        self.assertEqual(compare(expected_values(d, t, NUMBER), h), [])
        self.assertEqual(compare(expected_xlsx_values(d, t, NUMBER), x), [])
        plain, _ = build(langs=["en", "ru"])
        self.assertEqual(codes(compare(expected_values(plain, t, NUMBER), h)), ["E_READBACK_MISMATCH"] * 2)
        _, h2, x2 = self._both(*build(langs=["en", "ru"]), NUMBER)
        self.assertEqual(codes(compare(expected_values(d, t, NUMBER), h2)), ["E_READBACK_MISMATCH"] * 2)
        self.assertEqual(codes(compare(expected_xlsx_values(d, t, NUMBER), x2)), ["E_READBACK_MISMATCH"] * 2)

    def test_end_use_clause_labels_say_the_agreed_words(self):
        self.assertEqual(labels.label("end_use_clause", "en"),
                         "End use: the buyer confirms that the goods will not be sold, supplied, transferred or "
                         "exported, directly or indirectly, to the Russian Federation or Belarus, or for use there.")
        self.assertEqual(labels.label("total_in", "ru"), "\u0418\u0442\u043e\u0433\u043e \u0432")
        self.assertEqual(labels.label("for_e_invoice", "tr"), "e-Fatura i\u00e7in")
        self.assertEqual([labels.label(k, "en") for k in ("fx_forexbuying", "fx_forexselling", "fx_official",
                                                          "fx_reference")],
                         ["forex buying", "forex selling", "official rate", "reference rate"])


class PackingMatchTest(unittest.TestCase):
    def test_packing_list_matches_invoice(self):
        self.assertEqual(match_packing_to_invoice(demo_doc(kind="packing_list", ref="GIB2026000000123"), demo_doc()), [])
        bad = demo_doc(kind="packing_list", line_overrides={2: dict(boxes=49)})
        self.assertEqual(codes(match_packing_to_invoice(bad, demo_doc())), ["E_PL_MISMATCH"])

    def test_packing_list_ref_must_be_the_invoice_number(self):
        from caravan.docmodel import LegalInvoice
        t = compute_totals(demo_doc())
        inv = demo_doc(kind="commercial_invoice",
                       legal_invoice=LegalInvoice("GIB2026000000123", "2026-12-05", t.total_minor, t.line_minor, "USD"))
        good = demo_doc(kind="packing_list", ref="GIB2026000000123")
        self.assertEqual(match_packing_to_invoice(good, inv), [])
        other = demo_doc(kind="packing_list", ref="GIB2026000000999")  # same lines, another invoice
        issues = match_packing_to_invoice(other, inv)
        self.assertEqual(codes(issues), ["E_PL_MISMATCH"])
        self.assertIn("GIB2026000000999", issues[0].message)
        self.assertIn("GIB2026000000123", issues[0].message)
        self.assertEqual(codes(match_packing_to_invoice(demo_doc(kind="packing_list", ref=None), inv)), ["E_PL_MISMATCH"])

    def test_match_by_description_without_sku(self):
        pl = demo_doc(kind="packing_list", line_overrides={0: dict(sku=None)})
        inv = demo_doc(line_overrides={0: dict(sku=None)})
        self.assertEqual(match_packing_to_invoice(pl, inv), [])
        pl = demo_doc(kind="packing_list", line_overrides={0: dict(sku=None, description="Other")})
        self.assertEqual(len(match_packing_to_invoice(pl, inv)), 2)  # one missing line, one extra line

    def test_quantity_and_weight_differences(self):
        pl = demo_doc(kind="packing_list", line_overrides={0: dict(qty=D("1100")), 1: dict(gross_kg=D("770"))})
        self.assertEqual(codes(match_packing_to_invoice(pl, demo_doc())), ["E_PL_MISMATCH", "E_PL_MISMATCH"])


if __name__ == "__main__":
    unittest.main()
