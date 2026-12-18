"""The leak-check follow-ups found after the Plan 4B fix wave (final re-review N1-N5 and O1).

The world is test_drafts' demo deal with every Plan 4B store planted (FinalReview._stores): forwarder X's export
clearance of 150.00 USD and freight total of 1,460.00 USD, a purchase net of 4,321.07 TRY, a history line cost of
5,144.33 USD, and the margins 26.09 and 17.06. None of them may reach a buyer-facing draft, in the body or in an extra."""
import json
import unittest
from pathlib import Path

from tests.helpers import ROOT, temp_dir
from tests.test_drafts import SID, FinalReview, _codes, _draft, _facts, _issues, _world

from caravan import drafts, history, shipment


def _stores(d):
    _world(d)
    FinalReview._stores(None, d)


def _leaks(text, secret, facts=()):
    return [i for i in drafts.check(_draft(text), {"facts": list(facts)}, secret) if i.code == "E_DRAFT_LEAK"]


def _fact(key, shown):
    return {"key": key, "kind": "text", "value": shown, "shown": shown}


class Base(unittest.TestCase):
    def assertOwnExtraLeaks(self, d, text, kind="payment_reminder"):
        with self.assertRaises(drafts.DraftError, msg=text) as cm:
            _facts(d, kind, "en", extra={"own_x": text})
        self.assertEqual(cm.exception.code, "E_DRAFT_LEAK", text)

    def assertOwnExtraPasses(self, d, text, kind="payment_reminder"):
        block = _facts(d, kind, "en", extra={"own_x": text})
        self.assertIn("extra:own_x", [f["key"] for f in block["facts"]])


class N1AfterANumber(Base):
    """An amount right after a year, a date or a line number is not the tail of a larger amount."""

    def test_an_amount_after_a_year_or_a_line_number_leaks(self):
        with temp_dir() as d:
            _stores(d)
            block = _facts(d, lang="en")
            for text in ("paid on 17 Dec 2026 150.00 USD", "от 17.12.2026 150,00 USD", "Line 2 150.00 USD",
                         "2026 150,00", "on 2026-12-17 150.00 USD"):
                with self.subTest(text=text):
                    self.assertOwnExtraLeaks(d, text)
                    self.assertIn("E_DRAFT_LEAK", _codes(_issues(d, _draft(text), block)))

    def test_the_tail_of_a_larger_amount_still_passes(self):
        secret = drafts.Secrets([], [(48800, "USD"), (15000, "USD")])
        for text in ("19 488,00 USD", "Остаток 19 488,00 USD.", "1 150,00 USD", "19'488.00", "1 488 USD", "12 345 488,00 USD"):
            with self.subTest(text=text):
                self.assertEqual(_leaks(text, secret), [])
        with temp_dir() as d:
            _stores(d)
            self.assertOwnExtraPasses(d, "as agreed 1 150,00 USD")


class N2ApostropheDecimals(Base):
    def test_apostrophe_grouped_decimals_leak(self):
        self.assertIn("1'460.00", drafts.leak_forms(146000, "USD"))
        with temp_dir() as d:
            _stores(d)
            for text in ("1'460.00 USD", "1'460.00", "1\u2019460.00", "5'144.33", "11'843.21 USD", "1'460.0"):
                with self.subTest(text=text):
                    self.assertOwnExtraLeaks(d, text)

    def test_a_larger_apostrophe_amount_is_not_a_leak(self):
        secret = drafts.Secrets([], [(146000, "USD")])
        for text in ("11'460.00", "21'460.00 USD", "1'460.005"):
            with self.subTest(text=text):
                self.assertEqual(_leaks(text, secret), [])


