"""Correspondence drafts, Plan 4B Task 22: the fact block, ``draft check`` and the leak forms.

The world is the demo deal (DEMO-1, legal invoice GIB2026000000123 of 27,840.00 USD, terms 30/70, advance of 8,352.00
paid 2026-12-08, documents date 2026-12-17), so the balance owed is 19,488.00 USD (golden case G5). Supplier A answered
571.20 TRY a piece and forwarder X answered its freight; neither may reach a buyer-facing draft."""
import contextlib
import inspect
import io
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from tests.helpers import ROOT, temp_dir
from tests.test_golden_sourcing_chain import has_price

from caravan import cli, contacts, drafts, freight, receivables, shipment, sourcing, statuslog

DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
PAYMENTS = ROOT / "tests" / "fixtures" / "global" / "payments"
SID = "DEMO-1"
NUMBER = "GIB2026000000123"
BUYER = "Xayoliy Savdo MChJ"
SUPPLIER = "Örnek Dokuma Ltd."
FORWARDER = "Hayali Nakliyat Ltd."
AS_OF = date(2027, 1, 20)
MARK = "DRAFT — NOT SENT"


def _supplier_reply():
    pack = sourcing.Packing(None, None, None, None)
    line = sourcing.ReplyLine(
        line_no=1, unit_price=Decimal("571.20"), currency="TRY", price_unit="pcs", units_per_price_unit=Decimal(1),
        vat_included=True, vat_rate=Decimal(20), rule="EXW", price_place="supplier_works", moq=None, lead_days=None,
        payment=sourcing.Payment(None, None, None), valid_until=None, origin=None, packing=pack, note=None)
    return sourcing.Reply(id="RFQ-1_1", request="RFQ-1", supplier_id="sup-a", received="2026-12-01", source="email",
                          lines=[line])


def _forwarder_reply():
    items = {"export_clearance": Decimal("150.00"), "main_carriage": Decimal("1050.00"), "insurance": None,
             "unloading_at_destination": Decimal("60.00"), "import_clearance": Decimal("200.00")}
    return freight.FreightReply(id="FRQ-1_1", request="FRQ-1", forwarder_id="fwd-x", received="2026-12-02", source="email",
                                currency="USD", items=items, others=[], transit_days=12, valid_until=None,
                                free_days=3, conditions=None)


def _world(d, linked=True):
    """DEMO-1 with the proforma and the legal invoice linked, terms 30/70, the advance paid, the documents date set, a
    supplier reply (571.20 TRY) and a forwarder reply on file."""
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    if linked:
        shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
    parts = receivables.parse_terms(json.loads((PAYMENTS / "terms-30-70.json").read_text(encoding="utf-8")))
    receivables.save_terms(d, SID, None, parts)
    receivables.record_payment(d, SID, "2026-12-08", Decimal("8352.00"), "USD", NUMBER, 1)
    receivables.set_documents_date(d, SID, date(2026, 12, 17))
    for name in ("sup-a", "fwd-x"):
        contacts.add(d, contacts.from_dict(json.loads((DEMO / "sourcing" / "contacts" / (name + ".json"))
                                                      .read_text(encoding="utf-8"))))
    base = Path(d) / "shipments" / SID
    (base / "replies").mkdir()
    (base / "freplies").mkdir()
    (base / "replies" / "RFQ-1_1.json").write_text(json.dumps(sourcing.reply_to_dict(_supplier_reply())), encoding="utf-8")
    (base / "freplies" / "FRQ-1_1.json").write_text(json.dumps(freight.reply_to_dict(_forwarder_reply())),
                                                    encoding="utf-8")
    return shipment.load(d, SID)


def _facts(d, kind="payment_reminder", lang="ru", extra=None):
    return drafts.facts(d, shipment.load(d, SID), kind, lang, AS_OF, extra)


def _shown(block, key):
    return next(f["shown"] for f in block["facts"] if f["key"] == key)


def _issues(d, text, block, audience="buyer"):
    return drafts.check(text, block, drafts.secrets(d, shipment.load(d, SID), audience))


def _codes(issues):
    return [i.code for i in issues]


def _draft(body):
    return MARK + "\n" + body


class Formats(unittest.TestCase):
    def test_fixed_formats(self):
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "en", None), "19,488.00 USD")
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "tr", None), "19.488,00 USD")
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "ru", None).replace(" ", " "), "19 488,00 USD")
        self.assertEqual(drafts.fmt_date(date(2026, 12, 17), "en"), "17 Dec 2026")
        self.assertEqual(drafts.fmt_date(date(2026, 12, 17), "tr"), "17.12.2026")
        self.assertEqual(drafts.fmt_date(date(2026, 12, 17), "ru"), "17.12.2026")

    def test_unknown_language_plain(self):
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "sw", None), "19488.00 USD")
        self.assertEqual(drafts.fmt_date(date(2026, 12, 17), "sw"), "2026-12-17")

    def test_origin_pack_language_uses_the_pack_number_format(self):
        pack = SimpleNamespace(number_format="space_comma", languages=["xx"])
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "xx", pack).replace(" ", " "), "19 488,00 USD")
        self.assertEqual(drafts.fmt_amount(1948800, "USD", "sw", pack), "19488.00 USD")  # not the pack's language
        self.assertEqual(drafts.fmt_date(date(2026, 12, 17), "xx"), "2026-12-17")

    def test_zero_decimal_currency(self):
        self.assertEqual(drafts.fmt_amount(1500000, "JPY", "en", None), "1,500,000 JPY")


