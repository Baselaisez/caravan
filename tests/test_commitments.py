"""Commitment tracker, Plan 4B Task 32. Golden case G14: a commitment of 100,000.00 USD by 2027-06-30, the demo invoice
(27,840.00 USD) linked, as of 2026-12-15: 27.84 % done, 72,160.00 left, 197 days. Caravan only counts: no output says a
commitment is met, closed or compliant."""
import contextlib
import io
import json
import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import demo_profile, temp_dir

from caravan import cli, commitments, fx, receivables, seller, shipment
from caravan.commitments import CommitmentError
from caravan.profile import save_profile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
FIXTURE = ROOT / "tests" / "fixtures" / "global" / "commitment.json"
ZZ_PACK = ROOT / "tests" / "fixtures" / "packs" / "zz"
SID = "DEMO-1"
AS_OF = date(2026, 12, 15)


def _commitment(**over):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data.update(over)
    return data


def _world(d, country="TR", zz=False):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})
    shipment.link_doc(d, SID, DEMO / "legal-invoice.json")
    if zz:
        shutil.copytree(str(ZZ_PACK), str(d / "packs" / "zz"))
    save_profile(d, demo_profile(country=country))


def _origin(d):
    return seller.origin_pack(d)


def _number(d):
    return receivables.invoices(shipment.load(d, SID))[0][0].number


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _setup(d, **over):
    """The commitment added and the demo invoice linked, through the CLI."""
    path = d / "c.json"
    path.write_text(json.dumps(_commitment(**over)), encoding="utf-8")
    code, out = _cli(["--data", str(d), "commit", "add", "--file", str(path)])
    assert code == 0, out
    code, out = _cli(["--data", str(d), "commit", "link", "--id", "IP-1", "--invoice", _number(d), "--shipment", SID])
    assert code == 0, out


def _status(d, as_of=AS_OF, table=None):
    return commitments.status(d, "IP-1", as_of, table, _origin(d))


def _table():
    return fx.RateTable(source="ecb", base="EUR", rate_date="2026-12-15", rate_type="reference",
                        retrieved_at="2026-12-15T09:00:00Z", quotes={"USD": Decimal("1.1000")}, units={},
                        quote_style="units_per_base", file_sha256="0" * 64)


