"""Task 17a (Plan 4B): pack format v2, ``"status": "to_confirm"`` on every pack entry."""
import copy
import csv
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT, run_cli, temp_dir

from caravan import feasibility, landed, packs

FIX = ROOT / "tests" / "fixtures"
PACKS = FIX / "packs"
TODAY = date(2026, 12, 6)


def pack_copy(tmp, pack=None, texts=None, fees=None, rates=None):
    """A temp copy of the zz fixture pack under <tmp>/packs/zz; the optional arguments edit pack.json, texts.json (made
    when absent), fees.json and the rates.csv rows (dicts, with a ``status`` column when a row sets one)."""
    folder = Path(tmp) / "packs" / "zz"
    shutil.copytree(str(PACKS / "zz"), str(folder))
    if texts is not None:
        (folder / "texts.json").write_text("{}", encoding="utf-8")
        edit_json(folder / "pack.json", lambda d: d["files"].update(
            {"texts.json": {"source": "Test source T", "checked_on": "2026-11-01"}}))
    for name, edit in (("pack.json", pack), ("texts.json", texts), ("fees.json", fees)):
        if edit is not None:
            edit_json(folder / name, edit)
    if rates is not None:
        with open(folder / "rates.csv", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            header, rows = list(reader.fieldnames), list(reader)
        rates(rows)
        if any("status" in r for r in rows) and "status" not in header:
            header.append("status")
        with open(folder / "rates.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header, restval="", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return folder


def edit_json(path, change):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    change(data)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def problems(folder):
    return [(i.code, i.message) for i in packs.validate_pack(folder, TODAY)]


def landed_input():
    return json.loads((FIX / "landed" / "zz-demo.json").read_text(encoding="utf-8"))


def codes_in(result):
    return [i["code"] for i in result["issues"]]


class StatusValidationTest(unittest.TestCase):
    def test_to_confirm_without_source_allowed(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update(
                {"k": {"status": "to_confirm", "source": None, "checked_on": None, "text": {"en": "x"}}}))
            self.assertEqual(problems(folder), [])
            folder = pack_copy(tmp / "b", texts=lambda d: d.update({"k": {"status": "to_confirm", "text": {"en": "x"}}}))
            self.assertEqual(problems(folder), [])

    def test_confirmed_without_source_refused(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update({"k": {"source": None, "checked_on": None,
                                                                    "text": {"en": "x"}}}))
            found = problems(folder)
            self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"])
            self.assertIn('"status": "to_confirm"', found[0][1])
            self.assertIn("texts.json", found[0][1])

    def test_to_confirm_body_may_be_omitted(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update({"k": {"status": "to_confirm"}}),
                               fees=lambda d: d["fees"].append({"name": "Later fee", "status": "to_confirm"}),
                               pack=lambda d: d.update(agreements=[{"id": "ZZ-PTA", "status": "to_confirm"}]))
            self.assertEqual(problems(folder), [])
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            self.assertTrue(packs.is_to_confirm(pack.fees[-1]))
            self.assertTrue(packs.is_to_confirm(pack.agreements[0]))
            # without the status the same bodiless entry is refused
            folder = pack_copy(tmp / "b", texts=lambda d: d.update({"k": {"source": "S", "checked_on": "2026-11-01"}}))
            self.assertEqual([c for c, _ in problems(folder)], ["E_PACK_INVALID"])

    def test_destination_block_to_confirm(self):
        def change(d):
            d["destination"] = {"status": "to_confirm", "customs_value_basis": None}
        with temp_dir() as tmp:
            folder = pack_copy(tmp, pack=change)
            self.assertEqual(problems(folder), [])
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            self.assertTrue(packs.is_to_confirm(pack.destination))
            res = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=[folder.parent])
            codes = codes_in(res)
            self.assertIn("W_PACK_TO_CONFIRM", codes)
            self.assertIn("W_CUSTOMS_BASIS_ASSUMED", codes)  # no basis recorded: CIF is assumed and said so

    def test_destination_without_status_still_needs_its_basis(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, pack=lambda d: d["destination"].update(customs_value_basis=None))
            self.assertEqual([c for c, _ in problems(folder)], ["E_PACK_INVALID"])

    def test_files_entry_and_base_amount_status(self):
        def change(d):
            d["files"]["fees.json"] = {"status": "to_confirm", "source": None, "checked_on": None}
            d["base_amounts"] = {"BRV": {"status": "to_confirm"}}
        with temp_dir() as tmp:
            folder = pack_copy(tmp, pack=change)
            self.assertEqual(problems(folder), [])
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            self.assertTrue(packs.is_to_confirm(pack.base_amounts["BRV"]))

    def test_bad_status_refused(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update({"k": {"status": "tbc", "source": "S",
                                                                    "checked_on": "2026-11-01",
                                                                    "text": {"en": "x"}}}))
            found = problems(folder)
            self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"])
            self.assertIn("texts.json", found[0][1])
            self.assertIn("'k'", found[0][1])
            self.assertIn("to_confirm", found[0][1])
            self.assertIn("tbc", found[0][1])

    def test_is_to_confirm(self):
        self.assertTrue(packs.is_to_confirm({"status": "to_confirm"}))
        self.assertFalse(packs.is_to_confirm({"source": "S"}))
        self.assertFalse(packs.is_to_confirm({"status": "tbc"}))
        self.assertEqual(packs.STATUS, ("to_confirm",))


class RatesStatusColumnTest(unittest.TestCase):
    def mark_all(self, rows):
        for r in rows:
            r["status"] = "to_confirm"
            r["source"], r["checked_on"] = "", ""

    def test_both_headers_accepted(self):
        with temp_dir() as tmp:
            plain = pack_copy(tmp / "a")
            self.assertEqual(problems(plain), [])
            marked = pack_copy(tmp / "b", rates=self.mark_all)
            self.assertEqual(problems(marked), [])
            with open(marked / "rates.csv", encoding="utf-8") as f:
                first = f.readline().strip().split(",")
            self.assertEqual(first, packs.RATES_HEADER + ["status"])
            pack = packs.load_pack("ZZ", roots=[marked.parent])
            self.assertTrue(all(packs.is_to_confirm(r) and r.source is None and r.checked_on is None
                                for r in pack.rows))

    def test_row_without_status_and_without_source_refused(self):
        def change(rows):
            rows[0]["source"] = ""
        with temp_dir() as tmp:
            found = problems(pack_copy(tmp, rates=change))
            self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"])
            self.assertIn('"status": "to_confirm"', found[0][1])

    def test_bad_status_cell_refused(self):
        def change(rows):
            rows[0]["status"] = "tbc"
        with temp_dir() as tmp:
            found = problems(pack_copy(tmp, rates=change))
            self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"])
            self.assertIn("rates.csv line 2", found[0][1])
            self.assertIn("to_confirm", found[0][1])

    def test_to_confirm_row_warns_in_landed(self):
        def change(rows):
            for r in rows:
                if r["tax"] == "vat" or r["code"] == "6302":
                    r["status"] = "to_confirm"
        with temp_dir() as tmp:
            roots = [pack_copy(tmp, rates=change).parent]
            res = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=roots)
            warned = [i for i in res["issues"] if i["code"] == "W_PACK_TO_CONFIRM"]
            self.assertTrue(warned)
            self.assertTrue(all("[TO CONFIRM]" in i["message"] and "ZZ" in i["message"] for i in warned))
            self.assertTrue(any(s.get("status") == "to_confirm" and "[TO CONFIRM]" in s["item"]
                                for s in res["sources"]))
            plain = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=[PACKS])
            self.assertNotIn("W_PACK_TO_CONFIRM", codes_in(plain))
            self.assertTrue(all("status" not in s for s in plain["sources"]))


