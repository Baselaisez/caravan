"""The freight quote request to a forwarder (Plan 4, Task 9): the cargo, the pickups with their ready dates, the cost
items and what the request must never carry. The golden figures come from the golden replies of Task 7."""
import contextlib
import dataclasses
import io
import json
import shutil
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from tests.helpers import demo_profile, run_cli, temp_dir
from tests.test_sourcing_compare import AS_OF, DEMO, GOLD, ORDER

from caravan import cli, contacts, fx, io_utf8, labels, landed, numbering, shipment, sheets, sourcing
from caravan import freight
from caravan.lock import FileLock, LockTimeout

CHOICES = {1: "sup-a", 2: "sup-d", 3: "sup-e"}
ISSUE, REPLY_BY = date(2026, 12, 14), date(2026, 12, 21)
# the outer boxes of the awarded answers, in cm (length, width, height), and the boxes of the shipment lines
BOXES = {("sup-a", 1): ["60", "40", "30"], ("sup-d", 2): ["50", "40", "20"], ("sup-e", 3): ["40", "30", "20"]}
SHIP_BOXES = {1: 120, 2: 40, 3: 50}


def _forwarder(**kw):
    fields = dict(id="fwd-1", role="forwarder", name="Uydurma Lojistik Ltd.", address_lines=["Deneme Cd. 5", "Mersin"],
                  country="TR", contact_person=None, email=None, phone=None, tax_id=None)
    fields.update(kw)
    return contacts.Contact(**fields)


