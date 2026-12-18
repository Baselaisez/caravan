"""The LC record, Plan 4B Task 23a: what a letter of credit is saved as, and the article file.

The record takes canonical decimals and ISO dates only. A value written the way a bank writes it (``USD 27.840,00``,
``261220``, ``+/-5 PCT``) is refused and named, never reread by guessing. The fixture is the invented LC of golden
case G4; it is the only copy (C19)."""
import contextlib
import copy
import hashlib
import io
import json
import re
import unittest
from datetime import date
from pathlib import Path

import dataclasses

from tests.helpers import demo_profile, temp_dir

from caravan import cli, docmodel, lc, profile as profile_mod, shipment
from caravan.lc import LcError
from caravan.shipment import ShipmentError

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "plugins" / "caravan" / "examples" / "demo-company"
FIXTURE = ROOT / "tests" / "fixtures" / "global" / "lc" / "lc-demo.json"
ARTICLES = ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "lc_articles.json"
SID = "DEMO-1"


def _fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _world(d):
    shipment.create(d, SID, {"path": str(DEMO / "proforma.json")}, "doc", {"rule": "CIP", "named_place": "Tashkent"})


def _cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(argv)
    return code, json.loads(buf.getvalue())


def _write(d, data, name="lc.json"):
    path = Path(d) / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


def _refused(testcase, data):
    with testcase.assertRaises(LcError) as cm:
        lc.read_record(data)
    testcase.assertEqual(cm.exception.code, "E_LC_INVALID")
    return str(cm.exception)


class BankStyle(unittest.TestCase):
    # (what the record is given, the field the error must name)
    CASES = [
        ({"amount": "USD 27.840,00", "currency": "USD"}, "amount"),
        ({"amount": "27.840,00", "currency": "USD"}, "amount"),
        ({"amount": "27,840.00", "currency": "USD"}, "amount"),
        ({"amount": "ABOUT USD 27840.00"}, "amount"),
        ({"amount": 27840.5, "currency": "USD"}, "amount"),
        ({"amount": "27840,00", "currency": "USD"}, "amount"),
        ({"amount": "27840.001", "currency": "USD"}, "amount"),
        ({"currency": "usd"}, "currency"),
        ({"currency": "US$"}, "currency"),
        ({"expiry_date": "261220"}, "expiry_date"),
        ({"latest_shipment": "261220"}, "latest_shipment"),
        ({"expiry_date": "20261220"}, "expiry_date"),
        ({"expiry_date": "20.12.2026"}, "expiry_date"),
        ({"expiry_date": "20 DEC 26"}, "expiry_date"),
        ({"latest_shipment": "2026-02-30"}, "latest_shipment"),
        ({"tolerance_percent": "+/-5 PCT"}, "tolerance_percent"),
        ({"tolerance_percent": "5%"}, "tolerance_percent"),
        ({"tolerance_percent": "5,5"}, "tolerance_percent"),
        ({"tolerance_percent": "-5"}, "tolerance_percent"),
        ({"about": "ABOUT"}, "about"),
        ({"about": "true"}, "about"),
        ({"presentation_days": "21 DAYS"}, "presentation_days"),
        ({"presentation_days": 0}, "presentation_days"),
        ({"insurance_percent": "110 PCT"}, "insurance_percent"),
        ({"partial_shipments": "NOT ALLOWED"}, "partial_shipments"),
        ({"transhipment": "PROHIBITED"}, "transhipment"),
        ({"incoterm": "CIP TASHKENT"}, "incoterm"),
        ({"incoterm": "cip"}, "incoterm"),
        ({"goods": ""}, "goods"),
        ({"documents_required": [""]}, "documents_required"),
        ({"applicant": 5}, "applicant"),
    ]

    def test_bank_style_values_refused(self):
        for data, field in self.CASES:
            with self.subTest(data=data):
                message = _refused(self, data)
                self.assertIn(field, message)
                # never a reading by guesswork: no 2,784,000,00 and no century put on a two-digit year
                for guess in ("2,784,000,00", "2784000", "2026-12-20", "1926", "2061"):
                    self.assertNotIn(guess, message)

    def test_cli_refuses_and_writes_nothing(self):
        with temp_dir() as d:
            _world(d)
            for data, field in self.CASES[:12]:
                code, out = _cli(["lc", "record", "--data", str(d), "--shipment", SID, "--file", _write(d, data)])
                self.assertEqual(code, 2, data)
                self.assertEqual(out["errors"][0]["code"], "E_LC_INVALID")
                self.assertIn(field, out["errors"][0]["message"])
            self.assertFalse((shipment.folder(d, SID) / "lc").exists())

    def test_a_field_that_is_not_an_lc_field_is_refused_not_ignored(self):
        self.assertIn("insurance_pct", _refused(self, {"insurance_pct": "110"}))

    def test_a_tag_is_two_digits_and_an_optional_letter(self):
        self.assertIn("amount", _refused(self, {"amount": {"value": "1.00", "tag": "amount"}}))
        self.assertIn("amount", _refused(self, {"amount": {"value": "1.00", "note": "x"}}))

    def test_the_record_must_be_an_object(self):
        with self.assertRaises(LcError):
            lc.read_record(["amount"])