class TextsReadersTest(unittest.TestCase):
    def test_invoice_notes_to_confirm_is_marked(self):
        from caravan import seller
        entry = {"status": "to_confirm", "source": None, "checked_on": None,
                 "notes": [{"key": "n1", "text": {"en": "Test note"}, "code": "T1"}]}
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update(invoice_notes=entry))
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            notes, warnings = seller.invoice_notes(pack, TODAY)
            self.assertEqual(notes[0].text, "[TO CONFIRM] Test note")
            self.assertEqual([w.code for w in warnings], ["W_PACK_TO_CONFIRM"])

    def test_invoice_notes_to_confirm_without_body(self):
        from caravan import seller
        with temp_dir() as tmp:
            folder = pack_copy(tmp, texts=lambda d: d.update(invoice_notes={"status": "to_confirm"}))
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            notes, warnings = seller.invoice_notes(pack, TODAY)
            self.assertEqual(notes, [])
            self.assertEqual([w.code for w in warnings], ["W_PACK_TO_CONFIRM"])


class FixRound1Test(unittest.TestCase):
    def test_to_confirm_alternative_row_without_checked_on(self):
        def change(rows):
            for r in rows:
                if r["regime"] == "ZZ-TR PTA":
                    r["status"] = "to_confirm"
                    r["source"], r["checked_on"] = "", ""
        with temp_dir() as tmp:
            folder = pack_copy(tmp, rates=change)
            res = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=[folder.parent])
            alt = res["lines"][0]["alternatives"][0]
            self.assertEqual(alt["regime"], "ZZ-TR PTA")
            self.assertIsNone(alt["checked_on"])
            self.assertIn("W_PACK_TO_CONFIRM", codes_in(res))

    def test_bodiless_to_confirm_origin_document_warns(self):
        from caravan import transport

        def change(d):
            d["roles"] = ["origin", "destination"]
            d["origin_documents"] = [{"status": "to_confirm"}]
        with temp_dir() as tmp:
            folder = pack_copy(tmp, pack=change)
            pack = packs.load_pack("ZZ", roots=[folder.parent])
            found = transport.origin_warnings(pack, pack, "2026-12-10")
            self.assertEqual([w.code for w in found], ["W_PACK_TO_CONFIRM"])


