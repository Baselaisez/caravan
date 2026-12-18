"""Task 16a: the seller side. The origin pack, not the engine, names the national list a buyer is checked against."""
import contextlib
import io
import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from tests.helpers import ROOT, temp_dir

from caravan import buyer, cli, feasibility, msg, names, packs, report, seller
from caravan.cliutil import _Blocked

NAME = "Vymyshlennaya Kompaniya MChJ"
FOLDER = names.folder(NAME)
DAY = "2026-12-17"  # the fixed day of the snapshot; no test here depends on the real date
BEFORE = ROOT / "tests" / "fixtures" / "neutrality" / "tr_before"


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([str(a) for a in args])
    return code, json.loads(out.getvalue())


def day_before(n):
    return (date.fromisoformat(DAY) - timedelta(days=n)).isoformat()


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def screen_rows(day=DAY):
    """The four screened lists as `buyer screen` leaves them, with the dates fixed."""
    names_ = {"un": "UN Security Council list", "ofac": "OFAC SDN list", "eu": "EU consolidated list",
              "uk": "UK sanctions list"}
    return [{"list": k, "list_name": v, "status": "checked " + day, "hits": [], "retrieved_at": day + "T08:00:00Z",
             "source_date": day, "result": "no possible match in the list of " + day}
            for k, v in names_.items()]


def buyer_folder(data, day=DAY):
    """A buyer folder as the earlier commands leave it: a screen and a LEI file, every date fixed."""
    folder = Path(data) / "buyers" / FOLDER
    write_json(folder / "screen.json", {"name": NAME, "key": "x", "country": "UZ", "aliases": [],
                                        "screened_at": day + "T09:00:00Z", "screened_on": day,
                                        "lists": screen_rows(day), "warnings": [], "namesake_warning": False})
    write_json(folder / "lei.json", {"name": NAME, "country": "UZ", "retrieved_at": day + "T10:00:00Z",
                                     "records": [], "total": 0, "credit": "LEI data: GLEIF, CC0", "warnings": [],
                                     "result": "no LEI found (many small firms have none)"})
    return folder


def findings_file(data, **over):
    base = {"verdict": "proceed", "findings": [{"tier": "MEDIUM", "text": "Trades under this name since 2019",
                                                "source": "company website", "date": DAY}],
            "red_flags": [], "questions": [], "red_lines": [], "resolutions": []}
    base.update(over)
    path = Path(data) / "findings.json"
    write_json(path, base)
    return path


def set_country(data, country):
    write_json(Path(data) / "company.json", {"country": country})


def masak_check(data, result="none", day=DAY, note=""):
    code, res = run_cli("--data", data, "buyer", "masak", NAME, "--checked-on", day, "--result", result,
                        "--today", DAY, *(["--note", note] if note else []))
    assert code == 0, res
    return res


def tr_buyer_report(data):
    """The buyer report for a Turkish seller with one `buyer masak` check: the Step 0 fixture, built the same way
    before and after the rename."""
    buyer_folder(data)
    set_country(data, "TR")
    masak_check(data, "none", note="looked at both lists")
    return buyer.assemble(Path(data), FOLDER, findings_file(data), today=date.fromisoformat(DAY))


def write_origin_pack(data, cc="ZZ", national=None, lang="en"):
    """A fictional origin pack in <data>/packs/<cc>/ whose texts.json holds only `national_lists` (when given)."""
    folder = Path(data) / "packs" / cc.lower()
    files = {"texts.json": {"source": "Test source", "checked_on": "2026-12-01"}}
    write_json(folder / "pack.json", {"country": cc, "name": "Zedland (test fixture)", "roles": ["origin"],
                                      "version": "test-1", "currency": "USD", "fx_source": "ecb",
                                      "languages": [lang], "files": files})
    texts = {}
    if national is not None:
        texts["national_lists"] = national
    write_json(folder / "texts.json", texts)
    return folder