class About(unittest.TestCase):
    def test_about_gives_ten_percent(self):
        record = lc.read_record({"about": True})
        self.assertIs(record["about"], True)
        self.assertEqual(record["tolerance_percent"], "10")

    def test_about_with_the_same_ten_is_fine(self):
        self.assertEqual(lc.read_record({"about": True, "tolerance_percent": "10.0"})["tolerance_percent"], "10")

    def test_about_with_another_tolerance_is_a_conflict(self):
        self.assertIn("tolerance_percent", _refused(self, {"about": True, "tolerance_percent": "5"}))

    def test_a_stated_tolerance_stands_without_about(self):
        record = lc.read_record({"tolerance_percent": "5", "about": False})
        self.assertEqual((record["tolerance_percent"], record["about"]), ("5", False))

    def test_no_about_no_tolerance_is_not_given(self):
        record = lc.read_record({})
        self.assertIsNone(record["tolerance_percent"])
        self.assertIsNone(record["about"])


class NotGiven(unittest.TestCase):
    def test_missing_field_not_given(self):
        data = _fixture()
        del data["insurance_percent"]
        record = lc.read_record(data)
        self.assertIsNone(record["insurance_percent"])  # not a default of 110 and not 0
        self.assertIn("insurance_percent", lc.not_given(record))

    def test_null_is_not_given_too(self):
        data = _fixture()
        data["insurance_percent"] = {"value": None, "tag": "46A"}
        self.assertIsNone(lc.read_record(data)["insurance_percent"])
        data["insurance_percent"] = None
        self.assertIsNone(lc.read_record(data)["insurance_percent"])

    def test_every_field_is_in_the_record(self):
        record = lc.read_record({})
        for field in lc.LC_FIELDS:
            self.assertIn(field, record)
            self.assertIsNone(record[field])

    def test_the_fixture_is_read_in_canonical_form(self):
        record = lc.read_record(_fixture())
        self.assertEqual((record["amount"], record["currency"], record["expiry_date"], record["latest_shipment"]),
                         ("27840.00", "USD", "2027-01-15", "2026-12-20"))
        self.assertEqual((record["presentation_days"], record["insurance_percent"], record["incoterm"]),
                         (21, "110", "CIP"))
        self.assertIs(record["partial_shipments"], False)
        self.assertEqual(record["tags"]["latest_shipment"], "44C")
        self.assertEqual(lc.amount_minor(record), 2784000)
        self.assertEqual(lc.not_given(record), ["tolerance_percent"])

    def test_an_amount_with_more_decimals_than_the_currency_is_refused(self):
        self.assertIn("amount", _refused(self, {"amount": "100.50", "currency": "JPY"}))

    def test_amount_without_currency_has_no_minor_figure(self):
        self.assertIsNone(lc.amount_minor(lc.read_record({"amount": "100.00"})))