class FeeAndBaseTest(unittest.TestCase):
    def test_to_confirm_fee_and_base_warn(self):
        def pack(d):
            d["base_amounts"] = {"BRV": {"amount": "440000", "currency": "UZS", "valid_from": "2026-09-01",
                                         "source": None, "checked_on": None, "status": "to_confirm"}}

        def fees(d):
            for f in d["fees"]:
                f["status"] = "to_confirm"
                f["source"] = f["checked_on"] = None
        with temp_dir() as tmp:
            folder = pack_copy(tmp, pack=pack, fees=fees)
            self.assertEqual(problems(folder), [])
            res = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=[folder.parent])
            where = [i["message"] for i in res["issues"] if i["code"] == "W_PACK_TO_CONFIRM"]
            self.assertTrue(any("fee " in m for m in where), where)

    def test_bodiless_fee_is_missing_not_zero(self):
        with temp_dir() as tmp:
            folder = pack_copy(tmp, fees=lambda d: d["fees"].append({"name": "Later fee", "status": "to_confirm"}))
            res = landed.compute(landed_input(), TODAY, data_dir=tmp, roots=[folder.parent])
            self.assertFalse(res["complete"])
            self.assertTrue(any(m["item"] == "fee Later fee" for m in res["missing"]))
            self.assertIn("W_PACK_TO_CONFIRM", codes_in(res))


