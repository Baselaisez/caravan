"""Task 34 (Plan 4B): the whole global chain on the fictional demo deal, for a TR seller and a ZZ seller, offline.

Every step runs as ``caravan_cli.py`` in a subprocess (``tests.helpers.run_cli``), in a folder named
``Çalışma Klasörü``, with sockets blocked in the child by a ``sitecustomize`` module (as in the part A chain). Every
date is given on the command line, and the children's clock moves as far as this process's does, so
``tests/test_clock_shift.py`` runs this chain a year ahead.

``ZZ`` is a user-assigned code (never a real country). Its pack is copied from the test fixtures into ``<data>/packs``.
The ZZ rate table is a CSV carrying the demo's USD and EUR quotes in TRY, so the award and landed figures equal the
TR run's (2,799,000 minor). No test here knows today's date.
"""
import json
import os
import re
import shutil
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, run_cli
from tests.test_golden_sourcing_chain import SITECUSTOMIZE, file_text, has_price

from caravan import drafts

PLUGIN = ROOT / "plugins" / "caravan"
DEMO = PLUGIN / "examples" / "demo-company"
SRC = DEMO / "sourcing"
FIX = ROOT / "tests" / "fixtures"
SETTINGS = json.loads((SRC / "request-settings.json").read_text(encoding="utf-8"))
DATES = SETTINGS["dates"]
SID = SETTINGS["shipment"]["id"]
SID_LC = "DEMO-LC"
FOLDER = "Çalışma Klasörü"
SUPPLIER_NAMES = ["Örnek Dokuma", "Deneme Tekstil", "Kurgu Ev Ürünleri", "Hayali Masa Örtüsü", "Uydurma Havlu",
                  "Sahte Pamuk"]
FORWARDER_NAMES = ["Hayali Nakliyat", "Sahte Spedisyon"]
NATIONAL_WORDS = ["MASAK", "KDV", "GİB", "TCMB", "Türkiye", "Turkish"]
INVOICE_NUMBER = {"TR": "GIB2026000000123", "ZZ": "ZZ-INV-2026-0001"}
RU_REMINDER = (drafts.MARK + "\n\nУважаемые коллеги, напоминаем об оплате остатка по счёту {inv}: {amount} USD, "
               "срок оплаты {due}. С уважением.\n")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