TR_DATE_TEXT = {
    "en": "The MASAK check behind the buyer check is dated {date}, not within the 7 days before today; check the lists again.",
    "tr": "Al\u0131c\u0131 kontrol\u00fcn\u00fcn dayand\u0131\u011f\u0131 MASAK kontrol\u00fc {date} tarihli, bug\u00fcnden \u00f6nceki 7 g\u00fcn\u00fcn i\u00e7inde de\u011fil; listeleri yeniden kontrol edin.",
    "ru": "\u041f\u0440\u043e\u0432\u0435\u0440\u043a\u0430 MASAK, \u043d\u0430 \u043a\u043e\u0442\u043e\u0440\u043e\u0439 \u043e\u0441\u043d\u043e\u0432\u0430\u043d\u0430 \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0430 \u043f\u043e\u043a\u0443\u043f\u0430\u0442\u0435\u043b\u044f, \u043e\u0442 {date} \u043d\u0435 \u0443\u043a\u043b\u0430\u0434\u044b\u0432\u0430\u0435\u0442\u0441\u044f \u0432 7 \u0434\u043d\u0435\u0439 \u0434\u043e \u0441\u0435\u0433\u043e\u0434\u043d\u044f\u0448\u043d\u0435\u0433\u043e \u0434\u043d\u044f; \u043f\u0440\u043e\u0432\u0435\u0440\u044c\u0442\u0435 \u0441\u043f\u0438\u0441\u043a\u0438 \u0437\u0430\u043d\u043e\u0432\u043e."}

ZZ_LIST = {"key": "zz-assets", "name": {"en": "ZZ asset list"}, "links": ["https://example.invalid/zz-assets"],
           "text": {"en": "You checked the ZZ asset list by hand (latest check {date}); Caravan did not read it and "
                          "does not check it. This only records that you did."}}


def zz_national(*lists):
    return {"lists": list(lists) or [ZZ_LIST], "source": "Test source", "checked_on": "2026-12-01"}


def national(data, list_name, result="none", day=DAY):
    return run_cli("--data", data, "buyer", "national", NAME, "--list", list_name, "--checked-on", day,
                   "--result", result, "--today", DAY)


def report_of(data, **over):
    return buyer.assemble(Path(data), FOLDER, findings_file(data, **over), today=date.fromisoformat(DAY))


