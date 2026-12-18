"""Supplier comparison (Plan 4, Task 7): replies turned into figures in one basis currency, with knock-outs and a
recommendation that is never an award. The golden figures are the ones worked by hand in the plan."""
import contextlib
import dataclasses
import io
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT, demo_profile, temp_dir

from caravan import cli, contacts, fx, io_utf8, shipment, sheets, sourcing

GOLD = ROOT / "tests" / "fixtures" / "sourcing" / "golden"
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
AS_OF = ORDER = date(2026, 12, 14)
NEEDED = "2027-01-05"


def _table(day="12.12.2026"):
    data = (GOLD / "tcmb_2026-12-12.xml").read_bytes().decode("utf-8").replace("12.12.2026", day).encode("utf-8")
    return fx.parse_tcmb(data, "ForexBuying", retrieved_at="2026-12-12T09:00:00Z")


def _ship(**over):
    def ln(no, qty, kg, boxes):
        return shipment.ShipLine(no=no, sku=None, description="goods %d" % no, hs_code=None, qty=Decimal(qty),
                                 dest_code=None, unit="pcs", net_kg=None, gross_kg=Decimal(kg), boxes=boxes,
                                 loading_place=None, origin="TR")
    fields = dict(id="T-1", currency="USD", rule="CIP", named_place="Tashkent", mode="road", origin_country="TR",
                  destination="UZ", allocate_by="weight", regime="standard", shipment_date="2026-12-14",
                  promised_date="2027-01-20", buyer=None, linked_docs=[],
                  lines=[ln(1, "1200", "2040", 120), ln(2, "800", "768", 40), ln(3, "600", "880", 50)])
    fields.update(over)
    return shipment.Shipment(**fields)


def _rl(no=1, **kw):
    fields = dict(line_no=no, unit_price=Decimal("10.00"), currency="USD", price_unit=None, units_per_price_unit=None,
                  vat_included=False, vat_rate=Decimal("0"), rule="EXW", price_place="supplier_works", moq=None,
                  lead_days=10, payment=sourcing.Payment(None, None, None), valid_until="2027-01-31", origin="TR",
                  packing=sourcing.Packing(None, None, None, None), note=None)
    fields.update(kw)
    return sourcing.ReplyLine(**fields)


def _reply(supplier, lines, rid=None, received="2026-12-15", request="r1"):
    return sourcing.Reply(id=rid or "%s_1" % request, request=request, supplier_id=supplier, received=received,
                          source="email", lines=list(lines))


REQ = {"r1": {"id": "r1", "needed_by": NEEDED}}


def _compare(s, replies, haulage=None, table=None, requests=None):
    return sourcing.compare(s, replies, requests or REQ, haulage or {}, table, AS_OF, ORDER)


def _only(result, no=1):
    (cand,) = result[no].candidates
    return cand


