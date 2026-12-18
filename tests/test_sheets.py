"""The sheet renderer: HTML and Excel from one model, both read back and compared before anything is kept."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import demo_profile, temp_dir  # noqa: F401  (sets sys.path for caravan)
from caravan import sheets
from caravan.sheets import Column, Field, Sheet, SheetError, Table


def sample(**overrides):
    cols = [Column("item", "description"), Column("qty", "qty"), Column("price", "unit_price")]
    rows = [
        {"item": "Bed linen set", "qty": "1,200", "price": "11.90"},
        {"item": "Tablecloth <160 & 220>", "qty": None, "price": "8.70"},
        {"item": None, "qty": "600", "price": None},
    ]
    fields = [Field("buyer", "buyer", "Şişli Dokuma"), Field("terms", "terms", None)]
    fields_kw = dict(kind="rfq", title="quotation", langs=["en"], issue_date="2026-12-13", number="RFQ-2026-0001",
                     banner="draft", fields=fields, tables=[Table("lines", "goods", cols, rows)],
                     notes=["Prices in USD."])
    fields_kw.update(overrides)
    return Sheet(**fields_kw)


class RoundTrip(unittest.TestCase):
    def test_round_trip_html_and_xlsx(self):
        s = sample()
        want = sheets.expected(s)
        self.assertEqual(want["f:buyer"], "Şişli Dokuma")
        self.assertIsNone(want["f:terms"])
        self.assertIsNone(want["t:lines:1:qty"])
        self.assertEqual(want["t:lines:1:item"], "Tablecloth <160 & 220>")
        self.assertEqual(len([k for k in want if k.startswith("t:")]), 9)
        self.assertEqual(sheets.read_html(sheets.render_html(s, demo_profile())), want)
        with temp_dir() as d:
            path = d / "s.xlsx"
            sheets.render_xlsx(path, s, demo_profile())
            self.assertEqual(sheets.read_xlsx(path), want)
            html_path, xlsx_path = sheets.write(s, demo_profile(), d / "out", "rfq")
            self.assertEqual(sheets.read_xlsx(xlsx_path), want)
            self.assertEqual(sheets.read_html(html_path.read_text(encoding="utf-8")), want)

    def test_planted_cell_error_blocks(self):
        s = sample()
        real = sheets.render_xlsx

        def bad(path, sheet, profile):
            other = sample()
            other.tables[0].rows[0]["qty"] = "1,201"
            real(path, other, profile)

        with temp_dir() as d:
            out = d / "out"
            with mock.patch.object(sheets, "render_xlsx", bad):
                with self.assertRaises(SheetError) as ctx:
                    sheets.write(s, demo_profile(), out, "rfq")
            self.assertEqual([i.code for i in ctx.exception.issues], ["E_SHEET_READBACK"])
            self.assertIn("t:lines:0:qty", ctx.exception.issues[0].message)
            self.assertEqual([p for p in out.rglob("*") if p.is_file()] if out.exists() else [], [])

    def test_failed_write_keeps_earlier_files(self):
        s = sample()
        with temp_dir() as d:
            sheets.write(s, None, d, "rfq")
            before = (d / "rfq.html").read_bytes(), (d / "rfq.xlsx").read_bytes()
            bad = sample(number="RFQ-2026-0002")
            real = sheets.render_xlsx

            def broken(path, sheet, profile):
                other = sample(number="RFQ-2026-9999")
                real(path, other, profile)

            with mock.patch.object(sheets, "render_xlsx", broken):
                with self.assertRaises(SheetError):
                    sheets.write(bad, None, d, "rfq")
            self.assertEqual(before, ((d / "rfq.html").read_bytes(), (d / "rfq.xlsx").read_bytes()))
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["rfq.html", "rfq.xlsx"])

    def test_bilingual_title(self):
        html = sheets.render_html(sample(langs=["en", "ru"]), None)
        from caravan.labels import label
        self.assertIn(label("quotation", "en"), html)
        self.assertIn(label("quotation", "ru"), html)
        self.assertNotIn(label("quotation", "tr"), html)

    def test_no_brand_when_profile_none(self):
        p = demo_profile()
        self.assertIn(p.name, sheets.render_html(sample(), p))
        html = sheets.render_html(sample(), None)
        self.assertNotIn(p.name, html)
        self.assertNotIn(p.brand_colour, html)
        self.assertNotIn("<img", html)
        with temp_dir() as d:
            sheets.render_xlsx(d / "a.xlsx", sample(), None)
            from caravan import xlsx
            flat = " ".join(str(c) for row in xlsx.read_sheet(d / "a.xlsx") for c in row)
            self.assertNotIn(p.name, flat)

    def test_brand_colour_and_logo_with_profile(self):
        with temp_dir() as d:
            logo = d / "logo.png"
            logo.write_bytes(b"\x89PNG\r\n\x1a\n")
            html = sheets.render_html(sample(), demo_profile(logo_path=str(logo)))
            self.assertIn("#6B2E4F", html)
            self.assertIn("data:image/png;base64,", html)

    def test_turkish_folder_with_space(self):
        with temp_dir() as d:
            folder = d / "Çalışma Klasörü"
            html_path, xlsx_path = sheets.write(sample(), demo_profile(), folder, "talep")
            self.assertTrue(html_path.is_file() and xlsx_path.is_file())
            self.assertEqual(sheets.read_xlsx(xlsx_path)["f:buyer"], "Şişli Dokuma")
            self.assertEqual(sheets.read_html(html_path.read_text(encoding="utf-8"))["f:buyer"], "Şişli Dokuma")

    def test_unknown_label_key_is_keyerror(self):
        with self.assertRaises(KeyError):
            sheets.render_html(sample(title="no_such_label"), None)
        with self.assertRaises(KeyError):
            sheets.render_xlsx(Path(tempfile.gettempdir()) / "never.xlsx", sample(banner="no_such_banner"), None)

    def test_duplicate_keys_refused(self):
        dup = sample(fields=[Field("a", "buyer", "x"), Field("a", "terms", "y")])
        with self.assertRaises(SheetError) as ctx:
            sheets.expected(dup)
        self.assertEqual(ctx.exception.issues[0].code, "E_SHEET_INVALID")

    def test_no_number_no_banner(self):
        s = sample(number=None, banner=None)
        want = sheets.expected(s)
        self.assertNotIn("number", want)
        self.assertNotIn("banner", want)
        self.assertEqual(sheets.read_html(sheets.render_html(s, None)), want)


class LineEndsAndControlCharacters(unittest.TestCase):
    def test_windows_line_ends_round_trip(self):
        s = sample(fields=[Field("note", "terms", "first\r\nsecond\rthird")], notes=["a\r\nb"])
        want = sheets.expected(s)
        self.assertEqual(want["f:note"], "first\nsecond\nthird")
        self.assertEqual(want["n:0"], "a\nb")
        with temp_dir() as d:
            html_path, xlsx_path = sheets.write(s, demo_profile(), d, "note")  # no E_SHEET_READBACK
            self.assertEqual(sheets.read_xlsx(xlsx_path), want)
            self.assertEqual(sheets.read_html(html_path.read_text(encoding="utf-8")), want)

    def test_control_character_is_refused_naming_the_key(self):
        spots = {"f:note": dict(fields=[Field("note", "terms", "a\x0bb")]),
                 "t:lines:0:item": dict(tables=[Table("lines", "goods", [Column("item", "description")],
                                                      [{"item": "x\x00y"}])]),
                 "n:0": dict(notes=["bell\x07"])}
        for key, change in spots.items():
            s = sample(**change)
            for call in (lambda: sheets.expected(s), lambda: sheets.render_xlsx(Path("unused.xlsx"), s, None),
                         lambda: sheets.render_html(s, None)):
                with self.assertRaises(SheetError) as cm:
                    call()
                issue = cm.exception.issues[0]
                self.assertEqual((issue.code, issue.severity), ("E_SHEET_INVALID", "error"))
                self.assertIn(key, issue.message)
            with temp_dir() as d, self.assertRaises(SheetError):
                sheets.write(s, None, d, "bad")

    def test_tab_and_newline_are_allowed(self):
        s = sample(fields=[Field("note", "terms", "a\tb\nc")])
        with temp_dir() as d:
            sheets.write(s, None, d, "ok")


if __name__ == "__main__":
    unittest.main()