class NationalListFromPackTests(unittest.TestCase):
    def test_zz_list_from_pack(self):
        with temp_dir() as d:
            buyer_folder(d)
            set_country(d, "ZZ")
            write_origin_pack(d, national=zz_national())
            code, res = national(d, "zz-assets")
            self.assertEqual(code, 0, res)
            self.assertIn("ZZ asset list", res["statement"])
            self.assertIn(DAY, res["statement"])
            self.assertEqual(res["links"], ["https://example.invalid/zz-assets"])
            self.assertTrue(res["saved"].endswith("national.json"))
            rep = report_of(d)
            self.assertEqual(rep["list_status"]["national"], "checked " + DAY)
            self.assertEqual(rep["national_list"], "ZZ asset list")
            self.assertEqual(rep["verdict"], "proceed")
            self.assertNotIn("masak", json.dumps(rep, ensure_ascii=False).lower())

    def test_unknown_seller_names_list(self):
        with temp_dir() as d:
            buyer_folder(d)  # no company.json: the seller's country is not known
            rep = report_of(d)
            self.assertEqual(rep["list_status"]["national"], msg.en("msg_national_missing"))
            self.assertNotIn("masak", json.dumps(rep, ensure_ascii=False).lower())
            self.assertEqual(rep["verdict"], "proceed with checks")
            # the user names the list; in generic mode the name is the key
            self.assertEqual(national(d, "Some national list")[0], 0)
            rep = report_of(d)
            self.assertEqual((rep["list_status"]["national"], rep["national_list"]), ("checked " + DAY, "Some national list"))
            self.assertEqual(rep["verdict"], "proceed")

    def test_masak_alias_and_old_file(self):
        with temp_dir() as d:
            folder = buyer_folder(d)
            set_country(d, "TR")
            res = masak_check(d, "none")  # the alias still records
            self.assertTrue(res["saved"].endswith("national.json"), res["saved"])
            self.assertEqual(report_of(d)["list_status"]["national"], "checked " + DAY)
            (folder / "national.json").unlink()
            # an old masak.json is the TR pack's `masak` list, in any of its forms
            write_json(folder / "masak.json", {"name": NAME, "checked_on": DAY, "result": "none", "note": "",
                                               "recorded_at": DAY + "T09:00:00Z"})
            rep = report_of(d)
            self.assertEqual(rep["list_status"]["national"], "checked " + DAY)
            self.assertEqual(rep["national_list"], "MASAK and Resmî Gazete lists")
            sources = [f.get("source") for s in rep["sections"] for f in s["items"]]
            self.assertIn("MASAK and Resmî Gazete lists, checked by hand", sources)
            # and a new check joins it as one list
            masak_check(d, "possible", day=DAY)
            self.assertEqual([u["list"] for u in report_of(d)["unresolved"]], ["national"])

    def test_tr_buyer_report_renamed(self):
        """The Step 0 report, after the key renames only, is today's output: the displayed text is not changed."""
        before = json.loads((BEFORE / "buyer_report.json").read_text(encoding="utf-8"))
        # the rename map of Task 16a (each entry is also in the commit message)
        before["list_status"]["national"] = before["list_status"].pop("masak")
        before["national_list"] = "MASAK and Resm\u00ee Gazete lists"  # added: the list the pack names
        before["national_date_text"] = {k: v for k, v in TR_DATE_TEXT.items()}  # added: the pack's wording of a date line
        with temp_dir() as d:
            after = json.loads(json.dumps(tr_buyer_report(d), ensure_ascii=False))
        self.assertEqual(after, before)

    def test_pack_without_display_texts_gets_the_generic_wording(self):
        with temp_dir() as d:
            buyer_folder(d)
            set_country(d, "ZZ")
            write_origin_pack(d, national=zz_national())
            rep = report_of(d)  # nothing recorded yet
            self.assertEqual(rep["list_status"]["national"], "not checked: no national-list check recorded")
            code, res = national(d, "zz-assets", result="possible")
            self.assertEqual(code, 0, res)
            self.assertEqual(res["warnings"][0]["message"], "you found a possible match on ZZ asset list: do not proceed "
                             "with this buyer until it is resolved. This is not legal advice; ask your lawyer.")
            rep = report_of(d)
            self.assertIn("Possible match on ZZ asset list (ref zz-assets %s). Unresolved." % DAY,
                          [f["text"] for f in rep["sections"][1]["items"]])
            national(d, "zz-assets", result="none", day="2026-12-18") if False else None
            rep = report_of(d, resolutions=[{"list": "zz", "ref": "x", "resolution": "r", "source": "s", "date": DAY}])
            unmatched = [w["message"] for w in rep["warnings"] if w["code"] == "W_RESOLUTION_UNMATCHED"]
            self.assertIn("(un, ofac, eu, uk or national)", unmatched[0])

    def test_pack_display_texts_replace_the_generic_ones(self):
        own = dict(ZZ_LIST, texts={"national_none": {"en": "ZZ own: no match on {list}, {date}.", "tr": "t {list} {date}",
                                                     "ru": "r {list} {date}"},
                                   "possible_warning": {"en": "ZZ own warning for {list}", "tr": "t", "ru": "r"}})
        with temp_dir() as d:
            buyer_folder(d)
            set_country(d, "ZZ")
            write_origin_pack(d, national=zz_national(own))
            self.assertEqual(national(d, "zz-assets", result="possible")[1]["warnings"][0]["message"],
                             "ZZ own warning for ZZ asset list")
        with temp_dir() as d:
            buyer_folder(d)
            set_country(d, "ZZ")
            write_origin_pack(d, national=zz_national(own))
            national(d, "zz-assets", result="none", day=DAY)
            texts_ = [f["text"] for f in report_of(d)["sections"][1]["items"]]
            self.assertIn("ZZ own: no match on ZZ asset list, %s." % DAY, texts_)

    def test_a_bad_display_text_is_refused_naming_the_key(self):
        ok = {"en": "a {list}", "tr": "b {list}", "ru": "c {list}"}
        bad = [{"colour": ok}, {"national_none": {"en": "a", "tr": "b"}},  # no ru
               {"national_none": dict(ok, de="d")}, {"national_none": dict(ok, ru="")},
               {"national_none": dict(ok, ru="c {nothing}")}, {"msg_national_missing": dict(ok, en="a {list}")},
               {"national_none": "text"}]
        for texts_ in bad:
            with self.subTest(texts_), temp_dir() as d:
                folder = write_origin_pack(d, national=zz_national(dict(ZZ_LIST, texts=texts_)))
                issues = packs.validate_pack(folder)
                self.assertEqual({i.code for i in issues}, {"E_PACK_INVALID"})
                self.assertIn("national_lists", issues[0].message)

    def stale_gate(self, d, country):
        """A report built on DAY from a check made six days earlier, met by feasibility three days later: the report and
        the screen are still in their week, the check is not."""
        buyer_folder(d)
        set_country(d, country)
        run_cli("--data", d, "buyer", "national", NAME, "--list", "masak" if country == "TR" else "zz-assets",
                "--checked-on", day_before(6), "--result", "none", "--today", DAY)
        rep = json.loads(json.dumps(report_of(d)))
        return rep, feasibility._buyer_gate(rep, date.fromisoformat(DAY) + timedelta(days=3), "UZ")

    def test_tr_stale_feasibility_line_equals_the_old_one(self):
        with temp_dir() as d:
            rep, gate = self.stale_gate(d, "TR")
            old = "The MASAK check behind the buyer check is dated %s, not within the 7 days before today; check the lists again." % day_before(6)
            self.assertEqual(gate["reason"], old)
            self.assertEqual(feasibility.reason_text(gate, "tr"),
                             "Al\u0131c\u0131 kontrol\u00fcn\u00fcn dayand\u0131\u011f\u0131 MASAK kontrol\u00fc %s tarihli, bug\u00fcnden \u00f6nceki 7 g\u00fcn\u00fcn i\u00e7inde de\u011fil; listeleri yeniden kontrol edin." % day_before(6))
            # the report carries the wording, so the gate needs no pack
            self.assertEqual(rep["national_date_text"], TR_DATE_TEXT)

    def test_pack_without_date_text_gets_the_generic_stale_line(self):
        with temp_dir() as d:
            write_origin_pack(d, national=zz_national())
            rep, gate = self.stale_gate(d, "ZZ")
            self.assertNotIn("national_date_text", rep)
            self.assertEqual(gate["reason"], "The national-list check behind the buyer check is dated %s, not within the "
                             "7 days before today; check the list again." % day_before(6))

    def test_old_report_masak_key(self):
        """A buyer report stored before Plan 4B keeps `list_status.masak`; the feasibility buyer gate still takes it."""
        old = json.loads((BEFORE / "buyer_report.json").read_text(encoding="utf-8"))
        self.assertIn("masak", old["list_status"])
        self.assertEqual(report.check(old), [])
        gate = feasibility._buyer_gate(old, date.fromisoformat(DAY), "UZ")
        self.assertEqual(gate["status"], "pass", gate)


