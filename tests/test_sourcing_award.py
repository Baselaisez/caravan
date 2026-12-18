"""The supplier award and the shipment's landed input (Plan 4, Task 8): the user's choice per line, the landed-cost
input it writes, and the checks around it. The golden figures are the ones worked by hand in the plan."""
import contextlib
import dataclasses
import io
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import demo_profile, temp_dir
from tests.test_sourcing_compare import AS_OF, DEMO, ORDER, _golden

from caravan import cli, contacts, fx, io_utf8, landed, money, pricing, shipment, sourcing
from caravan.lock import FileLock, LockTimeout

CHOICES = {1: "sup-a", 2: "sup-d", 3: "sup-e"}
LANDED_FILE = "landed-input.json"


def _award(d, s, rates, choices=None, force=False):
    return sourcing.award(d, s, choices or CHOICES, AS_OF, ORDER, fx.load_table(rates), force)


def _codes(out):
    return [i.code for i in out["issues"]]


def _landed(d, sid="DEMO-1"):
    return io_utf8.read_json(shipment.folder(d, sid) / LANDED_FILE)


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _error_codes(out):
    return [e["code"] for e in out.get("errors", [])]


def _set_qty(d, sid, no, qty):
    def change(s):
        return dataclasses.replace(s, lines=[dataclasses.replace(ln, qty=Decimal(qty)) if ln.no == no else ln
                                             for ln in s.lines])
    return shipment.update(d, sid, change)


# ------------------------------------------------------------------ a small shipment of our own
def _mini(d, lines, replies, origin_country="TR", linked=False):
    """A shipment T-1 whose goods are loaded at Mersin port, with the given price requests answered. ``lines`` is a
    list of (qty, gross_kg, origin); ``replies`` is a list of (supplier, [reply line dicts])."""
    raw = [{"description": "goods %d" % i, "qty": qty, "unit": "pcs", "gross_kg": kg, "loading_place": "Mersin port",
            "origin": origin} for i, (qty, kg, origin) in enumerate(lines, 1)]
    s = shipment.create(d, "T-1", {"lines": raw}, "lines", {
        "currency": "USD", "rule": "CIP", "named_place": "Tashkent", "mode": "road", "origin_country": origin_country,
        "destination": "UZ", "shipment_date": "2026-12-14", "promised_date": "2027-01-20"})
    if linked:
        s = dataclasses.replace(s, linked_docs=["proforma-1.json"])
        shipment.save(d, s)
    for sup in sorted({x for x, _ in replies}):
        contacts.add(d, contacts.from_dict({"id": sup, "role": "supplier", "name": "Fictional %s Ltd." % sup,
                                            "address_lines": ["Deneme Sk. 1", "Bursa"], "country": "TR"}))
    found = contacts.load(d)
    for sup in sorted({x for x, _ in replies}):
        wanted = sorted({ln["line"] for x, lns in replies if x == sup for ln in lns})
        sourcing.build_request(d, s, found[sup], wanted, demo_profile(), ["en"], date(2026, 12, 14), date(2027, 1, 5),
                               date(2026, 12, 18))
    for sup, lns in replies:
        data = {"request": "draft-" + sup, "supplier": sup, "received": "2026-12-15", "source": "email", "lines": lns}
        sourcing.record_reply(d, s.id, sourcing.read_reply(data, s, sourcing.load_request(d, s.id, data["request"])))
    return shipment.load(d, s.id)


def _rline(no, price, place="supplier_works", rule="EXW", origin="TR"):
    return {"line": no, "unit_price": price, "currency": "USD", "vat_included": False, "vat_rate": "0", "rule": rule,
            "price_place": place, "moq": None, "lead_days": 10, "valid_until": "2027-01-31", "origin": origin,
            "note": None}


def _mini_award(d, s, choices, force=False):
    return sourcing.award(d, s, choices, AS_OF, ORDER, None, force)