class Saved(unittest.TestCase):
    def test_record_saved(self):
        with temp_dir() as d:
            _world(d)
            code, out = _cli(["lc", "record", "--data", str(d), "--shipment", SID, "--file", str(FIXTURE)])
            self.assertEqual(code, 0, out)
            path = shipment.folder(d, SID) / "lc" / "terms.json"
            self.assertEqual(Path(out["file"]), path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved, lc.read_record(_fixture()))
            self.assertEqual(out["record"], saved)
            self.assertEqual(lc.load_record(d, SID), saved)
            self.assertEqual(out["not_given"], ["tolerance_percent"])

    def test_a_second_record_replaces_the_first(self):
        with temp_dir() as d:
            _world(d)
            lc.save_record(d, SID, lc.read_record(_fixture()))
            lc.save_record(d, SID, lc.read_record({"amount": "10.00", "currency": "USD"}))
            record = lc.load_record(d, SID)
            self.assertEqual(record["amount"], "10.00")
            self.assertIsNone(record["expiry_date"])

    def test_load_without_a_record_is_none(self):
        with temp_dir() as d:
            _world(d)
            self.assertIsNone(lc.load_record(d, SID))

    def test_a_shipment_that_is_not_there_is_refused_and_nothing_is_made(self):
        with temp_dir() as d:
            code, out = _cli(["lc", "record", "--data", str(d), "--shipment", "NOPE", "--file", str(FIXTURE)])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_SHIPMENT_NOT_FOUND"))
            self.assertFalse((Path(d) / "shipments").exists())
            with self.assertRaises(ShipmentError):
                lc.save_record(d, "NOPE", lc.read_record({}))

    def test_a_file_that_is_not_json_is_an_input_error(self):
        with temp_dir() as d:
            _world(d)
            bad = Path(d) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            code, out = _cli(["lc", "record", "--data", str(d), "--shipment", SID, "--file", str(bad)])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))
            code, out = _cli(["lc", "record", "--data", str(d), "--shipment", SID, "--file", str(Path(d) / "none.json")])
            self.assertEqual((code, out["errors"][0]["code"]), (2, "E_INPUT_INVALID"))

    def test_the_saved_record_is_not_changed_by_a_refused_one(self):
        with temp_dir() as d:
            _world(d)
            lc.save_record(d, SID, lc.read_record(_fixture()))
            before = (shipment.folder(d, SID) / "lc" / "terms.json").read_bytes()
            code, _ = _cli(["lc", "record", "--data", str(d), "--shipment", SID,
                            "--file", _write(d, {"expiry_date": "261220"})])
            self.assertEqual(code, 2)
            self.assertEqual((shipment.folder(d, SID) / "lc" / "terms.json").read_bytes(), before)

    def test_save_does_not_trust_a_hand_made_record(self):
        with temp_dir() as d:
            _world(d)
            record = copy.deepcopy(lc.read_record(_fixture()))
            record["expiry_date"] = "261220"
            with self.assertRaises(LcError):
                lc.save_record(d, SID, record)


