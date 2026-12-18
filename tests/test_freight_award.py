"""The freight award (Plan 4, Task 11): the user's forwarder choice, the five cost items it writes into the shipment's
landed input, and the two carried fixes (a forced supplier re-award keeps the freight costs; a changed haulage after a
supplier award is refused). The golden figures are the ones worked by hand in the plan: forwarder X 150.00 / 1,050.00 /
120.00 (the insurer) / 60.00 / 200.00, and the CIP total 27,990.00 USD (2,799,000 minor units)."""
import contextlib
import io
import json
import unittest
from datetime import date
from decimal import Decimal
from unittest import mock

from tests.helpers import demo_profile, temp_dir
from tests.test_freight_compare import FIX, SID, _world
from tests.test_freight_request import CHOICES
from tests.test_sourcing_award import _mini, _mini_award, _rline
from tests.test_sourcing_compare import AS_OF, ORDER

from caravan import cli, contacts, freight, io_utf8, landed, shipment, sourcing
from caravan.freight import FreightError

X_COSTS = {"export_clearance": "150.00", "main_carriage": "1050.00", "insurance": "120.00",
           "unloading_at_destination": "60.00", "import_clearance": "200.00"}
Y_REPLY = "draft-fwd-y-FTL_1"


def _award(w, forwarder="fwd-x", **kw):
    return freight.award(w.d, shipment.load(w.d, SID), forwarder, AS_OF, ORDER, w.table, **kw)


def _landed(d):
    return io_utf8.read_json(shipment.folder(d, SID) / shipment.LANDED_FILE)


def _code(testcase, call):
    with testcase.assertRaises((FreightError, shipment.ShipmentError)) as cm:
        call()
    return cm.exception.code


