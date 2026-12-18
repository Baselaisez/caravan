"""Task 15 (Plan 4): the whole sourcing and logistics chain on the fictional demo company, offline, through the CLI.

Every step runs as ``caravan_cli.py`` in a subprocess (``tests.helpers.run_cli``), in a folder named
``Çalışma Klasörü`` (letters and a space that a Windows code page can mangle), with sockets blocked in the child by a
``sitecustomize`` module. Every date is given on the command line; the clock the children read is shifted by the same
number of days as this process's clock, so tests/test_clock_shift.py can run this chain a year ahead.

The figures are the golden case of the plan (worked by hand; the inputs are in examples/demo-company/sourcing/):

    line 1 bed linen 1200, supplier A: 571.20 TRY incl. 20 % VAT -> 571.20 / 1.2 = 476.00 net x 1200 = 571,200.00 TRY
           / 40.0000 = 14,280.00 USD (11.90 a piece)
    line 2 tablecloth 800, supplier D: 8.70 USD excl. VAT x 800 = 6,960.00 USD
    line 3 towel set 600, supplier E: 8.00 EUR x 600 = 4,800.00 EUR x 45.25 / 40 = 5,430.00 USD (9.05 a piece)
    freight, forwarder X (CIP): export clearance 150.00 + main carriage 1,050.00 + insurance 120.00 (insurer)
    cost to CIP: 26,670.00 + 150.00 + 1,050.00 + 120.00 = 27,990.00 USD = 2,799,000 minor units
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import ROOT, run_cli

from caravan import money

PLUGIN = ROOT / "plugins" / "caravan"
DEMO = PLUGIN / "examples" / "demo-company"
SRC = DEMO / "sourcing"
SETTINGS = json.loads((SRC / "request-settings.json").read_text(encoding="utf-8"))
DATES = SETTINGS["dates"]
SID = SETTINGS["shipment"]["id"]
FOLDER = "Çalışma Klasörü"
BUYER = "Xayoliy Savdo"
COMPANY = "Kurmaca Ev Tekstili"
BRAND_COLOUR = "6b2e4f"
SUPPLIER_NAMES = ["Örnek Dokuma", "Deneme Tekstil", "Kurgu Ev Ürünleri", "Hayali Masa Örtüsü", "Uydurma Havlu",
                  "Sahte Pamuk"]
FORWARDER_NAMES = ["Hayali Nakliyat", "Sahte Spedisyon"]
# The prices as the suppliers and forwarders wrote them, and the sale prices (the quotation at 18 %, in major units).
AS_WRITTEN = ["571.20", "11.80", "11.50", "8.40", "8.00", "300.00", "130.00", "900.00", "25.00"]
# What the buyer is charged: the proforma's prices and totals (DEMO-2 knows them), the quotation at 18 % and the
# demo buyer's own prices.
SALE_PRICES = ["11.90", "8.70", "9.05", "14280.00", "6960.00", "5430.00", "26670.00", "15.25", "11.03", "11.68",
               "18300.00", "8824.00", "7008.00", "34132.00", "15.50", "11.20"]
SID2 = "DEMO-2"  # a shipment made from the proforma: it knows the buyer and the sale prices

SITECUSTOMIZE = '''
import datetime as _dt, os, socket

with open(os.path.join(os.path.dirname(__file__), "loaded.txt"), "a") as _marker:  # proof that this hook ran
    _marker.write("x")


class _NoSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        raise RuntimeError("the demo chain must not open a network connection")


def _no_lookup(*args, **kwargs):
    raise RuntimeError("the demo chain must not open a network connection")


socket.socket = _NoSocket
socket.getaddrinfo = _no_lookup
socket.create_connection = _no_lookup
_days = int(os.environ.get("CARAVAN_CLOCK_SHIFT_DAYS", "0"))
if _days:
    _shift = _dt.timedelta(days=_days)
    _RealDT, _RealD = _dt.datetime, _dt.date

    class _FakeDateTime(_RealDT):
        @classmethod
        def now(cls, tz=None):
            return _RealDT.now(tz) + _shift

        @classmethod
        def utcnow(cls):
            return _RealDT.now(_dt.timezone.utc).replace(tzinfo=None) + _shift

    class _FakeDate(_RealD):
        @classmethod
        def today(cls):
            return cls.fromordinal((_RealD.today() + _shift).toordinal())

    _dt.datetime, _dt.date = _FakeDateTime, _FakeDate
'''


def price_pattern(price):
    """A regex for ``price`` (a decimal string such as "1050.00") in the forms the engine and the people write it:
    "1050.00", "1050.0", "1050.0000000000" (the landed input's ten places), "1050,00", "1,050.00", "1.050,00"; an amount
    that is not whole also as "571.2". An amount that is whole needs its fraction ("300.00", not "300"), or "300" would
    match any quantity. Also the minor-unit integer ("105000", "57120") when it has four digits or more. The number
    must stand alone: not inside a longer number (118.00, 571.205, 157120)."""
    d = Decimal(price)
    whole, _, frac = format(d, "f").partition(".")
    frac = frac.rstrip("0")
    forms = [whole]
    if len(whole) > 3:
        forms += ["{:,}".format(int(whole)), "{:,}".format(int(whole)).replace(",", ".")]
    tail = "[.,]" + (re.escape(frac) + "0*" if frac else "0+")
    parts = ["(?:%s)%s" % ("|".join(re.escape(f) for f in forms), tail)]
    minor = str(int(d * 100))
    if len(minor) >= 4:
        parts.append(re.escape(minor))
    return r"(?<![0-9])(?<![0-9]\.)(?:%s)(?![0-9])(?!\.[0-9])" % "|".join(parts)


def has_price(text, price):
    return re.search(price_pattern(price), text) is not None


def file_text(path):
    """The text of a file: an .xlsx is read as the join of its parts."""
    if path.suffix == ".xlsx":
        with zipfile.ZipFile(str(path)) as z:
            return "\n".join(z.read(n).decode("utf-8", "replace") for n in sorted(z.namelist()))
    return path.read_text(encoding="utf-8")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class GoldenSourcingChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.root = Path(cls._tmp.name) / FOLDER
        cls.data = cls.root / "caravan-data"
        cls.data.mkdir(parents=True)
        hooks = Path(cls._tmp.name) / "hooks"
        hooks.mkdir()
        (hooks / "sitecustomize.py").write_text(SITECUSTOMIZE, encoding="utf-8")
        shift = (date.today() - date.fromtimestamp(time.time())).days  # nonzero only under test_clock_shift
        cls.env = {"PYTHONPATH": os.pathsep.join(filter(None, [str(hooks), os.environ.get("PYTHONPATH", "")])),
                   "CARAVAN_CLOCK_SHIFT_DAYS": str(shift), "PYTHONIOENCODING": "utf-8"}
        for name in ("COMTRADE_API_KEY", "CARAVAN_EU_TOKEN"):
            cls.env.setdefault(name, "")
        cls.steps = {}
        shutil.copy(str(DEMO / "company.json"), str(cls.data / "company.json"))
        shutil.copytree(str(PLUGIN / "packs" / "uz"), str(cls.data / "packs" / "uz"))
        cls._chain()

    @classmethod
    def step(cls, name, *args, expect=0):
        r = run_cli("--data", cls.data, *args, env=cls.env, cwd=cls.root)
        if r.code != expect or r.json is None:
            raise AssertionError("%s: exit %s, stdout %s, stderr %s" % (name, r.code, r.json, r.stderr[-800:]))
        cls.steps[name] = r.json
        return r.json

    @classmethod
    def _chain(cls):
        d, step = DATES, cls.step
        step("fx", "fx", "import", "tcmb", SRC / "tcmb_2026-12-12.xml")
        cls.rates = cls.data / "rates" / "tcmb_2026-12-12_ForexBuying.json"
        assert cls.rates.is_file(), sorted(cls.data.rglob("*.json"))
        s = SETTINGS["shipment"]
        step("shipment_new", "shipment", "new", "--id", SID, "--from-landed", DEMO / "landed-input.json", "--rule",
             s["rule"], "--place", s["place"], "--mode", s["mode"], "--currency", s["currency"], "--promised",
             s["promised"])
        for f in sorted((SRC / "contacts").glob("*.json")):
            step("contact_" + f.stem, "contacts", "add", "--file", f)
        for r in SETTINGS["rfq"]:  # one final request per supplier, numbered in this order
            sup = r["supplier"]
            step("rfq_" + sup, "rfq", "build", "--shipment", SID, "--supplier", sup, "--lines", r["lines"],
                         "--lang", "tr,en", "--needed-by", d["needed_by"], "--reply-by", d["rfq_reply_by"],
                         "--currency", r["currency"], "--date", d["date"], "--final")
            step("reply_" + sup, "rfq", "record", "--shipment", SID, "--file", SRC / "replies" / (sup + ".json"))
        common = ("--rates", cls.rates, "--order-date", d["order_date"], "--as-of", d["as_of"])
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

        # The landed input the awards wrote, with the CBU table the UZ pack's duties need (as the landed demo test does).
        from tests.test_golden_landed_demo import synthetic_cbu
        synthetic_cbu(cls.root / "cbu.json", "UZS")
        cbu = step("fx_cbu", "fx", "import", "cbu", cls.root / "cbu.json")["table_file"]
        cls.awarded = read(cls.data / "shipments" / SID / "landed-input.json")
        cls.landed_file = cls._with_rates(cls.awarded, cbu, "landed.json")
        cls.original = read(DEMO / "landed-input.json")
        cls.original_file = cls._with_rates(cls.original, cbu, "original.json")
        cls.steps["landed"] = step("landed", "cost", "landed", cls.landed_file, "--today", d["as_of"])
        quote = ("--rule", "CIP", "--place", "Tashkent", "--inland", "--margin", "18", "--today", d["as_of"])
        step("quote", "cost", "quote", cls.landed_file, *quote, "--doc-id", "demo-cip")
        step("quote_original", "cost", "quote", cls.original_file, *quote, "--doc-id", "demo-original")
        step("feasibility", "feasibility", "build", "--landed", cls.landed_file, "--rule", "CIP", "--margin", "18",
             "--buyer-prices", DEMO / "feasibility" / "buyer-prices.json", "--today", d["as_of"])
        step("booking", "shipment", "booking", "--id", SID, "--order-date", d["order_date"], "--date", d["date"])
        step("cmr", "shipment", "cmr", "--id", SID, "--packing", DEMO / "packing-list.json", "--invoice",
             DEMO / "legal-invoice.json", "--place-taken-over", "Bursa", "--taken-over-on", "2027-01-03", "--date", d["date"])
        step("origin", "shipment", "origin", "--id", SID, "--packing", DEMO / "packing-list.json", "--invoice",
             DEMO / "legal-invoice.json", "--date", d["date"])
        step("log_1", "shipment", "log", "add", "--id", SID, "--event", "booked", "--on", "2026-12-16", "--ref",
             "FRQ-2026-0001")
        step("log_2", "shipment", "log", "add", "--id", SID, "--event", "picked_up", "--on", "2027-01-03", "--place",
             "Bursa")
        step("log_show", "shipment", "log", "show", "--id", SID, "--as-of", "2027-01-04")

        # A shipment that knows the buyer and the sale prices (made from the proforma): its requests must still carry
        # neither. Built last, so the numbers of DEMO-1's requests are unchanged.
        step("shipment2", "shipment", "new", "--id", SID2, "--from-doc", DEMO / "proforma.json", "--rule", s["rule"],
             "--place", s["place"], "--mode", s["mode"], "--currency", s["currency"], "--promised", s["promised"])
        step("rfq2", "rfq", "build", "--shipment", SID2, "--supplier", "sup-a", "--lines", "1,2", "--lang", "tr,en",
             "--needed-by", d["needed_by"], "--reply-by", d["rfq_reply_by"], "--currency", "TRY", "--date", d["date"],
             "--final")
        step("frq2", "freight", "request", "--shipment", SID2, "--forwarder", "fwd-x", "--equipment", "FTL",
             "--insurance", "--reply-by", d["frq_reply_by"], "--order-date", d["order_date"], "--lang", "en", "--date",
             d["date"], "--final")

    @classmethod
    def _with_rates(cls, landed, table_file, name):
        data = dict(landed)
        data["rates_file"] = Path(table_file).relative_to(cls.data).as_posix()
        path = cls.root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    # ------------------------------------------------------------------ the figures
    def test_supplier_golden_figures(self):
        lines = self.steps["rfq_award"]["award"]["lines"]
        self.assertEqual({k: v["supplier"] for k, v in lines.items()}, {"1": "sup-a", "2": "sup-d", "3": "sup-e"})
        self.assertEqual([lines[k]["total_minor"] for k in "123"], [1428000, 696000, 543000])
        self.assertEqual([lines[k]["followed_recommendation"] for k in "123"], [True, True, True])
        self.assertEqual([x["exw_line_total"] for x in self.awarded["lines"]], ["14280.00", "6960.00", "5430.00"])
        self.assertEqual([x["exw_unit_price"] for x in self.awarded["lines"]],
                         ["11.9000000000", "8.7000000000", "9.0500000000"])

    def test_freight_golden_figures(self):
        cmp = self.steps["freight_compare"]
        self.assertEqual(cmp["recommended"], "fwd-x")
        costs = self.awarded["costs"]
        self.assertEqual({k: (None if v is None else Decimal(v)) for k, v in costs.items()},
                         {"export_clearance": Decimal("150.00"), "main_carriage": Decimal("1050.00"),
                          "insurance": Decimal("120.00"), "unloading_at_destination": Decimal("60.00"),
                          "import_clearance": Decimal("200.00")})

    def test_landed_cip_total(self):
        landed = self.steps["landed"]
        self.assertEqual(landed["at_rule"]["CIP"], 2799000)
        self.assertEqual([x["goods"] for x in landed["lines"]], [1428000, 696000, 543000])

    def test_the_quotation_equals_the_original_demo(self):
        # the existing engine is the oracle: the same input (the demo's own landed input) quoted the same way
        new, old = self.steps["quote"], self.steps["quote_original"]
        self.assertEqual(new["totals"], old["totals"])
        self.assertEqual(new["totals"]["cost"], 2799000)
        key = ("no", "sku", "qty", "cost", "unit_price", "line_total")
        self.assertEqual([{k: x[k] for k in key} for x in new["lines"]], [{k: x[k] for k in key} for x in old["lines"]])
        self.assertEqual([x["unit_price"] for x in new["lines"]], [1525, 1103, 1168])

    def test_goods_agree_across_engines(self):
        # Carried from Task 2: docmodel, feasibility and pricing recompute goods as qty x unit price; landed.py takes the
        # line's exw_line_total. For the awarded lines the two must be the same figure, to the minor unit.
        for ln in self.awarded["lines"]:
            by_unit = money.line_minor(Decimal(str(ln["qty"])), Decimal(ln["exw_unit_price"]), "USD")
            by_total = money.to_minor(Decimal(ln["exw_line_total"]), "USD")
            self.assertEqual(by_unit, by_total, ln)
        landed = self.steps["landed"]["lines"]
        self.assertEqual([x["goods"] for x in landed],
                         [money.line_minor(Decimal(str(ln["qty"])), Decimal(ln["exw_unit_price"]), "USD")
                          for ln in self.awarded["lines"]])
        self.assertEqual(self.steps["quote"]["totals"]["cost"], self.steps["landed"]["at_rule"]["CIP"])  # pricing
        gates = self.steps["feasibility"]["gates"]  # feasibility, at the demo buyer's prices
        self.assertEqual((gates["cost_complete"], gates["margin"]), ("pass", "pass"))
        self.assertEqual(self.steps["feasibility"]["verdict"], "conditional")

    def test_transport_sheets_and_log(self):
        for name in ("booking", "cmr", "origin"):
            for kind in ("html", "xlsx"):
                self.assertTrue(Path(self.steps[name][kind]).is_file(), (name, kind))
            self.assertNotIn("E_TRANSPORT_MISMATCH", json.dumps(self.steps[name]))
        show = self.steps["log_show"]
        self.assertEqual([e["event"] for e in show["entries"]], ["booked", "picked_up"])
        self.assertEqual((show["latest"]["event"], show["days_since"], show["promised"]), ("picked_up", 1, "2027-01-20"))
        self.assertEqual(show["warnings"], [])

    def test_everything_was_written_under_the_turkish_folder(self):
        self.assertTrue(str(self.data).endswith(FOLDER + os.sep + "caravan-data"), self.data)
        self.assertTrue(all(FOLDER in str(p) for p in (Path(self.steps["booking"]["html"]),
                                                       Path(self.steps["rfq_sup-a"]["html"]))))

    # ------------------------------------------------------------------ confidentiality, on the files written
    def _files(self, *globs):
        found = []
        for g in globs:
            found += [p for p in sorted(self.data.glob(g)) if p.is_file()]
        self.assertTrue(found, globs)
        return found

    def _request_files(self, sid):
        return self._files("shipments/%s/sheets/rfq_*" % sid, "shipments/%s/sheets/frq_*" % sid,
                           "shipments/%s/rfq/*" % sid, "shipments/%s/frq/*" % sid)

    def test_buyer_documents_carry_no_supplier_or_forwarder_data(self):
        docs = self._files("documents/*")
        self.assertIn("quotation_demo-cip.json", [p.name for p in docs])
        names = SUPPLIER_NAMES + FORWARDER_NAMES
        reply_ids = [p.stem for p in self._files("shipments/%s/replies/*.json" % SID, "shipments/%s/freplies/*.json" % SID)]
        self.assertEqual(len(reply_ids), 8)
        for p in docs:
            text = file_text(p)
            for name in names + reply_ids + ["sup-a", "fwd-x", "draft-"]:
                self.assertNotIn(name, text, (p.name, name))
            for price in AS_WRITTEN:
                self.assertFalse(has_price(text, price), (p.name, price))

    def test_the_buyer_shipment_knows_the_buyer_and_the_prices(self):
        # without this the request scan below would have nothing secret in scope (a shipment made from a landed input has
        # no buyer and no sale price)
        s = read(self.data / "shipments" / SID2 / "shipment.json")
        self.assertEqual(s["buyer"]["name"], "Xayoliy Savdo MChJ")
        self.assertEqual(s["lines"][0]["qty"], "1200")
        self.assertEqual([Path(x).name for x in s["linked_docs"]], ["proforma.json"])  # the document that holds the prices
        self.assertTrue(has_price(file_text(Path(s["linked_docs"][0])), "11.90"))

    @staticmethod
    def leaks(files):
        """Every (file, what) where a request file holds the buyer's name or a sale price in any format."""
        found = []
        for p in files:
            text = file_text(p)
            if BUYER.lower() in text.lower():
                found.append((p.name, BUYER))
            found += [(p.name, price) for price in SALE_PRICES if has_price(text, price)]
        return found

    def test_requests_carry_no_buyer_and_no_sale_price(self):
        for sid, count in ((SID, 6 * 2 + 2 * 2 + 6 + 2), (SID2, 1 * 2 + 1 * 2 + 1 + 1)):
            requests = self._request_files(sid)
            self.assertEqual(len(requests), count, sid)
            self.assertEqual(self.leaks(requests), [], sid)
            brand = [p for p in requests if p.suffix == ".html"]
            self.assertTrue(all(COMPANY in file_text(p) for p in brand))  # the user's own brand is on a request

    def test_the_request_scan_can_fail(self):
        # RED for the scan: plant the buyer name and a sale price in copies of real request files; it must see each
        requests = self._request_files(SID2)
        html = next(p for p in requests if p.suffix == ".html" and p.name.startswith("rfq_"))
        xlsx = next(p for p in requests if p.suffix == ".xlsx")
        record = next(p for p in requests if p.suffix == ".json")
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            planted = {}
            for src, add in ((html, "<p>for %s</p>" % BUYER), (record, ', "price": 1190'), (record, ' "buyer": "%s"' % BUYER)):
                copy = work / ("%d_%s" % (len(planted), src.name))
                copy.write_text(src.read_text(encoding="utf-8") + add, encoding="utf-8")
                planted[copy.name] = copy
            self.assertEqual(self.leaks(list(planted.values())[:1]), [(next(iter(planted)), BUYER)])
            self.assertEqual([w for _, w in self.leaks(list(planted.values())[1:2])], ["11.90"])  # minor-unit 1190
            self.assertEqual([w for _, w in self.leaks(list(planted.values())[2:])], [BUYER])
            copy = work / "x.xlsx"  # a workbook holding the buyer in a cell
            with zipfile.ZipFile(str(xlsx)) as zin, zipfile.ZipFile(str(copy), "w") as zout:
                for item in zin.namelist():
                    data = zin.read(item)
                    if item.startswith("xl/worksheets/"):
                        data = data.replace(b"</sheetData>", ("<row><c t=\"inlineStr\"><is><t>%s</t></is></c></row></sheetData>"
                                                            % BUYER).encode("utf-8"), 1)
                    zout.writestr(item, data)
            self.assertEqual(self.leaks([copy]), [("x.xlsx", BUYER)])
        self.assertEqual(self.leaks(requests), [])  # the real files stay clean

    def test_comparison_and_award_sheets_only_under_workings_and_unbranded(self):
        names = ("award", "compar")
        sheets = [p for p in self.data.rglob("*") if p.is_file() and p.suffix in (".html", ".xlsx")
                  and any(n in p.name for n in names)]
        self.assertEqual(sorted(p.name for p in sheets),
                         sorted("%s_%s.%s" % (n, SID, e) for n in ("award", "comparison", "freight_award",
                                                                   "freight_comparison") for e in ("html", "xlsx")))
        for p in sheets:
            self.assertEqual(p.parent, self.data / "workings", p)
            text = file_text(p).lower()
            self.assertNotIn(COMPANY.lower(), text, p.name)
            self.assertNotIn(BRAND_COLOUR, text, p.name)
            self.assertNotIn("<img", text, p.name)  # no logo (the demo company has none; an .xlsx logo would be a media part)

    def test_no_sheet_for_other_people_carries_a_supplier_price(self):
        for name in ("booking", "cmr", "origin"):
            for kind in ("html", "xlsx"):
                text = file_text(Path(self.steps[name][kind]))
                for price in AS_WRITTEN:
                    self.assertFalse(has_price(text, price), (name, kind, price))

    # ------------------------------------------------------------------ the test setup itself
    def test_the_knock_outs_of_the_golden_case(self):
        by = {(no, c["supplier_id"]): c for no, line in self.steps["rfq_compare"]["lines"].items()
              for c in line["candidates"]}
        self.assertEqual({k: v["status"] for k, v in by.items()},
                         {("1", "sup-a"): "comparable", ("1", "sup-b"): "not_comparable", ("1", "sup-c"): "knocked_out",
                          ("2", "sup-d"): "comparable", ("2", "sup-a"): "knocked_out",
                          ("3", "sup-e"): "comparable", ("3", "sup-f"): "not_comparable"})
        self.assertEqual(by[("1", "sup-b")]["reasons"], ["place differs, no haulage"])
        self.assertEqual(by[("1", "sup-c")]["reasons"], ["MOQ 1500 is above the quantity 1200"])
        self.assertEqual(by[("2", "sup-a")]["reasons"], ["ready 2027-01-28 is after the needed-by date 2027-01-05"])
        self.assertEqual(by[("3", "sup-f")]["reasons"], ["VAT status unknown"])
        self.assertEqual([by[k]["total_minor"] for k in (("1", "sup-a"), ("2", "sup-d"), ("3", "sup-e"))],
                         [1428000, 696000, 543000])
        fwd = {c["forwarder_id"]: c for c in self.steps["freight_compare"]["candidates"]}
        self.assertEqual((fwd["fwd-x"]["status"], fwd["fwd-x"]["seller_total_minor"]), ("comparable", 132000))
        self.assertEqual((fwd["fwd-y"]["status"], fwd["fwd-y"]["seller_total_minor"], fwd["fwd-y"]["arrival"]),
                         ("knocked_out", 128519, "2027-01-21"))
        self.assertEqual(fwd["fwd-y"]["unplaced"], ["customs escort"])
        self.assertIn("arrives 2027-01-21, after the promised delivery date 2027-01-20", fwd["fwd-y"]["reasons"][0])

    def test_the_feasibility_cost_is_the_landed_cost(self):
        report = read(next(p for p in self.steps["feasibility"]["files"] if p.endswith(".json")))
        self.assertEqual(report["feasibility"]["worked_back"]["cost"], 2799000)
        self.assertEqual(report["feasibility"]["scenarios"][0]["cost"], 2799000)

    def test_the_test_hooks_loaded(self):
        # the sitecustomize ran in every child (it writes one mark per interpreter start), blocks sockets and moves the clock
        marks = (Path(self._tmp.name) / "hooks" / "loaded.txt").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(marks), len(self.steps))
        import subprocess
        probe = ("import datetime, socket\nprint(datetime.date.today().isoformat())\n"
                 "try:\n    socket.socket()\nexcept RuntimeError as e:\n    print('blocked')\n"
                 "print(type(datetime.date.today()).__name__)\n")
        out = subprocess.run([sys.executable, "-c", probe], env=dict(os.environ, **self.env), capture_output=True,
                             text=True, encoding="utf-8").stdout.split()
        self.assertEqual(out[1], "blocked")
        self.assertEqual(out[0], date.today().isoformat())  # the child's clock moves as far as this process's does