class FeasibilityGateTest(unittest.TestCase):
    def build(self, roots, tmp):
        return feasibility.build(landed_input(), "CIP", feasibility_margin(), TODAY, None, None, None, None, tmp,
                                 roots)

    def test_understated_lists_the_warning(self):
        self.assertIn("W_PACK_TO_CONFIRM", feasibility.UNDERSTATED)

    def test_feasibility_cost_gate_blocks_on_to_confirm(self):
        def change(rows):
            for r in rows:
                if r["tax"] == "duty" and r["regime"] == "standard":
                    r["status"] = "to_confirm"
        with temp_dir() as tmp:
            ok = self.build([PACKS], tmp)
            self.assertEqual(ok["gates"]["cost_complete"]["status"], "pass")
            roots = [pack_copy(Path(tmp) / "x", rates=change).parent]
            res = self.build(roots, tmp)
            gate = res["gates"]["cost_complete"]
            self.assertEqual(gate["status"], "unknown")
            self.assertNotEqual(res["verdict"], "go")
            self.assertTrue(any(w["code"] == "W_PACK_TO_CONFIRM" for w in res["landed_warnings"]))


def feasibility_margin():
    from decimal import Decimal
    return Decimal("18")


def zz_copy(tmp, texts=None, pack=None):
    """A temp copy of the zz fixture with its own texts.json kept; ``texts`` and ``pack`` edit texts.json / pack.json."""
    folder = Path(tmp) / "packs" / "zz"
    shutil.copytree(str(PACKS / "zz"), str(folder))
    for name, edit in (("texts.json", texts), ("pack.json", pack)):
        if edit is not None:
            edit_json(folder / name, edit)
    return folder


