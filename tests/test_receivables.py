"""Receivables, Plan 4B Task 20a: shipment link, home currency, payment terms and the payments log.

The golden case is G2: the demo legal invoice of 27,840.00 USD (2,784,000 minor), dated 2026-12-10, on terms 30/70
(before shipment / against documents); the advance of 8,352.00 is paid 2026-12-08, before the invoice, which is normal."""
import contextlib
import io
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import codes, demo_profile, temp_dir

from caravan import cli, fx, receivables, shipment, sheets, statuslog
from caravan.profile import save_profile, validate_profile
from caravan.receivables import ReceivablesError
from caravan.shipment import ShipmentError

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
FIXTURES = ROOT / "tests" / "fixtures" / "global" / "payments"
SID = "DEMO-1"
NUMBER = "GIB2026000000123"
TOTAL = 2784000


def _terms(name):
    return receivables.parse_terms(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


def _world(d, terms="terms-30-70.json"):
    """The demo shipment with its legal invoice linked and, unless ``terms`` is None, the shipment's terms agreed."""
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
    if terms:
        receivables.save_terms(d, SID, None, _terms(terms))


def _pay(d, on="2026-12-08", amount="8352.00", currency="USD", part=1, invoice=NUMBER, **kw):
    return receivables.record_payment(d, SID, on, Decimal(amount), currency, invoice, part, **kw)


def _code(testcase, call, error=ReceivablesError):
    with testcase.assertRaises(error) as cm:
        call()
    return cm.exception.code


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


class Terms(unittest.TestCase):
    def test_g2_split(self):
        self.assertEqual(receivables.split(TOTAL, _terms("terms-30-70.json")), [835200, 1948800])

    def test_split_adds_up_with_a_remainder(self):
        parts = receivables.parse_terms([{"percent": "33.33", "due": "before_shipment"},
                                         {"percent": "66.67", "due": "against_documents"}])
        shares = receivables.split(1001, parts)
        self.assertEqual(sum(shares), 1001)

    def test_terms_not_100_refused(self):
        self.assertEqual(_code(self, lambda: _terms("terms-30-60.json")), "E_TERMS_INVALID")

    def test_other_bad_terms_refused(self):
        bad = [
            [],
            [{"percent": 30.0, "due": "before_shipment"}, {"percent": "70", "due": "against_documents"}],  # a float
            [{"percent": "100", "due": "on_demand"}],
            [{"percent": "100", "due": "0_days_after_invoice"}],
            [{"percent": "100", "due": "2026-13-40"}],
            [{"percent": "0", "due": "before_shipment"}, {"percent": "100", "due": "against_documents"}],
            [{"percent": "100", "due": "against_documents", "colour": "red"}],
            [{"part": 2, "percent": "100", "due": "against_documents"}],
            {"parts": [{"percent": "100", "due": "against_documents"}], "extra": 1},
        ]
        for data in bad:
            with self.subTest(data=data):
                self.assertEqual(_code(self, lambda: receivables.parse_terms(data)), "E_TERMS_INVALID")

    def test_due_forms_accepted(self):
        parts = receivables.parse_terms([
            {"percent": "20", "due": "2026-12-01"}, {"percent": "30", "due": "before_shipment"},
            {"percent": "20", "due": "30_days_after_invoice"}, {"percent": "30", "due": "45_days_after_documents"}])
        self.assertEqual([p.part for p in parts], [1, 2, 3, 4])

    def test_terms_default_inherited(self):
        with temp_dir() as d:
            _world(d)
            default = receivables.terms_for(d, SID, None)
            self.assertEqual([str(p.percent) for p in default], ["30", "70"])
            self.assertEqual(receivables.terms_for(d, SID, NUMBER), default)  # no parts of its own: the default
            self.assertEqual(receivables.terms_for(d, SID, "OTHER-1"), default)

    def test_no_terms_agreed_is_none(self):
        with temp_dir() as d:
            _world(d, terms=None)
            self.assertIsNone(receivables.terms_for(d, SID, None))
            self.assertIsNone(receivables.terms_for(d, SID, NUMBER))

    def test_invoice_terms_override_default(self):
        with temp_dir() as d:
            _world(d)
            receivables.save_terms(d, SID, NUMBER, _terms("terms-all-against-documents.json"))
            own = receivables.terms_for(d, SID, NUMBER)
            self.assertEqual([(str(p.percent), p.due) for p in own], [("100", "against_documents")])
            self.assertEqual(len(receivables.terms_for(d, SID, None)), 2)  # the default is untouched
            self.assertEqual(len(receivables.terms_for(d, SID, "OTHER-1")), 2)
            data = json.loads((Path(d) / "shipments" / SID / "terms.json").read_text(encoding="utf-8"))
            self.assertEqual(set(data), {"default", "invoices", "documents_date"})

    def test_terms_need_a_shipment(self):
        with temp_dir() as d:
            self.assertEqual(_code(self, lambda: receivables.save_terms(d, "NOPE", None, _terms("terms-30-70.json")),
                                   ShipmentError), "E_SHIPMENT_NOT_FOUND")
            self.assertFalse((Path(d) / "shipments").exists())

    def test_documents_date_change_warns(self):
        with temp_dir() as d:
            _world(d)
            self.assertEqual(receivables.set_documents_date(d, SID, date(2026, 12, 17)), [])
            self.assertEqual(receivables.set_documents_date(d, SID, date(2026, 12, 17)), [])
            issues = receivables.set_documents_date(d, SID, date(2026, 12, 18))
            self.assertEqual(codes(issues), ["W_DOCUMENTS_DATE_CHANGED"])
            self.assertEqual(receivables.documents_date(d, SID), "2026-12-18")


class Invoices(unittest.TestCase):
    def test_only_linked_commercial_invoices(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            found, issues = receivables.invoices(shipment.load(d, SID))
            self.assertEqual((found, issues), ([], []))  # the linked proforma is not a receivable (Q4)
            s = shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
            found, issues = receivables.invoices(s)
            self.assertEqual(issues, [])
            self.assertEqual([(i.number, i.date, i.currency, i.total_minor) for i in found],
                             [(NUMBER, "2026-12-10", "USD", TOTAL)])

    def test_link_twice_counts_once(self):
        with temp_dir() as d:
            _world(d)
            s = shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
            self.assertEqual(len(s.linked_docs), 2)
            self.assertEqual(len(receivables.invoices(s)[0]), 1)

    def test_commercial_invoice_without_legal_invoice_is_not_a_receivable(self):
        with temp_dir() as d:
            data = json.loads((DEMO / "legal-invoice.json").read_text(encoding="utf-8"))
            del data["legal_invoice"]
            path = Path(d) / "draft-invoice.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            s = shipment.link_doc(d, SID, path)
            found, issues = receivables.invoices(s)
            self.assertEqual(found, [])
            self.assertEqual(codes(issues), ["W_INVOICE_NO_LEGAL"])

    def _reissue(self, d, name="reissue.json", **legal):
        data = json.loads((DEMO / "legal-invoice.json").read_text(encoding="utf-8"))
        data["legal_invoice"].update(legal)
        path = Path(d) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_conflicting_reissue_refused_at_link(self):
        with temp_dir() as d:
            _world(d)
            before = shipment.load(d, SID).linked_docs
            for field, value in (("total_minor", 2800000), ("date", "2026-12-12"), ("currency", "EUR")):
                with self.subTest(field=field):
                    path = self._reissue(d, **{field: value})
                    with self.assertRaises(ShipmentError) as cm:
                        shipment.link_doc(d, SID, path)
                    self.assertEqual(cm.exception.code, "E_INVOICE_CONFLICT")
                    for word in (NUMBER, "legal-invoice.json", "reissue.json", "own number"):
                        self.assertIn(word, str(cm.exception))
                    self.assertEqual(shipment.load(d, SID).linked_docs, before)
            same = self._reissue(d, name="same-figures.json")  # the same figures in another file: nothing to conflict
            self.assertEqual(len(receivables.invoices(shipment.link_doc(d, SID, same))[0]), 1)

    def test_corrected_file_in_place_is_relinked(self):
        with temp_dir() as d:
            path = self._reissue(d, name="mine.json")
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            shipment.link_doc(d, SID, path)
            self._reissue(d, name="mine.json", total_minor=2800000)  # the same file, corrected
            s = shipment.link_doc(d, SID, path)
            self.assertEqual([i.total_minor for i in receivables.invoices(s)[0]], [2800000])

    def test_existing_conflict_is_reported_never_preferred(self):
        with temp_dir() as d:
            _world(d)
            other = self._reissue(d, total_minor=2800000)
            s = shipment.load(d, SID)
            s.linked_docs.append(str(other.resolve()))  # a hand edit of shipment.json
            shipment.save(d, s)
            found, issues = receivables.invoices(shipment.load(d, SID))
            self.assertEqual(found, [])
            self.assertEqual([(i.code, i.severity) for i in issues], [("E_INVOICE_CONFLICT", "error")])
            self.assertEqual(_code(self, lambda: _pay(d)), "E_INVOICE_CONFLICT")

    def test_link_refuses_unreadable_doc(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            before = shipment.load(d, SID).linked_docs
            broken = Path(d) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            listed = Path(d) / "list.json"
            listed.write_text("[1, 2]", encoding="utf-8")
            for path in (broken, listed, Path(d) / "missing.json"):
                with self.subTest(path=path.name):
                    self.assertEqual(_code(self, lambda: shipment.link_doc(d, SID, path), ShipmentError),
                                     "E_SHIPMENT_INVALID")
            self.assertEqual(shipment.load(d, SID).linked_docs, before)

    def test_link_command(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            code, out = _cli(["--data", str(d), "shipment", "link", "--id", SID, "--doc", str(DEMO / "legal-invoice.json")])
            self.assertEqual(code, 0)
            self.assertEqual(len(out["shipment"]["linked_docs"]), 2)
            code, out = _cli(["--data", str(d), "shipment", "link", "--id", SID, "--doc", str(Path(d) / "nope.json")])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_INVALID"))


class Profile(unittest.TestCase):
    def test_home_currency_validated(self):
        self.assertEqual(validate_profile(demo_profile()), [])
        self.assertEqual(validate_profile(demo_profile(home_currency="TRY")), [])
        for bad in ("ZZD", "try", 5, ["TRY"]):
            with self.subTest(bad=bad):
                self.assertEqual(codes(validate_profile(demo_profile(home_currency=bad))), ["E_PROFILE_INVALID"])


class Payments(unittest.TestCase):
    def test_advance_before_invoice_no_warning(self):
        with temp_dir() as d:
            _world(d)
            payment, issues = _pay(d, on="2026-12-08")  # G2: advance on 2026-12-08, invoice dated 2026-12-10
            self.assertEqual(issues, [])
            self.assertEqual((payment.id, payment.amount_minor, payment.currency, payment.invoice, payment.part),
                             (1, 835200, "USD", NUMBER, 1))

    def test_dated_part_due_before_invoice_no_warning(self):
        with temp_dir() as d:
            _world(d, terms=None)
            receivables.save_terms(d, SID, None, receivables.parse_terms([
                {"percent": "30", "due": "2026-12-05"}, {"percent": "70", "due": "against_documents"}]))
            self.assertEqual(_pay(d, on="2026-12-08", amount="5000.00")[1], [])
            self.assertEqual(_pay(d, on="2026-12-09", amount="1.00", part=1)[1], [])

    def test_payment_misfits(self):
        with temp_dir() as d:
            _world(d)
            self.assertEqual(_code(self, lambda: _pay(d, currency="EUR")), "E_PAYMENT_CURRENCY")
            self.assertEqual(_code(self, lambda: _pay(d, part=3)), "E_PAYMENT_INVALID")
            self.assertEqual(_code(self, lambda: _pay(d, part=0)), "E_PAYMENT_INVALID")
            self.assertEqual(_code(self, lambda: _pay(d, invoice="NO-SUCH-1")), "E_PAYMENT_INVALID")
            self.assertEqual(_code(self, lambda: _pay(d, amount="0")), "E_PAYMENT_INVALID")
            self.assertEqual(_code(self, lambda: _pay(d, amount="8352.005")), "E_PAYMENT_INVALID")
            self.assertEqual(_code(self, lambda: _pay(d, on="08.12.2026")), "E_PAYMENT_INVALID")
            self.assertFalse((Path(d) / "shipments" / SID / "payments.jsonl").exists())  # nothing written
            # more than the part's open amount: warned, open never negative (Task 20b), the entry is kept
            payment, issues = _pay(d, amount="8377.00")
            self.assertEqual(codes(issues), ["W_OVERPAID"])
            self.assertIn("25.00", issues[0].message)
            # the second payment on the same part adds to what is received
            payment, issues = _pay(d, amount="10.00")
            self.assertEqual(codes(issues), ["W_OVERPAID"])
            self.assertIn("35.00", issues[0].message)
            # a balance payment before the invoice date is odd: it is not due before shipment
            payment, issues = _pay(d, on="2026-12-09", amount="10000.00", part=2)
            self.assertEqual(codes(issues), ["W_PAYMENT_BEFORE_INVOICE"])
            # on the invoice date and after: silent
            self.assertEqual(_pay(d, on="2026-12-10", amount="1.00", part=2)[1], [])

    def test_overpaid_balance_message(self):
        with temp_dir() as d:
            _world(d)
            _, issues = _pay(d, on="2026-12-17", amount="19513.00", part=2)
            self.assertEqual(codes(issues), ["W_OVERPAID"])
            self.assertIn("overpaid 25.00 USD", issues[0].message)

    def test_no_terms_no_payment(self):
        with temp_dir() as d:
            _world(d, terms=None)
            self.assertEqual(_code(self, lambda: _pay(d)), "E_PAYMENT_INVALID")

    def test_proforma_is_not_payable(self):
        with temp_dir() as d:
            _world(d)
            self.assertEqual(_code(self, lambda: _pay(d, invoice="demo-proforma")), "E_PAYMENT_INVALID")

    def test_payments_append_only(self):
        with temp_dir() as d:
            _world(d)
            path = Path(d) / "shipments" / SID / "payments.jsonl"
            _pay(d, on="2026-12-08", amount="8000.00")
            _pay(d, on="2026-12-08", amount="352.00", charges="12.50", reference="wire 1")
            two = path.read_bytes()
            self.assertEqual(two.count(b"\n"), 2)
            cancel, issues = receivables.record_payment(d, SID, "2026-12-09", None, None, None, None, cancels=1)
            self.assertEqual((cancel.id, cancel.cancels, cancel.amount_minor, cancel.invoice, cancel.part), (3, 1, 800000, NUMBER, 1))
            self.assertEqual(issues, [])
            after = path.read_bytes()
            self.assertTrue(after.startswith(two))  # the file only grows: the first two lines are as they were
            self.assertEqual(after.count(b"\n"), 3)
            entries = receivables.payments(d, SID)
            self.assertEqual([e.id for e in entries], [1, 2, 3])
            self.assertEqual([e.id for e in receivables.active_payments(entries)], [2])
            self.assertEqual(entries[1].charges_minor, 1250)
            # a second cancel of the same entry, a cancel of a cancel, a cancel of nothing, a wrong amount: refused
            for kw in ({"cancels": 1}, {"cancels": 3}, {"cancels": 9}, {"cancels": 2, "amount": Decimal("1.00")}):
                with self.subTest(kw=kw):
                    amount = kw.get("amount")
                    self.assertEqual(_code(self, lambda: receivables.record_payment(
                        d, SID, "2026-12-09", amount, None, None, None, cancels=kw["cancels"])), "E_PAYMENT_INVALID")
            self.assertEqual(path.read_bytes(), after)

    def test_cancelled_payment_no_longer_counts_toward_overpaid(self):
        with temp_dir() as d:
            _world(d)
            _pay(d, amount="8352.00")
            receivables.record_payment(d, SID, "2026-12-09", None, None, None, None, cancels=1)
            self.assertEqual(_pay(d, on="2026-12-09", amount="8352.00")[1], [])

    def test_damaged_log_is_refused(self):
        with temp_dir() as d:
            _world(d)
            _pay(d)
            path = Path(d) / "shipments" / SID / "payments.jsonl"
            path.write_bytes(path.read_bytes()[:-5])  # ends in the middle of an entry
            self.assertEqual(_code(self, lambda: receivables.payments(d, SID)), "E_LOG_CORRUPT")
            self.assertEqual(_code(self, lambda: _pay(d)), "E_LOG_CORRUPT")

    def test_pay_commands(self):
        with temp_dir() as d:
            shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
            code, out = _cli(["--data", str(d), "shipment", "link", "--id", SID, "--doc", str(DEMO / "legal-invoice.json")])
            self.assertEqual(code, 0)
            code, out = _cli(["--data", str(d), "pay", "terms", "--shipment", SID, "--file", str(FIXTURES / "terms-30-60.json")])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_TERMS_INVALID"))
            code, out = _cli(["--data", str(d), "pay", "terms", "--shipment", SID, "--file", str(FIXTURES / "terms-30-70.json")])
            self.assertEqual((code, out["scope"]), (0, "default"))
            code, out = _cli(["--data", str(d), "pay", "terms", "--shipment", SID, "--invoice", NUMBER,
                              "--file", str(FIXTURES / "terms-30-70.json")])
            self.assertEqual((code, out["scope"], out["amounts_minor"]), (0, "invoice", [835200, 1948800]))
            code, out = _cli(["--data", str(d), "pay", "documents", "--shipment", SID, "--on", "2026-12-17"])
            self.assertEqual((code, out["documents_date"]), (0, "2026-12-17"))
            args = ["--data", str(d), "pay", "record", "--shipment", SID, "--invoice", NUMBER, "--part", "1",
                    "--on", "2026-12-08", "--amount", "8352.00", "--currency", "USD"]
            code, out = _cli(args)
            self.assertEqual((code, out["warnings"], out["payment"]["amount"]), (0, [], "8,352.00"))
            code, out = _cli(args[:-1] + ["EUR"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_PAYMENT_CURRENCY"))
            code, out = _cli(["--data", str(d), "pay", "record", "--shipment", SID, "--on", "2026-12-09", "--cancels", "1"])
            self.assertEqual((code, out["payment"]["cancels"]), (0, 1))
            code, out = _cli(["--data", str(d), "pay", "record", "--shipment", SID, "--on", "2026-12-09"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))



# ------------------------------------------------------------------ Task 20b: status, ageing, exposure, sheet
AS_OF = date(2027, 1, 20)


def _table(rate_date="2026-12-12", usd="42.5000"):
    return fx.RateTable(source="tcmb", base="TRY", rate_date=rate_date, rate_type="ForexBuying",
                        retrieved_at="2026-12-12T09:00:00Z", quotes={"USD": Decimal(usd)}, units={"USD": 1},
                        quote_style="base_per_unit", file_sha256="0" * 64)


def _g2(d, documents="2026-12-17"):
    """G2: the advance of 8,352.00 is in; the balance of 19,488.00 falls due on the documents date."""
    _world(d)
    if documents:
        receivables.set_documents_date(d, SID, date.fromisoformat(documents))
    _pay(d)


def _status(d, table=None, home="TRY", shift=None, as_of=AS_OF):
    return receivables.status(d, shipment.load(d, SID), as_of, table, home, shift)


def _part(result, n):
    return next(r for r in result["parts"] if r["part"] == n)


class Status(unittest.TestCase):
    def test_g2_late_and_bucket(self):
        with temp_dir() as d:
            _g2(d)
            r = _part(_status(d), 2)
            self.assertEqual((r["due_date"], r["days_late"], r["bucket"], r["open_minor"]),
                             ("2026-12-17", 34, "31-60", 1948800))
            first = _part(_status(d), 1)  # settled: nothing open, so not aged
            self.assertEqual((first["open_minor"], first["bucket"], first["days_late"]), (0, None, None))

    def test_bucket_edges(self):
        with temp_dir() as d:
            _g2(d)
            for day, bucket in (("2026-12-17", "not_due"), ("2026-12-16", "not_due"), ("2026-12-18", "1-30"),
                                ("2027-01-16", "1-30"), ("2027-01-17", "31-60"), ("2027-02-15", "31-60"),
                                ("2027-02-16", "61-90"), ("2027-03-17", "61-90"), ("2027-03-18", "over_90")):
                with self.subTest(as_of=day):
                    self.assertEqual(_part(_status(d, as_of=date.fromisoformat(day)), 2)["bucket"], bucket)

    def test_g2_exposure(self):
        with temp_dir() as d:
            _g2(d)
            exp = _status(d, _table(), "TRY")["exposure"]
            self.assertEqual((exp["home"], exp["converted_minor"], exp["rate_date"]), ("TRY", 82824000, "2026-12-12"))
            exp = _status(d, _table(), "TRY", shift=Decimal("5"))["exposure"]
            self.assertEqual((exp["plus_minor"], exp["minus_minor"]), (82824000 + 4141200, 82824000 - 4141200))

    def test_g2_short_payment(self):
        with temp_dir() as d:
            _g2(d)
            _pay(d, on="2026-12-17", amount="19463.00", part=2, charges="25.00")
            r = _part(_status(d), 2)
            self.assertEqual((r["received_minor"], r["open_minor"], r["charges_minor"], r["overpaid_minor"]),
                             (1946300, 2500, 2500, 0))  # charges are shown, never added; no write-off
            self.assertEqual(r["bucket"], "31-60")

    def test_overpaid_open_zero(self):
        with temp_dir() as d:
            _g2(d)
            _pay(d, on="2026-12-17", amount="19513.00", part=2)
            r = _part(_status(d), 2)
            self.assertEqual((r["open_minor"], r["overpaid_minor"], r["bucket"]), (0, 2500, None))
            sh = receivables.sheet(_status(d), shipment.load(d, SID), ["en"], AS_OF)
            row = next(t for t in sh.tables if t.key == "parts").rows[1]
            self.assertIn("Overpaid 25.00", row["remark"])
            self.assertEqual(_status(d, _table())["exposure"], "nothing open")

    def test_no_table_not_converted(self):
        with temp_dir() as d:
            _g2(d)
            r = _status(d, None, "TRY")
            self.assertEqual(r["exposure"], "not converted")
            self.assertIn("W_NO_RATE_TABLE", codes(r["issues"]))
            r = _status(d, _table(), None)
            self.assertEqual(r["exposure"], "not converted")
            self.assertIn("W_HOME_CURRENCY_UNKNOWN", codes(r["issues"]))

    def test_home_currency_needs_no_table(self):
        with temp_dir() as d:
            _g2(d)
            self.assertEqual(_status(d, None, "USD")["exposure"]["converted_minor"], 1948800)

    def test_documents_unknown_not_known_yet(self):
        with temp_dir() as d:
            _g2(d, documents=None)
            r = _part(_status(d), 2)
            self.assertEqual((r["due_date"], r["days_late"], r["bucket"]), (None, None, "not_known_yet"))
            sh = receivables.sheet(_status(d), shipment.load(d, SID), ["en"], AS_OF)
            self.assertIn("documents date not recorded", next(t for t in sh.tables if t.key == "parts").rows[1]["remark"])

    def test_before_shipment_is_due_on_the_shipment_date(self):
        with temp_dir() as d:
            _world(d)
            r = _part(_status(d), 1)
            self.assertEqual((r["due_date"], r["days_late"], r["bucket"]), ("2026-12-05", 46, "31-60"))

    def test_after_shipment_counts_from_shipped_on(self):
        with temp_dir() as d:
            _world(d, terms=None)
            receivables.save_terms(d, SID, None, receivables.parse_terms(
                [{"percent": "100", "due": "30_days_after_shipment"}]))
            self.assertEqual(_part(_status(d), 1)["bucket"], "not_known_yet")
            statuslog.add(d, SID, "departed", "2026-12-20")
            first = statuslog.add(d, SID, "picked_up", "2026-12-12")
            self.assertEqual(_part(_status(d), 1)["due_date"], "2027-01-11")  # the earliest of the two
            statuslog.add(d, SID, "cancel", "2026-12-13", cancels=first.id)
            self.assertEqual(_part(_status(d), 1)["due_date"], "2027-01-19")
            self.assertEqual(receivables.shipped_on(statuslog.load(d, SID)), date(2026, 12, 20))
            self.assertIsNone(receivables.shipped_on([]))

    def test_cancelled_payment_left_out_of_totals(self):
        with temp_dir() as d:
            _g2(d)
            receivables.record_payment(d, SID, "2026-12-09", None, None, None, None, cancels=1)
            r = _status(d)
            self.assertEqual(_part(r, 1)["received_minor"], 0)
            self.assertEqual(r["totals"]["USD"], {"amount_minor": TOTAL, "received_minor": 0, "open_minor": TOTAL,
                                                  "overpaid_minor": 0, "charges_minor": None,
                                                  "charges_unrecorded": []})

    def test_charges_null_until_recorded(self):
        with temp_dir() as d:
            _g2(d)  # the advance (entry 1) records no charges
            r = _status(d)
            self.assertIsNone(_part(r, 1)["charges_minor"])
            self.assertIsNone(r["totals"]["USD"]["charges_minor"])  # never 0
            _pay(d, on="2026-12-17", amount="19463.00", part=2, charges="25.00")  # entry 2
            r = _status(d)
            self.assertEqual(r["totals"]["USD"]["charges_minor"], 2500)  # the known ones
            self.assertEqual(r["totals"]["USD"]["charges_unrecorded"], [1])  # and which payment has none
            sh = receivables.sheet(r, shipment.load(d, SID), ["en"], AS_OF)
            self.assertIn("Bank charges 25.00", next(t for t in sh.tables if t.key == "parts").rows[1]["remark"])

    def test_no_terms_warns_and_skips(self):
        with temp_dir() as d:
            _world(d, terms=None)
            r = _status(d)
            self.assertEqual((r["parts"], codes(r["issues"])), ([], ["W_TERMS_MISSING"]))


class LatestTable(unittest.TestCase):
    def test_latest_table_respects_as_of(self):
        with temp_dir() as d:
            fx.save_table(_table("2026-12-12", "42.5000"), d)
            fx.save_table(_table("2027-02-01", "50.0000"), d)
            self.assertEqual(fx.latest_table(d, "USD", "TRY", date(2027, 1, 20)).rate_date, "2026-12-12")  # C20
            self.assertEqual(fx.latest_table(d, "USD", "TRY", date(2027, 2, 1)).rate_date, "2027-02-01")
            self.assertIsNone(fx.latest_table(d, "USD", "TRY", date(2026, 12, 11)))
            self.assertIsNone(fx.latest_table(d, "USD", "ZZZ", date(2027, 1, 20)))  # a pair the table cannot convert
            self.assertIsNone(fx.latest_table(Path(d) / "nothing", "USD", "TRY", AS_OF))


class HomeAndSheet(unittest.TestCase):
    def test_home_currency_profile_then_pack(self):
        with temp_dir() as d:
            save_profile(d, demo_profile(home_currency="EUR"))
            self.assertEqual(receivables.home_currency(d), "EUR")
        with temp_dir() as d:
            save_profile(d, demo_profile())
            self.assertEqual(receivables.home_currency(d), "TRY")  # the demo seller's origin pack
        with temp_dir() as d:
            self.assertIsNone(receivables.home_currency(d))
            self.assertEqual(receivables.home_currency_issues(d), (None, []))  # no profile is not an error

    def test_an_unreadable_profile_is_said(self):
        """Final review M11: a corrupt company.json no longer falls back to the pack's currency in silence."""
        with temp_dir() as d:
            (Path(d) / "company.json").write_text("{not json", encoding="utf-8")
            home, issues = receivables.home_currency_issues(d)
            self.assertIsNone(home)
            self.assertEqual([i.code for i in issues], ["W_PROFILE_UNREADABLE"])
            _g2(d)
            (Path(d) / "company.json").write_text("{not json", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", AS_OF.isoformat()])
            out = json.loads(buf.getvalue())
            self.assertIn("W_PROFILE_UNREADABLE", [w["code"] for w in out.get("warnings", [])], out)

    def test_status_sheet_reads_back(self):
        with temp_dir() as d:
            _g2(d)
            sh = receivables.sheet(_status(d, _table(), "TRY", Decimal("5")), shipment.load(d, SID), ["en", "tr"], AS_OF)
            html, xlsx = sheets.write(sh, None, Path(d) / "workings", "receivables-test")  # read back, or it raises
            self.assertTrue(html.is_file() and xlsx.is_file())
            self.assertIn("828,240.00", html.read_text(encoding="utf-8"))

    def test_cli_status(self):
        with temp_dir() as d:
            _g2(d)
            fx.save_table(_table("2026-12-12"), d)
            fx.save_table(_table("2027-02-01", "50.0000"), d)
            save_profile(d, demo_profile(home_currency="TRY"))
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", SID, "--as-of", "2027-01-20",
                              "--shift", "5", "--lang", "en,ru"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["exposure"]["converted_minor"], 82824000)  # the table of 2026-12-12, not the later one
            self.assertEqual((out["exposure"]["plus_minor"], out["exposure"]["rate_date"]), (86965200, "2026-12-12"))
            self.assertEqual(_part({"parts": out["parts"]}, 2)["days_late"], 34)
            self.assertTrue((Path(d) / "workings" / "receivables-DEMO-1-2027-01-20.html").is_file())
            self.assertTrue((Path(d) / "workings" / "receivables-DEMO-1-2027-01-20.xlsx").is_file())
            self.assertFalse((Path(d) / "documents").exists())  # figures stay in workings/

    def test_cli_status_refusals(self):
        with temp_dir() as d:
            _g2(d)
            base = ["--data", str(d), "pay", "status", "--shipment", SID]
            for extra in (["--as-of", "2027-01-20", "--shift", "0"], ["--as-of", "2027-01-20", "--shift", "abc"],
                          ["--as-of", "20-01-2027"], ["--as-of", "2027-01-20", "--lang", "de"]):
                with self.subTest(extra=extra):
                    code, out = _cli(base + extra)
                    self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            self.assertFalse((Path(d) / "workings").exists())
            code, out = _cli(["--data", str(d), "pay", "status", "--shipment", "NOPE", "--as-of", "2027-01-20"])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"))


if __name__ == "__main__":
    unittest.main()
