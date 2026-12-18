"""Plan 4B neutrality (G1, C25): a Turkish seller's outputs equal the Step 0 snapshot of 0ac6a6c. The only differences
allowed are the renames listed in RENAMES and in the commit messages; the displayed text stays equal."""
import json
import re
import shutil
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import ROOT, demo_profile, temp_dir
from tests.test_golden_demo import build_in
from tests.test_golden_landed_demo import DEMO as LANDED_DEMO, TODAY as LANDED_TODAY, UZ_PACK, run_cli, synthetic_cbu
from tests.test_seller import tr_buyer_report, TR_DATE_TEXT

from caravan.profile import save_profile

BEFORE = ROOT / "tests" / "fixtures" / "neutrality" / "tr_before"

# Task 16b: the origin note of the invoice-data sheet (data-k keys, the HTML class and its CSS rule, C2)
HTML_RENAMES = (('data-k="kdv-text"', 'data-k="origin-note-1"'), ('data-k="kdv-code"', 'data-k="origin-note-code-1"'),
                ('class="kdv"', 'class="origin-note"'), (".kdv {", ".origin-note {"))


def renamed_html(text):
    for old, new in HTML_RENAMES:
        text = text.replace(old, new)
    return text


def before(name):
    return (BEFORE / name).read_text(encoding="utf-8")