class Progress(unittest.TestCase):
    def test_g14_progress(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            r = _status(d)
            self.assertEqual(r["percent"], "27.84")
            self.assertEqual(r["done_minor"], 2784000)
            self.assertEqual(r["left_minor"], 7216000)
            self.assertEqual(r["days_left"], 197)
            code, out = _cli(["--data", str(d), "commit", "status", "--id", "IP-1", "--as-of", "2026-12-15"])
            self.assertEqual(code, 0)
            self.assertEqual((out["percent"], out["left_minor"], out["days_left"]), ("27.84", 7216000, 197))

    def test_words_are_not_a_verdict(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            r = _status(d)
            text = " ".join(" ".join(str(v) for v in commitments.statements(r, lang).values())
                            for lang in ("en", "tr", "ru")).casefold()
            for banned in ("met", "closed", "compliant", "fulfilled", "completed"):
                self.assertNotIn(" %s " % banned, " %s " % text.replace(".", " "))
            self.assertIn("27.84", text)

    def test_sheet_written_in_workings(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            code, out = _cli(["--data", str(d), "commit", "status", "--id", "IP-1", "--as-of", "2026-12-15"])
            self.assertTrue(Path(out["sheet"]["html"]).is_file())
            self.assertIn("workings", out["sheet"]["html"])
            self.assertFalse((d / "documents").exists())


class Deadline(unittest.TestCase):
    def test_deadline_warning_60_days(self):
        with temp_dir() as d:  # the TR scheme has no warn_days: 60 days
            _world(d)
            _setup(d)
            codes = lambda day: [i.code for i in _status(d, day)["issues"]]  # noqa: E731
            self.assertIn("W_COMMITMENT_DEADLINE", codes(date(2027, 5, 1)))  # 60 days left
            self.assertNotIn("W_COMMITMENT_DEADLINE", codes(date(2027, 4, 30)))  # 61 days left

    def test_pack_threshold_wins(self):
        with temp_dir() as d:  # the ZZ scheme warns at 90 days
            _world(d, country="ZZ", zz=True)
            _setup(d, scheme="zz_ip")
            codes = lambda day: [i.code for i in _status(d, day)["issues"]]  # noqa: E731
            self.assertIn("W_COMMITMENT_DEADLINE", codes(date(2027, 4, 1)))  # 90 days left
            self.assertNotIn("W_COMMITMENT_DEADLINE", codes(date(2027, 3, 31)))  # 91 days left

    def test_scheme_key_checked(self):
        with temp_dir() as d:
            _world(d)
            with self.assertRaises(CommitmentError) as cm:
                commitments.add(d, _commitment(scheme="made_up"), _origin(d))
            self.assertEqual(cm.exception.code, "E_COMMITMENT_INVALID")
            self.assertIn("inward_processing", str(cm.exception))

    def test_generic_mode_says_nothing_recorded(self):
        with temp_dir() as d:
            save_profile(d, demo_profile(country=None))
            commitments.add(d, _commitment(scheme="my own scheme"), None)
            r = commitments.status(d, "IP-1", AS_OF, None, None)
            self.assertIn("nothing recorded", commitments.statements(r, "en")["scheme"])
            self.assertEqual(r["days_left"], 197)

    def test_no_pack_installed(self):
        with temp_dir() as d:
            save_profile(d, demo_profile(country="ZY"))
            commitments.add(d, _commitment(scheme="my own scheme"), None)
            r = commitments.status(d, "IP-1", AS_OF, None, None)
            self.assertIn("no ZY pack installed", commitments.statements(r, "en")["scheme"])

    def test_to_confirm_shown_not_filled(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            r = _status(d)
            self.assertIn("W_PACK_TO_CONFIRM", [i.code for i in r["issues"]])
            self.assertIn("[TO CONFIRM]", commitments.statements(r, "en")["scheme"])


class Inputs(unittest.TestCase):
    def test_inputs_over_warns(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            imp = d / "imp.json"
            imp.write_text(json.dumps([
                {"date": "2026-09-01", "reference": "IMP-1", "currency": "USD", "value": "30000.00",
                 "quantities": {"yarn": "3000"}}]), encoding="utf-8")
            code, out = _cli(["--data", str(d), "commit", "import", "--id", "IP-1", "--file", str(imp)])
            self.assertEqual(code, 0)
            r = _status(d)
            self.assertNotIn("W_INPUTS_OVER", [i.code for i in r["issues"]])
            self.assertEqual(r["inputs"]["used_minor"], 3000000)
            imp.write_text(json.dumps({"date": "2026-10-01", "reference": "IMP-2", "currency": "USD",
                                       "value": "15000.00", "quantities": {"yarn": "2500"}}), encoding="utf-8")
            _cli(["--data", str(d), "commit", "import", "--id", "IP-1", "--file", str(imp)])
            r = _status(d)
            over = [i for i in r["issues"] if i.code == "W_INPUTS_OVER"]
            self.assertTrue(over)
            self.assertEqual(r["inputs"]["used_minor"], 4500000)
            self.assertIn("yarn", " ".join(i.message for i in over))


class Links(unittest.TestCase):
    def test_link_cancel(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            log = commitments.links_file(d, "IP-1")
            first = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
            code, out = _cli(["--data", str(d), "commit", "link", "--id", "IP-1", "--cancels", str(first["id"])])
            self.assertEqual(code, 0)
            lines = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)  # appended, the first line is untouched
            self.assertEqual(json.loads(lines[0]), first)
            r = _status(d)
            self.assertEqual((r["done_minor"], r["percent"]), (0, "0.00"))
            code, out = _cli(["--data", str(d), "commit", "link", "--id", "IP-1", "--cancels", str(first["id"])])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMMITMENT_INVALID"))

    def test_other_currency_not_converted(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            commitments.link(d, "IP-1", "export", {"invoice": "EU-1", "shipment": "S2", "date": "2026-12-12",
                                                   "currency": "EUR", "total_minor": 1000000})
            r = _status(d)
            self.assertEqual(r["done_minor"], 2784000)  # the EUR link is not counted, and not counted as 0
            self.assertEqual([x["invoice"] for x in r["not_converted"]], ["EU-1"])
            self.assertIn("W_NOT_CONVERTED", [i.code for i in r["issues"]])
            r = _status(d, table=_table())  # 10,000.00 EUR at 1.1000 = 11,000.00 USD
            self.assertEqual(r["done_minor"], 2784000 + 1100000)
            self.assertEqual(r["not_converted"], [])

    def test_link_unknown_invoice_refused(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            code, out = _cli(["--data", str(d), "commit", "link", "--id", "IP-1", "--invoice", "NOPE", "--shipment", SID])
            self.assertEqual(code, 2)

    def test_dates_use_as_of_and_deadline(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            self.assertEqual(_status(d, date(2026, 12, 9))["done_minor"], 0)  # invoice is dated 2026-12-10
            commitments.link(d, "IP-1", "export", {"invoice": "L-1", "shipment": "S2", "date": "2027-07-05",
                                                   "currency": "USD", "total_minor": 100000})
            r = _status(d, date(2027, 7, 10))
            self.assertEqual(r["done_minor"], 2784000)  # after the deadline: listed, not counted
            self.assertEqual([x["invoice"] for x in r["after_deadline"]], ["L-1"])

    def test_quantities_per_product(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            commitments.link(d, "IP-1", "export", {"invoice": "Q-1", "shipment": "S2", "date": "2026-12-01",
                                                   "currency": "USD", "total_minor": 0,
                                                   "quantities": {"towel": "5000"}})
            row = _status(d)["quantities"][0]
            self.assertEqual((row["product"], row["done"], row["left"], row["percent"]), ("towel", "5000", "15000", "25.00"))


class Invalid(unittest.TestCase):
    def test_invalid_commitments(self):
        with temp_dir() as d:
            _world(d)
            for bad in ({"deadline": "30.06.2027"}, {"value": 100000}, {"currency": "XXQ"}, {"issued": "2027-07-01"},
                        {"surprise": 1}, {"id": "../x"}):
                with self.assertRaises(CommitmentError, msg=str(bad)) as cm:
                    commitments.add(d, _commitment(**bad), _origin(d))
                self.assertEqual(cm.exception.code, "E_COMMITMENT_INVALID")
            self.assertEqual(list((d / "commitments").glob("*.json")) if (d / "commitments").exists() else [], [])

    def test_unknown_commitment(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["--data", str(d), "commit", "status", "--id", "NOPE", "--as-of", "2026-12-15"])
            self.assertEqual(code, 2)


class ImportStrict(unittest.TestCase):
    GOOD = {"date": "2026-09-01", "reference": "IMP-1", "currency": "USD", "value": "1000.00"}

    def _run(self, d, payload):
        f = d / "imp.json"
        f.write_text(json.dumps(payload), encoding="utf-8")
        return _cli(["--data", str(d), "commit", "import", "--id", "IP-1", "--file", str(f)])

    def _lines(self, d):
        return len(commitments.links_file(d, "IP-1").read_text(encoding="utf-8").splitlines())

    def test_bad_values_are_errors_not_crashes(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            before = self._lines(d)
            for bad in ("12,5", "1e3", 12.5, True, "abc", " 5"):
                code, out = self._run(d, dict(self.GOOD, value=bad))
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMMITMENT_INVALID"), repr(bad))
                self.assertIn("value", out["errors"][0]["message"])
                self.assertIn("#1", out["errors"][0]["message"])
            for key, bad in (("quantities", {"yarn": "1e2"}), ("date", "01.09.2026"), ("currency", "XXQ")):
                code, out = self._run(d, dict(self.GOOD, **{key: bad}))
                self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMMITMENT_INVALID"), key)
            self.assertEqual(self._lines(d), before)

    def test_batch_is_all_or_nothing(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            before = self._lines(d)
            code, out = self._run(d, [self.GOOD, dict(self.GOOD, reference="IMP-2", value="12,5")])
            self.assertEqual(code, 2)
            self.assertIn("#2", out["errors"][0]["message"])
            self.assertEqual(self._lines(d), before)

    def test_cancels_refused_in_import(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            before = self._lines(d)
            code, out = self._run(d, {"cancels": 1})
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMMITMENT_INVALID"))
            self.assertEqual(self._lines(d), before)

    def test_duplicate_reference_refused(self):
        with temp_dir() as d:
            _world(d)
            _setup(d)
            before = self._lines(d)
            code, _ = self._run(d, [self.GOOD, dict(self.GOOD, value="5.00")])
            self.assertEqual(code, 2)
            self.assertEqual(self._lines(d), before)
            self.assertEqual(self._run(d, self.GOOD)[0], 0)
            code, out = self._run(d, self.GOOD)
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_COMMITMENT_INVALID"))
            self.assertEqual(self._lines(d), before + 1)


class GenericWording(unittest.TestCase):
    def test_generic_matches_pack_wording(self):
        with temp_dir() as d:
            save_profile(d, demo_profile(country=None))
            commitments.add(d, _commitment(scheme="own"), None)
            r = commitments.status(d, "IP-1", AS_OF, None, None)
            for lang in ("en",):
                text = commitments.statements(r, lang)["scheme"]
                self.assertEqual(text, "no pack installed; nothing recorded; check your rules")


if __name__ == "__main__":
    unittest.main()