def _codes(out):
    return [i.code for i in out["issues"]]


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Golden(unittest.TestCase):
    def test_golden_freight_award(self):
        with temp_dir() as d:
            w = _world(d)
            out = _award(w)
            self.assertTrue(out["landed_written"], out["issues"])
            self.assertEqual(out["award"]["costs"], X_COSTS)
            self.assertEqual((out["award"]["forwarder"], out["award"]["reply"]), ("fwd-x", "draft-fwd-x-FTL_1"))
            self.assertEqual(out["award"]["cost_source"]["insurance"], "other")
            self.assertEqual(out["award"]["cost_source"]["main_carriage"], "forwarder")
            self.assertTrue(out["award"]["followed_recommendation"])
            data = _landed(d)
            self.assertEqual(data["costs"], X_COSTS)
            self.assertEqual(io_utf8.read_json(shipment.folder(d, SID) / "freight-award.json"), out["award"])
            res = landed.compute(data, date(2026, 12, 6))
            self.assertEqual(res["at_rule"]["CIP"], 2799000)

    def test_the_award_json_of_the_suppliers_is_not_touched(self):
        with temp_dir() as d:
            w = _world(d)
            before = (shipment.folder(d, SID) / "award.json").read_bytes()
            _award(w)
            self.assertEqual((shipment.folder(d, SID) / "award.json").read_bytes(), before)

    def test_writing_the_same_award_again_is_fine(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            out = _award(w)  # no --force needed for the same values
            self.assertTrue(out["landed_written"])


class Blocks(unittest.TestCase):
    def test_unplaced_charge_blocks(self):
        with temp_dir() as d:
            w = _world(d)
            self.assertEqual(_code(self, lambda: _award(w, "fwd-y")), "E_AWARD_UNPLACED_CHARGE")
            self.assertFalse((shipment.folder(d, SID) / "freight-award.json").exists())  # nothing was written
            self.assertEqual(_landed(d)["costs"], {k: None for k in landed.COMPONENTS})

    def test_a_knocked_out_choice_stands_with_a_warning_once_placed(self):
        with temp_dir() as d:
            w = _world(d)
            freight.place_charge(d, SID, Y_REPLY, "customs escort", "outside")
            out = _award(w, "fwd-y")
            self.assertIn("W_AWARD_KNOCKED_OUT", _codes(out))
            self.assertFalse(out["award"]["followed_recommendation"])
            self.assertEqual(_landed(d)["costs"]["export_clearance"], "147.06")

    def test_not_comparable_cannot_be_awarded(self):
        with temp_dir() as d:
            w = _world(d, other=False)  # X quotes no insurance and there is no other source: not comparable
            self.assertEqual(_code(self, lambda: _award(w)), "E_AWARD_NOT_COMPARABLE")
            self.assertFalse((shipment.folder(d, SID) / "freight-award.json").exists())

    def test_a_forwarder_without_a_reply_is_refused(self):
        with temp_dir() as d:
            w = _world(d)
            self.assertEqual(_code(self, lambda: _award(w, "fwd-none")), "E_AWARD_INVALID")

    def test_a_forwarder_id_with_a_non_ascii_digit_is_refused(self):
        with temp_dir() as d:
            w = _world(d)
            self.assertEqual(_code(self, lambda: _award(w, "fwd-٣")), "E_AWARD_INVALID")  # an Arabic-Indic digit
            self.assertEqual(_code(self, lambda: _award(w, "fwd-x", prefer_other={"insurance٣"})), "E_AWARD_INVALID")

    def test_missing_item_null_and_warned(self):
        with temp_dir() as d:
            w = _world(d)
            freight.place_charge(d, SID, Y_REPLY, "customs escort", "outside")
            out = _award(w, "fwd-y")
            costs = out["award"]["costs"]
            self.assertEqual((costs["export_clearance"], costs["main_carriage"], costs["insurance"]),
                             ("147.06", "1018.13", "120.00"))
            self.assertEqual((costs["unloading_at_destination"], costs["import_clearance"]), (None, None))  # never 0
            missing = [i for i in out["issues"] if i.code == "W_COST_MISSING"]
            self.assertEqual(len(missing), 2)
            self.assertTrue(any("unloading_at_destination" in i.message for i in missing))
            self.assertTrue(any("import_clearance" in i.message for i in missing))
            landed_costs = _landed(d)["costs"]
            self.assertIsNone(landed_costs["unloading_at_destination"])
            self.assertIsNone(landed_costs["import_clearance"])


class PreferOther(unittest.TestCase):
    def _world_with_x_insurance(self, d):
        w = _world(d, replies=False)
        for data in json.loads((FIX / "replies.json").read_text(encoding="utf-8")):
            if data["request"] == "draft-fwd-x-FTL":
                data["items"]["insurance"] = "200.00"  # X quotes insurance itself, dearer than the insurer
            req = freight.load_request(d, SID, data["request"])
            freight.record_reply(d, SID, freight.read_reply(data, w.s, req))
        return w

    def test_prefer_other(self):
        with temp_dir() as d:
            w = self._world_with_x_insurance(d)
            plain = _award(w)
            self.assertEqual((plain["award"]["costs"]["insurance"], plain["award"]["cost_source"]["insurance"]),
                             ("200.00", "forwarder"))
            out = _award(w, prefer_other={"insurance"}, force=True)
            self.assertEqual((out["award"]["costs"]["insurance"], out["award"]["cost_source"]["insurance"]),
                             ("120.00", "other"))
            self.assertEqual(out["award"]["prefer_other"], ["insurance"])
            self.assertEqual(_landed(d)["costs"]["insurance"], "120.00")

    def test_prefer_other_needs_an_other_source(self):
        with temp_dir() as d:
            w = _world(d)  # the insurer's amount is the only other source
            self.assertEqual(_code(self, lambda: _award(w, prefer_other={"main_carriage"})), "E_AWARD_INVALID")
            self.assertEqual(_code(self, lambda: _award(w, prefer_other={"parking"})), "E_AWARD_INVALID")


class Ordering(unittest.TestCase):
    def test_freight_before_supplier_award_kept(self):
        with temp_dir() as d:
            w = _world(d)
            folder = shipment.folder(d, SID)
            (folder / "award.json").unlink()  # the supplier award is not there (yet)
            (folder / shipment.LANDED_FILE).unlink()
            out = _award(w)
            self.assertFalse(out["landed_written"])
            self.assertIn("W_LANDED_PENDING", _codes(out))
            self.assertEqual(io_utf8.read_json(folder / "freight-award.json")["costs"], X_COSTS)
            self.assertFalse((folder / shipment.LANDED_FILE).exists())
            sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table)  # the suppliers are awarded now
            self.assertEqual(_landed(d)["costs"], X_COSTS)  # the landed input takes the kept freight costs

    def test_changed_freight_award_needs_force(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            freight.place_charge(d, SID, Y_REPLY, "customs escort", "outside")
            self.assertEqual(_code(self, lambda: _award(w, "fwd-y")), "E_AWARD_EXISTS")
            self.assertEqual(_landed(d)["costs"], X_COSTS)  # unchanged
            self.assertEqual(io_utf8.read_json(shipment.folder(d, SID) / "freight-award.json")["forwarder"], "fwd-x")
            out = _award(w, "fwd-y", force=True)
            self.assertEqual(out["award"]["forwarder"], "fwd-y")
            self.assertEqual(_landed(d)["costs"]["main_carriage"], "1018.13")

    def test_a_dry_run_writes_nothing(self):
        with temp_dir() as d:
            w = _world(d)
            out = _award(w, dry_run=True)
            self.assertEqual(out["award"]["costs"], X_COSTS)
            self.assertFalse((shipment.folder(d, SID) / "freight-award.json").exists())
            self.assertEqual(_landed(d)["costs"], {k: None for k in landed.COMPONENTS})


class CarriedForcedReaward(unittest.TestCase):
    """Carried item 1: neither award wipes the other's figures."""

    def test_forced_supplier_reaward_keeps_freight_costs(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            s = shipment.load(d, SID)
            sourcing.award(d, s, CHOICES, AS_OF, ORDER, w.table)  # the same award again: no --force needed
            self.assertEqual(_landed(d)["costs"], X_COSTS)
            sourcing.award(d, s, CHOICES, AS_OF, ORDER, w.table, force=True)
            self.assertEqual(_landed(d)["costs"], X_COSTS)
            res = landed.compute(_landed(d), date(2026, 12, 6))
            self.assertEqual(res["at_rule"]["CIP"], 2799000)

    def test_freight_award_keeps_the_supplier_prices(self):
        with temp_dir() as d:
            w = _world(d)
            before = [(x["exw_unit_price"], x["exw_line_total"]) for x in _landed(d)["lines"]]
            _award(w)
            self.assertEqual([(x["exw_unit_price"], x["exw_line_total"]) for x in _landed(d)["lines"]], before)


class CarriedHaulageChanged(unittest.TestCase):
    """Carried item 2: haulage.json changed after the supplier award."""

    def _awarded(self, d):
        s = _mini(d, [(1200, 2040, "TR"), (800, 768, "TR")], [
            ("sup-x", [_rline(1, "10.00"), _rline(2, "5.00")]),
            ("sup-y", [_rline(1, "10.08", "Mersin port", "FCA")])])
        sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "USD", "a quote")
        out = _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
        self.assertTrue(out["landed_written"], out["issues"])
        return shipment.load(d, s.id), out

    def test_the_award_records_the_haulage_it_was_shared_from(self):
        with temp_dir() as d:
            _, out = self._awarded(d)
            self.assertEqual(out["award"]["haulage"], {"sup-x": {"amount_minor": 10000, "currency": "USD"}})

    def test_changed_haulage_refuses_the_landed_write_naming_the_supplier(self):
        with temp_dir() as d:
            s, out = self._awarded(d)
            sourcing.add_haulage(d, s.id, "sup-x", Decimal("150.00"), "USD", "a new quote")  # no new award call
            data = shipment.landed_input(s, shipment.load_award(d, s.id), None)
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.write_landed(d, s, data, force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            self.assertIn("sup-x", str(cm.exception))

    def test_a_changed_currency_is_a_change_too(self):
        with temp_dir() as d:
            s, _ = self._awarded(d)
            sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "EUR", "a new quote")
            data = shipment.landed_input(s, shipment.load_award(d, s.id), None)
            self.assertEqual(_code(self, lambda: shipment.write_landed(d, s, data, force=True)), "E_AWARD_STALE")

    def test_awarding_again_makes_it_current(self):
        with temp_dir() as d:
            s, _ = self._awarded(d)
            sourcing.add_haulage(d, s.id, "sup-x", Decimal("150.00"), "USD", "a new quote")
            out = _mini_award(d, s, {1: "sup-x", 2: "sup-x"}, force=True)
            self.assertEqual(out["award"]["haulage"], {"sup-x": {"amount_minor": 15000, "currency": "USD"}})
            data = shipment.landed_input(s, shipment.load_award(d, s.id), None)
            shipment.write_landed(d, s, data, force=True)  # now fine

    def test_an_award_file_without_the_key_still_loads_and_writes(self):
        with temp_dir() as d:
            s, _ = self._awarded(d)
            path = shipment.folder(d, s.id) / "award.json"
            old = io_utf8.read_json(path)
            del old["haulage"]  # an award written before the key existed
            io_utf8.atomic_write_json(path, old)
            sourcing.add_haulage(d, s.id, "sup-x", Decimal("150.00"), "USD", "a new quote")
            self.assertIsNotNone(shipment.load_award(d, s.id))
            data = shipment.landed_input(s, shipment.load_award(d, s.id), None)
            shipment.write_landed(d, s, data, force=True)  # nothing to compare: not refused

    def test_a_malformed_haulage_key_is_a_coded_error(self):
        with temp_dir() as d:
            s, _ = self._awarded(d)
            path = shipment.folder(d, s.id) / "award.json"
            bad = io_utf8.read_json(path)
            bad["haulage"] = {"sup-x": {"amount_minor": "ten", "currency": "USD"}}
            io_utf8.atomic_write_json(path, bad)
            self.assertEqual(_code(self, lambda: shipment.load_award(d, s.id)), "E_AWARD_INVALID")

    def test_freight_award_on_changed_haulage_is_kept_without_the_landed_input(self):
        """Final review I1: refusing here deadlocked with a supplier award waiting for the freight; it is kept now."""
        with temp_dir() as d:
            w = _world(d)
            sup = [rec["supplier"] for rec in shipment.load_award(d, SID)["lines"].values()][0]
            # put line 1 on a loading point of its own so the supplier's haulage counts
            s = shipment.update(d, SID, lambda x: shipment.set_loading(x, 1, "Mersin port"))
            sourcing.add_haulage(d, SID, sup, Decimal("100.00"), "USD", "a quote")
            sourcing.award(d, s, CHOICES, AS_OF, ORDER, w.table, force=True)
            self.assertIn(sup, shipment.load_award(d, SID)["haulage"])
            sourcing.add_haulage(d, SID, sup, Decimal("120.00"), "USD", "a newer quote")
            before = _landed(d)
            out = _award(w)
            self.assertFalse(out["landed_written"])
            self.assertIn("W_LANDED_PENDING", _codes(out))
            self.assertTrue((shipment.folder(d, SID) / "freight-award.json").exists())
            self.assertEqual(_landed(d), before)  # not written from the stale supplier award


class Cli(unittest.TestCase):
    def _argv(self, w, *extra):
        return ["freight", "award", "--data", str(w.d), "--shipment", SID, "--forwarder", "fwd-x", "--rates", str(w.rates),
                "--as-of", "2026-12-14", "--order-date", "2026-12-14"] + list(extra)

    def test_cli_award(self):
        with temp_dir() as d:
            w = _world(d)
            code, out = _cli(self._argv(w))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["award"]["costs"], X_COSTS)
            self.assertTrue(out["landed_written"])
            self.assertEqual(out["award"]["currency"], "USD")
            for key in ("html", "xlsx"):  # a workings sheet, no brand, never in documents/
                self.assertIn("workings", out[key])
            self.assertFalse((d / "documents").exists())

    def test_cli_blocks_with_exit_2(self):
        with temp_dir() as d:
            w = _world(d)
            argv = self._argv(w)
            argv[argv.index("fwd-x")] = "fwd-y"
            code, out = _cli(argv)
            self.assertEqual(code, 2)
            self.assertEqual([e["code"] for e in out["errors"]], ["E_AWARD_UNPLACED_CHARGE"])
            self.assertFalse((d / "workings" / ("freight_award_" + SID + ".html")).exists())
            self.assertFalse((shipment.folder(d, SID) / "freight-award.json").exists())

    def test_cli_prefer_other_and_non_ascii_digit(self):
        with temp_dir() as d:
            w = _world(d)
            code, out = _cli(self._argv(w, "--prefer-other", "insurance٣"))
            self.assertEqual(code, 2)
            self.assertEqual([e["code"] for e in out["errors"]], ["E_AWARD_INVALID"])
            code, out = _cli(self._argv(w, "--prefer-other", "insurance"))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["award"]["prefer_other"], ["insurance"])


