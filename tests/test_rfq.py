"""The price request to a supplier (Plan 4, Task 5): what it asks, and what it must never carry."""
import contextlib
import io
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, demo_profile, run_cli, temp_dir

from caravan import cli, contacts, io_utf8, labels, shipment, sheets, sourcing

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
PROFORMA = DEMO / "proforma.json"
ROAD = {"rule": "CIP", "named_place": "Tashkent"}
ISSUE, NEEDED, REPLY = date(2026, 12, 14), date(2027, 1, 5), date(2026, 12, 18)

# one label per thing the request asks of the supplier (design 6.3)
ASK_LABELS = ["ask_price", "ask_vat", "ask_rule", "ask_place", "ask_moq", "ask_lead", "ask_payment",
              "ask_validity", "ask_origin", "ask_pcs_box", "ask_box_size", "ask_net_box", "ask_gross_box"]


def _supplier(**kw):
    fields = dict(id="sup-a", role="supplier", name="Örnek Dokuma Ltd.", address_lines=["Deneme Sk. 1", "Bursa"],
                  country="TR", contact_person="A. Kurmaca", email="satis@example.invalid", phone=None, tax_id=None)
    fields.update(kw)
    return contacts.Contact(**fields)


def _setup(d):
    """A shipment made from the demo proforma, so it knows the buyer and the sale prices."""
    return shipment.create(d, "DEMO-1", {"path": str(PROFORMA)}, "doc", {})


def _build(d, s, lines=(1, 2, 3), final=False, langs=("en",), **kw):
    args = dict(langs=list(langs), issue_date=ISSUE, needed_by=NEEDED, reply_by=REPLY, final=final)
    args.update(kw)
    return sourcing.build_request(d, s, _supplier(), list(lines), demo_profile(), **args)


def _everything(d, result):
    """All the text of both sheet files, as the read-back sees it, and the record file."""
    html = Path(result["html"]).read_text(encoding="utf-8")
    cells = " ".join(str(v) for v in sheets.read_xlsx(Path(result["xlsx"])).values() if v is not None)
    record = Path(result["record_file"]).read_text(encoding="utf-8")
    return html, cells, record


class Confidential(unittest.TestCase):
    def test_rfq_has_no_buyer_or_price(self):
        with temp_dir() as d:
            s = _setup(d)
            self.assertEqual(s.buyer.name, "Xayoliy Savdo MChJ")  # the shipment does know the buyer
            for final in (False, True):
                html, cells, record = _everything(d, _build(d, s, final=final, langs=("en", "tr")))
                for text in (html, cells, record):
                    self.assertNotIn("Xayoliy", text)
                    for price in ("11.90", "8.70", "9.05"):
                        self.assertNotIn(price, text)

    def test_rfq_carries_the_users_brand_not_caravan(self):
        with temp_dir() as d:
            html, _, _ = _everything(d, _build(d, _setup(d)))
            self.assertIn("Kurmaca Ev Tekstili", html)
            self.assertNotIn("Caravan", html)

    def test_supplier_must_be_a_supplier(self):
        with temp_dir() as d:
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.build_request(d, _setup(d), _supplier(role="forwarder"), [1], demo_profile(),
                                       langs=["en"], issue_date=ISSUE, needed_by=NEEDED, reply_by=REPLY, final=False)
            self.assertEqual(cm.exception.code, "E_RFQ_INVALID")


