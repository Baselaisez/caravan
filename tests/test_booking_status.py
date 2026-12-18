"""The booking data sheet and the status log (Plan 4, Task 12). The golden figures come from the golden world of Tasks 7-11:
shipper the demo company, consignee "Xayoliy Savdo MChJ", three pickups (ready 2026-12-28, 2027-01-03, 2026-12-24 from the
order date 2026-12-14), freight prepaid under CIP, 210 packages, 3688 kg gross, 3480 kg net."""
import contextlib
import dataclasses
import io
import json
import shutil
import threading
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import demo_profile, temp_dir
from tests.test_freight_award import _award
from tests.test_freight_compare import SID, _world
from tests.test_sourcing_compare import DEMO, ORDER

from caravan import cli, contacts, labels, shipment, sheets, sourcing, statuslog, transport
from caravan.docmodel import Party
from caravan.lock import FileLock
from caravan.render_html import dmy
from caravan.statuslog import Entry

ISSUE = date(2026, 12, 14)
LOG_SID = "LOG-1"


# ------------------------------------------------------------------ the booking sheet
def _booked_world(d):
    w = _world(d)
    _award(w)
    return w


def _sheet(d, s=None, freight_award="read", supplier_award="read", langs=("en",), **kw):
    s = s or shipment.load(d, SID)
    if supplier_award == "read":
        supplier_award = shipment.load_award(d, SID)
    if freight_award == "read":
        freight_award = shipment.load_freight_award(d, SID)
    current, superseded = sourcing.current_replies(d, SID)
    kw.setdefault("order_date", ORDER)
    kw.setdefault("references", transport.document_references(s)[0])
    return transport.booking_sheet(s, demo_profile(), supplier_award, freight_award, contacts.load(d),
                                   current + superseded, list(langs), ISSUE, **kw)


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _code(testcase, call, error=transport.TransportError):
    with testcase.assertRaises(error) as cm:
        call()
    return cm.exception.code