class N3PercentTheBuyerSees(Base):
    def _margin_30(self, d):
        _world(d)
        row = {"id": "H0001", "date": "2026-12-01", "buyer": None, "sku": "TC-160220", "qty": "100", "unit_price": 1000,
               "line_total": 100000, "currency": "USD", "rule": "CIP", "number": "PF-1", "doc_id": "demo-proforma",
               "cost_minor": 700, "line_cost_minor": 70000, "cancels": None}
        history.history_file(d).parent.mkdir(parents=True, exist_ok=True)
        history.history_file(d).write_text(json.dumps(row) + "\n", encoding="utf-8")

    def test_the_proforma_cover_terms_pass_with_a_margin_of_30(self):
        with temp_dir() as d:
            self._margin_30(d)
            self.assertIn("30.00", drafts.secrets(d, shipment.load(d, SID), "buyer").percents)
            block = _facts(d, "proforma_cover", "en")
            terms = next(f["shown"] for f in block["facts"] if f["key"] == "payment_terms")
            self.assertIn("30 %", terms)
            self.assertNotIn("E_DRAFT_LEAK", _codes(_issues(d, _draft("Terms: " + terms + "."), block)))
            self.assertOwnExtraPasses(d, "30 % advance as agreed", "proforma_cover")

    def test_a_shown_percent_is_not_a_margin_but_others_still_are(self):
        secret = drafts.Secrets([], [], percents=["30.00"])
        self.assertTrue(_leaks("30 % advance", secret))
        self.assertEqual(_leaks("30 % advance", secret, [_fact("payment_terms", "30 % advance, 70 % against documents")]), [])
        # an own_ extra is the user's text, not a fact the buyer sees: it never clears a margin
        self.assertTrue(_leaks("30 % advance", secret, [_fact("extra:own_x", "30 % advance")]))
        rounded = drafts.Secrets([], [], percents=["26.09"])
        seen = [_fact("payment_terms", "26 % advance, 74 % against documents")]
        self.assertEqual(_leaks("26 % advance", rounded, seen), [])
        for text in ("26.09 %", "26.1 %"):
            with self.subTest(text=text):
                self.assertTrue(_leaks(text, rounded, seen))


