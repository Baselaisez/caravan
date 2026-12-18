"""CMR, bill-of-lading and certificate-of-origin data sheets (Plan 4, Task 13). Golden figures: the demo legal invoice and
packing list (210 packages, 3688 kg gross, 3480 kg net, origin TR on every line). A fictional sea shipment lives in
tests/fixtures/sea."""
import contextlib
import copy
import dataclasses
import io
import json
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, demo_profile, temp_dir
from tests.test_freight_compare import SID, _world
from tests.test_sourcing_compare import DEMO

from caravan import cli, docmodel, labels, packs, shipment, sheets, transport

SEA = ROOT / "tests" / "fixtures" / "sea"
ISSUE = date(2026, 12, 14)
SEA_SID = "SEA-1"


def _invoice():
    return docmodel.load_doc_input(DEMO / "legal-invoice.json")


def _packing():
    return docmodel.load_doc_input(DEMO / "packing-list.json")


def _proforma():
    return docmodel.load_doc_input(DEMO / "proforma.json")


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _code(testcase, call, error=transport.TransportError):
    with testcase.assertRaises(error) as cm:
        call()
    return cm.exception.code


def _cmr(d, s=None, invoice="legal", packing=None, **kw):
    s = s or shipment.load(d, SID)
    invoice = _invoice() if invoice == "legal" else invoice
    kw.setdefault("marks", "DEMO-1 / 1-210")
    return transport.cmr_sheet(s, demo_profile(), invoice, packing or _packing(), ["en"], ISSUE, "Bursa", "2026-12-28",
                               **kw)


def _sea(d):
    return shipment.create(d, SEA_SID, {"path": str(SEA / "proforma.json")}, "doc", {})


def _bl(d, s=None, invoice="legal", **kw):
    s = s or shipment.load(d, SEA_SID)
    invoice = docmodel.load_doc_input(SEA / "legal-invoice.json") if invoice == "legal" else invoice
    args = dict(consignee_type="named", port_loading="Port Ambar", port_discharge="Porto Verdeluz", vessel=None,
                containers=[("ABCU1234567", "SEAL001")], originals=3, notify=None)
    args.update(kw)
    return transport.bl_sheet(s, demo_profile(), invoice, docmodel.load_doc_input(SEA / "packing-list.json"), ["en"],
                              ISSUE, **args)


def _award(d, sid=SID):
    return shipment.load_award(d, sid)


def _origin(d, s=None, invoice="legal", packing=None, award="read", origin_pack=None, **kw):
    s = s or shipment.load(d, SID)
    invoice = _invoice() if invoice == "legal" else invoice
    award = _award(d) if award == "read" else award
    return transport.origin_sheet(s, demo_profile(), invoice, packing or _packing(), award, origin_pack, ["en"], ISSUE,
                                  **kw)


def _award_with_origin(award, line, origin):
    award = copy.deepcopy(award)
    award["lines"][str(line)]["origin"] = origin
    return award


