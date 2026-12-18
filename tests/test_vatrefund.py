"""Purchase VAT log and refund data sheet, Plan 4B Task 31.

The golden case is G13: purchases 400,000.00 + 40,000.00 VAT and 150,000.00 + 30,000.00 VAT (TRY), linked to the demo
export of 27,840.00 USD (2,784,000 minor), give "input VAT recorded" 70,000.00 TRY (7,000,000 minor). Caravan only
prepares data: no output says a refund is due."""
import contextlib
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import demo_profile, temp_dir

from caravan import cli, contacts, fx, labels, seller, shipment, statuslog, vatrefund
from caravan.profile import save_profile
from caravan.vatrefund import VatRefundError

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
FIX = ROOT / "tests" / "fixtures" / "global" / "purchases"
ZZ_PACK = ROOT / "tests" / "fixtures" / "packs" / "zz"
SID = "DEMO-1"
AS_OF = date(2026, 12, 20)
MARKS_TR = json.loads((FIX / "marks-tr.json").read_text(encoding="utf-8"))


def _fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def _table(usd="42.5000"):
    return fx.RateTable(source="tcmb", base="TRY", rate_date="2026-12-15", rate_type="ForexBuying",
                        retrieved_at="2026-12-15T09:00:00Z", quotes={"USD": Decimal(usd)}, units={"USD": 1},
                        quote_style="base_per_unit", file_sha256="0" * 64)


def _world(d, country="TR", home="TRY", zz=False):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
    if zz:
        shutil.copytree(str(ZZ_PACK), str(d / "packs" / "zz"))
    save_profile(d, demo_profile(home_currency=home, country=country))


def _g13(d):
    for name in ("purchase-a.json", "purchase-b.json"):
        vatrefund.record_purchase(d, _fixture(name))


def _build(d, marks=None, table="usd", home=None):
    return vatrefund.build(d, "2026-12", AS_OF, _table() if table == "usd" else None,
                           MARKS_TR if marks is None else marks, seller.origin_pack(d), home)


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _words(result):
    out = [json.dumps(result["checklist"], ensure_ascii=False), " ".join(i.message for i in result["issues"])]
    for lang in ("en", "tr", "ru"):
        out.append(" ".join(str(v) for v in vatrefund.statements(result, lang).values()))
    return " ".join(out).casefold()