class TrOutputsUnchanged(unittest.TestCase):
    def test_tr_outputs_unchanged(self):
        # 1. the invoice-data sheet, 2. the proforma
        with temp_dir() as tmp:
            r = build_in(tmp, "proforma.json", kind="invoice_data")
            self.assertEqual(r.code, 0, r.json)
            self.assertEqual(r.html, renamed_html(before("invoice_data.html")))
        with temp_dir() as tmp:
            r = build_in(tmp, "proforma.json")
            self.assertEqual(r.code, 0, r.json)
            self.assertEqual(r.html, renamed_html(before("proforma.html")))
        # 3. the buyer report of a Turkish seller (Task 16a's rename map)
        want = json.loads(before("buyer_report.json"))
        want["list_status"]["national"] = want["list_status"].pop("masak")
        want["national_list"] = "MASAK and Resmî Gazete lists"
        want["national_date_text"] = dict(TR_DATE_TEXT)
        with temp_dir() as d:
            got = json.loads(json.dumps(tr_buyer_report(d), ensure_ascii=False))
        self.assertEqual(got, want)
        # 4. cost landed, built as tests/test_golden_landed_demo does
        with temp_dir() as tmp:
            data = tmp / "caravan-data"
            data.mkdir()
            shutil.copytree(str(UZ_PACK), str(data / "packs" / "uz"))
            synthetic_cbu(tmp / "cbu.json", "UZS")
            code, out = run_cli("--data", data, "fx", "import", "cbu", tmp / "cbu.json")
            self.assertEqual(code, 0, out)
            save_profile(data, demo_profile(default_langs=["en"]))
            inp = json.loads(LANDED_DEMO.read_text(encoding="utf-8"))
            inp["rates_file"] = sorted((data / "rates").glob("*.json"))[0].relative_to(data).as_posix()
            (tmp / "landed.json").write_text(json.dumps(inp, ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("--data", data, "cost", "landed", tmp / "landed.json", "--today", LANDED_TODAY)
            self.assertEqual(code, 0, out)
            text = json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2).replace(str(tmp).replace("\\", "\\\\"), "<tmp>")
        want = json.loads(before("cost_landed.json"))
        self.assertEqual(json.loads(text), want)


# Task 16d: the engine names no country (addendum §1, G1). Each allowlist entry is (path, token, reason); a path
# ending in "#tr" covers only the "tr" values of that data file (C1).
ENGINE = ROOT / "plugins" / "caravan" / "scripts" / "caravan"
CASE_TOKENS = ("MASAK", "KDV", "G\u0130B", "GIB", "TCMB", "T\u00fcrkiye", "Turkish", "Resm\u00ee Gazete", "Resmi Gazete",
               "e-Fatura")
WORD_TOKENS = ("kdv", "masak", "tcmb")
_WORDS = re.compile(r"(?<![^\W_])(%s)(?![^\W_])" % "|".join(WORD_TOKENS), re.IGNORECASE)
_TURKISH_LANG = ("words.py", "msg.py", "labels.py", "textfold.py", "countries.py")
ALLOWED = (
    [(f, tok, "a rate-source adapter, like ecb (E10)") for f in ("fx.py", "cmd_fx.py") for tok in ("tcmb", "TCMB")]
    + [("packs.py", "tcmb", "a rate-source adapter, like ecb (E10)")]
    + [("data/sources.json", "tcmb", "a rate-source adapter, like ecb (E10)")]
    + [(f, "Turkish", "the language, or the name folding addendum section 7 keeps") for f in _TURKISH_LANG]
    + [(f, "masak", "the legacy alias and old files (addendum section 10)")
       for f in ("buyer.py", "cmd_buyer.py", "report.py", "feasibility.py")]
    + [(f, "KDV", "the Turkish word for VAT") for f in ("data/labels.json#tr", "data/report_texts.json#tr")]
    + [("countries.py", "T\u00fcrkiye", "input-name folding, spec section 7 Kept (C1)"),
       ("data/country_names.json", "Türkiye", "the table of every country's names lists this one too (C1)"),
       ("data/currencies.json", "Turkish", "the currency's name, Turkish lira (C1)"),
       ("data/sources.json", "T\u00fcrkiye", "the rate source's credit (C1)"),
       ("data/sources.json", "TCMB", "the rate source's credit (C1)"),
       ("data/labels.json#tr", "e-Fatura", "the Turkish word for e-invoice, for_e_invoice (C1)")])


def _hits(text):
    found = [tok for tok in CASE_TOKENS if tok in text]
    found += [m.group(1).lower() for m in _WORDS.finditer(text) if m.group(1) not in CASE_TOKENS]
    return found


def _leaves(node, under_tr=False):
    if isinstance(node, str):
        yield under_tr, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _leaves(v, under_tr or k == "tr")
    elif isinstance(node, list):
        for v in node:
            yield from _leaves(v, under_tr)


def engine_hits():
    """(label, token, where) for every token in the engine's code and data."""
    out = []
    for f in sorted(ENGINE.rglob("*.py")):
        rel = f.relative_to(ENGINE).as_posix()
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            out += [(rel, tok, "%s:%d" % (rel, n)) for tok in _hits(line)]
    for f in sorted((ENGINE / "data").glob("*.json")):
        rel = f.relative_to(ENGINE).as_posix()
        for under_tr, text in _leaves(json.loads(f.read_text(encoding="utf-8"))):
            out += [(rel + ("#tr" if under_tr else ""), tok, "%s: %r" % (rel, text[:60])) for tok in _hits(text)]
    return out


class NoCountryInEngine(unittest.TestCase):
    maxDiff = None

    def test_no_country_in_engine(self):
        allowed = {(p, t) for p, t, _ in ALLOWED}
        assert all(reason for _, _, reason in ALLOWED)
        bad = [where + "  [" + tok + "]" for label, tok, where in engine_hits()
               if (label, tok) not in allowed and (label.split("#")[0], tok) not in allowed]
        self.assertEqual(bad, [], "a country is named in the engine; move it to a pack or add an allowlist entry")

    def test_the_grep_catches_a_planted_token(self):
        self.assertEqual(_hits("the MASAK list and kdv"), ["MASAK", "kdv"])
        self.assertEqual(_hits("a Resmi Gazete note"), ["Resmi Gazete"])
        self.assertEqual(_hits("kdvlist is a word, masaks too"), [])


# Task 19: the skill text names no country either (C6). Front-matter `description:` lines are scanned too; only their
# quoted trigger phrases ("GT\u0130P bul", "Caravan'\u0131 kur") are exempt. The one token allowed is "Turkish", where it names the TR document language or says "[TEYİT] in Turkish".
SKILLS = ROOT / "plugins" / "caravan" / "skills"
SKILL_EXTRA_TOKENS = ("GT\u0130P", "GTIP")  # the Turkish tariff code, named only in the TR pack
SKILL_ALLOWLIST = (
    ("export-documents/references/document-rules.md", "Turkish", "names the TR document language"),
    ("landed-cost/SKILL.md", "Turkish", "[TEYİT] in Turkish"),
    ("market-research/SKILL.md", "Turkish", "names the TR document language"),
    ("feasibility/SKILL.md", "Turkish", "[TEY\u0130T] in Turkish; the `--lang tr` report language"),
    ("buyer-check/SKILL.md", "Turkish", "the `--lang tr` report language"),
)


def skill_hits():
    out = []
    for f in sorted(SKILLS.rglob("*.md")):
        rel = f.relative_to(SKILLS).as_posix()
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("description:"):
                line = re.sub(r'"[^"]*"', "", line)  # the quoted trigger phrases stay (addendum section 2)
            found = _hits(line) + [t for t in SKILL_EXTRA_TOKENS if t in line]
            out += [(rel, tok, "%s:%d: %s" % (rel, n, line.strip()[:80])) for tok in found]
    return out


class NoCountryInSkills(unittest.TestCase):
    maxDiff = None

    def test_no_country_in_skills(self):
        assert all(tok == "Turkish" and reason for _, tok, reason in SKILL_ALLOWLIST)
        allowed = {(p, t) for p, t, _ in SKILL_ALLOWLIST}
        bad = ["%s  [%s]" % (where, tok) for label, tok, where in skill_hits() if (label, tok) not in allowed]
        self.assertEqual(bad, [], "a country is named in the skill text; make it neutral, move the fact to a pack's "
                                  "rules, or add an allowlist entry")


class ScanSanity(unittest.TestCase):
    """Plan 4B final review M4: the scans read files, and every allowlist entry still matches something."""

    def test_the_scans_find_files(self):
        self.assertTrue(list(ENGINE.rglob("*.py")))
        self.assertTrue(list((ENGINE / "data").glob("*.json")))
        self.assertTrue(list(SKILLS.rglob("*.md")))

    def test_no_dead_allowlist_entry(self):
        hits = set()
        for label, tok, _ in engine_hits():
            hits.update({(label, tok), (label.split("#")[0], tok)})
        dead = sorted("%s [%s]" % (p, t) for p, t, _ in ALLOWED if (p, t) not in hits)
        self.assertEqual(dead, [], "allowlist entries that match nothing; delete them")
        skill = {(label, tok) for label, tok, _ in skill_hits()}
        self.assertEqual(sorted("%s [%s]" % (p, t) for p, t, _ in SKILL_ALLOWLIST if (p, t) not in skill), [])


if __name__ == "__main__":
    unittest.main()