class LeakForms(unittest.TestCase):
    def test_leak_forms_match_part_a(self):
        forms = drafts.leak_forms(57120, "TRY")
        for form in ("571,20", "571.20", "57120"):
            self.assertIn(form, forms)
        grouped = drafts.leak_forms(105000, "USD")
        for form in ("1,050.00", "1.050,00", "1 050,00", "1050.00", "1050,00", "105000"):
            self.assertIn(form, grouped)

    def test_the_check_agrees_with_part_a_matcher(self):
        corpus = ["571.20", "571,20", "571.2", "571.200", "57120", "TRY 571.20 each", "571.205", "157120", "1571.20",
                  "5712", "571 20", "price 571.20.", "x571.20y", "571.20.5", "118.00", "800"]
        for text in corpus:
            with self.subTest(text=text):
                got = [i for i in drafts.check(_draft(text), {"facts": []}, drafts.Secrets([], [(57120, "TRY")]))
                       if i.code == "E_DRAFT_LEAK"]
                self.assertEqual(bool(got), has_price(text, "571.20"), text)

    def test_extra_default_not_shared(self):
        self.assertIsNone(inspect.signature(drafts.facts).parameters["extra"].default)
        with temp_dir() as d:
            _world(d)
            first = _facts(d, extra={"deadline": "next Monday"})
            second = _facts(d)
            self.assertIn("extra:deadline", [f["key"] for f in first["facts"]])
            self.assertNotIn("extra:deadline", [f["key"] for f in second["facts"]])
            second["facts"].append({"key": "planted"})
            self.assertNotIn("planted", [f["key"] for f in _facts(d)["facts"]])