class Cmr(unittest.TestCase):
    def test_golden_cmr_from_demo(self):
        with temp_dir() as d:
            _world(d)
            sheet = _cmr(d)
            cells = sheets.expected(sheet)
            self.assertIsNone(sheet.number)
            self.assertEqual(sheet.banner, "data_for_carrier_not_a_cmr")
            self.assertEqual((cells["f:package_count"], cells["f:gross_kg"]), ("210", "3688"))
            self.assertEqual(cells["f:hs_codes"], "630221, 630251, 630260")
            self.assertIn("Xayoliy Savdo MChJ", cells["f:consignee_name"])
            self.assertTrue(cells["f:sender_name"].startswith("Kurmaca Ev Tekstili"))
            self.assertEqual(cells["f:carrier_name"], labels.label("tp_carrier_fills", "en"))
            self.assertEqual(cells["f:taking_over_place"], "Bursa")
            self.assertEqual(cells["f:taking_over_date"], "28.12.2026")
            self.assertEqual(cells["f:carriage_charges_payer"], labels.label("tp_charges_sender", "en"))  # CIP
            self.assertEqual(cells["f:convention_statement"], labels.label("tp_convention_text", "en"))
            self.assertIn("GIB2026000000123", cells["f:documents_attached"])
            self.assertNotIn("f:preliminary", cells)
            self.assertEqual(cells["t:goods:0:hs_code"], "630221")

    def test_no_price_in_the_sheet(self):
        with temp_dir() as d:
            _world(d)
            html = sheets.render_html(_cmr(d), demo_profile())
            for price in ("11.90", "8.70", "9.05", "27840", "2784000", "14,280", "1050.00", "27,990"):
                self.assertNotIn(price, html)

    def test_package_difference_blocks(self):
        with temp_dir() as d:
            _world(d)
            packing = _packing()
            packing.lines[0].boxes = 119  # 209 in all
            self.assertEqual(_code(self, lambda: _cmr(d, packing=packing)), "E_TRANSPORT_MISMATCH")
            found = transport.cross_check(shipment.load(d, SID), _invoice(), packing)
            self.assertTrue(any(i.code == "E_TRANSPORT_MISMATCH" and i.severity == "error" for i in found))

    def test_gross_hs_and_consignee_differences_block_but_text_warns(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.load(d, SID)
            for edit in (lambda p: setattr(p.lines[1], "gross_kg", p.lines[1].gross_kg + 1),
                         lambda p: setattr(p.lines[1], "net_kg", p.lines[1].net_kg + 1),
                         lambda p: setattr(p.lines[2], "hs_code", "630261"),
                         lambda p: setattr(p, "buyer", dataclasses.replace(p.buyer, name="Other Buyer LLC"))):
                packing = _packing()
                edit(packing)
                self.assertEqual(_code(self, lambda: _cmr(d, packing=packing)), "E_TRANSPORT_MISMATCH")
            packing = _packing()
            packing.lines[0].description = "Bed linen, cotton"  # only the words differ
            found = transport.cross_check(s, _invoice(), packing)
            self.assertEqual([i.code for i in found if i.severity == "error"], [])
            self.assertIn("W_TRANSPORT_TEXT", [i.code for i in found])
            self.assertIsNotNone(_cmr(d, packing=packing))

    def test_preliminary_without_invoice(self):
        with temp_dir() as d:
            _world(d)
            for invoice in (None, _proforma()):
                cells = sheets.expected(_cmr(d, invoice=invoice))
                self.assertIn(labels.label("tp_preliminary_text", "en"), cells["f:preliminary"])
            self.assertIn("demo-proforma", sheets.expected(_cmr(d, invoice=_proforma()))["f:documents_attached"])

    def test_cmr_on_a_sea_shipment_refused(self):
        with temp_dir() as d:
            _sea(d)
            s = shipment.load(d, SEA_SID)
            packing = docmodel.load_doc_input(SEA / "packing-list.json")
            code = _code(self, lambda: transport.cmr_sheet(s, demo_profile(), None, packing, ["en"], ISSUE, "Bursa",
                                                           "2026-12-28"))
            self.assertEqual(code, "E_MODE_NOT_COVERED")

    def test_bad_dates_and_texts_are_coded(self):
        with temp_dir() as d:
            _world(d)
            for bad in ("2026-13-01", "28.12.2026", "2026-12-28T10:00", 5):
                self.assertEqual(_code(self, lambda: transport.cmr_sheet(
                    shipment.load(d, SID), demo_profile(), _invoice(), _packing(), ["en"], ISSUE, "Bursa", bad)),
                                 "E_TRANSPORT_INVALID", repr(bad))
            for bad in ("Bu\ud800rsa", "Bur\x07sa", "   ", 5):
                self.assertEqual(_code(self, lambda: transport.cmr_sheet(
                    shipment.load(d, SID), demo_profile(), _invoice(), _packing(), ["en"], ISSUE, bad, "2026-12-28")),
                                 "E_TRANSPORT_INVALID", repr(bad))
            self.assertEqual(_code(self, lambda: _cmr(d, instructions="x\x00y")), "E_TRANSPORT_INVALID")

    def test_missing_marks_and_kind_print_to_confirm_never_blank(self):
        with temp_dir() as d:
            _world(d)
            sheet = _cmr(d, marks=None)
            cells = sheets.expected(sheet)
            tbc = labels.label("frq_to_confirm", "en")
            self.assertEqual(cells["f:marks_numbers"], tbc)
            self.assertEqual(cells["f:package_kind"], tbc)
            self.assertIn("marks_numbers", transport.to_confirm(sheet))

    def test_package_kind_shows_when_known(self):
        with temp_dir() as d:
            _world(d)
            packing = _packing()
            for ln in packing.lines:
                ln.package_kind = "cartons"
            cells = sheets.expected(_cmr(d, packing=packing))
            self.assertEqual(cells["f:package_kind"], "cartons")
            self.assertEqual(cells["t:goods:1:kind"], "cartons")


class Bl(unittest.TestCase):
    def test_bl_from_sea_fixture(self):
        with temp_dir() as d:
            _sea(d)
            sheet = _bl(d)
            cells = sheets.expected(sheet)
            self.assertEqual(sheet.banner, "shipping_instructions_not_a_bl")
            self.assertIsNone(sheet.number)
            self.assertEqual((cells["f:package_count"], cells["f:gross_kg"]), ("60", "1680"))
            self.assertEqual(cells["f:port_of_loading"], "Port Ambar")
            self.assertEqual(cells["f:port_of_discharge"], "Porto Verdeluz")
            self.assertIn("Marea Import Lda", cells["f:consignee_name"])
            self.assertEqual(cells["f:container_numbers"], "ABCU1234567")
            self.assertEqual(cells["f:seal_numbers"], "SEAL001")
            self.assertEqual(cells["f:originals_count"], "3")
            self.assertEqual(cells["f:package_kind"], "cartons")  # from the document lines
            self.assertEqual(cells["f:freight_terms"], labels.label("bk_prepaid", "en"))  # CIF: seller pays carriage
            self.assertEqual(cells["f:bill_type"], labels.label("bl_type_bl", "en"))
            self.assertIn("GIB2026000000456", cells["f:hs_codes"] + cells["f:documents_attached"])
            self.assertTrue(any("carrier" in n for n in sheet.notes))  # the [TO CONFIRM] note stays visible

    def test_bl_on_road_refused(self):
        with temp_dir() as d:
            _world(d)
            code = _code(self, lambda: transport.bl_sheet(
                shipment.load(d, SID), demo_profile(), _invoice(), _packing(), ["en"], ISSUE, "named", "A", "B", None,
                [], 3, None))
            self.assertEqual(code, "E_MODE_NOT_COVERED")

    def test_freight_terms_optional_to_confirm_not_a_block(self):
        with temp_dir() as d:
            _sea(d)
            tbc = labels.label("frq_to_confirm", "en")
            s = dataclasses.replace(shipment.load(d, SEA_SID), rule="ZZZ")  # not a rule: cannot be derived
            self.assertEqual(sheets.expected(_bl(d, s))["f:freight_terms"], tbc)
            s = dataclasses.replace(shipment.load(d, SEA_SID), rule="FOB")
            self.assertEqual(sheets.expected(_bl(d, s))["f:freight_terms"], labels.label("bk_collect", "en"))
            self.assertEqual(sheets.expected(_bl(d, s, freight_terms="prepaid"))["f:freight_terms"],
                             labels.label("bk_prepaid", "en"))
            self.assertEqual(_code(self, lambda: _bl(d, freight_terms="free")), "E_TRANSPORT_INVALID")

    def test_originals_optional(self):
        with temp_dir() as d:
            _sea(d)
            self.assertEqual(sheets.expected(_bl(d, originals=None))["f:originals_count"],
                             labels.label("frq_to_confirm", "en"))
            for bad in (0, -1, True, "3", 2.5):
                self.assertEqual(_code(self, lambda: _bl(d, originals=bad)), "E_TRANSPORT_INVALID", repr(bad))

    def test_consignee_types_and_notify(self):
        with temp_dir() as d:
            _sea(d)
            self.assertEqual(_code(self, lambda: _bl(d, consignee_type="to_order")), "E_TRANSPORT_INCOMPLETE")
            notify = transport.party_from_dict({"name": "Notify Co", "address_lines": ["Quay 1"], "country": "PT"})
            cells = sheets.expected(_bl(d, consignee_type="to_order", notify=notify))
            self.assertEqual(cells["f:consignee_mode"], labels.label("bl_mode_to_order", "en"))
            self.assertIsNone(cells["f:consignee_name"])
            self.assertIn("Notify Co", cells["f:notify_name"])
            self.assertEqual(_code(self, lambda: _bl(d, consignee_type="bearer")), "E_TRANSPORT_INVALID")
            self.assertEqual(_code(self, lambda: _bl(d, consignee_type="to_order", notify=notify,
                                                     bill_type="sea_waybill")), "E_TRANSPORT_INVALID")

    def test_container_shape_and_text(self):
        with temp_dir() as d:
            _sea(d)
            for bad in ([("ABC123", "S1")], [("ABCU1234567", "S1"), ("ABCU1234567", "S2")], [("ABCU1234567", "S\x07")],
                        ["ABCU1234567"]):
                self.assertEqual(_code(self, lambda: _bl(d, containers=bad)), "E_TRANSPORT_INVALID", repr(bad))
            self.assertIsNone(sheets.expected(_bl(d, containers=[]))["f:container_numbers"])

    def test_volume_warns_never_blocks(self):
        with temp_dir() as d:
            _sea(d)
            s = shipment.load(d, SEA_SID)
            found = transport.cross_check(s, docmodel.load_doc_input(SEA / "legal-invoice.json"),
                                          docmodel.load_doc_input(SEA / "packing-list.json"))
            volume = [i for i in found if i.code == "W_TRANSPORT_VOLUME"]
            self.assertEqual([i.severity for i in volume], ["warning"])  # the fixture has no volume yet
            self.assertEqual([i for i in found if i.severity == "error"], [])
            self.assertEqual(sheets.expected(_bl(d, s))["f:volume_cbm"], labels.label("frq_to_confirm", "en"))


class Origin(unittest.TestCase):
    def test_origin_unknown_blocks(self):
        with temp_dir() as d:
            _world(d)
            self.assertEqual(_code(self, lambda: _origin(d, award=_award_with_origin(_award(d), 2, None))),
                             "E_ORIGIN_UNKNOWN")
            self.assertEqual(_code(self, lambda: _origin(d, award=None)), "E_ORIGIN_UNKNOWN")

    def test_origin_mismatch_blocks(self):
        with temp_dir() as d:
            _world(d)
            self.assertEqual(_code(self, lambda: _origin(d, award=_award_with_origin(_award(d), 3, "DE"))),
                             "E_ORIGIN_MISMATCH")
            invoice = _invoice()
            invoice.lines[0].origin = "CN"
            self.assertEqual(_code(self, lambda: _origin(d, invoice=invoice)), "E_ORIGIN_MISMATCH")

    def test_origin_generic_without_pack(self):
        with temp_dir() as d:
            _world(d)
            sheet = _origin(d)
            cells = sheets.expected(sheet)
            self.assertEqual(sheet.banner, "data_for_chamber_not_a_certificate")
            self.assertIsNone(sheet.number)
            self.assertEqual(cells["f:certificate"], labels.label("og_generic", "en"))
            self.assertEqual([t.key for t in sheet.tables if t.key == "proofs"], [])
            self.assertEqual((cells["f:packages"], cells["f:gross_kg"]), ("210", "3688"))
            self.assertEqual(cells["f:invoice_no"], "GIB2026000000123")
            self.assertEqual(cells["f:invoice_date"], "10.12.2026")
            self.assertEqual([cells["t:lines:%d:origin" % i] for i in range(3)], ["TR", "TR", "TR"])
            html = sheets.render_html(sheet, demo_profile())
            for needle in ("EUR.1", "A.TR", "Menşe", "14,280", "27840"):
                self.assertNotIn(needle, html)

    def test_origin_uses_the_pack_entry_and_offers_no_proof_for_tr_to_uz(self):
        with temp_dir() as d:
            _world(d)
            tr, uz = packs.load_pack("TR"), packs.load_pack("UZ")
            sheet = _origin(d, origin_pack=tr, destination_pack=uz)
            cells = sheets.expected(sheet)
            self.assertIn("Menşe Şahadetnamesi", cells["t:documents:0:name"] or "")
            self.assertIn("MEDOS", cells["t:documents:0:issuer"])
            self.assertIn("[TO CONFIRM]", cells["t:documents:0:how_to_apply"])
            self.assertIn("ticaret.gov.tr", cells["t:documents:0:source"])
            self.assertEqual([t.key for t in sheet.tables if t.key == "proofs"], [])
            html = sheets.render_html(sheet, demo_profile())
            for proof in ("EUR.1", "A.TR", "Form A"):
                self.assertNotIn(proof, html)
            self.assertTrue(any("no preferential proof" in n.lower() and "[TO CONFIRM]" in n for n in sheet.notes))
            # without a destination pack nothing is offered either
            self.assertEqual([t.key for t in _origin(d, origin_pack=tr).tables if t.key == "proofs"], [])

    def test_proofs_only_where_both_packs_name_the_agreement(self):
        with temp_dir() as d:
            _world(d)
            tr = packs.load_pack("TR")
            dest = _dest_pack(d, ["eu-tr"])  # case does not matter
            sheet = _origin(d, origin_pack=tr, destination_pack=dest)
            proofs = [t for t in sheet.tables if t.key == "proofs"]
            self.assertEqual(len(proofs), 1)
            self.assertEqual([r["agreement"].split(":")[0] for r in proofs[0].rows], ["EU-TR"])
            html = sheets.render_html(sheet, demo_profile())
            self.assertIn("EUR.1", html)
            self.assertNotIn("Form A", html)  # GSP is not named by the destination
            other = _dest_pack(d, ["XX-YY"], folder="rr")
            self.assertEqual([t.key for t in _origin(d, origin_pack=tr, destination_pack=other).tables
                              if t.key == "proofs"], [])

    def test_agreement_name_and_its_open_point_reach_the_proofs_table(self):
        with temp_dir() as d:
            _world(d)
            sheet = _origin(d, origin_pack=packs.load_pack("TR"), destination_pack=_dest_pack(d, ["EU-TR"]))
            cell = sheets.expected(sheet)["t:proofs:0:agreement"]
            self.assertTrue(cell.startswith("EU-TR: "), cell)
            self.assertIn("[TO CONFIRM: which instruments apply]", cell)

    def test_open_point_forms_and_scanned_names(self):
        tr, dest = packs.load_pack("TR"), None
        self.assertTrue(transport._OPEN_POINT.search("x [TO CONFIRM: why] y"))
        self.assertTrue(transport._OPEN_POINT.search("x [TO CONFIRM] y"))
        self.assertIsNone(transport._OPEN_POINT.search("to confirm [TO CONFIRMED]"))
        entry = dataclasses.replace(tr.origin_documents[0], issuer={"en": "a"}, how_to_apply={"en": "b"},
                                    name={"en": "Certificate [TO CONFIRM: name]"}, proofs=[])
        self.assertEqual([i.code for i in transport.origin_warnings(dataclasses.replace(tr, origin_documents=[entry]),
                                                                    None, date(2026, 12, 14))], ["W_ORIGIN_TO_CONFIRM"])
        with temp_dir() as d:
            both = _dest_pack(d, ["EU-TR"])  # the agreement name alone carries the open point
            plain = dataclasses.replace(tr.origin_documents[0], issuer={"en": "a"}, how_to_apply={"en": "b"},
                                        name={"en": "c"}, proofs=[dataclasses.replace(tr.origin_documents[0].proofs[0],
                                                                                       text={"en": "EUR.1"})])
            found = transport.origin_warnings(dataclasses.replace(tr, origin_documents=[plain]), both, date(2026, 12, 14))
            self.assertEqual([i.code for i in found], ["W_ORIGIN_TO_CONFIRM"])

    def test_pack_without_origin_role_is_not_used_for_a_certificate(self):
        with temp_dir() as d:
            _world(d)
            cells = sheets.expected(_origin(d, origin_pack=packs.load_pack("UZ")))
            self.assertEqual(cells["f:certificate"], labels.label("og_generic", "en"))

    def test_warnings_for_stale_entries_and_open_points(self):
        tr = packs.load_pack("TR")
        self.assertEqual(packs.origin_document_issues(tr, date(2026, 12, 14)), [])
        found = packs.origin_document_issues(tr, date(2027, 12, 14))
        self.assertEqual([i.code for i in found], ["W_RATE_STALE"])
        self.assertEqual([i.code for i in transport.origin_warnings(tr, None, date(2026, 12, 14))],
                         ["W_ORIGIN_TO_CONFIRM"])
        self.assertEqual(transport.origin_warnings(None, None, date(2026, 12, 14)), [])

    def test_no_country_or_chamber_in_the_engine(self):
        text = (ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "transport.py").read_text(encoding="utf-8")
        for needle in ('"TR"', "'TR'", "Menşe", "TOBB", "MEDOS", "EUR.1", "A.TR", "Türkiye", "Turkish"):
            self.assertNotIn(needle, text)


def _dest_pack(d, agreement_ids, folder="qq"):
    """A fictional destination pack naming the given agreements."""
    root = d / "packs-root"
    pack_dir = root / folder
    pack_dir.mkdir(parents=True, exist_ok=True)
    (pack_dir / "pack.json").write_text(json.dumps({
        "country": folder.upper(), "name": "Fictional", "roles": ["destination"], "version": "1", "currency": "USD",
        "fx_source": "ecb", "languages": ["en"],
        "destination": {"customs_value_basis": "cif", "vat_base": ["customs_value"], "min_per_kg_weight": None},
        "agreements": [{"id": a, "name": {"en": "A fictional agreement"}, "source": "https://example.invalid/a",
                        "checked_on": "2026-12-13"} for a in agreement_ids],
        "files": {}}), encoding="utf-8")
    return packs.load_pack(folder.upper(), roots=[root])


class PackOriginDocuments(unittest.TestCase):
    def _pack(self, d, **changes):
        raw = json.loads((packs.PLUGIN_PACKS / "tr" / "pack.json").read_text(encoding="utf-8"))
        raw.update(changes)
        folder = d / "tr"
        folder.mkdir(exist_ok=True)
        (folder / "pack.json").write_text(json.dumps(raw), encoding="utf-8")
        (folder / "texts.json").write_text((packs.PLUGIN_PACKS / "tr" / "texts.json").read_text(encoding="utf-8"),
                                           encoding="utf-8")
        for name in raw["files"]:
            if name not in ("texts.json",):
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(packs.PLUGIN_PACKS / "tr" / name, target)
        return folder

    def _entry(self, **changes):
        entry = copy.deepcopy(json.loads((packs.PLUGIN_PACKS / "tr" / "pack.json").read_text(
            encoding="utf-8"))["origin_documents"][0])
        entry.update(changes)
        return entry

    def test_the_real_packs_are_valid_and_carry_the_entry(self):
        self.assertEqual(packs.validate_pack(packs.PLUGIN_PACKS / "tr"), [])
        self.assertEqual(packs.validate_pack(packs.PLUGIN_PACKS / "uz"), [])
        tr = packs.load_pack("TR")
        self.assertEqual(len(tr.origin_documents), 1)
        self.assertIn("en", tr.origin_documents[0].name)
        self.assertEqual({a.id for a in tr.agreements}, {"EU-TR", "GSP"})
        self.assertEqual(packs.load_pack("UZ").origin_documents, [])

    def test_pack_origin_documents_validated(self):
        with temp_dir() as d:
            entry = self._entry()
            del entry["source"]
            self._pack(d, origin_documents=[entry])
            found = packs.validate_pack(d / "tr", date(2026, 12, 14))
            self.assertTrue(any("origin_documents[0]" in i.message and "source" in i.message for i in found), found)
            self.assertEqual({i.code for i in found}, {"E_PACK_INVALID"})

    def test_each_field_and_text_shape_is_checked(self):
        bad_entries = [self._entry(name="General certificate"),  # a flat string, not a text map
                       self._entry(issuer={}), self._entry(how_to_apply={"en": " "}),
                       self._entry(name={"en": 5}), self._entry(checked_on="2026-13-40"),
                       self._entry(checked_on="2099-01-01"), self._entry(source=""),
                       self._entry(preferential_proofs=[{"agreement": "NOPE", "text": {"en": "x"}}]),
                       self._entry(preferential_proofs=[{"agreement": "EU-TR", "text": "EUR.1"}]),
                       self._entry(preferential_proofs="EUR.1")]
        for entry in bad_entries:
            with temp_dir() as d:
                self._pack(d, origin_documents=[entry])
                self.assertTrue(packs.validate_pack(d / "tr", date(2026, 12, 14)), entry)
        with temp_dir() as d:
            self._pack(d, origin_documents={"name": "x"})
            self.assertTrue(packs.validate_pack(d / "tr", date(2026, 12, 14)))

    def test_origin_documents_need_the_origin_role_and_agreements_are_unique(self):
        with temp_dir() as d:
            self._pack(d, roles=["destination"],
                       destination={"customs_value_basis": "cif", "vat_base": [], "min_per_kg_weight": None})
            self.assertTrue(any("origin pack" in i.message for i in packs.validate_pack(d / "tr", date(2026, 12, 14))))
        with temp_dir() as d:
            agreement = {"id": "EU-TR", "name": {"en": "x"}, "source": "https://example.invalid", "checked_on": "2026-12-13"}
            self._pack(d, agreements=[agreement, dict(agreement, id="eu-tr")], origin_documents=[])
            self.assertTrue(packs.validate_pack(d / "tr", date(2026, 12, 14)))

    def test_a_stale_entry_loads_and_warns(self):
        with temp_dir() as d:
            self._pack(d, origin_documents=[self._entry(checked_on="2025-11-01")])
            pack = packs.load_pack("TR", roots=[d])
            found = packs.origin_document_issues(pack, date(2026, 12, 14))  # 13 months back
            self.assertEqual([i.code for i in found], ["W_RATE_STALE"])


class ShipmentPackageKind(unittest.TestCase):
    def test_older_file_without_the_key_loads(self):
        with temp_dir() as d:
            _world(d)
            path = shipment.folder(d, SID) / shipment.FILE_NAME
            data = json.loads(path.read_text(encoding="utf-8"))
            for ln in data["lines"]:
                ln.pop("package_kind", None)
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertTrue(all(ln.package_kind is None for ln in shipment.load(d, SID).lines))

    def test_set_and_clear_and_validation(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.update(d, SID, lambda x: shipment.set_package_kind(x, 2, "pallets"))
            self.assertEqual([ln.package_kind for ln in shipment.load(d, SID).lines], [None, "pallets", None])
            self.assertEqual(s.lines[1].package_kind, "pallets")
            s = shipment.update(d, SID, lambda x: shipment.set_package_kind(x, 2, None))
            self.assertIsNone(shipment.load(d, SID).lines[1].package_kind)
            for bad in ("", "  ", "bag\x07", "ba\ud800g", "x" * 61, 5):
                with self.assertRaises(shipment.ShipmentError, msg=repr(bad)) as cm:
                    shipment.set_package_kind(s, 1, bad)
                self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")
            with self.assertRaises(shipment.ShipmentError):
                shipment.set_package_kind(s, 9, "bags")

    def test_corrupt_stored_kind_is_a_coded_error(self):
        with temp_dir() as d:
            _world(d)
            path = shipment.folder(d, SID) / shipment.FILE_NAME
            data = json.loads(path.read_text(encoding="utf-8"))
            data["lines"][0]["package_kind"] = "bag\u0007"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(shipment.ShipmentError) as cm:
                shipment.load(d, SID)
            self.assertEqual(cm.exception.code, "E_SHIPMENT_INVALID")

    def test_the_kind_comes_from_the_document_lines(self):
        with temp_dir() as d:
            s = _sea(d)
            self.assertEqual([ln.package_kind for ln in s.lines], ["cartons", "cartons"])
            self.assertEqual([ln.package_kind for ln in shipment.load(d, SEA_SID).lines], ["cartons", "cartons"])

    def test_cli_sets_the_kind(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["shipment", "kind", "--data", str(d), "--id", SID, "--line", "1", "--kind", "pallets"])
            self.assertEqual(code, 0, out)
            self.assertEqual(shipment.load(d, SID).lines[0].package_kind, "pallets")
            code, out = _cli(["shipment", "kind", "--data", str(d), "--id", SID, "--line", "1", "--kind", "a\x07"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_INVALID"))

    def test_booking_cargo_table_shows_the_kind_or_to_confirm(self):
        from tests.test_booking_status import _booked_world, _sheet
        with temp_dir() as d:
            _booked_world(d)
            tbc = labels.label("frq_to_confirm", "en")
            self.assertEqual(sheets.expected(_sheet(d))["t:cargo:0:kind"], tbc)
            s = shipment.update(d, SID, lambda x: shipment.set_package_kind(x, 1, "cartons"))
            cells = sheets.expected(_sheet(d, s))
            self.assertEqual((cells["t:cargo:0:kind"], cells["t:cargo:1:kind"]), ("cartons", tbc))


class Cli(unittest.TestCase):
    def _argv(self, d, kind, *extra, sid=SID):
        return ["shipment", kind, "--data", str(d), "--id", sid, "--date", "2026-12-14"] + list(extra)

    def _docs(self, d):
        shutil.copy(DEMO / "company.json", d / "company.json")

    def test_cmr_writes_the_sheet(self):
        with temp_dir() as d:
            _world(d)
            self._docs(d)
            code, out = _cli(self._argv(d, "cmr", "--packing", str(DEMO / "packing-list.json"), "--invoice",
                                        str(DEMO / "legal-invoice.json"), "--place-taken-over", "Bursa",
                                        "--taken-over-on", "2026-12-28", "--marks", "DEMO-1 / 1-210"))
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(out["html"]).is_file() and Path(out["xlsx"]).is_file())
            self.assertEqual(Path(out["html"]).parent, shipment.folder(d, SID) / "sheets")
            self.assertFalse((d / "documents").exists())
            self.assertEqual(Path(out["html"]).name, "cmr.html")

    def test_a_difference_writes_nothing(self):
        with temp_dir() as d:
            _world(d)
            self._docs(d)
            bad = json.loads((DEMO / "packing-list.json").read_text(encoding="utf-8"))
            bad["lines"][0]["boxes"] = 119
            f = d / "packing-bad.json"
            f.write_text(json.dumps(bad), encoding="utf-8")
            code, out = _cli(self._argv(d, "cmr", "--packing", str(f), "--invoice", str(DEMO / "legal-invoice.json"),
                                        "--place-taken-over", "Bursa", "--taken-over-on", "2026-12-28"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_TRANSPORT_MISMATCH"), out)
            self.assertFalse((shipment.folder(d, SID) / "sheets" / "cmr.html").exists())

    def test_without_an_invoice_it_is_preliminary_and_warns(self):
        with temp_dir() as d:
            _world(d)
            self._docs(d)
            code, out = _cli(self._argv(d, "cmr", "--packing", str(DEMO / "packing-list.json"), "--place-taken-over",
                                        "Bursa", "--taken-over-on", "2026-12-28"))
            self.assertEqual(code, 0, out)
            self.assertIn("W_TRANSPORT_PRELIMINARY", [w["code"] for w in out["warnings"]])
            self.assertIn("W_TRANSPORT_INCOMPLETE", [w["code"] for w in out["warnings"]])  # marks and kind to confirm

    def test_bl_and_origin_commands(self):
        with temp_dir() as d:
            _sea(d)
            self._docs(d)
            code, out = _cli(self._argv(d, "bl", "--packing", str(SEA / "packing-list.json"), "--invoice",
                                        str(SEA / "legal-invoice.json"), "--consignee", "named", "--port-loading",
                                        "Port Ambar", "--port-discharge", "Porto Verdeluz", "--container",
                                        "ABCU1234567:SEAL001", "--originals", "3", sid=SEA_SID))
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(out["html"]).name == "bl.html")
            code, out = _cli(self._argv(d, "origin", "--packing", str(SEA / "packing-list.json"), "--invoice",
                                        str(SEA / "legal-invoice.json"), sid=SEA_SID))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_ORIGIN_UNKNOWN"), out)  # no supplier award

    def test_origin_in_a_folder_with_turkish_letters_and_a_space(self):
        with temp_dir() as base:
            d = base / "Çalışma Klasörü"
            d.mkdir()
            _world(d)
            self._docs(d)
            code, out = _cli(self._argv(d, "origin", "--packing", str(DEMO / "packing-list.json"), "--invoice",
                                        str(DEMO / "legal-invoice.json")))
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(out["html"]).is_file())
            self.assertEqual(Path(out["html"]).name, "origin.html")
            # TR to UZ at the standard rate: the pack's general certificate, no preferential proof
            html = Path(out["html"]).read_text(encoding="utf-8")
            self.assertIn("MEDOS", html)
            self.assertNotIn("EUR.1", html)

    def test_a_shipment_that_is_not_there_makes_no_folder(self):
        with temp_dir() as d:
            self._docs(d)
            code, out = _cli(self._argv(d, "origin", "--packing", str(DEMO / "packing-list.json"), sid="NOPE"))
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"), out)
            self.assertFalse((d / "shipments" / "NOPE").exists())


if __name__ == "__main__":
    unittest.main()