class Golden(unittest.TestCase):
    def test_golden_booking_sheet(self):
        with temp_dir() as d:
            _booked_world(d)
            sheet = _sheet(d)
            cells = sheets.expected(sheet)
            found = contacts.load(d)
            self.assertIsNone(sheet.number)
            self.assertEqual(sheet.banner, "booking_data_not_a_booking")
            self.assertTrue(cells["f:shipper"].startswith("Kurmaca Ev Tekstili A.Ş."))
            self.assertIn("Xayoliy Savdo MChJ", cells["f:consignee"])
            self.assertIn(found["fwd-x"].name, cells["f:forwarder"])
            self.assertEqual(cells["f:freight"], labels.label("bk_prepaid", "en"))
            self.assertEqual(cells["f:terms"], "CIP Tashkent, UZ")
            self.assertEqual((cells["f:packages"], cells["f:gross"], cells["f:net"]), ("210", "3688", "3480"))
            self.assertEqual(cells["f:quote_ref"], "draft-fwd-x-FTL_1")
            self.assertIn("demo-proforma", cells["f:references"])
            self.assertIsNone(cells["f:notify"])
            self.assertIsNone(cells["f:marks"])
            names = [found[x].name for x in ("sup-a", "sup-d", "sup-e")]
            ready = ["2026-12-28", "2027-01-03", "2026-12-24"]
            for i, (name, day) in enumerate(zip(names, ready)):
                self.assertEqual(cells["t:pickups:%d:pickup" % i], name)
                self.assertEqual(cells["t:pickups:%d:ready" % i], dmy(day))
                self.assertIn("Bursa", cells["t:pickups:%d:address" % i])
            self.assertNotIn("t:pickups:3:pickup", cells)
            self.assertEqual(cells["t:cargo:0:hs_code"], "630221")
            self.assertEqual([cells["t:cargo:%d:boxes" % i] for i in range(3)], ["120", "40", "50"])
            self.assertEqual([cells["t:cargo:%d:gross" % i] for i in range(3)], ["2040", "768", "880"])
            self.assertEqual(cells["t:cargo:0:cbm"], shipment.load(d, SID).lines[0].cbm)
            self.assertIsNotNone(cells["t:cargo:0:cbm"])

    def test_no_price_in_the_sheet(self):
        with temp_dir() as d:
            _booked_world(d)
            html = sheets.render_html(_sheet(d), demo_profile())
            for price in ("11.90", "8.70", "9.05", "14,280", "14280", "6,960", "5,430", "1,320", "1050.00", "27,990"):
                self.assertNotIn(price, html)

    def test_collect_when_the_rule_leaves_carriage_to_the_buyer(self):
        with temp_dir() as d:
            _booked_world(d)
            s = dataclasses.replace(shipment.load(d, SID), rule="FCA")
            self.assertEqual(sheets.expected(_sheet(d, s))["f:freight"], labels.label("bk_collect", "en"))

    def test_two_languages(self):
        with temp_dir() as d:
            _booked_world(d)
            sheet = _sheet(d, langs=("tr", "en"))
            self.assertEqual(sheet.langs, ["tr", "en"])
            cells = sheets.expected(sheet)
            self.assertEqual(cells["f:freight"], labels.bilingual("bk_prepaid", ["tr", "en"]))
            self.assertEqual(cells["banner"], labels.bilingual("booking_data_not_a_booking", ["tr", "en"]))

    def test_notify_and_marks(self):
        with temp_dir() as d:
            _booked_world(d)
            notify = Party("Bildirim Savdo MChJ", ["Samarkand"], "UZ")
            cells = sheets.expected(_sheet(d, notify=notify, marks="DEMO-1 / 1-210\nMADE IN TR"))
            self.assertIn("Bildirim Savdo MChJ", cells["f:notify"])
            self.assertEqual(cells["f:marks"], "DEMO-1 / 1-210\nMADE IN TR")

    def test_a_missing_buyer_is_to_confirm_never_blank(self):
        with temp_dir() as d:
            _booked_world(d)
            s = dataclasses.replace(shipment.load(d, SID), buyer=None)
            sheet = _sheet(d, s)
            self.assertEqual(sheets.expected(sheet)["f:consignee"], labels.label("frq_to_confirm", "en"))
            self.assertIn("consignee", transport.to_confirm(sheet))

    def test_unknown_figures_are_to_confirm_not_zero(self):
        with temp_dir() as d:
            _booked_world(d)
            s = shipment.load(d, SID)
            lines = [dataclasses.replace(ln, boxes=0, gross_kg=None, cbm=None) if ln.no == 1 else ln for ln in s.lines]
            cells = sheets.expected(_sheet(d, dataclasses.replace(s, lines=lines)))
            to_confirm = labels.label("frq_to_confirm", "en")
            self.assertEqual((cells["f:packages"], cells["f:gross"]), (to_confirm, to_confirm))
            self.assertIsNone(cells["t:cargo:0:boxes"])
            self.assertIsNone(cells["t:cargo:0:gross"])
            self.assertIsNone(cells["t:cargo:0:cbm"])

    def test_no_supplier_award_leaves_the_pickups_to_confirm(self):
        with temp_dir() as d:
            _booked_world(d)
            cells = sheets.expected(_sheet(d, supplier_award=None))
            self.assertEqual(cells["t:pickups:0:ready"], labels.label("frq_to_confirm", "en"))