class Facts(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(drafts.KINDS, ("offer_cover", "proforma_cover", "payment_reminder", "shipment_advice",
                                        "document_dispatch", "supplier_follow_up", "lc_amendment"))

    def test_payment_reminder_block(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d)
            self.assertEqual((block["kind"], block["lang"], block["audience"]), ("payment_reminder", "ru", "buyer"))
            key = "open:%s:2" % NUMBER
            self.assertEqual(_shown(block, key).replace(" ", " "), "19 488,00 USD")
            self.assertEqual(_shown(block, "due_date:%s:2" % NUMBER), "17.12.2026")
            self.assertEqual(_shown(block, "days_late:%s:2" % NUMBER), "34")
            self.assertEqual(_shown(block, "invoice_number:%s" % NUMBER), NUMBER)
            path = Path(d) / "shipments" / SID / "drafts" / "payment_reminder-2027-01-20-ru.facts.json"
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["facts"], block["facts"])

    def test_buyer_blocks_carry_no_secrets(self):
        with temp_dir() as d:
            _world(d)
            secrets = drafts.secrets(d, shipment.load(d, SID), "buyer")
            self.assertIn(SUPPLIER, secrets.names)
            self.assertIn(FORWARDER, secrets.names)
            self.assertIn((57120, "TRY"), secrets.amounts)
            for kind in ("offer_cover", "proforma_cover", "payment_reminder", "shipment_advice", "document_dispatch"):
                for lang in ("en", "tr", "ru", "sw"):
                    with self.subTest(kind=kind, lang=lang):
                        block = _facts(d, kind, lang)
                        self.assertEqual(block["audience"], "buyer")
                        text = json.dumps(block, ensure_ascii=False)
                        self.assertNotIn(SUPPLIER, text)
                        self.assertNotIn(FORWARDER, text)
                        self.assertEqual([i for i in _issues(d, _draft(text), {"facts": []}) if i.code == "E_DRAFT_LEAK"], [])

    def test_the_freight_the_proforma_states_is_not_a_secret(self):
        with temp_dir() as d:
            _world(d)
            amounts = drafts.secrets(d, shipment.load(d, SID), "buyer").amounts
            self.assertNotIn((105000, "USD"), amounts)  # the proforma's own freight line
            self.assertIn((6000, "USD"), amounts)  # the forwarder's unloading charge is not on it

    def test_supplier_block_has_no_buyer_and_no_sale_price(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, "supplier_follow_up", "en")
            self.assertEqual(block["audience"], "supplier")
            text = json.dumps(block, ensure_ascii=False)
            self.assertNotIn("Xayoliy", text)
            for price in ("11.90", "11,90", "26,670", "14,280"):
                self.assertNotIn(price, text)

    def test_forwarder_audience(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, "supplier_follow_up", "en", {"audience": "forwarder"})
            self.assertEqual(block["audience"], "forwarder")
            self.assertNotIn("extra:audience", [f["key"] for f in block["facts"]])

    def test_bad_input_refused(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.load(d, SID)
            for kind, lang in (("nonsense", "en"), ("payment_reminder", "English"),
                               ("payment_reminder", "e"), ("payment_reminder", "EN")):
                with self.subTest(kind=kind, lang=lang):
                    with self.assertRaises(drafts.DraftError) as cm:
                        drafts.facts(d, s, kind, lang, AS_OF)
                    self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")

    def test_an_offer_needs_a_linked_proforma(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            s = shipment.load(d, SID)
            s.linked_docs = []
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.facts(d, s, "proforma_cover", "en", AS_OF)
            self.assertEqual(cm.exception.code, "E_DRAFT_NO_SOURCE")

    def test_extra_must_not_carry_a_secret(self):
        with temp_dir() as d:
            _world(d)
            with self.assertRaises(drafts.DraftError) as cm:
                _facts(d, extra={"note": "the supplier asks 571,20 TRY"})
            self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")


class Check(unittest.TestCase):
    def test_g5_ru_reminder_passes(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d)
            body = ("Уважаемые коллеги, просим оплатить 19 488,00 USD по инвойсу %s; срок оплаты был 17.12.2026, "
                    "просрочка 34 дня." % NUMBER)
            self.assertEqual(_issues(d, _draft(body), block), [])
            nbsp = body.replace("19 488,00 USD", "19 488,00 USD")
            self.assertEqual(_issues(d, _draft(nbsp), block), [])

    def test_g5_wrong_figure(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d)
            found = _issues(d, _draft("Просим оплатить 19 848,00 USD по инвойсу %s." % NUMBER), block)
            self.assertEqual(_codes(found), ["E_DRAFT_FIGURE"])
            self.assertIn("19 848,00 USD", found[0].message)

    def test_g5_supplier_price_leak(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d)
            for token in ("571,20", "571.20", "57120", "571,20 TRY"):
                with self.subTest(token=token):
                    found = _issues(d, _draft("Поставщик просит %s за штуку." % token), block)
                    self.assertEqual(_codes(found), ["E_DRAFT_LEAK"])  # the leak wins; the figure is not reported too

    def test_supplier_name_leak(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, "payment_reminder", "en")
            for text in ("We buy from Örnek Dokuma Ltd. in Bursa.", "ÖRNEK DOKUMA ships it.",
                         "Forwarded by hayali nakliyat."):
                with self.subTest(text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block)), ["E_DRAFT_LEAK"])

    def test_unknown_language_plain_check(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="sw")
            self.assertEqual(_shown(block, "open:%s:2" % NUMBER), "19488.00 USD")
            self.assertEqual(_issues(d, _draft("Pay 19488.00 USD by 2026-12-17."), block), [])
            self.assertEqual(_codes(_issues(d, _draft("Pay 19 488,00 USD."), block)), ["E_DRAFT_FIGURE"])

    def test_mark_required(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d)
            for text in ("Привет.", "\nDRAFT — NOT SENT\nПривет.", "Привет.\n" + MARK, "DRAFT - NOT SENT\nПривет.",
                         "draft — not sent\nПривет.", ""):
                with self.subTest(text=text):
                    self.assertIn("E_DRAFT_MARK", _codes(_issues(d, text, block)))
            self.assertEqual(_issues(d, MARK + "\nПривет.", block), [])
            self.assertEqual(_issues(d, "﻿" + MARK + "\r\nПривет.", block), [])

    def test_other_forms_refused(self):
        with temp_dir() as d:
            _world(d)
            en, ru = _facts(d, lang="en"), _facts(d, lang="ru")
            self.assertEqual(_shown(en, "open:%s:2" % NUMBER), "19,488.00 USD")
            self.assertEqual(_issues(d, _draft("Please pay 19,488.00 USD, due 17 Dec 2026."), en), [])
            cases = [(en, "Please pay $19,488 today.", "$19,488"), (en, "Please pay 19.488,00 USD.", "19.488,00 USD"),
                     (ru, "Оплатите USD 19488 сегодня.", "USD 19488"), (ru, "Срок оплаты был 17 Dec 2026.", "17 Dec 2026"),
                     (en, "Please pay €19,488.", "€19,488")]
            for block, text, token in cases:
                with self.subTest(token=token):
                    found = _issues(d, _draft(text), block)
                    self.assertEqual(_codes(found), ["E_DRAFT_FIGURE"])
                    self.assertIn(token, found[0].message)
            symbol = _issues(d, _draft("Please pay $19,488 today."), en)[0]
            self.assertIn("write the code (USD)", symbol.message)

    def test_a_bare_number_or_date_that_is_no_fact_is_refused(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en")
            for text in ("We shipped 99 boxes.", "Due 18.12.2026.", "Due 2026-12-17.", "Ref A4 sheet."):
                with self.subTest(text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block)), ["E_DRAFT_FIGURE"])
            self.assertEqual(_codes(_issues(d, _draft("Please pay in EUR."), block)), ["E_DRAFT_FIGURE"])
            self.assertEqual(_issues(d, _draft("Please pay in USD."), block), [])

    def test_document_number_masked(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en")
            self.assertEqual(_issues(d, _draft("Re: invoice %s." % NUMBER), block), [])
            bare = dict(block, facts=[f for f in block["facts"] if f["kind"] != "text"])
            found = _issues(d, _draft("Re: invoice %s." % NUMBER), bare)
            self.assertEqual(_codes(found), ["E_DRAFT_FIGURE"])
            self.assertIn("2026000000123", found[0].message)

    def test_supplier_draft_leaks_buyer_name(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, "supplier_follow_up", "en")
            self.assertEqual(_issues(d, _draft("Please confirm the order."), block, "supplier"), [])
            for text in ("This is for Xayoliy Savdo MChJ.", "Our customer Xayoliy Savdo needs it.",
                         "We sell it at 11.90 USD a piece.", "The line total is 14,280.00 USD."):
                with self.subTest(text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block, "supplier")), ["E_DRAFT_LEAK"])
            self.assertEqual(_codes(_issues(d, _draft("This is for Xayoliy Savdo MChJ."), block, "forwarder")),
                             ["E_DRAFT_LEAK"])

    def test_every_issue_names_its_line(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en")
            found = _issues(d, _draft("Hello.\nPlease pay 99 USD."), block)
            self.assertEqual([(i.code, i.line) for i in found], [("E_DRAFT_FIGURE", 3)])


class Cli(unittest.TestCase):
    def _run(self, d, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["--data", str(d)] + list(argv))
        return code, json.loads(buf.getvalue())

    def test_facts_then_check(self):
        with temp_dir() as d:
            _world(d)
            code, out = self._run(d, "draft", "facts", "--shipment", SID, "--kind", "payment_reminder", "--lang", "ru",
                                  "--as-of", "2027-01-20", "--extra", "contact=Ivan")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["file"], str(Path(d) / "shipments" / SID / "drafts" / "payment_reminder-2027-01-20-ru.facts.json"))
            self.assertIn("extra:contact", [f["key"] for f in out["facts"]])
            draft = Path(d) / "shipments" / SID / "drafts" / "payment_reminder-2027-01-20-ru.md"
            draft.write_text(_draft("Просим оплатить 19 488,00 USD до 17.12.2026, Ivan."), encoding="utf-8")
            code, out = self._run(d, "draft", "check", "--shipment", SID, "--file", "drafts/payment_reminder-2027-01-20-ru.md")
            self.assertEqual((code, out["ok"], out["issues"]), (0, True, []), out)
            draft.write_text(_draft("Просим оплатить 19 848,00 USD; поставщик просит 571,20."), encoding="utf-8")
            code, out = self._run(d, "draft", "check", "--shipment", SID, "--file", "drafts/payment_reminder-2027-01-20-ru.md")
            self.assertEqual(code, 2)
            self.assertFalse(out["ok"])
            self.assertEqual(sorted(i["code"] for i in out["issues"]), ["E_DRAFT_FIGURE", "E_DRAFT_LEAK"])

    def test_check_needs_the_fact_block(self):
        with temp_dir() as d:
            _world(d)
            draft = Path(d) / "shipments" / SID / "drafts"
            draft.mkdir()
            (draft / "payment_reminder-2027-01-20-ru.md").write_text(_draft("x"), encoding="utf-8")
            code, out = self._run(d, "draft", "check", "--shipment", SID, "--file", "drafts/payment_reminder-2027-01-20-ru.md")
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_DRAFT_FACTS")

    def test_a_bad_kind_is_blocked(self):
        with temp_dir() as d:
            _world(d)
            code, out = self._run(d, "draft", "facts", "--shipment", SID, "--kind", "lc_amendment", "--lang", "en",
                                  "--as-of", "2027-01-20")
            self.assertEqual(code, 2)


