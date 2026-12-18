"""Forwarder replies, other sources and the freight comparison (Plan 4, Task 10). The golden figures are worked by hand in
the plan: forwarder X 1,320.00 USD recommended; forwarder Y 1,285.19 USD knocked out (arrives 2027-01-21, after the
promised 2027-01-20) with "customs escort" not placed."""
import contextlib
import dataclasses
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.helpers import demo_profile, run_cli, temp_dir
from tests.test_freight_request import ISSUE, REPLY_BY, _golden_with_boxes
from tests.test_sourcing_compare import AS_OF, DEMO, ORDER

from caravan import cli, contacts, freight, fx, io_utf8, labels, landed, shipment, sheets, sourcing
from caravan.freight import Charge, FreightError, FreightReply
from caravan.lock import FileLock, LockTimeout

FIX = Path(__file__).parent / "fixtures" / "freight" / "golden"
LATEST_READY = date(2027, 1, 3)
SID = "DEMO-1"


def _world(d, replies=True, other=True):
    """The golden shipment, requests to two forwarders, their replies and the insurer's amount."""
    s, rates = _golden_with_boxes(d)
    s = shipment.update(d, SID, lambda x: dataclasses.replace(x, promised_date="2027-01-20"))  # the golden promise
    for c in json.loads((FIX / "contacts.json").read_text(encoding="utf-8")):
        contacts.add(d, contacts.from_dict(c))
    found = contacts.load(d)
    for fid in ("fwd-x", "fwd-y"):
        freight.build_request(d, s, found[fid], demo_profile(), ["en"], ISSUE, REPLY_BY, "FTL", False, ORDER)
    if replies:
        for data in json.loads((FIX / "replies.json").read_text(encoding="utf-8")):
            req = freight.load_request(d, SID, data["request"])
            freight.record_reply(d, SID, freight.read_reply(data, s, req))
    if other:
        o = json.loads((FIX / "other.json").read_text(encoding="utf-8"))
        freight.add_other_source(d, SID, o["item"], Decimal(o["amount"]), o["currency"], o["source"])
    return SimpleNamespace(d=d, s=shipment.load(d, SID), rates=rates, table=fx.load_table(rates))


def _compare(w, replies=None, others=None, table="table", s=None, as_of=AS_OF, latest=LATEST_READY):
    if replies is None:
        replies, _ = freight.current_replies(w.d, SID)
    if others is None:
        others = freight.load_other_sources(w.d, SID)
    return freight.compare(s or w.s, replies, others, w.table if table == "table" else table, as_of, latest)


def _by_forwarder(cands):
    return {c.forwarder_id: c for c in cands}


def _fr(rid="R_1", fwd="fwd-t", cur="USD", items=None, others=(), transit=10, valid="2027-02-01", received="2026-12-16",
        request="req-t"):
    """A reply built in memory; ``items`` are given as text."""
    base = {c: None for c in landed.COMPONENTS}
    base.update({k: Decimal(v) for k, v in (items or {}).items()})
    return FreightReply(id=rid, request=request, forwarder_id=fwd, received=received, source="email", currency=cur,
                        items=base, others=list(others), transit_days=transit, valid_until=valid, free_days=None,
                        conditions=None)


def _code(testcase, call):
    with testcase.assertRaises(FreightError) as cm:
        call()
    return cm.exception.code


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Golden(unittest.TestCase):
    def test_golden_freight_comparison(self):
        with temp_dir() as d:
            w = _world(d)
            cands, recommended = _compare(w)
            self.assertEqual(recommended, "fwd-x")
            by = _by_forwarder(cands)
            x, y = by["fwd-x"], by["fwd-y"]
            self.assertEqual((x.status, x.seller_total_minor, x.arrival), ("comparable", 132000, "2027-01-15"))
            self.assertEqual(x.items_minor, {"export_clearance": 15000, "main_carriage": 105000, "insurance": 12000,
                                             "unloading_at_destination": 6000, "import_clearance": 20000})
            self.assertEqual(x.item_source["insurance"], "other")
            self.assertEqual(x.item_source["main_carriage"], "forwarder")
            self.assertEqual(x.unplaced, [])
            self.assertEqual((y.status, y.seller_total_minor, y.arrival), ("knocked_out", 128519, "2027-01-21"))
            self.assertEqual((y.items_minor["export_clearance"], y.items_minor["main_carriage"]), (14706, 101813))
            self.assertIsNone(y.items_minor["unloading_at_destination"])
            self.assertEqual(y.unplaced, ["customs escort"])
            self.assertTrue(any("2027-01-21" in r and "2027-01-20" in r for r in y.reasons), y.reasons)
            self.assertEqual([c.forwarder_id for c in cands], ["fwd-x", "fwd-y"])  # comparable, then knocked out

    def test_latest_ready_is_the_latest_pickup(self):
        with temp_dir() as d:
            w = _world(d)
            award = shipment.load_award(d, SID)
            cur, sup = sourcing.current_replies(d, SID)
            points = freight.pickups(w.s, award, cur + sup, contacts.load(d), ORDER)
            self.assertEqual(freight.latest_ready(points), LATEST_READY)
            points[0].ready_date = None  # one pickup without a date: the latest is not known
            self.assertIsNone(freight.latest_ready(points))
            self.assertIsNone(freight.latest_ready([]))

    def test_a_stale_award_line_is_not_read_as_current(self):
        with temp_dir() as d:
            w = _world(d)
            path = shipment.folder(d, SID) / "award.json"
            award = json.loads(path.read_text(encoding="utf-8"))
            award["lines"]["2"]["stale"] = "the quantity changed after the award"
            path.write_text(json.dumps(award), encoding="utf-8")
            cur, sup = sourcing.current_replies(d, SID)
            points = freight.pickups(w.s, shipment.load_award(d, SID), cur + sup, contacts.load(d), ORDER)
            self.assertTrue(any(p.ready_date is None and p.line_nos == [2] for p in points), points)
            self.assertIsNone(freight.latest_ready(points))  # so no arrival is checked against a stale ready date


