"""The final whole-branch review of Plan 4 (part A, sourcing and logistics): one test class per finding.

I1  the two awards never block each other on the landed input (the reviewer's probe, end to end through the CLI);
I2  freight quotes asked for other cargo are flagged, and a forwarder can be asked again with a new number;
I3  the skills no longer send a numbered request to `doc revise`;
M1  a delivery dated after the view date does not hide lateness; the stale checks see haulage and other sources;
M2  the rfq commands work inside the shipment folder's lock, which nests; a busy lock names what it waits for;
M3  a damaged haulage.json is a coded error; M5 strict dates and line numbers; M6 the column label; M7 line order."""
import contextlib
import dataclasses
import io
import json
import re
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, demo_profile, temp_dir
from tests.test_freight_award import _award, _landed
from tests.test_freight_compare import SID, _world
from tests.test_freight_request import CHOICES, _build, _golden_with_boxes
from tests.test_sourcing_award import _mini, _rline
from tests.test_sourcing_compare import AS_OF, DEMO, ORDER

from caravan import contacts, freight, io_utf8, labels, landed, numbering, shipment, sourcing, statuslog
from caravan import cli
from caravan.lock import FileLock

PLUGIN = ROOT / "plugins" / "caravan"
GOLDEN_CIP = 2799000
CHOOSE = ",".join("%d=%s" % kv for kv in sorted(CHOICES.items()))


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(x) for x in argv])
    return code, json.loads(buf.getvalue())


def _codes(issues):
    return [i.code for i in issues]


def _warn_codes(out):
    return [w["code"] for w in out.get("warnings", [])]


def _error(out):
    return out["errors"][0]


def _set_qty(d, no, qty, sid=SID):
    def change(s):
        return dataclasses.replace(s, lines=[dataclasses.replace(ln, qty=Decimal(qty)) if ln.no == no else ln
                                             for ln in s.lines])
    return shipment.update(d, sid, change)


def _common(w):
    return ["--rates", w.rates, "--order-date", ORDER.isoformat(), "--as-of", AS_OF.isoformat()]


def _cip(d):
    return landed.compute(_landed(d), date(2026, 12, 6))["at_rule"]["CIP"]


