"""Task 28a (Plan 4B): agreement rule files in a pack, and the bill-of-materials (BOM) record."""
import copy
import contextlib
import datetime
import io
import json
import shutil
import unittest
from pathlib import Path

from tests.helpers import ROOT, run_cli, temp_dir

from caravan import cli, fx, origin_rules, packs, shipment

FIX = ROOT / "tests" / "fixtures"
ZY = FIX / "packs" / "zy"
BOMS = FIX / "global" / "boms"
RULE_FILE = "agreements/ZZ-FTA.json"


def zy_copy(tmp, edit=None, other=None):
    """A temp copy of the zy fixture pack; ``edit`` changes the ZZ-FTA rule file (a dict), ``other`` adds a second rule file
    (name, dict) that pack.json lists."""
    folder = Path(tmp) / "zy"
    shutil.copytree(str(ZY), str(folder))
    path = folder / RULE_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    if edit is not None:
        edit(data)
        path.write_text(json.dumps(data), encoding="utf-8")
    if other is not None:
        name, body = other
        (folder / "agreements" / name).write_text(json.dumps(body), encoding="utf-8")
        meta = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
        meta["files"]["agreements/" + name] = {"source": "Test source F", "checked_on": "2026-11-01"}
        (folder / "pack.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


def problems(folder):
    return [i for i in packs.validate_pack(folder)]


class RuleFileTests(unittest.TestCase):
    def test_zy_fixture_valid(self):
        self.assertEqual(packs.validate_pack(ZY), [])

    def test_agreement_rules_returned(self):
        pack = packs.load_pack("zy", roots=[FIX / "packs"])
        rules = packs.agreement_rules(pack, "zz-fta")  # the id is matched without regard to case
        self.assertEqual(rules["rules"][0]["hs"], "6302")
        self.assertIsNone(packs.agreement_rules(pack, "NO-SUCH"))
        self.assertEqual(origin_rules.ATOMS, ("cc", "cth", "ctsh", "max_nom_percent", "min_rvc_percent",
                                              "wholly_obtained", "manual"))

    def test_rule_file_atoms_checked(self):
        def unknown_atom(d):
            d["rules"][0]["rule"] = {"any": [{"cth": True}, {"cthh": True}]}

        def percent_as_number(d):
            d["rules"][0]["rule"] = {"max_nom_percent": 40, "of": "exw"}

        cases = [(unknown_atom, "cthh"), (percent_as_number, "max_nom_percent")]
        for edit, key in cases:
            with temp_dir() as tmp:
                got = problems(zy_copy(tmp, edit))
                self.assertTrue(got, key)
                self.assertTrue(all(i.code == "E_PACK_INVALID" for i in got))
                text = " ".join(i.message for i in got)
                self.assertIn(RULE_FILE, text)
                self.assertIn(key, text)
        with temp_dir() as tmp:  # a file whose id is not an agreements entry of the pack
            got = problems(zy_copy(tmp, other=("QQ-XX.json", {"rules": []})))
            self.assertTrue(got)
            self.assertEqual({i.code for i in got}, {"E_PACK_INVALID"})
            self.assertIn("agreements/QQ-XX.json", " ".join(i.message for i in got))
            self.assertIn("QQ-XX", " ".join(i.message for i in got))

    def test_rule_rows_need_a_source_or_to_confirm(self):
        def no_source(d):
            del d["source"]
            del d["checked_on"]
        with temp_dir() as tmp:
            got = problems(zy_copy(tmp, no_source))
            self.assertTrue(got)
            self.assertIn(RULE_FILE, " ".join(i.message for i in got))

        def row_to_confirm_only(d):
            del d["source"]
            del d["checked_on"]
            d["status"] = "to_confirm"
            for row in d["rules"]:
                row["status"] = "to_confirm"
        with temp_dir() as tmp:
            self.assertEqual(problems(zy_copy(tmp, row_to_confirm_only)), [])

    def test_other_slips_refused(self):
        slips = {
            "bad status": lambda d: d["rules"][0].update(status="tbc"),
            "hs as number": lambda d: d["rules"][0].update(hs=6302),
            "unknown top key": lambda d: d.update(rule_list=[]),
            "unknown base": lambda d: d["rules"][0].update(rule={"max_nom_percent": "40", "of": "xyz"}),
            "percent over 100": lambda d: d["rules"][0].update(rule={"max_nom_percent": "140", "of": "exw"}),
            "atom flag false": lambda d: d["rules"][0].update(rule={"cth": False}),
        }
        for name, edit in slips.items():
            with temp_dir() as tmp:
                got = problems(zy_copy(tmp, edit))
                self.assertTrue(got, name)
                self.assertIn(RULE_FILE, " ".join(i.message for i in got), name)


class BomTests(unittest.TestCase):
    def test_bom_saved_in_minor_units(self):
        data = json.loads((BOMS / "bom_a.json").read_text(encoding="utf-8"))
        with temp_dir() as tmp:
            path = origin_rules.save_bom(tmp, "SKU-A", data)
            self.assertEqual(path, tmp / "boms" / "SKU-A.json")
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["materials"][0]["value_minor"], 210)
            self.assertIsInstance(saved["materials"][0]["value_minor"], int)
            mats = origin_rules.load_bom(tmp, "SKU-A")
        self.assertEqual([m.value_minor for m in mats], [210, 340, 50])
        self.assertEqual(mats[0].currency, "USD")
        self.assertEqual(mats[0].hs, "5205")
        self.assertEqual([m.origin for m in mats], ["non_originating", "originating", "non_originating"])

    def test_unknown_origin_kept_as_data(self):
        data = json.loads((BOMS / "bom_unknown.json").read_text(encoding="utf-8"))
        with temp_dir() as tmp:
            origin_rules.save_bom(tmp, "SKU-U", data)
            mats = origin_rules.load_bom(tmp, "SKU-U")
        self.assertEqual(mats[1].origin, "unknown")
        self.assertIsNone(mats[1].hs)

    def test_bom_invalid_refused(self):
        good = json.loads((BOMS / "bom_a.json").read_text(encoding="utf-8"))

        def bad(edit):
            data = copy.deepcopy(good)
            edit(data["materials"][0])
            return data
        cases = {
            "value as number": bad(lambda m: m.update(value=2.1)),
            "value with 3 decimals": bad(lambda m: m.update(value="2.105")),
            "origin word": bad(lambda m: m.update(origin="originating_ok")),
            "origin verdict": bad(lambda m: m.update(origin="qualifies")),
            "currency not listed": bad(lambda m: m.update(currency="QQQ")),
            "hs as number": bad(lambda m: m.update(hs=5205)),
            "no value": bad(lambda m: m.pop("value")),
        }
        for name, data in cases.items():
            with temp_dir() as tmp:
                with self.assertRaises(origin_rules.OriginError, msg=name) as cm:
                    origin_rules.save_bom(tmp, "SKU-A", data)
                self.assertEqual(cm.exception.code, "E_BOM_INVALID", name)
                self.assertFalse((tmp / "boms").exists(), name)  # nothing written
        with temp_dir() as tmp:
            with self.assertRaises(origin_rules.OriginError):
                origin_rules.save_bom(tmp, "../evil", good)
            with self.assertRaises(origin_rules.OriginError):
                origin_rules.save_bom(tmp, "SKU-A", {"materials": []})

    def test_cli_origin_bom(self):
        with temp_dir() as tmp:
            res = run_cli("origin", "bom", "--sku", "SKU-A", "--file", str(BOMS / "bom_a.json"), "--data", str(tmp))
            self.assertEqual(res.code, 0, res.json)
            self.assertTrue((tmp / "boms" / "SKU-A.json").is_file())
            bad = tmp / "bad.json"
            bad.write_text(json.dumps({"materials": [{"value": 2.1, "currency": "USD", "origin": "unknown"}]}),
                           encoding="utf-8")
            res = run_cli("origin", "bom", "--sku", "SKU-B", "--file", str(bad), "--data", str(tmp))
            self.assertEqual(res.code, 2)
            self.assertFalse((tmp / "boms" / "SKU-B.json").exists())