class InputVat(unittest.TestCase):
    def test_g13_input_vat(self):
        with temp_dir() as d:
            _world(d)
            _g13(d)
            r = _build(d)
            self.assertEqual(r["input_vat"]["total_minor"], 7000000)
            self.assertEqual((r["input_vat"]["home"], r["input_vat"]["count"]), ("TRY", 2))
            export = r["exports"][0]
            self.assertEqual((export["shipment"], export["invoice"], export["total_minor"], export["currency"]),
                             (SID, "GIB2026000000123", 2784000, "USD"))
            self.assertEqual(export["converted_minor"], 118320000)  # 27,840.00 x 42.5000
            self.assertEqual(vatrefund.statements(r, "en")["input_vat"], "input VAT recorded: 70,000.00 TRY")

    def test_purchase_not_linked_to_the_period_is_left_out(self):
        with temp_dir() as d:
            _world(d)
            _g13(d)
            vatrefund.record_purchase(d, _fixture("purchase-unlinked.json"))
            r = _build(d)
            self.assertEqual(r["input_vat"]["total_minor"], 7000000)
            self.assertEqual(r["unlinked"], [3])
            self.assertIn("W_PURCHASES_UNLINKED", [i.code for i in r["issues"]])
            other = vatrefund.build(d, "2027-01", AS_OF, None, {}, seller.origin_pack(d), None)
            self.assertEqual((other["exports"], other["input_vat"]["total_minor"]), ([], 0))

    def test_no_rate_means_not_converted_never_zero(self):
        with temp_dir() as d:
            _world(d)
            _g13(d)
            r = _build(d, table=None)
            self.assertIsNone(r["exports"][0]["converted_minor"])
            self.assertIsNone(r["exports_total"]["converted_minor"])
            self.assertIn("W_NOT_CONVERTED", [i.code for i in r["issues"]])
            self.assertEqual(r["input_vat"]["total_minor"], 7000000)  # the TRY purchases need no rate

    def test_a_correction_cancels_an_entry(self):
        with temp_dir() as d:
            _world(d)
            _g13(d)
            vatrefund.record_purchase(d, {"cancels": 2})
            self.assertEqual(_build(d)["input_vat"]["total_minor"], 4000000)
            log = (d / "purchases.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(log), 3)  # append-only: the first two lines are as they were
            with self.assertRaises(VatRefundError):
                vatrefund.record_purchase(d, {"cancels": 2})  # already cancelled
            with self.assertRaises(VatRefundError):
                vatrefund.record_purchase(d, {"cancels": 9})

    def test_vat_arithmetic_warns(self):
        with temp_dir() as d:
            _world(d)
            p, issues = vatrefund.record_purchase(d, _fixture("purchase-bad-arithmetic.json"))
            self.assertEqual([i.code for i in issues], ["W_VAT_ARITHMETIC"])
            self.assertEqual(p.vat_minor, 15000)  # saved as given
            _, fine = vatrefund.record_purchase(d, _fixture("purchase-a.json"))
            self.assertEqual(fine, [])

    def test_bad_purchases_are_refused_and_write_nothing(self):
        bad = [dict(_fixture("purchase-a.json"), net=400000.0), dict(_fixture("purchase-a.json"), net="400.000,00"),
               dict(_fixture("purchase-a.json"), date="20.11.2026"), dict(_fixture("purchase-a.json"), currency="XXQ"),
               dict(_fixture("purchase-a.json"), vat_rate=20), dict(_fixture("purchase-a.json"), supplier=" "),
               dict(_fixture("purchase-a.json"), colour="red"), dict(_fixture("purchase-a.json"), net="1.234", currency="TRY")]
        with temp_dir() as d:
            for data in bad:
                with self.subTest(data=data):
                    with self.assertRaises(VatRefundError) as cm:
                        vatrefund.record_purchase(d, data)
                    self.assertEqual(cm.exception.code, "E_PURCHASE_INVALID")
            self.assertFalse((d / "purchases.jsonl").exists())


class Prefill(unittest.TestCase):
    def test_prefill_from_award(self):
        with temp_dir() as d:
            _world(d)
            line = {"qty": "100", "total_minor": 0, "goods_minor": 0, "haulage_minor": 0}
            lines = {"1": dict(line, supplier="sup-fictional-a", goods_minor=1000000, total_minor=1000000),
                     "2": dict(line, supplier="sup-fictional-b", goods_minor=250050, total_minor=250050),
                     "3": dict(line, supplier="sup-fictional-a", goods_minor=500, total_minor=500)}
            (shipment.folder(d, SID) / "award.json").write_text(
                json.dumps({"shipment": SID, "currency": "TRY", "lines": lines}), encoding="utf-8")
            rows = vatrefund.prefill(d, SID)
            self.assertEqual([r["supplier"] for r in rows], ["sup-fictional-a", "sup-fictional-b"])
            self.assertEqual(rows[0], {"supplier": "sup-fictional-a", "number": None, "date": None, "net": "10005.00",
                                       "vat_rate": None, "vat": None, "currency": "TRY", "shipment": SID})
            self.assertEqual(rows[1]["net"], "2500.50")
            with self.assertRaises(VatRefundError):  # a draft is not a purchase until the user completes it
                vatrefund.record_purchase(d, rows[0])
            self.assertFalse((d / "purchases.jsonl").exists())

    def test_prefill_without_an_award(self):
        with temp_dir() as d:
            _world(d)
            with self.assertRaises(VatRefundError) as cm:
                vatrefund.prefill(d, SID)
            self.assertEqual(cm.exception.code, "E_NO_AWARD")


class Checklist(unittest.TestCase):
    def test_missing_item_listed(self):
        with temp_dir() as d:
            _world(d)
            r = _build(d)
            self.assertEqual(r["checklist"]["status"], "rule")
            self.assertEqual(r["missing"], ["customs_declaration"])
            by = {i["key"]: i["status"] for i in r["checklist"]["items"]}
            self.assertEqual(by["customs_declaration"], "missing")
            self.assertEqual(by["vat_borne_list"], "not_applicable")
            partial = _build(d, marks={"refund_request": "present"})
            self.assertEqual({i["status"] for i in partial["checklist"]["items"]}, {"present", "not_marked"})
            self.assertEqual(partial["missing"], [])
            self.assertIn("conversion_text", r["checklist"])
            self.assertIn("Central Bank", r["checklist"]["conversion_text"]["en"])  # the pack's rule, as text
            self.assertIsNone(r["ceiling"])  # this pack has no ceiling

    def test_a_ceiling_only_if_the_pack_has_one(self):
        with temp_dir() as d:
            _world(d, country="ZZ", home="USD", zz=True)
            r = vatrefund.build(d, "2026-12", AS_OF, None, _fixture("marks-zz.json"), seller.origin_pack(d), None)
            self.assertEqual(r["ceiling"], {"percent": "20", "base_minor": 2784000, "ceiling_minor": 556800, "home": "USD"})
            self.assertEqual(vatrefund.statements(r, "en")["ceiling"],
                             "ceiling by the pack's rule, for your accountant: 5,568.00 USD")
            self.assertEqual(r["missing"], ["zz_declaration"])

    def test_unknown_marks_warn_and_bad_marks_refuse(self):
        with temp_dir() as d:
            _world(d)
            r = _build(d, marks={"refund_request": "present", "nonsense": "present"})
            self.assertIn("W_MARK_UNKNOWN", [i.code for i in r["issues"]])
            for marks in ({"refund_request": "done"}, ["refund_request"]):
                with self.assertRaises(VatRefundError) as cm:
                    _build(d, marks=marks)
                self.assertEqual(cm.exception.code, "E_MARKS_INVALID")

    def test_generic_nothing_recorded(self):
        with temp_dir() as d:
            _world(d)
            save_profile(d, demo_profile(home_currency="TRY", country="QQ"))  # no pack for this country
            r = _build(d)
            self.assertEqual(r["checklist"]["status"], "no_pack")
            self.assertEqual(vatrefund.statements(r, "en")["checklist"], "no QQ pack installed; nothing recorded; check your rules")
            self.assertEqual((r["checklist"]["items"], r["ceiling"], r["missing"]), ([], None, []))
            self.assertEqual(r["input_vat"]["total_minor"], 0)  # the data sheet is still built
            save_profile(d, demo_profile(home_currency="TRY", country=None))  # generic origin mode
            g = _build(d)
            self.assertEqual(g["checklist"]["status"], "generic")
            self.assertIn("nothing recorded", vatrefund.statements(g, "en")["checklist"])

    def test_a_pack_with_no_rule_says_nothing_recorded_in_its_name(self):
        with temp_dir() as d:
            _world(d, country="ZZ", home="USD", zz=True)
            path = d / "packs" / "zz" / "texts.json"
            texts = json.loads(path.read_text(encoding="utf-8"))
            del texts["vat_refund"]
            path.write_text(json.dumps(texts), encoding="utf-8")
            r = vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), None)
            self.assertEqual(vatrefund.statements(r, "en")["checklist"],
                             "nothing recorded in the ZZ pack; check your rules")

    def test_never_refund_due(self):
        with temp_dir() as d:
            _world(d)
            _g13(d)
            for r in (_build(d), _build(d, marks={k: "present" for k in MARKS_TR})):
                said = _words(r)
                for banned in ("refund due", "eligible", "entitled", "you will receive", "you can claim", "compliant"):
                    self.assertNotIn(banned, said)
            for key, value in labels._labels().items():  # every word the sheet can print, in each language
                if key.startswith("vr_"):
                    for lang, text in value.items():
                        for banned in ("refund due", "eligible", "entitled", "compliant", "iade hakkı", "право на"):
                            self.assertNotIn(banned, text.casefold(), (key, lang))
            self.assertTrue(r["not_checked"])  # each statement comes with what was not checked