# ====================================================================== I1
class AwardsNeverBlockEachOther(unittest.TestCase):
    """The insurer re-quotes after the freight award and the buyer changes a quantity: each award used to point at the
    other, for good. Now the freight award is kept while the supplier award is stale, and the next supplier award writes
    the landed input from both."""

    def _changed(self, d):
        w = _world(d)
        _award(w)
        self.assertEqual(_cip(d), GOLDEN_CIP)
        code, out = _cli(["freight", "other", "--data", d, "--shipment", SID, "--item", "insurance", "--amount", "130.00",
                          "--currency", "USD", "--source", "the insurer, a new quote"])
        self.assertEqual(code, 0, out)
        path = shipment.folder(d, SID) / shipment.FILE_NAME  # the quantity changed by hand, as in the probe
        data = json.loads(path.read_text(encoding="utf-8"))
        line = next(x for x in data["lines"] if x["no"] == 1)
        line["qty"] = str(int(Decimal(line["qty"])) + 100)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return w

    def _rfq_award(self, w, *extra):
        return _cli(["rfq", "award", "--data", w.d, "--shipment", SID, "--choose", CHOOSE] + _common(w) + list(extra))

    def _freight_award(self, w, *extra):
        return _cli(["freight", "award", "--data", w.d, "--shipment", SID, "--forwarder", "fwd-x"] + _common(w)
                    + list(extra))

    def _check_written(self, d):
        data = _landed(d)
        self.assertEqual(data["costs"]["insurance"], "130.00")
        self.assertEqual(data["lines"][0]["qty"], "1300")
        # golden + 100 more pieces of line 1 at 11.90 USD (119,000 minor) + the insurance difference 10.00 (1,000 minor)
        self.assertEqual(_cip(d), GOLDEN_CIP + 119000 + 1000)

    def test_the_probe_sequence(self):
        with temp_dir() as d:
            w = self._changed(d)
            code, out = self._rfq_award(w, "--force")  # the other-source change is the freight award's to settle
            self.assertEqual((code, _error(out)["code"]), (2, "E_AWARD_STALE"), out)
            self.assertIn("freight award --force", _error(out)["message"])
            code, out = self._freight_award(w, "--force")  # kept, though the supplier award no longer fits
            self.assertEqual(code, 0, out)
            self.assertFalse(out["landed_written"])
            self.assertIn("W_LANDED_PENDING", _warn_codes(out))
            pending = next(x for x in out["warnings"] if x["code"] == "W_LANDED_PENDING")
            self.assertIn("rfq award", pending["message"])
            self.assertIn("W_AWARD_STALE", _warn_codes(out))
            self.assertEqual(shipment.load_freight_award(d, SID)["other_sources"]["insurance"]["amount_minor"], 13000)
            code, out = self._rfq_award(w, "--force")
            self.assertEqual(code, 0, out)
            self.assertTrue(out["landed_written"], out)
            self._check_written(d)

    def test_freight_first_then_the_suppliers(self):
        with temp_dir() as d:
            w = self._changed(d)
            code, out = self._freight_award(w, "--force")
            self.assertEqual((code, out["landed_written"]), (0, False), out)
            code, out = self._rfq_award(w, "--force")
            self.assertEqual((code, out["landed_written"]), (0, True), out)
            self._check_written(d)

    def test_a_haulage_change_keeps_the_freight_award_until_the_suppliers_are_awarded_again(self):
        with temp_dir() as d:
            w = _world(d)
            sup = shipment.load_award(d, SID)["lines"]["1"]["supplier"]
            s = shipment.update(d, SID, lambda x: shipment.set_loading(x, 1, "Mersin port"))
            sourcing.add_haulage(d, SID, sup, Decimal("100.00"), "USD", "a quote")
            sourcing.award(d, s, CHOICES, AS_OF, ORDER, w.table, force=True)
            sourcing.add_haulage(d, SID, sup, Decimal("120.00"), "USD", "a newer quote")
            out = _award(w)
            self.assertFalse(out["landed_written"])
            self.assertIn("W_LANDED_PENDING", _codes(out["issues"]))
            stale = [i.message for i in out["issues"] if i.code == "W_AWARD_STALE"]
            self.assertTrue(any("haulage" in m and sup in m for m in stale), stale)
            self.assertTrue((shipment.folder(d, SID) / shipment.FREIGHT_AWARD_FILE).is_file())
            done = sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)
            self.assertTrue(done["landed_written"], done["issues"])
            self.assertEqual(_landed(d)["costs"]["main_carriage"], "1050.00")

    def test_a_stale_award_refusal_names_the_command(self):
        with temp_dir() as d:
            w = _world(d)
            s = _set_qty(d, 1, "1300")
            data = shipment.landed_input(s, shipment.load_award(d, SID), None)
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.write_landed(d, s, data, force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            self.assertIn("rfq award", str(cm.exception))


# ====================================================================== I2
class FreightCargoChanged(unittest.TestCase):
    def test_the_request_record_keeps_the_cargo_it_asked_about(self):
        with temp_dir() as d:
            _world(d)
            cargo = freight.load_request(d, SID, "draft-fwd-x-FTL")["cargo"]
            self.assertEqual((cargo["packages"], cargo["gross_kg"], cargo["net_kg"]), (210, "3688", "3480"))
            self.assertEqual(cargo["lines"], {"1": "1200", "2": "800", "3": "600"})
            for key in ("cbm", "chargeable_kg", "pickups"):
                self.assertIn(key, cargo)

    def _reawarded(self, d):
        w = _world(d)
        _set_qty(d, 1, "1300")
        done = sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)
        self.assertEqual(done["award"]["lines"]["1"]["qty"], "1300")
        return w

    def test_compare_and_award_warn(self):
        with temp_dir() as d:
            w = self._reawarded(d)
            code, out = _cli(["freight", "compare", "--data", d, "--shipment", SID] + _common(w))
            self.assertEqual(code, 0, out)
            changed = [x for x in out["warnings"] if x["code"] == "W_FREIGHT_CARGO_CHANGED"]
            self.assertEqual(len(changed), 2, out["warnings"])  # one per forwarder's answer
            self.assertTrue(any("draft-fwd-x-FTL" in x["message"] for x in changed), changed)
            self.assertIn("1200", changed[0]["message"])
            self.assertIn("1300", changed[0]["message"])
            out = _award(w, force=True)
            self.assertIn("W_FREIGHT_CARGO_CHANGED", _codes(out["issues"]))

    def test_no_warning_while_the_cargo_is_the_same(self):
        with temp_dir() as d:
            w = _world(d)
            code, out = _cli(["freight", "compare", "--data", d, "--shipment", SID] + _common(w))
            self.assertNotIn("W_FREIGHT_CARGO_CHANGED", _warn_codes(out))
            self.assertNotIn("W_FREIGHT_CARGO_CHANGED", _codes(_award(w)["issues"]))

    def test_a_request_record_without_the_cargo_still_loads_and_gives_no_warning(self):
        with temp_dir() as d:
            w = _world(d)
            for path in (shipment.folder(d, SID) / "frq").glob("*.json"):
                rec = io_utf8.read_json(path)
                del rec["cargo"]  # written before the key existed
                io_utf8.atomic_write_json(path, rec)
            for path in (shipment.folder(d, SID) / freight.REPLIES_DIR).glob("*.json"):
                rec = io_utf8.read_json(path)
                rec.pop("asked_cargo", None)  # replies written before that key existed
                io_utf8.atomic_write_json(path, rec)
            _set_qty(d, 1, "1300")
            sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)
            self.assertNotIn("W_FREIGHT_CARGO_CHANGED", _codes(_award(w, force=True)["issues"]))

    def test_asking_the_same_forwarder_again(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            self.assertEqual(_build(d, final=True)["number"], "FRQ-2026-0001")
            with self.assertRaises(freight.FreightError) as cm:
                _build(d, final=True, insurance_wanted=True)
            self.assertEqual(cm.exception.code, "E_REQUEST_CHANGED")
            self.assertIn("--new-number", str(cm.exception))
            again = _build(d, final=True, insurance_wanted=True, new_number=True)
            self.assertEqual(again["number"], "FRQ-2026-0002")
            self.assertEqual([w["code"] for w in again["warnings"]], ["W_REQUEST_NEW_NUMBER"])
            self.assertIn("FRQ-2026-0001", again["warnings"][0]["message"])
            self.assertEqual(_build(d, final=True, insurance_wanted=True, new_number=True)["number"], "FRQ-2026-0002")
            self.assertEqual(_build(d, final=True, insurance_wanted=True)["number"], "FRQ-2026-0002")  # issued: same
            self.assertEqual(_build(d, final=True)["number"], "FRQ-2026-0001")  # the first content keeps its number
            first = _build(d, final=True, new_number=True)
            self.assertEqual((first["number"], first["warnings"]), ("FRQ-2026-0001", []))

    def test_new_number_on_the_command_line(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            argv = ["freight", "request", "--data", d, "--shipment", SID, "--forwarder", "fwd-1", "--equipment", "FTL",
                    "--reply-by", "2026-12-21", "--order-date", "2026-12-14", "--date", "2026-12-14", "--final"]
            self.assertEqual(_cli(argv)[1]["number"], "FRQ-2026-0001")
            code, out = _cli(argv + ["--insurance"])
            self.assertEqual((code, _error(out)["code"]), (2, "E_REQUEST_CHANGED"))
            code, out = _cli(argv + ["--insurance", "--new-number"])
            self.assertEqual((code, out["number"]), (0, "FRQ-2026-0002"), out)


# ====================================================================== I3
class RequestSkillTexts(unittest.TestCase):
    def test_no_skill_sends_a_numbered_request_to_doc_revise(self):
        for skill in ("sourcing", "logistics"):
            text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            for para in re.split(r"\n(?=\s*(?:- |\d+\. |#))|\n\n", text):  # one list item or paragraph each
                if "E_RFQ_CHANGED" in para or "E_REQUEST_CHANGED" in para:
                    self.assertNotIn("doc revise", para, (skill, para))

    def test_the_rfq_refusal_names_what_works_and_a_cancelled_number_is_not_changed_content(self):
        with temp_dir() as d:
            s = _mini(d, [(100, 50, "TR")], [("sup-x", [_rline(1, "10.00")])])
            sup = contacts.load(d)["sup-x"]

            def final(needed_by):
                return sourcing.build_request(d, s, sup, [1], demo_profile(), ["en"], date(2026, 12, 14), needed_by,
                                              date(2026, 12, 18), final=True)
            number = final(date(2027, 1, 5))["number"]
            with self.assertRaises(sourcing.SourcingError) as cm:
                final(date(2027, 1, 9))
            self.assertEqual(cm.exception.code, "E_RFQ_CHANGED")
            self.assertNotIn("doc revise", str(cm.exception))
            self.assertIn("without --final", str(cm.exception))
            numbering.Counter(d).cancel(number)
            with self.assertRaises(sourcing.SourcingError) as cm:
                final(date(2027, 1, 5))
            self.assertEqual(cm.exception.code, "E_RFQ_INVALID")

    def test_the_logistics_skill_names_the_way_to_ask_again(self):
        text = (PLUGIN / "skills" / "logistics" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--new-number", text)
        self.assertIn("W_FREIGHT_CARGO_CHANGED", text)
        self.assertIn("W_LANDED_PENDING", text)


# ====================================================================== M1
class StaleAndLate(unittest.TestCase):
    def test_a_delivery_dated_after_the_view_date_does_not_hide_lateness(self):
        with temp_dir() as d:
            shipment.create(d, "LOG-1", {"currency": "USD", "rule": "CIP", "named_place": "Tashkent", "mode": "road",
                                         "origin_country": "TR", "destination": "UZ", "shipment_date": "2026-12-14",
                                         "promised_date": "2027-01-10",
                                         "lines": [{"description": "Bed linen", "qty": "10"}]}, "lines", {})
            statuslog.add(d, "LOG-1", "delivered", date(2027, 1, 20))
            view = statuslog.view(statuslog.load(d, "LOG-1"), date(2027, 1, 10), date(2027, 1, 15))
            self.assertIn("W_SHIPMENT_LATE", _codes(view["issues"]))
            view = statuslog.view(statuslog.load(d, "LOG-1"), date(2027, 1, 10), date(2027, 1, 21))
            self.assertNotIn("W_SHIPMENT_LATE", _codes(view["issues"]))  # delivered by then

    def test_booking_after_an_other_source_change_warns(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            shutil.copy(DEMO / "company.json", d / "company.json")
            freight.add_other_source(d, SID, "insurance", Decimal("150.00"), "USD", "a newer quote")
            code, out = _cli(["shipment", "booking", "--data", d, "--id", SID, "--order-date", "2026-12-14", "--date",
                              "2026-12-14"])
            self.assertEqual(code, 0, out)
            stale = [x["message"] for x in out["warnings"] if x["code"] == "W_AWARD_STALE"]
            self.assertTrue(any("insurance" in m for m in stale), out["warnings"])

    def test_the_supplier_award_reports_an_other_source_change(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            freight.add_other_source(d, SID, "insurance", Decimal("150.00"), "USD", "a newer quote")
            _set_qty(d, 2, "900")  # line 2 left stale: no landed input now, so the award is kept with its warnings
            out = sourcing.award(d, shipment.load(d, SID), {1: "sup-a"}, AS_OF, ORDER, w.table)
            self.assertFalse(out["landed_written"])
            stale = [i.message for i in out["issues"] if i.code == "W_AWARD_STALE"]
            self.assertTrue(any("insurance" in m for m in stale), stale)


# ====================================================================== M2
_SHORT = (0.3, 120.0)  # FileLock(timeout, stale_after): a refusal in a fraction of a second, not ten


class FolderLock(unittest.TestCase):
    def _mini(self, d):
        return _mini(d, [(100, 50, "TR"), (200, 80, "TR")], [("sup-x", [_rline(1, "10.00"), _rline(2, "5.00")])])

    def test_the_sourcing_writers_nest_in_the_folder_lock(self):
        with temp_dir() as d:
            s = self._mini(d)
            sup = contacts.load(d)["sup-x"]
            reply = {"request": "draft-sup-x", "supplier": "sup-x", "received": "2026-12-16", "source": "email",
                     "lines": [_rline(1, "9.00")]}
            with mock.patch.object(FileLock.__init__, "__defaults__", _SHORT), shipment.locked(d, s.id):
                sourcing.build_request(d, s, sup, [1, 2], demo_profile(), ["en"], date(2026, 12, 14), date(2027, 1, 5),
                                       date(2026, 12, 18))
                req = sourcing.load_request(d, s.id, "draft-sup-x")
                sourcing.record_reply(d, s.id, sourcing.read_reply(reply, s, req))
                sourcing.add_haulage(d, s.id, "sup-x", Decimal("10.00"), "USD", "a quote")

    def _spy(self, d, sid, argv):
        lock_file = shipment.folder(d, sid) / ".lock.lock"
        seen = []
        targets = ((shipment, "load"), (sourcing, "current_replies"), (sourcing, "load_request"),
                   (sourcing, "load_haulage"), (contacts, "load"))
        with contextlib.ExitStack() as stack:
            for owner, name in targets:
                real = getattr(owner, name)

                def spy(*a, _real=real, _name=name, **k):
                    seen.append((_name, lock_file.exists()))
                    return _real(*a, **k)
                stack.enter_context(mock.patch.object(owner, name, spy))
            code, out = _cli(argv)
        self.assertEqual(code, 0, out)
        self.assertTrue(seen, argv)
        self.assertEqual([x for x in seen if not x[1]], [], argv[:2])

    def test_rfq_build_record_and_compare_read_under_the_lock(self):
        with temp_dir() as d:
            s = self._mini(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            self._spy(d, s.id, ["rfq", "build", "--data", d, "--shipment", s.id, "--supplier", "sup-x", "--lines", "1,2",
                                "--needed-by", "2027-01-05", "--reply-by", "2026-12-18", "--date", "2026-12-14"])
            reply = d / "reply.json"
            reply.write_text(json.dumps({"request": "draft-sup-x", "supplier": "sup-x", "received": "2026-12-16",
                                         "source": "email", "lines": [_rline(1, "9.00")]}), encoding="utf-8")
            self._spy(d, s.id, ["rfq", "record", "--data", d, "--shipment", s.id, "--file", reply])
            self._spy(d, s.id, ["rfq", "compare", "--data", d, "--shipment", s.id, "--order-date", "2026-12-14",
                                "--as-of", "2026-12-14"])

    def test_a_busy_folder_lock_names_the_folder_not_the_counters(self):
        with temp_dir() as d:
            s = self._mini(d)
            with mock.patch.object(FileLock.__init__, "__defaults__", _SHORT), \
                    FileLock(shipment.folder(d, s.id) / ".lock"):
                code, out = _cli(["rfq", "haulage", "--data", d, "--shipment", s.id, "--supplier", "sup-x", "--amount",
                                  "10.00", "--currency", "USD", "--source", "a quote"])
            self.assertEqual((code, _error(out)["code"]), (2, "E_DATA_BUSY"), out)
            self.assertNotIn("counters.json", _error(out)["message"])
            self.assertIn(s.id, _error(out)["message"])


# ====================================================================== M3
class DamagedHaulage(unittest.TestCase):
    def test_a_damaged_haulage_file_is_a_coded_error(self):
        for damage in ("{bad", "[]"):
            with temp_dir() as d:
                s = _mini(d, [(100, 50, "TR")], [("sup-x", [_rline(1, "10.00")])])
                (shipment.folder(d, s.id) / "haulage.json").write_text(damage, encoding="utf-8")
                code, out = _cli(["rfq", "haulage", "--data", d, "--shipment", s.id, "--supplier", "sup-x", "--amount",
                                  "10.00", "--currency", "USD", "--source", "a quote"])
                self.assertEqual((code, _error(out)["code"]), (2, "E_HAULAGE_INVALID"), (damage, out))
                self.assertEqual((shipment.folder(d, s.id) / "haulage.json").read_text(encoding="utf-8"), damage)


# ====================================================================== M5
class StrictInput(unittest.TestCase):
    def _rfq(self, d, **over):
        args = {"--shipment": "T-1", "--supplier": "sup-x", "--lines": "1", "--needed-by": "2027-01-05",
                "--reply-by": "2026-12-18", "--date": "2026-12-14"}
        args.update(over)
        return _cli(["rfq", "build", "--data", d] + [x for kv in args.items() for x in kv])

    def test_rfq_build_refuses_loose_dates_and_line_numbers(self):
        with temp_dir() as d:
            _mini(d, [(100, 50, "TR")], [("sup-x", [_rline(1, "10.00")])])
            shutil.copy(DEMO / "company.json", d / "company.json")
            self.assertEqual(self._rfq(d)[0], 0)
            for over in ({"--needed-by": "20270105"}, {"--reply-by": "2026-W51-1"}, {"--date": "２０２６-12-14"},
                         {"--lines": "١"}, {"--lines": "1_0"}, {"--lang": "en,en,en"}):
                code, out = self._rfq(d, **over)
                self.assertEqual((code, _error(out)["code"]), (2, "E_INPUT_INVALID"), (over, out))

    def test_freight_request_refuses_a_loose_date(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            shutil.copy(DEMO / "company.json", d / "company.json")
            code, out = _cli(["freight", "request", "--data", d, "--shipment", SID, "--forwarder", "fwd-1", "--equipment",
                              "FTL", "--reply-by", "20261221", "--order-date", "2026-12-14", "--date", "2026-12-14"])
            self.assertEqual((code, _error(out)["code"]), (2, "E_INPUT_INVALID"), out)


# ====================================================================== M6, M7
class LabelAndOrder(unittest.TestCase):
    def test_the_gross_column_says_it_is_a_line_total(self):
        old = {"en": "Price as written", "tr": "Yazılı fiyat", "ru": "Цена как указана"}
        words = {"en": "total", "tr": "toplam", "ru": "сумма"}
        for lang in ("en", "tr", "ru"):
            text = labels.label("cmp_gross", lang)
            self.assertNotEqual(text, old[lang])
            self.assertIn(words[lang], text.casefold(), lang)

    def test_the_line_order_does_not_change_the_request_number(self):
        with temp_dir() as d:
            s = _mini(d, [(100, 50, "TR"), (200, 80, "TR")], [("sup-x", [_rline(1, "10.00"), _rline(2, "5.00")])])
            sup = contacts.load(d)["sup-x"]

            def final(lines):
                return sourcing.build_request(d, s, sup, lines, demo_profile(), ["en"], date(2026, 12, 14),
                                              date(2027, 1, 5), date(2026, 12, 18), final=True)
            first = final([2, 1])
            self.assertEqual(first["request"]["lines"], [1, 2])
            self.assertEqual(final([1, 2])["number"], first["number"])
            self.assertEqual(numbering.Counter(d)._load()["next"], {"RFQ-2026": 1})


if __name__ == "__main__":
    unittest.main()


# ====================================================================== Task 26m: part A minors
class MinorA_RebuiltDraftKeepsCargoWarning(unittest.TestCase):
    def _rebuild_after_change(self, d):
        w = _world(d)
        _set_qty(d, 1, "1300")
        sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)
        for fid in ("fwd-x", "fwd-y"):  # the draft request is built again: its record is overwritten
            freight.build_request(d, shipment.load(d, SID), contacts.load(d)[fid], demo_profile(), ["en"],
                                  date(2026, 12, 14), date(2026, 12, 21), "FTL", False, ORDER)
        return w

    def test_rebuilt_draft_keeps_cargo_warning(self):
        with temp_dir() as d:
            w = self._rebuild_after_change(d)
            code, out = _cli(["freight", "compare", "--data", d, "--shipment", SID] + _common(w))
            self.assertEqual(code, 0, out)
            self.assertEqual(_warn_codes(out).count("W_FREIGHT_CARGO_CHANGED"), 2, out["warnings"])

    def test_old_reply_without_asked_cargo_loads(self):
        with temp_dir() as d:
            w = _world(d)
            for path in (shipment.folder(d, SID) / freight.REPLIES_DIR).glob("*.json"):
                rec = io_utf8.read_json(path)
                rec.pop("asked_cargo", None)  # written before the key existed
                io_utf8.atomic_write_json(path, rec)
            current, _ = freight.current_replies(d, SID)
            self.assertTrue(current and all(getattr(r, "asked_cargo", None) is None for r in current))
            _set_qty(d, 1, "1300")  # the request record's cargo is then the one compared
            now = freight.cargo_summary(shipment.load(d, SID), None, [], [])
            self.assertTrue(freight.cargo_changes(d, SID, current, now))


class MinorB_NewNumberAfterCancelled(unittest.TestCase):
    def test_new_number_after_cancelled(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            self.assertEqual(_build(d, final=True)["number"], "FRQ-2026-0001")
            numbering.Counter(d).cancel("FRQ-2026-0001")
            with self.assertRaises(freight.FreightError) as cm:
                _build(d, final=True)
            self.assertEqual(cm.exception.code, "E_REQUEST_CANCELLED")
            self.assertIn("FRQ-2026-0001", str(cm.exception))
            self.assertIn("--new-number", str(cm.exception))
            again = _build(d, final=True, new_number=True)
            self.assertEqual(again["number"], "FRQ-2026-0002")
            self.assertEqual(_build(d, final=True, new_number=True)["number"], "FRQ-2026-0002")  # the same content
            self.assertEqual(_build(d, final=True)["number"], "FRQ-2026-0002")


class MinorC_DropLine(unittest.TestCase):
    def _remove_line_3(self, d):
        w = _world(d)
        _award(w)
        path = shipment.folder(d, SID) / shipment.FILE_NAME
        data = json.loads(path.read_text(encoding="utf-8"))
        data["lines"] = [x for x in data["lines"] if x["no"] != 3]
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return w

    def test_removed_line_stale_until_dropped(self):
        with temp_dir() as d:
            w = self._remove_line_3(d)
            code, out = _cli(["shipment", "show", "--data", d, "--id", SID])
            stale = [x for x in out["warnings"] if x["code"] == "W_AWARD_STALE" and x["line"] == 3]
            self.assertEqual(len(stale), 1, out["warnings"])
            self.assertIn("rfq drop --line 3", stale[0]["message"])
            code, out = _cli(["rfq", "drop", "--data", d, "--shipment", SID, "--line", 3])
            self.assertEqual(code, 0, out)
            self.assertNotIn("3", shipment.load_award(d, SID)["lines"])
            code, out = _cli(["shipment", "show", "--data", d, "--id", SID])
            self.assertNotIn("W_AWARD_STALE", _warn_codes(out))

    def test_drop_refuses_present_line(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            before = shipment.load_award(d, SID)
            code, out = _cli(["rfq", "drop", "--data", d, "--shipment", SID, "--line", 2])
            self.assertEqual((code, _error(out)["code"]), (2, "E_AWARD_LINE_PRESENT"), out)
            self.assertIn("rfq award --force", _error(out)["message"])
            self.assertEqual(shipment.load_award(d, SID), before)

    def test_drop_rewrites_landed_when_complete(self):
        with temp_dir() as d:
            w = self._remove_line_3(d)
            self.assertEqual(len(_landed(d)["lines"]), 3)
            code, out = _cli(["rfq", "drop", "--data", d, "--shipment", SID, "--line", 3])
            self.assertEqual(code, 0, out)
            self.assertTrue(out["landed_written"])
            self.assertEqual([x["qty"] for x in _landed(d)["lines"]], ["1200", "800"])