class Content(unittest.TestCase):
    def test_rfq_asks_every_item(self):
        with temp_dir() as d:
            html, _, _ = _everything(d, _build(d, _setup(d)))
            for key in ASK_LABELS:
                self.assertIn(labels.label(key, "en"), html, key)
            self.assertIn("Supplier&#x27;s works", html)  # the default basis place, as its label
            for key in ("hs_code", "qty", "unit"):
                self.assertIn(labels.label(key, "en"), html)

    def test_basis_and_dates_are_in_the_sheet(self):
        with temp_dir() as d:
            r = _build(d, _setup(d), basis_rule="FCA", basis_place="Bursa depot", currency_wanted="TRY")
            cells = sheets.read_html(Path(r["html"]).read_text(encoding="utf-8"))
            self.assertEqual(cells["f:basis_rule"], "FCA")
            self.assertEqual(cells["f:basis_place"], "Bursa depot")
            self.assertEqual(cells["f:currency"], "TRY")
            self.assertEqual(cells["f:needed_by"], "05.01.2027")
            self.assertEqual(cells["f:reply_by"], "18.12.2026")

    def test_hide_destination(self):
        with temp_dir() as d:
            s = _setup(d)
            shown = sheets.read_html(Path(_build(d, s)["html"]).read_text(encoding="utf-8"))
            self.assertEqual(shown["f:destination"], "UZ")
            hidden = _build(d, s, show_destination=False)
            html = Path(hidden["html"]).read_text(encoding="utf-8")
            self.assertNotIn("f:destination", sheets.read_html(html))
            self.assertNotIn(labels.label("rfq_destination", "en"), html)

    def test_ru_labels(self):
        with temp_dir() as d:
            html, _, _ = _everything(d, _build(d, _setup(d), langs=("ru",)))
            for key in ["rfq"] + ASK_LABELS:
                self.assertIn(labels.label(key, "ru"), html, key)

    def test_tr_and_en_side_by_side(self):
        with temp_dir() as d:
            html, _, _ = _everything(d, _build(d, _setup(d), langs=("tr", "en")))
            self.assertIn(labels.bilingual("ask_price", ["tr", "en"]).replace("'", "&#x27;"), html)

    def test_every_new_label_has_en_tr_ru(self):
        for key in ["rfq", "rfq_to", "rfq_destination", "rfq_ask", "rfq_item", "rfq_answer", "rfq_note_vat",
                    "supplier_works", "needed_by", "reply_by", "basis_rule", "basis_place", "specification"] + ASK_LABELS:
            for lang in ("en", "tr", "ru"):
                self.assertTrue(labels.label(key, lang).strip(), (key, lang))

    def test_only_chosen_lines(self):
        with temp_dir() as d:
            s = _setup(d)
            r = _build(d, s, lines=(1, 3), specs={1: "Pre-washed, 200 TC"})
            cells = sheets.read_html(Path(r["html"]).read_text(encoding="utf-8"))
            self.assertEqual(cells["t:goods:0:description"], s.lines[0].description)
            self.assertEqual(cells["t:goods:1:description"], s.lines[2].description)
            self.assertNotIn("t:goods:2:description", cells)
            self.assertEqual(cells["t:goods:0:spec"], "Pre-washed, 200 TC")
            self.assertIsNone(cells["t:goods:1:spec"])
            self.assertNotIn(s.lines[1].description, Path(r["html"]).read_text(encoding="utf-8"))
            self.assertEqual(r["request"]["lines"], [1, 3])

    def test_bad_lines_are_refused(self):
        with temp_dir() as d:
            s = _setup(d)
            for lines in ([], [9], [1, 1]):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    _build(d, s, lines=lines)
                self.assertEqual(cm.exception.code, "E_RFQ_INVALID")

    def test_record_keeps_what_task_7_reads(self):
        with temp_dir() as d:
            r = _build(d, _setup(d), lines=(2,), basis_place=None)
            rec = io_utf8.read_json(Path(r["record_file"]))
            self.assertEqual((rec["supplier"], rec["lines"], rec["needed_by"], rec["reply_by"]),
                             ("sup-a", [2], "2027-01-05", "2026-12-18"))
            self.assertEqual((rec["basis_rule"], rec["basis_place"]), ("EXW", None))
            self.assertEqual(rec["shipment"], "DEMO-1")