class OriginKeysTest(unittest.TestCase):
    def test_zz_fixture_valid(self):
        self.assertEqual(packs.validate_pack(PACKS / "zz", TODAY), [])
        p = packs.load_pack("zz", roots=[PACKS])
        self.assertEqual((p.roles, p.currency, p.fx_source, p.number_format, p.cisg, p.cisg_to_confirm),
                         (["origin", "destination"], "USD", "file", "space_comma", True, False))
        self.assertEqual(p.destination["customs_value_basis"], "cif")
        self.assertEqual(p.texts["national_lists"]["lists"][0]["name"]["en"], "ZZ asset list")
        self.assertEqual(p.texts["invoice_notes"]["notes"][0]["code"], "Z1")
        rule = packs.proceeds_rule(p)
        self.assertEqual((rule.days, rule.counted_from, rule.to_confirm), (120, "export_date", False))
        vat = packs.vat_refund_rule(p)
        self.assertEqual([k for k, _ in vat.checklist], ["zz_request", "zz_declaration"])
        self.assertEqual((vat.ceiling_percent, vat.period, vat.to_confirm), (Decimal("20"), "12 months after the export", False))
        self.assertTrue(vat.conversion_text["en"])
        (scheme,) = packs.schemes(p)
        self.assertEqual((scheme.key, scheme.kind, scheme.warn_days), ("zz_ip", "inward_processing", 90))
        control = packs.export_control(p)
        self.assertEqual(control.authority["en"], "ZZ Export Control Office")
        self.assertEqual(len(control.links), 1)

    def test_scheme_warn_days(self):
        with temp_dir() as tmp:
            folder = zz_copy(tmp)
            self.assertEqual(packs.schemes(packs.load_pack("zz", roots=[folder.parent]))[0].warn_days, 90)
        with temp_dir() as tmp:
            folder = zz_copy(tmp, texts=lambda d: d["incentives"]["schemes"][0].pop("warn_days"))
            self.assertIsNone(packs.schemes(packs.load_pack("zz", roots=[folder.parent]))[0].warn_days)
        with temp_dir() as tmp:
            folder = zz_copy(tmp, texts=lambda d: d["incentives"]["schemes"][0].update(warn_days=90))
            (code, message), = problems(folder)
            self.assertEqual(code, "E_PACK_INVALID")
            self.assertIn("texts.json", message)
            self.assertIn("warn_days", message)

    def test_builder_slips(self):
        """Review Focus 5: each usual slip is E_PACK_INVALID naming the file, the key and what is allowed."""
        def edit(change):
            return lambda d: change(d)
        slips = [
            ("value", "value", "\"180\"", lambda d: d["export_proceeds_deadline"].update(value=180)),
            ("checked_on", "checked_on", "YYYY-MM-DD",
             lambda d: d["export_proceeds_deadline"].update(checked_on="13.12.2026")),
            ("status", "status", "to_confirm", lambda d: d["vat_refund"].update(status="tbc")),
            ("counted_from", "counted_from", "export_date",
             lambda d: d["export_proceeds_deadline"].update(counted_from="shipment")),
            ("misspelt key", "invoice_note", "notes",
             lambda d: d["invoice_notes"].update(invoice_note=d["invoice_notes"].pop("notes"))),
            ("unknown key in vat_refund", "ceiling", "ceiling_percent",
             lambda d: d["vat_refund"].update(ceiling="20")),
        ]
        for label, key, allowed, change in slips:
            with self.subTest(label), temp_dir() as tmp:
                found = problems(zz_copy(tmp, texts=edit(change)))
                self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"], found)
                message = found[0][1]
                for word in ("texts.json", key, allowed):
                    self.assertIn(word, message)

    def test_unknown_key_refused_inside_to_confirm_entry(self):
        with temp_dir() as tmp:
            folder = zz_copy(tmp, texts=lambda d: d.update(
                vat_refund={"status": "to_confirm", "source": None, "checked_on": None, "periods": "x"}))
            found = problems(folder)
            self.assertEqual([c for c, _ in found], ["E_PACK_INVALID"])
            for word in ("texts.json", "vat_refund", "periods", "checklist"):
                self.assertIn(word, found[0][1])
        with temp_dir() as tmp:  # the body of a to_confirm entry is otherwise not checked
            folder = zz_copy(tmp, texts=lambda d: d.update(vat_refund={"status": "to_confirm", "period": 5}))
            self.assertEqual(problems(folder), [])
            pack = packs.load_pack("zz", roots=[folder.parent])
            self.assertIsNone(packs.vat_refund_rule(pack))  # a bodiless entry is missing, never a default

    def test_bodiless_to_confirm_rules_are_missing(self):
        stub = {"status": "to_confirm", "source": None, "checked_on": None}
        with temp_dir() as tmp:
            folder = zz_copy(tmp, texts=lambda d: d.update(
                export_proceeds_deadline=dict(stub), incentives=dict(stub), export_control=dict(stub)))
            self.assertEqual(problems(folder), [])
            pack = packs.load_pack("zz", roots=[folder.parent])
            self.assertIsNone(packs.proceeds_rule(pack))
            self.assertEqual(packs.schemes(pack), [])
            self.assertIsNone(packs.export_control(pack))

    def test_to_confirm_with_body_is_flagged(self):
        with temp_dir() as tmp:
            folder = zz_copy(tmp, texts=lambda d: d["export_control"].update(status="to_confirm"))
            pack = packs.load_pack("zz", roots=[folder.parent])
            self.assertTrue(packs.export_control(pack).to_confirm)

    def test_cisg(self):
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d["cisg"].update(value="yes"))
            (code, message), = problems(folder)
            self.assertEqual(code, "E_PACK_INVALID")
            self.assertIn("cisg", message)
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d.update(cisg={"status": "to_confirm"}))
            pack = packs.load_pack("zz", roots=[folder.parent])
            self.assertEqual((pack.cisg, pack.cisg_to_confirm), (None, True))
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d["cisg"].update(value=False))
            pack = packs.load_pack("zz", roots=[folder.parent])
            self.assertEqual((pack.cisg, pack.cisg_to_confirm), (False, False))
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d.pop("cisg"))
            self.assertIsNone(packs.load_pack("zz", roots=[folder.parent]).cisg)
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d["cisg"].update(sorce="x"))
            (code, message), = problems(folder)
            self.assertIn("sorce", message)

    def test_tr_migrated(self):
        tr = packs.load_pack("tr")
        text = tr.texts["export_proceeds_deadline"]
        self.assertNotIn("unit", text)
        rule = packs.proceeds_rule(tr)
        self.assertEqual((rule.days, rule.counted_from, rule.to_confirm), (180, "export_date", False))
        self.assertTrue(tr.cisg is True and not tr.cisg_to_confirm)
        vat = packs.vat_refund_rule(tr)
        self.assertEqual(len(vat.checklist), 6)
        self.assertIsNone(vat.ceiling_percent)
        (scheme,) = packs.schemes(tr)
        self.assertEqual((scheme.kind, scheme.warn_days), ("inward_processing", None))
        control = packs.export_control(tr)
        self.assertTrue(control.to_confirm and control.links)
        for key in ("export_proceeds_deadline", "vat_refund", "incentives", "export_control"):
            with self.subTest(key):
                entry = tr.texts[key]
                self.assertTrue(packs.is_to_confirm(entry) or (entry["source"] and entry["checked_on"]))
        uz = packs.load_pack("uz")
        self.assertTrue(uz.cisg is True and not uz.cisg_to_confirm)


