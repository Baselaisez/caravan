"""Contacts and the shipment folder (Plan 4, Task 4)."""
import json
import unittest
from decimal import Decimal as D
from pathlib import Path

from tests.helpers import ROOT, run_cli, temp_dir

from caravan import contacts, io_utf8, shipment

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
LANDED = DEMO / "landed-input.json"
PROFORMA = DEMO / "proforma.json"
ROAD = {"rule": "CIP", "named_place": "Tashkent"}


def _landed():
    return io_utf8.read_json(LANDED)


def _contact(**kw):
    fields = dict(id="sup-a", role="supplier", name="Örnek Dokuma Ltd.", address_lines=["Deneme Sk. 1", "Bursa"],
                  country="TR", contact_person="A. Kurmaca", email="satis@example.invalid", phone=None, tax_id=None)
    fields.update(kw)
    return contacts.Contact(**fields)


class ShipmentCreate(unittest.TestCase):
    def test_create_from_landed_demo(self):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-1", _landed(), "landed", dict(ROAD))
            self.assertEqual((s.currency, s.rule, s.named_place, s.mode), ("USD", "CIP", "Tashkent", "road"))
            self.assertEqual(s.allocate_by, "weight")
            self.assertEqual(s.origin_country, "TR")
            self.assertEqual(s.destination, "UZ")
            self.assertEqual([ln.no for ln in s.lines], [1, 2, 3])
            self.assertEqual(s.lines[0].qty, D("1200"))
            self.assertEqual(s.lines[0].boxes, 120)
            self.assertIsNone(s.lines[0].loading_place)
            self.assertIsNone(s.buyer)
            self.assertTrue((shipment.folder(d, "DEMO-1") / "shipment.json").is_file())
            self.assertEqual(shipment.load(d, "DEMO-1"), s)  # nothing is lost on the way through the file

    def test_landed_without_rule_needs_an_override(self):
        with temp_dir() as d:
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "DEMO-1", _landed(), "landed", {})
            self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            self.assertIn("rule", str(cm.exception))
            self.assertIn("named_place", str(cm.exception))
            self.assertFalse(shipment.folder(d, "DEMO-1").exists())

    def test_create_from_doc_links_it(self):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-2", {"path": str(PROFORMA)}, "doc", {})
            self.assertEqual(s.linked_docs, [str(PROFORMA.resolve())])
            self.assertEqual(s.buyer.name, "Xayoliy Savdo MChJ")
            self.assertEqual(s.buyer.country, "UZ")
            self.assertEqual((s.rule, s.named_place, s.mode, s.currency), ("CIP", "Tashkent", "road", "USD"))
            self.assertEqual([ln.origin for ln in s.lines], ["TR", "TR", "TR"])
            self.assertEqual(s.destination, "UZ")
            self.assertEqual(s.origin_country, "TR")
            self.assertEqual(s.shipment_date, "2026-12-05")  # the document's issue date unless overridden
            self.assertEqual(shipment.load(d, "DEMO-2").buyer, s.buyer)

    def test_overrides_win_over_the_document(self):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-3", {"path": str(PROFORMA)}, "doc",
                                {"mode": "sea", "promised_date": "2027-01-20", "shipment_date": "2026-12-20"})
            self.assertEqual((s.mode, s.promised_date, s.shipment_date), ("sea", "2027-01-20", "2026-12-20"))

    def test_create_from_lines_missing_fields(self):
        with temp_dir() as d:
            src = {"lines": [{"description": "Bed linen", "qty": "10", "unit": "pcs"}]}
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "L-1", src, "lines", {"currency": "USD", "mode": "road"})
            self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            self.assertIn("rule", str(cm.exception))

    def test_create_from_lines_complete(self):
        with temp_dir() as d:
            src = {"origin_country": "TR", "destination": "UZ", "shipment_date": "2027-01-10",
                   "lines": [{"description": "Bed linen", "qty": "10", "unit": "pcs", "hs_code": "630221"}]}
            s = shipment.create(d, "L-2", src, "lines",
                                {"currency": "USD", "mode": "road", "rule": "FCA", "named_place": "Bursa"})
            self.assertEqual(s.lines[0].no, 1)
            self.assertEqual(s.lines[0].hs_code, "630221")
            self.assertIsNone(s.lines[0].net_kg)

    def test_bad_line_refused(self):
        with temp_dir() as d:
            bad = _landed()
            bad["lines"][0]["qty"] = "0"
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "BAD", bad, "landed", dict(ROAD))
            self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            self.assertIn("qty", str(cm.exception))

    def test_unknown_rule_and_currency_refused(self):
        with temp_dir() as d:
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "R1", _landed(), "landed", {"rule": "XYZ", "named_place": "Tashkent"})
            self.assertIn("rule", str(cm.exception))
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "R2", _landed(), "landed", dict(ROAD, currency="ZZZ"))
            self.assertIn("currency", str(cm.exception))

    def test_bad_id_refused(self):
        with temp_dir() as d:
            for sid in ("../x", "", "a b", "x" * 41, "a/b", "ç"):
                with self.assertRaises(shipment.ShipmentError, msg=sid) as cm:
                    shipment.create(d, sid, _landed(), "landed", dict(ROAD))
                self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            with self.assertRaises(shipment.ShipmentError):
                shipment.folder(d, "../x")
            self.assertFalse((d / "shipments").exists())

    def test_exists_refused(self):
        with temp_dir() as d:
            shipment.create(d, "DEMO-1", _landed(), "landed", dict(ROAD))
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.create(d, "DEMO-1", _landed(), "landed", dict(ROAD))
            self.assertEqual(cm.exception.code, "E_SHIPMENT_EXISTS")

    def test_load_missing(self):
        with temp_dir() as d:
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.load(d, "NOPE")
            self.assertEqual(cm.exception.code, "E_SHIPMENT_NOT_FOUND")

    def test_turkish_folder_with_space(self):
        with temp_dir() as d:
            data = d / "Çalışma Klasörü"
            s = shipment.create(data, "DEMO-1", _landed(), "landed", dict(ROAD))
            self.assertEqual(shipment.load(data, "DEMO-1"), s)

    def test_loading_place_set_and_cleared(self):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-1", _landed(), "landed", dict(ROAD))
            s = shipment.set_loading(s, 2, "Kurmaca warehouse, Bursa")
            shipment.save(d, s)
            self.assertEqual(shipment.load(d, "DEMO-1").lines[1].loading_place, "Kurmaca warehouse, Bursa")
            self.assertIsNone(shipment.load(d, "DEMO-1").lines[0].loading_place)
            s = shipment.set_loading(s, 2, None)
            shipment.save(d, s)
            self.assertIsNone(shipment.load(d, "DEMO-1").lines[1].loading_place)
            with self.assertRaises(shipment.ShipmentError):
                shipment.set_loading(s, 9, "x")
            with self.assertRaises(shipment.ShipmentError):
                shipment.set_loading(s, 1, "   ")