class N4MarginForms(Base):
    LEAKS = ("26.1 %", "26 %", "26,1%", "26.09 percent", "26 per cent", "26.09 pct", "yüzde 26,09", "Yüzde 26", "%26",
             "% 26,1", "26,09 процента", "26 процентов", "17 %", "17,1 процента", "26.090 %")
    PASS = ("margin 26.09", "26.09", "26.2 %", "25 %", "26.10 %", "126 %", "2.6 %", "yüzde 27", "26 pieces")

    def test_a_margin_rounded_or_in_words_leaks(self):
        with temp_dir() as d:
            _stores(d)
            block = _facts(d, lang="en")
            for text in self.LEAKS:
                with self.subTest(place="own extra", text=text):
                    self.assertOwnExtraLeaks(d, text)
                with self.subTest(place="body", text=text):
                    self.assertIn("E_DRAFT_LEAK", _codes(_issues(d, _draft("Note: " + text + "."), block)))
            for text in self.PASS:
                with self.subTest(place="own extra, not a margin", text=text):
                    self.assertOwnExtraPasses(d, text)
                with self.subTest(place="body, not a margin", text=text):
                    self.assertNotIn("E_DRAFT_LEAK", _codes(_issues(d, _draft("Note: " + text + "."), block)))

    def test_percent_words_live_in_data(self):
        data = json.loads((ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "draft_formats.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(sorted(data["percent_words"]), ["en", "ru", "tr"])


class N5BadHistoryLines(Base):
    def test_a_bad_history_line_blocks_the_check(self):
        good = {"id": "H0001", "date": "2026-12-01", "buyer": None, "sku": "TC-160220", "qty": "800", "unit_price": 870,
                "line_total": 696000, "currency": "USD", "rule": "CIP", "number": "PF-1", "doc_id": "demo-proforma",
                "cost_minor": 643, "line_cost_minor": 514433, "cancels": None}
        for name, text in (("only a broken line", "{\n"), ("a good row and a broken one", json.dumps(good) + "\n{\n")):
            with self.subTest(file=name):
                with temp_dir() as d:
                    _world(d)
                    history.history_file(d).parent.mkdir(parents=True, exist_ok=True)
                    history.history_file(d).write_text(text, encoding="utf-8")
                    with self.assertRaises(drafts.DraftError) as cm:
                        drafts.secrets(d, shipment.load(d, SID), "buyer")
                    self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")
                    self.assertIn(history.history_file(d).name, str(cm.exception))
                    with self.assertRaises(drafts.DraftError) as cm:
                        _facts(d, lang="en")
                    self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")

    def test_drafts_md_names_the_history_file(self):
        table = (ROOT / "plugins" / "caravan" / "skills" / "correspondence" / "references" / "drafts.md").read_text(
            encoding="utf-8")
        row = next(ln for ln in table.splitlines() if ln.startswith("| `E_DRAFT_INVALID` |"))
        self.assertIn("history.jsonl", row)


class O1CurrencyWords(Base):
    def test_a_whole_amount_with_a_currency_word_leaks(self):
        with temp_dir() as d:
            _stores(d)
            for text in ("4.321 TL", "4321 TL", "4 321 lira", "4321 Türk lirası", "4,321 Turkish lira", "1460 dollars",
                         "1460 dollar", "1460 US dollars", "1,460 Dollars", "1460 долл.", "1460 долларов", "1460 dolar"):
                with self.subTest(text=text):
                    self.assertOwnExtraLeaks(d, text)
            for text in ("1460 pcs", "1460 kg", "1460", "4321 TLX boxes"):
                with self.subTest(text=text, leak=False):
                    self.assertOwnExtraPasses(d, text)

    def test_other_currencies_words(self):
        cases = {"EUR": ("1460 euros", "1460 euro", "1460 avro", "1460 евро"),
                 "RUB": ("1460 рублей", "1460 руб.", "1460 rubles", "1460 рубля"),
                 "UZS": ("1460 сум", "1460 сумов", "1460 som")}
        for cur, texts in cases.items():
            secret = drafts.Secrets([], [(146000, cur)])
            for text in texts:
                with self.subTest(cur=cur, text=text):
                    self.assertTrue(_leaks(text, secret))
        self.assertEqual(_leaks("1460 сумки", drafts.Secrets([], [(146000, "UZS")])), [])
        self.assertEqual(_leaks("1460 somewhere", drafts.Secrets([], [(146000, "UZS")])), [])

    def test_the_words_live_in_data_with_an_en_tr_ru_shape(self):
        data = json.loads((ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "currencies.json")
                          .read_text(encoding="utf-8"))
        for cur in ("USD", "EUR", "TRY", "RUB", "UZS"):
            with self.subTest(cur=cur):
                self.assertEqual(sorted(data[cur]["everyday"]), ["en", "ru", "tr"])


class SkillText(unittest.TestCase):
    def test_the_skill_says_what_the_check_catches(self):
        text = " ".join((ROOT / "plugins" / "caravan" / "skills" / "correspondence" / "SKILL.md").read_text(
            encoding="utf-8").split())
        self.assertNotIn("a percent written with `%`)", text)
        self.assertIn("rounded", text)


# ------------------------------------------------------------------ round 2 (leak-followups-review.md)
class I1TermsPercentInEveryBuyerDraft(Base):
    """The payment-terms percents of the sale documents are seen by the buyer, whatever the draft kind shows."""

    def test_a_reminder_may_name_the_terms_percent(self):
        with temp_dir() as d:
            N3PercentTheBuyerSees._margin_30(None, d)
            self.assertIn("30.00", drafts.secrets(d, shipment.load(d, SID), "buyer").percents)
            for kind in ("payment_reminder", "shipment_advice", "document_dispatch"):
                for text in ("the 30 % advance", "30.00 % advance as agreed", "the 70 % balance"):
                    with self.subTest(kind=kind, text=text):
                        self.assertOwnExtraPasses(d, text, kind)
            block = _facts(d, "payment_reminder", "en")
            self.assertNotIn("E_DRAFT_LEAK", _codes(_issues(d, _draft("The 30 % advance was received."), block)))

    def test_a_margin_that_is_not_a_terms_percent_still_leaks(self):
        with temp_dir() as d:
            _stores(d)  # margins 17.06 and 26.09; the proforma's terms are 30 % and 70 %
            secret = drafts.secrets(d, shipment.load(d, SID), "buyer")
            self.assertEqual(sorted(secret.shown_percents), ["30", "70"])
            for text in ("26 % advance as agreed", "17 % discount next order", "26.09 %"):
                with self.subTest(text=text):
                    self.assertOwnExtraLeaks(d, text)
            self.assertOwnExtraPasses(d, "the 30 % advance and the 70 % balance")


class M1InflectedCurrencyWords(Base):
    def test_inflected_words_leak(self):
        with temp_dir() as d:
            _stores(d)
            for lang, texts in (("tr", ("1460 dolarlık", "1460 dolara", "4321 liralık", "4321 liraya", "4321 TL'lik")),
                                ("ru", ("1460 долл", "1460 долларах", "1460 долларам"))):
                for text in texts:
                    with self.subTest(lang=lang, text=text):
                        self.assertOwnExtraLeaks(d, text)
        cases = {"RUB": ("1460 рублях", "1460 рублями", "1460 руб", "1460 руб.", "1460 р."),
                 "UZS": ("1460 so'm", "1460 so\u2018m", "1460 сўм", "1460 сумах")}
        for cur, texts in cases.items():
            for text in texts:
                with self.subTest(cur=cur, text=text):
                    self.assertTrue(_leaks(text, drafts.Secrets([], [(146000, cur)])))

    def test_other_words_that_start_alike_pass(self):
        for cur, text in (("RUB", "1460 рубашек"), ("EUR", "1460 European pallets"), ("UZS", "1460 сумки"),
                          ("UZS", "1460 somewhere"), ("USD", "1460 dollhouses")):
            with self.subTest(cur=cur, text=text):
                self.assertEqual(_leaks(text, drafts.Secrets([], [(146000, cur)])), [])


class M2MorePercentForms(Base):
    def test_more_percent_forms_leak(self):
        with temp_dir() as d:
            _stores(d)
            for text in ("26 percentage points", "26.09 per-cent", "26 проценты", "26 процентам", "26,09 процентами",
                         "26 проц", "26,09 \uff05", "26.09 \u066a", "\uff0526"):
                with self.subTest(text=text):
                    self.assertOwnExtraLeaks(d, text)
            self.assertOwnExtraPasses(d, "26 процессов")

    def test_the_signs_live_in_data(self):
        data = json.loads((ROOT / "plugins" / "caravan" / "scripts" / "caravan" / "data" / "draft_formats.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(sorted(data["percent_signs"]), sorted(["%", "\uff05", "\u066a"]))


class M4HistoryLineMessage(Base):
    ROW = {"id": "H0001", "date": "2026-12-01", "buyer": None, "sku": "TC-160220", "qty": "800", "unit_price": 870,
           "line_total": 696000, "currency": "USD", "rule": "CIP", "number": "PF-1", "doc_id": "demo-proforma",
           "cost_minor": 643, "line_cost_minor": 514433, "cancels": None}

    def test_the_message_names_the_line_not_the_file(self):
        with temp_dir() as d:
            _world(d)
            history.history_file(d).parent.mkdir(parents=True, exist_ok=True)
            history.history_file(d).write_text(json.dumps(self.ROW) + "\n{\n", encoding="utf-8")
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.secrets(d, shipment.load(d, SID), "buyer")
        msg = str(cm.exception)
        self.assertEqual(cm.exception.code, "E_DRAFT_INVALID")
        self.assertIn("line 2 of history.jsonl", msg)
        self.assertIn("fix or delete that line", msg)
        self.assertIn("do not delete the file", msg)
        self.assertNotIn("fix or remove it", msg)

    def test_a_bom_is_read(self):
        with temp_dir() as d:
            _world(d)
            history.history_file(d).parent.mkdir(parents=True, exist_ok=True)
            history.history_file(d).write_text("\ufeff" + json.dumps(self.ROW) + "\n", encoding="utf-8")
            secret = drafts.secrets(d, shipment.load(d, SID), "buyer")
        self.assertIn("26.09", secret.percents)


class M5PercentMessage(Base):
    def test_the_refusal_says_the_figure_reads_as_the_margin(self):
        issues = _leaks("a 26 % share", drafts.Secrets([], [], percents=["26.09"]))
        self.assertEqual(len(issues), 1)
        self.assertIn("reads as the margin", issues[0].message)
        self.assertIn("rounded", issues[0].message)
        exact = _leaks("a 26.09 % share", drafts.Secrets([], [], percents=["26.09"]))
        self.assertIn("reads as the margin", exact[0].message)
        self.assertNotIn("rounded", exact[0].message)
        with temp_dir() as d:
            _stores(d)
            with self.assertRaises(drafts.DraftError) as cm:
                _facts(d, lang="en", extra={"own_x": "17 % discount"})
        self.assertIn("reads as the margin", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