class PackNewStatusTest(unittest.TestCase):
    """Task 17c: ``pack new`` writes a skeleton that checks clean; ``pack status`` lists what is left to confirm."""

    def new(self, tmp, *args):
        return run_cli("pack", "new", *args, "--data", tmp, "--today", "2026-12-17")

    def test_pack_new_origin_checks_clean(self):
        with temp_dir() as tmp:
            made = self.new(tmp, "ke", "--roles", "origin")
            self.assertEqual((made.code, made.json["issues"]), (0, []))
            checked = run_cli("pack", "check", "ke", "--data", tmp)
            self.assertEqual((checked.code, checked.json["issues"]), (0, []))

    def test_pack_new_defaults(self):
        with temp_dir() as tmp:
            self.new(tmp, "ke", "--roles", "origin")
            raw = json.loads((Path(tmp) / "packs" / "ke" / "pack.json").read_text(encoding="utf-8"))
            self.assertEqual((raw["name"], raw["currency"], raw["currency_status"], raw["languages"]),
                             ("KE", None, "to_confirm", ["en"]))
            pack = packs.load_pack("ke", Path(tmp))
            self.assertTrue(pack.currency is None and pack.currency_to_confirm)

    def test_pack_new_options(self):
        with temp_dir() as tmp:
            self.new(tmp, "ke", "--roles", "origin", "--name", "Kenya", "--currency", "KES", "--lang", "en,sw")
            raw = json.loads((Path(tmp) / "packs" / "ke" / "pack.json").read_text(encoding="utf-8"))
            self.assertEqual((raw["name"], raw["currency"], raw["languages"], "currency_status" in raw),
                             ("Kenya", "KES", ["en", "sw"], False))
            self.assertEqual(run_cli("pack", "check", "ke", "--data", tmp).json["issues"], [])

    def test_pack_new_destination_checks_clean(self):
        with temp_dir() as tmp:
            made = self.new(tmp, "ky", "--roles", "origin,destination")
            self.assertEqual((made.code, made.json["issues"]), (0, []))
            self.assertEqual(run_cli("pack", "check", "ky", "--data", tmp).json["issues"], [])
            raw = json.loads((Path(tmp) / "packs" / "ky" / "pack.json").read_text(encoding="utf-8"))
            self.assertIsNone(raw["destination"]["customs_value_basis"])

    def test_pack_new_refuses_existing(self):
        with temp_dir() as tmp:
            made = self.new(tmp, "tr", "--roles", "origin")  # the plugin's own pack is in the roots
            self.assertNotEqual(made.code, 0)
            self.assertIn("E_PACK_EXISTS", json.dumps(made.json))
            self.assertFalse((Path(tmp) / "packs" / "tr").exists())
            self.new(tmp, "ke", "--roles", "origin")
            again = self.new(tmp, "KE", "--roles", "origin")
            self.assertIn("E_PACK_EXISTS", json.dumps(again.json))

    def test_pack_new_refuses_bad_input(self):
        with temp_dir() as tmp:
            for args in (("k", "--roles", "origin"), ("ke", "--roles", "mars"), ("ke", "--roles", "origin",
                         "--currency", "kes")):
                with self.subTest(args):
                    self.assertIn("E_INPUT_INVALID", json.dumps(self.new(tmp, *args).json))

    def test_null_currency_needs_its_mark(self):
        with temp_dir() as tmp:
            folder = zz_copy(tmp, pack=lambda d: d.update(currency=None))
            (code, message), = problems(folder)
            self.assertIn("currency", message)
            folder = zz_copy(tmp / "b", pack=lambda d: d.update(currency=None, currency_status="to_confirm"))
            self.assertEqual(problems(folder), [])

    def test_pack_status_counts(self):
        with temp_dir() as tmp:
            self.new(tmp, "ke", "--roles", "origin")
            folder = Path(tmp) / "packs" / "ke"
            report = packs.status_report(folder, date(2026, 12, 17))
            want = (["pack.json currency", "pack.json cisg", "pack.json origin_documents 1", "pack.json files texts.json"]
                    + ["texts.json " + k for k in packs.ORIGIN_TEXT_KEYS])
            self.assertEqual(sorted(report["to_confirm"]), sorted(want))
            self.assertEqual(report["stale"], [])
            self.assertEqual(report["counts"], {"entries": 8, "to_confirm": 8, "stale": 0, "confirmed": 0})
            edit_json(folder / "texts.json", lambda d: d["vat_refund"].update(checked_on="2025-11-17"))
            edit_json(folder / "texts.json", lambda d: d["incentives"].update(checked_on="2025-12-17"))
            report = packs.status_report(folder, date(2026, 12, 17))
            self.assertEqual(report["stale"], ["texts.json vat_refund"])
            cli = run_cli("pack", "status", "ke", "--data", tmp, "--today", "2026-12-17")
            self.assertEqual((cli.code, cli.json["stale"]), (0, ["texts.json vat_refund"]))

    def test_pack_status_counts_confirmed_and_rates(self):
        report = packs.status_report(PACKS / "zz", TODAY)
        self.assertEqual(report["to_confirm"], [])
        self.assertGreater(report["counts"]["confirmed"], 0)
        with temp_dir() as tmp:
            folder = pack_copy(tmp, rates=lambda rows: rows[0].update(status="to_confirm"))
            report = packs.status_report(folder, TODAY)
            self.assertEqual(len(report["to_confirm"]), 1)
            self.assertTrue(report["to_confirm"][0].startswith("rates.csv"))

    def test_pack_status_lists_nested_to_confirm(self):
        """A national list marked ``to_confirm`` inside a sourced entry shows up too (review finding)."""
        with temp_dir() as tmp:
            folder = zz_copy(tmp)
            lists = json.loads((folder / "texts.json").read_text(encoding="utf-8"))["national_lists"]["lists"]
            self.assertTrue(lists, "the zz fixture needs a national list")
            key = lists[0]["key"]
            self.assertEqual([w for w in packs.status_report(folder, TODAY)["to_confirm"] if "national_lists" in w], [])
            edit_json(folder / "texts.json", lambda d: d["national_lists"]["lists"][0].update(to_confirm=True))
            report = packs.status_report(folder, TODAY)
            self.assertIn("texts.json national_lists %s" % key, report["to_confirm"])
            self.assertEqual(report["counts"]["to_confirm"], len(report["to_confirm"]))


if __name__ == "__main__":
    unittest.main()
