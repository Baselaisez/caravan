"""Touch-ups A1: a report made with --lang tr holds no English engine text.

The English the engine can put in a report lives in one catalogue, the ``msg_*`` keys of data/report_texts.json
(with the tier labels and the feasibility source labels). The check below is built from those English templates
themselves: every piece of fixed English in them (two words or more) must be absent from the Turkish Markdown, HTML
and JSON. Codes (W_/E_), proper names, list names, HS codes, dates and figures may stay.
"""
import html
import json
import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from tests import test_golden_demo_chain as chain
from tests.helpers import temp_dir
from tests.test_buyer import NAME, run_cli
from tests.test_cmd_buyer import write_index
from tests.test_report import golden_report

from caravan import cmd_buyer, msg, report

TEXTS = json.loads((Path(report.__file__).parent / "data" / "report_texts.json").read_text(encoding="utf-8"))
CATALOGUE = [k for k in TEXTS["en"] if k.startswith(("msg_", "tier_", "src_"))]
_PLACE = re.compile(r"\{\w+\}")
SAMPLE = {"date": "2026-12-10", "day": "2026-12-01", "today": "2026-12-11", "year": "2025", "hs": "630221",
          "count": "3", "days": "7", "shown": "10", "total": "25", "points": "50", "price": "5.20", "percent": "-4.10",
          "market": "5.42", "version": "2025-05", "line": "1", "rule": "CIP"}


def english_pieces():
    """Every piece of fixed English (two words or more) in the catalogue's English templates."""
    pieces = set()
    for k in CATALOGUE:
        if TEXTS["en"][k] == TEXTS["tr"][k]:
            continue
        for chunk in _PLACE.split(TEXTS["en"][k]):
            chunk = chunk.strip(" ;:,.()\"'%")
            if len(re.findall(r"[A-Za-z]{2,}", chunk)) >= 2:
                pieces.add(chunk)
    return sorted(pieces)


PIECES = english_pieces()


MACHINE = ("list_status", "tier", "national_date_text")  # machine values the checks and the feasibility buyer gate read; the pack's wording of a date line is kept in every language
# and, for the word net only: the verdict and the feasibility gates' data (cost part codes, the keys and values a
# reason was made from), and the English half of a scenario label that carries both languages
WORDS_SKIP = MACHINE + ("verdict", "verdict_basis", "reason_parts", "missing", "en")
WORDS = re.compile(r"\b(the|not(?! et)|and|is|of|with|found|checked|match|dated|screen|records|retrieved|missing|"
                   r"check this|line|cost|full|price|no)\b")  # "not etmek" (to note down) is Turkish


def strings(obj, skip=WORDS_SKIP):
    """Every text value in a report JSON (not its keys), without the values under ``skip``."""
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in skip for s in strings(v, skip)]
    if isinstance(obj, list):
        return [s for x in obj for s in strings(x, skip)]
    return [obj] if isinstance(obj, str) else []


def without_list_status(obj):
    """The report JSON without ``list_status`` and the finding tiers, whose English values are machine values."""
    if isinstance(obj, dict):
        return {k: without_list_status(v) for k, v in obj.items() if k not in MACHINE}
    if isinstance(obj, list):
        return [without_list_status(x) for x in obj]
    return obj


class Catalogue(unittest.TestCase):
    def test_pieces_were_found(self):
        self.assertGreater(len(PIECES), 60)
        self.assertIn("no match found in", PIECES)
        self.assertIn("possible match(es), check this", PIECES)

    def test_every_message_is_said_in_turkish(self):
        """Each English message, filled in, is matched to its own template and said in Turkish."""
        for k in [k for k in CATALOGUE if k.startswith("msg_")]:
            values = {name: SAMPLE.get(name, "ZZ") for name in re.findall(r"\{(\w+)\}", TEXTS["en"][k])}
            english = msg.en(k, **values)
            self.assertEqual(msg.say(english, "tr"), TEXTS["tr"][k].format(**values), k)
            self.assertEqual(msg.say(english, "en"), english, k)

    def test_values_are_said_too(self):
        self.assertEqual(msg.say("checked retrieved 2026-12-11", "tr"),
                         "kontrol edildi, liste tarihi belirtilmemiş, indirildiği gün 2026-12-11")
        self.assertEqual(msg.say("size scored the neutral 50: its figure is missing", "tr"),
                         "büyüklük faktörü nötr 50 puan aldı: rakamı eksik")

    def test_an_undated_list_says_no_date_once(self):
        """Final review M3 / Task A N-3: the undated no-match row says once that the list gives no date."""
        said = msg.say(msg.en("msg_no_match_undated", list="UK Sanctions List",
                              date=msg.en("msg_retrieved", day="2026-12-11")), "tr")
        self.assertEqual(said.count("belirtilmemiş") + said.count("tarih vermiyor"), 1, said)
        self.assertIn("içinde", said)
        self.assertIn("günden fazla önce", msg.say(msg.en("msg_screen_old", day="2026-12-01", days=7,
                                                          today="2026-12-11"), "tr"))

    def test_a_decimal_in_exponent_form_is_said_too(self):
        """Fix round 1 (M-8): str(Decimal("0.0000001")) is "1E-7"; the message is still said in Turkish."""
        english = msg.en("msg_price_note", price="1E-7", percent="-4.10", market="5.42")
        self.assertEqual(msg.say(english, "tr"), TEXTS["tr"]["msg_price_note"].format(price="1E-7", percent="-4.10",
                                                                                       market="5.42"))

    def test_the_users_own_text_is_never_touched(self):
        for text in ("checked the website", "Registered in Tashkent", "no match found in my notes", ""):
            self.assertEqual(msg.say(text, "tr"), text)