class Rules(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d)
        self.addCleanup(self._tmp.__exit__, None, None, None)

    def test_missing_import_clearance_under_ddp_not_comparable(self):
        s = dataclasses.replace(self.w.s, rule="DDP")
        cands, recommended = _compare(self.w, s=s)
        by = _by_forwarder(cands)
        self.assertEqual(by["fwd-y"].status, "not_comparable")
        self.assertIsNone(by["fwd-y"].seller_total_minor)
        self.assertTrue(any("import_clearance" in r for r in by["fwd-y"].reasons), by["fwd-y"].reasons)
        self.assertEqual((by["fwd-x"].status, by["fwd-x"].seller_total_minor), ("comparable", 140000))  # 150+1050+200
        self.assertEqual(recommended, "fwd-x")
        self.assertEqual(cands[-1].forwarder_id, "fwd-y")  # not comparable last

    def test_other_source_fills_gap(self):
        cands, _ = _compare(self.w, others={})
        x = _by_forwarder(cands)["fwd-x"]
        self.assertEqual((x.status, x.seller_total_minor), ("not_comparable", None))
        self.assertTrue(any("insurance" in r for r in x.reasons), x.reasons)
        self.assertIsNone(x.items_minor["insurance"])
        # a source in another currency is converted on its own, half up: 100.00 EUR x 45.25 / 40 = 113.125 -> 113.13
        self.freight_other = freight.add_other_source(self.d, SID, "insurance", Decimal("100.00"), "EUR", "insurer")
        cands, rec = _compare(self.w)
        x = _by_forwarder(cands)["fwd-x"]
        self.assertEqual((x.items_minor["insurance"], x.seller_total_minor), (11313, 15000 + 105000 + 11313))
        self.assertEqual(rec, "fwd-x")

    def test_forwarders_own_amount_beats_other_source(self):
        mine = _fr(items={"export_clearance": "150.00", "main_carriage": "1050.00", "insurance": "90.00"})
        cands, _ = _compare(self.w, replies=[mine])
        c = cands[0]
        self.assertEqual((c.items_minor["insurance"], c.item_source["insurance"], c.seller_total_minor),
                         (9000, "forwarder", 15000 + 105000 + 9000))

    def test_placed_charge_added(self):
        y = _fr(rid="Y_1", fwd="fwd-y", cur="EUR", transit=10, items={"export_clearance": "130.00", "main_carriage": "900.00"},
                others=[Charge("customs escort", Decimal("25.00"), "main_carriage")])
        cands, rec = _compare(self.w, replies=[y])
        c = cands[0]
        # (900.00 + 25.00) EUR x 45.25 / 40 = 1,046.40625 -> 1,046.41, converted once
        self.assertEqual(c.items_minor["main_carriage"], 104641)
        self.assertEqual(c.seller_total_minor, 14706 + 104641 + 12000)
        self.assertEqual((c.unplaced, c.status, rec), ([], "comparable", "fwd-y"))

    def test_outside_charge_listed_only(self):
        y = _fr(rid="Y_1", fwd="fwd-y", cur="EUR", transit=10, items={"export_clearance": "130.00", "main_carriage": "900.00"},
                others=[Charge("customs escort", Decimal("25.00"), "outside")])
        c = _compare(self.w, replies=[y])[0][0]
        self.assertEqual(c.seller_total_minor, 14706 + 101813 + 12000)
        self.assertEqual((c.unplaced, c.outside), ([], ["customs escort"]))

    def test_no_rate_not_comparable(self):
        uzs = _fr(rid="U_1", fwd="fwd-u", cur="UZS", items={"export_clearance": "1000000.00", "main_carriage": "9000000.00"})
        cands, rec = _compare(self.w, replies=[uzs])
        c = cands[0]
        self.assertEqual((c.status, c.seller_total_minor, rec), ("not_comparable", None, None))
        self.assertTrue(any("no rate for UZS in TCMB 2026-12-12" in r for r in c.reasons), c.reasons)
        self.assertEqual(c.items_minor["export_clearance"], None)  # never 0
        # no table at all: the same, with its own reason
        eur = _fr(rid="E_1", fwd="fwd-e", cur="EUR", items={"export_clearance": "100.00", "main_carriage": "900.00"})
        c = _compare(self.w, replies=[eur], table=None)[0][0]
        self.assertEqual((c.status, c.seller_total_minor), ("not_comparable", None))
        self.assertTrue(any("no rate table" in r for r in c.reasons), c.reasons)

    def test_corrupt_rate_is_not_a_crash(self):
        bad = dataclasses.replace(self.w.table, quotes=dict(self.w.table.quotes, EUR=Decimal("0")))
        eur = _fr(rid="E_1", fwd="fwd-e", cur="EUR", items={"export_clearance": "100.00", "main_carriage": "900.00"})
        c = _compare(self.w, replies=[eur], table=bad)[0][0]
        self.assertEqual((c.status, c.seller_total_minor), ("not_comparable", None))

    def test_expired_knocked_out(self):
        old = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00"}, valid="2026-12-13")
        edge = _fr(rid="R_2", fwd="fwd-e", items={"export_clearance": "100.00", "main_carriage": "900.00"}, valid="2026-12-14")
        cands, rec = _compare(self.w, replies=[old, edge])
        by = {c.reply_id: c for c in cands}
        self.assertEqual(by["R_1"].status, "knocked_out")
        self.assertTrue(any("2026-12-13" in r for r in by["R_1"].reasons))
        self.assertEqual((by["R_2"].status, rec), ("comparable", "fwd-e"))  # valid on the comparison date itself

    def test_gaps_are_reasons_not_knockouts(self):
        r = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00"}, transit=None, valid=None)
        c = _compare(self.w, replies=[r])[0][0]
        self.assertEqual((c.status, c.arrival), ("comparable", None))
        self.assertTrue(any("transit" in x for x in c.reasons) and any("valid" in x for x in c.reasons), c.reasons)
        c = _compare(self.w, replies=[dataclasses.replace(r, transit_days=5)], latest=None)[0][0]
        self.assertEqual((c.status, c.arrival), ("comparable", None))
        self.assertTrue(any("ready" in x for x in c.reasons), c.reasons)
        s = dataclasses.replace(self.w.s, promised_date=None)
        c = _compare(self.w, replies=[dataclasses.replace(r, transit_days=5)], s=s)[0][0]
        self.assertEqual((c.status, c.arrival), ("comparable", "2027-01-08"))
        self.assertTrue(any("promised" in x for x in c.reasons), c.reasons)

    def test_buyer_items_do_not_rank(self):
        cheap = _fr(rid="A_1", fwd="fwd-a", items={"export_clearance": "100.00", "main_carriage": "900.00", "insurance": "10.00",
                                                    "unloading_at_destination": "99999.00", "import_clearance": "5.00"})
        dear = _fr(rid="B_1", fwd="fwd-b", items={"export_clearance": "100.00", "main_carriage": "950.00", "insurance": "10.00"})
        cands, rec = _compare(self.w, replies=[cheap, dear], others={})
        self.assertEqual(rec, "fwd-a")
        a = _by_forwarder(cands)["fwd-a"]
        self.assertEqual(a.seller_total_minor, 10000 + 90000 + 1000)  # CIP: export + main + insurance

    def test_buyer_item_without_a_rate_does_not_block(self):
        r = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00", "insurance": "10.00"})
        others = {"unloading_at_destination": (Decimal("500000.00"), "UZS", "terminal tariff")}
        c = _compare(self.w, replies=[r], others=others)[0][0]
        self.assertEqual((c.status, c.seller_total_minor), ("comparable", 10000 + 90000 + 1000))
        self.assertIsNone(c.items_minor["unloading_at_destination"])
        self.assertTrue(any("unloading_at_destination" in x and "UZS" in x for x in c.reasons), c.reasons)

    def test_a_rule_with_no_seller_items_has_nothing_to_rank(self):
        s = dataclasses.replace(self.w.s, rule="EXW")
        cands, rec = _compare(self.w, s=s)
        self.assertEqual([c.status for c in cands], ["not_comparable"] * 2)
        self.assertTrue(all(c.seller_total_minor is None for c in cands))
        self.assertIsNone(rec)

    def test_two_answers_each_carry_their_costs_in_full(self):
        ftl = _fr(rid="req-ftl_1", fwd="fwd-t", request="req-ftl", items={"export_clearance": "100.00", "main_carriage": "900.00"})
        ltl = _fr(rid="req-ltl_1", fwd="fwd-t", request="req-ltl", items={"export_clearance": "80.00", "main_carriage": "700.00"})
        cands, rec = _compare(self.w, replies=[ftl, ltl])  # the golden other source is insurance 120.00 USD
        self.assertEqual(sorted(c.seller_total_minor for c in cands), [8000 + 70000 + 12000, 10000 + 90000 + 12000])
        self.assertEqual({c.items_minor["insurance"] for c in cands}, {12000})  # the whole 120.00 in each, never split
        self.assertEqual(rec, "fwd-t")

    def test_tie_goes_to_the_shorter_transit_then_the_reply_id(self):
        items = {"export_clearance": "100.00", "main_carriage": "900.00", "insurance": "10.00"}
        slow = _fr(rid="B_1", fwd="fwd-b", items=items, transit=12)
        fast = _fr(rid="C_1", fwd="fwd-c", items=items, transit=8)
        twin = _fr(rid="A_1", fwd="fwd-a", items=items, transit=8)
        cands, rec = _compare(self.w, replies=[slow, fast, twin])
        self.assertEqual([c.reply_id for c in cands], ["A_1", "C_1", "B_1"])
        self.assertEqual(rec, "fwd-a")

    def test_no_replies(self):
        cands, rec = _compare(self.w, replies=[])
        self.assertEqual((cands, rec), ([], None))

    def test_a_huge_transit_in_a_hand_edited_record_is_no_crash(self):
        r = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00", "insurance": "1.00"}, transit=10 ** 9)
        c = _compare(self.w, replies=[r])[0][0]
        self.assertIsNone(c.arrival)