def _golden(d):
    """The golden shipment, its requests and replies on disk; returns (shipment, rate table file)."""
    s = shipment.create(d, "DEMO-1", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    for c in json.loads((GOLD / "contacts.json").read_text(encoding="utf-8")):
        contacts.add(d, contacts.from_dict(c))
    found = contacts.load(d)
    for r in json.loads((GOLD / "requests.json").read_text(encoding="utf-8")):
        sourcing.build_request(d, s, found[r["supplier"]], r["lines"], demo_profile(), ["en"], date(2026, 12, 14),
                               date(2027, 1, 5), date(2026, 12, 18))
    for data in json.loads((GOLD / "replies.json").read_text(encoding="utf-8")):
        req = sourcing.load_request(d, s.id, data["request"])
        sourcing.record_reply(d, s.id, sourcing.read_reply(data, s, req))
    table = fx.parse_tcmb((GOLD / "tcmb_2026-12-12.xml").read_bytes(), "ForexBuying", retrieved_at="2026-12-12T09:00:00Z")
    return s, fx.save_table(table, d)


def _golden_result(d):
    s, rates = _golden(d)
    current, superseded = sourcing.current_replies(d, s.id)
    requests = {r.request: sourcing.load_request(d, s.id, r.request) for r in current}
    return s, sourcing.compare(s, current, requests, sourcing.load_haulage(d, s.id), fx.load_table(rates), AS_OF, ORDER)


def _by_supplier(result, no):
    return {c.supplier_id: c for c in result[no].candidates}


class Golden(unittest.TestCase):
    def test_golden_comparison(self):
        with temp_dir() as d:
            _, result = _golden_result(d)
        one, two, three = (_by_supplier(result, n) for n in (1, 2, 3))
        a = one["sup-a"]
        self.assertEqual((a.status, a.gross_minor, a.vat_minor, a.net_minor, a.goods_minor, a.haulage_minor,
                          a.total_minor, a.ready_date), ("comparable", 68544000, 11424000, 57120000, 1428000, 0,
                                                         1428000, "2026-12-28"))
        b = one["sup-b"]
        self.assertEqual(b.status, "not_comparable")
        self.assertTrue(any("place differs, no haulage" in r for r in b.reasons), b.reasons)
        self.assertIsNone(b.total_minor)
        c = one["sup-c"]
        self.assertEqual((c.status, c.total_minor), ("knocked_out", 1380000))
        self.assertTrue(any("MOQ" in r for r in c.reasons), c.reasons)
        self.assertEqual(result[1].recommended, "sup-a")  # C is cheaper but knocked out
        d_ = two["sup-d"]
        self.assertEqual((d_.status, d_.gross_minor, d_.vat_minor, d_.net_minor, d_.total_minor, d_.ready_date),
                         ("comparable", 696000, 139200, 696000, 696000, "2027-01-03"))
        a2 = two["sup-a"]
        self.assertEqual((a2.status, a2.total_minor, a2.ready_date), ("knocked_out", 672000, "2027-01-28"))
        self.assertTrue(any("needed" in r for r in a2.reasons), a2.reasons)
        self.assertEqual(result[2].recommended, "sup-d")
        e = three["sup-e"]
        self.assertEqual((e.status, e.net_minor, e.goods_minor, e.total_minor, e.ready_date),
                         ("comparable", 480000, 543000, 543000, "2026-12-24"))
        f = three["sup-f"]
        self.assertEqual(f.status, "not_comparable")
        self.assertTrue(any("VAT status unknown" in r for r in f.reasons), f.reasons)
        self.assertEqual(result[3].recommended, "sup-e")

    def test_money_is_integers(self):
        with temp_dir() as d:
            _, result = _golden_result(d)
        for lr in result.values():
            for c in lr.candidates:
                for name in ("gross_minor", "vat_minor", "net_minor", "goods_minor", "haulage_minor", "total_minor"):
                    value = getattr(c, name)
                    self.assertTrue(value is None or (isinstance(value, int) and not isinstance(value, bool)), name)

    def test_sheet_in_workings_without_brand(self):
        with temp_dir() as d:
            s, result = _golden_result(d)
            code, out = _cli(["rfq", "compare", "--data", str(d), "--shipment", s.id,
                              "--rates", str(next((d / "rates").glob("*.json"))), "--order-date", "2026-12-14",
                              "--as-of", "2026-12-14"])
            self.assertEqual(code, 0, out)
            html, xl = Path(out["html"]), Path(out["xlsx"])
            self.assertEqual(html.parent, d / "workings")
            self.assertEqual(xl.parent, d / "workings")
            self.assertFalse((d / "documents").exists())
            text = html.read_text(encoding="utf-8")
            self.assertNotIn("Kurmaca", text)  # no brand: no seller block
            self.assertNotIn('<div class="seller-name">', text)
            self.assertEqual(sheets.read_html(text), sheets.read_xlsx(xl))
            self.assertIn("1 USD = 40.0000 TRY", text)
            self.assertIn("payment terms not costed", text)
            self.assertEqual({k: v["recommended"] for k, v in out["lines"].items()},
                             {"1": "sup-a", "2": "sup-d", "3": "sup-e"})
            self.assertEqual(out["warnings"], [])

    def test_superseded_reply_listed_on_sheet(self):
        with temp_dir() as d:
            s, rates = _golden(d)
            newer = json.loads((GOLD / "replies.json").read_text(encoding="utf-8"))[1]  # B, answering again later
            newer["received"] = "2026-12-16"
            newer["lines"][0]["unit_price"] = "11.20"
            sourcing.record_reply(d, s.id, sourcing.read_reply(newer, s, sourcing.load_request(d, s.id, newer["request"])))
            code, out = _cli(["rfq", "compare", "--data", str(d), "--shipment", s.id, "--rates", str(rates),
                              "--order-date", "2026-12-14", "--as-of", "2026-12-14"])
            self.assertEqual(code, 0, out)
            self.assertEqual([x["reply"] for x in out["superseded"]], ["draft-sup-b_1"])
            self.assertIn("draft-sup-b_1", Path(out["html"]).read_text(encoding="utf-8"))


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Figures(unittest.TestCase):
    def test_haulage_split_by_weight(self):
        lines = [dataclasses.replace(ln, loading_place="Mersin port", gross_kg=Decimal(kg))
                 for ln, kg in zip(_ship().lines, ("200", "100", "50"))]
        s = _ship(lines=lines)
        replies = [_reply("sup-x", [_rl(1, unit_price=Decimal("10.00")), _rl(2, unit_price=Decimal("5.00"))])]
        got = _compare(s, replies, {"sup-x": (Decimal("100.00"), "USD", "quote")})
        self.assertEqual((_only(got, 1).haulage_minor, _only(got, 2).haulage_minor), (6667, 3333))
        self.assertEqual(_only(got, 1).total_minor, 1200 * 1000 + 6667)
        self.assertEqual(_only(got, 1).haulage_minor + _only(got, 2).haulage_minor, 10000)

    def test_two_answers_for_one_line_each_carry_the_full_haulage_share(self):
        s = _ship(lines=[dataclasses.replace(ln, loading_place="Mersin port") for ln in _ship().lines])
        replies = [_reply("sup-x", [_rl(1)], rid="r1_1", request="r1", received="2026-12-15"),
                   _reply("sup-x", [_rl(1)], rid="r2_1", request="r2", received="2026-12-16")]
        requests = {"r1": {"id": "r1", "needed_by": NEEDED}, "r2": {"id": "r2", "needed_by": NEEDED}}
        got = _compare(s, replies, {"sup-x": (Decimal("100.00"), "USD", "quote")}, requests=requests)
        self.assertEqual([c.haulage_minor for c in got[1].candidates], [10000, 10000])  # not 5000 each
        self.assertEqual([c.total_minor for c in got[1].candidates], [1210000, 1210000])
        # with a second line the amount is still spread once over the two distinct lines (200 kg : 100 kg here)
        lines = [dataclasses.replace(ln, gross_kg=Decimal(kg)) for ln, kg in zip(s.lines, ("200", "100", "50"))]
        both = replies + [_reply("sup-x", [_rl(2)], rid="r1_2", request="r1", received="2026-12-15")]
        got = _compare(_ship(lines=lines), both, {"sup-x": (Decimal("100.00"), "USD", "quote")}, requests=requests)
        self.assertEqual(sorted(c.haulage_minor for c in got[1].candidates), [6667, 6667])
        self.assertEqual(got[2].candidates[0].haulage_minor, 3333)

    def test_missing_needed_by_is_a_gap(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1)])], requests={"r1": {"id": "r1"}}))
        self.assertEqual(c.status, "comparable")
        self.assertIn("lead time not checked: needed-by date missing", c.reasons)
        c = _only(sourcing.compare(_ship(), [_reply("sup-x", [_rl(1)])], {}, {}, None, AS_OF, ORDER))
        self.assertIn("lead time not checked: needed-by date missing", c.reasons)

    def test_haulage_converted_to_basis_currency(self):
        s = _ship(lines=[dataclasses.replace(ln, loading_place="Mersin port") for ln in _ship().lines])
        got = _compare(s, [_reply("sup-x", [_rl(1)])], {"sup-x": (Decimal("4000.00"), "TRY", "quote")}, _table())
        self.assertEqual(_only(got).haulage_minor, 10000)  # 4,000 TRY / 40 = 100.00 USD

    def test_no_rate_not_comparable(self):
        got = _compare(_ship(), [_reply("sup-x", [_rl(1, currency="UZS", unit_price=Decimal("120000.00"))])], table=_table())
        c = _only(got)
        self.assertEqual((c.status, c.total_minor), ("not_comparable", None))
        self.assertEqual(c.reasons, ["no rate for UZS in TCMB 2026-12-12"])
        self.assertIsNone(got[1].recommended)

    def test_no_table_not_comparable(self):
        got = _compare(_ship(), [_reply("sup-x", [_rl(1, currency="TRY", unit_price=Decimal("400.00"))])], table=None)
        c = _only(got)
        self.assertEqual((c.status, c.goods_minor, c.total_minor), ("not_comparable", None, None))
        self.assertTrue(any("no rate" in r and "TRY" in r for r in c.reasons), c.reasons)

    def test_same_currency_needs_no_table(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1)])], table=None))
        self.assertEqual((c.status, c.total_minor), ("comparable", 1200000))

    def test_old_rate_table_warns(self):
        table = _table("01.11.2026")
        self.assertEqual([i.code for i in sourcing.rate_warnings(table, AS_OF)], ["W_RATE_DATE"])
        self.assertEqual(sourcing.rate_warnings(_table(), AS_OF), [])
        with temp_dir() as d:
            s, _ = _golden(d)
            path = fx.save_table(table, d)
            code, out = _cli(["rfq", "compare", "--data", str(d), "--shipment", s.id, "--rates", str(path),
                              "--order-date", "2026-12-14", "--as-of", "2026-12-14"])
            self.assertEqual(code, 0, out)
            self.assertEqual([w["code"] for w in out["warnings"]], ["W_RATE_DATE"])

    def test_unit_differs(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, price_unit="box")])]))
        self.assertEqual((c.status, c.total_minor), ("not_comparable", None))
        self.assertIn("unit differs", c.reasons)

    def test_unit_conversion(self):
        per_box = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, unit_price=Decimal("57.12"), price_unit="box",
                                                                 units_per_price_unit=Decimal("10"))])]))
        per_piece = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, unit_price=Decimal("5.712"))])]))
        self.assertEqual(per_box.total_minor, per_piece.total_minor)
        self.assertEqual(per_box.total_minor, 685440)

    def test_price_missing(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, unit_price=None, currency=None, note="on request")])]))
        self.assertEqual((c.status, c.reasons[0]), ("not_comparable", "price missing"))

    def test_vat_rate_missing(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, vat_included=True, vat_rate=None)])]))
        self.assertEqual((c.status, c.reasons[0]), ("not_comparable", "VAT rate missing"))

    def test_expired_knocked_out(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, valid_until="2026-12-13")])]))
        self.assertEqual((c.status, c.total_minor), ("knocked_out", 1200000))
        self.assertTrue(any("valid" in r for r in c.reasons), c.reasons)
        ok = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, valid_until="2026-12-14")])]))  # valid on the day itself
        self.assertEqual(ok.status, "comparable")

    def test_moq_equal_is_fine(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, moq=Decimal("1200"))])]))
        self.assertEqual(c.status, "comparable")

    def test_tie_shorter_lead(self):
        replies = [_reply("sup-x", [_rl(1, lead_days=12)]), _reply("sup-y", [_rl(1, lead_days=8)], rid="r1_2")]
        got = _compare(_ship(), replies)
        self.assertEqual(got[1].recommended, "sup-y")
        same = [_reply("sup-x", [_rl(1)], received="2026-12-16"), _reply("sup-y", [_rl(1)], rid="r1_2")]
        self.assertEqual(_compare(_ship(), same)[1].recommended, "sup-y")  # then the earlier reply

    def test_missing_lead_is_gap_not_knockout(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, lead_days=None, valid_until=None)])]))
        self.assertEqual(c.status, "comparable")
        self.assertIsNone(c.ready_date)
        self.assertTrue(any("lead" in r for r in c.reasons), c.reasons)
        self.assertTrue(any("valid" in r for r in c.reasons), c.reasons)

    def test_place_text_matches_folded(self):
        s = _ship(lines=[dataclasses.replace(ln, loading_place="İstanbul Limanı") for ln in _ship().lines])
        c = _only(_compare(s, [_reply("sup-x", [_rl(1, price_place="istanbul limani")])]))
        self.assertEqual((c.status, c.haulage_minor), ("comparable", 0))

    def test_price_place_missing_not_comparable(self):
        c = _only(_compare(_ship(), [_reply("sup-x", [_rl(1, price_place=None)])]))
        self.assertEqual(c.status, "not_comparable")

    def test_line_without_replies_has_no_recommendation(self):
        got = _compare(_ship(), [_reply("sup-x", [_rl(1)])])
        self.assertEqual((got[2].candidates, got[2].recommended), ([], None))

    def test_no_float_in_source(self):
        text = (ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "sourcing.py").read_text(encoding="utf-8")
        self.assertNotIn("float(", text)