class GoldenAward(unittest.TestCase):
    def test_golden_award_writes_landed(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            out = _award(d, s, rates)
            self.assertTrue(out["landed_written"], out["issues"])
            lines = out["award"]["lines"]
            self.assertEqual({k: v["supplier"] for k, v in lines.items()}, {"1": "sup-a", "2": "sup-d", "3": "sup-e"})
            self.assertEqual([lines[k]["total_minor"] for k in "123"], [1428000, 696000, 543000])
            self.assertEqual([lines[k]["followed_recommendation"] for k in "123"], [True, True, True])
            self.assertEqual({lines[k]["origin"] for k in "123"}, {"TR"})
            self.assertEqual({lines[k]["date"] for k in "123"}, {"2026-12-14"})
            self.assertEqual([lines[k]["reply"] for k in "123"], ["draft-sup-a_1", "draft-sup-d_1", "draft-sup-e_1"])
            self.assertEqual([lines[k]["qty"] for k in "123"], ["1200", "800", "600"])
            data = _landed(d)
            self.assertEqual([x["exw_unit_price"] for x in data["lines"]], ["11.9000000000", "8.7000000000", "9.0500000000"])
            self.assertEqual([x["exw_line_total"] for x in data["lines"]], ["14280.00", "6960.00", "5430.00"])
            self.assertEqual(data["costs"], {k: None for k in landed.COMPONENTS})
            self.assertEqual((data["currency"], data["origin"], data["destination"], data["mode"], data["allocate_by"]),
                             ("USD", "TR", "UZ", "road", "weight"))
            self.assertEqual((data["extra_rates"], data["rates_file"], data["show_in"]), ([], None, None))
            self.assertEqual(io_utf8.read_json(shipment.folder(d, "DEMO-1") / "award.json"), out["award"])

    def test_award_follows_recommendation_flag(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            out = _award(d, s, rates, {1: "sup-a", 2: "sup-a", 3: "sup-e"})  # A on line 2 is knocked out, not D
            self.assertFalse(out["award"]["lines"]["2"]["followed_recommendation"])
            self.assertEqual(out["award"]["lines"]["2"]["total_minor"], 672000)

    def test_award_not_comparable_refused(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            with self.assertRaises(sourcing.SourcingError) as cm:
                _award(d, s, rates, {1: "sup-b", 2: "sup-d", 3: "sup-e"})
            self.assertEqual(cm.exception.code, "E_AWARD_NOT_COMPARABLE")
            self.assertIn("place differs", str(cm.exception))
            self.assertFalse((shipment.folder(d, "DEMO-1") / "award.json").exists())
            self.assertFalse((shipment.folder(d, "DEMO-1") / LANDED_FILE).exists())

    def test_award_choice_must_be_a_real_answer(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            for choices in ({1: "sup-d"}, {9: "sup-a"}, {1: ""}):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    _award(d, s, rates, choices)
                self.assertEqual(cm.exception.code, "E_AWARD_INVALID", choices)

    def test_knocked_out_award_warns(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            out = _award(d, s, rates, {1: "sup-c", 2: "sup-d", 3: "sup-e"})
            self.assertIn("W_AWARD_KNOCKED_OUT", _codes(out))
            warning = next(i for i in out["issues"] if i.code == "W_AWARD_KNOCKED_OUT")
            self.assertEqual(warning.line, 1)
            self.assertIn("MOQ", warning.message)
            self.assertEqual(out["award"]["lines"]["1"]["total_minor"], 1380000)  # the choice stands
            self.assertTrue(out["landed_written"])

    def test_priced_before_award_lists_doc(self):
        with temp_dir() as d:
            s, rates = _golden(d)  # created from the demo proforma, which is linked
            out = _award(d, s, rates)
            found = [i for i in out["issues"] if i.code == "W_PRICED_BEFORE_AWARD"]
            self.assertEqual(len(found), len(s.linked_docs))
            self.assertIn(s.linked_docs[0], found[0].message)
            self.assertIn("doc revise", found[0].message)
        with temp_dir() as d:
            s = _mini(d, [(100, 100, "TR")], [("sup-x", [_rline(1, "10.00", "Mersin port", "FCA")])])
            self.assertNotIn("W_PRICED_BEFORE_AWARD", _codes(_mini_award(d, s, {1: "sup-x"})))

    def test_partial_award_writes_nothing(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            out = _award(d, s, rates, {1: "sup-a"})
            self.assertFalse(out["landed_written"])
            self.assertIn("W_AWARD_PARTIAL", _codes(out))
            self.assertIn("2, 3", next(i.message for i in out["issues"] if i.code == "W_AWARD_PARTIAL"))
            self.assertFalse((shipment.folder(d, "DEMO-1") / LANDED_FILE).exists())
            self.assertEqual(list(out["award"]["lines"]), ["1"])
            # the lines awarded so far are kept, and the rest can follow later
            out = _award(d, s, rates, {2: "sup-d", 3: "sup-e"})
            self.assertTrue(out["landed_written"])
            self.assertNotIn("W_AWARD_PARTIAL", _codes(out))
            self.assertEqual([x["exw_line_total"] for x in _landed(d)["lines"]], ["14280.00", "6960.00", "5430.00"])

    def test_changed_award_needs_force(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            path = shipment.folder(d, "DEMO-1") / LANDED_FILE
            before = path.read_bytes()
            award_before = (shipment.folder(d, "DEMO-1") / "award.json").read_bytes()
            again = _award(d, s, rates)  # the same values: fine
            self.assertTrue(again["landed_written"])
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(shipment.ShipmentError) as cm:
                _award(d, s, rates, {1: "sup-a", 2: "sup-a", 3: "sup-e"})
            self.assertEqual(cm.exception.code, "E_AWARD_EXISTS")
            self.assertEqual(path.read_bytes(), before)  # nothing changed, the award record included
            self.assertEqual((shipment.folder(d, "DEMO-1") / "award.json").read_bytes(), award_before)
            out = _award(d, s, rates, {1: "sup-a", 2: "sup-a", 3: "sup-e"}, force=True)
            self.assertTrue(out["landed_written"])
            self.assertEqual([x["exw_line_total"] for x in _landed(d)["lines"]], ["14280.00", "6720.00", "5430.00"])

    def test_costs_that_were_filled_in_are_not_overwritten(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            path = shipment.folder(d, "DEMO-1") / LANDED_FILE
            data = io_utf8.read_json(path)
            data["costs"]["export_clearance"] = "150.00"
            io_utf8.atomic_write_json(path, data)
            with self.assertRaises(shipment.ShipmentError) as cm:
                _award(d, s, rates)
            self.assertEqual(cm.exception.code, "E_AWARD_EXISTS")


class Haulage(unittest.TestCase):
    def _flip(self, d):
        s = _mini(d, [(1200, 2040, "TR"), (800, 768, "TR")], [
            ("sup-x", [_rline(1, "10.00"), _rline(2, "5.00")]),
            ("sup-y", [_rline(1, "10.08", "Mersin port", "FCA")])])
        sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "USD", "a quote")
        return s

    def test_haulage_flip_warns(self):
        with temp_dir() as d:
            s = self._flip(d)
            both = _mini_award(d, s, {1: "sup-x", 2: "sup-x"})  # X wins both lines: haulage shared as compared
            self.assertEqual([both["award"]["lines"][k]["total_minor"] for k in "12"], [1207265, 400000 + 2735])
            self.assertNotIn("W_HAULAGE_FLIP", _codes(both))
        with temp_dir() as d:
            s = self._flip(d)
            out = _mini_award(d, s, {1: "sup-x"})  # X wins only line 1: all 100.00 falls on it
            self.assertEqual(out["award"]["lines"]["1"]["total_minor"], 1210000)
            flips = [i for i in out["issues"] if i.code == "W_HAULAGE_FLIP"]
            self.assertEqual([i.line for i in flips], [1])
            self.assertIn("sup-y", flips[0].message)
            self.assertIn("the choice stands", flips[0].message)

    def test_chosen_price_above_another_is_not_a_flip(self):
        with temp_dir() as d:
            s = self._flip(d)
            out = _mini_award(d, s, {1: "sup-y", 2: "sup-x"})  # the user prefers the dearer Y on line 1
            self.assertNotIn("W_HAULAGE_FLIP", _codes(out))
            self.assertEqual(out["award"]["lines"]["2"]["total_minor"], 400000 + 10000)  # X alone on line 2


class HaulageAcrossCalls(unittest.TestCase):
    """Awards build up over several calls; a supplier's haulage is counted once over every line it holds."""

    def _setup(self, d):
        s = _mini(d, [(1200, 2040, "TR"), (800, 768, "TR")], [
            ("sup-x", [_rline(1, "10.00"), _rline(2, "5.00")]),
            ("sup-y", [_rline(1, "10.08", "Mersin port", "FCA")])])
        sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "USD", "a quote")
        return s

    @staticmethod
    def _haulage(out, supplier="sup-x"):
        return {k: v["haulage_minor"] for k, v in out["award"]["lines"].items() if v["supplier"] == supplier}

    def test_two_calls_charge_the_haulage_once(self):
        with temp_dir() as d:
            s = self._setup(d)
            first = _mini_award(d, s, {1: "sup-x"})
            self.assertEqual(self._haulage(first), {"1": 10000})
            second = _mini_award(d, s, {2: "sup-x"})
            self.assertEqual(self._haulage(second), {"1": 7265, "2": 2735})
            self.assertEqual(sum(self._haulage(second).values()), 10000)
            self.assertTrue(second["landed_written"])
            totals = [x["exw_line_total"] for x in _landed(d, "T-1")["lines"]]
            self.assertEqual(totals, ["12072.65", "4027.35"])
            self.assertEqual(second["award"]["lines"]["1"]["date"], "2026-12-14")

    def test_moving_a_line_loses_no_haulage(self):
        with temp_dir() as d:
            s = self._setup(d)
            both = _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            self.assertEqual(sum(self._haulage(both).values()), 10000)
            with self.assertRaises(shipment.ShipmentError) as cm:  # the total changes: it needs --force
                _mini_award(d, s, {1: "sup-y"})
            self.assertEqual(cm.exception.code, "E_AWARD_EXISTS")
            moved = _mini_award(d, s, {1: "sup-y"}, force=True)
            self.assertEqual(self._haulage(moved), {"2": 10000})
            self.assertEqual(moved["award"]["lines"]["2"]["total_minor"], 410000)
            self.assertEqual(moved["award"]["lines"]["1"]["total_minor"], 1209600)

    def test_a_stale_line_awarded_again_shares_the_haulage_again(self):
        with temp_dir() as d:
            s = self._setup(d)
            _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            _set_qty(d, "T-1", 1, "1000")
            out = _mini_award(d, s, {1: "sup-x"}, force=True)
            self.assertNotIn("W_AWARD_STALE", _codes(out))
            self.assertEqual(sum(self._haulage(out).values()), 10000)

    def test_a_stale_line_is_not_refreshed_by_another_award(self):
        with temp_dir() as d:
            s = self._setup(d)
            _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            _set_qty(d, "T-1", 1, "1000")
            out = _mini_award(d, s, {2: "sup-x"}, force=True)
            self.assertIn("W_AWARD_STALE", _codes(out))
            self.assertEqual(out["award"]["lines"]["1"]["qty"], "1200")


class EarlierLinesThatCannotBeKept(unittest.TestCase):
    """An earlier award whose reply has gone, or cannot be compared now, is stale: never carried on silently."""

    def _three(self, d):
        s = _mini(d, [(1200, 2040, "TR"), (800, 768, "TR"), (600, 880, "TR")], [
            ("sup-x", [_rline(1, "10.00"), _rline(2, "5.00"), _rline(3, "4.00")])])
        sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "USD", "a quote")
        return s

    def _requote(self, d, s, price, currency="USD"):
        line = dict(_rline(1, price), currency=currency)
        data = {"request": "draft-sup-x", "supplier": "sup-x", "received": "2026-12-16", "source": "email", "lines": [line]}
        sourcing.record_reply(d, s.id, sourcing.read_reply(data, s, sourcing.load_request(d, s.id, "draft-sup-x")))

    def test_a_requote_that_cannot_be_compared_blocks_the_landed_input(self):
        with temp_dir() as d:
            s = self._three(d)
            _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            self._requote(d, s, "9.00", "EUR")  # no rate table: not comparable
            out = _mini_award(d, s, {3: "sup-x"})
            stale = [i for i in out["issues"] if i.code == "W_AWARD_STALE"]
            self.assertEqual([i.line for i in stale], [1])
            self.assertIn("draft-sup-x_1", stale[0].message)
            self.assertFalse(out["landed_written"])
            self.assertFalse((shipment.folder(d, "T-1") / LANDED_FILE).exists())
            self.assertEqual(out["award"]["lines"]["1"]["reply"], "draft-sup-x_1")  # not switched to the newer reply
            code, shown = _cli(["shipment", "show", "--data", str(d), "--id", "T-1"])
            self.assertEqual([w["line"] for w in shown["warnings"]], [1])
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.write_landed(d, shipment.load(d, "T-1"), {"lines": []}, force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            with self.assertRaises(sourcing.SourcingError) as cm:  # and it cannot be awarded again on that answer
                _mini_award(d, s, {1: "sup-x"})
            self.assertEqual(cm.exception.code, "E_AWARD_NOT_COMPARABLE")

    def test_a_newer_reply_is_never_switched_to_silently(self):
        with temp_dir() as d:
            s = self._three(d)
            _mini_award(d, s, {1: "sup-x", 2: "sup-x", 3: "sup-x"})
            before = _landed(d, "T-1")
            self._requote(d, s, "9.00")  # comparable, and cheaper
            out = _mini_award(d, s, {2: "sup-x"}, force=True)
            self.assertEqual(out["award"]["lines"]["1"]["reply"], "draft-sup-x_1")
            self.assertEqual(out["award"]["lines"]["1"]["goods_minor"], 1200000)
            self.assertIn("W_AWARD_STALE", _codes(out))
            self.assertFalse(out["landed_written"])
            self.assertEqual(_landed(d, "T-1"), before)

    def test_a_reply_that_needs_a_rate_that_is_not_given_now(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            out = sourcing.award(d, s, {2: "sup-d"}, AS_OF, ORDER, None, True)  # no rate table this time
            self.assertEqual([i.line for i in out["issues"] if i.code == "W_AWARD_STALE"], [1, 3])
            self.assertIn("cannot be compared now", next(i.message for i in out["issues"] if i.code == "W_AWARD_STALE"))
            self.assertFalse(out["landed_written"])
            self.assertEqual(out["award"]["lines"]["1"]["total_minor"], 1428000)


class QuantityChangedThenSetBack(unittest.TestCase):
    def test_the_stale_mark_survives_the_quantity_being_set_back(self):
        with temp_dir() as d:
            s = _mini(d, [(1200, 2040, "TR"), (800, 768, "TR"), (600, 880, "TR")], [
                ("sup-x", [_rline(1, "10.00"), _rline(2, "5.00"), _rline(3, "4.00")])])
            sourcing.add_haulage(d, s.id, "sup-x", Decimal("100.00"), "USD", "a quote")
            _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            _set_qty(d, "T-1", 1, "1000")
            out = _mini_award(d, s, {3: "sup-x"})  # line 1 is skipped: marked, not refreshed
            self.assertEqual(out["award"]["lines"]["1"]["qty"], "1200")
            self.assertIn("quantity changed", out["award"]["lines"]["1"]["stale"])
            _set_qty(d, "T-1", 1, "1200")  # set back
            code, shown = _cli(["shipment", "show", "--data", str(d), "--id", "T-1"])
            self.assertEqual([w["line"] for w in shown["warnings"]], [1])
            s2 = shipment.load(d, "T-1")
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.write_landed(d, s2, shipment.landed_input(s2, shipment.load_award(d, "T-1"), None), force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            self.assertFalse((shipment.folder(d, "T-1") / LANDED_FILE).exists())
            again = _mini_award(d, s, {1: "sup-x"})  # awarding the line again clears it
            self.assertNotIn("stale", again["award"]["lines"]["1"])
            self.assertTrue(again["landed_written"])
            self.assertEqual(sum(v["haulage_minor"] for v in again["award"]["lines"].values()), 10000)
            code, shown = _cli(["shipment", "show", "--data", str(d), "--id", "T-1"])
            self.assertEqual(shown["warnings"], [])


class CargoFromTheReply(unittest.TestCase):
    def _packed(self, **over):
        line = _rline(1, "10.00", "Mersin port", "FCA")
        line["packing"] = dict({"pcs_per_box": 10, "box_cm": ["40", "30", "20"], "net_kg_per_box": "4.5",
                                "gross_kg_per_box": "5.0"}, **over)
        return line

    def test_packing_and_origin_fill_what_the_line_has_not(self):
        with temp_dir() as d:
            s = _mini(d, [(100, 100, "TR")], [("sup-x", [self._packed()])])
            shipment.update(d, "T-1", lambda x: dataclasses.replace(x, lines=[dataclasses.replace(
                x.lines[0], net_kg=None, gross_kg=Decimal("123"), origin=None)]))
            out = _mini_award(d, s, {1: "sup-x"})
            line = shipment.load(d, "T-1").lines[0]
            self.assertEqual((line.boxes, line.net_kg, line.gross_kg, line.origin), (10, Decimal("45.0"), Decimal("123"), "TR"))
            self.assertEqual((line.box_cm, line.cbm), (["40", "30", "20"], "0.240000"))
            self.assertIn("W_CARGO_FILLED", _codes(out))
            self.assertEqual(Decimal(_landed(d, "T-1")["lines"][0]["net_kg"]), Decimal("45"))  # the landed input carries it

    def test_weights_are_exact_for_a_part_filled_box(self):
        with temp_dir() as d:
            s = _mini(d, [(105, 100, "TR")], [("sup-x", [self._packed()])])
            shipment.update(d, "T-1", lambda x: dataclasses.replace(x, lines=[dataclasses.replace(
                x.lines[0], net_kg=None, gross_kg=None, boxes=None)]))
            _mini_award(d, s, {1: "sup-x"})
            line = shipment.load(d, "T-1").lines[0]
            # 11 boxes; net 105 x 4.5 / 10 = 47.25 kg; gross = net + 11 x (5.0 - 4.5) = 52.75 kg
            self.assertEqual((line.boxes, line.net_kg, line.gross_kg), (11, Decimal("47.25"), Decimal("52.75")))

    def test_gross_follows_the_users_own_net(self):
        with temp_dir() as d:
            s = _mini(d, [(105, 100, "TR")], [("sup-x", [self._packed()])])
            shipment.update(d, "T-1", lambda x: dataclasses.replace(x, lines=[dataclasses.replace(
                x.lines[0], net_kg=Decimal("50"), gross_kg=None, boxes=None)]))
            _mini_award(d, s, {1: "sup-x"})
            line = shipment.load(d, "T-1").lines[0]
            self.assertEqual((line.net_kg, line.gross_kg), (Decimal("50"), Decimal("55.5")))  # 50 + 11 x 0.5

    def test_the_users_own_figures_stay(self):
        with temp_dir() as d:
            s = _mini(d, [(100, 100, "TR")], [("sup-x", [self._packed()])])
            shipment.update(d, "T-1", lambda x: dataclasses.replace(x, lines=[dataclasses.replace(
                x.lines[0], boxes=7, net_kg=Decimal("9"), box_cm=["1", "2", "3"], cbm="0.5")]))
            out = _mini_award(d, s, {1: "sup-x"})
            line = shipment.load(d, "T-1").lines[0]
            self.assertEqual((line.boxes, line.net_kg, line.box_cm, line.cbm), (7, Decimal("9"), ["1", "2", "3"], "0.5"))
            self.assertNotIn("W_CARGO_FILLED", [i.code for i in out["issues"] if "box" in i.message])

    def test_an_old_shipment_file_without_the_new_fields_loads(self):
        with temp_dir() as d:
            s = _mini(d, [(100, 100, "TR")], [])
            path = shipment.folder(d, "T-1") / shipment.FILE_NAME
            data = io_utf8.read_json(path)
            for ln in data["lines"]:
                ln.pop("box_cm", None)
                ln.pop("cbm", None)
            io_utf8.atomic_write_json(path, data)
            self.assertEqual(shipment.load(d, "T-1").lines[0].box_cm, None)


class FeasibilityOnAnAward(unittest.TestCase):
    def test_volume_half_follows_the_award_totals(self):
        from caravan import feasibility
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            data = _landed(d)
            demo = io_utf8.read_json(DEMO / "landed-input.json")
            data["costs"] = demo["costs"]
            half = {"volume_percent": 50}
            got = landed.compute(feasibility._change(data, half), date(2026, 12, 6))
            base = landed.compute(feasibility._change(demo, half), date(2026, 12, 6))
            self.assertEqual([x["goods"] for x in got["lines"]], [714000, 348000, 271500])
            self.assertEqual(got["at_rule"]["CIP"], 1465500)
            self.assertEqual(got["at_rule"], base["at_rule"])

    def test_the_total_is_scaled_once_half_up(self):
        from caravan import feasibility
        data = {"currency": "USD", "lines": [{"qty": "3", "exw_unit_price": "3.3366666667", "exw_line_total": "10.01"}]}
        out = feasibility._change(data, {"volume_percent": 50})
        self.assertEqual((out["lines"][0]["qty"], out["lines"][0]["exw_line_total"]), ("2", "6.67"))  # 10.01 x 2 / 3


class SmallFixes(unittest.TestCase):
    def test_a_unicode_digit_in_choose_is_an_input_error(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            code, out = _cli(["rfq", "award", "--data", str(d), "--shipment", "DEMO-1", "--choose", "\u00b2=sup-a",
                              "--rates", str(rates), "--order-date", "2026-12-14", "--as-of", "2026-12-14"])
            self.assertEqual((code, _error_codes(out)), (2, ["E_INPUT_INVALID"]))

    def test_a_bad_total_in_award_json_is_a_coded_error(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            path = shipment.folder(d, "DEMO-1") / "award.json"
            for bad in ("abc", True, 1.5):
                data = io_utf8.read_json(path)
                data["lines"]["1"]["total_minor"] = bad
                io_utf8.atomic_write_json(path, data)
                with self.assertRaises(shipment.ShipmentError) as cm:
                    shipment.load_award(d, "DEMO-1")
                self.assertEqual(cm.exception.code, "E_AWARD_INVALID")
            for name, bad in (("goods_minor", "x"), ("haulage_minor", True), ("haulage_minor", None)):
                data = io_utf8.read_json(path)
                data["lines"]["1"]["total_minor"] = 1428000
                data["lines"]["1"][name] = bad
                io_utf8.atomic_write_json(path, data)
                with self.assertRaises(shipment.ShipmentError) as cm:
                    shipment.load_award(d, "DEMO-1")
                self.assertEqual(cm.exception.code, "E_AWARD_INVALID", (name, bad))
                data["lines"]["1"][name] = 0
                io_utf8.atomic_write_json(path, data)

    def test_a_sheet_failure_writes_nothing(self):
        from caravan import sheets
        with temp_dir() as d:
            s, rates = _golden(d)
            real = sheets.write

            def broken(*a, **k):
                raise sheets.SheetError([sourcing.Issue("E_SHEET_INVALID", "error", "read-back differs")])
            sheets.write = broken
            self.addCleanup(setattr, sheets, "write", real)
            code, out = _cli(["rfq", "award", "--data", str(d), "--shipment", "DEMO-1", "--choose",
                              "1=sup-a,2=sup-d,3=sup-e", "--rates", str(rates), "--order-date", "2026-12-14",
                              "--as-of", "2026-12-14"])
            self.assertEqual((code, _error_codes(out)), (2, ["E_SHEET_INVALID"]))
            folder = shipment.folder(d, "DEMO-1")
            self.assertFalse((folder / "award.json").exists())
            self.assertFalse((folder / LANDED_FILE).exists())


class Origin(unittest.TestCase):
    def test_origin_warnings(self):
        with temp_dir() as d:  # differs from the line, and the awarded lines are not one origin
            s = _mini(d, [(100, 100, "TR"), (100, 100, "TR")], [
                ("sup-x", [_rline(1, "10.00", "Mersin port", "FCA", origin="CN"),
                           _rline(2, "10.00", "Mersin port", "FCA", origin="TR")])])
            out = _mini_award(d, s, {1: "sup-x", 2: "sup-x"})
            self.assertEqual(sorted(i.code for i in out["issues"] if i.code.startswith("W_ORIGIN")),
                             ["W_ORIGIN_DIFFERS", "W_ORIGIN_MIXED"])
            differs = next(i for i in out["issues"] if i.code == "W_ORIGIN_DIFFERS")
            self.assertEqual(differs.line, 1)
            self.assertIn("CN", differs.message)
            self.assertEqual(out["award"]["lines"]["1"]["origin"], "CN")
            self.assertEqual(_landed(d, "T-1")["origin"], "TR")  # the landed input keeps the shipment's origin
        with temp_dir() as d:  # the reply gives none
            s = _mini(d, [(100, 100, "TR")], [("sup-x", [_rline(1, "10.00", "Mersin port", "FCA", origin=None)])])
            out = _mini_award(d, s, {1: "sup-x"})
            self.assertEqual([i.code for i in out["issues"] if i.code.startswith("W_ORIGIN")], ["W_ORIGIN_UNKNOWN"])
            self.assertIsNone(out["award"]["lines"]["1"]["origin"])
        with temp_dir() as d:  # one origin, but not the landed input's
            s = _mini(d, [(100, 100, "CN")], [("sup-x", [_rline(1, "10.00", "Mersin port", "FCA", origin="CN")])],
                      origin_country="TR")
            out = _mini_award(d, s, {1: "sup-x"})
            self.assertEqual([i.code for i in out["issues"] if i.code.startswith("W_ORIGIN")], ["W_ORIGIN_MIXED"])
        with temp_dir() as d:  # all agree: silent
            s = _mini(d, [(100, 100, "TR")], [("sup-x", [_rline(1, "10.00", "Mersin port", "FCA")])])
            self.assertEqual([i.code for i in _mini_award(d, s, {1: "sup-x"})["issues"]], [])


class Stale(unittest.TestCase):
    def test_stale_after_qty_change(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            _award(d, s, rates)
            path = shipment.folder(d, "DEMO-1") / LANDED_FILE
            before = path.read_bytes()
            self.assertEqual(shipment.stale_lines(shipment.load(d, "DEMO-1"), shipment.load_award(d, "DEMO-1")), [])
            s = _set_qty(d, "DEMO-1", 1, "1500")
            # shipment show says so
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", "DEMO-1"])
            self.assertEqual(code, 0)
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_AWARD_STALE"])
            self.assertEqual(out["warnings"][0]["line"], 1)
            self.assertIn("1200", out["warnings"][0]["message"])
            self.assertIn("1500", out["warnings"][0]["message"])
            # a landed write from the stale award is refused
            landed_data = io_utf8.read_json(path)
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.write_landed(d, s, landed_data, force=True)
            self.assertEqual(cm.exception.code, "E_AWARD_STALE")
            # awarding other lines warns, and does not rewrite the landed input from the stale line
            out = _award(d, s, rates, {2: "sup-d"})
            self.assertIn("W_AWARD_STALE", _codes(out))
            self.assertFalse(out["landed_written"])
            self.assertEqual(path.read_bytes(), before)
            # awarding the line again clears it
            out = _award(d, s, rates, {1: "sup-a"}, force=True)
            self.assertNotIn("W_AWARD_STALE", _codes(out))
            self.assertTrue(out["landed_written"])
            self.assertEqual(_landed(d)["lines"][0]["exw_line_total"], "17850.00")  # 1500 x 11.90
            code, shown = _cli(["shipment", "show", "--data", str(d), "--id", "DEMO-1"])
            self.assertEqual(shown["warnings"], [])

    def test_show_without_an_award_is_silent(self):
        with temp_dir() as d:
            _golden(d)
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", "DEMO-1"])
            self.assertEqual((code, out["warnings"]), (0, []))


class LandedInput(unittest.TestCase):
    def _award_dict(self, **lines):
        return {"shipment": "T-1", "lines": {k: dict({"supplier": "s", "reply": "r", "total_minor": 100, "qty": "3",
                                                      "origin": None, "followed_recommendation": True,
                                                      "date": "2026-12-14"}, **v) for k, v in lines.items()}}

    def test_none_until_every_line_is_awarded(self):
        with temp_dir() as d:
            s = _mini(d, [(3, 10, "TR"), (3, 10, "TR")], [])
            self.assertIsNone(shipment.landed_input(s, None, None))
            self.assertIsNone(shipment.landed_input(s, self._award_dict(**{"1": {}}), None))
            self.assertIsNotNone(shipment.landed_input(s, self._award_dict(**{"1": {}, "2": {}}), None))

    def test_unit_price_is_total_over_qty_to_ten_places(self):
        with temp_dir() as d:
            s = _mini(d, [(3, 10, "TR")], [])
            data = shipment.landed_input(s, self._award_dict(**{"1": {"total_minor": 100001}}), None)
            self.assertEqual(data["lines"][0]["exw_line_total"], "1000.01")
            self.assertEqual(data["lines"][0]["exw_unit_price"], "333.3366666667")  # 1000.01 / 3, half up

    def test_costs_come_from_the_freight_award(self):
        with temp_dir() as d:
            s = _mini(d, [(3, 10, "TR")], [])
            freight = {"costs": {"export_clearance": "150.00", "main_carriage": "1050.00", "insurance": "120.00",
                                 "unloading_at_destination": "60.00", "import_clearance": "200.00"}}
            data = shipment.landed_input(s, self._award_dict(**{"1": {}}), freight)
            self.assertEqual(data["costs"], freight["costs"])


class Equality(unittest.TestCase):
    """Review: the goods in the landed cost, the quotation and the pricing all agree with the award's totals."""

    def _with_demo_costs(self, d, s, rates):
        _award(d, s, rates)
        data = _landed(d)
        data["costs"] = io_utf8.read_json(DEMO / "landed-input.json")["costs"]
        return data

    def test_award_input_gives_the_demo_cip_total(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            data = self._with_demo_costs(d, s, rates)
            got = landed.compute(data, date(2026, 12, 6))
            base = landed.compute(io_utf8.read_json(DEMO / "landed-input.json"), date(2026, 12, 6))
            self.assertEqual(got["at_rule"]["CIP"], 2799000)
            self.assertEqual([x["goods"] for x in got["lines"]], [1428000, 696000, 543000])
            for key in ("at_rule", "totals"):
                self.assertEqual(got[key], base[key])
            for a, b in zip(got["lines"], base["lines"]):
                self.assertEqual({k: v for k, v in a.items() if k != "exw_unit_price"},
                                 {k: v for k, v in b.items() if k != "exw_unit_price"})

    def test_quotation_and_pricing_agree_with_the_landed_figure(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            data = self._with_demo_costs(d, s, rates)
            got = landed.compute(data, date(2026, 12, 6))
            base = landed.compute(io_utf8.read_json(DEMO / "landed-input.json"), date(2026, 12, 6))
            quoted = pricing.quote(got, "CIP", Decimal("19.34"))
            self.assertEqual(quoted, pricing.quote(base, "CIP", Decimal("19.34")))
            # every line's cost the quote starts from is the award's total plus its freight share
            self.assertEqual(sum(x["cost"] for x in quoted["lines"]), 2799000)

    def test_unit_price_times_qty_gives_back_the_total(self):
        """The goods written as qty x exw_unit_price (docmodel, feasibility and pricing recompute that way) equal the
        award's total to the minor unit, for any quantity the landed input accepts below 1E+8."""
        for total_minor, qty in ((100001, 3), (1, 7), (999999999, 11), (1428000, 1200), (12345, 99999999),
                                 (50000001, 13), (2, 3)):
            with temp_dir() as d:
                s = _mini(d, [(qty, 10, "TR")], [])
                data = shipment.landed_input(s, {"shipment": "T-1", "lines": {"1": {
                    "supplier": "s", "reply": "r", "total_minor": total_minor, "qty": str(qty), "origin": None,
                    "followed_recommendation": True, "date": "2026-12-14"}}}, None)
                line = data["lines"][0]
                self.assertEqual(money.line_minor(Decimal(line["qty"]), Decimal(line["exw_unit_price"]), "USD"),
                                 total_minor, (total_minor, qty))
                self.assertEqual(money.to_minor(Decimal(line["exw_line_total"]), "USD"), total_minor)


class Locking(unittest.TestCase):
    def _spy_lock_held_on(self, d, owner, name):
        """Patch ``owner.name`` so that it notes whether the shipment's lock was held when it was called."""
        seen = []
        real = getattr(owner, name)
        lock_file = shipment.folder(d, "DEMO-1") / ".lock.lock"

        def spy(*a, **k):
            seen.append(lock_file.exists())
            return real(*a, **k)
        setattr(owner, name, spy)
        self.addCleanup(setattr, owner, name, real)
        return seen

    def test_loading_reads_and_writes_under_one_lock(self):
        with temp_dir() as d:
            _golden(d)
            seen = self._spy_lock_held_on(d, shipment, "load")
            code, out = _cli(["shipment", "loading", "--data", str(d), "--id", "DEMO-1", "--line", "1",
                              "--place", "Mersin port"])
            self.assertEqual(code, 0, out)
            self.assertTrue(seen and all(seen), seen)
            self.assertEqual(shipment.load(d, "DEMO-1").lines[0].loading_place, "Mersin port")

    def test_update_holds_the_lock_while_the_change_is_made(self):
        with temp_dir() as d:
            _golden(d)

            def change(s):
                with self.assertRaises(LockTimeout):
                    with FileLock(shipment.folder(d, s.id) / ".lock", timeout=0.2):
                        pass
                return s
            shipment.update(d, "DEMO-1", change)
            with FileLock(shipment.folder(d, "DEMO-1") / ".lock", timeout=0.2):  # and it is let go again
                pass

    def test_award_reads_and_writes_under_one_lock(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            seen = self._spy_lock_held_on(d, shipment, "load")
            seen += self._spy_lock_held_on(d, sourcing, "current_replies")
            _award(d, s, rates)
            self.assertTrue(seen and all(seen), seen)

    def test_award_cli_holds_the_lock_from_the_first_read(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            seen = self._spy_lock_held_on(d, shipment, "load")
            code, out = _cli(["rfq", "award", "--data", str(d), "--shipment", "DEMO-1", "--choose",
                              "1=sup-a,2=sup-d,3=sup-e", "--rates", str(rates), "--order-date", "2026-12-14",
                              "--as-of", "2026-12-14"])
            self.assertEqual(code, 0, out)
            self.assertTrue(seen and all(seen), seen)


class CorruptFiles(unittest.TestCase):
    def test_a_corrupt_decimal_is_a_shipment_error(self):
        with temp_dir() as d:
            _golden(d)
            path = shipment.folder(d, "DEMO-1") / shipment.FILE_NAME
            data = io_utf8.read_json(path)
            data["lines"][0]["qty"] = "12x00"
            io_utf8.atomic_write_json(path, data)
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.load(d, "DEMO-1")
            self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            code, out = _cli(["shipment", "show", "--data", str(d), "--id", "DEMO-1"])
            self.assertEqual((code, _error_codes(out)), (2, ["E_SHIPMENT_INVALID"]))

    def test_a_corrupt_decimal_in_a_reply_or_haulage_is_a_sourcing_error(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            reply = next((shipment.folder(d, "DEMO-1") / "replies").glob("draft-sup-a_*.json"))
            data = io_utf8.read_json(reply)
            data["lines"][0]["unit_price"] = "5x"
            io_utf8.atomic_write_json(reply, data)
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.current_replies(d, "DEMO-1")
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
        with temp_dir() as d:
            s, rates = _golden(d)
            sourcing.add_haulage(d, "DEMO-1", "sup-a", Decimal("10.00"), "TRY", "a call")
            path = shipment.folder(d, "DEMO-1") / "haulage.json"
            data = io_utf8.read_json(path)
            data["sup-a"]["amount_minor"] = "x"
            io_utf8.atomic_write_json(path, data)
            with self.assertRaises(sourcing.SourcingError) as cm:
                sourcing.load_haulage(d, "DEMO-1")
            self.assertEqual(cm.exception.code, "E_HAULAGE_INVALID")


class AwardCommand(unittest.TestCase):
    def _argv(self, d, rates, choose, *extra):
        return ["rfq", "award", "--data", str(d), "--shipment", "DEMO-1", "--choose", choose, "--rates", str(rates),
                "--order-date", "2026-12-14", "--as-of", "2026-12-14"] + list(extra)

    def test_award_command_writes_landed_and_a_workings_sheet(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            code, out = _cli(self._argv(d, rates, "1=sup-a,2=sup-d,3=sup-e"))
            self.assertEqual(code, 0, out)
            self.assertTrue(out["landed_written"])
            self.assertEqual(Path(out["landed_file"]), (shipment.folder(d, "DEMO-1") / LANDED_FILE).resolve())
            self.assertEqual(out["award"]["lines"]["1"]["total_minor"], 1428000)
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_PRICED_BEFORE_AWARD"])
            html, xlsx = Path(out["html"]), Path(out["xlsx"])
            self.assertEqual(html.parent, d / "workings")
            self.assertEqual(xlsx.parent, d / "workings")
            text = html.read_text(encoding="utf-8")
            for needle in ("sup-a", "14,280.00", "6,960.00", "5,430.00"):
                self.assertIn(needle, text)
            self.assertNotIn("Kurmaca", text)  # a workings sheet: no brand
            self.assertFalse(list((d / "documents").glob("*")) if (d / "documents").exists() else [])

    def test_award_command_errors_exit_2_and_write_nothing(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            code, out = _cli(self._argv(d, rates, "1=sup-b,2=sup-d,3=sup-e"))
            self.assertEqual((code, _error_codes(out)), (2, ["E_AWARD_NOT_COMPARABLE"]))
            code, out = _cli(self._argv(d, rates, "1=sup-a,2"))
            self.assertEqual((code, _error_codes(out)), (2, ["E_INPUT_INVALID"]))
            code, out = _cli(self._argv(d, rates, "1=sup-a,1=sup-b"))
            self.assertEqual((code, _error_codes(out)), (2, ["E_INPUT_INVALID"]))
            self.assertFalse((shipment.folder(d, "DEMO-1") / "award.json").exists())
            self.assertFalse((d / "workings").exists())

    def test_award_command_needs_force_for_a_changed_award(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            self.assertEqual(_cli(self._argv(d, rates, "1=sup-a,2=sup-d,3=sup-e"))[0], 0)
            code, out = _cli(self._argv(d, rates, "1=sup-a,2=sup-a,3=sup-e"))
            self.assertEqual((code, _error_codes(out)), (2, ["E_AWARD_EXISTS"]))
            code, out = _cli(self._argv(d, rates, "1=sup-a,2=sup-a,3=sup-e", "--force"))
            self.assertEqual(code, 0, out)
            self.assertIn("W_AWARD_KNOCKED_OUT", [w["code"] for w in out["warnings"]])


if __name__ == "__main__":
    unittest.main()
