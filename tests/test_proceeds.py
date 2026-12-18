"""Plan 4B Task 21: the export-proceeds deadline in `pay status` (G3).

The rule lives in the origin pack (`export_proceeds_deadline`: days, and the day they are counted from); the engine only
applies it. The TR tests read `counted_from` from the TR pack and take the matching start event (C26)."""
import contextlib
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import codes, demo_profile, temp_dir

from caravan import cli, packs, receivables, shipment, statuslog
from caravan.profile import save_profile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
ZZ_PACK = ROOT / "tests" / "fixtures" / "packs" / "zz"
SID = "DEMO-1"
INV = receivables.Invoice(number="GIB2026000000123", date="2026-12-10", currency="USD", total_minor=2784000, doc_path="x")
TR = packs.load_pack("TR")
ZZ = packs.load_pack("ZZ", None, [ZZ_PACK.parent])

# the status-log event each basis starts from, and the TR pack's own basis (the tests follow the pack, C26)
EVENT = {"export_date": "export_cleared", "customs_exit": "border_crossed"}
BASIS = packs.proceeds_rule(TR).counted_from
CLEARED = date(2026, 12, 15)


def _entries(d, event, on):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    statuslog.add(d, SID, event, on)
    return statuslog.load(d, SID)


def _start(basis=None, on="2026-12-15"):
    with temp_dir() as d:
        return receivables.export_date(_entries(d, EVENT[basis or BASIS], on), basis or BASIS, INV)


def _proceeds(pack, start, received=0, as_of=date(2027, 1, 20), cc="TR"):
    return receivables.proceeds(pack, cc, INV, start, received, as_of)