# ------------------------------------------------------------------ Task 28b: the check, duty saved, sheet, CLI
ORIGIN = FIX / "global" / "origin"
TODAY = datetime.date(2026, 12, 17)
PACKS = FIX / "packs"


def mats(name):
    data = json.loads((ORIGIN / name).read_text(encoding="utf-8")) if (ORIGIN / name).is_file() \
        else json.loads((BOMS / name).read_text(encoding="utf-8"))
    with temp_dir() as tmp:
        origin_rules.save_bom(tmp, "X", data)
        return origin_rules.load_bom(tmp, "X")


def zy_rules():
    return packs.agreement_rules(packs.load_pack("zy", roots=[PACKS]), "ZZ-FTA")


def rule_of(hs):
    return origin_rules.rule_for(zy_rules(), hs)["rule"]


def run(bom, hs="630260", price=905, basis="exw", table=None, rule=None):
    return origin_rules.evaluate(rule or rule_of(hs), hs, price, "USD", basis, mats(bom), table)


def atom(result, name):
    return [a for a in result["atoms"] if a["atom"] == name][0]


class EvaluateTests(unittest.TestCase):
    def test_g10_bom_a_meets(self):
        r = run("g10-bom-a.json")
        self.assertEqual(r["result"], "met")
        self.assertEqual(atom(r, "cth")["result"], "met")
        self.assertEqual(r["nom_percent"], "23.20")
        self.assertEqual(atom(r, "max_nom_percent")["result"], "met")

    def test_g10_bom_b_does_not(self):
        r = run("g10-bom-b.json")
        self.assertEqual(r["result"], "not_met")
        self.assertEqual(atom(r, "cth")["result"], "not_met")
        self.assertEqual(r["nom_percent"], "53.04")
        self.assertEqual(atom(r, "max_nom_percent")["result"], "not_met")

    def test_unknown_origin_counts_non_originating(self):
        rule = {"max_nom_percent": "10", "of": "exw"}
        r = run("bom_unknown.json", rule=rule)  # 1.20 of 9.05 = 13.26 only counts if the unknown one counts
        self.assertEqual(r["nom_percent"], "13.26")
        self.assertEqual(r["result"], "not_met")
        # and the heading atom cannot tell for a counted material with no code
        r = run("bom_unknown.json", rule={"cth": True})
        self.assertEqual(r["result"], "cannot_tell")
        self.assertIn("no HS code", r["atoms"][0]["workings"])

    def test_nom_rounded_once_half_up(self):
        m = [origin_rules.Material(None, 1, "USD", "non_originating")]
        r = origin_rules.evaluate({"max_nom_percent": "50", "of": "exw"}, "6302", 8, "USD", "exw", m)
        self.assertEqual(r["nom_percent"], "12.50")
        r = origin_rules.evaluate({"max_nom_percent": "50", "of": "exw"}, "6302", 16, "USD", "exw", m)
        self.assertEqual(r["nom_percent"], "6.25")
        r = origin_rules.evaluate({"max_nom_percent": "50", "of": "exw"}, "6302", 3200, "USD", "exw", m)
        self.assertEqual(r["nom_percent"], "0.03")  # 0.03125 rounds to 0.03; 0.035 style ties go up
        r = origin_rules.evaluate({"max_nom_percent": "50", "of": "exw"}, "6302", 2000, "USD", "exw", m)
        self.assertEqual(r["nom_percent"], "0.05")  # exactly 0.05

    def test_basis_mismatch_cannot_tell(self):
        r = run("g10-bom-b.json", basis="fob", rule={"max_nom_percent": "40", "of": "exw"})
        self.assertEqual(r["result"], "cannot_tell")
        self.assertIn("exw", r["atoms"][0]["workings"])
        self.assertIn("fob", r["atoms"][0]["workings"])

    def test_min_rvc_and_all(self):
        rule = rule_of("6301")  # all: CTSH and RVC >= 35 of fob
        yarn = origin_rules.Material("520512", 210, "USD", "non_originating")
        towel = origin_rules.Material("630110", 480, "USD", "non_originating")
        r = origin_rules.evaluate(rule, "630110", 905, "USD", "fob", [yarn])
        self.assertEqual(atom(r, "min_rvc_percent")["result"], "met")  # 76.80
        self.assertEqual(atom(r, "ctsh")["result"], "met")
        self.assertEqual(r["result"], "met")
        r = origin_rules.evaluate(rule, "630110", 905, "USD", "fob", [towel])
        self.assertEqual(r["result"], "not_met")
        # a heading-level code cannot tell a subheading change
        r = origin_rules.evaluate({"ctsh": True}, "630110", 905, "USD", "fob", mats("g10-bom-a.json"))
        self.assertEqual(r["result"], "cannot_tell")

    def test_other_currency_needs_a_table(self):
        m = [origin_rules.Material("5205", 100, "EUR", "non_originating")]
        r = origin_rules.evaluate({"max_nom_percent": "40", "of": "exw"}, "6302", 905, "USD", "exw", m)
        self.assertEqual((r["result"], r["nom_percent"]), ("cannot_tell", None))
        table = fx.RateTable(source="file", base="USD", rate_date="2026-12-01", rate_type="manual",
                             retrieved_at="2026-12-01T00:00:00Z", quotes={"EUR": __import__("decimal").Decimal("0.5")},
                             units={"EUR": 1}, quote_style="units_per_base", file_sha256="0" * 64, manual=True)
        r = origin_rules.evaluate({"max_nom_percent": "40", "of": "exw"}, "6302", 905, "USD", "exw", m, table)
        self.assertEqual(r["nom_percent"], "22.10")  # 1.00 EUR = 2.00 USD of 9.05

    def test_manual_atom_cannot_tell(self):
        r = origin_rules.evaluate({"manual": True}, "950300", 905, "USD", "exw", mats("g10-bom-a.json"))
        self.assertEqual(r["result"], "cannot_tell")
        self.assertTrue(r["atoms"][0]["workings"].startswith("cannot tell: judge it yourself:"))

    def test_any_all_combinations(self):
        c = {"cannot_tell": {"manual": True}, "met": {"cth": True}, "not_met": {"wholly_obtained": True}}
        m = mats("g10-bom-a.json")  # cth met; wholly_obtained not met; manual cannot tell
        def got(op, *names):
            return origin_rules.evaluate({op: [c[n] for n in names]}, "630260", 905, "USD", "exw", m)["result"]
        self.assertEqual(got("any", "not_met", "cannot_tell"), "cannot_tell")
        self.assertEqual(got("any", "not_met", "cannot_tell", "met"), "met")
        self.assertEqual(got("any", "not_met", "not_met"), "not_met")
        self.assertEqual(got("all", "met", "cannot_tell"), "cannot_tell")
        self.assertEqual(got("all", "met", "cannot_tell", "not_met"), "not_met")
        self.assertEqual(got("all", "met", "met"), "met")

    def test_no_rule_nothing_recorded(self):
        pack = packs.load_pack("zy", roots=[PACKS])
        r = origin_rules.check(pack, "ZZ-FTA", "S", 1, "999999", 905, "USD", "exw", mats("g10-bom-a.json"))
        self.assertEqual(r["result"], "cannot_tell")
        self.assertEqual(r["reason"], "no rule recorded in the ZY pack for 999999; check the agreement yourself")
        r = origin_rules.check(pack, "NO-SUCH", "S", 1, "630260", 905, "USD", "exw", mats("g10-bom-a.json"))
        self.assertEqual(r["result"], "cannot_tell")
        self.assertIn("no rule recorded in the ZY pack", r["reason"])
        r = origin_rules.check(None, "ZZ-FTA", "S", 1, "630260", 905, "USD", "exw", mats("g10-bom-a.json"))
        self.assertEqual(r["result"], "cannot_tell")

    def test_longest_prefix_wins(self):
        rules = {"rules": [{"hs": "63", "rule": {"manual": True}}, {"hs": "6302", "rule": {"cth": True}},
                           {"hs": "630260", "rule": {"wholly_obtained": True}}]}
        self.assertEqual(origin_rules.rule_for(rules, "630260")["hs"], "630260")
        self.assertEqual(origin_rules.rule_for(rules, "630210")["hs"], "6302")
        self.assertEqual(origin_rules.rule_for(rules, "630910")["hs"], "63")
        self.assertIsNone(origin_rules.rule_for(rules, "640110"))