class Reading(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d, replies=False, other=False)
        self.addCleanup(self._tmp.__exit__, None, None, None)
        self.req = freight.load_request(self.d, SID, "draft-fwd-x-FTL")

    def good(self, **over):
        data = {"request": "draft-fwd-x-FTL", "received": "2026-12-16", "source": "email", "currency": "USD",
                "items": {"export_clearance": "150.00", "main_carriage": "1050.00"}, "others": [], "transit_days": 12,
                "valid_until": "2027-01-31", "free_days": 3, "conditions": "text"}
        data.update(over)
        return data

    def read(self, **over):
        return freight.read_reply(self.good(**over), self.w.s, self.req)

    def refused(self, **over):
        return _code(self, lambda: self.read(**over))

    def test_a_good_reply(self):
        r = self.read()
        self.assertEqual((r.request, r.forwarder_id, r.currency, r.transit_days, r.free_days),
                         ("draft-fwd-x-FTL", "fwd-x", "USD", 12, 3))
        self.assertEqual(r.items["main_carriage"], Decimal("1050.00"))
        self.assertEqual(sorted(r.items), sorted(landed.COMPONENTS))
        self.assertIsNone(r.items["insurance"])
        self.assertEqual(r.id, "")  # given when recorded

    def test_refusals(self):
        bad_items = ({"main_carriage": "1050,00"}, {"main_carriage": "1,050.00"}, {"main_carriage": 1050.0},
                     {"main_carriage": "0"}, {"main_carriage": "0.00"}, {"main_carriage": "-5.00"},
                     {"main_carriage": "١٢.00"}, {"main_carriage": "10.005"}, {"main_carriage": "9" * 40},
                     {"main_carriage": "range 100-120"}, {"main_carriage": " 5.00"}, {"main_carriage": "5.00\n"},
                     {"carriage": "5.00"}, {"main_carriage": True})
        for items in bad_items:
            self.assertEqual(self.refused(items=items), "E_REPLY_INVALID", items)
        for over in ({"currency": "usd"}, {"currency": "US"}, {"currency": "XXQ"}, {"currency": None},
                     {"currency": "USD\n"}, {"received": "16.12.2026"}, {"received": "2026-02-30"},
                     {"received": None}, {"valid_until": "2027-1-5"}, {"valid_until": "2027-02-30"},
                     {"source": "carrier pigeon"}, {"transit_days": 0}, {"transit_days": -3}, {"transit_days": "12.5"},
                     {"transit_days": True}, {"transit_days": 400}, {"transit_days": "9" * 5000}, {"free_days": -1},
                     {"conditions": "a\x00b"}, {"conditions": "a\ud800b"}, {"conditions": 5}, {"request": "other"},
                     {"forwarder": "fwd-y"}, {"surprise": 1}, {"items": None}, {"items": []}, {"others": "x"},
                     {"items": {}, "others": []}):
            self.assertEqual(self.refused(**over), "E_REPLY_INVALID", over)
        for others in ([{"name": "escort", "amount": "25,00", "placed_on": None}],
                       [{"name": "escort", "amount": "0.00", "placed_on": None}],
                       [{"name": "escort", "amount": "25.00", "placed_on": "somewhere"}],
                       [{"name": "", "amount": "25.00", "placed_on": None}],
                       [{"name": "bad\x07name", "amount": "25.00", "placed_on": None}],
                       [{"name": "lone\udc00", "amount": "25.00", "placed_on": None}],
                       [{"name": "escort", "amount": "25.00", "placed_on": None, "extra": 1}],
                       [{"name": "escort", "amount": "25.00", "placed_on": None},
                        {"name": " ESCORT ", "amount": "5.00", "placed_on": None}],
                       ["escort"]):
            self.assertEqual(self.refused(others=others), "E_REPLY_INVALID", others)

    def test_the_message_names_the_field(self):
        with self.assertRaises(FreightError) as cm:
            self.read(items={"main_carriage": "1050,00"})
        self.assertIn("main_carriage", str(cm.exception))

    def test_free_days_may_be_none_at_all(self):
        self.assertEqual(self.read(free_days=0).free_days, 0)
        self.assertIsNone(self.read(free_days=None).free_days)

    def test_a_charge_alone_is_an_amount(self):
        r = self.read(items={}, others=[{"name": "escort", "amount": "25.00", "placed_on": None}])
        self.assertEqual(r.others[0], Charge("escort", Decimal("25.00"), None))

    def test_a_request_of_another_shipment_is_refused(self):
        req = dict(self.req, shipment="OTHER")
        self.assertEqual(_code(self, lambda: freight.read_reply(self.good(), self.w.s, req)), "E_REPLY_INVALID")

    def test_the_forwarder_may_be_named(self):
        self.assertEqual(self.read(forwarder="fwd-x").forwarder_id, "fwd-x")

    def test_missing_request_file(self):
        self.assertEqual(_code(self, lambda: freight.load_request(self.d, SID, "nope")), "E_REPLY_INVALID")
        self.assertEqual(_code(self, lambda: freight.load_request(self.d, SID, "../x")), "E_REPLY_INVALID")