class SellerModuleTests(unittest.TestCase):
    def test_country_keeps_a_user_assigned_code(self):
        with temp_dir() as d:
            set_country(d, "ZZ")
            self.assertEqual(seller.country(d), ("ZZ", "ZZ"))
            set_country(d, "Türkiye")
            self.assertEqual(seller.country(d), ("TR", "Türkiye"))
        with temp_dir() as d:
            self.assertEqual(seller.country(d), (None, None))

    def test_no_pack_is_generic_mode(self):
        with temp_dir() as d:
            self.assertIsNone(seller.origin_pack(d))
            set_country(d, "ZZ")
            self.assertIsNone(seller.origin_pack(d))  # a country without a pack
            self.assertEqual(seller.national_lists(None), [])
            self.assertIsNone(seller.find_list(None, "anything"))

    def test_find_list_by_key_then_name(self):
        with temp_dir() as d:
            set_country(d, "ZZ")
            write_origin_pack(d, national=zz_national())
            pack = seller.origin_pack(d)
            (one,) = seller.national_lists(pack)
            self.assertEqual((one.key, one.name["en"], one.to_confirm), ("zz-assets", "ZZ asset list", False))
            self.assertIs(seller.find_list(pack, "ZZ-Assets").key, one.key)
            self.assertEqual(seller.find_list(pack, " zz  ASSET list ").key, "zz-assets")
            self.assertIsNone(seller.find_list(pack, "BIS Entity List"))

    def test_the_tr_pack_names_masak(self):
        with temp_dir() as d:
            set_country(d, "TR")
            (one,) = seller.national_lists(seller.origin_pack(d))
            self.assertEqual(one.key, "masak")
            self.assertEqual(one.name["en"], "MASAK and Resmî Gazete lists")
            self.assertEqual(len(one.links), 2)

    def test_a_bad_national_lists_entry_is_refused_naming_the_key(self):
        bad = [{"lists": "zz-assets", "source": "s", "checked_on": "2026-12-01"},
               zz_national({"key": "k", "name": {"en": "N"}, "links": "https://x.invalid", "text": {"en": "t"}}),
               zz_national({"key": "k", "name": {"en": "N"}, "links": [], "text": {"en": "t"}, "colour": "red"}),
               zz_national(dict(ZZ_LIST), dict(ZZ_LIST))]  # the same key twice
        for entry in bad:
            with self.subTest(entry), temp_dir() as d:
                folder = write_origin_pack(d, national=entry)
                issues = packs.validate_pack(folder)
                self.assertEqual({i.code for i in issues}, {"E_PACK_INVALID"})
                self.assertIn("national_lists", issues[0].message)

    def test_a_broken_origin_pack_blocks_the_report(self):
        with temp_dir() as d:
            buyer_folder(d)
            set_country(d, "ZZ")
            write_origin_pack(d, national={"lists": 3, "source": "s", "checked_on": "2026-12-01"})
            with self.assertRaises(_Blocked) as ctx:
                report_of(d)
            self.assertEqual(ctx.exception.issue.code, "E_PACK_INVALID")