def _golden_with_boxes(d, boxes=True):
    """The golden shipment with the replies on disk, the golden choices awarded; the awarded answers carry box sizes
    when ``boxes`` is true. Returns (shipment, rate table file)."""
    s = shipment.create(d, "DEMO-1", {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    for c in json.loads((GOLD / "contacts.json").read_text(encoding="utf-8")):
        contacts.add(d, contacts.from_dict(c))
    contacts.add(d, _forwarder())
    found = contacts.load(d)
    for r in json.loads((GOLD / "requests.json").read_text(encoding="utf-8")):
        sourcing.build_request(d, s, found[r["supplier"]], r["lines"], demo_profile(), ["en"], date(2026, 12, 14),
                               date(2027, 1, 5), date(2026, 12, 18))
    for data in json.loads((GOLD / "replies.json").read_text(encoding="utf-8")):
        for ln in data["lines"]:
            if boxes and (data["supplier"], ln["line"]) in BOXES:
                ln["packing"] = {"box_cm": BOXES[(data["supplier"], ln["line"])]}
        req = sourcing.load_request(d, s.id, data["request"])
        sourcing.record_reply(d, s.id, sourcing.read_reply(data, s, req))
    table = fx.parse_tcmb((GOLD / "tcmb_2026-12-12.xml").read_bytes(), "ForexBuying", retrieved_at="2026-12-12T09:00:00Z")
    rates = fx.save_table(table, d)
    sourcing.award(d, s, CHOICES, AS_OF, ORDER, fx.load_table(rates))
    return shipment.load(d, "DEMO-1"), rates


def _inputs(d):
    """What the cargo and pickup functions are given: the award, every reply (current and superseded), the contacts."""
    award = shipment.load_award(d, "DEMO-1")
    current, superseded = sourcing.current_replies(d, "DEMO-1")
    return award, current + superseded, contacts.load(d)


def _build(d, s=None, final=False, equipment="FTL", langs=("en",), **kw):
    args = dict(langs=list(langs), issue_date=ISSUE, reply_by=REPLY_BY, equipment=equipment, insurance_wanted=False,
                order_date=ORDER, final=final)
    args.update(kw)
    return freight.build_request(d, s or shipment.load(d, "DEMO-1"), _forwarder(), demo_profile(), **args)


def _cells(result):
    return sheets.read_html(Path(result["html"]).read_text(encoding="utf-8"))


def _code(testcase, call):
    with testcase.assertRaises(freight.FreightError) as cm:
        call()
    return cm.exception.code


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _set_mode(d, mode):
    return shipment.update(d, "DEMO-1", lambda s: dataclasses.replace(s, mode=mode))


def _set_line(d, no, **fields):
    def change(s):
        return dataclasses.replace(s, lines=[dataclasses.replace(ln, **fields) if ln.no == no else ln for ln in s.lines])
    return shipment.update(d, "DEMO-1", change)


class Cargo(unittest.TestCase):
    def test_golden_cargo(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, _ = _inputs(d)
            cargo = freight.cargo(s, award, replies)
            oracle = sum((landed.cbm(*(Decimal(x) for x in BOXES[(CHOICES[no], no)]), SHIP_BOXES[no])
                          for no in CHOICES), Decimal(0))
            self.assertEqual(cargo.packages, 210)
            self.assertEqual(cargo.gross_kg, Decimal("3688"))
            self.assertEqual(cargo.net_kg, Decimal("3480"))
            self.assertEqual(cargo.cbm, oracle)
            self.assertEqual(cargo.chargeable_kg, landed.chargeable_kg(Decimal("3688"), oracle, s.mode))

    def test_cbm_null_when_dims_missing(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d, boxes=False)
            award, replies, _ = _inputs(d)
            cargo = freight.cargo(s, award, replies)
            self.assertIsNone(cargo.cbm)
            self.assertIsNone(cargo.chargeable_kg)
            self.assertEqual(cargo.packages, 210)  # what is known stays
            cells = _cells(_build(d))
            self.assertEqual(cells["f:cbm"], labels.label("frq_to_confirm", "en"))
            self.assertEqual(cells["f:chargeable"], labels.label("frq_to_confirm", "en"))

    def test_cbm_null_when_one_line_lacks_dims(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, _ = _inputs(d)
            lacking = [dataclasses.replace(r, lines=[dataclasses.replace(
                ln, packing=sourcing.Packing(None, None, None, None)) if (r.supplier_id, ln.line_no) == ("sup-e", 3) else ln
                for ln in r.lines]) for r in replies]
            self.assertIsNone(freight.cargo(s, award, lacking).cbm)

    def test_no_award_means_no_cbm(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            _, replies, _ = _inputs(d)
            cargo = freight.cargo(s, None, replies)
            self.assertIsNone(cargo.cbm)
            self.assertEqual(cargo.packages, 210)

    def test_zero_is_missing_never_a_figure(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _set_line(d, 1, boxes=0, gross_kg=Decimal("0"))
            s = shipment.load(d, "DEMO-1")
            award, replies, _ = _inputs(d)
            cargo = freight.cargo(s, award, replies)
            self.assertIsNone(cargo.packages)
            self.assertIsNone(cargo.gross_kg)
            self.assertIsNone(cargo.cbm)
            self.assertEqual(cargo.net_kg, Decimal("3480"))
            cells = _cells(_build(d))
            for key in ("packages", "gross", "cbm", "chargeable"):
                self.assertEqual(cells["f:" + key], labels.label("frq_to_confirm", "en"), key)

    def test_missing_weight_or_boxes_is_null(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _set_line(d, 2, boxes=None, net_kg=None)
            s = shipment.load(d, "DEMO-1")
            award, replies, _ = _inputs(d)
            cargo = freight.cargo(s, award, replies)
            self.assertIsNone(cargo.packages)
            self.assertIsNone(cargo.net_kg)
            self.assertEqual(cargo.gross_kg, Decimal("3688"))

    def test_a_corrupt_decimal_is_a_coded_error(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            base = shipment.folder(d, "DEMO-1")
            path = base / "shipment.json"
            path.write_text(path.read_text(encoding="utf-8").replace('"gross_kg": "2040"', '"gross_kg": "x"'),
                            encoding="utf-8")
            self.assertEqual(self._shipment_code(d), "E_SHIPMENT_INVALID")

    def test_a_corrupt_award_is_a_coded_error(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            path = shipment.folder(d, "DEMO-1") / "award.json"
            path.write_text(path.read_text(encoding="utf-8").replace('"qty": "1200"', '"qty": "x"'), encoding="utf-8")
            self.assertEqual(self._shipment_code(d), "E_AWARD_INVALID")

    def _shipment_code(self, d):
        with self.assertRaises(shipment.ShipmentError) as cm:
            _build(d)
        return cm.exception.code


class Pickups(unittest.TestCase):
    def test_pickups_and_ready_dates(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, found = _inputs(d)
            ps = freight.pickups(s, award, replies, found, ORDER)
            self.assertEqual([p.label for p in ps], [found[x].name for x in ("sup-a", "sup-d", "sup-e")])
            self.assertEqual([p.ready_date for p in ps], ["2026-12-28", "2027-01-03", "2026-12-24"])
            self.assertEqual([p.line_nos for p in ps], [[1], [2], [3]])
            self.assertEqual(ps[0].address_lines, ["Deneme Sk. 1", "Bursa", "TR"])
            self.assertEqual(ORDER + timedelta(days=14), date(2026, 12, 28))

    def test_ready_date_follows_the_order_date(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, found = _inputs(d)
            ps = freight.pickups(s, award, replies, found, date(2027, 1, 1))
            self.assertEqual([p.ready_date for p in ps], ["2027-01-15", "2027-01-21", "2027-01-11"])

    def test_a_named_loading_place_groups_lines(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _set_line(d, 1, loading_place="Mersin port")
            _set_line(d, 3, loading_place="Mersin port")
            s = shipment.load(d, "DEMO-1")
            award, replies, found = _inputs(d)
            ps = freight.pickups(s, award, replies, found, ORDER)
            self.assertEqual([(p.label, p.line_nos) for p in ps], [("Mersin port", [1, 3]), (found["sup-d"].name, [2])])
            self.assertEqual(ps[0].ready_date, "2026-12-28")  # the later of the two lead times
            self.assertEqual(ps[0].address_lines, [])

    def test_unawarded_line_has_no_ready_date(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, found = _inputs(d)
            del award["lines"]["2"]
            ps = freight.pickups(s, award, replies, found, ORDER)
            self.assertEqual([p.line_nos for p in ps], [[1], [2], [3]])
            self.assertIsNone(ps[1].ready_date)
            self.assertEqual(ps[1].label, "")

    def test_no_award_at_all(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            _, replies, found = _inputs(d)
            ps = freight.pickups(s, None, replies, found, ORDER)
            self.assertEqual([(p.line_nos, p.ready_date) for p in ps], [([1, 2, 3], None)])

    def test_no_lead_time_gives_no_ready_date(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            award, replies, found = _inputs(d)
            nolead = [dataclasses.replace(r, lines=[dataclasses.replace(ln, lead_days=None) for ln in r.lines])
                      for r in replies]
            ps = freight.pickups(s, award, nolead, found, ORDER)
            self.assertEqual([p.ready_date for p in ps], [None, None, None])

    def test_sheet_prints_the_pickups(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            cells = _cells(_build(d))
            self.assertEqual([cells["t:pickups:%d:ready" % i] for i in range(3)], ["28.12.2026", "03.01.2027", "24.12.2026"])
            self.assertEqual(cells["t:pickups:0:lines"], "1")
            self.assertIn("Deneme Sk. 1", cells["t:pickups:0:address"])


class Content(unittest.TestCase):
    def test_required_items_for_cip(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            cells = _cells(_build(d))
            required, estimate = labels.label("frq_required", "en"), labels.label("frq_for_estimate", "en")
            want = {"export_clearance": required, "main_carriage": required, "insurance": required,
                    "unloading_at_destination": estimate, "import_clearance": estimate}
            for i, key in enumerate(landed.COMPONENTS):
                self.assertEqual(cells["t:items:%d:status" % i], want[key], key)
                self.assertEqual(cells["t:items:%d:item" % i], labels.label("frq_c_" + key, "en"), key)
                self.assertIsNone(cells["t:items:%d:answer" % i])

    def test_required_items_follow_the_rule(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            shipment.update(d, "DEMO-1", lambda s: dataclasses.replace(s, rule="EXW"))
            cells = _cells(_build(d))
            self.assertEqual(cells["t:items:0:status"], labels.label("frq_for_estimate", "en"))
            self.assertEqual(cells["t:items:1:status"], labels.label("frq_for_estimate", "en"))

    def test_fields(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            r = _build(d, equipment="FTL", insurance_wanted=True, langs=("en", "tr"))
            cells = _cells(r)
            self.assertEqual(cells["f:equipment"], "FTL")
            self.assertEqual(cells["f:mode"], labels.bilingual("frq_mode_road", ["en", "tr"]))
            self.assertEqual(cells["f:reply_by"], "21.12.2026")
            self.assertEqual(cells["f:delivery"], "CIP Tashkent, UZ")
            self.assertEqual(cells["f:insurance"], labels.bilingual("frq_insurance_yes", ["en", "tr"]))
            self.assertEqual(cells["f:dangerous"], labels.bilingual("frq_none_declared", ["en", "tr"]))
            self.assertEqual(cells["f:packages"], "210")
            self.assertEqual(cells["f:gross"], "3688")
            self.assertEqual(cells["f:net"], "3480")
            self.assertIn("Uydurma Lojistik Ltd.", cells["f:forwarder"])

    def test_dangerous_goods_given(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            cells = _cells(_build(d, dangerous="UN 1950, class 2"))
            self.assertEqual(cells["f:dangerous"], "UN 1950, class 2")
            with self.assertRaises(freight.FreightError):
                _build(d, dangerous="   ")

    def test_sea_equipment(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _set_mode(d, "sea")
            for equipment in ("20GP", "40GP", "40HC", "LCL"):
                cells = _cells(_build(d, equipment=equipment))
                self.assertEqual(cells["f:equipment"], equipment)
                self.assertEqual(cells["f:mode"], labels.label("frq_mode_sea", "en"))

    def test_ru_and_tr_labels_exist(self):
        keys = ["frq", "frq_to", "frq_mode", "frq_mode_road", "frq_mode_sea", "frq_equipment", "frq_delivery",
                "frq_insurance", "frq_insurance_yes", "frq_insurance_no", "frq_dangerous", "frq_none_declared",
                "frq_packages", "frq_cbm", "frq_chargeable", "frq_to_confirm", "frq_pickups", "frq_pickup",
                "frq_address", "frq_ready", "frq_lines", "frq_items", "frq_item", "frq_status", "frq_required",
                "frq_for_estimate", "frq_answer", "frq_note"] + ["frq_c_" + c for c in landed.COMPONENTS]
        for key in keys:
            for lang in ("en", "tr", "ru"):
                self.assertTrue(labels.label(key, lang).strip(), (key, lang))
        with temp_dir() as d:
            _golden_with_boxes(d)
            html = Path(_build(d, langs=("ru",))["html"]).read_text(encoding="utf-8")
            for key in ("frq", "frq_required", "frq_for_estimate", "frq_c_main_carriage"):
                self.assertIn(labels.label(key, "ru"), html, key)

    def test_brand_is_the_users_not_caravan(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            html = Path(_build(d)["html"]).read_text(encoding="utf-8")
            self.assertIn("Kurmaca Ev Tekstili", html)
            self.assertNotIn("Caravan", html)


class Confidential(unittest.TestCase):
    def test_no_buyer_name(self):
        with temp_dir() as d:
            s, _ = _golden_with_boxes(d)
            self.assertEqual(s.buyer.name, "Xayoliy Savdo MChJ")  # the shipment does know the buyer
            for final in (False, True):
                r = _build(d, final=final, langs=("en", "tr"))
                html = Path(r["html"]).read_text(encoding="utf-8")
                cells = " ".join(str(v) for v in sheets.read_xlsx(Path(r["xlsx"])).values() if v is not None)
                record = Path(r["record_file"]).read_text(encoding="utf-8")
                for text in (html, cells, record):
                    self.assertNotIn("Xayoliy", text)
                    for price in ("11.90", "8.70", "9.05", "571.20"):  # sale prices and a supplier price
                        self.assertNotIn(price, text)
                self.assertIn("UZ", html)  # the destination country is printed

    def test_nothing_in_documents(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _build(d, final=True)
            self.assertFalse((d / "documents").exists())


class Refusals(unittest.TestCase):
    def test_air_refused(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            for mode in ("air", "rail", "multimodal"):
                _set_mode(d, mode)
                self.assertEqual(_code(self, lambda: _build(d)), "E_MODE_NOT_COVERED", mode)
            self.assertFalse((shipment.folder(d, "DEMO-1") / "frq").exists())

    def test_bad_equipment_refused(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            for bad in ("40HC", "20GP", "LCL", "ftl", "TRUCK", "", None, 5):  # the road shipment
                self.assertEqual(_code(self, lambda: _build(d, equipment=bad)), "E_REQUEST_INVALID", repr(bad))
            _set_mode(d, "sea")
            for bad in ("FTL", "LTL", "40hc", "45HC", "reefer"):
                self.assertEqual(_code(self, lambda: _build(d, equipment=bad)), "E_REQUEST_INVALID", repr(bad))
            self.assertFalse((shipment.folder(d, "DEMO-1") / "sheets" / "frq_draft-fwd-1-FTL.html").exists())

    def test_forwarder_must_be_a_forwarder(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            code = _code(self, lambda: freight.build_request(
                d, shipment.load(d, "DEMO-1"), _forwarder(role="supplier"), demo_profile(), ["en"], ISSUE, REPLY_BY,
                "FTL", False, ORDER))
            self.assertEqual(code, "E_REQUEST_INVALID")

    def test_dates_are_checked(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            for field in ("issue_date", "reply_by", "order_date"):
                for bad in ("2026-13-45", "28.12.2026", "2026-1-5", "", None, 20261228):
                    self.assertEqual(_code(self, lambda: _build(d, **{field: bad})), "E_REQUEST_INVALID", (field, bad))
            ok = _build(d, issue_date="2026-12-14", reply_by="2026-12-21", order_date="2026-12-14")  # text dates are fine
            self.assertEqual(ok["request"]["reply_by"], "2026-12-21")

    def test_bad_insurance_flag(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            self.assertEqual(_code(self, lambda: _build(d, insurance_wanted="yes")), "E_REQUEST_INVALID")

    def test_unknown_rule_is_a_coded_error(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            shipment.update(d, "DEMO-1", lambda s: dataclasses.replace(s, rule="XYZ"))
            self.assertEqual(_code(self, lambda: _build(d)), "E_REQUEST_INVALID")

    def test_control_character_is_a_sheet_error_on_both_paths(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            for final in (False, True):
                self.assertEqual(_code(self, lambda: _build(d, final=final, dangerous="UN 1950\x01")), "E_SHEET_INVALID")
            self.assertFalse(numbering.Counter(d).knows("FRQ-2026-0001"))  # the refusal took no number


class Numbering(unittest.TestCase):
    def test_final_numbered_frq(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            r = _build(d, final=True)
            self.assertEqual(r["number"], "FRQ-2026-0001")
            self.assertEqual(r["request"]["id"], "FRQ-2026-0001")
            base = shipment.folder(d, "DEMO-1")
            self.assertTrue((base / "sheets" / "frq_FRQ-2026-0001.html").is_file())
            self.assertTrue((base / "sheets" / "frq_FRQ-2026-0001.xlsx").is_file())
            self.assertTrue((base / "frq" / "FRQ-2026-0001.json").is_file())
            self.assertEqual(_cells(r)["number"], "FRQ-2026-0001")
            again = _build(d, final=True, issue_date=date(2026, 12, 15))  # another day, the same request
            self.assertEqual(again["number"], "FRQ-2026-0001")
            other = _build(d, final=True, equipment="LTL")
            self.assertEqual(other["number"], "FRQ-2026-0002")

    def test_draft_has_banner_and_no_number(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            r = _build(d)
            self.assertIsNone(r["number"])
            self.assertEqual(r["request"]["id"], "draft-fwd-1-FTL")
            self.assertEqual(_cells(r)["banner"], labels.label("draft", "en"))
            self.assertTrue((shipment.folder(d, "DEMO-1") / "frq" / "draft-fwd-1-FTL.json").is_file())
            self.assertEqual(numbering.Counter(d).knows("FRQ-2026-0001"), False)

    def test_changed_content_is_the_changed_code(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            _build(d, final=True)
            self.assertEqual(_code(self, lambda: _build(d, final=True, insurance_wanted=True)), "E_REQUEST_CHANGED")

    def test_a_cancelled_number_has_its_own_code(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            number = _build(d, final=True)["number"]
            numbering.Counter(d).cancel(number)
            self.assertEqual(_code(self, lambda: _build(d, final=True)), "E_REQUEST_CANCELLED")

    def test_record_lines_are_sorted_and_unique(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            r = _build(d)
            self.assertEqual(r["request"]["lines"], [1, 2, 3])
            self.assertEqual(r["request"]["equipment"], "FTL")

    def test_record_is_valid_json_with_the_request(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            r = _build(d, final=True, insurance_wanted=True, dangerous="none")
            rec = io_utf8.read_json(Path(r["record_file"]))
            self.assertEqual((rec["forwarder"], rec["shipment"], rec["insurance_wanted"], rec["reply_by"]),
                             ("fwd-1", "DEMO-1", True, "2026-12-21"))


class Locking(unittest.TestCase):
    def test_reads_and_writes_under_one_lock(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            lock_file = shipment.folder(d, "DEMO-1") / ".lock.lock"
            s = shipment.load(d, "DEMO-1")
            seen = []
            patched = []
            for owner, name in ((shipment, "load"), (shipment, "load_award"), (sourcing, "current_replies"),
                                (contacts, "load"), (io_utf8, "atomic_write_json")):
                real = getattr(owner, name)

                def spy(*a, _real=real, **k):
                    seen.append(lock_file.exists())
                    return _real(*a, **k)
                setattr(owner, name, spy)
                patched.append((owner, name, real))
            try:
                _build(d, s, final=True)
            finally:
                for owner, name, real in patched:
                    setattr(owner, name, real)
            self.assertTrue(seen and all(seen), seen)

    def test_another_holder_blocks_it(self):
        with temp_dir() as d:
            _golden_with_boxes(d)
            with shipment.locked(d, "DEMO-1"):
                _build(d)  # the same thread may take it again
            with FileLock(shipment.folder(d, "DEMO-1") / ".lock", timeout=0.2):  # and it was let go
                pass


class Cli(unittest.TestCase):
    def _data(self, d):
        _golden_with_boxes(d)
        shutil.copy(DEMO / "company.json", d / "company.json")

    def _argv(self, d, *extra, **over):
        args = {"--shipment": "DEMO-1", "--forwarder": "fwd-1", "--equipment": "FTL", "--reply-by": "2026-12-21",
                "--order-date": "2026-12-14", "--date": "2026-12-14"}
        args.update(over)
        flat = [x for kv in args.items() for x in kv]
        return ["freight", "request", "--data", str(d)] + flat + list(extra)

    def test_request_draft_and_final(self):
        with temp_dir() as d:
            self._data(d)
            code, out = _cli(self._argv(d))
            self.assertEqual(code, 0, out)
            self.assertIsNone(out["number"])
            self.assertTrue(Path(out["html"]).is_file())
            code, out = _cli(self._argv(d, "--final", "--lang", "tr,en"))
            self.assertEqual((code, out["number"]), (0, "FRQ-2026-0001"), out)
            code, out = _cli(self._argv(d, "--final", "--insurance", "--lang", "tr,en"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_REQUEST_CHANGED"), out)

    def test_subprocess_and_a_folder_with_turkish_letters(self):
        with temp_dir() as d:
            data = d / "Çalışma Klasörü"
            data.mkdir()
            self._data(data)
            r = run_cli(
                "freight", "request", "--data", data, "--shipment", "DEMO-1", "--forwarder", "fwd-1",
                "--equipment", "FTL", "--reply-by", "2026-12-21", "--order-date", "2026-12-14", "--date", "2026-12-14",
                "--final")
            self.assertEqual(r.code, 0, r.json)

    def test_errors_exit_two(self):
        with temp_dir() as d:
            self._data(d)
            for over, code in (({"--forwarder": "nobody"}, "E_CONTACT_NOT_FOUND"),
                               ({"--forwarder": "sup-a"}, "E_REQUEST_INVALID"),
                               ({"--equipment": "ZZZ"}, "E_REQUEST_INVALID"),
                               ({"--reply-by": "21.12.2026"}, "E_INPUT_INVALID"),
                               ({"--order-date": "2026-02-30"}, "E_INPUT_INVALID"),
                               ({"--shipment": "NOPE"}, "E_SHIPMENT_NOT_FOUND")):
                got, out = _cli(self._argv(d, **over))
                self.assertEqual((got, out["errors"][0]["code"]), (2, code), over)
            self.assertFalse((shipment.folder(d, "DEMO-1") / "frq").exists())


if __name__ == "__main__":
    unittest.main()