class Recording(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d, replies=False, other=False)
        self.addCleanup(self._tmp.__exit__, None, None, None)

    def record(self, received, rid_req="draft-fwd-x-FTL", main="1050.00", **over):
        data = {"request": rid_req, "received": received, "source": "email", "currency": "USD",
                "items": {"export_clearance": "150.00", "main_carriage": main}, "others": [], "transit_days": 12,
                "valid_until": None, "free_days": None, "conditions": None}
        data.update(over)
        req = freight.load_request(self.d, SID, rid_req)
        reply = freight.read_reply(data, self.w.s, req)
        return reply, freight.record_reply(self.d, SID, reply)

    def test_ids_count_up_and_files_are_kept(self):
        r1, p1 = self.record("2026-12-16")
        r2, p2 = self.record("2026-12-17", main="1000.00")
        self.assertEqual((r1.id, r2.id), ("draft-fwd-x-FTL_1", "draft-fwd-x-FTL_2"))
        self.assertTrue(p1.is_file() and p2.is_file())
        self.assertEqual(p1.parent.name, "freplies")
        again = json.loads(p1.read_text(encoding="utf-8"))
        self.assertEqual(again["items"]["main_carriage"], "1050.00")  # decimals as strings, never floats

    def test_the_later_reply_supersedes_the_earlier(self):
        self.record("2026-12-16")
        self.record("2026-12-18", main="1000.00")
        cur, sup = freight.current_replies(self.d, SID)
        self.assertEqual([r.id for r in cur], ["draft-fwd-x-FTL_2"])
        self.assertEqual([r.id for r in sup], ["draft-fwd-x-FTL_1"])

    def test_an_earlier_received_date_recorded_later_does_not_win(self):
        self.record("2026-12-18")
        self.record("2026-12-16", main="1.00")
        cur, sup = freight.current_replies(self.d, SID)
        self.assertEqual(([r.id for r in cur], [r.id for r in sup]), (["draft-fwd-x-FTL_1"], ["draft-fwd-x-FTL_2"]))

    def test_the_same_date_goes_to_the_record_order(self):
        self.record("2026-12-16")
        self.record("2026-12-16", main="1000.00")
        cur, _ = freight.current_replies(self.d, SID)
        self.assertEqual([r.id for r in cur], ["draft-fwd-x-FTL_2"])

    def test_two_requests_of_one_forwarder_both_stand(self):
        found = contacts.load(self.d)
        freight.build_request(self.d, self.w.s, found["fwd-x"], demo_profile(), ["en"], ISSUE, REPLY_BY, "LTL", False, ORDER)
        self.record("2026-12-16")
        self.record("2026-12-16", rid_req="draft-fwd-x-LTL")
        cur, sup = freight.current_replies(self.d, SID)
        self.assertEqual((len(cur), sup), (2, []))

    def test_a_decimal_that_does_not_read_back_is_a_coded_error(self):
        _, path = self.record("2026-12-16")
        rec = json.loads(path.read_text(encoding="utf-8"))
        rec["items"]["main_carriage"] = "abc"
        path.write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(_code(self, lambda: freight.current_replies(self.d, SID)), "E_REPLY_INVALID")
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(_code(self, lambda: freight.current_replies(self.d, SID)), "E_REPLY_INVALID")

    def test_recording_needs_its_request(self):
        reply, _ = self.record("2026-12-16")
        reply.request = "draft-nobody-FTL"
        self.assertEqual(_code(self, lambda: freight.record_reply(self.d, SID, reply)), "E_REPLY_INVALID")

    def test_supplier_replies_are_not_confused_with_freight_replies(self):
        self.record("2026-12-16")
        cur, sup = sourcing.current_replies(self.d, SID)  # the supplier side still reads its own folder
        self.assertTrue(all(r.supplier_id.startswith("sup-") for r in cur + sup))