class HomeCurrency(unittest.TestCase):
    def test_home_from_profile_else_pack(self):  # C28
        with temp_dir() as d:
            _world(d, country="ZZ", home="EUR", zz=True)
            self.assertEqual(vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), None)["home"], "EUR")
            save_profile(d, demo_profile(country="ZZ"))  # no home_currency: the origin pack's currency
            self.assertEqual(vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), None)["home"], "USD")
            self.assertEqual(vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), "GBP")["home"], "GBP")
            save_profile(d, demo_profile(country="QQ"))  # no pack and no home: nothing to convert to
            none = vatrefund.build(d, "2026-12", AS_OF, None, {}, None, None)
            self.assertIsNone(none["home"])
            self.assertIsNone(none["exports"][0]["converted_minor"])
            self.assertIn("W_HOME_CURRENCY_UNKNOWN", [i.code for i in none["issues"]])

    def test_bad_period_refused(self):
        with temp_dir() as d:
            _world(d)
            for period in ("2026-13", "12.2026", "2026-1", ""):
                with self.assertRaises(VatRefundError):
                    vatrefund.build(d, period, AS_OF, None, {}, None, None)


class Command(unittest.TestCase):
    def test_purchase_prefill_and_build_through_the_cli(self):
        with temp_dir() as d:
            _world(d)
            fx.save_table(_table(), d)
            for name in ("purchase-a.json", "purchase-b.json"):
                code, out = _cli(["--data", str(d), "refund", "purchase", "--file", str(FIX / name)])
                self.assertEqual(code, 0, out)
            code, out = _cli(["--data", str(d), "refund", "purchase", "--file", str(FIX / "purchase-bad-arithmetic.json")])
            self.assertEqual((code, [w["code"] for w in out["warnings"]]), (0, ["W_VAT_ARITHMETIC"]))
            code, out = _cli(["--data", str(d), "refund", "build", "--period", "2026-12", "--as-of", "2026-12-20",
                              "--marks", str(FIX / "marks-tr.json"), "--lang", "en,tr"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["input_vat"]["total_minor"], 7015000)  # the two golden purchases and the third, as recorded
            self.assertEqual(out["missing"], ["customs_declaration"])
            self.assertEqual(out["statements"]["input_vat"][:19], "input VAT recorded:")
            html = Path(out["sheet"]["html"])
            self.assertEqual(html.parent, d / "workings")  # refund figures stay out of documents/
            self.assertFalse(list((d / "documents").glob("*vat*")) if (d / "documents").is_dir() else [])
            self.assertIn("2026-12", html.name)
            self.assertIn("input VAT recorded".casefold(), html.read_text(encoding="utf-8").casefold())

    def test_build_blocks_on_bad_input(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["--data", str(d), "refund", "build", "--period", "2026-13", "--as-of", "2026-12-20"])
            self.assertEqual(code, 2)
            code, out = _cli(["--data", str(d), "refund", "prefill", "--shipment", SID])
            self.assertEqual(code, 2)

    def test_prefill_command(self):
        with temp_dir() as d:
            _world(d)
            (shipment.folder(d, SID) / "award.json").write_text(json.dumps({"shipment": SID, "currency": "TRY", "lines": {
                "1": {"supplier": "sup-fictional-a", "qty": "1", "total_minor": 100, "goods_minor": 100, "haulage_minor": 0}}}),
                encoding="utf-8")
            code, out = _cli(["--data", str(d), "refund", "prefill", "--shipment", SID])
            self.assertEqual((code, out["purchases"][0]["net"]), (0, "1.00"))


class FixRound1(unittest.TestCase):
    def _cleared(self, d, tables=(("2026-12-15", "42.5000"), ("2026-12-18", "43.0000"))):
        _world(d)
        statuslog.add(d, SID, "export_cleared", "2026-12-15")
        for day, usd in tables:
            fx.save_table(fx.RateTable(source="tcmb", base="TRY", rate_date=day, rate_type="ForexBuying",
                                       retrieved_at=day + "T09:00:00Z", quotes={"USD": Decimal(usd)}, units={"USD": 1},
                                       quote_style="base_per_unit", file_sha256="0" * 64), d)

    def test_rate_of_the_closing_day_not_the_latest(self):
        with temp_dir() as d:
            self._cleared(d)
            r = vatrefund.build(d, "2026-12", AS_OF, None, MARKS_TR, seller.origin_pack(d), None)
            self.assertEqual(r["exports"][0]["converted_minor"], 118320000)  # 42.5, not 43.0 (119,712,000)
            self.assertEqual((r["exports"][0]["rate_date"], r["exports"][0]["closing_day"]), ("2026-12-15", "2026-12-15"))
            code, out = _cli(["--data", str(d), "refund", "build", "--period", "2026-12", "--as-of", "2026-12-20"])
            self.assertEqual((code, out["exports"][0]["converted_minor"]), (0, 118320000))

    def test_no_closing_day_or_no_earlier_table_is_not_converted(self):
        with temp_dir() as d:
            _world(d)  # no export_cleared in the status log
            fx.save_table(_table(), d)
            r = vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), None)
            self.assertIsNone(r["exports"][0]["converted_minor"])
            self.assertIn("not recorded", r["exports"][0]["not_converted"])
            self.assertIn("W_NOT_CONVERTED", [i.code for i in r["issues"]])
        with temp_dir() as d:
            self._cleared(d, tables=(("2026-12-18", "43.0000"),))  # only a later table: never used
            r = vatrefund.build(d, "2026-12", AS_OF, None, {}, seller.origin_pack(d), None)
            self.assertIsNone(r["exports"][0]["converted_minor"])
            self.assertIn("2026-12-15", r["exports"][0]["not_converted"])
            self.assertIsNone(r["exports_total"]["converted_minor"])

    def test_a_batch_with_a_bad_entry_writes_nothing(self):
        with temp_dir() as d:
            _world(d)
            batch = d / "batch.json"
            batch.write_text(json.dumps([_fixture("purchase-a.json"), dict(_fixture("purchase-b.json"), net=1.5)]),
                             encoding="utf-8")
            code, out = _cli(["--data", str(d), "refund", "purchase", "--file", str(batch)])
            self.assertEqual(code, 2)
            self.assertFalse((d / "purchases.jsonl").exists())
            batch.write_text(json.dumps([_fixture("purchase-a.json"), _fixture("purchase-b.json")]), encoding="utf-8")
            code, out = _cli(["--data", str(d), "refund", "purchase", "--file", str(batch)])
            self.assertEqual((code, len(out["purchases"])), (0, 2))

    def test_sheet_shows_the_ceiling_and_its_base(self):
        with temp_dir() as d:
            _world(d, country="ZZ", home="USD", zz=True)
            code, out = _cli(["--data", str(d), "refund", "build", "--period", "2026-12", "--as-of", "2026-12-20"])
            self.assertEqual(code, 0, out)
            html = Path(out["sheet"]["html"]).read_text(encoding="utf-8")
            self.assertIn("20 % of the export value 27,840.00 USD = 27,840.00 USD", html)
            self.assertIn("ceiling 5,568.00 USD", html)

    def test_supplier_shown_by_name_and_duplicates_key_on_the_id(self):
        with temp_dir() as d:
            _world(d)
            contacts.add(d, contacts.Contact("sup-a", "supplier", "Fictional Yarn Ltd", ["1 Test St"], "TR"))
            _, first = vatrefund.record_purchase(d, dict(_fixture("purchase-a.json"), supplier="sup-a"))
            p, again = vatrefund.record_purchase(d, dict(_fixture("purchase-a.json"), supplier="fictional yarn ltd"))
            self.assertEqual((first, p.supplier), ([], "sup-a"))
            self.assertEqual([i.code for i in again], ["W_PURCHASE_DUPLICATE"])
            r = _build(d)
            sheet = vatrefund.sheet(r, ["en"])
            cells = [row["supplier"] for t in sheet.tables if t.key == "purchases" for row in t.rows]
            self.assertEqual(cells, ["Fictional Yarn Ltd (sup-a)"] * 2)