class RecommendationAndReplies(unittest.TestCase):
    """From the Task 10 review: an unplaced charge on the recommended answer is flagged and blocks the award; the compare
    output names the recommended reply; a forwarder with two current answers is chosen by reply id."""

    def _compare_cli(self, w):
        return _cli(["freight", "compare", "--data", str(w.d), "--shipment", SID, "--rates", str(w.rates),
                     "--as-of", "2026-12-14", "--order-date", "2026-12-14"])

    def test_compare_names_the_recommended_reply(self):
        with temp_dir() as d:
            w = _world(d)
            code, out = self._compare_cli(w)
            self.assertEqual(code, 0, out)
            self.assertEqual((out["recommended"], out["recommended_reply"]), ("fwd-x", "draft-fwd-x-FTL_1"))
            self.assertEqual(out["recommended_unplaced"], [])
            self.assertNotIn("W_RECOMMENDED_UNPLACED", [x["code"] for x in out["warnings"]])

    def _world_x_with_a_charge(self, d):
        w = _world(d, replies=False)
        for data in json.loads((FIX / "replies.json").read_text(encoding="utf-8")):
            if data["request"] == "draft-fwd-x-FTL":
                data["others"] = [{"name": "port fee", "amount": "10.00", "placed_on": None}]
            req = freight.load_request(d, SID, data["request"])
            freight.record_reply(d, SID, freight.read_reply(data, w.s, req))
        return w

    def test_a_recommended_answer_with_an_unplaced_charge_is_marked_and_cannot_be_awarded(self):
        with temp_dir() as d:
            w = self._world_x_with_a_charge(d)
            code, out = self._compare_cli(w)
            self.assertEqual(out["recommended_reply"], "draft-fwd-x-FTL_1")  # still the lowest comparable total
            self.assertEqual(out["recommended_unplaced"], ["port fee"])
            self.assertIn("W_RECOMMENDED_UNPLACED", [x["code"] for x in out["warnings"]])
            with self.assertRaises(FreightError) as cm:
                _award(w)
            self.assertEqual(cm.exception.code, "E_AWARD_UNPLACED_CHARGE")
            self.assertIn("port fee", str(cm.exception))
            self.assertIn("freight place", str(cm.exception))
            freight.place_charge(d, SID, "draft-fwd-x-FTL_1", "port fee", "main_carriage")
            self.assertEqual(_award(w)["award"]["costs"]["main_carriage"], "1060.00")  # added to the item

    def _world_x_two_answers(self, d):
        w = _world(d)
        found = contacts.load(d)
        freight.build_request(d, w.s, found["fwd-x"], demo_profile(), ["en"],
                              date(2026, 12, 14), date(2026, 12, 18), "LTL", False, ORDER)
        data = {"request": "draft-fwd-x-LTL", "received": "2026-12-16", "source": "email", "currency": "USD",
                "items": {"export_clearance": "150.00", "main_carriage": "900.00", "insurance": None,
                          "unloading_at_destination": None, "import_clearance": None},
                "others": [], "transit_days": 14, "valid_until": "2027-01-31", "free_days": None, "conditions": None}
        freight.record_reply(d, SID, freight.read_reply(data, w.s, freight.load_request(d, SID, "draft-fwd-x-LTL")))
        return w

    def test_two_answers_from_one_forwarder_need_a_reply_id(self):
        with temp_dir() as d:
            w = self._world_x_two_answers(d)
            with self.assertRaises(FreightError) as cm:
                _award(w)
            self.assertEqual(cm.exception.code, "E_AWARD_INVALID")
            self.assertIn("draft-fwd-x-FTL_1", str(cm.exception))
            self.assertIn("draft-fwd-x-LTL_1", str(cm.exception))
            out = _award(w, reply_id="draft-fwd-x-LTL_1")
            self.assertEqual((out["award"]["reply"], out["award"]["costs"]["main_carriage"]), ("draft-fwd-x-LTL_1", "900.00"))
            with self.assertRaises(FreightError) as cm:
                _award(w, reply_id="draft-fwd-y-FTL_1")  # another forwarder's reply
            self.assertEqual(cm.exception.code, "E_AWARD_INVALID")

    def test_cli_reply_option(self):
        with temp_dir() as d:
            w = self._world_x_two_answers(d)
            argv = ["freight", "award", "--data", str(d), "--shipment", SID, "--forwarder", "fwd-x", "--rates", str(w.rates),
                    "--as-of", "2026-12-14", "--order-date", "2026-12-14"]
            code, out = _cli(argv)
            self.assertEqual((code, [e["code"] for e in out["errors"]]), (2, ["E_AWARD_INVALID"]))
            code, out = _cli(argv + ["--reply", "draft-fwd-x-FTL_1"])
            self.assertEqual((code, out["award"]["reply"]), (0, "draft-fwd-x-FTL_1"))