ZZ_NOTES = {"notes": [{"key": "zz-export", "text": {"en": "ZZ export note", "ru": "\u0417\u0430\u043c\u0435\u0442\u043a\u0430 ZZ"},
                       "code": "ZZ-7"},
                      {"key": "zz-second", "text": {"en": "Second ZZ note"}}],
            "source": "Test source", "checked_on": "2026-12-01"}
DEMO_DIR = ROOT / "plugins" / "caravan" / "examples" / "demo-company"


def zz_seller(data, **texts):
    """A seller in ZZ (the demo company's profile with country ZZ); with `texts`, also a ZZ origin pack in
    <data>/packs/zz holding those texts.json entries (languages ru, then en)."""
    profile = json.loads((DEMO_DIR / "company.json").read_text(encoding="utf-8"))
    profile["country"] = "ZZ"
    write_json(Path(data) / "company.json", profile)
    if texts:
        folder = write_origin_pack(data, lang="ru")
        pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
        pack["languages"] = ["ru", "en"]
        write_json(folder / "pack.json", pack)
        write_json(folder / "texts.json", texts)


class OriginNoteTests(unittest.TestCase):
    def build_invoice_data(self, data):
        doc = json.loads((DEMO_DIR / "proforma.json").read_text(encoding="utf-8"))
        doc["kind"] = "invoice_data"
        inp = Path(data).parent / "input.json"
        write_json(inp, doc)
        return run_cli("--data", data, "doc", "build", inp)

    def test_invoice_note_any_origin(self):
        from caravan.readback import read_html
        with temp_dir() as tmp:
            data = tmp / "caravan-data"
            zz_seller(data, invoice_notes=ZZ_NOTES)
            code, res = self.build_invoice_data(data)
            self.assertEqual(code, 0, res)
            html = Path(res["files"][0]).read_text(encoding="utf-8")
            v = read_html(html)
            # the pack's first language (ru) where a note has a text in it, else English
            self.assertEqual((v["origin-note-1"], v["origin-note-code-1"]), ("\u0417\u0430\u043c\u0435\u0442\u043a\u0430 ZZ", "ZZ-7"))
            self.assertEqual(v["origin-note-2"], "Second ZZ note")
            self.assertNotIn("origin-note-code-2", v)
            self.assertEqual(res["readback"], "ok")
            self.assertIn('<div class="origin-note">', html)

    def test_no_note_in_generic_mode(self):
        with temp_dir() as tmp:
            data = tmp / "caravan-data"
            zz_seller(data)  # country ZZ and no ZZ pack anywhere: generic origin mode
            code, res = self.build_invoice_data(data)
            self.assertEqual(code, 0, res)
            self.assertNotIn('data-k="origin-note', Path(res["files"][0]).read_text(encoding="utf-8"))
            self.assertNotIn("W_PACK_TEXT_MISSING", [w["code"] for w in res["warnings"]])
            self.assertEqual(seller.invoice_notes(None, date.fromisoformat(DAY)), ([], []))
            self.assertIsNone(seller.declaration_note(None))

    def test_a_pack_with_no_notes_row_says_nothing_is_recorded(self):
        with temp_dir() as d:
            zz_seller(d, export_declaration_note={"text": {"en": "the ZZ export declaration"},
                                                  "source": "Test source", "checked_on": "2026-12-01"})
            notes, warnings = seller.invoice_notes(seller.origin_pack(d), date.fromisoformat(DAY))
            self.assertEqual(notes, [])
            self.assertEqual([(w.code, w.severity) for w in warnings], [("W_PACK_TEXT_MISSING", "warning")])
            self.assertEqual(warnings[0].message, "nothing recorded in the ZZ pack for invoice_notes; check your rules")

    def test_a_pack_with_a_stale_note_warns(self):
        with temp_dir() as d:
            zz_seller(d, invoice_notes=ZZ_NOTES)
            notes, warnings = seller.invoice_notes(seller.origin_pack(d), date(2028, 1, 1))
            self.assertEqual(len(notes), 2)
            self.assertEqual([w.code for w in warnings], ["W_RATE_STALE"])
            self.assertIn("invoice_notes", warnings[0].message)

    def test_declaration_note_from_pack(self):
        import dataclasses
        from caravan import checks, docmodel
        with temp_dir() as d:
            zz_seller(d, export_declaration_note={"text": {"en": "the ZZ export declaration"},
                                                  "source": "Test source", "checked_on": "2026-12-01"})
            pack = seller.origin_pack(d)
            self.assertEqual(seller.declaration_note(pack), "the ZZ export declaration")
            self.assertEqual(seller.declaration_note(pack, "ru"), "the ZZ export declaration")  # English fallback
            doc = dataclasses.replace(docmodel.load_doc_input(DEMO_DIR / "proforma.json"), costs_in_unit_prices=True)
            totals = docmodel.compute_totals(doc)

            def message(**kw):
                found = [i.message for i in checks.check(doc, totals, **kw) if i.code == "W_COSTS_IN_PRICES"]
                self.assertEqual(len(found), 1, found)
                return found[0]
            self.assertIn("customs and the ZZ export declaration may need", message(data_dir=d))
            generic = message()
            self.assertNotIn("Turk", generic)
            self.assertNotIn("declaration", generic)

    def test_bad_origin_texts_are_refused_naming_the_key(self):
        ok = {"source": "s", "checked_on": "2026-12-01"}
        bad = [("invoice_notes", dict(ok, notes="x")),
               ("invoice_notes", dict(ok, notes=[{"key": "k", "text": {"en": "t"}, "colour": "red"}])),
               ("invoice_notes", dict(ok, notes=[{"key": "k", "text": {}}])),
               ("invoice_notes", dict(ok, notes=[{"key": "k", "text": {"en": "t"}}, {"key": "k", "text": {"en": "t"}}])),
               ("export_declaration_note", dict(ok, text="x")),
               ("export_declaration_note", dict(ok, text={"en": "t"}, value="1"))]
        for key, entry in bad:
            with self.subTest(key=key, entry=entry), temp_dir() as d:
                folder = write_origin_pack(d)
                write_json(folder / "texts.json", {key: entry})
                issues = packs.validate_pack(folder)
                self.assertEqual({i.code for i in issues}, {"E_PACK_INVALID"})
                self.assertIn(key, issues[0].message)