class OtherSourcesAndCharges(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d)
        self.addCleanup(self._tmp.__exit__, None, None, None)

    def test_an_other_source_is_stored_and_replaced(self):
        got = freight.load_other_sources(self.d, SID)
        self.assertEqual(got["insurance"], (Decimal("120.00"), "USD", "insurer quote by phone"))
        freight.add_other_source(self.d, SID, "insurance", Decimal("99.50"), "USD", "  second quote ")
        self.assertEqual(freight.load_other_sources(self.d, SID)["insurance"], (Decimal("99.50"), "USD", "second quote"))
        self.assertEqual(len(freight.load_other_sources(self.d, SID)), 1)

    def test_refusals(self):
        add = lambda **kw: freight.add_other_source(self.d, SID, **dict(
            dict(component="insurance", amount=Decimal("5.00"), currency="USD", source="a quote"), **kw))
        for kw in ({"component": "pallets"}, {"component": None}, {"amount": Decimal("0")}, {"amount": Decimal("-1")},
                   {"amount": Decimal("1.005")}, {"amount": Decimal("NaN")}, {"amount": Decimal("Infinity")},
                   {"amount": 5.0}, {"amount": "5.00"}, {"currency": "usd"}, {"currency": "QQQ"}, {"currency": None},
                   {"source": ""}, {"source": "  "}, {"source": "a\x00b"}, {"source": "lone\ud800"}, {"source": None},
                   {"amount": Decimal("1E+30")}):
            self.assertEqual(_code(self, lambda: add(**kw)), "E_OTHER_SOURCE_INVALID", kw)
        self.assertEqual(freight.load_other_sources(self.d, SID)["insurance"][0], Decimal("120.00"))  # nothing changed

    def test_no_shipment_no_folder(self):
        with self.assertRaises(shipment.ShipmentError) as cm:
            freight.add_other_source(self.d, "NOPE", "insurance", Decimal("5.00"), "USD", "x")
        self.assertEqual(cm.exception.code, "E_SHIPMENT_NOT_FOUND")
        self.assertFalse((self.d / "shipments" / "NOPE").exists())
        with self.assertRaises(shipment.ShipmentError):
            freight.load_other_sources(self.d, "../x")

    def test_a_corrupt_file_is_a_coded_error(self):
        path = shipment.folder(self.d, SID) / "other_sources.json"
        path.write_text(json.dumps({"insurance": {"amount_minor": "x", "currency": "USD", "source": "s"}}), encoding="utf-8")
        self.assertEqual(_code(self, lambda: freight.load_other_sources(self.d, SID)), "E_OTHER_SOURCE_INVALID")
        path.write_text("[1]", encoding="utf-8")
        self.assertEqual(_code(self, lambda: freight.load_other_sources(self.d, SID)), "E_OTHER_SOURCE_INVALID")

    def reply_id(self, forwarder):
        cur, _ = freight.current_replies(self.d, SID)
        return next(r.id for r in cur if r.forwarder_id == forwarder)

    def test_place_charge(self):
        rid = self.reply_id("fwd-y")
        freight.place_charge(self.d, SID, rid, "customs escort", "main_carriage")
        cur, _ = freight.current_replies(self.d, SID)
        y = next(r for r in cur if r.id == rid)
        self.assertEqual(y.others, [Charge("customs escort", Decimal("25.00"), "main_carriage")])
        cands, _ = _compare(self.w)
        c = _by_forwarder(cands)["fwd-y"]
        self.assertEqual((c.items_minor["main_carriage"], c.unplaced), (104641, []))
        freight.place_charge(self.d, SID, rid, "customs escort", "outside")  # changed its mind
        cands, _ = _compare(self.w)
        c = _by_forwarder(cands)["fwd-y"]
        self.assertEqual((c.items_minor["main_carriage"], c.outside), (101813, ["customs escort"]))

    def test_place_charge_refusals(self):
        rid = self.reply_id("fwd-y")
        place = lambda **kw: freight.place_charge(self.d, SID, **dict(
            dict(reply_id=rid, charge_name="customs escort", placed_on="main_carriage"), **kw))
        for kw in ({"reply_id": "nope_1"}, {"reply_id": "../x"}, {"charge_name": "ghost"}, {"placed_on": "pallets"},
                   {"placed_on": None}, {"placed_on": "unloading_at_destination"}):  # Y quoted no unloading
            self.assertEqual(_code(self, lambda: place(**kw)), "E_CHARGE_INVALID", kw)
        cur, _ = freight.current_replies(self.d, SID)
        self.assertIsNone(next(r for r in cur if r.id == rid).others[0].placed_on)

    def test_a_charge_placed_on_a_missing_item_in_a_record_is_listed_not_lost(self):
        y = _fr(rid="Y_1", fwd="fwd-y", cur="EUR", transit=10, items={"export_clearance": "130.00", "main_carriage": "900.00"},
                others=[Charge("pallet fee", Decimal("10.00"), "unloading_at_destination")])
        c = _compare(self.w, replies=[y])[0][0]
        self.assertEqual(c.unplaced, ["pallet fee"])