class Deadline(unittest.TestCase):
    def test_tr_basis_is_read_from_the_pack(self):
        self.assertIn(BASIS, ("export_date", "customs_exit", "invoice_date"))  # G3's figure assumes export_date
        self.assertEqual(BASIS, "export_date")

    def test_tr_180_days(self):
        start = _start()
        self.assertEqual(start, CLEARED)
        r = _proceeds(TR, start, as_of=date(2027, 1, 20))
        self.assertEqual((r["status"], r["deadline"], r["days_left"]), ("open", "2027-06-13", 144))
        self.assertEqual(r["issues"], [])

    def test_tr_start_event_follows_pack(self):
        with temp_dir() as d:  # a temp copy of the TR pack counted from the customs exit
            shutil.copytree(str(packs.PLUGIN_PACKS / "tr"), str(d / "tr"))
            path = d / "tr" / "texts.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["export_proceeds_deadline"]["counted_from"] = "customs_exit"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            pack = packs.load_pack("TR", None, [d])
            basis = packs.proceeds_rule(pack).counted_from
            self.assertEqual(basis, "customs_exit")
            entries = _entries(d, "export_cleared", "2026-12-15")
            statuslog.add(d, SID, "border_crossed", "2026-12-18")
            entries = statuslog.load(d, SID)
            start = receivables.export_date(entries, basis, INV)
            self.assertEqual(start, date(2026, 12, 18))  # border_crossed, not export_cleared
            self.assertEqual(_proceeds(pack, start)["deadline"], "2027-06-16")

    def test_invoice_date_basis_uses_the_invoice(self):
        self.assertEqual(receivables.export_date([], "invoice_date", INV), date(2026, 12, 10))

    def test_a_cancelled_event_is_not_a_start(self):
        with temp_dir() as d:
            entries = _entries(d, "export_cleared", "2026-12-15")
            statuslog.add(d, SID, "cancel", "2026-12-16", cancels=entries[0].id)
            self.assertIsNone(receivables.export_date(statuslog.load(d, SID), "export_date", INV))

    def test_tr_warns_from_2027_05_14(self):
        before = _proceeds(TR, CLEARED, as_of=date(2027, 5, 13))
        self.assertEqual(codes(before["issues"]), [])
        self.assertEqual(before["days_left"], 31)
        on = _proceeds(TR, CLEARED, as_of=date(2027, 5, 14))
        self.assertEqual(codes(on["issues"]), ["W_PROCEEDS_SOON"])
        self.assertEqual(on["days_left"], 30)
        last = _proceeds(TR, CLEARED, as_of=date(2027, 6, 13))
        self.assertEqual((last["days_left"], codes(last["issues"])), (0, ["W_PROCEEDS_SOON"]))

    def test_zz_120_days(self):
        r = _proceeds(ZZ, date(2026, 12, 15), cc="ZZ")
        self.assertEqual((r["status"], r["deadline"]), ("open", "2027-04-14"))

    def test_passed_with_money_open(self):
        r = _proceeds(ZZ, date(2026, 12, 15), as_of=date(2027, 4, 15), cc="ZZ")
        self.assertEqual((r["days_left"], codes(r["issues"])), (-1, ["W_PROCEEDS_PASSED"]))

    def test_settled_has_no_warning(self):
        r = _proceeds(ZZ, date(2026, 12, 15), received=INV.total_minor, as_of=date(2027, 4, 15), cc="ZZ")
        self.assertEqual((r["status"], r["deadline"], r["issues"]), ("settled", "2027-04-14", []))
        part = _proceeds(ZZ, date(2026, 12, 15), received=INV.total_minor - 1, as_of=date(2027, 4, 15), cc="ZZ")
        self.assertEqual(part["status"], "open")  # a short payment leaves the money open

    def test_start_missing_not_known_yet(self):
        r = _proceeds(TR, None)
        self.assertEqual((r["status"], r["deadline"], r["days_left"]), ("not_known_yet", None, None))
        self.assertIn("record export_cleared", r["text"])
        self.assertEqual(r["issues"], [])
        self.assertIn("record border_crossed", _proceeds(_pack_with("customs_exit"), None)["text"])

    def test_no_entry_nothing_recorded(self):
        for pack in (None, packs.load_pack("UZ")):
            with self.subTest(pack=pack and pack.country):
                r = _proceeds(pack, CLEARED, cc="UZ")
                self.assertEqual((r["status"], r["deadline"], r["days_left"]), ("nothing_recorded", None, None))
                self.assertIn("nothing recorded", r["text"])
                self.assertIn("check your rules", r["text"])
                self.assertNotIn("no deadline", r["text"])
        self.assertIn("in the UZ pack", _proceeds(packs.load_pack("UZ"), CLEARED, cc="UZ")["text"])
        self.assertNotIn("None", _proceeds(None, CLEARED, cc=None)["text"])  # generic mode names no country

    def test_leap_year(self):
        r = _proceeds(TR, date(2028, 2, 29), as_of=date(2028, 3, 1))
        self.assertEqual(r["deadline"], "2028-08-27")  # 180 calendar days after 29 February 2028
        self.assertEqual(r["days_left"], 179)

    def test_to_confirm_rule_is_marked(self):
        r = _proceeds(_pack_with(None, to_confirm=True), CLEARED)
        self.assertEqual(codes(r["issues"]), ["W_PACK_TO_CONFIRM"])
        self.assertIn("[TO CONFIRM]", r["text"])