class _TurkishCheck(unittest.TestCase):
    def assertTurkish(self, out, words=False, allowed=(), json_skip=()):
        files = {Path(f).suffix: Path(f) for f in out["files"]}
        md = files[".md"].read_text(encoding="utf-8")
        page = html.unescape(files[".html"].read_text(encoding="utf-8"))
        data = json.dumps(without_list_status(json.loads(files[".json"].read_text(encoding="utf-8"))), ensure_ascii=False)
        for name, text in (("md", md), ("html", page), ("json", data)):
            left = [p for p in PIECES if p in text]
            self.assertEqual(left, [], "%s %s" % (files[".md"].name, name))
        if words:  # a second net, for English that never went through the catalogue: the Markdown and the JSON's texts
            saved = json.loads(files[".json"].read_text(encoding="utf-8"))
            for name, text in (("md", md), ("json", "\n".join(strings(saved, WORDS_SKIP + json_skip)))):
                for a in sorted(allowed, key=len, reverse=True):
                    text = text.replace(a, "")
                found = [text[max(0, m.start() - 40):m.end() + 40] for m in WORDS.finditer(text)]
                self.assertEqual(found, [], "%s %s" % (files[".md"].name, name))
        return md


class TurkishDemoChain(_TurkishCheck):
    """The demo chain of tests/test_golden_demo_chain.py, with every report in Turkish."""
    LANG = "tr"
    setUpClass = chain.GoldenDemoChainTest.__dict__["setUpClass"]
    tearDownClass = chain.GoldenDemoChainTest.__dict__["tearDownClass"]
    _run_chain = chain.GoldenDemoChainTest.__dict__["_run_chain"]
    step = chain.GoldenDemoChainTest.__dict__["step"]

    def test_market_report(self):
        md = self.assertTurkish(self.market_out)
        self.assertIn("koşullu", md)

    def test_buyer_report(self):
        md = self.assertTurkish(self.buyer_out)
        self.assertIn("içinde eşleşme bulunamadı (liste tarihi 2026-12-10)", md)
        self.assertIn("kontrol edilmedi: liste indirilmedi (kendi AB erişim kodunuz gerekir)", md)
        self.assertIn("ORTA:", md)
        self.assertIn("VERİ EKSİĞİ:", md)
        rep = json.loads(Path(self.buyer_out["files"][2]).read_text(encoding="utf-8"))
        self.assertEqual(rep["list_status"]["un"], "checked 2026-12-10")  # the machine value stays
        self.assertEqual(rep["verdict"], "proceed with checks")

    def test_feasibility_report_has_the_same_verdict_and_gates(self):
        md = self.assertTurkish(self.feas_out)
        self.assertIn("varış maliyeti girdisi demo-landed.json", md)
        self.assertIn("alıcının fiyatları buyer-prices.json", md)
        self.assertEqual(self.feas_out["verdict"], "conditional")
        self.assertEqual({k: g for k, g in self.feas_out["gates"].items()},
                         {"market": "pass", "cost_complete": "pass", "margin": "pass", "buyer": "unknown",
                          "re_export": "pass"})