class Run:
    """One seller's whole chain: the folder, the environment and every step's JSON."""

    def __init__(self, tmp, seller, env):
        self.seller = seller
        self.root = Path(tmp) / seller.lower() / FOLDER
        self.data = self.root / "caravan-data"
        self.data.mkdir(parents=True)
        self.env = env
        self.steps = {}

    def step(self, name, *args, expect=0):
        r = run_cli("--data", self.data, *args, env=self.env, cwd=self.root)
        if r.code != expect or r.json is None:
            raise AssertionError("%s/%s: exit %s, stdout %s, stderr %s" % (self.seller, name, r.code, r.json,
                                                                         r.stderr[-800:]))
        self.steps[name] = r.json
        return r.json

    # -------------------------------------------------------------- the seller's own inputs
    def seller_inputs(self):
        company = read(DEMO / "company.json")
        invoice = read(DEMO / "legal-invoice.json")
        proforma = read(DEMO / "proforma.json")
        if self.seller == "ZZ":
            company.update(country="ZZ", address_lines=["Example Street 1", "Zedcity"], tax_office=None,
                           tax_id="ZZ0000000")
            company["banks"] = [dict(b, iban=None, account_number="0000123456", swift="EXMPZZ22") for b in company["banks"]]
            for doc in (invoice, proforma):
                for line in doc["lines"]:
                    line["origin"] = "ZZ"
        invoice["legal_invoice"]["number"] = INVOICE_NUMBER[self.seller]
        self.invoice_file = write(self.root / "legal-invoice.json", invoice)
        self.proforma_file = write(self.root / "proforma.json", proforma)
        write(self.data / "company.json", company)
        other = read(DEMO / "lc" / "invoice-other-applicant.json")
        other["legal_invoice"]["number"] = INVOICE_NUMBER[self.seller]
        self.other_invoice_file = write(self.root / "invoice-other-applicant.json", other)

    # -------------------------------------------------------------- the chain
    def build(self):
        d, step, data = DATES, self.step, self.data
        self.seller_inputs()
        shutil.copytree(str(PLUGIN / "packs" / "uz"), str(data / "packs" / "uz"))
        if self.seller == "ZZ":  # no CLI handle names a pack root (C12): the packs go into <data>/packs
            for code in ("zz", "zy"):
                shutil.copytree(str(FIX / "packs" / code), str(data / "packs" / code))
            self.rates = Path(step("fx", "fx", "import-csv", FIX / "global" / "zz-rates.csv", "--base", "TRY")
                              ["table_file"])
        else:
            step("fx", "fx", "import", "tcmb", SRC / "tcmb_2026-12-12.xml")
            self.rates = data / "rates" / "tcmb_2026-12-12_ForexBuying.json"
        assert self.rates.is_file(), self.rates
        later = self.root / "rates-2027.csv"  # the G2 exposure table: USD 42.5000 TRY
        later.write_text("date,currency,rate,units,source\n2027-01-19,USD,42.5000,1,Synthetic table (invented)\n",
                         encoding="utf-8")
        step("fx_g2", "fx", "import-csv", later, "--base", "TRY")
        s = SETTINGS["shipment"]
        step("shipment_new", "shipment", "new", "--id", SID, "--from-landed", DEMO / "landed-input.json", "--rule",
             s["rule"], "--place", s["place"], "--mode", s["mode"], "--currency", s["currency"], "--promised",
             s["promised"])
        for f in sorted((SRC / "contacts").glob("*.json")):
            step("contact_" + f.stem, "contacts", "add", "--file", f)
        for r in SETTINGS["rfq"]:
            sup = r["supplier"]
            step("rfq_" + sup, "rfq", "build", "--shipment", SID, "--supplier", sup, "--lines", r["lines"],
                 "--lang", "en" if self.seller == "ZZ" else "tr,en", "--needed-by", d["needed_by"], "--reply-by", d["rfq_reply_by"],
                 "--currency", r["currency"], "--date", d["date"], "--final")
            step("reply_" + sup, "rfq", "record", "--shipment", SID, "--file", SRC / "replies" / (sup + ".json"))
        common = ("--rates", self.rates, "--order-date", d["order_date"], "--as-of", d["as_of"])
        step("rfq_compare", "rfq", "compare", "--shipment", SID, *common)
        step("rfq_award", "rfq", "award", "--shipment", SID, "--choose", SETTINGS["choose"], *common)
        for f in SETTINGS["frq"]:
            fwd = f["forwarder"]
            step("frq_" + fwd, "freight", "request", "--shipment", SID, "--forwarder", fwd, "--equipment",
                 f["equipment"], "--insurance", "--reply-by", d["frq_reply_by"], "--order-date", d["order_date"],
                 "--lang", "en", "--date", d["date"], "--final")
            step("freply_" + fwd, "freight", "record", "--shipment", SID, "--file", SRC / "freight" / (fwd + ".json"))
        o = SETTINGS["other"]
        step("freight_other", "freight", "other", "--shipment", SID, "--item", o["item"], "--amount", o["amount"],
             "--currency", o["currency"], "--source", o["source"])
        step("freight_compare", "freight", "compare", "--shipment", SID, *common)
        step("freight_award", "freight", "award", "--shipment", SID, "--forwarder", SETTINGS["freight_award"], *common)
        from tests.test_golden_landed_demo import synthetic_cbu
        synthetic_cbu(self.root / "cbu.json", "UZS")
        cbu = step("fx_cbu", "fx", "import", "cbu", self.root / "cbu.json")["table_file"]
        awarded = read(data / "shipments" / SID / "landed-input.json")
        awarded["rates_file"] = Path(cbu).relative_to(data).as_posix()
        self.landed_file = write(self.root / "landed.json", awarded)
        step("landed", "cost", "landed", self.landed_file, "--today", d["as_of"])

        # the proforma, the legal invoice, payments and shipping
        step("proforma", "doc", "build", "--final", self.proforma_file)
        step("link", "shipment", "link", "--id", SID, "--doc", self.invoice_file)
        step("link_proforma", "shipment", "link", "--id", SID, "--doc", self.proforma_file)
        step("terms", "pay", "terms", "--shipment", SID, "--file", DEMO / "payments" / "terms-30-70.json")
        step("advance", "pay", "record", "--shipment", SID, "--invoice", INVOICE_NUMBER[self.seller], "--part", "1", "--on", "2026-12-08", "--amount",
             "8352.00", "--currency", "USD")
        step("log_cleared", "shipment", "log", "add", "--id", SID, "--event", "export_cleared", "--on", "2026-12-15")
        step("log_departed", "shipment", "log", "add", "--id", SID, "--event", "departed", "--on", "2026-12-15")
        step("documents", "pay", "documents", "--shipment", SID, "--on", "2026-12-17")
        step("status_g7", "pay", "status", "--shipment", SID, "--as-of", "2026-12-16")
        step("status_late", "pay", "status", "--shipment", SID, "--as-of", "2027-01-20", "--shift", "5")
        # a reminder in Russian: the fact block, then the user's text, then the check
        facts = step("facts", "draft", "facts", "--shipment", SID, "--kind", "payment_reminder", "--lang", "ru",
                     "--as-of", "2026-12-17")
        self.facts = facts
        inv = INVOICE_NUMBER[self.seller]
        self.draft_dir = data / "shipments" / SID / "drafts"
        self.draft = self.draft_dir / "payment_reminder-2026-12-17-ru.md"
        for name, amount, expect in (("draft_figure", "19 848,00", 2), ("draft_leak", "571,20", 2),
                                     ("draft_ok", "19 488,00", 0)):  # the good text is written last, and kept
            self.draft.write_text(RU_REMINDER.format(inv=inv, amount=amount, due="17.12.2026"), encoding="utf-8")
            step(name, "draft", "check", "--shipment", SID, "--file", self.draft, expect=expect)
        # the credit, the contract, the load, the rules
        step("lc_record", "lc", "record", "--shipment", SID, "--file", DEMO / "lc" / "lc-demo.json")
        step("lc_clean", "lc", "check", "--shipment", SID, "--presentation", DEMO / "lc" / "presentation-clean.json",
             "--as-of", "2027-01-04")
        step("contract", "contract", "build", "--shipment", SID, "--proforma", self.proforma_file, "--as-of",
             "2026-12-16")
        step("load", "load", "plan", "--shipment", SID, "--boxes", DEMO / "loadplan" / "boxes.json", "--pallet",
             "1200x800", "--pallet-height", "144", "--tare", "25", "--max-height", "1800", "--as-of", "2026-12-16")
        step("requirements", "requirements", "show", "--shipment", SID, "--as-of", "2026-12-16")
        step("controls", "controls", "screen", "--shipment", SID, "--as-of", "2026-12-16")
        step("deal_page", "deal", "page", "--shipment", SID, "--as-of", "2026-12-16")
        step("pipeline", "deal", "pipeline", "--as-of", "2026-12-16")
        step("status_nowarn", "pay", "status", "--shipment", SID, "--as-of", "2027-05-13")
        step("status_warn", "pay", "status", "--shipment", SID, "--as-of", "2027-05-14")
        step("balance", "pay", "record", "--shipment", SID, "--invoice", inv, "--part", "2", "--on", "2027-01-18",
             "--amount", "19463.00", "--currency", "USD", "--charges", "25.00")
        step("status_g2", "pay", "status", "--shipment", SID, "--as-of", "2027-01-20")
        # a second deal whose invoice names another applicant: the planted presentation (G4), with and without a packing list
        step("shipment_lc", "shipment", "new", "--id", SID_LC, "--from-doc", self.proforma_file, "--rule", s["rule"],
             "--place", s["place"], "--mode", s["mode"], "--currency", s["currency"], "--promised", s["promised"])
        step("link_other", "shipment", "link", "--id", SID_LC, "--doc", self.other_invoice_file)
        step("lc_record_other", "lc", "record", "--shipment", SID_LC, "--file", DEMO / "lc" / "lc-demo.json")
        planted = DEMO / "lc" / "presentation-planted.json"
        step("lc_planted", "lc", "check", "--shipment", SID_LC, "--presentation", planted, "--as-of", "2027-01-14")
        step("lc_planted_packing", "lc", "check", "--shipment", SID_LC, "--presentation", planted, "--packing",
             DEMO / "packing-list.json", "--as-of", "2027-01-14")


