from tests.helpers import PLUGIN_SCRIPTS, ROOT, demo_doc, demo_profile, run_cli, temp_dir
import dataclasses
import json
import unittest
from contextlib import contextmanager
from decimal import Decimal as D
from pathlib import Path

from caravan import fx, io_utf8, xlsx
from caravan.docmodel import Conversion, LegalInvoice, compute_totals
from caravan.profile import save_profile


@contextmanager
def workspace(profile=True):
    """A temp folder whose path has a space and Turkish letters; company.json in caravan-data."""
    with temp_dir() as tmp:
        cwd = tmp / "Dış Ticaret" / "örnek klasör"
        (cwd / "caravan-data").mkdir(parents=True)
        if profile:
            save_profile(cwd / "caravan-data", demo_profile())
        yield cwd


def write_doc(cwd, name, doc):
    path = cwd / name
    io_utf8.atomic_write_json(path, dataclasses.asdict(doc))
    return path


def codes_of(items):
    return [i["code"] for i in items]


FX_FIXTURES = ROOT / "tests" / "fixtures" / "fx"


def save_rates(cwd, rate_type="ForexBuying", edit=None):
    """Save the TCMB fixture table under <cwd>/caravan-data/rates (edited first when `edit` is given);
    return the path a document names, relative to the data folder."""
    table = fx.parse_tcmb((FX_FIXTURES / "tcmb_today.xml").read_bytes(), rate_type=rate_type)
    path = fx.save_table(table, cwd / "caravan-data")
    if edit is not None:
        obj = json.loads(path.read_text(encoding="utf-8"))
        edit(obj)
        path.write_text(json.dumps(obj), encoding="utf-8")
    return path.relative_to(cwd / "caravan-data").as_posix()


def conversion_doc(rates_file, to="TRY", **kw):
    fields = dict(kind="invoice_data", conversion=Conversion(to=to, rates_file=rates_file))
    fields.update(kw)
    return demo_doc(**fields)


