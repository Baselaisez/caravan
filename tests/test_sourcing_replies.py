"""Supplier replies and haulage (Plan 4, Task 6): replies as suppliers write them, and a supplier answering twice."""
import contextlib
import io
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT, demo_profile, run_cli, temp_dir

from caravan import cli, contacts, io_utf8, shipment, sourcing

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
ISSUE, NEEDED, REPLY = date(2026, 12, 14), date(2027, 1, 5), date(2026, 12, 18)


def _supplier(sid="sup-a"):
    return contacts.Contact(id=sid, role="supplier", name="Örnek Dokuma Ltd.", address_lines=["Deneme Sk. 1", "Bursa"],
                            country="TR", contact_person=None, email=None, phone=None, tax_id=None)


def _setup(d, lines=(1, 2), supplier="sup-a"):
    """The demo shipment, a supplier and one final price request for ``lines``; returns (shipment, request)."""
    s = shipment.create(d, "DEMO-1", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    contacts.add(d, _supplier(supplier))
    made = sourcing.build_request(d, s, _supplier(supplier), list(lines), demo_profile(), langs=["en"],
                                  issue_date=ISSUE, needed_by=NEEDED, reply_by=REPLY, final=True)
    return s, made["request"]


def _line(no=1, **kw):
    line = {"line": no, "unit_price": "571.20", "currency": "TRY", "vat_included": True, "vat_rate": "20",
            "rule": "EXW", "price_place": "supplier_works", "moq": "500", "lead_days": 14,
            "payment": {"advance_percent": "30", "credit_days": None, "text": "30 % advance, rest before dispatch"},
            "valid_until": "2027-01-31", "origin": "TR",
            "packing": {"pcs_per_box": 10, "box_cm": ["60", "40", "30"], "net_kg_per_box": "12.5",
                        "gross_kg_per_box": "13.2"},
            "note": None}
    line.update(kw)
    return line


def _data(req, lines=None, received="2026-12-15", source="email", **kw):
    data = {"request": req["id"], "received": received, "source": source,
            "lines": lines if lines is not None else [_line(1)]}
    data.update(kw)
    return data


class Reading(unittest.TestCase):
    def test_canonical_reply_read(self):
        with temp_dir() as d:
            s, req = _setup(d)
            reply = sourcing.read_reply(_data(req, [_line(1), _line(2, unit_price="8.40", currency="USD",
                                                                    vat_included=False, vat_rate="0")]), s, req)
            self.assertEqual((reply.request, reply.supplier_id, reply.received, reply.source),
                             (req["id"], "sup-a", "2026-12-15", "email"))
            one, two = reply.lines
            self.assertEqual((one.line_no, one.unit_price, one.currency), (1, Decimal("571.20"), "TRY"))
            self.assertEqual((one.vat_included, one.vat_rate, one.rule, one.price_place),
                             (True, Decimal("20"), "EXW", "supplier_works"))
            self.assertEqual((one.moq, one.lead_days, one.valid_until, one.origin),
                             (Decimal("500"), 14, "2027-01-31", "TR"))
            self.assertEqual((one.payment.advance_percent, one.payment.credit_days, one.payment.text),
                             (Decimal("30"), None, "30 % advance, rest before dispatch"))
            self.assertEqual((one.packing.pcs_per_box, one.packing.net_kg_per_box, one.packing.gross_kg_per_box),
                             (10, Decimal("12.5"), Decimal("13.2")))
            self.assertEqual(one.packing.box_cm, (Decimal("60"), Decimal("40"), Decimal("30")))
            self.assertEqual((two.unit_price, two.vat_included, two.vat_rate), (Decimal("8.40"), False, Decimal("0")))

    def test_turkish_comma_refused(self):
        with temp_dir() as d:
            s, req = _setup(d)
            for bad in ("476,00", "1.200,50", "476.00 TL", " 476.00", "-5.00", ".5", "1e3", "\u0664\u0667\u0666.00"):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    sourcing.read_reply(_data(req, [_line(1, unit_price=bad)]), s, req)
                self.assertEqual(cm.exception.code, "E_REPLY_INVALID", bad)
                self.assertIn("unit_price", str(cm.exception))
                self.assertIn(repr(bad), str(cm.exception))
            for field, bad in (("moq", "1,500"), ("vat_rate", "20,0"), ("lead_days", "14,5")):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    sourcing.read_reply(_data(req, [_line(1, **{field: bad})]), s, req)
                self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
                self.assertIn(field, str(cm.exception))
            for field, bad in (("unit_price", 476.0), ("unit_price", True), ("moq", 500.5), ("lead_days", 14.0)):
                with self.assertRaises(sourcing.SourcingError) as cm:  # a JSON float cannot carry a price
                    sourcing.read_reply(_data(req, [_line(1, **{field: bad})]), s, req)
                self.assertIn(field, str(cm.exception))
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.read_reply(_data(req, [_line(1, payment={"advance_percent": "30,5"})]), s, req)
            self.assertIn("advance_percent", str(cm.exception))
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.read_reply(_data(req, [_line(1, packing={"box_cm": ["60", "40,5", "30"]})]), s, req)
            self.assertIn("box_cm", str(cm.exception))

    def test_range_is_null_with_note(self):
        with temp_dir() as d:
            s, req = _setup(d)
            for text in ("476-480 TRY depending on quantity", "price on request"):
                reply = sourcing.read_reply(_data(req, [_line(1, unit_price=None, currency=None, note=text)]), s, req)
                self.assertIsNone(reply.lines[0].unit_price)
                self.assertEqual(reply.lines[0].note, text)
            # the range written into the price field itself is not guessed at
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.read_reply(_data(req, [_line(1, unit_price="476-480")]), s, req)
            self.assertIn("unit_price", str(cm.exception))
            self.assertIn("null", str(cm.exception))

    def test_price_as_text_with_vat_and_price_per_box(self):
        with temp_dir() as d:
            s, req = _setup(d)
            ln = _line(1, unit_price="450.00", vat_included=False, vat_rate="20", note="450 TL + KDV",
                       price_unit="box", units_per_price_unit="12")
            got = sourcing.read_reply(_data(req, [ln]), s, req).lines[0]
            self.assertEqual((got.unit_price, got.vat_included, got.vat_rate, got.note),
                             (Decimal("450.00"), False, Decimal("20"), "450 TL + KDV"))
            self.assertEqual((got.price_unit, got.units_per_price_unit), ("box", Decimal("12")))

    def test_unknown_vat_recorded_as_null(self):
        with temp_dir() as d:
            s, req = _setup(d)
            got = sourcing.read_reply(_data(req, [_line(1, vat_included=None, vat_rate=None)]), s, req).lines[0]
            self.assertIsNone(got.vat_included)  # not False
            self.assertIsNone(got.vat_rate)  # not 0
            bare = sourcing.read_reply(_data(req, [{"line": 2}]), s, req).lines[0]  # nothing stated at all
            for name in ("unit_price", "currency", "price_unit", "units_per_price_unit", "vat_included", "vat_rate",
                         "rule", "price_place", "moq", "lead_days", "valid_until", "origin", "note"):
                self.assertIsNone(getattr(bare, name), name)
            self.assertEqual((bare.payment.advance_percent, bare.payment.credit_days, bare.payment.text),
                             (None, None, None))
            self.assertEqual((bare.packing.pcs_per_box, bare.packing.box_cm, bare.packing.net_kg_per_box,
                              bare.packing.gross_kg_per_box), (None, None, None, None))

    def test_line_not_requested_refused(self):
        with temp_dir() as d:
            s, req = _setup(d, lines=(1, 2))
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.read_reply(_data(req, [_line(1), _line(3)]), s, req)
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
            self.assertIn("line 3", str(cm.exception))
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.read_reply(_data(req, [_line(1), _line(1)]), s, req)
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")

    def test_other_refusals_name_the_field(self):
        with temp_dir() as d:
            s, req = _setup(d)
            cases = [
                ("currency", _line(1, currency="XXZ")),
                ("unit_price", _line(1, unit_price="0.00")),  # a missing price is null, never 0
                ("currency", _line(1, currency=None)),  # a price without a currency
                ("vat_included", _line(1, vat_included="yes")),
                ("vat_rate", _line(1, vat_rate="120")),
                ("rule", _line(1, rule="FOB-ish")),
                ("valid_until", _line(1, valid_until="31.01.2027")),
                ("origin", _line(1, origin="Atlantis")),
                ("lead_days", _line(1, lead_days=-3)),
                ("unit_pirce", _line(1, unit_pirce="5.00")),  # a mistyped key is not silently dropped
                ("pcs_per_box", _line(1, packing={"pcs_per_box": "ten"})),
            ]
            for name, line in cases:
                with self.assertRaises(sourcing.SourcingError, msg=name) as cm:
                    sourcing.read_reply(_data(req, [line]), s, req)
                self.assertEqual(cm.exception.code, "E_REPLY_INVALID", name)
                self.assertIn(name, str(cm.exception))
            for field, value in (("source", "carrier pigeon"), ("received", "15/12/2026"), ("received", None),
                                 ("request", "RFQ-0000"), ("supplier", "sup-z")):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    sourcing.read_reply(_data(req, **{field: value}), s, req)
                self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
                self.assertIn(field, str(cm.exception))
            with self.assertRaises(sourcing.SourcingError):
                sourcing.read_reply(_data(req, []), s, req)  # a reply with no lines says nothing
            for source in ("email", "pdf", "phone", "other"):
                self.assertEqual(sourcing.read_reply(_data(req, source=source), s, req).source, source)

    def test_control_character_in_reply_text_is_refused(self):
        with temp_dir() as d:
            s, req = _setup(d)
            for where, line in (("note", _line(1, note="pasted\x0bnote")),
                                ("price_place", _line(1, price_place="gate\x00 3")),
                                ("text", _line(1, payment={"text": "30 %\x07"})),
                                ("price_unit", _line(1, price_unit="bo\x1bx"))):
                with self.assertRaises(sourcing.SourcingError, msg=where) as cm:
                    sourcing.read_reply(_data(req, [line]), s, req)
                self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
                self.assertIn(where, str(cm.exception))
            # text pasted from email keeps its Windows line ends and tabs: those are not control characters
            got = sourcing.read_reply(_data(req, [_line(1, note="line one\r\nline two\tend")]), s, req)
            self.assertEqual(got.lines[0].note, "line one\r\nline two\tend")


class Supersession(unittest.TestCase):
    def _record(self, d, s, req, **kw):
        return sourcing.record_reply(d, "DEMO-1", sourcing.read_reply(_data(req, **kw), s, req))

    def test_record_file_names_and_stored_form(self):
        with temp_dir() as d:
            s, req = _setup(d)
            first = self._record(d, s, req)
            second = self._record(d, s, req, received="2026-12-16")
            self.assertEqual(first, shipment.folder(d, "DEMO-1") / "replies" / (req["id"] + "_1.json"))
            self.assertEqual(second.name, req["id"] + "_2.json")
            stored = io_utf8.read_json(first)
            self.assertEqual(stored["id"], req["id"] + "_1")
            line = stored["lines"][0]
            self.assertEqual((line["unit_price"], line["moq"], line["vat_rate"]), ("571.20", "500", "20"))
            self.assertEqual(line["packing"]["box_cm"], ["60", "40", "30"])

    def test_later_reply_supersedes(self):
        with temp_dir() as d:
            s, req = _setup(d)
            self._record(d, s, req, received="2026-12-15", lines=[_line(1, unit_price="580.00"), _line(2)])
            self._record(d, s, req, received="2026-12-17", lines=[_line(1, unit_price="571.20")])
            current, superseded = sourcing.current_replies(d, "DEMO-1")
            prices = {(r.id, ln.line_no): ln.unit_price for r in current for ln in r.lines}
            # the new answer wins line 1; the first reply stays current for line 2, which it alone covers
            self.assertEqual(prices, {(req["id"] + "_2", 1): Decimal("571.20"), (req["id"] + "_1", 2): Decimal("571.20")})
            self.assertEqual([(r.id, [ln.line_no for ln in r.lines], r.lines[0].unit_price) for r in superseded],
                             [(req["id"] + "_1", [1], Decimal("580.00"))])  # kept, and listed as superseded

    def test_received_date_decides_then_record_order(self):
        with temp_dir() as d:
            s, req = _setup(d)
            self._record(d, s, req, received="2026-12-17", lines=[_line(1, unit_price="1.00")])  # recorded first
            self._record(d, s, req, received="2026-12-15", lines=[_line(1, unit_price="2.00")])  # recorded later, written earlier
            current, superseded = sourcing.current_replies(d, "DEMO-1")
            self.assertEqual([(r.id[-1], r.lines[0].unit_price) for r in current], [("1", Decimal("1.00"))])
            self.assertEqual([r.id[-1] for r in superseded], ["2"])
            self._record(d, s, req, received="2026-12-17", lines=[_line(1, unit_price="3.00")])  # a tie: recorded last wins
            current, superseded = sourcing.current_replies(d, "DEMO-1")
            self.assertEqual([(r.id[-1], r.lines[0].unit_price) for r in current], [("3", Decimal("3.00"))])
            self.assertEqual(sorted(r.id[-1] for r in superseded), ["1", "2"])

    def test_two_requests_do_not_supersede_each_other(self):
        with temp_dir() as d:
            s, req = _setup(d)
            other = sourcing.build_request(d, s, _supplier(), [1], demo_profile(), langs=["en"], issue_date=ISSUE,
                                           needed_by=NEEDED, reply_by=REPLY, final=False)["request"]
            self._record(d, s, req, received="2026-12-17")
            sourcing.record_reply(d, "DEMO-1", sourcing.read_reply(_data(other, received="2026-12-15"), s, other))
            current, superseded = sourcing.current_replies(d, "DEMO-1")
            self.assertEqual(len(current), 2)
            self.assertEqual(superseded, [])

    def test_no_replies_is_empty(self):
        with temp_dir() as d:
            _setup(d)
            self.assertEqual(sourcing.current_replies(d, "DEMO-1"), ([], []))

    def test_record_refuses_unknown_request(self):
        with temp_dir() as d:
            s, req = _setup(d)
            reply = sourcing.read_reply(_data(req), s, req)
            reply.request = "RFQ-9999-0001"
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.record_reply(d, "DEMO-1", reply)
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
            self.assertFalse((shipment.folder(d, "DEMO-1") / "replies").exists())


class Haulage(unittest.TestCase):
    def test_haulage_replaced(self):
        with temp_dir() as d:
            _setup(d)
            sourcing.add_haulage(d, "DEMO-1", "sup-a", Decimal("1500.00"), "TRY", "driver's quote by phone")
            sourcing.add_haulage(d, "DEMO-1", "sup-b", Decimal("900"), "USD", "email 12 Dec")
            sourcing.add_haulage(d, "DEMO-1", "sup-a", Decimal("1750.50"), "TRY", "second quote")
            stored = io_utf8.read_json(shipment.folder(d, "DEMO-1") / "haulage.json")
            self.assertEqual(stored["sup-a"], {"amount_minor": 175050, "currency": "TRY", "source": "second quote"})
            self.assertEqual(stored["sup-b"], {"amount_minor": 90000, "currency": "USD", "source": "email 12 Dec"})
            self.assertEqual(sorted(stored), ["sup-a", "sup-b"])
            self.assertEqual(sourcing.load_haulage(d, "DEMO-1")["sup-a"], (Decimal("1750.50"), "TRY", "second quote"))

    def test_haulage_refusals(self):
        with temp_dir() as d:
            _setup(d)
            bad = [(Decimal("-1"), "TRY", "x"), (Decimal("10.005"), "TRY", "x"), (Decimal("NaN"), "TRY", "x"),
                   (Decimal("10"), "XXZ", "x"), (Decimal("10"), "TRY", "  "), (Decimal("10"), "TRY", "a\x0bb")]
            for amount, currency, source in bad:
                with self.assertRaises(sourcing.SourcingError, msg=(amount, currency, source)) as cm:
                    sourcing.add_haulage(d, "DEMO-1", "sup-a", amount, currency, source)
                self.assertEqual(cm.exception.code, "E_HAULAGE_INVALID")
            with self.assertRaises(sourcing.SourcingError):
                sourcing.add_haulage(d, "DEMO-1", "../x", Decimal("1"), "TRY", "x")
            self.assertFalse((shipment.folder(d, "DEMO-1") / "haulage.json").exists())

    def test_no_haulage_is_empty(self):
        with temp_dir() as d:
            _setup(d)
            self.assertEqual(sourcing.load_haulage(d, "DEMO-1"), {})


class Command(unittest.TestCase):
    def _data(self, d):
        shutil.copy(DEMO / "company.json", d / "company.json")
        return _setup(d)

    def _write(self, d, data, name="reply.json"):
        path = d / name
        io_utf8.atomic_write_json(path, data)
        return path

    def test_record_and_haulage_through_the_cli(self):
        with temp_dir() as d:
            s, req = self._data(d)
            path = self._write(d, _data(req))
            r = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", path)
            self.assertEqual(r.code, 0, r.json)
            self.assertTrue(Path(r.json["reply_file"]).is_file())
            self.assertEqual(r.json["reply"]["id"], req["id"] + "_1")
            self.assertEqual(r.json["reply"]["lines"][0]["unit_price"], "571.20")
            again = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", path)
            self.assertEqual(again.code, 0, again.json)
            self.assertEqual([w["code"] for w in again.json["warnings"]], ["W_REPLY_SUPERSEDES"])
            h = run_cli("rfq", "haulage", "--data", d, "--shipment", "DEMO-1", "--supplier", "sup-a",
                        "--amount", "1500.00", "--currency", "TRY", "--source", "driver by phone")
            self.assertEqual(h.code, 0, h.json)
            self.assertEqual(h.json["haulage"], {"supplier": "sup-a", "amount": "1500.00", "currency": "TRY",
                                                 "source": "driver by phone"})
            bad = run_cli("rfq", "haulage", "--data", d, "--shipment", "DEMO-1", "--supplier", "sup-a",
                          "--amount", "1.500,00", "--currency", "TRY", "--source", "x")
            self.assertEqual(bad.code, 2)
            self.assertEqual(bad.json["errors"][0]["code"], "E_HAULAGE_INVALID")
            nobody = run_cli("rfq", "haulage", "--data", d, "--shipment", "DEMO-1", "--supplier", "nobody",
                             "--amount", "1.00", "--currency", "TRY", "--source", "x")
            self.assertEqual((nobody.code, nobody.json["errors"][0]["code"]), (2, "E_CONTACT_NOT_FOUND"))

    def test_turkish_comma_blocks_with_exit_2_and_writes_nothing(self):
        with temp_dir() as d:
            s, req = self._data(d)
            path = self._write(d, _data(req, [_line(1, unit_price="476,00")]))
            r = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", path)
            self.assertEqual(r.code, 2)
            self.assertEqual(r.json["errors"][0]["code"], "E_REPLY_INVALID")
            self.assertIn("unit_price", r.json["errors"][0]["message"])
            self.assertFalse((shipment.folder(d, "DEMO-1") / "replies").exists())

    def test_unreadable_file_and_unknown_request(self):
        with temp_dir() as d:
            s, req = self._data(d)
            missing = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", d / "nope.json")
            self.assertEqual((missing.code, missing.json["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            junk = d / "junk.json"
            junk.write_text("{not json", encoding="utf-8")
            r = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", junk)
            self.assertEqual((r.code, r.json["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            other = self._write(d, _data(dict(req, id="RFQ-0000")), "other.json")
            r = run_cli("rfq", "record", "--data", d, "--shipment", "DEMO-1", "--file", other)
            self.assertEqual((r.code, r.json["errors"][0]["code"]), (2, "E_REPLY_INVALID"))

    def test_folder_with_turkish_letters_and_a_space(self):
        with temp_dir() as d:
            data = d / "Çalışma Klasörü"
            data.mkdir()
            s, req = self._data(data)
            path = self._write(d, _data(req, [_line(1, note="Fiyat 571,20 TL + KDV")]))
            r = run_cli("rfq", "record", "--data", data, "--shipment", "DEMO-1", "--file", path)
            self.assertEqual(r.code, 0, r.json)
            current, _ = sourcing.current_replies(data, "DEMO-1")
            self.assertEqual(current[0].lines[0].note, "Fiyat 571,20 TL + KDV")
            h = run_cli("rfq", "haulage", "--data", data, "--shipment", "DEMO-1", "--supplier", "sup-a",
                        "--amount", "10.00", "--currency", "TRY", "--source", "Şoför")
            self.assertEqual(h.code, 0, h.json)

    def test_in_process_main(self):
        with temp_dir() as d:
            s, req = self._data(d)
            path = self._write(d, _data(req))
            with contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["rfq", "record", "--data", str(d), "--shipment", "DEMO-1", "--file", str(path)])
                self.assertEqual(code, 0)
                code = cli.main(["rfq", "haulage", "--data", str(d), "--shipment", "DEMO-1", "--supplier", "sup-a",
                                 "--amount", "5.00", "--currency", "USD", "--source", "x"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