class ContactStore(unittest.TestCase):
    def test_contact_add_list_and_exists(self):
        with temp_dir() as d:
            self.assertEqual(contacts.load(d), {})
            contacts.add(d, _contact())
            contacts.add(d, _contact(id="fwd-x", role="forwarder", name="Örnek Nakliyat A.Ş."))
            got = contacts.load(d)
            self.assertEqual(sorted(got), ["fwd-x", "sup-a"])
            self.assertEqual(got["sup-a"], _contact())
            with self.assertRaises(contacts.ContactError) as cm:
                contacts.add(d, _contact(name="Başka Ad"))
            self.assertEqual(cm.exception.code, "E_CONTACT_EXISTS")
            self.assertEqual(contacts.load(d)["sup-a"].name, "Örnek Dokuma Ltd.")
            contacts.add(d, _contact(name="Başka Ad"), force=True)
            self.assertEqual(contacts.load(d)["sup-a"].name, "Başka Ad")

    def test_contact_invalid(self):
        with temp_dir() as d:
            for bad in (dict(id="../x"), dict(role="buyer"), dict(name=" "), dict(country=""),
                        dict(address_lines="one line"), dict(email="not an address")):
                with self.assertRaises(contacts.ContactError, msg=bad) as cm:
                    contacts.add(d, _contact(**bad))
                self.assertEqual(cm.exception.code, "E_CONTACT_INVALID")
            self.assertFalse((d / "contacts.json").exists())