# 12-hex-digit hashes of 6-word windows (normalised: lower case, letters and digits only) taken every third word
# from short phrases of the ICC text. Only the hashes are kept: no ICC wording is in the repository. To add a
# phrase, hash its windows with ``_window_hashes`` and paste the digests here.
_ICC_WINDOWS = frozenset("""
016ae368083f 0322e2e3a4cf 05a029b1dcd2 0851c928c697 0c67efd5ad54 119c442f6f89 191426c03ab6
199df6fa17a8 20bb62e99b03 210a31f96cf9 227bf8a8d164 22d7f5b8da38 2842d42cc370 28ef39425872
29ec3718c5d3 2bed32968916 2c2caf86f5d2 308f0a21dbef 30d55f699741 344d1af80e66 359e3d898327
3750e960dfde 38f277a396e3 3a2023081a79 40e8ab7e7c4f 4f0cca9e874c 4f3940bc132f 50d20f33f91c
553ddee2dc0c 5ac2d603989c 5c4d011dfcdd 609eb9bdbd00 6110c2a79a0a 619945754d0c 68e4208ddd59
6ea13e3089c0 70acbb8b2a9b 74348280450b 75eef4731f88 7b6314ec0c96 7ce3c06a59a4 7e1a70bb4c6c
7e72972b041f 81f93ec54bbb 831661e908d5 86dbf12d4000 89797f7655db 8c47f5dc3e1b 8e03d8f6d3b5
8f1e7fc0f95d 909ec05479dc 975699bfbf7d 98944e23fe16 98c4ebc0d2a5 998e63aefd8a 9df18a9b490a
9ec5cd98e374 a25ea19eb969 ae684386ae86 b3217eb13a24 b510f9c2774d b596e59195fe b6f8d9c802db
b7b74a85b2b0 babc8ea51f91 bfbd2c778772 c4baf4d176c8 c66fc57ac4a8 c67d1ad24d17 c7e0723f612c
c8758dcb3b4b cba29dd1b187 d2ab011aa495 d6a5f5c09655 dd1eba9c7a2a de56de8c65c8 df583386fc3d
e147385c3a7e e29a5a6e7a13 e535728d0299 e7867f4531a7 e8490f4c983b eabf7bf9b559 f34f55404dc0
f3af106e4e47 f44e23156538 fa0afbcbeed7 faaefdd1b4de fe9e2619a718 ff03d44b943d ff78c8db05f0
""".split())
_WINDOW = 6
_MAX_WORDS_CHARS = 200


def _window_hashes(text, step=1):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {hashlib.sha256(" ".join(words[i:i + _WINDOW]).encode()).hexdigest()[:12]
            for i in range(0, len(words) - _WINDOW + 1, step)}


def _copied(text, known):
    """True when a run of at least eight words of ``text`` is one the ``known`` hashes hold."""
    return bool(_window_hashes(text) & known)