class Sheet(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d)
        self.addCleanup(self._tmp.__exit__, None, None, None)

    def sheet(self, others=None, replies=None, table="table", langs=("en",)):
        cur, sup = freight.current_replies(self.d, SID)
        replies = cur if replies is None else replies
        others = freight.load_other_sources(self.d, SID) if others is None else others
        t = self.w.table if table == "table" else table
        cands, _ = freight.compare(self.w.s, replies, others, t, AS_OF, LATEST_READY)
        return freight.comparison_sheet(self.w.s, cands, replies, others, t, AS_OF, LATEST_READY, sup, list(langs))

    def test_written_to_workings_without_a_brand_and_read_back(self):
        sheet = self.sheet()
        html, xlsx = sheets.write(sheet, None, self.d / "workings", "freight_comparison_" + SID)
        self.assertEqual(html.parent, self.d / "workings")
        self.assertFalse((self.d / "documents").exists())
        text = html.read_text(encoding="utf-8")
        self.assertNotIn("Kurmaca", text)  # no brand
        self.assertNotIn("Caravan", text)
        self.assertIn("customs escort", text)
        self.assertIn("1,320.00", text)
        self.assertIn("1,285.19", text)

    def test_every_rate_used_is_shown_even_for_an_other_source_currency(self):
        others = {"insurance": (Decimal("100.00"), "EUR", "insurer")}
        usd_only = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00"})
        sheet = self.sheet(others=others, replies=[usd_only])
        keys = [f.key for f in sheet.fields]
        self.assertIn("rate_EUR", keys)  # the reply is in USD, the insurer in EUR
        self.assertEqual(sum(1 for k in keys if k.startswith("rate_") and k != "rate_table"), 1)
        shown = {f.key: f.value for f in sheet.fields}
        self.assertIn("EUR", shown["rate_EUR"])
        sheets.expected(sheet)  # builds (unique keys, no bad characters)

    def test_no_rate_field_for_a_currency_that_was_not_used(self):
        usd_only = _fr(items={"export_clearance": "100.00", "main_carriage": "900.00", "insurance": "1.00"})
        sheet = self.sheet(others={}, replies=[usd_only])
        self.assertEqual([f.key for f in sheet.fields if f.key.startswith("rate_") and f.key != "rate_table"], [])

    def test_column_labels_say_what_they_show(self):
        sheet = self.sheet()
        cand = next(t for t in sheet.tables if t.key == "candidates")
        names = {c.key: labels.bilingual(c.label, ["en"]) for c in cand.columns}
        for key in ("export_clearance", "main_carriage", "insurance", "unloading_at_destination", "import_clearance",
                    "seller_total"):
            self.assertIn("shipment currency", names[key], names)
        self.assertIn("seller", names["seller_total"].lower())
        self.assertIn("arriv", names["arrival"].lower())
        self.assertNotIn("Total", names.values())
        self.assertNotIn("Amount", names.values())

    def test_buyer_items_and_sources_are_marked_and_outside_charges_listed(self):
        sheet = self.sheet()
        cand = next(t for t in sheet.tables if t.key == "candidates")
        x = next(r for r in cand.rows if r["forwarder"] == "fwd-x")
        self.assertIn("other source", x["insurance"])
        self.assertIn("buyer", x["import_clearance"])
        self.assertEqual(x["status"], "comparable")
        y = next(r for r in cand.rows if r["forwarder"] == "fwd-y")
        self.assertIn("customs escort", y["unplaced"])
        self.assertIn("25.00 EUR", y["unplaced"])
        keys = [t.key for t in sheet.tables]
        self.assertIn("recommended", keys)
        self.assertIn("other_sources", keys)

    def test_turkish_and_russian_sheets_build(self):
        for langs in (("tr",), ("ru", "en"), ("tr", "en")):
            sheets.expected(self.sheet(langs=langs))

    def test_a_sheet_with_no_rate_table_builds(self):
        sheet = self.sheet(table=None, replies=[_fr(items={"export_clearance": "1.00", "main_carriage": "9.00", "insurance": "1.00"})])
        sheets.expected(sheet)