def landed_one_line():
    return json.loads((ORIGIN / "landed-6302-one-line.json").read_text(encoding="utf-8"))


class DutySavedTests(unittest.TestCase):
    def test_duty_saved_651_60(self):
        with temp_dir() as tmp:
            got = origin_rules.duty_saved(landed_one_line(), "ZZ-FTA", 1, TODAY, tmp, [PACKS])
        self.assertEqual(got, 65160)

    def test_duty_saved_is_per_line(self):
        data = json.loads((FIX / "landed" / "zz-demo.json").read_text(encoding="utf-8"))
        data.update(origin="ZZ", destination="ZY")
        for ln in data["lines"]:
            ln["hs_code"] = "6302"
        with temp_dir() as tmp:
            results = [origin_rules.duty_saved(data, "ZZ-FTA", n, TODAY, tmp, [PACKS]) for n in (1, 2, 3)]
            from caravan import landed
            std = landed.compute(dict(data, regime="standard"), TODAY, tmp, [PACKS])
        self.assertEqual(results, [ln["duty"] for ln in std["lines"]])  # each line's own duty, all dropping to 0
        self.assertEqual(len(set(results)), 3)
        self.assertLess(results[0] + results[1], sum(results))  # not the whole shipment's figure
        with temp_dir() as tmp:
            self.assertIsNone(origin_rules.duty_saved(data, "ZZ-FTA", 4, TODAY, tmp, [PACKS]))

    def test_no_regime_row_is_none(self):
        data = landed_one_line()
        with temp_dir() as tmp:
            self.assertIsNone(origin_rules.duty_saved(data, "NO-REGIME", 1, TODAY, tmp, [PACKS]))