class ArticleFile(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(ARTICLES.read_text(encoding="utf-8"))

    def test_articles_have_a_cite_and_short_words(self):
        articles = lc.articles()
        self.assertEqual(articles, self.raw)
        self.assertTrue(articles)
        for key, entry in articles.items():
            self.assertEqual(sorted(entry), ["cite", "words"], key)
            self.assertTrue(entry["cite"].strip() and entry["words"].strip(), key)

    def test_cites_are_by_number_and_name_the_isbp_edition(self):
        for key, entry in lc.articles().items():
            cite = entry["cite"]
            ok = (re.fullmatch(r"UCP 600 Art\. [0-9]{1,2}(\([a-z]\))?", cite)
                  or cite.startswith("ICC Publication 821 (2023")
                  or cite.startswith("the credit's own"))
            self.assertTrue(ok, (key, cite))
        self.assertTrue(any(e["cite"].startswith("ICC Publication 821 (2023") for e in lc.articles().values()))

    def test_the_articles_the_checks_cite_are_there(self):
        keys = set(lc.articles())
        for needed in ("ucp14_c", "ucp14_d", "ucp18_a", "ucp18_b", "ucp18_c", "ucp19", "ucp20", "ucp21", "ucp22",
                       "ucp23", "ucp24", "ucp28", "ucp29", "ucp30_a", "ucp31", "lc_latest_shipment", "isbp_821"):
            self.assertIn(needed, keys)

    def test_no_ucp_text(self):
        """C15: the words are Caravan's own. Each is under 200 characters, and none holds a run of eight words that
        the kept hashes of the ICC text mark."""
        for key, entry in lc.articles().items():
            self.assertLess(len(entry["words"]), _MAX_WORDS_CHARS, key)
            self.assertFalse(_copied(entry["words"], _ICC_WINDOWS), key)
            self.assertFalse(_copied(entry["cite"], _ICC_WINDOWS), key)

    def test_the_copy_guard_catches_a_planted_run(self):
        planted = "the invoice must name the applicant exactly as the credit names it and nobody else"
        known = _window_hashes(planted, step=3)
        self.assertTrue(_copied("Caravan says: " + planted + " (a quote).", known))
        self.assertFalse(_copied("the invoice names the buyer the way the credit does", known))

    def test_the_kept_hashes_are_hashes_only(self):
        self.assertTrue(_ICC_WINDOWS)
        for digest in _ICC_WINDOWS:
            self.assertRegex(digest, r"^[0-9a-f]{12}$")

    def test_words_carry_no_legal_opinion(self):
        for key, entry in lc.articles().items():
            for bad in ("compliant", "valid"):
                self.assertNotIn(bad, entry["words"].lower(), key)


# ------------------------------------------------------------------ Task 23b: the pre-check (golden case G4)
G4 = ROOT / "tests" / "fixtures" / "global" / "lc"
DAY = "2027-01-14"
CITE_LATEST = "the credit's own latest shipment date (tag 44C)"


def _g4(d, planted=False, record=None):
    """The G4 world: the demo shipment, the demo profile, the legal invoice (or the one made out to another applicant)
    linked, and the demo LC saved."""
    _world(d)
    profile_mod.save_profile(d, demo_profile())
    shipment.link_doc(d, SID, (G4 / "invoice-other-applicant.json") if planted else (DEMO / "legal-invoice.json"))
    lc.save_record(d, SID, lc.read_record(record if record is not None else _fixture()))


def _run(d, planted=False, packing=False, as_of=DAY):
    name = "presentation-planted.json" if planted else "presentation-clean.json"
    argv = ["lc", "check", "--data", str(d), "--shipment", SID, "--presentation", str(G4 / name), "--as-of", as_of]
    if packing:
        argv += ["--packing", str(DEMO / "packing-list.json")]
    return _cli(argv)


def _discrepant(out):
    return [f for f in out["findings"] if f["result"] == "discrepancy"]


class PreCheck(unittest.TestCase):
    def test_g4_clean_no_discrepancy(self):
        for packing in (False, True):
            with temp_dir() as d:
                _g4(d)
                code, out = _run(d, packing=packing, as_of="2027-01-04")
                self.assertEqual(code, 0, out)
                self.assertEqual(_discrepant(out), [])
                self.assertEqual(out["discrepancies"], 0)
                self.assertIn("no discrepancy found in the checks Caravan ran", out["words"])
                for word in ("compliant", "complying", "will pay"):
                    self.assertNotIn(word, out["words"].lower())
                self.assertEqual(out["not_checked"], list(lc.NOT_CHECKED))
                self.assertIn("signatures", out["words"].lower())
                if not packing:  # no packing list given: the data check says so instead of passing
                    row = next(f for f in out["findings"] if f["check"] == "conflict")
                    self.assertEqual(row["result"], "not_run")
                    self.assertIn("conflict", out["not_run"])

    def test_g4_planted_exactly_four(self):
        for packing in (False, True):
            with temp_dir() as d:
                _g4(d, planted=True)
                code, out = _run(d, planted=True, packing=packing)
                self.assertEqual(code, 0, out)
                self.assertEqual(out["discrepancies"], 4, (packing, [f["check"] for f in _discrepant(out)]))
                self.assertEqual(len({f["root"] for f in _discrepant(out)}), 4)
                self.assertIn("4 discrepancies found", out["words"])
                cites = {f["cite"] for f in _discrepant(out)}
                for want in (CITE_LATEST, "UCP 600 Art. 14(c)", "UCP 600 Art. 28", "UCP 600 Art. 18(a)"):
                    self.assertIn(want, cites)
                # the window of the presentation: last day 2026-12-22 + 21 days
                period = next(f for f in out["findings"] if f["check"] == "presentation_period")
                self.assertIn("2027-01-12", period["lc_value"] + period["why"])

    def test_one_root_cause_is_counted_once(self):
        """With the packing list given, the packing list's consignee differs from the invoice's: the same other applicant
        name, so Art. 14(d) lists it but it is not a fifth discrepancy (C13)."""
        with temp_dir() as d:
            _g4(d, planted=True)
            _, plain = _run(d, planted=True)
            _, with_pack = _run(d, planted=True, packing=True)
        self.assertGreater(len(_discrepant(with_pack)), len(_discrepant(plain)))
        extra = [f for f in _discrepant(with_pack) if f["check"] == "conflict"]
        self.assertEqual([f["cite"] for f in extra], ["UCP 600 Art. 14(d)"])
        self.assertEqual(extra[0]["root"], "applicant")

    def test_missing_field_not_run(self):
        data = _fixture()
        data["insurance_percent"] = None
        with temp_dir() as d:
            _g4(d, record=data)
            _, out = _run(d, as_of="2027-01-04")
        for check in ("insurance_amount", "insurance_cover"):
            row = next(f for f in out["findings"] if f["check"] == check)
            self.assertEqual(row["result"], "not_run", check)
            self.assertIn("insurance_percent", row["why"])
        self.assertIn("insurance_amount", out["not_run"])
        self.assertIn("not run", out["words"])
        self.assertEqual(out["discrepancies"], 0)

    def test_about_tolerance_applied(self):
        record = _fixture()
        with temp_dir() as d:
            _g4(d)
            inv = docmodel.load_doc_input(DEMO / "legal-invoice.json")
            legal = dataclasses.replace(inv.legal_invoice, total_minor=3006720)  # 8 % over 27,840.00
            inv = dataclasses.replace(inv, legal_invoice=legal)
            pres = lc.read_presentation(json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8")))
            s = shipment.load(d, SID)
            prof = profile_mod.load_profile(d)

            def amount(rec):
                return next(f for f in lc.check(lc.read_record(rec), pres, inv, None, s, prof) if f.check == "amount")

            self.assertEqual(amount(record).result, "discrepancy")
            self.assertEqual(amount(record).cite, "UCP 600 Art. 18(b)")
            record["about"] = True
            self.assertEqual(amount(record).result, "passed")
            self.assertEqual(amount(record).cite, "UCP 600 Art. 30(a)")

    def test_last_check_saved(self):
        with temp_dir() as d:
            _g4(d, planted=True)
            _, out = _run(d, planted=True)
            path = shipment.folder(d, SID) / "lc" / "last-check.json"
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["as_of"], DAY)
        self.assertEqual(saved["result"], "discrepancies_found")
        self.assertEqual(saved["words"], out["words"])
        self.assertEqual(saved["discrepancies"], 4)
        self.assertIn("not_run", saved)

    def test_the_sheet_is_a_workings_sheet(self):
        with temp_dir() as d:
            _g4(d, planted=True)
            _, out = _run(d, planted=True)
            self.assertTrue((d / "workings" / ("lc-check-%s-%s.html" % (SID, DAY))).is_file())
            self.assertFalse((d / "documents").exists())
            self.assertTrue(out["sheet"]["xlsx"].endswith(".xlsx"))

    def test_no_record_no_check(self):
        with temp_dir() as d:
            _world(d)
            code, out = _run(d)
        self.assertEqual(code, 2)
        self.assertEqual(out["errors"][0]["code"], "E_LC_NO_RECORD")

    def test_a_presentation_written_a_bank_way_is_refused(self):
        for bad in ({"presented_on": "140127"}, {"insurance": {"amount": "USD 28.000,00", "currency": "USD",
                                                               "cover_from": "2026-12-15"}},
                    {"transport": {"kind": "truck", "date": "2026-12-15", "count": 1}},
                    {"extra_key": 1}):
            data = json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8"))
            data.update(bad)
            with self.assertRaises(LcError) as cm:
                lc.read_presentation(data)
            self.assertEqual(cm.exception.code, "E_PRESENTATION_INVALID", bad)

    def test_other_checks(self):
        """Partial shipments, the kind of transport document and the documents held."""
        pres = json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8"))
        pres["transport"]["count"] = 2
        pres["transport"]["kind"] = "bl"
        pres["documents_held"] = ["Commercial invoice"]
        with temp_dir() as d:
            _g4(d)
            inv = docmodel.load_doc_input(DEMO / "legal-invoice.json")
            found = {f.check + ":" + f.root: f for f in lc.check(lc.read_record(_fixture()), lc.read_presentation(pres), inv,
                                                                None, shipment.load(d, SID), profile_mod.load_profile(d))
                     if f.result == "discrepancy"}
        self.assertIn("partial:partial", found)
        self.assertEqual(found["partial:partial"].cite, "UCP 600 Art. 31")
        self.assertEqual(found["transport_kind:transport_kind"].cite, "UCP 600 Art. 20")
        self.assertEqual(sum(1 for k in found if k.startswith("documents:")), 3)


class FixRound1(unittest.TestCase):
    """Review fixes: C13 on the packing list, insurance across currencies, a scale crash, the named insurance base."""

    def _packing(self, d, edit):
        data = json.loads((DEMO / "packing-list.json").read_text(encoding="utf-8"))
        edit(data)
        return _write(d, data, "packing-edited.json")

    def test_one_wrong_figure_on_the_packing_list_counts_once(self):
        edits = {"hs": lambda x: x["lines"][0].update(hs_code="630222"),
                 "gross": lambda x: x["lines"][0].update(gross_kg="2050"),
                 "boxes": lambda x: x["lines"][1].update(boxes=41)}
        for name, edit in edits.items():
            with temp_dir() as d:
                _g4(d)
                path = self._packing(d, edit)
                code, out = _cli(["lc", "check", "--data", str(d), "--shipment", SID, "--presentation",
                                  str(G4 / "presentation-clean.json"), "--as-of", "2027-01-04", "--packing", path])
                self.assertEqual(code, 0, out)
                self.assertEqual(out["discrepancies"], 1, (name, [f["root"] for f in _discrepant(out)]))
                self.assertEqual({f["cite"] for f in _discrepant(out)}, {"UCP 600 Art. 14(d)"})

    def test_the_packing_list_is_not_compared_with_the_shipment_record(self):
        """The shipment record is not a presented document: a packing list that agrees with the invoice is clean even if
        the record's own line differs."""
        with temp_dir() as d:
            _g4(d)
            inv = docmodel.load_doc_input(DEMO / "legal-invoice.json")
            pack = docmodel.load_doc_input(DEMO / "packing-list.json")
            s = shipment.load(d, SID)
            s.lines[0] = dataclasses.replace(s.lines[0], hs_code="630222")
            found = lc.check(lc.read_record(_fixture()), lc.read_presentation(
                json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8"))), inv, pack, s,
                profile_mod.load_profile(d))
        self.assertEqual(lc.count_discrepancies(found), 0)

    def _insurance(self, record_edit=None, invoice_edit=None, pres_edit=None):
        record = _fixture()
        if record_edit:
            record_edit(record)
        with temp_dir() as d:
            _g4(d)
            inv = docmodel.load_doc_input(DEMO / "legal-invoice.json")
            if invoice_edit:
                inv = invoice_edit(inv)
            raw = json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8"))
            if pres_edit:
                pres_edit(raw)
            pres = lc.read_presentation(raw)
            found = lc.check(lc.read_record(record), pres, inv, None, shipment.load(d, SID), profile_mod.load_profile(d))
        return next(f for f in found if f.check == "insurance_amount")

    def test_insurance_across_currencies_is_not_run(self):
        def eur(record):
            record["currency"] = {"value": "EUR", "tag": "32B"}
        def eur_cover(pres):  # the cover is in the credit's currency; only the invoice differs
            pres["insurance"]["currency"] = "EUR"
        row = self._insurance(record_edit=eur, pres_edit=eur_cover)
        self.assertEqual(row.result, "not_run")
        self.assertIn("differ", row.why)
        self.assertIn("convert", row.why)

    def test_a_cover_with_too_many_decimals_is_refused_not_a_crash(self):
        data = json.loads((G4 / "presentation-clean.json").read_text(encoding="utf-8"))
        data["insurance"]["amount"] = "30624.005"
        with self.assertRaises(LcError) as cm:
            lc.read_presentation(data)
        self.assertEqual(cm.exception.code, "E_PRESENTATION_INVALID")
        self.assertIn("insurance.amount", str(cm.exception))
        with temp_dir() as d:
            _g4(d)
            code, out = _cli(["lc", "check", "--data", str(d), "--shipment", SID, "--presentation", _write(d, data, "p.json"),
                              "--as-of", "2027-01-04"])
            self.assertEqual(code, 2)
            self.assertEqual(out["errors"][0]["code"], "E_PRESENTATION_INVALID")
            self.assertFalse((shipment.folder(d, SID) / "lc" / "last-check.json").exists())

    def test_the_insurance_base_is_named(self):
        cip = self._insurance()
        self.assertIn("of the invoice total 27,840.00 USD", cip.lc_value)
        self.assertIsNone(cip.why)
        fca = self._insurance(invoice_edit=lambda inv: dataclasses.replace(inv, incoterm="FCA"))
        self.assertIn("of the invoice total 27,840.00 USD", fca.lc_value)
        self.assertIn("28(f)(ii)", fca.why)
        self.assertIn("not known", fca.why)

    def test_a_third_consignee_is_its_own_cause(self):
        """Final review M2: the invoice names the wrong applicant and the packing list a third party: two causes."""
        with temp_dir() as d:
            _g4(d, planted=True)
            path = self._packing(d, lambda x: x["buyer"].update(name="Third Party Trading LLC"))
            code, out = _cli(["lc", "check", "--data", str(d), "--shipment", SID, "--presentation",
                              str(G4 / "presentation-planted.json"), "--as-of", DAY, "--packing", path])
        self.assertEqual(code, 0, out)
        conflict = [f for f in _discrepant(out) if f["check"] == "conflict"]
        self.assertEqual([f["root"] for f in conflict], ["consignee:third party trading llc"])
        self.assertEqual(out["discrepancies"], 5)

    def test_a_new_record_drops_the_old_check(self):
        """Final review I3: a replaced LC record makes the last check stale, so it is removed: the deal page says not run
        and an amendment draft cannot quote it."""
        from caravan import deals
        with temp_dir() as d:
            _g4(d, planted=True)
            _run(d, planted=True)
            self.assertIsNotNone(lc.load_last(d, SID))
            lc.save_record(d, SID, lc.read_record(_fixture()))
            self.assertIsNone(lc.load_last(d, SID))
            self.assertFalse(lc.last_check_path(d, SID).exists())
            self.assertEqual(deals.page(d, shipment.load(d, SID), date.fromisoformat(DAY))["lc"]["state"], "not_run")

    def test_a_cover_in_another_currency_is_a_discrepancy_even_when_the_invoice_differs_too(self):
        """Final review M3: the credit in EUR, the invoice in USD and the cover in USD: the cover is not in the credit's
        currency, which is a discrepancy whatever the invoice says."""
        def eur(record):
            record["currency"] = {"value": "EUR", "tag": "32B"}
        row = self._insurance(record_edit=eur)
        self.assertEqual(row.result, "discrepancy")
        self.assertIn("credit's currency", row.why)

    def test_article_29_promises_nothing_that_does_not_run(self):
        words = lc.articles()["ucp29"]["words"].lower()
        self.assertNotIn("flags", words)
        self.assertIn("does not check", words)


if __name__ == "__main__":
    unittest.main()