class GenericWording(unittest.TestCase):
    """Plan 4B final review M7: one wording for "no pack for this country" and one for "no country known", in every
    module and language; M8: the unused rq_line_no_hs label is gone."""

    def test_one_wording_each(self):
        data = json.loads((Path(labels.__file__).parent / "data" / "labels.json").read_text(encoding="utf-8"))
        for lang in ("en", "tr", "ru"):
            no_pack = {data[k][lang] for k in ("vr_no_pack", "rc_pr_no_pack", "rq_v_no_pack", "cm_no_pack")}
            generic = {data[k][lang] for k in ("vr_generic", "rc_pr_nothing_generic", "cm_nothing_generic")}
            self.assertEqual(len(no_pack), 1, (lang, no_pack))
            self.assertEqual(len(generic), 1, (lang, generic))
        self.assertEqual(data["vr_no_pack"]["en"], "no {cc} pack installed; nothing recorded; check your rules")
        self.assertEqual(data["vr_generic"]["en"], "no pack installed; nothing recorded; check your rules")

    def test_unused_label_removed(self):
        data = json.loads((Path(labels.__file__).parent / "data" / "labels.json").read_text(encoding="utf-8"))
        self.assertNotIn("rq_line_no_hs", data)


if __name__ == "__main__":
    unittest.main()