class VerdictWordsTests(unittest.TestCase):
    def _result(self, bom):
        pack = packs.load_pack("zy", roots=[PACKS])
        r = origin_rules.check(pack, "ZZ-FTA", "S1", 1, "630260", 905, "USD", "exw", mats(bom))
        r["duty_saved"], r["duty_saved_why"] = 65160, None
        return r

    def test_verdict_words_only(self):
        s = type("S", (), {"id": "SHIP-1"})()
        for bom in ("g10-bom-a.json", "g10-bom-b.json", "bom_unknown.json"):
            r = self._result(bom)
            self.assertIn(origin_rules.words(r["result"]), origin_rules.WORDS.values())
            for lang in ("en", "tr", "ru"):
                sh = origin_rules.sheet(r, s, [lang], TODAY)
                verdict = [f for f in sh.fields if f.key == "verdict"][0].value
                self.assertEqual(verdict, origin_rules.words(r["result"], lang))
            sh = origin_rules.sheet(r, s, ["en"], TODAY)
            seen = [f.value or "" for f in sh.fields] + list(sh.notes) + [sh.title]
            for t in sh.tables:
                for row in t.rows:
                    seen += [str(v or "") for k, v in row.items() if not (t.key == "materials" and k == "origin")]
            seen += [a["workings"] for a in r["atoms"]]
            for text in seen:
                for word in ("originating", "compliant", "valid contract"):
                    self.assertNotIn(word, text)
            mat_table = [t for t in sh.tables if t.key == "materials"][0]
            self.assertEqual([c.label for c in mat_table.columns][-1], "or_c_origin")
            from caravan.labels import label
            self.assertEqual(label("or_c_origin", "en"), "origin as you recorded it")
            self.assertEqual(sorted(set(origin_rules.WORDS)), sorted(origin_rules.RESULTS))