class Refusals(unittest.TestCase):
    def test_booking_needs_freight_award(self):
        with temp_dir() as d:
            _world(d)  # no freight award
            self.assertIsNone(shipment.load_freight_award(d, SID))
            self.assertEqual(_code(self, lambda: _sheet(d)), "E_NO_FREIGHT_AWARD")

    def test_cli_without_a_freight_award_writes_nothing(self):
        with temp_dir() as d:
            _world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(["shipment", "booking", "--data", str(d), "--id", SID, "--date", "2026-12-14",
                              "--order-date", "2026-12-14"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_NO_FREIGHT_AWARD"), out)
            self.assertFalse((shipment.folder(d, SID) / "sheets" / "booking.html").exists())
            self.assertFalse((shipment.folder(d, SID) / "sheets" / "booking.xlsx").exists())

    def test_a_shipment_that_is_not_there_makes_no_folder(self):
        with temp_dir() as d:
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(["shipment", "booking", "--data", str(d), "--id", "NOPE", "--date", "2026-12-14",
                              "--order-date", "2026-12-14"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"), out)
            self.assertFalse((d / "shipments" / "NOPE").exists())

    def test_a_mode_the_freight_does_not_cover(self):
        with temp_dir() as d:
            _booked_world(d)
            s = dataclasses.replace(shipment.load(d, SID), mode="air")
            self.assertEqual(_code(self, lambda: _sheet(d, s)), "E_MODE_NOT_COVERED")

    def test_text_with_a_lone_surrogate_or_a_control_character_is_refused(self):
        with temp_dir() as d:
            _booked_world(d)
            for bad in ("ab\ud800cd", "tab\x07bell", "nul\x00", "￾"):
                self.assertEqual(_code(self, lambda: _sheet(d, marks=bad)), "E_BOOKING_INVALID", repr(bad))
                self.assertEqual(_code(self, lambda: _sheet(d, notify=Party(bad, ["x"], "UZ"))), "E_BOOKING_INVALID",
                                 repr(bad))
            self.assertEqual(_code(self, lambda: _sheet(d, marks="   ")), "E_BOOKING_INVALID")
            self.assertEqual(_code(self, lambda: _sheet(d, marks=5)), "E_BOOKING_INVALID")

    def test_stored_text_with_a_lone_surrogate_is_a_coded_refusal_not_a_crash(self):
        with temp_dir() as d:
            _booked_world(d)
            s = dataclasses.replace(shipment.load(d, SID), named_place="Tash\ud800kent")
            self.assertEqual(_code(self, lambda: _sheet(d, s)), "E_SHEET_INVALID")

    def test_a_corrupt_stored_volume_is_a_coded_refusal(self):
        with temp_dir() as d:
            _booked_world(d)
            s = shipment.load(d, SID)
            lines = [dataclasses.replace(ln, cbm="not-a-number") if ln.no == 1 else ln for ln in s.lines]
            self.assertEqual(_code(self, lambda: _sheet(d, dataclasses.replace(s, lines=lines))), "E_BOOKING_INVALID")

    def test_bad_dates_are_refused(self):
        with temp_dir() as d:
            _booked_world(d)
            s, sa, fa = shipment.load(d, SID), shipment.load_award(d, SID), shipment.load_freight_award(d, SID)
            current, superseded = sourcing.current_replies(d, SID)
            for bad in ("2026-13-01", "20261214", "2026-12-1", "２０２６-12-14", None, 20261214):
                self.assertEqual(_code(self, lambda: transport.booking_sheet(
                    s, demo_profile(), sa, fa, contacts.load(d), current + superseded, ["en"], bad)),
                    "E_BOOKING_INVALID", repr(bad))

    def test_the_party_reader(self):
        party = transport.party_from_dict({"name": "A Co", "address_lines": ["x", "y"], "country": "UZ"})
        self.assertEqual((party.name, party.address_lines, party.country, party.tax_id), ("A Co", ["x", "y"], "UZ", None))
        for bad in ({"address_lines": [], "country": "UZ"}, {"name": "A", "country": ""}, {"name": "A", "country": "UZ",
                     "address_lines": "x"}, {"name": "A", "country": "UZ", "extra": 1}, ["name"], {"name": 5, "country": "UZ"},
                    {"name": "A", "country": "UZ", "tax_id": 7}, {"name": "A\ud800", "country": "UZ"}):
            self.assertEqual(_code(self, lambda: transport.party_from_dict(bad)), "E_BOOKING_INVALID", repr(bad))


class BookingCli(unittest.TestCase):
    def _argv(self, d, *extra):
        return ["shipment", "booking", "--data", str(d), "--id", SID, "--date", "2026-12-14", "--order-date",
                "2026-12-14"] + list(extra)

    def test_both_files_are_written_and_read_back(self):
        with temp_dir() as d:
            _booked_world(d)
            for no in (1, 2, 3):  # a line without a package kind says "to confirm" (Task 13); here all are known
                shipment.update(d, SID, lambda x, no=no: shipment.set_package_kind(x, no, "cartons"))
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(self._argv(d, "--lang", "tr,en", "--marks", "DEMO-1 / 1-210"))
            self.assertEqual(code, 0, out)
            base = shipment.folder(d, SID) / "sheets"
            self.assertEqual(Path(out["html"]), base / "booking.html")
            self.assertEqual(Path(out["xlsx"]), base / "booking.xlsx")
            html = sheets.read_html(Path(out["html"]).read_text(encoding="utf-8"))
            workbook = sheets.read_xlsx(Path(out["xlsx"]))
            self.assertEqual(html, workbook)
            self.assertEqual(html["f:marks"], "DEMO-1 / 1-210")
            self.assertEqual(html["f:freight"], labels.bilingual("bk_prepaid", ["tr", "en"]))
            self.assertFalse((d / "documents").exists())  # nothing buyer-facing
            self.assertEqual(out["warnings"], [])

    def test_notify_file(self):
        with temp_dir() as d:
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            f = d / "notify.json"
            f.write_text(json.dumps({"name": "Bildirim Savdo MChJ", "address_lines": ["Samarkand"], "country": "UZ"}),
                         encoding="utf-8")
            code, out = _cli(self._argv(d, "--notify-file", str(f)))
            self.assertEqual(code, 0, out)
            cells = sheets.read_html(Path(out["html"]).read_text(encoding="utf-8"))
            self.assertIn("Bildirim Savdo MChJ", cells["f:notify"])
            f.write_text("{not json", encoding="utf-8")
            code, out = _cli(self._argv(d, "--notify-file", str(f)))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), out)
            f.write_text(json.dumps({"name": "A", "country": "UZ", "extra": 1}), encoding="utf-8")
            code, out = _cli(self._argv(d, "--notify-file", str(f)))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BOOKING_INVALID"), out)

    def test_a_refusal_leaves_the_earlier_files_as_they_were(self):
        with temp_dir() as d:
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(self._argv(d))
            self.assertEqual(code, 0, out)
            before = Path(out["html"]).read_bytes()
            code, out = _cli(self._argv(d, "--marks", "bad\x07mark"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_BOOKING_INVALID"), out)
            self.assertEqual((shipment.folder(d, SID) / "sheets" / "booking.html").read_bytes(), before)

    def test_warnings_for_what_is_still_to_confirm(self):
        with temp_dir() as d:
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            shipment.update(d, SID, lambda s: dataclasses.replace(s, buyer=None))
            code, out = _cli(self._argv(d))
            self.assertEqual(code, 0, out)
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_BOOKING_INCOMPLETE"])
            self.assertIn("consignee", out["warnings"][0]["message"])

    def test_a_stale_supplier_award_warns(self):
        with temp_dir() as d:
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            shipment.update(d, SID, lambda s: dataclasses.replace(s, lines=[
                dataclasses.replace(ln, qty=ln.qty + 1) if ln.no == 1 else ln for ln in s.lines]))
            code, out = _cli(self._argv(d))
            self.assertEqual(code, 0, out)
            self.assertIn("W_AWARD_STALE", [w["code"] for w in out["warnings"]])

    def test_a_folder_with_turkish_letters_and_a_space(self):
        with temp_dir() as base:
            d = base / "Çalışma Klasörü"
            d.mkdir()
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(self._argv(d))
            self.assertEqual(code, 0, out)
            self.assertEqual(sheets.read_html(Path(out["html"]).read_text(encoding="utf-8")),
                             sheets.read_xlsx(Path(out["xlsx"])))

    def test_everything_runs_under_the_folder_lock(self):
        with temp_dir() as d:
            _booked_world(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            lock_file = shipment.folder(d, SID) / ".lock.lock"
            seen, patched = [], []
            for owner, name in ((shipment, "load"), (shipment, "load_award"), (shipment, "load_freight_award"),
                                (sourcing, "current_replies"), (contacts, "load"), (sheets, "write")):
                real = getattr(owner, name)

                def spy(*a, _real=real, **k):
                    seen.append(lock_file.exists())
                    return _real(*a, **k)
                setattr(owner, name, spy)
                patched.append((owner, name, real))
            try:
                code, out = _cli(self._argv(d))
            finally:
                for owner, name, real in patched:
                    setattr(owner, name, real)
            self.assertEqual(code, 0, out)
            self.assertTrue(len(seen) >= 6 and all(seen), seen)
            with FileLock(shipment.folder(d, SID) / ".lock", timeout=0.2):  # let go again
                pass


# ------------------------------------------------------------------ the status log
def _lines_source():
    return {"currency": "USD", "rule": "CIP", "named_place": "Tashkent", "mode": "road", "origin_country": "TR",
            "destination": "UZ", "shipment_date": "2026-12-14", "promised_date": "2027-01-20",
            "lines": [{"description": "Bed linen", "qty": "10"}]}


def _log_shipment(d, sid=LOG_SID, **header):
    source = _lines_source()
    source.update(header)
    return shipment.create(d, sid, source, "lines", {})


def _add(d, event, on, sid=LOG_SID, **kw):
    return statuslog.add(d, sid, event, date.fromisoformat(on), **kw)


def _view(d, as_of, sid=LOG_SID, promised="2027-01-20"):
    return statuslog.view(statuslog.load(d, sid), None if promised is None else date.fromisoformat(promised),
                          date.fromisoformat(as_of))


def _codes(view):
    return [i.code for i in view["issues"]]


def _log_path(d, sid=LOG_SID):
    return shipment.folder(d, sid) / "status.jsonl"


class Stages(unittest.TestCase):
    def test_the_stages(self):
        self.assertEqual(transport.STAGES, ("booked", "picked_up", "export_cleared", "departed", "border_crossed",
                                            "arrived", "import_cleared", "delivered"))
        self.assertIs(transport.STAGES, statuslog.STAGES)

    def test_every_new_label_has_all_three_languages(self):
        for key in ("booking_data", "booking_data_not_a_booking", "bk_shipper", "bk_consignee", "bk_notify", "bk_terms",
                    "bk_freight", "bk_prepaid", "bk_collect", "bk_marks", "bk_references", "bk_quote_ref", "bk_contact",
                    "bk_cargo"):
            for lang in ("en", "tr", "ru"):
                self.assertTrue(labels.label(key, lang).strip(), (key, lang))
        self.assertIn("NOT A BOOKING", labels.label("booking_data_not_a_booking", "en"))


class Adding(unittest.TestCase):
    def test_ids_count_up_and_the_entry_is_returned(self):
        with temp_dir() as d:
            _log_shipment(d)
            first = _add(d, "booked", "2026-12-14", ref="BK-1")
            second = _add(d, "picked_up", "2026-12-28", place="Bursa", note="first of three")
            self.assertEqual((first.id, first.event, first.on, first.ref, first.cancels), (1, "booked", "2026-12-14", "BK-1", None))
            self.assertEqual((second.id, second.place, second.note), (2, "Bursa", "first of three"))
            self.assertEqual([e.id for e in statuslog.load(d, LOG_SID)], [1, 2])

    def test_the_file_is_utf8_lines_in_the_shipment_folder(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "other", "2026-12-15", place="İstanbul", note="Çıkış belgesi bekleniyor")
            raw = _log_path(d).read_bytes()
            self.assertTrue(raw.endswith(b"\n"))
            rec = json.loads(raw.decode("utf-8"))
            self.assertEqual((rec["place"], rec["note"]), ("İstanbul", "Çıkış belgesi bekleniyor"))

    def test_log_append_only(self):
        with temp_dir() as d:
            _log_shipment(d)
            before = b""
            for event, on, extra in (("booked", "2026-12-14", {}), ("picked_up", "2026-12-28", {"place": "Bursa"}),
                                     ("picked_up", "2026-12-29", {"cancels": None}), ("cancel", "2026-12-30", {"cancels": 3}),
                                     ("other", "2026-12-31", {"note": "x"})):
                _add(d, event, on, **extra)
                after = _log_path(d).read_bytes()
                self.assertTrue(after.startswith(before), "earlier entries were rewritten")
                self.assertGreater(len(after), len(before))
                before = after
            self.assertEqual(len(before.decode("utf-8").splitlines()), 5)

    def test_a_refused_entry_changes_nothing(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            before = _log_path(d).read_bytes()
            for event, on, kw in (("teleported", "2026-12-15", {}), ("booked", "2026-13-15", {}),
                                  ("booked", "20261215", {}), ("booked", "2026-12-1", {}),
                                  ("booked", "２０２６-12-15", {}), ("booked", None, {}), ("booked", 5, {}),
                                  ("booked", "2026-12-15", {"place": "  "}), ("booked", "2026-12-15", {"note": "a\x07b"}),
                                  ("booked", "2026-12-15", {"ref": "a\nb"}), ("booked", "2026-12-15", {"place": "x\ud800"}),
                                  ("booked", "2026-12-15", {"note": 5}), ("booked", "2026-12-15", {"cancels": 1}),
                                  ("cancel", "2026-12-15", {}), ("cancel", "2026-12-15", {"cancels": 9}),
                                  ("cancel", "2026-12-15", {"cancels": 0}), ("cancel", "2026-12-15", {"cancels": True}),
                                  ("cancel", "2026-12-15", {"cancels": "1"}), (None, "2026-12-15", {}),
                                  ("booked", "2026-12-15", {"place": "x" * 501})):
                with self.assertRaises(statuslog.StatusError, msg=(event, on, kw)) as cm:
                    statuslog.add(d, LOG_SID, event, on, **kw)
                self.assertEqual(cm.exception.code, "E_LOG_INVALID", (event, on, kw))
            self.assertEqual(_log_path(d).read_bytes(), before)

    def test_a_date_and_time_is_not_a_date(self):
        from datetime import datetime
        with temp_dir() as d:
            _log_shipment(d)
            with self.assertRaises(statuslog.StatusError):
                statuslog.add(d, LOG_SID, "booked", datetime(2026, 12, 14, 9, 0))
            self.assertFalse(_log_path(d).exists())

    def test_a_date_as_text_is_accepted(self):
        with temp_dir() as d:
            _log_shipment(d)
            self.assertEqual(statuslog.add(d, LOG_SID, "booked", "2026-12-14").on, "2026-12-14")

    def test_a_shipment_that_is_not_there_makes_no_folder(self):
        with temp_dir() as d:
            with self.assertRaises(shipment.ShipmentError) as cm:
                _add(d, "booked", "2026-12-14", sid="NOPE")
            self.assertEqual(cm.exception.code, "E_SHIPMENT_NOT_FOUND")
            self.assertFalse((d / "shipments" / "NOPE").exists())
            with self.assertRaises(shipment.ShipmentError):
                statuslog.load(d, "NOPE")
            self.assertFalse((d / "shipments" / "NOPE").exists())

    def test_a_bad_shipment_id_is_refused(self):
        with temp_dir() as d:
            with self.assertRaises(shipment.ShipmentError):
                _add(d, "booked", "2026-12-14", sid="../x")

    def test_reading_and_appending_hold_the_lock(self):
        with temp_dir() as d:
            _log_shipment(d)
            lock_file = shipment.folder(d, LOG_SID) / ".lock.lock"
            seen = []
            real = statuslog.load

            def spy(*a, **k):
                seen.append(lock_file.exists())
                return real(*a, **k)
            statuslog.load = spy
            try:
                _add(d, "booked", "2026-12-14")
            finally:
                statuslog.load = real
            self.assertTrue(seen and all(seen), seen)

    def test_two_writers_at_once_get_two_ids(self):
        with temp_dir() as d:
            _log_shipment(d)
            errors = []

            def work(n):
                try:
                    _add(d, "other", "2026-12-15", note="n%d" % n)
                except Exception as exc:  # pragma: no cover - the test reports it
                    errors.append(exc)
            threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual(sorted(e.id for e in statuslog.load(d, LOG_SID)), [1, 2, 3, 4, 5, 6])
            self.assertEqual(len(_log_path(d).read_text(encoding="utf-8").splitlines()), 6)


class Cancelling(unittest.TestCase):
    def test_cancel_entry_ignored(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            _add(d, "picked_up", "2027-03-01", place="Bursa")  # a wrong date, far in the future
            before = _view(d, "2026-12-30")
            self.assertEqual(_codes(before), ["W_STATUS_FUTURE"])
            _add(d, "cancel", "2026-12-29", cancels=2, note="wrong date")
            _add(d, "picked_up", "2026-12-28", place="Bursa")
            after = _view(d, "2026-12-30")
            self.assertEqual(_codes(after), [])
            self.assertEqual((after["latest"].id, after["latest"].event), (4, "picked_up"))
            self.assertEqual(after["days_since"], 2)
            shown = {e["id"]: e for e in after["entries"]}
            self.assertEqual(sorted(shown), [1, 2, 3, 4])  # the history keeps every entry
            self.assertTrue(shown[2]["cancelled"])
            self.assertFalse(shown[1]["cancelled"] or shown[4]["cancelled"])

    def test_cancel_rules(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            _add(d, "cancel", "2026-12-15", cancels=1)
            for target in (1, 2, 3):  # already cancelled, a cancel entry, not yet recorded
                with self.assertRaises(statuslog.StatusError) as cm:
                    _add(d, "cancel", "2026-12-16", cancels=target)
                self.assertEqual(cm.exception.code, "E_LOG_INVALID", target)
            self.assertEqual(len(statuslog.load(d, LOG_SID)), 2)

    def test_a_cancel_is_not_the_latest_status(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            _add(d, "cancel", "2026-12-20", cancels=1)
            view = _view(d, "2026-12-21")
            self.assertIsNone(view["latest"])
            self.assertIsNone(view["days_since"])


class Viewing(unittest.TestCase):
    def test_latest_and_days_since(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            _add(d, "picked_up", "2026-12-28", place="Bursa")
            view = _view(d, "2026-12-30")
            self.assertEqual((view["latest"].event, view["days_since"], view["promised"]), ("picked_up", 2, "2027-01-20"))
            self.assertEqual(_codes(view), [])

    def test_empty_log(self):
        with temp_dir() as d:
            _log_shipment(d)
            view = _view(d, "2026-12-30")
            self.assertEqual((view["latest"], view["days_since"], view["entries"]), (None, None, []))
            self.assertEqual(_codes(view), [])

    def test_log_late(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "departed", "2026-12-30")
            self.assertEqual(_codes(_view(d, "2027-01-20")), [])  # on the day is not late
            late = _view(d, "2027-01-21")
            self.assertEqual(_codes(late), ["W_SHIPMENT_LATE"])
            self.assertEqual(late["issues"][0].severity, "warning")
            _add(d, "delivered", "2027-01-19")
            self.assertEqual(_codes(_view(d, "2027-01-21")), [])  # delivered: not late
            self.assertEqual(_codes(_view(d, "2027-01-21", promised=None)), [])  # no promise, no lateness

    def test_a_cancelled_delivery_does_not_count(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "delivered", "2027-01-10")
            _add(d, "cancel", "2027-01-11", cancels=1)
            self.assertEqual(_codes(_view(d, "2027-01-25")), ["W_SHIPMENT_LATE"])

    def test_log_order(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "picked_up", "2026-12-20")
            _add(d, "delivered", "2026-12-10")  # delivered before it was picked up
            view = _view(d, "2026-12-30")
            self.assertEqual(_codes(view), ["W_STATUS_ORDER"])
            self.assertEqual(view["issues"][0].line, 2)

    def test_log_order_when_the_earlier_stage_is_recorded_last(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "delivered", "2027-01-10")
            _add(d, "picked_up", "2027-01-12")
            self.assertEqual(_codes(_view(d, "2027-01-30", promised=None)), ["W_STATUS_ORDER"])

    def test_the_right_order_and_equal_dates_do_not_warn(self):
        with temp_dir() as d:
            _log_shipment(d)
            for event, on in (("booked", "2026-12-14"), ("picked_up", "2026-12-28"), ("picked_up", "2026-12-29"),
                              ("export_cleared", "2026-12-29"), ("departed", "2026-12-30"),
                              ("other", "2026-12-14"), ("arrived", "2027-01-10")):
                _add(d, event, on)
            self.assertEqual(_codes(_view(d, "2027-01-11")), [])

    def test_log_future(self):
        with temp_dir() as d:
            _log_shipment(d)
            _add(d, "booked", "2026-12-14")
            _add(d, "picked_up", "2026-12-28")
            view = _view(d, "2026-12-20")
            self.assertEqual(_codes(view), ["W_STATUS_FUTURE"])
            self.assertEqual(view["issues"][0].line, 2)
            self.assertEqual((view["latest"].event, view["days_since"]), ("booked", 6))  # a future entry is not "latest"
            self.assertEqual(_codes(_view(d, "2026-12-28")), [])  # on the day is not future

    def test_dates_for_view_are_checked(self):
        with self.assertRaises(statuslog.StatusError) as cm:
            statuslog.view([], 5, date(2026, 12, 20))
        self.assertEqual(cm.exception.code, "E_LOG_INVALID")
        with self.assertRaises(statuslog.StatusError):
            statuslog.view([], None, "2026-12-20x")
        self.assertEqual(statuslog.view([], "2027-01-20", "2026-12-20")["promised"], "2027-01-20")

    def test_view_works_on_entries_it_is_given(self):
        entries = [Entry(1, "booked", "2026-12-14", None, None, None, None),
                   Entry(2, "delivered", "2027-01-05", "Tashkent", None, "CMR 7", None)]
        view = statuslog.view(entries, date(2027, 1, 20), date(2027, 1, 6))
        self.assertEqual((view["latest"].event, view["days_since"], _codes(view)), ("delivered", 1, []))


class Corrupt(unittest.TestCase):
    def test_a_damaged_file_is_a_coded_error_not_a_crash(self):
        bad_lines = ["not json", "[]", '{"id": 1}', json.dumps({"id": 1, "event": "booked", "on": "2026-02-30", "place": None,
                     "note": None, "ref": None, "cancels": None}),
                     json.dumps({"id": "1", "event": "booked", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                                 "cancels": None}),
                     json.dumps({"id": 1, "event": "nope", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                                 "cancels": None}),
                     json.dumps({"id": 1, "event": "booked", "on": "2026-12-14", "place": 4, "note": None, "ref": None,
                                 "cancels": None}),
                     json.dumps({"id": 1, "event": "booked", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                                 "cancels": 1}),
                     json.dumps({"id": 1, "event": "cancel", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                                 "cancels": 5}),
                     json.dumps({"id": 1, "event": "booked", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                                 "cancels": None, "extra": 1})]
        for bad in bad_lines:
            with temp_dir() as d:
                _log_shipment(d)
                _log_path(d).write_text(bad + "\n", encoding="utf-8")
                with self.assertRaises(statuslog.StatusError, msg=bad) as cm:
                    statuslog.load(d, LOG_SID)
                self.assertEqual(cm.exception.code, "E_LOG_CORRUPT", bad)
                with self.assertRaises(statuslog.StatusError):
                    _add(d, "booked", "2026-12-15")  # nothing is appended to a damaged log
                self.assertEqual(_log_path(d).read_text(encoding="utf-8"), bad + "\n")

    def test_repeated_ids_are_corrupt(self):
        with temp_dir() as d:
            _log_shipment(d)
            line = json.dumps({"id": 1, "event": "booked", "on": "2026-12-14", "place": None, "note": None, "ref": None,
                               "cancels": None})
            _log_path(d).write_text(line + "\n" + line + "\n", encoding="utf-8")
            with self.assertRaises(statuslog.StatusError) as cm:
                statuslog.load(d, LOG_SID)
            self.assertEqual(cm.exception.code, "E_LOG_CORRUPT")

    def test_a_file_that_is_not_utf8_is_corrupt(self):
        with temp_dir() as d:
            _log_shipment(d)
            _log_path(d).write_bytes(b"\xff\xfe\x00bad\n")
            with self.assertRaises(statuslog.StatusError) as cm:
                statuslog.load(d, LOG_SID)
            self.assertEqual(cm.exception.code, "E_LOG_CORRUPT")


class LogCli(unittest.TestCase):
    def _add(self, d, *args):
        return _cli(["shipment", "log", "add", "--data", str(d), "--id", LOG_SID] + list(args))

    def _show(self, d, as_of):
        return _cli(["shipment", "log", "show", "--data", str(d), "--id", LOG_SID, "--as-of", as_of])

    def test_add_and_show(self):
        with temp_dir() as d:
            _log_shipment(d)
            code, out = self._add(d, "--event", "booked", "--on", "2026-12-14", "--ref", "BK-1")
            self.assertEqual((code, out["entry"]["id"], out["entry"]["ref"]), (0, 1, "BK-1"), out)
            code, out = self._add(d, "--event", "picked_up", "--on", "2026-12-28", "--place", "Bursa", "--note", "pallet 1")
            self.assertEqual((code, out["entry"]["id"]), (0, 2), out)
            code, out = self._add(d, "--event", "cancel", "--on", "2026-12-29", "--cancels", "2")
            self.assertEqual((code, out["entry"]["cancels"]), (0, 2), out)
            code, out = self._show(d, "2026-12-30")
            self.assertEqual(code, 0, out)
            self.assertEqual((out["latest"]["event"], out["days_since"], out["promised"]), ("booked", 16, "2027-01-20"))
            self.assertEqual([e["cancelled"] for e in out["entries"]], [False, True, False])
            self.assertEqual(out["warnings"], [])
            code, out = self._show(d, "2027-01-21")
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_SHIPMENT_LATE"])

    def test_refusals_exit_2(self):
        with temp_dir() as d:
            _log_shipment(d)
            for args, code_expected in ((["--event", "booked", "--on", "2026-12-32"], "E_INPUT_INVALID"),
                                        (["--event", "booked", "--on", "20261214"], "E_INPUT_INVALID"),
                                        (["--event", "teleported", "--on", "2026-12-14"], "E_LOG_INVALID"),
                                        (["--event", "cancel", "--on", "2026-12-14"], "E_LOG_INVALID"),
                                        (["--event", "cancel", "--on", "2026-12-14", "--cancels", "\u0663"], "E_INPUT_INVALID"),
                                        (["--event", "cancel", "--on", "2026-12-14", "--cancels", "0"], "E_INPUT_INVALID"),
                                        (["--event", "cancel", "--on", "2026-12-14", "--cancels", "1"], "E_LOG_INVALID"),
                                        (["--event", "booked", "--on", "2026-12-14", "--place", " "], "E_LOG_INVALID")):
                code, out = self._add(d, *args)
                self.assertEqual((code, out["errors"][0]["code"]), (2, code_expected), (args, out))
            self.assertFalse(_log_path(d).exists())
            code, out = self._show(d, "2026-13-01")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"), out)

    def test_a_missing_shipment_is_refused_without_a_folder(self):
        with temp_dir() as d:
            code, out = _cli(["shipment", "log", "add", "--data", str(d), "--id", "NOPE", "--event", "booked", "--on",
                              "2026-12-14"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"), out)
            self.assertFalse((d / "shipments" / "NOPE").exists())

    def test_a_damaged_log_is_exit_2(self):
        with temp_dir() as d:
            _log_shipment(d)
            _log_path(d).write_text("garbage\n", encoding="utf-8")
            code, out = self._show(d, "2026-12-30")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_LOG_CORRUPT"), out)

    def test_a_folder_with_turkish_letters_and_a_space(self):
        with temp_dir() as base:
            d = base / "Çalışma Klasörü"
            d.mkdir()
            _log_shipment(d)
            code, out = self._add(d, "--event", "other", "--on", "2026-12-14", "--place", "İzmir", "--note", "Ğüşiöç")
            self.assertEqual((code, out["entry"]["place"]), (0, "İzmir"), out)
            code, out = self._show(d, "2026-12-15")
            self.assertEqual((code, out["entries"][0]["note"]), (0, "Ğüşiöç"), out)


if __name__ == "__main__":
    unittest.main()