class ConversionCliTest(unittest.TestCase):
    def _build(self, cwd, doc):
        write_doc(cwd, "doc.json", doc)
        return run_cli("doc", "build", "doc.json", cwd=cwd)

    def test_conversion_wrong_base(self):
        with workspace() as cwd:
            r = self._build(cwd, conversion_doc(save_rates(cwd), to="UZS"))
            self.assertEqual(r.code, 2)
            self.assertEqual(codes_of(r.json["errors"]), ["E_RATE_MISSING"])
            self.assertIn("UZS", r.json["errors"][0]["message"])
            self.assertFalse((cwd / "caravan-data" / "documents").exists())

    def test_blocked_conversion_takes_no_number(self):
        with workspace() as cwd:
            write_doc(cwd, "doc.json", demo_doc(conversion=Conversion(to="UZS", rates_file=save_rates(cwd))))
            r = run_cli("doc", "build", "doc.json", "--final", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_RATE_MISSING"]))
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_conversion_rate_date(self):
        with workspace() as cwd:
            rel = save_rates(cwd)
            for issue_date in ("2026-12-20", "2026-12-04"):  # more than 10 days after, one day before the rate
                r = self._build(cwd, conversion_doc(rel, issue_date=issue_date))
                self.assertEqual(r.code, 0, r.json)
                self.assertIn("W_RATE_DATE", codes_of(r.json["warnings"]), issue_date)
            r = self._build(cwd, conversion_doc(rel, issue_date="2026-12-15"))  # 10 days: still fine
            self.assertNotIn("W_RATE_DATE", codes_of(r.json["warnings"]))

    def test_unusable_rate_files_block_with_the_file_named(self):
        with workspace() as cwd:
            (cwd / "caravan-data" / "rates").mkdir(parents=True, exist_ok=True)
            (cwd / "caravan-data" / "rates" / "page.json").write_bytes((FX_FIXTURES / "error_page.html").read_bytes())
            cases = {
                "rates/missing.json": "rates/missing.json",
                "rates/page.json": "rates/page.json",
                save_rates(cwd, edit=lambda o: o["units"].update(USD=0)): "rates/tcmb_2026-12-05_ForexBuying.json",
            }
            for rel, named in cases.items():
                r = self._build(cwd, conversion_doc(rel))
                self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_RATE_FILE_INVALID"]), rel)
                self.assertIn(named, r.json["errors"][0]["message"])
                self.assertNotIn("Traceback", r.stderr)
            inf = save_rates(cwd, edit=lambda o: o["units"].update(USD=float("inf")))
            r = self._build(cwd, conversion_doc(inf))
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_RATE_FILE_INVALID"]))
            self.assertIn("tcmb_2026-12-05_ForexBuying.json", r.json["errors"][0]["message"])
            self.assertNotIn("Traceback", r.stderr)
            for bad in (lambda o: o["units"].update(USD=-1),):
                rel = save_rates(cwd, edit=bad)
                r = self._build(cwd, conversion_doc(rel))
                self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_RATE_FILE_INVALID"]))
                self.assertNotIn("crash", r.json)
                self.assertNotIn("converted", json.dumps(r.json["errors"]))
            for bad, want in ((lambda o: o.update(source="nope"), "E_RATE_FILE_INVALID"),
                              (lambda o: o.update(source="un"), "E_RATE_FILE_INVALID"),
                              (lambda o: o.update(rate_type="Banknote"), "E_RATE_FILE_INVALID")):
                rel = save_rates(cwd, edit=bad)
                r = self._build(cwd, conversion_doc(rel))
                self.assertEqual((r.code, codes_of(r.json["errors"])), (2, [want]))
                self.assertIn("tcmb_2026-12-05_ForexBuying.json", r.json["errors"][0]["message"])
                self.assertNotIn("Traceback", r.stderr)

    def test_conversion_on_a_packing_list_is_refused(self):
        with workspace() as cwd:
            doc = conversion_doc(save_rates(cwd), kind="packing_list", ref="GIB2026000000123")
            r = self._build(cwd, doc)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            self.assertIn("conversion", r.json["errors"][0]["message"])


class OriginNoteCliTest(unittest.TestCase):
    def _build_without_shipped_pack(self, cwd, edit=None):
        import contextlib
        import io
        import shutil
        from unittest import mock
        from caravan import cli, packs
        empty = cwd / "no-packs"
        empty.mkdir()
        if edit is not None:
            shutil.copytree(str(packs.PLUGIN_PACKS / "tr"), str(empty / "tr"))
            edit(empty / "tr" / "texts.json")
        write_doc(cwd, "doc.json", demo_doc(kind="invoice_data"))
        out = io.StringIO()
        with mock.patch.object(packs, "PLUGIN_PACKS", empty), contextlib.redirect_stdout(out):
            code = cli.main(["--data", str(cwd / "caravan-data"), "doc", "build", str(cwd / "doc.json")])
        return code, json.loads(out.getvalue())

    def test_no_origin_pack_is_generic_mode_without_note_or_warning(self):
        with workspace() as cwd:
            code, got = self._build_without_shipped_pack(cwd)
            self.assertEqual(code, 0, got)
            self.assertNotIn("W_PACK_TEXT_MISSING", [w["code"] for w in got["warnings"]])
            html = Path(got["files"][0]).read_text(encoding="utf-8")
            self.assertNotIn('data-k="origin-note', html)

    def test_pack_without_invoice_notes_prints_no_note_and_says_so(self):
        def drop(path):
            texts = json.loads(path.read_text(encoding="utf-8"))
            del texts["invoice_notes"]
            path.write_text(json.dumps(texts), encoding="utf-8")
        with workspace() as cwd:
            code, got = self._build_without_shipped_pack(cwd, drop)
            self.assertEqual(code, 0, got)
            said = [w["message"] for w in got["warnings"] if w["code"] == "W_PACK_TEXT_MISSING"]
            self.assertEqual(len(said), 1, got["warnings"])
            self.assertIn("nothing recorded in the TR pack", said[0])
            self.assertIn("check your rules", said[0])
            self.assertNotIn('data-k="origin-note', Path(got["files"][0]).read_text(encoding="utf-8"))

    def test_another_seller_country_gets_no_note_and_no_warning(self):
        with workspace(profile=False) as cwd:
            save_profile(cwd / "caravan-data", demo_profile(country="DE"))
            write_doc(cwd, "doc.json", demo_doc(kind="invoice_data"))
            r = run_cli("doc", "build", "doc.json", cwd=cwd)
            self.assertEqual(r.code, 0, r.json)
            self.assertNotIn("W_PACK_TEXT_MISSING", codes_of(r.json["warnings"]))
            self.assertNotIn('data-k="origin-note', Path(r.json["files"][0]).read_text(encoding="utf-8"))


class TaskTwoCliTest(unittest.TestCase):
    def test_language_warning_still_builds(self):
        with workspace() as cwd:
            write_doc(cwd, "doc.json", demo_doc(langs=["tr"]))
            r = run_cli("doc", "build", "doc.json", cwd=cwd)
            self.assertEqual(r.code, 0, r.json)
            self.assertIn("W_LANG_UNUSUAL", codes_of(r.json["warnings"]))
            self.assertTrue(all(Path(f).is_file() for f in r.json["files"]))

    def test_doc_build_bad_rate_table_code(self):
        with workspace() as cwd:
            (cwd / "caravan-data" / "rates").mkdir(parents=True, exist_ok=True)
            (cwd / "caravan-data" / "rates" / "page.json").write_bytes((FX_FIXTURES / "error_page.html").read_bytes())
            for rel in ("rates/missing.json", "rates/page.json"):
                write_doc(cwd, "doc.json", conversion_doc(rel))
                r = run_cli("doc", "build", "doc.json", cwd=cwd)
                self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_RATE_FILE_INVALID"]), rel)
                self.assertIn(rel, r.json["errors"][0]["message"])

    def test_counter_busy_is_reported(self):
        import contextlib
        import io
        from caravan import cli, lock, numbering
        with workspace() as cwd:
            write_doc(cwd, "doc.json", demo_doc())
            data = cwd / "caravan-data"
            out = io.StringIO()
            old, numbering.Counter.lock_timeout = numbering.Counter.lock_timeout, 0.2
            try:
                with lock.FileLock(data / "counters.json"), contextlib.redirect_stdout(out):
                    code = cli.main(["--data", str(data), "doc", "build", str(cwd / "doc.json"), "--final"])
            finally:
                numbering.Counter.lock_timeout = old
            result = json.loads(out.getvalue())
            self.assertEqual((code, codes_of(result["errors"])), (2, ["E_DATA_BUSY"]))
            self.assertIn("another Caravan command is writing counters.json", result["errors"][0]["message"])
            self.assertFalse(list((data / "documents").glob("*")) if (data / "documents").exists() else [])

    def test_import_products_strict_ooxml(self):
        import zipfile
        with workspace() as cwd:
            p = cwd / "strict.xlsx"
            strict = "http://purl.oclc.org/ooxml/spreadsheetml/main"
            with zipfile.ZipFile(str(p), "w") as z:
                z.writestr("xl/workbook.xml", '<workbook xmlns="%s"><sheets/></workbook>' % strict)
            r = run_cli("import-products", p, cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_XLSX_STRICT"]))
            self.assertIn("save it as an ordinary Excel workbook", r.json["errors"][0]["message"])


class CliTest(unittest.TestCase):
    def test_env(self):
        with workspace(profile=False) as cwd:
            r = run_cli("env", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertTrue(r.json["data_dir"].endswith("caravan-data"))
            self.assertTrue(r.json["data_dir_exists"])

    def test_crash_is_json_with_exit_1(self):
        import contextlib
        import io
        from unittest import mock
        from caravan import cli
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_cmd_env", side_effect=RuntimeError("boom")),                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["env"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), {"crash": "RuntimeError: boom"})
        self.assertIn("Traceback", err.getvalue())

    def test_utf8_stdout(self):
        with workspace() as cwd:
            r = run_cli("env", env={"PYTHONIOENCODING": "cp1254"}, cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIn("Dış Ticaret", r.json["data_dir"])

    def test_data_option_anywhere(self):
        with workspace() as cwd:
            r = run_cli("env", "--data", "elsewhere", cwd=cwd)
            self.assertTrue(r.json["data_dir"].endswith("elsewhere"))
            self.assertFalse(r.json["data_dir_exists"])
            r = run_cli("--data", "elsewhere", "env", cwd=cwd)
            self.assertTrue(r.json["data_dir"].endswith("elsewhere"))

    def test_usage_error_is_json(self):
        r = run_cli("nonsense")
        self.assertEqual(r.code, 2)
        self.assertEqual(codes_of(r.json["errors"]), ["E_USAGE"])

    def test_profile_check(self):
        with workspace() as cwd:
            r = run_cli("profile-check", cwd=cwd)
            self.assertEqual((r.code, r.json), (0, {"issues": []}))
            save_profile(cwd / "caravan-data", demo_profile(brand_colour="red"))
            r = run_cli("profile-check", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertEqual(codes_of(r.json["issues"]), ["E_COLOUR_FORMAT"])
            self.assertEqual(set(r.json["issues"][0]), {"code", "severity", "message", "line"})

    def test_non_iban_account(self):
        from tests.helpers import bank
        from tests.test_profile import US_ACCOUNT
        with workspace() as cwd:
            save_profile(cwd / "caravan-data", demo_profile(banks=[bank(**US_ACCOUNT)]))
            self.assertEqual(run_cli("profile-check", cwd=cwd).json, {"issues": []})
            write_doc(cwd, "p.json", demo_doc())
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual(r.code, 0, r.json)
            save_profile(cwd / "caravan-data", demo_profile(banks=[bank(iban=None)]))
            r = run_cli("profile-check", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["issues"])), (2, ["E_BANK_ACCOUNT"]))
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertIn("E_BANK_ACCOUNT", codes_of(r.json["errors"]))

    def test_no_profile(self):
        with workspace(profile=False) as cwd:
            r = run_cli("profile-check", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertEqual(codes_of(r.json["errors"]), ["E_NO_PROFILE"])
            self.assertRegex(r.json["errors"][0]["message"], r'in "[^"]+";')  # fix wave 2: the path is quoted
            write_doc(cwd, "p.json", demo_doc())
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NO_PROFILE"]))

    def test_import_products(self):
        with workspace() as cwd:
            (cwd / "p.csv").write_text("SKU,Description,HS Code,Unit\nA-1,Towel,630260,pcs\n", encoding="utf-8")
            r = run_cli("import-products", "p.csv", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertEqual(r.json["count"], 1)
            self.assertTrue((cwd / "caravan-data" / "products.json").exists())
            self.assertIn("mapping_used", r.json)
            self.assertIn("header_row", r.json)

    def test_import_products_tr_seller_reads_cp1254_and_dot_comma(self):
        with workspace() as cwd:  # the demo seller is in TR: its pack names cp1254 and dot_comma
            raw = "SKU;Açıklama;HS Code;Unit;Unit Price\nA1;şğıİ havlu;630260;pcs;1.234\nA2;x;630260;pcs;7,5\n"
            (cwd / "p.csv").write_bytes(raw.encode("cp1254"))
            r = run_cli("import-products", "p.csv", cwd=cwd)
            self.assertEqual(r.code, 0, r.json)
            self.assertEqual([i["code"] for i in r.json["issues"]], ["W_CSV_ENCODING"])
            self.assertIn("cp1254", r.json["issues"][0]["message"])

    def test_import_products_no_pack_asks_for_utf8(self):
        with workspace(profile=False) as cwd:
            (cwd / "p.csv").write_bytes("SKU;Açıklama\nA1;şğıİ\n".encode("cp1254"))
            r = run_cli("import-products", "p.csv", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertEqual([i["code"] for i in r.json["issues"]], ["E_CSV_ENCODING"])

    def test_import_products_with_errors_writes_nothing(self):
        with workspace() as cwd:
            (cwd / "p.csv").write_text("Colour,Size\nred,L\n", encoding="utf-8")
            r = run_cli("import-products", "p.csv", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertFalse((cwd / "caravan-data" / "products.json").exists())

    def test_build_draft_then_final(self):
        with workspace() as cwd:
            write_doc(cwd, "proforma.json", demo_doc())
            r = run_cli("doc", "build", "proforma.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIsNone(r.json["number"])
            self.assertEqual(r.json["readback"], "ok")
            self.assertEqual([Path(f).name for f in r.json["files"]],
                             ["proforma_demo-proforma.html", "proforma_demo-proforma.xlsx"])
            r = run_cli("doc", "build", "proforma.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertEqual(r.json["number"], "PI-2026-0001")
            self.assertEqual([Path(f).name for f in r.json["files"]], ["proforma_PI-2026-0001.html", "proforma_PI-2026-0001.xlsx"])
            self.assertTrue(all(Path(f).exists() for f in r.json["files"]))
            self.assertEqual(Path(r.json["files"][0]).parent, (cwd / "caravan-data" / "documents").resolve())
            html = Path(r.json["files"][0]).read_text(encoding="utf-8")
            self.assertIn("27,840.00", html)
            v = xlsx.read_sheet(r.json["files"][1])
            self.assertTrue(any(D("27840.00") in [D(str(c)) for c in row if isinstance(c, (int, float))] for row in v))

    def test_final_is_stable_per_doc_id(self):
        with workspace() as cwd:
            write_doc(cwd, "proforma.json", demo_doc())
            first = run_cli("doc", "build", "proforma.json", "--final", cwd=cwd).json["number"]
            again = run_cli("doc", "build", "proforma.json", "--final", cwd=cwd).json["number"]
            self.assertEqual((first, again), ("PI-2026-0001", "PI-2026-0001"))

    def test_out_option(self):
        with workspace() as cwd:
            write_doc(cwd, "proforma.json", demo_doc())
            r = run_cli("doc", "build", "proforma.json", "--out", "my out", cwd=cwd)
            self.assertTrue((cwd / "my out" / "proforma_demo-proforma.html").exists())
            self.assertEqual(r.code, 0)

    def test_blocked_build_writes_nothing_and_takes_no_number(self):
        with workspace() as cwd:
            write_doc(cwd, "exw_with_freight.json", demo_doc(incoterm="EXW"))
            r = run_cli("doc", "build", "exw_with_freight.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertIn("E_COST_NOT_IN_RULE", codes_of(r.json["errors"]))
            self.assertIn("warnings", r.json)
            self.assertFalse((cwd / "caravan-data" / "documents").exists())
            write_doc(cwd, "proforma.json", demo_doc())
            self.assertEqual(run_cli("doc", "build", "proforma.json", "--final", cwd=cwd).json["number"], "PI-2026-0001")

    def test_profile_error_blocks_build(self):
        with workspace() as cwd:
            bad = demo_profile()
            bad.banks[0].iban = "TR24 0000 0000 0000 0000 0123 46"
            save_profile(cwd / "caravan-data", bad)
            write_doc(cwd, "proforma.json", demo_doc())
            r = run_cli("doc", "build", "proforma.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertIn("E_IBAN_CHECKSUM", codes_of(r.json["errors"]))
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_bad_input_file(self):
        with workspace() as cwd:
            (cwd / "bad.json").write_text("{not json", encoding="utf-8")
            r = run_cli("doc", "build", "bad.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            (cwd / "missing.json").write_text('{"kind": "proforma"}', encoding="utf-8")
            r = run_cli("doc", "build", "missing.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            r = run_cli("doc", "build", "nowhere.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            doc = dataclasses.asdict(demo_doc())
            doc["issue_date"] = "05/12/2026"
            io_utf8.atomic_write_json(cwd / "date.json", doc)
            r = run_cli("doc", "build", "date.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))

    def test_cli_notes_string_blocked(self):
        with workspace() as cwd:
            doc = dataclasses.asdict(demo_doc())
            doc["notes"] = "Deliver fast"
            io_utf8.atomic_write_json(cwd / "notes.json", doc)
            r = run_cli("doc", "build", "notes.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))

    def test_words_unavailable_warns(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc(langs=["tr"], currency="GBP"))
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIn("W_WORDS_UNAVAILABLE", codes_of(r.json["warnings"]))

    def test_words_unavailable_names_each_language(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc(langs=["en", "tr"], currency="GBP"))
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            msgs = [w["message"] for w in r.json["warnings"] if w["code"] == "W_WORDS_UNAVAILABLE"]
            self.assertEqual(len(msgs), 1)
            self.assertIn(" tr;", msgs[0])

    def test_bank_in_document_currency(self):
        with workspace() as cwd:
            write_doc(cwd, "usd.json", demo_doc())
            r = run_cli("doc", "build", "usd.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertNotIn("W_BANK_CURRENCY", codes_of(r.json["warnings"]))
            html = Path(r.json["files"][0]).read_text(encoding="utf-8")
            self.assertIn("TR24 0000 0000 0000 0000 0123 45", html)
            self.assertIn("| USD", html)

    def test_no_bank_in_document_currency_warns(self):
        with workspace() as cwd:
            write_doc(cwd, "eur.json", demo_doc(currency="EUR", doc_id="eur-1"))
            r = run_cli("doc", "build", "eur.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            warn = [w for w in r.json["warnings"] if w["code"] == "W_BANK_CURRENCY"]
            self.assertEqual(len(warn), 1)
            self.assertIn("EUR", warn[0]["message"])
            self.assertIn("TR24 0000 0000 0000 0000 0123 45", Path(r.json["files"][0]).read_text(encoding="utf-8"))

    def test_no_banks_at_all_warns_and_shows_no_block(self):
        with workspace() as cwd:
            save_profile(cwd / "caravan-data", demo_profile(banks=[]))
            write_doc(cwd, "p.json", demo_doc())
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertIn("W_BANK_CURRENCY", codes_of(r.json["warnings"]))
            self.assertNotIn("IBAN", Path(r.json["files"][0]).read_text(encoding="utf-8"))
            write_doc(cwd, "pl.json", demo_doc(kind="packing_list", doc_id="pl-9", ref="X"))
            r = run_cli("doc", "build", "pl.json", cwd=cwd)
            self.assertNotIn("W_BANK_CURRENCY", codes_of(r.json["warnings"]))

    def test_hostile_text_in_odd_path_workspace(self):
        from html.parser import HTMLParser
        bad = 'Towel <set> & "Co"'
        texts = []

        class Text(HTMLParser):
            def handle_data(self, data):
                texts.append(data)

        with workspace() as cwd:
            write_doc(cwd, "h.json", demo_doc(line_overrides={0: dict(description=bad)}, notes=[bad]))
            r = run_cli("doc", "build", "h.json", "--final", cwd=cwd)
            self.assertEqual((r.code, r.json["readback"]), (0, "ok"))
            parser = Text()
            parser.feed(Path(r.json["files"][0]).read_text(encoding="utf-8"))
            self.assertGreaterEqual(texts.count(bad), 2)  # description and note
            row = [x for x in xlsx.read_sheet(r.json["files"][1]) if bad in x]
            self.assertTrue(row)

    def test_logo_missing_warns(self):
        with workspace() as cwd:
            save_profile(cwd / "caravan-data", demo_profile(logo_path="nope.png"))
            write_doc(cwd, "p.json", demo_doc())
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIn("W_LOGO_MISSING", codes_of(r.json["warnings"]))

    def test_commercial_invoice_and_packing_list_names(self):
        t = compute_totals(demo_doc())
        legal = LegalInvoice("GIB2026000000123", "2026-12-05", t.total_minor, t.line_minor, "USD")
        with workspace() as cwd:
            write_doc(cwd, "ci.json", demo_doc(kind="commercial_invoice", doc_id="ci-1", legal_invoice=legal))
            write_doc(cwd, "pl.json", demo_doc(kind="packing_list", doc_id="pl-1", ref="GIB2026000000123"))
            ci = run_cli("doc", "build", "ci.json", "--final", cwd=cwd)
            pl = run_cli("doc", "build", "pl.json", "--final", cwd=cwd)
            self.assertEqual((ci.code, pl.code), (0, 0))
            self.assertEqual(ci.json["number"], "GIB2026000000123")
            self.assertEqual(pl.json["number"], "GIB2026000000123")
            self.assertEqual([Path(f).name for f in ci.json["files"]],
                             ["commercial_invoice_GIB2026000000123.html", "commercial_invoice_GIB2026000000123.xlsx"])
            self.assertEqual([Path(f).name for f in pl.json["files"]],
                             ["packing_list_GIB2026000000123.html", "packing_list_GIB2026000000123.xlsx"])
            self.assertNotIn("27,840.00", Path(pl.json["files"][0]).read_text(encoding="utf-8"))

    def test_invoice_data_never_numbered(self):
        with workspace() as cwd:
            write_doc(cwd, "d.json", demo_doc(kind="invoice_data", doc_id="data-1"))
            r = run_cli("doc", "build", "d.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIsNone(r.json["number"])
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_revise_and_cancel(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            r = run_cli("doc", "revise", "PI-2026-0001", "p.json", cwd=cwd)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001 Rev. 1"))
            self.assertEqual([Path(f).name for f in r.json["files"]],
                             ["proforma_PI-2026-0001 Rev. 1.html", "proforma_PI-2026-0001 Rev. 1.xlsx"])
            self.assertTrue((cwd / "caravan-data" / "documents" / "proforma_PI-2026-0001.html").exists())
            r = run_cli("doc", "cancel", "PI-2026-0001", cwd=cwd)
            self.assertEqual((r.code, r.json), (0, {"number": "PI-2026-0001", "status": "cancelled"}))
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NUMBER"]))
            r = run_cli("doc", "revise", "PI-2026-0099", "p.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NUMBER"]))
            r = run_cli("doc", "cancel", "PI-2026-0099", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NUMBER"]))

    def test_cli_revise_other_doc(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            write_doc(cwd, "other.json", demo_doc(doc_id="doc-b"))
            r = run_cli("doc", "revise", "PI-2026-0001", "other.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_REVISE_DOC"]))
            self.assertEqual(sorted(p.name for p in (cwd / "caravan-data" / "documents").iterdir()),
                             ["proforma_PI-2026-0001.html", "proforma_PI-2026-0001.xlsx"])

    def test_revise_rerun_and_final_after_revise(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            write_doc(cwd, "p2.json", demo_doc(line_overrides={0: dict(qty=D("1300"), boxes=130)}))
            for _ in range(2):  # a re-run takes no further revision
                r = run_cli("doc", "revise", "PI-2026-0001", "p2.json", cwd=cwd)
                self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001 Rev. 1"))
            r = run_cli("doc", "build", "p2.json", "--final", cwd=cwd)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001 Rev. 1"))
            self.assertEqual(run_cli("doc", "build", "p.json", "--final", cwd=cwd).code, 2)  # the original is stale

    def test_other_series_for_a_doc_id_is_blocked(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            path = cwd / "caravan-data" / "counters.json"
            state = json.loads(path.read_text(encoding="utf-8"))
            state["docs"]["demo-proforma"] = "QT-2026-0001"  # as if a quotation had taken the doc_id
            io_utf8.atomic_write_json(path, state)
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NUMBER"]))
            self.assertIn("QT-2026-0001", r.json["errors"][0]["message"])

    def test_html_lock_keeps_earlier_pair(self):
        from unittest import mock
        from caravan import cli
        import contextlib
        import io
        real = cli.os.replace
        calls = []  # (target name, bytes of the workbook at that moment) for every replace into place

        def replace(src, dst):
            xlsx_now = xlsx_path.read_bytes() if xlsx_path.exists() else None
            calls.append((Path(str(dst)).name, xlsx_now))
            if str(dst).endswith(".html"):
                raise PermissionError("locked")
            return real(src, dst)

        def run(*argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(list(argv))
            return code, json.loads(buf.getvalue())

        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            data = str(cwd / "caravan-data")
            code, first = run("--data", data, "doc", "build", str(cwd / "p.json"))
            self.assertEqual(code, 0)
            html, xlsx_path = Path(first["files"][0]), Path(first["files"][1])
            before = (html.read_bytes(), xlsx_path.read_bytes())
            write_doc(cwd, "p2.json", demo_doc(line_overrides={0: dict(qty=D("1300"), boxes=130)}))
            with mock.patch.object(cli.os, "replace", replace):
                code, out = run("--data", data, "doc", "build", str(cwd / "p2.json"))
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_FILE_LOCKED"]))
            self.assertIn(html.name, out["errors"][0]["message"])
            # the workbook went into place first; when the page then failed, the earlier workbook was put back
            names = [n for n, _ in calls]
            self.assertEqual(names[0], xlsx_path.name)
            self.assertIn(html.name, names)
            self.assertLess(names.index(xlsx_path.name), names.index(html.name))
            at_html = dict(calls)[html.name]
            self.assertNotEqual(at_html, before[1])  # the new workbook was in place when the page failed
            self.assertEqual((html.read_bytes(), xlsx_path.read_bytes()), before)
            self.assertEqual(sorted(x.name for x in html.parent.iterdir()), sorted([html.name, xlsx_path.name]))

    def test_a_failed_restore_keeps_the_earlier_workbook_and_names_it(self):
        from unittest import mock
        from caravan import cli
        import contextlib
        import io
        real = cli.os.replace

        def replace(src, dst):
            if str(dst).endswith(".html") or str(src).endswith(".bak.tmp"):
                raise PermissionError("locked")
            return real(src, dst)

        def run(*argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(list(argv))
            return code, json.loads(buf.getvalue())

        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            data = str(cwd / "caravan-data")
            code, first = run("--data", data, "doc", "build", str(cwd / "p.json"))
            xlsx_path = Path(first["files"][1])
            earlier = xlsx_path.read_bytes()
            write_doc(cwd, "p2.json", demo_doc(line_overrides={0: dict(qty=D("1300"), boxes=130)}))
            with mock.patch.object(cli.os, "replace", replace):
                code, out = run("--data", data, "doc", "build", str(cwd / "p2.json"))
            self.assertEqual((code, codes_of(out["errors"])), (2, ["E_FILE_LOCKED"]))
            kept = [x for x in xlsx_path.parent.iterdir() if x.name.endswith(".bak.tmp")]
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0].read_bytes(), earlier)
            self.assertIn(str(kept[0]), out["errors"][0]["message"])

    def test_revise_non_proforma(self):
        with workspace() as cwd:
            write_doc(cwd, "d.json", demo_doc(kind="invoice_data"))
            r = run_cli("doc", "revise", "PI-2026-0001", "d.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_REVISE_KIND"]))

    # ------------------------------------------------ final-review fix wave
    def test_negative_freight_or_insurance_blocks_without_files_or_number(self):
        with workspace() as cwd:
            write_doc(cwd, "exw.json", demo_doc(incoterm="EXW", freight=D("-100.00"), insurance=None))
            r = run_cli("doc", "build", "exw.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertIn("E_AMOUNT_NEGATIVE", codes_of(r.json["errors"]))
            self.assertFalse((cwd / "caravan-data" / "documents").exists())
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())
            write_doc(cwd, "cif.json", demo_doc(incoterm="CIF", mode="sea", place_is_inland=False,
                                                insurance=D("-1.00")))
            r = run_cli("doc", "build", "cif.json", cwd=cwd)
            self.assertEqual(r.code, 2)
            self.assertIn("E_AMOUNT_NEGATIVE", codes_of(r.json["errors"]))
            write_doc(cwd, "neg-total.json", demo_doc(freight=D("-30000.00")))  # total would be below zero
            r = run_cli("doc", "build", "neg-total.json", "--final", cwd=cwd)
            self.assertEqual((r.code, "crash" in (r.json or {})), (2, False))
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_final_with_changed_content_is_blocked_and_keeps_the_files(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            first = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((first.code, first.json["number"]), (0, "PI-2026-0001"))
            before = [Path(f).read_bytes() for f in first.json["files"]]
            write_doc(cwd, "p.json", demo_doc(line_overrides={0: dict(unit_price=D("12.90"))}))
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_NUMBER"]))
            self.assertEqual(r.json["errors"][0]["message"],
                             "PI-2026-0001 was issued with different content; use doc revise")
            self.assertEqual([Path(f).read_bytes() for f in first.json["files"]], before)
            counters = json.loads((cwd / "caravan-data" / "counters.json").read_text(encoding="utf-8"))
            self.assertEqual(counters["next"], {"PI-2026": 1})

    def test_final_rerun_with_another_language_keeps_the_number(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            self.assertEqual(run_cli("doc", "build", "p.json", "--final", cwd=cwd).json["number"], "PI-2026-0001")
            write_doc(cwd, "p.json", demo_doc(langs=["en", "tr"]))
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001"))

    def test_older_counters_without_hash_take_it_on_the_next_final(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            path = cwd / "caravan-data" / "counters.json"
            state = json.loads(path.read_text(encoding="utf-8"))
            for entry in state["numbers"].values():
                entry.pop("content_hash", None)
            io_utf8.atomic_write_json(path, state)
            self.assertEqual(run_cli("doc", "build", "p.json", "--final", cwd=cwd).code, 0)
            write_doc(cwd, "p.json", demo_doc(line_overrides={0: dict(qty=D("1300"), boxes=130)}))
            self.assertEqual(run_cli("doc", "build", "p.json", "--final", cwd=cwd).code, 2)

    def test_packing_list_citing_a_proforma_is_preliminary(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            write_doc(cwd, "pl.json", demo_doc(kind="packing_list", doc_id="pl-1", ref="PI-2026-0001"))
            r = run_cli("doc", "build", "pl.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertIn("W_PL_PRELIMINARY", codes_of(r.json["warnings"]))
            self.assertIn('class="prelim"', Path(r.json["files"][0]).read_text(encoding="utf-8"))
            cells = [c for row in xlsx.read_sheet(r.json["files"][1]) for c in row]
            self.assertIn("Preliminary", " ".join(str(c) for c in cells))
            # a revision number and a number the counter has never seen, in the proforma series
            write_doc(cwd, "pl2.json", demo_doc(kind="packing_list", doc_id="pl-2", ref="PI-2026-0001 Rev. 1"))
            self.assertIn("W_PL_PRELIMINARY", codes_of(run_cli("doc", "build", "pl2.json", cwd=cwd).json["warnings"]))
            write_doc(cwd, "pl3.json", demo_doc(kind="packing_list", doc_id="pl-3", ref="PI-2026-0042"))
            self.assertIn("W_PL_PRELIMINARY", codes_of(run_cli("doc", "build", "pl3.json", cwd=cwd).json["warnings"]))

    def test_packing_list_citing_a_tax_invoice_is_not_preliminary(self):
        with workspace() as cwd:
            write_doc(cwd, "pl.json", demo_doc(kind="packing_list", doc_id="pl-1", ref="GIB2026000000123"))
            r = run_cli("doc", "build", "pl.json", "--final", cwd=cwd)
            self.assertEqual(r.code, 0)
            self.assertNotIn("W_PL_PRELIMINARY", codes_of(r.json["warnings"]))
            self.assertNotIn('class="prelim"', Path(r.json["files"][0]).read_text(encoding="utf-8"))
            cells = [str(c) for row in xlsx.read_sheet(r.json["files"][1]) for c in row]
            self.assertNotIn("Preliminary", " ".join(cells))

    def test_replacing_a_locked_xlsx_is_blocked_and_leaves_no_temp_files(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            first = run_cli("doc", "build", "p.json", cwd=cwd)
            html, xlsx_path = Path(first.json["files"][0]), Path(first.json["files"][1])
            before = html.read_bytes()
            xlsx_path.unlink()
            xlsx_path.mkdir()  # cannot be replaced by a file: stands in for a workbook held open by Excel
            r = run_cli("doc", "build", "p.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_FILE_LOCKED"]))
            self.assertIn(xlsx_path.name, r.json["errors"][0]["message"])
            self.assertIn("Close it and build again.", r.json["errors"][0]["message"])
            self.assertEqual(html.read_bytes(), before)
            self.assertEqual(sorted(x.name for x in html.parent.iterdir()), sorted([html.name, xlsx_path.name]))

    def test_final_blocked_at_replacement_keeps_its_number(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc())
            first = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            xlsx_path = Path(first.json["files"][1])
            xlsx_path.unlink()
            xlsx_path.mkdir()
            self.assertEqual(run_cli("doc", "build", "p.json", "--final", cwd=cwd).code, 2)
            xlsx_path.rmdir()
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, r.json["number"]), (0, "PI-2026-0001"))

    def test_input_types_are_checked_at_load(self):
        with workspace() as cwd:
            for name, doc in (("a", demo_doc(doc_id=7)), ("b", demo_doc(place_is_inland="false")),
                              ("c", demo_doc(line_overrides={0: dict(hs_code=40110)}))):
                write_doc(cwd, name + ".json", doc)
                r = run_cli("doc", "build", name + ".json", "--final", cwd=cwd)
                self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]), name)
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_control_character_blocks_before_a_number_is_taken(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc(line_overrides={0: dict(description="Bed linen\x0bset")}))
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_CONTROL_CHAR"]))
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_total_too_large_for_words_blocks(self):
        with workspace() as cwd:
            write_doc(cwd, "p.json", demo_doc(line_overrides={0: dict(unit_price=D("1000000000000"))}))
            r = run_cli("doc", "build", "p.json", "--final", cwd=cwd)
            self.assertEqual((r.code, "E_AMOUNT_TOO_LARGE" in codes_of(r.json["errors"])), (2, True))
            self.assertFalse((cwd / "caravan-data" / "counters.json").exists())

    def test_import_of_a_non_xlsx_zip_or_broken_workbook_is_blocked(self):
        import zipfile
        with workspace() as cwd:
            with zipfile.ZipFile(cwd / "list.ods", "w") as z:
                z.writestr("content.xml", "<x/>")
            r = run_cli("import-products", "list.ods", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            self.assertIn("save it as .xlsx or CSV", r.json["errors"][0]["message"])
            with zipfile.ZipFile(cwd / "bad.xlsx", "w") as z:
                z.writestr("xl/workbook.xml", "<not xml")
            r = run_cli("import-products", "bad.xlsx", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["errors"])), (2, ["E_INPUT_INVALID"]))
            self.assertIn("save it as .xlsx or CSV", r.json["errors"][0]["message"])
            self.assertFalse((cwd / "caravan-data" / "products.json").exists())

    def test_match_packing(self):
        with workspace() as cwd:
            write_doc(cwd, "inv.json", demo_doc())
            write_doc(cwd, "pl.json", demo_doc(kind="packing_list", ref="X"))
            write_doc(cwd, "bad.json", demo_doc(kind="packing_list", ref="X", line_overrides={2: dict(boxes=49)}))
            r = run_cli("doc", "match-packing", "pl.json", "inv.json", cwd=cwd)
            self.assertEqual((r.code, r.json), (0, {"issues": []}))
            r = run_cli("doc", "match-packing", "bad.json", "inv.json", cwd=cwd)
            self.assertEqual((r.code, codes_of(r.json["issues"])), (2, ["E_PL_MISMATCH"]))


if __name__ == "__main__":
    unittest.main()