class Wording(unittest.TestCase):
    def test_no_pack_installed_is_said_apart_from_a_pack_without_a_row(self):
        none = _proceeds(None, CLEARED, cc="QQ")
        self.assertEqual(none["status"], "nothing_recorded")
        self.assertIn("no QQ pack installed", none["text"])
        self.assertNotIn("in the QQ pack", none["text"])
        self.assertIn("in the UZ pack", _proceeds(packs.load_pack("UZ"), CLEARED, cc="UZ")["text"])
        for lang in ("tr", "ru"):
            self.assertIn("QQ", receivables.proceeds_text(none, lang))
            self.assertNotEqual(receivables.proceeds_text(none, lang), none["text"])

    def test_one_day_reads_in_the_singular(self):
        one = _proceeds(ZZ, date(2026, 12, 15), as_of=date(2027, 4, 13), cc="ZZ")
        self.assertEqual(one["days_left"], 1)
        self.assertIn("1 day left", one["text"])
        self.assertNotIn("1 days", one["text"])
        self.assertIn("1 day left", [i.message for i in one["issues"]][0])
        late = _proceeds(ZZ, date(2026, 12, 15), as_of=date(2027, 4, 15), cc="ZZ")
        self.assertEqual(late["days_left"], -1)
        self.assertIn("1 day ago", late["text"])
        self.assertNotIn("1 days", late["text"])
        self.assertIn("1 day ago", late["issues"][0].message)
        self.assertIn("1 день", receivables.proceeds_text(late, "ru"))
        self.assertIn("остался 1 день", receivables.proceeds_text(one, "ru"))
        self.assertIn("1 gün", receivables.proceeds_text(one, "tr"))
        two = _proceeds(ZZ, date(2026, 12, 15), as_of=date(2027, 4, 12), cc="ZZ")
        self.assertIn("2 days left", two["text"])


def _pack_with(basis, to_confirm=False):
    """A copy of the TR pack with the proceeds basis changed and/or the entry marked to_confirm."""
    with temp_dir() as d:
        shutil.copytree(str(packs.PLUGIN_PACKS / "tr"), str(d / "tr"))
        path = d / "tr" / "texts.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if basis:
            data["export_proceeds_deadline"]["counted_from"] = basis
        if to_confirm:
            data["export_proceeds_deadline"]["status"] = "to_confirm"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return packs.load_pack("TR", None, [d])


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _world(d, start_event=True):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
    receivables.save_terms(d, SID, None, receivables.parse_terms(
        [{"percent": "30", "due": "before_shipment"}, {"percent": "70", "due": "against_documents"}]))
    save_profile(d, demo_profile(home_currency="TRY"))
    if start_event:
        statuslog.add(d, SID, "export_cleared", "2026-12-15")


class PayStatus(unittest.TestCase):
    def test_status_shows_the_block_and_the_sheet_section(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", "2027-05-14",
                              "--lang", "en,tr"])
            self.assertEqual(code, 0, out)
            block = out["proceeds"][0]
            self.assertEqual((block["invoice"], block["status"], block["deadline"], block["days_left"]),
                             ("GIB2026000000123", "open", "2027-06-13", 30))
            self.assertIn("W_PROCEEDS_SOON", [w["code"] for w in out["warnings"]])
            html = Path(out["sheet"]["html"]).read_text(encoding="utf-8")
            self.assertIn("2027-06-13", html)

    def test_status_without_a_start_event(self):
        with temp_dir() as d:
            _world(d, start_event=False)
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", "2027-05-14"])
            self.assertEqual(code, 0, out)
            self.assertEqual((out["proceeds"][0]["status"], out["proceeds"][0]["deadline"]), ("not_known_yet", None))
            self.assertNotIn("W_PROCEEDS_SOON", [w["code"] for w in out["warnings"]])

    def test_generic_origin_mode_says_nothing_recorded(self):
        with temp_dir() as d:
            _world(d)
            save_profile(d, demo_profile(home_currency="TRY", country="QQ"))  # no pack for this country
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", "2027-05-14"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["proceeds"][0]["status"], "nothing_recorded")
            self.assertNotIn("no deadline", out["proceeds"][0]["text"])

    def test_a_pack_with_a_rule_in_the_data_folder(self):
        with temp_dir() as d:
            _world(d)
            shutil.copytree(str(ZZ_PACK), str(d / "packs" / "zz"))
            save_profile(d, demo_profile(home_currency="TRY", country="ZZ"))
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", "2027-01-20"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["proceeds"][0]["deadline"], "2027-04-14")


if __name__ == "__main__":
    unittest.main()