FINDINGS_TR = {"verdict": "proceed", "summary": "Kurgusal alıcı.",
               "findings": [{"tier": "MEDIUM", "text": "Şirket sitesi ve fuar kaydı aynı adresi veriyor",
                             "source": "şirket sitesi", "date": "2026-12-01"}],
               "red_flags": [], "questions": [{"question": "Sahipleri kim?", "decision": "peşin ödeme istenip istenmeyeceği"}],
               "red_lines": [{"condition": "alıcı sahiplerini söylemiyor", "why": "sözleşmenin muhatabı belirsiz", "met": False}],
               "resolutions": [], "analysis": [], "recommendations": [], "limits": []}


class TurkishBuyerWithEveryStatus(_TurkishCheck):
    """A buyer report with a possible match, a stale index, a list not fetched, a list with no date of its own,
    an alias that cannot be searched, an HS code on the EU Common High Priority List, an LEI file with a note and a
    namesake warning, and a MASAK check more than 7 days old."""

    def test_buyer_report(self):
        today = date.today()
        with temp_dir() as d:
            old = (today - timedelta(days=40)).isoformat()
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya Ltd"], ["Uzbekistan"])], source_date=old)
            write_index(d, "ofac", [("X1", ["Zeytin Makina"], [])], age_hours=30)
            write_index(d, "uk", [("X2", ["Zeytin Makina"], [])], source_date=None, skipped=2)
            code, scr = run_cli("--data", str(d), "buyer", "screen", NAME, "--country", "UZ", "--aliases", "LLC",
                                "--hs", "854231")
            self.assertEqual(code, 0, scr)
            folder = Path(d) / "buyers" / Path(scr["saved"]).parent.name
            note = msg.en("msg_lei_showing_of", shown=10, total=25, note=msg.en("msg_lei_privacy"))
            (folder / "lei.json").write_text(json.dumps({
                "name": NAME, "country": "UZ", "retrieved_at": today.isoformat() + "T10:00:00Z",
                "records": [{"legal_name": NAME, "match": {"ratio": "1.00"}}], "total": 25, "credit": cmd_buyer.LEI_CREDIT,
                "result": "x", "note": note,
                "warnings": [{"code": "W_LEI_NAMESAKES", "level": "warning", "message": msg.en("msg_lei_namesakes")}]}),
                encoding="utf-8")
            checked = (today - timedelta(days=10)).isoformat()
            (Path(d) / "company.json").write_text(json.dumps({"country": "TR"}), encoding="utf-8")  # the TR pack names the list
            code, res = run_cli("--data", str(d), "buyer", "masak", NAME, "--checked-on", checked, "--result", "none",
                                "--today", today.isoformat())
            self.assertEqual(code, 0, res)
            f = Path(d) / "findings.json"
            f.write_text(json.dumps(FINDINGS_TR, ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", today.isoformat(),
                                "--lang", "tr")
            self.assertEqual(code, 0, out)
            allowed = list(cmd_buyer.LIST_NAMES.values()) + scr["credits"] + [cmd_buyer.LEI_CREDIT, NAME,
                                                                               "Vymyshlennaya Kompaniya Ltd"]
            md = self.assertTurkish(out, words=True, allowed=allowed)
            for said in ("1 olası eşleşme, kontrol edin", "kontrol edilmedi: liste dizini 24 saatten eski",
                         "kontrol edilmedi: liste indirilmedi (kendi AB erişim kodunuz gerekir)",
                         "liste tarihi belirtilmemiş, indirildiği gün", "adı olmayan 2 kayıt aranamadı",
                         "yayıncıda daha yeni bir kopya olup olmadığını kontrol edin", "diğer adı yalnızca şirket türü",
                         "AB Ortak Yüksek Öncelikli Listesi'nde", "kontrol edilmedi: elle kontrol 7 günden eski",
                         "MASAK ve Resmî Gazete kontrolünüz", "25 kayıttan 10 tanesi gösteriliyor",
                         "Ada uyan iki veya daha fazla LEI kaydı var"):
                self.assertIn(said, md)
            rep = json.loads(Path(out["files"][2]).read_text(encoding="utf-8"))
            self.assertEqual(rep["list_status"]["ofac"], "not checked: index older than 24 h")  # machine value


class TurkishBuyerOldScreen(_TurkishCheck):
    """Fix round 1 (I-1): a screen more than 7 days old; its W_SCREEN_OLD warning is kept in the report JSON."""

    def test_buyer_report(self):
        today = date.today()
        later = (today + timedelta(days=9)).isoformat()
        with temp_dir() as d:
            write_index(d, "un", [("U1", ["Vymyshlennaya Kompaniya Ltd"], ["Uzbekistan"])])
            code, scr = run_cli("--data", str(d), "buyer", "screen", NAME, "--country", "UZ")
            self.assertEqual(code, 0, scr)
            f = Path(d) / "findings.json"
            f.write_text(json.dumps(FINDINGS_TR, ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("--data", str(d), "buyer", "report", NAME, str(f), "--today", later, "--lang", "tr")
            self.assertEqual(code, 0, out)
            allowed = list(cmd_buyer.LIST_NAMES.values()) + scr["credits"] + [NAME, "Vymyshlennaya Kompaniya Ltd"]
            self.assertTurkish(out, words=True, allowed=allowed)
            rep = json.loads(Path(out["files"][2]).read_text(encoding="utf-8"))
            old = [w for w in rep["warnings"] if w["code"] == "W_SCREEN_OLD"]
            self.assertEqual(len(old), 1, rep["warnings"])
            self.assertIn("7 günden", old[0]["message"])


class TurkishFeasibilityIncomplete(_TurkishCheck):
    """Fix round 1 (I-1): a feasibility report whose cost is not complete, for the deal and for the pilot lot. The
    cost part codes and the pricing messages are said in Turkish; the gate keeps the codes as data."""

    def build(self):
        from tests.test_feasibility import GOOD, buyer, load_input, market, run as feas_run
        data, pilot = load_input(), load_input()
        data["costs"]["main_carriage"] = None
        pilot["costs"]["main_carriage"] = None
        return feas_run(data, mk=market(), by=buyer(), prices=GOOD, pilot=pilot)

    def publish(self, result, d):
        from caravan import cmd_report, feasibility
        rep = feasibility.make_report(result, "tr", "deal.json", "prices.json", "pilot.json")
        files, errs = cmd_report.publish(rep, Path(d) / "feasibility-tr.json")
        self.assertEqual(errs, [])
        return {"files": files}

    def test_missing_cost_part(self):
        result = self.build()
        self.assertEqual(result["gates"]["cost_complete"]["missing"], ["main_carriage"])  # the gate keeps the code
        with temp_dir() as d:
            out = self.publish(result, d)
            md = self.assertTurkish(out, words=True)
            page = html.unescape(Path([f for f in out["files"] if f.endswith(".html")][0]).read_text(encoding="utf-8"))
            for text in (md, page):
                self.assertNotIn("main_carriage", text)
                self.assertIn("Eksik: ana taşıma", text)

    def test_pricing_messages_without_a_part(self):
        """The error path: a cost row that names no missing part, only the messages the engine gave."""
        result = self.build()
        english = "line 1: the price could not be worked out for a reason the report does not know"
        for row in (result["scenarios"][0], result["pilot"]):
            row["missing"], row["items"] = [], [{"code": "E_X", "message": english, "line": 1}]
        with temp_dir() as d:
            # the engine result the report keeps holds the made-up message as it was given (it is no catalogue text)
            md = self.assertTurkish(self.publish(result, d), words=True, json_skip=("items",))
        self.assertNotIn(english, md)
        self.assertIn("1 maliyet sorunu", md)


class TurkishMarketWithEveryGap(_TurkishCheck):
    """The golden market screen with every market gap and warning of the catalogue added."""

    def test_market_report(self):
        _, screen = golden_report()
        keys = [k for k in CATALOGUE if k.startswith(("msg_gap_", "msg_w_"))]
        values = lambda k: {n: SAMPLE.get(n, "UZ") for n in re.findall(r"\{(\w+)\}", TEXTS["en"][k])}  # noqa: E731
        screen = dict(screen, gaps=[msg.en(k, **values(k)) for k in keys if k.startswith("msg_gap_")],
                      warnings=[{"code": "W_X", "level": "warning", "message": msg.en(k, **values(k))}
                                for k in keys if k.startswith("msg_w_")])
        screen["score"] = dict(screen["score"], user_price_note=msg.en("msg_price_note", price="5.20", percent="-4.10",
                                                                        market="5.42"))
        rep = report.market_report(screen, "tr")
        self.assertEqual(report.check(rep), [])
        from caravan import cmd_report
        with temp_dir() as d:  # through the same publish step the report command uses (fix round 1, M-6)
            files, errs = cmd_report.publish(rep, Path(d) / "m.json")
            self.assertEqual(errs, [])
            md = self.assertTurkish({"files": files})
        self.assertIn("Fiyatınız 5.20 USD/kg", md)
        self.assertIn("Eğilim tahmini yok", md)


if __name__ == "__main__":
    unittest.main()