class ReplyFixes(unittest.TestCase):
    """Carried over from the Task 6 review."""

    def _read(self, **line):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-1", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            contacts.add(d, contacts.from_dict(json.loads((GOLD / "contacts.json").read_text(encoding="utf-8"))[0]))
            sourcing.build_request(d, s, contacts.load(d)["sup-a"], [1], demo_profile(), ["en"], date(2026, 12, 14),
                                   date(2027, 1, 5), date(2026, 12, 18))
            req = sourcing.load_request(d, s.id, "draft-sup-a")
            body = {"line": 1}
            body.update(line)
            return sourcing.read_reply({"request": "draft-sup-a", "received": "2026-12-15", "source": "email",
                                        "lines": [body]}, s, req)

    def test_zero_refused_for_moq_and_box_weights(self):
        for name, value in (("moq", "0"), ("moq", "0.00")):
            with self.assertRaises(sourcing.SourcingError) as cm:
                self._read(**{name: value})
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
            self.assertIn(name, str(cm.exception))
        for name in ("net_kg_per_box", "gross_kg_per_box"):
            with self.assertRaises(sourcing.SourcingError) as cm:
                self._read(packing={name: "0"})
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
            self.assertIn(name, str(cm.exception))
        ok = self._read(moq="1", packing={"net_kg_per_box": "0.5"})
        self.assertEqual(ok.lines[0].moq, Decimal("1"))

    def test_lone_surrogate_refused(self):
        for field in ("note", "price_unit", "price_place"):
            with self.assertRaises(sourcing.SourcingError) as cm:
                self._read(**{field: "box \ud800"})
            self.assertEqual(cm.exception.code, "E_REPLY_INVALID")
            self.assertIn(field, str(cm.exception))
        with self.assertRaises(sourcing.SourcingError):
            self._read(payment={"text": "\udfff"})

    def test_final_request_with_control_character_in_specs(self):
        with temp_dir() as d:
            s = shipment.create(d, "DEMO-1", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            contacts.add(d, contacts.from_dict(json.loads((GOLD / "contacts.json").read_text(encoding="utf-8"))[0]))
            sup = contacts.load(d)["sup-a"]
            for final in (False, True):
                with self.assertRaises(sourcing.SourcingError) as cm:
                    sourcing.build_request(d, s, sup, [1], demo_profile(), ["en"], date(2026, 12, 14),
                                           date(2027, 1, 5), date(2026, 12, 18), specs={1: "tight\x01weave"},
                                           final=final)
                self.assertEqual(cm.exception.code, "E_SHEET_INVALID", final)


if __name__ == "__main__":
    unittest.main()