def codes(out, key="warnings"):
    return [w["code"] for w in out.get(key, [])]


def plain(path):
    """The text of a written file as a reader sees it: an .xlsx as the join of its parts, JSON with its escapes read."""
    path = Path(path)
    text = file_text(path)
    if path.suffix in (".html", ".xlsx"):  # the style sheet is not content (CSS has margins)
        text = re.sub(r"(?s)<style.*?</style>", "", text)
    if path.suffix in (".json", ".jsonl"):
        try:
            return "\n".join(json.dumps(json.loads(line), ensure_ascii=False) for line in text.splitlines() if line.strip())
        except ValueError:
            return text
    return text


class GoldenGlobalChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        hooks = Path(cls._tmp.name) / "hooks"
        hooks.mkdir()
        (hooks / "sitecustomize.py").write_text(SITECUSTOMIZE, encoding="utf-8")
        shift = (date.today() - date.fromtimestamp(time.time())).days  # nonzero only under test_clock_shift
        env = {"PYTHONPATH": os.pathsep.join(filter(None, [str(hooks), os.environ.get("PYTHONPATH", "")])),
               "CARAVAN_CLOCK_SHIFT_DAYS": str(shift), "PYTHONIOENCODING": "utf-8"}
        for name in ("COMTRADE_API_KEY", "CARAVAN_EU_TOKEN"):
            env.setdefault(name, "")
        cls.hooks = hooks
        cls.runs = {}
        for seller in ("TR", "ZZ"):
            cls.runs[seller] = Run(cls._tmp.name, seller, env)
            cls.runs[seller].build()

    def each(self):
        for seller, run in sorted(self.runs.items()):
            with self.subTest(seller=seller):
                yield seller, run

    # ------------------------------------------------------------------ the figures
    def test_the_hooks_loaded_and_the_chain_ran_under_the_folder(self):
        marks = (self.hooks / "loaded.txt").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(marks), sum(len(r.steps) for r in self.runs.values()))
        for seller, run in self.each():
            self.assertTrue(str(run.data).endswith(FOLDER + os.sep + "caravan-data"), run.data)
            self.assertTrue(Path(run.steps["proforma"]["files"][0]).is_file())

    def test_proforma_and_landed_cip_for_both_sellers(self):
        for seller, run in self.each():
            self.assertEqual(run.steps["landed"]["at_rule"]["CIP"], 2799000)
            html = next(Path(f) for f in run.steps["proforma"]["files"] if f.endswith(".html")).read_text(encoding="utf-8")
            self.assertIn("27,840.00", html)  # the proforma total, 2,784,000 minor
            self.assertEqual(run.steps["deal_page"]["totals"][0]["amount_minor"], 2784000)
            self.assertEqual(run.steps["status_g7"]["totals"]["USD"]["amount_minor"], 2784000)

    def test_g2_terms_ageing_and_exposure(self):
        for seller, run in self.each():
            g7 = run.steps["status_g7"]["parts"]
            self.assertEqual([p["amount_minor"] for p in g7], [835200, 1948800])  # 8,352.00 and 19,488.00
            late = run.steps["status_late"]
            part = late["parts"][1]
            self.assertEqual((part["open_minor"], part["days_late"], part["bucket"]), (1948800, 34, "31-60"))
            exp = late["exposure"]
            if seller == "TR":  # home TRY, the synthetic table USD 42.5000
                self.assertEqual((exp["home"], exp["converted_minor"]), ("TRY", 82824000))  # 828,240.00 TRY
                self.assertEqual((exp["shift_minor"], exp["plus_minor"], exp["minus_minor"]),
                                 (4141200, 86965200, 78682800))  # 5 %: 41,412.00
            else:  # the ZZ pack's own currency is USD: nothing to convert
                self.assertEqual((exp["home"], exp["converted_minor"]), ("USD", 1948800))
            final = run.steps["status_g2"]["parts"][1]  # the balance paid 19,463.00, charges 25.00
            self.assertEqual((final["received_minor"], final["open_minor"], final["overpaid_minor"]),
                             (1946300, 2500, 0))
            self.assertEqual(run.steps["status_g2"]["totals"]["USD"]["open_minor"], 2500)  # 25.00 open

    def test_g3_the_export_proceeds_deadline(self):
        want = {"TR": ("2027-06-13", 180), "ZZ": ("2027-04-14", 120)}
        for seller, run in self.each():
            row = run.steps["status_late"]["proceeds"][0]
            self.assertEqual((row["deadline"], row["days"], row["counted_from"]), want[seller] + ("export_date",))
        tr = self.runs["TR"].steps
        self.assertNotIn("W_PROCEEDS_SOON", codes(tr["status_nowarn"]))  # 2027-05-13: 31 days left
        self.assertIn("W_PROCEEDS_SOON", codes(tr["status_warn"]))  # from 2027-05-14: 30 days left

    def test_g4_the_credit_precheck(self):
        for seller, run in self.each():
            clean = run.steps["lc_clean"]
            self.assertEqual((clean["discrepancies"], clean["result"]), (0, "none_found"))
            for name in ("lc_planted", "lc_planted_packing"):  # with and without --packing
                self.assertEqual(run.steps[name]["discrepancies"], 4, name)

    def test_g5_the_reminder_check(self):
        for seller, run in self.each():
            self.assertTrue(run.steps["draft_ok"]["ok"])  # "19 488,00 USD" and "17.12.2026" pass
            self.assertEqual([i["code"] for i in run.steps["draft_figure"]["issues"]], ["E_DRAFT_FIGURE"])
            self.assertEqual([i["code"] for i in run.steps["draft_leak"]["issues"]], ["E_DRAFT_LEAK"])

    def test_g7_the_deal_page(self):
        for seller, run in self.each():
            page = run.steps["deal_page"]
            self.assertEqual((page["stage"], page["next_due"]), ("shipped", "2026-12-17"))
            self.assertEqual(page["totals"][0]["open_minor"], 1948800)  # 19,488.00 USD open at 2026-12-16
            part = run.steps["status_g7"]["parts"][1]
            self.assertEqual((part["open_minor"], part["due_date"]), (1948800, "2026-12-17"))
            pipe = run.steps["pipeline"]["rows"]
            self.assertEqual([(r["id"], r["stage"], r["next_due"]) for r in pipe], [(SID, "shipped", "2026-12-17")])

    def test_g8_the_load_plan(self):
        for seller, run in self.each():
            load = run.steps["load"]
            self.assertEqual((load["pallets"], load["cbm"], load["gross_kg"]), (14, "18.40", "4038"))
            self.assertEqual([x["pallets"] for x in load["lines"]], [8, 2, 4])
            fits = {f["equipment"]: f for f in load["fits"]}
            self.assertEqual((fits["13.6 m trailer"]["places"], fits["13.6 m trailer"]["ldm"], fits["13.6 m trailer"]["fits"]),
                             (34, "5.6", True))
            self.assertEqual((fits["20' dry"]["places"], fits["20' dry"]["fits"]), (8, False))
            self.assertEqual((fits["40' dry"]["places"], fits["40' dry"]["fits"]), (20, True))

    def test_the_contract_is_a_draft_with_blanks(self):
        for seller, run in self.each():
            self.assertIn("W_CONTRACT_BLANK", codes(run.steps["contract"]))
            for key in ("html", "xlsx"):
                self.assertTrue(Path(run.steps["contract"][key]).is_file())

    # ------------------------------------------------------------------ G1: a ZZ seller sees nothing national
    def test_g1_the_zz_run_holds_no_turkish_national_words(self):
        run = self.runs["ZZ"]
        files = [p for p in sorted(run.data.rglob("*")) if p.is_file() and "packs" not in p.relative_to(run.data).parts]
        self.assertGreater(len(files), 60)
        self.assertTrue(any(p.suffix == ".xlsx" for p in files) and any(p.suffix == ".html" for p in files))
        found = [(p.relative_to(run.data).as_posix(), w) for p in files for w in NATIONAL_WORDS if w in plain(p)]
        self.maxDiff = None
        self.assertEqual(found, [])

    def test_the_national_word_scan_has_teeth(self):
        run = self.runs["TR"]  # the TR run does carry them, so an empty ZZ result means something
        words = {w for p in run.data.rglob("*") if p.is_file() and "packs" not in p.relative_to(run.data).parts
                 for w in NATIONAL_WORDS if w in plain(p)}
        self.assertTrue({"KDV", "Türkiye"} <= words, words)

    # ------------------------------------------------------------------ confidentiality, on the files written
    def _written(self, run, *globs):
        found = []
        for g in globs:
            found += [p for p in sorted(run.data.glob(g)) if p.is_file()]
        self.assertTrue(found, globs)
        return found

    def test_buyer_facing_files_carry_no_supplier_forwarder_or_cost(self):
        reply_prices = [(57120, "TRY"), (30000, "USD"), (13000, "USD"), (90000, "USD")]  # supplier and forwarder prices
        landed = [(2799000, "USD")]  # the landed cost
        for seller, run in self.each():
            files = self._written(run, "documents/*", "shipments/*/drafts/*", "shipments/*/contract/*")
            kinds = {p.parent.name for p in files}
            self.assertEqual(kinds, {"documents", "drafts", "contract"})
            reply_ids = [p.stem for p in self._written(run, "shipments/%s/replies/*.json" % SID)]
            for p in files:
                text = plain(p)
                for name in SUPPLIER_NAMES + FORWARDER_NAMES + reply_ids + ["sup-a", "fwd-x"]:
                    self.assertNotIn(name, text, (p.name, name))
                for minor, cur in reply_prices + landed:
                    for form in drafts.leak_forms(minor, cur):
                        self.assertNotIn(form, text, (p.name, form))
                for price in ("571.20", "300.00", "130.00", "900.00", "27990.00"):
                    self.assertFalse(has_price(text, price), (p.name, price))
                self.assertNotIn("571,20", text, p.name)  # one literal check, not through engine code (C19)

    def test_no_desk_file_holds_a_margin(self):
        for seller, run in self.each():
            for p in self._written(run, "desk/*"):
                self.assertNotIn("margin", plain(p).lower(), p.name)

    def test_the_demo_folder_carries_its_inputs(self):
        for sub in ("payments", "lc", "history"):
            self.assertTrue(list((DEMO / sub).glob("*.json")), sub)
        fixture = FIX / "global" / "lc"
        for f in fixture.glob("*"):  # the one LC fixture: the demo copy equals it (C19)
            self.assertEqual((DEMO / "lc" / f.name).read_bytes(), f.read_bytes(), f.name)


if __name__ == "__main__":
    unittest.main()