class PriceMatcher(unittest.TestCase):
    def test_every_format_the_engine_or_a_supplier_writes_is_caught(self):
        for text in ("571.20", "571.2", "571.2000000000", "571,20", "571,2", "57120", "EUR 571.20 incl.",
                     '{"unit_price": "571.2000000000"}', "[8.00,571.20,9]", "571.20 TRY"):
            self.assertTrue(has_price(text, "571.20"), text)
        for text in ("1050.00", "1,050.00", "1.050,00", "1050,00", "1050.0", "1050.0000000000", "105000"):
            self.assertTrue(has_price(text, "1050.00"), text)
        for text in ("300.00", "300,00", "300.0", "30000"):
            self.assertTrue(has_price(text, "300.00"), text)

    def test_other_numbers_are_not_caught(self):
        for text in ("1571.20", "571.205", "157120", "5712", "571", "page 57", "2026-12-14", "1200 pcs", "571.20.5"):
            self.assertFalse(has_price(text, "571.20"), text)
        for text in ("300", "300 pcs", "3000", "300.5", "1300.00"):
            self.assertFalse(has_price(text, "300.00"), text)
        self.assertFalse(has_price("quantity 800", "8.00"))  # a whole amount needs its fraction; "800" is too short to be a minor


if __name__ == "__main__":
    unittest.main()