class Commands(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.d = self._tmp.__enter__()
        self.w = _world(self.d, replies=False, other=False)
        self.addCleanup(self._tmp.__exit__, None, None, None)
        self.files = self.d / "in"
        self.files.mkdir()

    def run_(self, *argv):
        return _cli([argv[0], argv[1], "--data", str(self.d)] + list(argv[2:]))

    def reply_file(self, i, **over):
        data = json.loads((FIX / "replies.json").read_text(encoding="utf-8"))[i]
        data.update(over)
        path = self.files / ("reply%d.json" % i)
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def fill(self):
        for i in (0, 1):
            code, out = self.run_("freight", "record", "--shipment", SID, "--file", self.reply_file(i))
            self.assertEqual(code, 0, out)
        code, out = self.run_("freight", "other", "--shipment", SID, "--item", "insurance", "--amount", "120.00",
                              "--currency", "USD", "--source", "insurer quote by phone")
        self.assertEqual(code, 0, out)

    def compare(self, *extra, **over):
        args = ["--shipment", SID, "--rates", str(self.w.rates), "--as-of", "2026-12-14", "--order-date", "2026-12-14"]
        return self.run_("freight", "compare", *(args + list(extra)))

    def test_the_whole_chain(self):
        self.fill()
        code, out = self.compare()
        self.assertEqual(code, 0, out)
        self.assertEqual(out["recommended"], "fwd-x")
        by = {c["forwarder_id"]: c for c in out["candidates"]}
        self.assertEqual((by["fwd-x"]["seller_total_minor"], by["fwd-y"]["seller_total_minor"]), (132000, 128519))
        self.assertEqual(by["fwd-y"]["status"], "knocked_out")
        self.assertEqual(by["fwd-y"]["unplaced"], ["customs escort"])
        self.assertEqual(out["latest_ready"], "2027-01-03")
        self.assertEqual(out["promised_date"], "2027-01-20")
        self.assertIn("nothing is awarded", out["note"])
        self.assertEqual(Path(out["html"]).parent, self.d / "workings")
        self.assertTrue(Path(out["xlsx"]).is_file())
        self.assertFalse((self.d / "documents").exists())
        self.assertEqual(out["warnings"], [])
        # place the escort on main carriage, compare again: Y is still knocked out, its total higher
        rid = by["fwd-y"]["reply_id"]
        code, out = self.run_("freight", "place", "--shipment", SID, "--reply", rid, "--charge", "customs escort",
                              "--on", "main_carriage")
        self.assertEqual(code, 0, out)
        code, out = self.compare()
        by = {c["forwarder_id"]: c for c in out["candidates"]}
        self.assertEqual((by["fwd-y"]["seller_total_minor"], by["fwd-y"]["unplaced"]), (131347, []))

    def test_record_warns_when_it_supersedes(self):
        self.fill()
        code, out = self.run_("freight", "record", "--shipment", SID,
                              "--file", self.reply_file(0, received="2026-12-18"))
        self.assertEqual(code, 0, out)
        self.assertEqual([w["code"] for w in out["warnings"]], ["W_REPLY_SUPERSEDES"])
        self.assertEqual(out["reply"]["id"], "draft-fwd-x-FTL_2")
        code, out = self.compare()
        self.assertEqual([x["reply"] for x in out["superseded"]], ["draft-fwd-x-FTL_1"])
        code, out = self.run_("freight", "record", "--shipment", SID, "--file", self.reply_file(0, received="2026-12-01"))
        self.assertEqual([w["code"] for w in out["warnings"]], ["W_REPLY_SUPERSEDED"])

    def test_an_old_rate_table_warns(self):
        self.fill()
        code, out = self.run_("freight", "compare", "--shipment", SID, "--rates", str(self.w.rates), "--as-of",
                              "2027-03-01", "--order-date", "2026-12-14")
        self.assertEqual(code, 0, out)
        self.assertEqual([w["code"] for w in out["warnings"]], ["W_RATE_DATE"])

    def test_without_a_rate_table_foreign_prices_are_not_comparable(self):
        self.fill()
        code, out = self.run_("freight", "compare", "--shipment", SID, "--as-of", "2026-12-14", "--order-date", "2026-12-14")
        self.assertEqual(code, 0, out)
        by = {c["forwarder_id"]: c for c in out["candidates"]}
        self.assertEqual((by["fwd-x"]["status"], by["fwd-y"]["status"]), ("comparable", "not_comparable"))
        self.assertEqual(out["recommended"], "fwd-x")

    def test_errors_exit_two_and_write_nothing(self):
        self.fill()
        before = sorted(p.name for p in (shipment.folder(self.d, SID) / "freplies").iterdir())
        code, out = self.run_("freight", "record", "--shipment", SID,
                              "--file", self.reply_file(0, items={"main_carriage": "1050,00"}))
        self.assertEqual((code, out["errors"][0]["code"]), (2, "E_REPLY_INVALID"))
        self.assertIn("main_carriage", out["errors"][0]["message"])
        code, out = self.run_("freight", "record", "--shipment", SID, "--file", str(self.files / "missing.json"))
        self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
        after = sorted(p.name for p in (shipment.folder(self.d, SID) / "freplies").iterdir())
        self.assertEqual(before, after)
        for argv, want in (
                (("freight", "other", "--shipment", SID, "--item", "insurance", "--amount", "1,5", "--currency", "USD",
                  "--source", "x"), "E_OTHER_SOURCE_INVALID"),
                (("freight", "other", "--shipment", "NOPE", "--item", "insurance", "--amount", "1.5", "--currency", "USD",
                  "--source", "x"), "E_SHIPMENT_NOT_FOUND"),
                (("freight", "place", "--shipment", SID, "--reply", "zzz", "--charge", "c", "--on", "outside"),
                 "E_CHARGE_INVALID"),
                (("freight", "compare", "--shipment", SID, "--as-of", "14.12.2026", "--order-date", "2026-12-14"),
                 "E_INPUT_INVALID"),
                (("freight", "compare", "--shipment", SID, "--as-of", "2026-12-14", "--order-date", "2026-02-30"),
                 "E_INPUT_INVALID"),
                (("freight", "compare", "--shipment", "NOPE", "--as-of", "2026-12-14", "--order-date", "2026-12-14"),
                 "E_SHIPMENT_NOT_FOUND"),
                (("freight", "compare", "--shipment", SID, "--rates", str(self.files / "no.json"), "--as-of",
                  "2026-12-14", "--order-date", "2026-12-14"), "E_RATE_FILE_INVALID")):
            code, out = self.run_(*argv)
            self.assertEqual((code, out["errors"][0]["code"]), (2, want), argv)
        self.assertFalse((self.d / "shipments" / "NOPE").exists())

    def test_every_read_is_inside_the_folder_lock(self):
        self.fill()
        key = str(shipment.folder(self.d, SID) / ".lock")
        seen = []

        def spy(module, name):
            real = getattr(module, name)

            def wrapper(*a, **kw):
                seen.append((name, key in shipment._held.__dict__.get("keys", set())))
                return real(*a, **kw)
            return mock.patch.object(module, name, wrapper)

        with contextlib.ExitStack() as stack:
            for module, name in ((shipment, "load"), (shipment, "load_award"), (freight, "current_replies"),
                                 (freight, "load_other_sources"), (freight, "load_request"),
                                 (sourcing, "current_replies"), (contacts, "load")):
                stack.enter_context(spy(module, name))
            self.compare()
            self.run_("freight", "record", "--shipment", SID, "--file", self.reply_file(0, received="2026-12-19"))
            self.run_("freight", "other", "--shipment", SID, "--item", "insurance", "--amount", "5.00",
                      "--currency", "USD", "--source", "x")
            self.run_("freight", "place", "--shipment", SID, "--reply", "draft-fwd-y-FTL_1", "--charge", "customs escort",
                      "--on", "outside")
        self.assertTrue(seen)
        self.assertEqual([n for n, held in seen if not held], [])

    def test_a_held_lock_stops_the_writes(self):
        self.fill()
        slow = lambda p: FileLock(p, timeout=0.2)
        req = freight.load_request(self.d, SID, "draft-fwd-x-FTL")
        reply = freight.read_reply(json.loads((FIX / "replies.json").read_text(encoding="utf-8"))[0], self.w.s, req)
        with FileLock(shipment.folder(self.d, SID) / ".lock"):
            with mock.patch.object(shipment, "FileLock", slow):
                with self.assertRaises(LockTimeout):
                    freight.add_other_source(self.d, SID, "insurance", Decimal("5.00"), "USD", "x")
                with self.assertRaises(LockTimeout):
                    freight.place_charge(self.d, SID, "draft-fwd-y-FTL_1", "customs escort", "outside")
                with self.assertRaises(LockTimeout):
                    freight.record_reply(self.d, SID, reply)

    def test_a_folder_with_turkish_letters_and_a_space(self):
        data = self.d / "Çalışma Klasörü"
        data.mkdir()
        w = _world(data, replies=False, other=False)
        for i in (0, 1):
            r = run_cli("freight", "record", "--data", data, "--shipment", SID, "--file", self.reply_file(i))
            self.assertEqual(r.code, 0, r.json)
        r = run_cli("freight", "other", "--data", data, "--shipment", SID, "--item", "insurance", "--amount", "120.00",
                    "--currency", "USD", "--source", "sigorta teklifi, telefonla")
        self.assertEqual(r.code, 0, r.json)
        r = run_cli("freight", "compare", "--data", data, "--shipment", SID, "--rates", w.rates, "--as-of", "2026-12-14",
                    "--order-date", "2026-12-14")
        self.assertEqual(r.code, 0, r.json)
        self.assertEqual(r.json["recommended"], "fwd-x")
        self.assertTrue(Path(r.json["html"]).is_file())

    def test_buyer_name_and_prices_never_reach_the_comparison_sheet(self):
        self.fill()
        code, out = self.compare()
        text = Path(out["html"]).read_text(encoding="utf-8")
        buyer = self.w.s.buyer
        if buyer is not None:
            self.assertNotIn(buyer.name, text)


if __name__ == "__main__":
    unittest.main()