class Cli(unittest.TestCase):
    def test_cli_new_show(self):
        with temp_dir() as d:
            data = d / "Çalışma Klasörü"
            r = run_cli("--data", data, "shipment", "new", "--id", "DEMO-1", "--from-landed", LANDED,
                        "--rule", "CIP", "--place", "Tashkent", "--promised", "2027-01-20")
            self.assertEqual(r.code, 0, r.stderr)
            self.assertEqual(r.json["shipment"]["rule"], "CIP")
            self.assertEqual(r.json["shipment"]["promised_date"], "2027-01-20")
            self.assertEqual(len(r.json["shipment"]["lines"]), 3)
            self.assertEqual(r.json["warnings"], [])
            r = run_cli("--data", data, "shipment", "show", "--id", "DEMO-1")
            self.assertEqual(r.code, 0, r.stderr)
            self.assertEqual(r.json["shipment"]["lines"][0]["qty"], "1200")
            self.assertEqual(r.json["shipment"]["currency"], "USD")
            r = run_cli("--data", data, "shipment", "new", "--id", "DEMO-1", "--from-landed", LANDED,
                        "--rule", "CIP", "--place", "Tashkent")
            self.assertEqual(r.code, 2)
            self.assertEqual(r.json["errors"][0]["code"], "E_SHIPMENT_EXISTS")

    def test_cli_new_from_doc_and_lines(self):
        with temp_dir() as d:
            r = run_cli("--data", d, "shipment", "new", "--id", "P-1", "--from-doc", PROFORMA)
            self.assertEqual(r.code, 0, r.stderr)
            self.assertEqual(r.json["shipment"]["buyer"]["name"], "Xayoliy Savdo MChJ")
            lines_file = d / "lines.json"
            lines_file.write_text(json.dumps([{"description": "Bed linen", "qty": "10"}]), encoding="utf-8")
            r = run_cli("--data", d, "shipment", "new", "--id", "L-1", "--from-lines", lines_file,
                        "--currency", "USD", "--mode", "road")
            self.assertEqual(r.code, 2)
            self.assertEqual(r.json["errors"][0]["code"], "E_SHIPMENT_INVALID")
            self.assertIn("rule", r.json["errors"][0]["message"])

    def test_cli_loading(self):
        with temp_dir() as d:
            run_cli("--data", d, "shipment", "new", "--id", "DEMO-1", "--from-landed", LANDED,
                    "--rule", "CIP", "--place", "Tashkent")
            r = run_cli("--data", d, "shipment", "loading", "--id", "DEMO-1", "--line", "1", "--place", "Bursa depot")
            self.assertEqual(r.code, 0, r.stderr)
            self.assertEqual(r.json["shipment"]["lines"][0]["loading_place"], "Bursa depot")
            r = run_cli("--data", d, "shipment", "loading", "--id", "DEMO-1", "--line", "1")
            self.assertIsNone(r.json["shipment"]["lines"][0]["loading_place"])
            r = run_cli("--data", d, "shipment", "loading", "--id", "DEMO-1", "--line", "7", "--place", "x")
            self.assertEqual(r.code, 2)

    def test_cli_contacts(self):
        with temp_dir() as d:
            f = d / "c.json"
            f.write_text(json.dumps(dict(id="sup-a", role="supplier", name="Örnek Dokuma Ltd.",
                                         address_lines=["Bursa"], country="TR")), encoding="utf-8")
            r = run_cli("--data", d, "contacts", "add", "--file", f)
            self.assertEqual(r.code, 0, r.stderr)
            r = run_cli("--data", d, "contacts", "add", "--file", f)
            self.assertEqual((r.code, r.json["errors"][0]["code"]), (2, "E_CONTACT_EXISTS"))
            r = run_cli("--data", d, "contacts", "add", "--file", f, "--force")
            self.assertEqual(r.code, 0, r.stderr)
            r = run_cli("--data", d, "contacts", "list")
            self.assertEqual([c["id"] for c in r.json["contacts"]], ["sup-a"])
            self.assertEqual(r.json["contacts"][0]["email"], None)
            r = run_cli("--data", d, "contacts", "list", "--role", "forwarder")
            self.assertEqual(r.json["contacts"], [])


if __name__ == "__main__":
    unittest.main()