class FixRound1(unittest.TestCase):
    def _facts_file(self, d):
        return Path(d) / "shipments" / SID / "drafts" / "payment_reminder-2027-01-20-ru.facts.json"

    def _cli(self, d, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["--data", str(d)] + list(argv))
        return code, json.loads(buf.getvalue())

    def test_extra_figures_follow_the_form_rules(self):
        with temp_dir() as d:
            _world(d)
            for note in ("balance 19 848,00 USD", "balance 19,488.00 USD in 2027", "pay by 2027-01-31"):
                with self.subTest(note=note):
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"note": note})
                    self.assertEqual(cm.exception.code, "E_DRAFT_FIGURE")
            with self.assertRaises(drafts.DraftError) as cm:  # the forwarder's reply total: 150 + 1050 + 60 + 200
                _facts(d, lang="en", extra={"note": "freight cost us 1,460.00 USD"})
            self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")
            ok = _facts(d, lang="en", extra={"note": "balance 19,488.00 USD"})  # an exact shown form
            self.assertIn("extra:note", [f["key"] for f in ok["facts"]])

    def test_own_text_is_reported_unchecked(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en", extra={"own_note": "we agreed 19 848,00 USD by phone"})
            found = _issues(d, _draft("As said: we agreed 19 848,00 USD by phone."), block)
            self.assertEqual(_codes(found), ["W_DRAFT_UNCHECKED"])
            self.assertEqual(_issues(d, _draft("Nothing special."), block), [])

    def test_status_log_reference_with_a_figure_gives_no_fact(self):
        with temp_dir() as d:
            _world(d)
            statuslog.add(d, SID, "booked", "2026-12-16", ref="19 848,00 USD")
            statuslog.add(d, SID, "picked_up", "2026-12-17", ref="CMR-0042")
            block = _facts(d, "shipment_advice", "en")
            shown = [f["shown"] for f in block["facts"]]
            self.assertIn("CMR-0042", shown)
            self.assertNotIn("19 848,00 USD", shown)
            self.assertIn("W_REFERENCE_SKIPPED", [w["code"] for w in block["warnings"]])

    def test_more_secrets(self):
        with temp_dir() as d:
            _world(d)
            base = Path(d) / "shipments" / SID
            (base / "freight-award.json").write_text(json.dumps({
                "forwarder": "fwd-x", "reply": "FRQ-1_1", "seller_total_minor": 123457,
                "costs": {"export_clearance": "150.00", "main_carriage": "1050.00", "insurance": None,
                          "unloading_at_destination": "60.00", "import_clearance": "200.00"}}), encoding="utf-8")
            (base / "landed-input.json").write_text(json.dumps({
                "currency": "USD", "costs": {}, "lines": [{"exw_unit_price": "11.8333333333", "exw_line_total": "14200.00"}]}),
                encoding="utf-8")
            secret = drafts.secrets(d, shipment.load(d, SID), "buyer")
            self.assertIn((146000, "USD"), secret.amounts)  # the forwarder reply's total
            self.assertIn((68544000, "TRY"), secret.amounts)  # the supplier reply's total: 1200 x 571.20
            self.assertIn((123457, "USD"), secret.amounts)  # seller_total_minor
            self.assertIn("11.8333333333", secret.decimals)
            block = _facts(d, lang="en")
            for text in ("unit cost 11.8333333333", "unit cost 11,8333333333", "total 1,234.57 USD", "total 685,440.00 TRY"):
                with self.subTest(text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block)), ["E_DRAFT_LEAK"])

    def test_malformed_landed_input_is_refused(self):
        with temp_dir() as d:
            _world(d)
            (Path(d) / "shipments" / SID / "landed-input.json").write_text("{not json", encoding="utf-8")
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.secrets(d, shipment.load(d, SID), "buyer")
            self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")

    def test_a_tampered_fact_block_never_widens_the_check(self):
        with temp_dir() as d:
            _world(d)
            code, out = self._cli(d, "draft", "facts", "--shipment", SID, "--kind", "payment_reminder", "--lang", "ru",
                                  "--as-of", "2027-01-20")
            self.assertEqual(code, 0, out)
            path = self._facts_file(d)
            draft = path.parent / "payment_reminder-2027-01-20-ru.md"
            draft.write_text(_draft("Поставщик просит 571,20 за штуку."), encoding="utf-8")
            args = ("draft", "check", "--shipment", SID, "--file", "drafts/payment_reminder-2027-01-20-ru.md")
            self.assertEqual(self._cli(d, *args)[1]["issues"][0]["code"], "E_DRAFT_LEAK")
            original = json.loads(path.read_text(encoding="utf-8"))
            for change in ({"audience": "supplier"}, {"shipment": "OTHER-1"}, {"facts": original["facts"][:-1]},
                           {"facts": original["facts"] + [{"key": "x", "kind": "amount", "value": "1 TRY", "shown": "571,20 TRY"}]}):
                with self.subTest(change=list(change)):
                    path.write_text(json.dumps(dict(original, **change), ensure_ascii=False), encoding="utf-8")
                    code, out = self._cli(d, *args)
                    self.assertEqual((code, out["errors"][0]["code"]), (2, "E_DRAFT_FACTS"))
            path.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(self._cli(d, *args)[0], 2)  # the real block again: the leak is back
            receivables.record_payment(d, SID, "2027-01-10", Decimal("100.00"), "USD", NUMBER, 2)  # the data moved on
            code, out = self._cli(d, *args)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_DRAFT_FACTS"))

    def test_a_block_for_another_kind_is_refused(self):
        with temp_dir() as d:
            _world(d)
            self._cli(d, "draft", "facts", "--shipment", SID, "--kind", "payment_reminder", "--lang", "ru",
                      "--as-of", "2027-01-20")
            folder = Path(d) / "shipments" / SID / "drafts"
            (folder / "shipment_advice-2027-01-20-ru.md").write_text(_draft("x"), encoding="utf-8")
            (folder / "shipment_advice-2027-01-20-ru.facts.json").write_text(
                (folder / "payment_reminder-2027-01-20-ru.facts.json").read_text(encoding="utf-8"), encoding="utf-8")
            code, out = self._cli(d, "draft", "check", "--shipment", SID, "--file", "drafts/shipment_advice-2027-01-20-ru.md")
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_DRAFT_FACTS"))

    def test_an_unreadable_sale_document_blocks_the_check(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.load(d, SID)
            bad = Path(d) / "broken.json"
            bad.write_text("{", encoding="utf-8")
            s.linked_docs = s.linked_docs + [str(bad)]
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.secrets(d, s, "buyer")
            self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")


class FixRound2(unittest.TestCase):
    WHOLE = ("freight cost us 1460 USD", "clearance 150 USD", "USD 150 for clearance", "1,460 USD freight", "1 460 USD",
             "1.460 USD", "unloading 60 USD", "supplier 685 440 TRY", "1460 USD", "USD1460")

    def test_whole_amounts_next_to_their_code_are_leaks_everywhere(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en")
            for text in self.WHOLE:
                with self.subTest(place="body", text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block)), ["E_DRAFT_LEAK"])
                with self.subTest(place="own extra", text=text):
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"own_x": text})
                    self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")
                with self.subTest(place="plain extra", text=text):
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"x": text})
                    self.assertIn(cm.exception.code, ("E_DRAFT_LEAK", "E_DRAFT_FIGURE"))

    def test_a_whole_amount_that_is_not_a_secret_is_untouched(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, lang="en")
            self.assertEqual(_issues(d, _draft("Please pay 19,488.00 USD in USD."), block), [])

    def test_references_with_amounts_give_no_fact(self):
        with temp_dir() as d:
            _world(d)
            for ref in ("cost-1460", "BAL-19848.00", "x-150", "p57120", "ABC-12,50"):
                statuslog.add(d, SID, "booked", "2026-12-16", ref=ref)
            statuslog.add(d, SID, "picked_up", "2026-12-17", ref="CMR-0042")
            block = _facts(d, "shipment_advice", "en")
            shown = [f["shown"] for f in block["facts"]]
            self.assertEqual([x for x in shown if x in ("cost-1460", "BAL-19848.00", "x-150", "p57120", "ABC-12,50")], [])
            self.assertIn("CMR-0042", shown)
            self.assertEqual([w["code"] for w in block["warnings"]].count("W_REFERENCE_SKIPPED"), 5)

    def _landed(self, d, data):
        (Path(d) / "shipments" / SID / "landed-input.json").write_text(json.dumps(data), encoding="utf-8")

    def test_landed_costs_never_drop_silently(self):
        line = {"exw_unit_price": "11.90", "exw_line_total": "14280.00"}
        with temp_dir() as d:
            _world(d)
            s = shipment.load(d, SID)
            for bad in ({"currency": "USD", "lines": [line]}, {"currency": "USD", "lines": [line], "costs": ["x"]},
                        {"currency": "USD", "lines": [line], "costs": {"main_carriage": "abc"}},
                        {"currency": "USD", "lines": [line], "costs": {"main_carriage": 1050.5}}):
                with self.subTest(bad=bad):
                    self._landed(d, bad)
                    with self.assertRaises(drafts.DraftError) as cm:
                        drafts.secrets(d, s, "buyer")
                    self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")
            self._landed(d, {"currency": "USD", "lines": [line], "costs": {"main_carriage": "1050.00", "insurance": None}})
            secret = drafts.secrets(d, s, "buyer")
            self.assertEqual([w.code for w in secret.warnings], ["W_MARGIN_NOT_KNOWN"])
            block = _facts(d, lang="en")
            self.assertIn("W_MARGIN_NOT_KNOWN", [w["code"] for w in block["warnings"]])
            self.assertIn("W_MARGIN_NOT_KNOWN", _codes(_issues(d, _draft("Hello."), block)))

    def test_skill_uses_the_right_forms(self):
        text = (ROOT / "plugins" / "caravan" / "skills" / "correspondence" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("own_deadline", text)
        self.assertIn("W_DRAFT_UNCHECKED", text)
        self.assertNotIn("a deadline, a contact name", text)


class LcAmendment(unittest.TestCase):
    """Task 23b, C8: the ``lc_amendment`` kind takes its facts from lc/terms.json and lc/last-check.json."""

    def _lc_world(self, d, checked=True):
        _world(d)
        from caravan import lc as lc_mod
        record = json.loads((ROOT / "tests" / "fixtures" / "global" / "lc" / "lc-demo.json").read_text(encoding="utf-8"))
        lc_mod.save_record(d, SID, lc_mod.read_record(record))
        if checked:
            F = lc_mod.Finding
            found = [F("latest_shipment", "discrepancy", "CMR", "latest_shipment", "2026-12-20", "2026-12-22",
                       "the credit's own latest shipment date (tag 44C)", "shipment_date"),
                     F("insurance_amount", "not_run", "insurance", "insurance_percent", None, None, "UCP 600 Art. 28",
                       "insurance_amount")]
            lc_mod.save_last(d, SID, found, "2027-01-14")

    def test_lc_amendment_facts(self):
        with temp_dir() as d:
            self._lc_world(d)
            block = _facts(d, "lc_amendment", "en")
        self.assertEqual(block["kind"], "lc_amendment")
        self.assertEqual(block["audience"], "buyer")
        self.assertEqual(_shown(block, "lc_amount"), "27,840.00 USD")
        self.assertEqual(_shown(block, "lc_expiry_date"), "15 Jan 2027")
        self.assertEqual(_shown(block, "lc_latest_shipment"), "20 Dec 2026")
        self.assertEqual(_shown(block, "lc_presentation_days"), "21")
        self.assertEqual(_shown(block, "lc_insurance_percent"), "110")
        self.assertEqual(_shown(block, "lc_discrepancies"), "1")
        self.assertEqual(_shown(block, "lc_discrepancy:1:cite"), "the credit's own latest shipment date (tag 44C)")
        self.assertEqual(_shown(block, "lc_check_as_of"), "14 Jan 2027")

    def test_lc_amendment_without_a_record_says_so(self):
        with temp_dir() as d:
            _world(d)
            with self.assertRaises(drafts.DraftError) as cm:
                _facts(d, "lc_amendment", "en")
        self.assertEqual(cm.exception.code, "E_DRAFT_NO_SOURCE")

    def test_lc_amendment_without_a_check_still_gives_the_terms(self):
        with temp_dir() as d:
            self._lc_world(d, checked=False)
            block = _facts(d, "lc_amendment", "en")
        self.assertEqual(_shown(block, "lc_amount"), "27,840.00 USD")
        self.assertNotIn("lc_discrepancies", [f["key"] for f in block["facts"]])
        self.assertIn("W_LC_NOT_CHECKED", [w["code"] for w in block["warnings"]])

    def test_lc_amendment_is_bound_to_the_leak_check_and_the_reader(self):
        with temp_dir() as d:
            self._lc_world(d)
            block = _facts(d, "lc_amendment", "en")
            ok = MARK + "\nPlease ask the bank to move the latest shipment date from 20 Dec 2026 to 31 Dec 2026."
            bad_figure = MARK + "\nThe credit is for 27,480.00 USD."
            leak = MARK + "\nOur cost was 571.20 TRY a piece."
            self.assertEqual([i.code for i in _issues(d, ok, block)], ["E_DRAFT_FIGURE"])  # 31 Dec 2026 is not a fact
            self.assertIn("E_DRAFT_FIGURE", [i.code for i in _issues(d, bad_figure, block)])
            self.assertIn("E_DRAFT_LEAK", [i.code for i in _issues(d, leak, block)])
            good = MARK + "\nThe credit is for 27,840.00 USD and expires on 15 Jan 2027."
            self.assertEqual(_issues(d, good, block), [])
            block["audience"] = "supplier"
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.rebuild(d, shipment.load(d, SID), block)
            self.assertEqual(cm.exception.code, "E_DRAFT_FACTS")


class FinalReview(unittest.TestCase):
    """Plan 4B final review: I2 (the 4B stores are secrets), I4 (the leak forms), M9 (a margin dropped says so)."""

    def _stores(self, d):
        """Every 4B store of DEMO-1 with figures planted that no sale document states."""
        from caravan import history, origin_rules, vatrefund
        for p in ({"supplier": "Gamma Yarn Works", "number": "GY-7", "date": "2026-12-05", "net": "4321.07",
                   "vat_rate": "20", "vat": "864.21", "currency": "TRY", "shipment": SID},
                  {"supplier": "sup-a", "number": "A-9", "date": "2026-12-06", "net": "1000.00", "vat_rate": "20",
                   "vat": "200.00", "currency": "TRY", "shipment": SID},
                  {"supplier": "Other Shipment Mill", "number": "O-1", "date": "2026-12-06", "net": "777.31",
                   "vat_rate": "20", "vat": "155.46", "currency": "TRY", "shipment": "OTHER-9"}):
            vatrefund.record_purchase(d, p)
        origin_rules.save_bom(d, "BL-200220", {"materials": [{"name": "yarn", "hs": "5205", "value": "3.47",
                                                              "currency": "USD", "origin": "non_originating"}]})
        history.write_costs(d, "demo-proforma", "USD", {"BL-200220": {"qty": "1200", "cost_minor": 987,
                                                                      "line_cost_minor": 1184321}})
        row = {"id": "H0001", "date": "2026-12-01", "buyer": BUYER, "sku": "TC-160220", "qty": "800", "unit_price": 870,
               "line_total": 696000, "currency": "USD", "rule": "CIP", "number": "PF-1", "doc_id": "demo-proforma",
               "cost_minor": 643, "line_cost_minor": 514433, "cancels": None}
        history.history_file(d).parent.mkdir(parents=True, exist_ok=True)
        history.history_file(d).write_text(json.dumps(row) + "\n", encoding="utf-8")

    LEAKS = (("purchase supplier", "Gamma Yarn Works"), ("purchase net", "4,321.07 TRY"), ("purchase VAT", "864,21 TRY"),
             ("purchase net plus VAT", "5185.28 TRY"), ("refund total (input VAT)", "1,064.21 TRY"),
             ("BOM value", "3.47 USD"), ("unit cost", "9.87 USD"), ("line cost", "11,843.21 USD"),
             ("history unit cost", "6.43 USD"), ("history line cost", "5 144,33 USD"), ("margin", "26.09 %"),
             ("margin, Turkish order", "%26,09"))

    def test_4b_stores_are_secrets_everywhere(self):
        with temp_dir() as d:
            _world(d)
            self._stores(d)
            block = _facts(d, lang="en")
            for what, text in self.LEAKS:
                with self.subTest(place="body", what=what):
                    self.assertEqual(_codes(_issues(d, _draft("Note: " + text + "."), block)), ["E_DRAFT_LEAK"])
                with self.subTest(place="own extra", what=what):
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"own_x": "as agreed " + text})
                    self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")
                with self.subTest(place="plain extra", what=what):
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"x": "as agreed " + text})
                    self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")
            # another shipment's purchase is not this draft's secret; the shown balance still passes
            self.assertEqual(_codes(_issues(d, _draft("Please pay 19,488.00 USD."), block)), [])
            self.assertNotIn((77731, "TRY"), drafts.secrets(d, shipment.load(d, SID), "buyer").amounts)

    def test_an_unreadable_store_blocks_the_check(self):
        from caravan import history, origin_rules, vatrefund
        for name, write in (("purchases", lambda d: vatrefund.purchases_file(d).write_text("{", encoding="utf-8")),
                            ("bom", lambda d: (origin_rules.bom_path(d, "BL-200220").parent.mkdir(parents=True),
                                               origin_rules.bom_path(d, "BL-200220").write_text("{", encoding="utf-8"))),
                            ("costs", lambda d: (history.costs_file(d, "demo-proforma").parent.mkdir(parents=True),
                                                 history.costs_file(d, "demo-proforma").write_text("{", encoding="utf-8")))):
            with self.subTest(store=name):
                with temp_dir() as d:
                    _world(d)
                    write(d)
                    with self.assertRaises(drafts.DraftError) as cm:
                        drafts.secrets(d, shipment.load(d, SID), "buyer")
                    self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")

    def test_skill_names_what_is_refused(self):
        text = (ROOT / "plugins" / "caravan" / "skills" / "correspondence" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("purchase invoice", text)
        self.assertIn("BOM", text)
        self.assertNotIn("a cost or the margin is refused in every extra", " ".join(text.split()))

    def test_leak_forms_case_symbols_and_tails(self):
        with temp_dir() as d:
            _world(d)
            block = _facts(d, "payment_reminder", "ru")
            for text in ("freight 1460 usd", "freight US$1,460", "freight $1,460", "freight 1'460 USD", "1460 Usd",
                         "USD1460", "us$ 1460"):
                with self.subTest(text=text):
                    self.assertEqual(_codes(_issues(d, _draft(text), block)), ["E_DRAFT_LEAK"])
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en", extra={"own_x": text})
                    self.assertEqual(cm.exception.code, "E_DRAFT_LEAK")
            balance = _shown(block, next(f["key"] for f in block["facts"] if f["shown"].replace("\u00a0", " ")
                                         .startswith("19 488,00")))
            self.assertEqual(_codes(_issues(d, _draft("Остаток " + balance + "."), block)), [])
            secret = drafts.Secrets([], [(48800, "USD"), (15000, "USD")])
            for text in ("19 488,00 USD", "1 150,00 USD", "19'488.00", "1 488 USD"):
                with self.subTest(text=text):
                    self.assertEqual([i for i in drafts.check(_draft(text), {"facts": []}, secret)
                                      if i.code == "E_DRAFT_LEAK"], [])
            for text in ("488,00 USD", "x 150.00", "lines 2, 488.00 USD", "150 USD"):
                with self.subTest(text=text):
                    self.assertIn("E_DRAFT_LEAK", _codes(drafts.check(_draft(text), {"facts": []}, secret)))

    def test_an_inexact_line_total_says_the_margin_is_not_known(self):
        with temp_dir() as d:
            _world(d)
            (Path(d) / "shipments" / SID / "landed-input.json").write_text(json.dumps({
                "currency": "USD", "costs": {"main_carriage": "1050.00"},
                "lines": [{"exw_unit_price": "11.90", "exw_line_total": "14280.005"}]}), encoding="utf-8")
            secret = drafts.secrets(d, shipment.load(d, SID), "buyer")
        self.assertEqual([w.code for w in secret.warnings], ["W_MARGIN_NOT_KNOWN"])
        table = (ROOT / "plugins" / "caravan" / "skills" / "correspondence" / "references" / "drafts.md").read_text(
            encoding="utf-8")
        self.assertIn("| `W_MARGIN_NOT_KNOWN` |", table)


if __name__ == "__main__":
    unittest.main()