class Numbering(unittest.TestCase):
    def test_final_numbered_and_stable(self):
        with temp_dir() as d:
            s = _setup(d)
            first = _build(d, s, final=True)
            self.assertEqual(first["number"], "RFQ-2026-0001")
            self.assertEqual(first["request"]["id"], "RFQ-2026-0001")
            self.assertEqual(Path(first["html"]).name, "rfq_RFQ-2026-0001.html")
            self.assertEqual(Path(first["xlsx"]).name, "rfq_RFQ-2026-0001.xlsx")
            self.assertEqual(Path(first["record_file"]).name, "RFQ-2026-0001.json")
            self.assertEqual(Path(first["record_file"]).parent.name, "rfq")
            again = _build(d, s, final=True, issue_date=date(2026, 12, 15))  # another day, same content
            self.assertEqual(again["number"], "RFQ-2026-0001")
            cells = sheets.read_html(Path(first["html"]).read_text(encoding="utf-8"))
            self.assertEqual(cells["number"], "RFQ-2026-0001")
            self.assertNotIn("banner", cells)

    def test_a_second_request_gets_the_next_number(self):
        with temp_dir() as d:
            s = _setup(d)
            _build(d, s, lines=(1,), final=True)
            self.assertEqual(_build(d, s, lines=(2,), final=True)["number"], "RFQ-2026-0002")

    def test_changed_content_under_a_number_is_refused(self):
        with temp_dir() as d:
            s = _setup(d)
            _build(d, s, final=True)
            with self.assertRaises(sourcing.SourcingError) as cm:
                _build(d, s, final=True, needed_by=date(2027, 1, 9))
            self.assertEqual(cm.exception.code, "E_RFQ_CHANGED")

    def test_draft_unnumbered(self):
        with temp_dir() as d:
            r = _build(d, _setup(d))
            self.assertIsNone(r["number"])
            self.assertEqual(r["request"]["id"], "draft-sup-a")
            self.assertEqual(Path(r["html"]).name, "rfq_draft-sup-a.html")
            cells = sheets.read_html(Path(r["html"]).read_text(encoding="utf-8"))
            self.assertNotIn("number", cells)
            self.assertEqual(cells["banner"], labels.label("draft", "en"))
            self.assertFalse((Path(d) / "numbers.json").exists() and "RFQ" in (Path(d) / "numbers.json").read_text())

    def test_files_stay_in_the_shipment_folder(self):
        with temp_dir() as d:
            s = _setup(d)
            r = _build(d, s, final=True)
            folder = shipment.folder(d, s.id).resolve()
            for key in ("html", "xlsx", "record_file"):
                self.assertTrue(Path(r[key]).resolve().is_relative_to(folder) if hasattr(Path, "is_relative_to")
                                else str(Path(r[key]).resolve()).startswith(str(folder)), key)
            self.assertEqual(Path(r["html"]).parent.name, "sheets")
            self.assertFalse((Path(d) / "documents").exists())


class Cli(unittest.TestCase):
    def _data(self, d):
        shutil.copy(DEMO / "company.json", d / "company.json")
        contacts.add(d, _supplier())
        _setup(d)

    def test_rfq_build_draft_and_final(self):
        with temp_dir() as d:
            self._data(d)
            base = ["rfq", "build", "--data", d, "--shipment", "DEMO-1", "--supplier", "sup-a", "--lines", "1,2",
                    "--lang", "tr,en", "--needed-by", "2027-01-05", "--reply-by", "2026-12-18",
                    "--date", "2026-12-14"]
            draft = run_cli(*base)
            self.assertEqual(draft.code, 0, draft.stderr)
            self.assertIsNone(draft.json["number"])
            final = run_cli(*base, "--final", "--hide-destination", "--currency", "TRY", "--basis", "FCA",
                            "--basis-place", "Bursa depot")
            self.assertEqual(final.code, 0, final.json)
            self.assertEqual(final.json["number"], "RFQ-2026-0001")
            self.assertTrue(Path(final.json["html"]).is_file())
            rec = io_utf8.read_json(Path(final.json["record_file"]))
            self.assertEqual((rec["basis_rule"], rec["currency_wanted"], rec["show_destination"]), ("FCA", "TRY", False))

    def test_unknown_supplier_blocks_with_exit_2(self):
        with temp_dir() as d:
            self._data(d)
            r = run_cli("rfq", "build", "--data", d, "--shipment", "DEMO-1", "--supplier", "nobody", "--lines", "1",
                        "--needed-by", "2027-01-05", "--reply-by", "2026-12-18", "--date", "2026-12-14")
            self.assertEqual(r.code, 2)
            self.assertEqual(r.json["errors"][0]["code"], "E_CONTACT_NOT_FOUND")
            self.assertFalse((shipment.folder(d, "DEMO-1") / "rfq").exists())

    def test_folder_with_turkish_letters_and_a_space(self):
        with temp_dir() as d:
            data = d / "Çalışma Klasörü"
            data.mkdir()
            self._data(data)
            r = run_cli("rfq", "build", "--data", data, "--shipment", "DEMO-1", "--supplier", "sup-a",
                        "--lines", "1", "--needed-by", "2027-01-05", "--reply-by", "2026-12-18",
                        "--date", "2026-12-14", "--final")
            self.assertEqual(r.code, 0, r.json)

    def test_in_process_main(self):
        with temp_dir() as d:
            self._data(d)
            with contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["rfq", "build", "--data", str(d), "--shipment", "DEMO-1", "--supplier", "sup-a",
                                 "--lines", "3", "--needed-by", "2027-01-05", "--reply-by", "2026-12-18",
                                 "--date", "2026-12-14"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