class FixRound1(unittest.TestCase):
    """Review of Task 11: the arrival is re-checked when the landed input is written from a kept freight award, and a kept
    award is checked for a changed other-source amount."""

    def _world_without_supplier_award(self, d):
        with mock.patch.object(sourcing, "award"):  # the golden world, built without its supplier award
            w = _world(d)
        self.assertFalse((shipment.folder(d, SID) / "award.json").exists())
        return w

    def test_late_forwarder_awarded_before_the_suppliers_is_flagged_twice(self):
        with temp_dir() as d:
            w = self._world_without_supplier_award(d)
            freight.place_charge(d, SID, Y_REPLY, "customs escort", "outside")
            out = _award(w, "fwd-y")
            self.assertFalse(out["landed_written"])
            self.assertIn("W_READY_UNKNOWN", _codes(out))
            self.assertIsNone(out["award"]["followed_recommendation"])  # unknown, not true
            self.assertFalse(out["award"]["arrival_checked"])
            self.assertNotIn("W_AWARD_KNOCKED_OUT", _codes(out))  # it could not be seen yet
            done = sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table)
            self.assertTrue(done["landed_written"], done["issues"])
            late = [i for i in done["issues"] if i.code == "W_AWARD_KNOCKED_OUT"]
            self.assertEqual(len(late), 1, _codes(done))
            for text in ("fwd-y", "2027-01-21", "2027-01-20"):
                self.assertIn(text, late[0].message)
            self.assertEqual(_landed(d)["costs"]["main_carriage"], "1018.13")  # the choice stands

    def test_on_time_forwarder_awarded_first_gives_no_late_warning(self):
        with temp_dir() as d:
            w = self._world_without_supplier_award(d)
            out = _award(w)
            self.assertIn("W_READY_UNKNOWN", _codes(out))
            done = sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table)
            self.assertNotIn("W_AWARD_KNOCKED_OUT", _codes(done))
            self.assertEqual(_landed(d)["costs"], X_COSTS)

    def test_a_known_ready_date_records_the_recommendation_flag(self):
        with temp_dir() as d:
            w = _world(d)
            out = _award(w)
            self.assertTrue(out["award"]["arrival_checked"])
            self.assertIs(out["award"]["followed_recommendation"], True)
            self.assertNotIn("W_READY_UNKNOWN", _codes(out))

    def test_a_changed_other_source_refuses_a_forced_supplier_reaward(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            self.assertEqual(shipment.load_freight_award(d, SID)["other_sources"],
                             {"insurance": {"amount_minor": 12000, "currency": "USD"}})
            freight.add_other_source(d, SID, "insurance", Decimal("150.00"), "USD", "the insurer, a newer quote")
            with self.assertRaises(shipment.ShipmentError) as cm:
                sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            for text in ("insurance", "120.00 USD", "150.00 USD"):
                self.assertIn(text, str(cm.exception))
            self.assertEqual(_landed(d)["costs"]["insurance"], "120.00")  # nothing was written
            out = _award(w, force=True)  # awarding the freight again takes the new amount
            self.assertEqual(out["award"]["costs"]["insurance"], "150.00")
            sourcing.award(d, shipment.load(d, SID), CHOICES, AS_OF, ORDER, w.table, force=True)  # now fine

    def test_shipment_show_lists_haulage_and_other_source_changes(self):
        with temp_dir() as d:
            w = _world(d)
            _award(w)
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", SID])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["warnings"], [])
            freight.add_other_source(d, SID, "insurance", Decimal("150.00"), "USD", "a newer quote")
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", SID])
            stale = [x for x in out["warnings"] if x["code"] == "W_AWARD_STALE"]
            self.assertEqual(len(stale), 1, out["warnings"])
            self.assertIn("insurance", stale[0]["message"])
            sup = shipment.load_award(d, SID)["lines"]["1"]["supplier"]
            sourcing.add_haulage(d, SID, sup, Decimal("100.00"), "USD", "a quote")  # not in the award's haulage record
            path = shipment.folder(d, SID) / "award.json"
            award = io_utf8.read_json(path)
            award["haulage"] = {sup: {"amount_minor": 5000, "currency": "USD"}}  # the award was worked from 50.00
            io_utf8.atomic_write_json(path, award)
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", SID])
            texts = [x["message"] for x in out["warnings"] if x["code"] == "W_AWARD_STALE"]
            self.assertTrue(any("haulage" in x and sup in x for x in texts), texts)


if __name__ == "__main__":
    unittest.main()