class CheckCliTests(unittest.TestCase):
    def _world(self, tmp):
        shutil.copytree(str(ZY), str(tmp / "packs" / "zy"))
        shipment.create(tmp, "S1", landed_one_line(), "landed", {"rule": "EXW", "named_place": "Test works"})
        shipment.folder(tmp, "S1").joinpath("landed-input.json").write_text(json.dumps(landed_one_line()), encoding="utf-8")
        for sku, name in (("BL-1", "g10-bom-a.json"),):
            origin_rules.save_bom(tmp, sku, json.loads((ORIGIN / name).read_text(encoding="utf-8")))

    def _run(self, tmp, *extra, **kw):
        argv = ["--data", str(tmp), "origin", "check", "--shipment", "S1", "--line", "1", "--agreement", "ZZ-FTA",
                "--basis", "exw", "--price", "9.05", "--as-of", "2026-12-17"] + list(extra)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(argv)
        return code, json.loads(buf.getvalue())

    def test_cli_check_writes_sheet_and_summary(self):
        with temp_dir() as tmp:
            self._world(tmp)
            code, out = self._run(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"], "met")
            self.assertEqual(out["words"], "meets the rule on the data given")
            self.assertEqual(out["nom_percent"], "23.20")
            self.assertEqual(out["duty_saved"], 65160)
            folder = shipment.folder(tmp, "S1") / "origin-check"
            self.assertTrue((folder / "BL-1.html").is_file() and (folder / "BL-1.xlsx").is_file())
            summary = json.loads((folder / "BL-1.json").read_text(encoding="utf-8"))
            self.assertEqual(summary, {"result": "met", "as_of": "2026-12-17", "words": "meets the rule on the data given"})
            self.assertFalse((tmp / "documents").exists())  # internal: never in documents/

    def test_cli_check_blocks_bad_input(self):
        with temp_dir() as tmp:
            self._world(tmp)
            for bad in (["--price", "9,05"], ["--price", "-1"]):
                code, out = self._run(tmp, *bad)
                self.assertEqual(code, 2, bad)
            code, out = self._run(tmp, "--lang", "xx")
            self.assertEqual(code, 2)
            self.assertFalse((shipment.folder(tmp, "S1") / "origin-check").exists())

    def test_cli_check_no_landed_input_says_not_known(self):
        with temp_dir() as tmp:
            self._world(tmp)
            (shipment.folder(tmp, "S1") / "landed-input.json").unlink()
            code, out = self._run(tmp)
            self.assertEqual(code, 0, out)
            self.assertIsNone(out["duty_saved"])
            self.assertIn("landed-cost input", out["duty_saved_why"])


class FixRound1Tests(unittest.TestCase):
    def _nom(self, rule, outside, price, basis="exw"):
        m = [origin_rules.Material(None, outside, "USD", "non_originating")]
        return origin_rules.evaluate(rule, "6302", price, "USD", basis, m)

    def test_max_judged_on_exact_value(self):
        mx = {"max_nom_percent": "40", "of": "exw"}
        r = self._nom(mx, 400004, 1000000)  # 40.0004 %
        self.assertEqual(r["nom_percent"], "40.00")
        self.assertEqual(r["result"], "not_met")
        self.assertEqual(self._nom(mx, 400000, 1000000)["result"], "met")  # exactly 40
        self.assertEqual(self._nom(mx, 399996, 1000000)["result"], "met")

    def test_min_rvc_judged_on_exact_value(self):
        mn = {"min_rvc_percent": "40", "of": "fob"}
        r = self._nom(mn, 600004, 1000000, "fob")  # RVC 39.9996 %
        self.assertEqual(r["result"], "not_met")
        self.assertEqual(self._nom(mn, 600000, 1000000, "fob")["result"], "met")  # exactly 40
        self.assertEqual(self._nom(mn, 599996, 1000000, "fob")["result"], "met")

    def test_the_workings_never_contradict_the_result_at_the_bound(self):
        """Final review M10: 40.0004 % shows as 40.00 % when rounded, which reads as "at most 40 %" met; the workings then
        show enough decimals to tell it from the bound."""
        mx = {"max_nom_percent": "40", "of": "exw"}
        over = self._nom(mx, 400004, 1000000)["atoms"][0]["workings"]
        self.assertNotIn("NOM 40.00 %", over)
        self.assertIn("NOM 40.0004 %", over)
        self.assertIn("NOM 40.00 %", self._nom(mx, 400000, 1000000)["atoms"][0]["workings"])  # exactly the bound
        self.assertIn("NOM 38.50 %", self._nom(mx, 385000, 1000000)["atoms"][0]["workings"])  # away from it: 2 places
        mn = {"min_rvc_percent": "40", "of": "fob"}
        under = self._nom(mn, 600004, 1000000, "fob")["atoms"][0]["workings"]
        self.assertIn("regional value 39.9996 %", under)

    def test_hs_pattern_accepts_only_code_forms(self):
        good = json.loads((BOMS / "bom_a.json").read_text(encoding="utf-8"))
        for hs, ok in (("52", True), ("5205", True), ("520512", True), ("52051200", True), ("5205120000", True),
                       ("5", False), ("520", False), ("52051", False), ("5205120", False), ("52a5", False),
                       ("5205\n", False), ("520512000", False)):
            data = copy.deepcopy(good)
            data["materials"][0]["hs"] = hs
            with temp_dir() as tmp:
                if ok:
                    origin_rules.save_bom(tmp, "S", data)
                else:
                    with self.assertRaises(origin_rules.OriginError, msg=repr(hs)):
                        origin_rules.save_bom(tmp, "S", data)

    def test_duty_saved_currency_is_the_landed_inputs(self):
        data = landed_one_line()
        data["currency"] = "EUR"
        with temp_dir() as tmp:
            got = origin_rules.duty_saved_in(data, "ZZ-FTA", 1, TODAY, tmp, [PACKS])
        self.assertIsNotNone(got)
        self.assertEqual(got[1], "EUR")

    def test_cli_duty_currency_not_relabelled(self):
        with temp_dir() as tmp:
            w = CheckCliTests()
            w._world(tmp)
            data = landed_one_line()
            data["currency"] = "EUR"
            (shipment.folder(tmp, "S1") / "landed-input.json").write_text(json.dumps(data), encoding="utf-8")
            code, out = w._run(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["duty_saved_currency"], "EUR")
            html = (shipment.folder(tmp, "S1") / "origin-check" / "BL-1.html").read_text(encoding="utf-8")
            self.assertIn("EUR", html)


if __name__ == "__main__":
    unittest.main()
