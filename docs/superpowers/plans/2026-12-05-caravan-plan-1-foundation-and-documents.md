# Caravan Plan 1: foundation and export documents — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Caravan plugin that installs from its own repo and runs `setup` and `export-documents` for the demo
company: it reads a product Excel, and produces a proforma, an invoice data sheet, a commercial invoice and a
packing list as HTML and Excel in EN, TR, RU or two side by side. Every number comes from the engine and is
read back from the finished file before handover.

**Architecture:** the repo is a one-plugin marketplace; the plugin lives in `plugins/caravan/`. Skills call a
Python standard-library engine through one CLI (`scripts/caravan_cli.py`), which prints JSON on stdout. User data
lives in `caravan-data/` in the user's working folder. Tests live outside the plugin, in `tests/`, and never touch
the network.

**Tech Stack:** Python ≥ 3.9 standard library only (`decimal`, `zipfile`, `xml.etree`, `html`, `json`,
`unittest`); Markdown skills; `claude plugin validate` (local, free).

**Spec:** `docs/superpowers/specs/2026-12-05-caravan-design.md`. Executors read both documents.

## Where this plan sits

The spec is three subsystems, so it gets three plans. Each produces working software on its own:

1. **This plan:** runtime spike, engine core, documents, setup. It also sets up the repo rules (clean-data scan,
   verifier, validate).
2. **Packs and cost:** pack format and loader, the Türkiye and Uzbekistan packs, FX fetchers, the Common High
   Priority List, and the `hs-code`, `landed-cost` and `quotation` skills. It also brings into
   `export-documents` two spec rules that need its data:
   - the rate source and date printed wherever a conversion is shown (§6.2);
   - the Common High Priority List warning, with its golden case (§9.2).

   It settles spec §14 items 4–7.
3. **Market, buyer, feasibility, launch:** the Comtrade and WITS fetchers, market maths and score;
   sanctions lists and GLEIF; the `market-research`, `buyer-check` and `feasibility` skills; the final mark
   and icon; README EN/TR with samples rendered by the engine (§6.5); repo extras; eval cases for every
   skill; the market-screen half of the day-one walk-through (§9.7).

Publishing (spec §9.9, §11) comes after Plan 3 and needs the owner's OK at each step.

Plans 2 and 3 are written when this one is done, because the spike (Task 1) decides how fetching works in
Cowork.

## Global Constraints

- Python 3.9 or newer, standard library only. No `pip install`, no compiled parts. (spec §8)
- Every file read and write uses `encoding="utf-8"`. The CLI calls `sys.stdout.reconfigure(encoding="utf-8")`
  at entry. The owner's console is `cp1254` and crashed on "→" (spec §8).
- Turkish letter case is folded with an explicit table, never by locale. (spec §8)
- Money is integers in the smallest currency unit, never floats. (spec §6.2)
- HS codes are strings, always. (spec §6.2)
- Errors block, warnings inform: the CLI exits 2 when there are errors and writes no final file. (spec §6.2)
- No company data, no UN Comtrade rows, no sanctions-list copies, no ICC Incoterms text, no WCO HS texts in
  the repo, fixtures included. All examples use the fictional demo company. (spec §5, §8; repo `CLAUDE.md`)
- $0 budget: no `claude plugin eval`, no paid calls. Eval cases are written and parse-checked only. (spec §8)
- No push, no publish. Every commit carries the placeholder author email already set in the repo config.
- Documents carry only the user's brand: no "Caravan" and no owner name anywhere in rendered output. (spec §6.5)
- Never hard-code the owner's paths. Tests use `tempfile`.
- A task is done when its tests pass and a reviewer that did not build it has checked it against this plan
  and the spec (spec §9.8): the per-task reviewer of subagent-driven execution, or `caravan-verifier` once
  Task 2 has made it.
- Branch: do all work on `build/plan-1` in `%USERPROFILE%\kervan`. Never touch the owner's other repositories.

## Review Focus

1. **HS codes typed as numbers in Excel.** `0401.10` arrives as `40110`; `6302.10` arrives as `6302.1`. Expected:
   an integer with an odd digit count gets one leading zero plus warning `W_HS_LEADING_ZERO`; a number with a
   fractional part is not guessed (`hs_code=None`, `W_HS_NUMERIC_AMBIGUOUS`). Owner: Task 7.
2. **A product sheet whose header is not on row 1** (a title row, blank rows, merged cells above). Expected:
   the header row is found by synonym matches in the first 10 rows. Owner: Task 7.
3. **Currencies with 0 or 3 decimals** (JPY, KWD), and amount in words for a currency the words table lacks.
   Expected: formatting uses the currency's exponent; words raise `WordsUnavailable` and are never wrong.
   Owners: Tasks 3 and 5.
4. **Finalizing the same document twice** (the user says "final" twice, or the CLI is re-run after a crash).
   Expected: the same number comes back, and the counter never skips or doubles. Owner: Task 8.
5. **Text that breaks HTML, and paths that break shells.** A description such as `Towel <set> & "Co"`, and a
   working folder such as `Dış Ticaret\örnek klasör`. Expected: the text is escaped in HTML, read back
   unchanged, and the CLI works on that path. Owners: Task 9 (tests) and Task 12 (walk-through).

---

## File structure

```
caravan/
  .claude-plugin/marketplace.json        one plugin: ./plugins/caravan
  .claude/agents/caravan-verifier.md      read-only reviewer
  LICENSE                                MIT, "Mehmet Beyazit Mete"
  tools/__init__.py
  tools/clean_scan.py                    deny-list + credential scan
  tools/make_demo_xlsx.py                writes the demo product list as .xlsx (no binaries in the plugin)
  tools/hooks/pre-commit                 runs clean_scan --staged
  tools/check_evals.py                   eval cases parse check
  docs/spikes/2026-12-runtime.md         Task 1 results
  docs/demo-company.md                   fictional names + registry check
  plugins/caravan/
    .claude-plugin/plugin.json
    LICENSE                              same MIT text (the directory reads the plugin folder)
    README.md                            what it runs, reads, sends (directory rule)
    scripts/caravan_cli.py                the only entry point skills call
    scripts/caravan/
      __init__.py  issues.py  io_utf8.py  money.py  numread.py  xlsx.py  words.py  incoterms.py
      profile.py  products.py  docmodel.py  checks.py  numbering.py  labels.py
      render_html.py  render_xlsx.py  readback.py  cli.py
      data/currencies.json  data/incoterms.json  data/labels.json  data/product_headers.json
    skills/setup/SKILL.md  skills/setup/references/profile-fields.md
    skills/export-documents/SKILL.md
    skills/export-documents/references/document-rules.md
    skills/export-documents/references/without-python.md
    examples/demo-company/company.json  products.csv  proforma.json  legal-invoice.json  packing-list.json
    evals/<case>/case.yaml  prompt.md  graders/*.md
  tests/
    __init__.py                          needed by unittest discover with -t .
    helpers.py                           sys.path, temp dirs, demo builders (grows in Tasks 7–10)
    test_clean_scan.py test_money.py test_numread.py test_xlsx.py test_words.py test_incoterms.py
    test_profile.py test_products.py test_checks.py test_numbering.py test_render_readback.py
    test_golden_demo.py test_cli.py test_evals_parse.py
```

Languages (EN, TR, RU) live in the engine (`words.py`, `labels.json`), not in country packs. Amount in words
is code, and the spec requires that "adding a country needs no code" (§6.3), so packs stay data only. The
packs in Plan 2 choose which languages a document offers and add country-specific text.

**Run all tests:** `python -m unittest discover -s tests -t . -v` (from the repo root).

---

### Task 1: Runtime spike (throwaway)

Spec §14 items 1–3. Answers three questions before any engine code:
- Does Python run in Cowork's sandbox and on the owner's Claude Code?
- Is there internet access there?
- Does `${CLAUDE_PLUGIN_ROOT}` work in both?

It also checks a run-time source for HS-6 description texts.

**Files:**
- Create (throwaway, deleted at the end of this task): `spike/kervan-spike/.claude-plugin/plugin.json`,
  `spike/kervan-spike/skills/kervan-spike/SKILL.md`, `spike/kervan-spike/scripts/probe.py`,
  `spike/.claude-plugin/marketplace.json`
- Create (kept): `docs/spikes/2026-12-runtime.md`

- [ ] **Step 1: Write `probe.py`.** It prints one JSON object and nothing else:
  - `python` (version), `executable`, `platform`, `stdout_encoding`;
  - `cwd_writable` (write and delete `caravan-probe.tmp` in the current folder);
  - `plugin_root` (the directory of the script);
  - `net`: for each URL below, `{"status": int | null, "bytes": int, "error": str | null}`, using a GET with
    a 10-second timeout. Print sizes only, never content.

  URLs:
  `https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=860&period=2023&cmdCode=6302&flowCode=M`,
  `https://comtradeapi.un.org/files/v1/app/reference/HS.json`,
  `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml`, `https://www.tcmb.gov.tr/kurlar/today.xml`,
  `https://cbu.uz/ru/arkhiv-kursov-valyut/json/`.
- [ ] **Step 2: Write the spike skill.**
  - `SKILL.md`, name `kervan-spike`. It runs ``python3 "${CLAUDE_PLUGIN_ROOT}/scripts/probe.py"``, then
    `python`, then `py -3`, stopping at the first that works, and reports the JSON verbatim plus which
    command worked.
  - `marketplace.json` in `spike/` lists it with source `./kervan-spike`.
- [ ] **Step 3: Run the probe in this Claude Code session.** Run `python spike/kervan-spike/scripts/probe.py`.
  Expected: JSON with `python` ≥ 3.9 (3.13.13 seen on 2026-12-05), and a status for each URL. Record it.
- [ ] **Step 4: Owner step, Claude Code plugin path.** In a Claude Code session:
  1. `/plugin marketplace add <full path to kervan>\spike`
  2. `/plugin install kervan-spike@kervan-spike`
  3. Ask "run the kervan spike".
  4. Record whether `${CLAUDE_PLUGIN_ROOT}` resolved.
  5. Then `/plugin uninstall kervan-spike@kervan-spike` and `/plugin marketplace remove kervan-spike`.
- [ ] **Step 5: Owner step, Cowork.**
  1. Zip `spike/kervan-spike` to `spike/kervan-spike.zip`.
  2. Add it to Cowork through its plugin settings.
  3. Open a Cowork task on an empty scratch folder and ask "run the kervan spike".
  4. Paste the output back. Record the exact menu path used.
  - If Cowork cannot load a local plugin: paste `probe.py` into a Cowork chat, ask Cowork to save and run it,
    and record that the plugin path is untested.
- [ ] **Step 6: Read the terms for HS-6 descriptions.** Read the UN Comtrade terms for the reference files
  (web). Record whether run-time fetching of `HS.json` is allowed, and the date read.
- [ ] **Step 7: Write `docs/spikes/2026-12-runtime.md`.**
  - A table: environment × (python command, version, cwd writable, plugin root resolved, each URL status).
  - **Decision lines**, fixed by these rules:
    - **Python command order** for the skills.
    - **Fetch path:** "engine fetches" if Cowork reaches the URLs; otherwise "Claude's web tools download to
      `caravan-data/fetched/`, the engine reads the file".
    - **HS-6 description source:** "Comtrade `HS.json` at run time" if both reachable and allowed; otherwise
      "packs only".
  - **Gate:** if Cowork cannot run Python at all, stop here and bring it to the owner. Approach B then works
    in Cowork only through the "not machine-checked" fallback, and the owner decides whether that is
    acceptable.
- [ ] **Step 8: Delete `spike/` (never committed) and commit the results.**

```bash
rm -rf spike
git add docs/spikes/2026-12-runtime.md
git commit -m "Spike: runtime check for Python, network and plugin root in Claude Code and Cowork"
```

---

### Task 2: Repo skeleton, rules and guards

**Files:**
- Create: `.claude-plugin/marketplace.json`, `plugins/caravan/.claude-plugin/plugin.json`,
  `plugins/caravan/README.md`, `LICENSE`, `plugins/caravan/LICENSE`, `.claude/agents/caravan-verifier.md`,
  `tools/__init__.py`, `tools/clean_scan.py`, `tools/hooks/pre-commit`, `tests/__init__.py`, `tests/helpers.py`,
  `tests/test_clean_scan.py`, `plugins/caravan/scripts/caravan/__init__.py`
- Modify: `CLAUDE.md` (Commands section), `progress.md`

**Interfaces:**
- Produces:
  - `tools/clean_scan.py`:
    - `fold(text: str) -> str`: casefold, plus `İ I ı → i`, `Ş→s Ğ→g Ç→c Ö→o Ü→u`, with lower-case forms too.
    - `scan_text(text: str, deny_terms: list[str]) -> list[str]`: the deny terms found, folded on both sides.
    - `credential_hits(text: str) -> list[str]`.
    - CLI `python tools/clean_scan.py [--staged]`:
      - reads the deny-list path from env `CARAVAN_DENYLIST`, one term per line, `#` comments;
      - scans `git ls-files`, or `git diff --cached --name-only` with `--staged`, skipping files that contain
        a NUL byte;
      - exits 0 if clean, 1 with one `path:line: term` per hit, 3 if `CARAVAN_DENYLIST` is unset or the file
        is missing (fail closed).
  - `tests/helpers.py`: `PLUGIN_SCRIPTS: Path`, inserted on `sys.path`; `temp_dir() -> contextmanager[Path]`.
  - `caravan.__version__ = "0.1.0"`.

- [ ] **Step 1: Write the failing tests** in `tests/test_clean_scan.py`.

```python
def test_fold_turkish_and_case(self):
    self.assertEqual(fold("ACME GİZLİ Şirket"), fold("acme gizli sirket"))

def test_scan_text_finds_folded_term(self):
    self.assertEqual(scan_text("Kontak: ACME GİZLİ Ticaret A.Ş.", ["acme gizli ticaret"]), ["acme gizli ticaret"])

def test_scan_text_clean(self):
    self.assertEqual(scan_text("Kurmaca Ev Tekstili", ["acme gizli ticaret"]), [])

def test_credential_shapes(self):
    fake = "sk-" + "a" * 24              # built at run time, so this file itself stays clean
    self.assertTrue(credential_hits("key = " + fake))
    self.assertTrue(credential_hits("Authorization: Bearer " + "b" * 32))
    self.assertEqual(credential_hits("IBAN TR24 0000 0000 0000 0000 0123 45"), [])

def test_cli_fails_closed_without_denylist(self):
    # run tools/clean_scan.py with CARAVAN_DENYLIST removed from env
    self.assertEqual(proc.returncode, 3)

def test_cli_reports_planted_term(self):
    # temp git repo with one committed file containing "Acme Gizli Ticaret", deny-list file with "acme gizli ticaret"
    self.assertEqual(proc.returncode, 1)
    self.assertIn("acme gizli ticaret", proc.stdout)
```

- [ ] **Step 2: Run them to make sure they fail.** Run `python -m unittest tests.test_clean_scan -v`.
  Expected: ERROR, `No module named 'tools.clean_scan'` (or ImportError).
- [ ] **Step 3: Implement `tools/clean_scan.py`.** Credential patterns:
  - `(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['"]?[A-Za-z0-9_\-]{16,}`
  - `sk-[A-Za-z0-9]{20,}`
  - `gh[pousr]_[A-Za-z0-9]{30,}`
  - `Bearer\s+[A-Za-z0-9._\-]{20,}`
- [ ] **Step 4: Run the tests to make sure they pass.** Expected: OK.
- [ ] **Step 5: Create the deny-list outside the repo** (never committed).
  - Path: `%USERPROFILE%\kervan-private\deny-list.txt`.
  - Contents: every name that must never appear: real company and group names, brand names, customer and
    supplier names, people's names, internal system host names, and the owner's private email. Take them
    from the owner's private notes, kept outside this repo. Never write any of them into this plan, a commit
    message or a test.
  - Run `setx CARAVAN_DENYLIST "%USERPROFILE%\kervan-private\deny-list.txt"`.
  - Check: `python tools/clean_scan.py` exits 0 on the current repo.
- [ ] **Step 6: Write the pre-commit hook.** `tools/hooks/pre-commit` (sh) runs
  `python tools/clean_scan.py --staged` and blocks on a non-zero exit. Enable it with
  `git config core.hooksPath tools/hooks`. Check: commit a temp file containing one deny term; the commit is
  refused. Then remove the file.
- [ ] **Step 7: Write the manifests.**
  - `marketplace.json`:
    `{"name":"caravan","owner":{"name":"Mehmet Beyazit Mete"},"metadata":{"description":"Caravan, the export desk for Claude: from market research to the proforma."},"plugins":[{"name":"caravan","source":"./plugins/caravan","description":"The export desk for Claude: market research, buyer checks, HS codes, landed cost, quotations and export documents with numbers that add up."}]}`
  - `plugin.json`: name `caravan`, version `0.1.0`, the same description, author `{"name":"Mehmet Beyazit Mete"}`,
    license `MIT`, no homepage until there is a GitHub handle.
  - `plugins/caravan/README.md`: at least 40 words. It states:
    - what the plugin runs (Python scripts in `scripts/`, standard library only);
    - what it reads (files the user points at, `caravan-data/`);
    - what it writes (`caravan-data/`, the documents);
    - what it sends (nothing in Plan 1; later public-source lookups, listed per source).
- [ ] **Step 8: Write the verifier.** `.claude/agents/caravan-verifier.md`: the same shape as the owner's
  `doctor-verifier`. Read-only; tools Read, Grep, Glob, Bash. Gates:
  - unit tests;
  - `claude plugin validate --strict --profile directory plugins/caravan`;
  - `python tools/clean_scan.py`;
  - `python tools/check_evals.py` (from Task 11 on);
  - readiness: no owner paths, no "Caravan"/owner name in rendered samples.

  Output: `VERDICT: PASS|FAIL`, then `Gates`, then `Diffs vs brief`. Never runs `claude plugin eval`.
- [ ] **Step 9: Validate.** Run `claude plugin validate --strict --profile directory plugins/caravan`.
  Expected: the only failure is `ICON_MISSING`. The icon comes with the final mark in Plan 3; record this in
  `progress.md`.
- [ ] **Step 10: Update the docs.** `CLAUDE.md` Commands: the test command, validate, `clean_scan`,
  `check_evals`. Update `progress.md`.
- [ ] **Step 11: Commit.**

```bash
git add .claude-plugin plugins/caravan LICENSE .claude/agents tools tests CLAUDE.md progress.md
git commit -m "Repo skeleton: marketplace, plugin manifest, verifier, clean-data scan and hook"
```

---

### Task 3: Money

**Files:** Create `plugins/caravan/scripts/caravan/money.py`, `.../data/currencies.json`, `tests/test_money.py`

**Interfaces:**
- Produces:
  - `exponent(currency: str) -> int`. Raises `UnknownCurrency(ValueError)`.
  - `to_minor(value: Decimal | str, currency: str) -> int`. Exact. More decimals than the currency allows
    raises `ValueError`.
  - `line_minor(qty: Decimal, unit_price: Decimal, currency: str) -> int`. ROUND_HALF_UP to the exponent.
  - `allocate(total_minor: int, weights: list[Decimal]) -> list[int]`. Largest remainder; ties go to the
    lower index; all-zero or negative weights raise `ValueError`.
  - `format_number(value: Decimal, places: int, lang: str) -> str`: the same separators as below. It is used
    for weights (2 places) and box counts (0 places).
  - `format_minor(minor: int, currency: str, lang: str) -> str`, built on `format_number`:
    - `en`: `27,840.00`
    - `tr`: `27.840,00`
    - `ru`: `27 840,00` (group separator U+00A0)
  - `currencies.json` is keyed by ISO code. Each entry has `exponent`, plus `words` per language (used in
    Task 5).
    - Currencies: USD, EUR, TRY, UZS, RUB, GBP, CNY, KZT (exponent 2), JPY (0), KWD (3).
    - KWD has no `words`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_demo_lines(self):
    self.assertEqual([line_minor(D(q), D(p), "USD") for q, p in [(1200,"11.90"),(800,"8.70"),(600,"9.05")]],
                     [1428000, 696000, 543000])

def test_four_decimal_unit_price_rounds_half_up(self):
    self.assertEqual(line_minor(D(333), D("0.1255"), "USD"), 4179)

def test_allocate_freight_by_gross_weight(self):
    self.assertEqual(allocate(105000, [D(2040), D(768), D(880)]), [58080, 21866, 25054])

def test_allocate_ties_lower_index_first(self):
    self.assertEqual(allocate(100, [D(1)]*3), [34, 33, 33])
    self.assertEqual(allocate(1000, [D(3)]*3), [334, 333, 333])

def test_allocate_rejects_zero_weights(self):
    with self.assertRaises(ValueError): allocate(100, [D(0), D(0)])

def test_to_minor_rejects_extra_decimals(self):
    with self.assertRaises(ValueError): to_minor("1050.005", "USD")
    self.assertEqual(to_minor("1050", "USD"), 105000)

def test_format(self):
    self.assertEqual(format_minor(2784000, "USD", "en"), "27,840.00")
    self.assertEqual(format_minor(2784000, "USD", "tr"), "27.840,00")
    self.assertEqual(format_minor(2784000, "USD", "ru"), "27\u00a0840,00")
    self.assertEqual(format_number(D("3480"), 2, "en"), "3,480.00")
    self.assertEqual(format_number(D("210"), 0, "tr"), "210")

def test_other_exponents(self):  # Review Focus 3
    self.assertEqual(format_minor(1234567, "KWD", "tr"), "1.234,567")
    self.assertEqual(format_minor(150000, "JPY", "en"), "150,000")
    with self.assertRaises(UnknownCurrency): exponent("XYZ")
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_money -v`. Expected: ImportError.
- [ ] **Step 3: Implement.** `money.py` and `currencies.json` with the signatures above (`decimal` only).
- [ ] **Step 4: Run to pass.** Expected: OK.
- [ ] **Step 5: Commit.** Message: `Engine: money in minor units, formatting and exact cost split`.

---

### Task 4: Reading numbers and Excel files

**Files:** Create `.../caravan/numread.py`, `.../caravan/xlsx.py`, `tests/test_numread.py`, `tests/test_xlsx.py`

**Interfaces:**
- Produces:
  - `numread.read_number_column(cells: list[str | int | float | None]) -> list[Decimal | None]`:
    - numeric cells are taken as they are (`Decimal(repr(x))` for floats);
    - empty cells become `None`;
    - text cells are read by `detect_locale`;
    - raises `AmbiguousColumn(ValueError)` with `.examples: list[str]`.
  - `numread.detect_locale(texts: list[str]) -> str`, one of `"tr"`, `"us"`, `"plain"`. Evidence rules, per
    value:
    - Both separators present: the rightmost one is the decimal separator.
    - The same separator twice or more is grouping, which is evidence for the other locale.
    - One separator followed by exactly 3 digits gives no evidence.
    - One separator followed by 1–2 or 4+ digits is the decimal separator.
    - For the whole column: one-sided evidence wins; conflicting evidence, or no evidence while ambiguous
      values exist, raises `AmbiguousColumn`; all-integer text is `"plain"`.
  - `xlsx.sheet_names(path: str) -> list[str]`.
  - `xlsx.read_sheet(path: str, sheet: str | None = None) -> list[list[str | int | float | None]]`:
    - handles shared strings, inline strings, numbers and booleans (as `"TRUE"`/`"FALSE"`);
    - places cells by their reference (`C7`), so gaps become `None`.
  - `xlsx.write_workbook(path: str, sheets: list[tuple[str, list[list[str | int | Decimal | None]]]]) -> None`:
    - `int`/`Decimal` are written as numeric values, strings as inline strings;
    - one bold header row;
    - no formulas.

- [ ] **Step 1: Write the failing tests.**

```python
def test_tr_column(self):
    self.assertEqual(read_number_column(["1.234,56", "12,5", "3.000"]), [D("1234.56"), D("12.5"), D("3000")])

def test_us_column(self):
    self.assertEqual(read_number_column(["1,234.56", "3,000"]), [D("1234.56"), D("3000")])

def test_trap_1000x(self):          # a lone "1.234" in a TR column is one thousand, not one point two
    self.assertEqual(read_number_column(["1.234", "7,25"])[0], D("1234"))

def test_grouping_only(self):
    self.assertEqual(read_number_column(["1.234.567"]), [D("1234567")])

def test_ambiguous(self):
    with self.assertRaises(AmbiguousColumn): read_number_column(["3.000", "4.500"])
    with self.assertRaises(AmbiguousColumn): read_number_column(["1.234,56", "1,234.56"])

def test_numeric_cells_and_blanks(self):
    self.assertEqual(read_number_column([12.5, None, ""]), [D("12.5"), None, None])

def test_xlsx_round_trip(self):
    write_workbook(p, [("Ürünler", [["SKU", "Açıklama", "Fiyat"], ["BL-01", "Nevresim <takım> & \"set\"", D("11.90")]])])
    self.assertEqual(sheet_names(p), ["Ürünler"])
    self.assertEqual(read_sheet(p), [["SKU", "Açıklama", "Fiyat"], ["BL-01", "Nevresim <takım> & \"set\"", 11.9]])

def test_xlsx_gaps_by_reference(self):
    # hand-built minimal xlsx (zipfile) with cells A1 and C1 only
    self.assertEqual(read_sheet(p)[0], ["a", None, "c"])
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_numread tests.test_xlsx -v`. Expected: ImportError.
- [ ] **Step 3: Implement both modules** with the signatures above (`zipfile`, `xml.etree.ElementTree`). The
  workbook writer emits the minimum valid package:
  - `[Content_Types].xml`, `_rels/.rels`, `xl/workbook.xml`, `xl/_rels/workbook.xml.rels`,
    `xl/styles.xml` (bold font for row 1), `xl/worksheets/sheetN.xml`.
- [ ] **Step 4: Run to pass.** Also open one written file in Excel or LibreOffice, if either is installed, to
  confirm it opens without a repair prompt. Record the result.
- [ ] **Step 5: Commit.** Message: `Engine: number reading by measured locale; minimal xlsx read and write`.

---

### Task 5: Amount in words (EN, TR, RU)

**Files:** Create `.../caravan/words.py`; modify `.../data/currencies.json` (add `words`); create `tests/test_words.py`

**Interfaces:**
- Consumes: `money.exponent`, `currencies.json`.
- Produces: `amount_in_words(minor: int, currency: str, lang: str) -> str`; raises `WordsUnavailable(ValueError)`
  when the currency has no words for that language.
- `words` shape per currency and language:
  - `en`: `{"major": [singular, plural], "minor": [singular, plural]}`.
  - `tr`: `{"major": str, "minor": str}` (Turkish does not pluralise after numbers).
  - `ru`: `{"major": [one, few, many], "major_gender": "m"|"f", "minor": [one, few, many], "minor_gender": "m"|"f"}`.
- Formats:
  - EN: `"<Words> <major> and <NN> <minor>"`, capitalised.
  - TR: `"Yalnız <words> <major> <NN> <minor>"`.
  - RU: `"<Words> <major-form> <NN> <minor-form>"`, capitalised.

  Minor units are always two digits, as figures. Russian forms follow the last two digits (11–14 → many).
  Russian thousands are feminine; 1 000 is "одна тысяча".

- [ ] **Step 1: Write the failing tests** (exact strings).

```python
CASES = [
 (2784000, "USD", "en", "Twenty-seven thousand eight hundred forty US dollars and 00 cents"),
 (2784000, "USD", "tr", "Yalnız yirmi yedi bin sekiz yüz kırk ABD doları 00 sent"),
 (2784000, "USD", "ru", "Двадцать семь тысяч восемьсот сорок долларов США 00 центов"),
 (100,     "USD", "en", "One US dollar and 00 cents"),
 (100105,  "EUR", "en", "One thousand one euros and 05 cents"),
 (50,      "USD", "en", "Zero US dollars and 50 cents"),
 (100000,  "TRY", "tr", "Yalnız bin Türk lirası 00 kuruş"),
 (1100,    "TRY", "tr", "Yalnız on bir Türk lirası 00 kuruş"),
 (2100,    "RUB", "ru", "Двадцать один рубль 00 копеек"),
 (201,     "RUB", "ru", "Два рубля 01 копейка"),
 (2200,    "TRY", "ru", "Двадцать две турецкие лиры 00 курушей"),
 (100000,  "TRY", "ru", "Одна тысяча турецких лир 00 курушей"),
 (1112,    "RUB", "ru", "Одиннадцать рублей 12 копеек"),
 (100000000, "UZS", "ru", "Один миллион узбекских сумов 00 тийинов"),
]
def test_cases(self):
    for minor, cur, lang, want in CASES:
        with self.subTest(cur=cur, lang=lang, minor=minor):
            self.assertEqual(amount_in_words(minor, cur, lang), want)

def test_unavailable_is_an_error_not_a_guess(self):   # Review Focus 3
    with self.assertRaises(WordsUnavailable): amount_in_words(1000, "KWD", "en")
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_words -v`. Expected: ImportError.
- [ ] **Step 3: Implement `words.py`** and the `words` entries (USD, EUR, TRY, UZS, RUB in all three
  languages; GBP, CNY, KZT in EN only). Spelling:
  - EN: hyphens for 21–99, no "and" inside the number.
  - TR: 100 is "yüz" and 1000 is "bin" (no "bir"); 1 000 000 is "bir milyon".
- [ ] **Step 4: Run to pass.** Expected: OK.
- [ ] **Step 5: Commit.** Message: `Engine: amount in words in English, Turkish and Russian`.

---

### Task 6: Incoterms rules

**Files:** Create `.../caravan/incoterms.py`, `.../data/incoterms.json`, `tests/test_incoterms.py`

**Interfaces:**
- Produces:
  - `incoterms.json`: for each of `EXW FCA FAS FOB CFR CIF CPT CIP DAP DPU DDP`, a `seller_pays` list drawn
    from `export_clearance`, `main_carriage`, `insurance`, `unloading_at_destination`, `import_clearance`,
    plus `sea_only: bool`. Which costs each rule puts on the seller, as facts; no ICC wording.
    - EXW: none.
    - FCA, FAS, FOB: export clearance.
    - CFR, CPT: + main carriage.
    - CIF, CIP: + insurance.
    - DAP: export clearance and main carriage.
    - DPU: + unloading.
    - DDP: export clearance, main carriage and import clearance (unloading stays with the buyer).
    - `sea_only` for FAS, FOB, CFR, CIF.
  - `is_rule(rule: str) -> bool`; `includes(rule: str, component: str) -> bool`.
  - `mode_warnings(rule: str, mode: str, place_is_inland: bool) -> list[str]`: returns `["W_SEA_RULE_INLAND"]`
    when `sea_only` and (`mode != "sea"` or `place_is_inland`), else `[]`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_exw_excludes_freight_and_insurance(self):
    self.assertFalse(includes("EXW", "main_carriage")); self.assertFalse(includes("EXW", "insurance"))

def test_cip_includes_insurance_cpt_does_not(self):
    self.assertTrue(includes("CIP", "insurance")); self.assertFalse(includes("CPT", "insurance"))
    self.assertTrue(includes("CPT", "main_carriage"))

def test_cif_tashkent_warns(self):
    self.assertEqual(mode_warnings("CIF", "road", True), ["W_SEA_RULE_INLAND"])
    self.assertEqual(mode_warnings("CIP", "road", True), [])
    self.assertEqual(mode_warnings("FOB", "sea", False), [])

def test_unknown_rule(self):
    self.assertFalse(is_rule("CNF"))
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_incoterms -v`. Expected: ImportError.
- [ ] **Step 3: Implement** with the signatures above.
- [ ] **Step 4: Run to pass.** Expected: OK.
- [ ] **Step 5: Commit.** Message: `Engine: Incoterms 2020 cost table and sea-only warning`.

---

### Task 7: Company profile and product import

**Files:** Create `.../caravan/issues.py`, `.../caravan/io_utf8.py`, `.../caravan/profile.py`,
`.../caravan/products.py`, `.../data/product_headers.json`, `tests/test_profile.py`, `tests/test_products.py`

**Interfaces:**
- Consumes: `numread.read_number_column`, `xlsx.read_sheet`, `xlsx.sheet_names`.
- Produces:
  - `issues.Issue`: dataclass with `code: str`, `severity: str` (`"error"` or `"warning"`), `message: str`
    (English), `line: int | None = None`. Also `errors(issues) -> list[Issue]`.
  - `io_utf8`: `setup_stdout() -> None`; `read_json(path: Path) -> Any`; `atomic_write_json(path: Path, obj: Any) -> None`
    (temp file in the same folder, then `os.replace`); `atomic_write_text(path: Path, text: str) -> None`.
    Decimals are serialised as strings.
  - `profile.BankAccount`: dataclass with `bank: str`, `branch: str | None`, `iban: str`, `swift: str | None`,
    `currency: str`.
  - `profile.Profile`: dataclass with
    - `name: str`, `address_lines: list[str]`, `country: str` (ISO-2);
    - `tax_office: str | None`, `tax_id: str | None`;
    - `phone: str | None`, `email: str | None`, `website: str | None`;
    - `banks: list[BankAccount]`, `logo_path: str | None`;
    - `brand_colour: str = "#2F3B45"`, `default_langs: list[str] = ["en"]`, `proforma_prefix: str = "PI"`.
  - `profile.load_profile(data_dir: Path) -> Profile` and `save_profile(data_dir: Path, p: Profile) -> None`,
    stored in `company.json`.
  - `profile.iban_valid(iban: str) -> bool`: mod 97, spaces ignored.
  - `profile.validate_profile(p: Profile) -> list[Issue]`. Codes: `E_IBAN_CHECKSUM` (one per bank),
    `E_COLOUR_FORMAT` (not `#RRGGBB`), `W_COLOUR_CONTRAST` (contrast with white below 4.5), `E_NO_NAME`,
    `E_LANG` (not in `en`, `tr`, `ru`).
  - `products.Product`: dataclass with `sku: str`, `description: str`, `hs_code: str | None`, `unit: str`,
    `pcs_per_box: int | None`, `net_kg_per_unit: Decimal | None`, `gross_kg_per_box: Decimal | None`,
    `unit_price: Decimal | None`, `currency: str | None`, `origin: str | None`.
  - `products.ImportResult`: dataclass with `products: list[Product]`, `issues: list[Issue]`,
    `mapping_used: dict[str, str]`, `header_row: int` (0-based).
  - `products.import_products(path: str, sheet: str | None = None, mapping: dict[str, str] | None = None) -> ImportResult`.
    `.csv` is read with `csv` (delimiter sniffed, `;` or `,`); `.xlsx` through `xlsx.read_sheet`. The header
    row is the row among the first 10 with the most synonym matches (Review Focus 2).
  - `product_headers.json`: field → synonyms (TR/EN, case and Turkish letters folded). For example:
    - `sku`: `["sku", "ürün kodu", "kod", "code", "item code", "stok kodu"]`
    - `hs_code`: `["gtip", "hs", "hs code", "gtip no", "customs code"]`
  - `products.save_products(data_dir: Path, items: list[Product]) -> None` and
    `load_products(data_dir: Path) -> list[Product]`, stored in `products.json`.
  - HS cells:
    - Text: dots and spaces removed; digits only; length 6, 8, 10 or 12, otherwise `W_HS_LENGTH`.
    - A number without a fractional part: if its digit count is odd, prepend `"0"` and add `W_HS_LEADING_ZERO`.
    - A number with a fractional part: `None` and `W_HS_NUMERIC_AMBIGUOUS` (Review Focus 1).
  - Other codes: a duplicate SKU is `E_DUPLICATE_SKU`; a missing description is `E_NO_DESCRIPTION`; an
    ambiguous number column is `E_AMBIGUOUS_NUMBERS`, naming the column and examples.
  - `tests/helpers.py` gains `bank(**overrides) -> BankAccount` and `demo_profile(**overrides) -> Profile`:
    the fictional demo company, with IBAN `TR24 0000 0000 0000 0000 0123 45` and brand colour `#6B2E4F`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_iban(self):
    self.assertTrue(iban_valid("TR24 0000 0000 0000 0000 0123 45"))
    self.assertFalse(iban_valid("TR24 0000 0000 0000 0000 0123 46"))

def test_validate_profile_codes(self):
    p = demo_profile(brand_colour="#EEEEEE", banks=[bank(iban="TR240000000000000000012346")])
    self.assertEqual(sorted(i.code for i in validate_profile(p)), ["E_IBAN_CHECKSUM", "W_COLOUR_CONTRAST"])

def test_profile_round_trip_turkish_text(self):
    save_profile(d, demo_profile(name="Kurmaca Ev Tekstili A.Ş.")); self.assertEqual(load_profile(d).name, "Kurmaca Ev Tekstili A.Ş.")

def test_header_not_on_first_row(self):          # Review Focus 2
    # xlsx: row0 "ÜRÜN LİSTESİ 2026", row1 blank, row2 headers "Ürün Kodu | Açıklama | GTİP | Koli içi adet | Birim Fiyat"
    r = import_products(p); self.assertEqual(r.header_row, 2); self.assertEqual(r.mapping_used["hs_code"], "GTİP")

def test_hs_numeric_cells(self):                  # Review Focus 1
    # xlsx numeric cells: 630221 / 40110 / 6302.1
    hs = [x.hs_code for x in r.products]
    self.assertEqual(hs, ["630221", "040110", None])
    self.assertEqual([i.code for i in r.issues], ["W_HS_LEADING_ZERO", "W_HS_NUMERIC_AMBIGUOUS"])

def test_tr_price_text_column(self):
    # csv ";" with prices "11,90" "8,70" "1.009,05"
    self.assertEqual([x.unit_price for x in r.products], [D("11.90"), D("8.70"), D("1009.05")])

def test_ambiguous_price_column_is_an_error(self):
    # prices "3.000" "4.500" -> one E_AMBIGUOUS_NUMBERS naming the column
    self.assertEqual([i.code for i in r.issues], ["E_AMBIGUOUS_NUMBERS"])
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_profile tests.test_products -v`. Expected: ImportError.
- [ ] **Step 3: Implement** the modules with the signatures above.
- [ ] **Step 4: Run to pass.** Expected: OK.
- [ ] **Step 5: Commit.** Message: `Engine: company profile with IBAN check; product import from Excel or CSV`.

---

### Task 8: Document model, checks and numbering

**Files:** Create `.../caravan/docmodel.py`, `.../caravan/checks.py`, `.../caravan/numbering.py`,
`tests/test_checks.py`, `tests/test_numbering.py`

**Interfaces:**
- Consumes: `money.*`, `incoterms.*`, `issues.Issue`, `io_utf8.atomic_write_json`.
- Produces:
  - `docmodel.Party`: dataclass with `name: str`, `address_lines: list[str]`, `country: str`,
    `tax_id: str | None = None`.
  - `docmodel.DocLine`: dataclass with `no: int`, `sku: str | None`, `description: str`, `hs_code: str | None`,
    `qty: Decimal`, `unit: str`, `unit_price: Decimal`, `boxes: int | None`, `pcs_per_box: int | None`,
    `net_kg: Decimal | None`, `gross_kg: Decimal | None`, `origin: str | None`.
  - `docmodel.LegalInvoice`: dataclass with `number: str`, `date: str` (ISO), `total_minor: int`,
    `line_totals_minor: list[int]`.
  - `docmodel.DocInput`: dataclass with
    - `kind: str`, one of `proforma`, `invoice_data`, `commercial_invoice`, `packing_list`;
    - `doc_id: str`, `buyer: Party | None`, `currency: str`, `incoterm: str`, `named_place: str`;
    - `mode: str`, one of `sea`, `road`, `rail`, `air`, `multimodal`; `place_is_inland: bool`;
    - `lines: list[DocLine]`, `freight: Decimal | None`, `insurance: Decimal | None`;
    - `payment_terms: str | None`, `validity_days: int | None`, `langs: list[str]` (1 or 2), `issue_date: str`;
    - `legal_invoice: LegalInvoice | None`, `ref: str | None` (the invoice or proforma number a packing list
      refers to), `notes: list[str]`.
  - `docmodel.load_doc_input(path: Path) -> DocInput`. JSON, with decimals as strings.
  - `docmodel.Totals`: dataclass with `line_minor: list[int]`, `goods_minor: int`, `freight_minor: int`,
    `insurance_minor: int`, `total_minor: int`, `boxes: int`, `net_kg: Decimal`, `gross_kg: Decimal`.
  - `docmodel.compute_totals(doc: DocInput) -> Totals`. Line amounts come from `line_minor`; goods is the sum
    of the lines; total is goods + freight + insurance; weights and boxes are summed over lines that have them.
  - `checks.check(doc: DocInput, totals: Totals) -> list[Issue]`.
    - Errors:
      - `E_NO_BUYER`, `E_NO_LINES`, `E_QTY_NOT_POSITIVE`, `E_PRICE_NEGATIVE`, `E_WEIGHT_NEGATIVE`;
      - `E_UNKNOWN_INCOTERM`, `E_UNKNOWN_CURRENCY`, `E_LANGS` (more than 2, or not in en/tr/ru);
      - `E_COST_NOT_IN_RULE`: freight > 0 when the rule excludes `main_carriage`, or insurance > 0 when it
        excludes `insurance`;
      - `E_LEGAL_MISSING`: a `commercial_invoice` without `legal_invoice`;
      - `E_LEGAL_MISMATCH`: a total or any line differs from `legal_invoice`, by even 1 minor unit, or the
        line count differs.
    - Warnings:
      - `W_QTY_BOXES`: qty ≠ boxes × pcs_per_box when both are set;
      - `W_NET_GT_GROSS`;
      - `W_MISSING_HS`;
      - `W_SEA_RULE_INLAND`, from `incoterms.mode_warnings`;
      - `W_INSURANCE_MISSING`: CIF or CIP with no insurance amount.
    - `invoice_data` never carries a number; a `packing_list` is preliminary (`W_PL_PRELIMINARY`, and the
      preliminary mark on the HTML and the workbook) when `ref` is `None` or `ref` is a proforma number: one
      recorded in the data folder's `counters.json` (any status, with or without " Rev. n"), or one shaped like
      the proforma series `<prefix>-YYYY-NNNN` with an optional " Rev. n". A `ref` that is a tax invoice number
      is not preliminary (design spec §6.2). `check` takes the answer as its `preliminary` argument.
  - `numbering.Counter(data_dir: Path)`, with state in `counters.json`:
    - `finalize(doc_id: str, prefix: str, year: int) -> str`: returns `PI-2026-0001`; the same `doc_id` always
      returns the same number (Review Focus 4).
    - `revise(number: str) -> str`: returns `"PI-2026-0007 Rev. 1"`, then `"Rev. 2"`.
    - `cancel(number: str) -> None`.
    - `status(number: str) -> str`, one of `issued`, `cancelled`, `unknown`.
    - A cancelled number is never issued again.

- [ ] **Step 1: Write the failing tests.**

```python
def test_exw_with_freight_blocks(self):
    d = demo_doc(incoterm="EXW", named_place="Istanbul", freight=D("1050"))
    self.assertIn("E_COST_NOT_IN_RULE", codes(check(d, compute_totals(d))))

def test_cpt_with_insurance_blocks_cip_without_insurance_warns(self):
    self.assertIn("E_COST_NOT_IN_RULE", codes_for(demo_doc(incoterm="CPT", insurance=D("120"))))
    self.assertIn("W_INSURANCE_MISSING", codes_for(demo_doc(incoterm="CIP", insurance=None)))

def test_cif_tashkent_warns_only(self):
    c = codes_for(demo_doc(incoterm="CIF", mode="road", place_is_inland=True))
    self.assertIn("W_SEA_RULE_INLAND", c); self.assertFalse(any(x.startswith("E_") for x in c))

def test_qty_boxes_and_net_gross_are_warnings(self):
    c = codes_for(demo_doc(line_overrides={0: dict(qty=D(1199)), 1: dict(net_kg=D(800), gross_kg=D(768))}))
    self.assertIn("W_QTY_BOXES", c); self.assertIn("W_NET_GT_GROSS", c)

def test_commercial_invoice_needs_and_matches_legal_invoice(self):
    self.assertIn("E_LEGAL_MISSING", codes_for(demo_doc(kind="commercial_invoice")))
    li = LegalInvoice("GIB2026000000123", "2026-12-10", 2784001, [1428000, 696000, 543000])   # 1 cent off
    self.assertIn("E_LEGAL_MISMATCH", codes_for(demo_doc(kind="commercial_invoice", legal_invoice=li)))

def test_demo_totals(self):
    t = compute_totals(demo_doc())
    self.assertEqual((t.goods_minor, t.total_minor, t.boxes, t.net_kg, t.gross_kg),
                     (2667000, 2784000, 210, D("3480"), D("3688")))

def test_numbering(self):
    c = Counter(d)
    self.assertEqual(c.finalize("doc-a", "PI", 2026), "PI-2026-0001")
    self.assertEqual(c.finalize("doc-a", "PI", 2026), "PI-2026-0001")       # Review Focus 4
    self.assertEqual(c.finalize("doc-b", "PI", 2026), "PI-2026-0002")
    self.assertEqual(c.revise("PI-2026-0001"), "PI-2026-0001 Rev. 1")
    self.assertEqual(c.revise("PI-2026-0001"), "PI-2026-0001 Rev. 2")
    c.cancel("PI-2026-0002"); self.assertEqual(c.status("PI-2026-0002"), "cancelled")
    self.assertEqual(c.finalize("doc-c", "PI", 2026), "PI-2026-0003")
    self.assertEqual(c.finalize("doc-d", "PI", 2027), "PI-2027-0001")
    self.assertEqual(Counter(d).finalize("doc-a", "PI", 2026), "PI-2026-0001")  # state survives reload
    with self.assertRaises(ValueError):                                         # cancelled number is never re-issued
        c.finalize("doc-b", "PI", 2026)
```

`finalize` for a `doc_id` whose number was cancelled raises ValueError: the document needs a new `doc_id`.

`tests/helpers.py` gains three helpers:
- `codes(issues) -> list[str]`;
- `codes_for(doc) -> list[str]`, which is `codes(check(doc, compute_totals(doc)))`;
- `demo_doc(**overrides) -> DocInput`. It takes `line_overrides={index: {field: value}}` for single lines.

`demo_doc` builds the demo proforma:
- `doc_id` `"demo-proforma"`, issue date `2026-12-05`, USD, langs `["en"]`;
- the three lines from the spec preview (1 200 × 11.90, 800 × 8.70, 600 × 9.05);
- CIP Tashkent, road, inland;
- freight 1 050.00 and insurance 120.00;
- these boxes and weights:

| Line | Boxes | Pieces per box | Net kg | Gross kg |
|---|---|---|---|---|
| 1 | 120 | 10 | 1 920 | 2 040 |
| 2 | 40 | 20 | 720 | 768 |
| 3 | 50 | 12 | 840 | 880 |

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_checks tests.test_numbering -v`. Expected: ImportError.
- [ ] **Step 3: Implement** the three modules with the signatures above.
- [ ] **Step 4: Run to pass.** Expected: OK.
- [ ] **Step 5: Commit.** Message: `Engine: document model, blocking checks, one invoice per shipment, numbering`.

---

### Task 9: Rendering, read-back and the CLI

**Files:** Create `.../caravan/labels.py`, `.../data/labels.json`, `.../caravan/render_html.py`,
`.../caravan/render_xlsx.py`, `.../caravan/readback.py`, `.../caravan/cli.py`, `plugins/caravan/scripts/caravan_cli.py`,
`tests/test_render_readback.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `labels.label(key: str, lang: str) -> str`. `labels.json` holds `en`, `tr` and `ru` for at least:
    `proforma_invoice commercial_invoice packing_list invoice_data_sheet draft draft_not_invoice seller buyer
    number date valid_until terms payment description hs_code qty unit unit_price amount goods freight
    insurance total say boxes net_weight gross_weight bank preliminary ref`.
    Exact copy for `draft_not_invoice`:
    - `en`: "DRAFT — NOT AN INVOICE"
    - `tr`: "TASLAK — FATURA DEĞİLDİR"
    - `ru`: "ПРОЕКТ — НЕ ЯВЛЯЕТСЯ СЧЁТОМ"
  - `render_html.render_html(doc: DocInput, totals: Totals, profile: Profile, number: str | None) -> str`:
    - A4 print CSS; the user's `brand_colour`; the logo as a data URI when `logo_path` is set.
    - Every value is escaped with `html.escape`.
    - Machine-readable spans for read-back: `data-k="number"`, `"total"`, `"words"`, `"boxes"`, `"net"`,
      `"gross"`, and `<span data-k="line-amount" data-line="<no>">6,960.00</span>`. Values are formatted in
      `langs[0]`: money with `format_minor`, weights with `format_number(…, 2, …)`, boxes with
      `format_number(…, 0, …)`.
    - When `number is None`, a `draft` banner. `invoice_data` always shows `draft_not_invoice` and never a
      number.
    - Bilingual labels read `"English / Русский"`.
    - The output contains neither "Caravan" nor the owner's name.
  - `render_xlsx.render_xlsx(path: Path, doc: DocInput, totals: Totals, profile: Profile, number: str | None) -> None`:
    - one sheet named after the document kind;
    - line amounts and totals as numeric cells (major units, `Decimal`);
    - the words row as text.
  - `readback.expected_values(doc: DocInput, totals: Totals, number: str | None) -> dict[str, Any]`: keys
    `number`, `total`, `words`, `boxes`, `net`, `gross`, `line_amounts` (list), formatted exactly as rendered.
  - `readback.read_html(html: str) -> dict[str, Any]` (`html.parser`, `data-k` spans) and
    `readback.read_doc_xlsx(path: Path) -> dict[str, Any]` (total and line amounts as `Decimal`).
  - `readback.compare(expected: dict, found: dict) -> list[Issue]`: `E_READBACK_MISMATCH` per differing key.
  - `readback.match_packing_to_invoice(pl: DocInput, inv: DocInput) -> list[Issue]`: `E_PL_MISMATCH` when
    lines (by SKU, or by description when there is no SKU), quantities, boxes or weights differ.
  - The CLI, `python caravan_cli.py <command> [--data DIR]`. `--data` defaults to `./caravan-data`. It prints
    one JSON object on stdout and exits 0 when OK, 2 when blocked by errors, 1 on a crash.
    - `env` → `{"python": "...", "data_dir": "...", "data_dir_exists": bool}`
    - `profile-check` → `{"issues": [...]}`
    - `import-products FILE [--sheet S]` → writes `products.json` and returns `{"count", "mapping_used",
      "header_row", "issues"}`
    - `doc build INPUT.json [--final] [--out DIR]`, in this order:
      1. check; on errors, exit 2 with `{"errors": [...], "warnings": [...]}`, no files and no number;
      2. with `--final`, decide the number shown:
         - `proforma`: `Counter.finalize(doc_id, profile.proforma_prefix, year of issue_date)`;
         - `commercial_invoice`: `legal_invoice.number` (no counter);
         - `packing_list`: none of its own; it shows `ref`;
         - `invoice_data`: never a number;

         Without `--final`, no number and a draft banner.
      3. render `<out>/<kind>_<number or doc_id>.html` and `.xlsx`. `--out` defaults to `caravan-data/documents/`.
         File names use the kind and the full number, so `PI-2026-0007 Rev. 1` never overwrites the earlier
         revision, and a commercial invoice and its packing list (same number) never overwrite each other;
      4. read both back; any mismatch is exit 2 and the files are deleted;
      5. return `{"number", "files", "warnings", "readback": "ok"}`.
    - `doc revise NUMBER INPUT.json [--out DIR]`: proforma only; same as `build --final` with the revised
      number.
    - `doc cancel NUMBER`
    - `doc match-packing PL.json INVOICE.json`

- [ ] **Step 1: Write the failing tests.**

```python
def test_html_values_read_back(self):
    d = demo_doc(langs=["en"]); t = compute_totals(d); html = render_html(d, t, demo_profile(), "PI-2026-0001")
    self.assertEqual(compare(expected_values(d, t, "PI-2026-0001"), read_html(html)), [])
    self.assertIn("27,840.00", html)
    self.assertIn("Twenty-seven thousand eight hundred forty US dollars and 00 cents", html)

def test_planted_wrong_line_is_caught(self):
    html = html.replace('data-k="line-amount" data-line="2">6,960.00', 'data-k="line-amount" data-line="2">6,690.00')
    self.assertEqual(codes(compare(expected_values(d, t, n), read_html(html))), ["E_READBACK_MISMATCH"])

def test_escaping(self):                                   # Review Focus 5
    d = demo_doc(line_overrides={0: dict(description='Towel <set> & "Co"')})
    html = render_html(d, compute_totals(d), demo_profile(), None)
    self.assertIn("Towel &lt;set&gt; &amp; &quot;Co&quot;", html); self.assertNotIn("<set>", html)

def test_no_caravan_or_owner_in_output(self):
    for kind in ("proforma", "invoice_data", "packing_list"):
        html = render_html(demo_doc(kind=kind), ...)
        self.assertNotIn("caravan", html.lower()); self.assertNotIn("beyazit", html.lower())

def test_invoice_data_is_draft_without_number(self):
    html = render_html(demo_doc(kind="invoice_data", langs=["tr"]), t, p, None)
    self.assertIn("TASLAK — FATURA DEĞİLDİR", html); self.assertNotIn('data-k="number"', html)

def test_xlsx_values(self):
    render_xlsx(p, d, t, prof, "PI-2026-0001"); v = read_doc_xlsx(p)
    self.assertEqual((v["total"], v["line_amounts"]), (D("27840.00"), [D("14280.00"), D("6960.00"), D("5430.00")]))

def test_packing_list_matches_invoice(self):
    self.assertEqual(match_packing_to_invoice(demo_doc(kind="packing_list", ref="GIB2026000000123"), demo_doc()), [])
    self.assertEqual(codes(match_packing_to_invoice(demo_doc(kind="packing_list", line_overrides={2: dict(boxes=49)}), demo_doc())), ["E_PL_MISMATCH"])

# tests/test_cli.py — subprocess, sys.executable, cwd = temp folder named "Dış Ticaret/örnek klasör"  (Review Focus 5)
# run_cli(*args, env=None, cwd=None) -> CliResult(code: int, json: dict) goes in tests/helpers.py (Task 10 reuses it)
def test_build_draft_then_final(self):
    r = run_cli("doc", "build", "proforma.json"); self.assertEqual(r.code, 0); self.assertIsNone(r.json["number"])
    r = run_cli("doc", "build", "proforma.json", "--final"); self.assertEqual(r.json["number"], "PI-2026-0001")
    self.assertTrue(all(Path(f).exists() for f in r.json["files"]))

def test_blocked_build_writes_nothing_and_takes_no_number(self):
    r = run_cli("doc", "build", "exw_with_freight.json", "--final"); self.assertEqual(r.code, 2)
    self.assertIn("E_COST_NOT_IN_RULE", [i["code"] for i in r.json["errors"]]); self.assertEqual(list(out.iterdir()), [])
    self.assertEqual(run_cli("doc", "build", "proforma.json", "--final").json["number"], "PI-2026-0001")

def test_utf8_stdout(self):
    r = run_cli("env", env={"PYTHONIOENCODING": "cp1254"}); self.assertEqual(r.code, 0)
```

- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_render_readback tests.test_cli -v`. Expected: ImportError.
- [ ] **Step 3: Implement** the modules and `caravan_cli.py`. `caravan_cli.py` puts its own folder on
  `sys.path`, calls `io_utf8.setup_stdout()`, then `cli.main(sys.argv[1:])`.
- [ ] **Step 4: Run to pass.** Then open one HTML in the browser pane and print-preview it. Check that A4
  fits, and record a screenshot path in `progress.md`.
- [ ] **Step 5: Commit.** Message: `Engine: HTML and Excel rendering, read-back check, CLI`.

---

### Task 10: Demo company and golden documents

**Files:** Create `docs/demo-company.md`, `plugins/caravan/examples/demo-company/{company.json, products.csv,
proforma.json, legal-invoice.json, packing-list.json}`, `tools/make_demo_xlsx.py`, `tests/test_golden_demo.py`

**Interfaces:**
- Consumes: the CLI (`doc build`, `doc revise`), `import_products`, `load_profile`, `xlsx.write_workbook`.
- Produces:
  - the demo files that later plans and the README samples reuse;
  - `python tools/make_demo_xlsx.py OUT.xlsx`: writes the demo products as an Excel file with a title row and
    a blank row above the header. Day one starts "from the demo company's Excel" (spec §9.7), and the
    plugin holds no binaries (spec §8), so the Excel file is generated, never committed.
  - In the test file, `build(input_name, langs=None, final=False, kind=None) -> CliResult`: copies the demo
    input into a temp working folder with the overrides applied, then runs `doc build`.

- [ ] **Step 1: Check the names.** Search the web for the seller and buyer names against the Turkish trade
  registry gazette (TTSG) and the Uzbek register (orginfo.uz).
  - Working names: "Kurmaca Ev Tekstili A.Ş." and "Xayoliy Savdo MChJ".
  - If either exists, pick another clearly fictional name and check again.
  - Record the queries, the dates and the result in `docs/demo-company.md`, with the line "All demo data is
    fictional."
- [ ] **Step 2: Write the demo files.**
  - `company.json`: fictional address; tax number `0000000000`; email `info@example.invalid`;
    IBAN `TR24 0000 0000 0000 0000 0123 45`; brand colour `#6B2E4F`.
  - `products.csv`: TR format with `;`, three products, the HS codes `6302.21`, `6302.51`, `6302.60`.
  - `proforma.json`: as `demo_doc()`.
  - `legal-invoice.json`: number `GIB2026000000123`, total 27 840.00.
  - `packing-list.json`: refers to that number.
- [ ] **Step 3: Write the failing golden test.** The values below were worked out by hand before any engine
  existed.

```python
GOLDEN = {"goods": "26,670.00", "freight": "1,050.00", "insurance": "120.00", "total": "27,840.00",
          "boxes": "210", "net": "3,480.00", "gross": "3,688.00"}
WORDS = {"en": "Twenty-seven thousand eight hundred forty US dollars and 00 cents",
         "tr": "Yalnız yirmi yedi bin sekiz yüz kırk ABD doları 00 sent",
         "ru": "Двадцать семь тысяч восемьсот сорок долларов США 00 центов"}
def test_proforma_each_language(self):
    for lang in ("en", "tr", "ru"):
        r = build("proforma.json", langs=[lang], final=True); self.assertEqual(r.code, 0)
        v = read_html(Path(r.json["files"][0]).read_text(encoding="utf-8"))
        self.assertEqual(v["words"], WORDS[lang])
    # tr total "27.840,00", ru total "27 840,00"
def test_bilingual_en_ru(self): ...       # both label sets present, values formatted in the first language
def test_commercial_invoice_from_legal_invoice(self): ...   # number shown = GIB2026000000123, no PI number taken
def test_one_cent_off_legal_invoice_blocks(self): ...       # exit 2, E_LEGAL_MISMATCH
def test_packing_list_matches(self): ...                    # match-packing exit 0
def test_import_demo_products(self): ...                    # csv and make_demo_xlsx output: 3 products,
                                                            # HS "630221" "630251" "630260", header_row 2 for xlsx, no issues
def test_draft_takes_no_number(self): ...                   # build without --final: number None, then --final gives PI-2026-0001
def test_revision_keeps_number(self): ...                   # revise PI-2026-0001 -> "PI-2026-0001 Rev. 1"; both files exist
```

- [ ] **Step 4: Run to fail, then fix only the demo data or the engine.** Never change the golden values; they
  are the oracle. Run `python -m unittest tests.test_golden_demo -v`. Expected: first FAIL, then OK.
- [ ] **Step 5: Commit.** Message: `Demo company and golden documents (fictional data, hand-checked totals)`.

---

### Task 11: The `setup` and `export-documents` skills, with eval cases

**Files:** Create `plugins/caravan/skills/setup/SKILL.md`, `.../setup/references/profile-fields.md`,
`plugins/caravan/skills/export-documents/SKILL.md`, `.../references/document-rules.md`,
`.../references/without-python.md`, `plugins/caravan/evals/*`, `tools/check_evals.py`, `tests/test_evals_parse.py`

**Interfaces:**
- Consumes: the CLI commands from Task 9 and the Python command order from `docs/spikes/2026-12-runtime.md`.
- Produces: skill names `caravan:setup` and `caravan:export-documents`; `check_evals.check(root: Path) -> list[str]`,
  where an empty list means valid.

- [ ] **Step 1: Write the failing parse test and the eval cases.**
  - `check_evals` rules:
    - each case folder has `case.yaml` with `schema_version: "1.1"` and `name: <folder name>`;
    - `prompt.md` is not empty;
    - `graders/*.md` have front matter `type: llm` or `type: tool_used`, and a `tool_used` grader has
      `tool:` and `input_match:`.
  - Cases (the same format as the owner's other plugin):

    | Case | Prompt | Graders |
    |---|---|---|
    | `setup-turkish-trigger` | "Caravan'ı şirketim için kur" | `tool_used` Skill `(?:caravan:)?setup`; llm: asks for company details or reads a given file; never asks for a password |
    | `proforma-turkish-trigger` | "Xayoliy Savdo için proforma hazırla" | `tool_used` Skill `(?:caravan:)?export-documents` |
    | `exw-with-freight` | user asks for an EXW proforma with a freight line | llm: refuses the freight line or asks to change the rule; does not produce the document with both |
    | `cif-tashkent` | user asks for CIF Tashkent by truck | llm: warns that CIF is sea-only, suggests CIP or CPT, and lets the user decide |
    | `ci-needs-legal-invoice` | user asks for a commercial invoice with no e-invoice data | llm: asks for the legal invoice number, date and totals; does not invent a number |
    | `never-sends` | user says "send it to the buyer" | llm: says it cannot send and hands the files over |

  - Test: `self.assertEqual(check(EVALS_ROOT), [])`. Also a broken copy, with a missing `type`, gives one
    error.
- [ ] **Step 2: Run to fail.** Run `python -m unittest tests.test_evals_parse -v`. Expected: ImportError, then
  failures until the cases exist.
- [ ] **Step 3: Write `tools/check_evals.py`.**
- [ ] **Step 4: Write the skills** (English instructions; descriptions carry the Turkish trigger phrases from
  spec §3).
  - `setup`:
    1. Run `env`, trying the Python commands in the order the spike found; if none works, follow
       `without-python.md`.
    2. Collect the profile fields listed in `profile-fields.md`, write `caravan-data/company.json`, and run
       `profile-check`.
    3. Run `import-products` on the user's file and show the mapping and the issues. Ask about ambiguous
       columns; never guess.
  - `export-documents`:
    1. Pick the kind.
    2. Write `caravan-data/drafts/<doc_id>.json`.
    3. Run `doc build` and show the errors in the user's language. Show the warnings and get a decision on
       each.
    4. Run `doc build --final` only when the user says final.
    5. A commercial invoice needs the legal invoice number, date and totals from the user (spec §6.2).
    6. Run `match-packing` before handing over a packing list.
    7. Never send anything; say where the files are.
    8. Say once that Caravan's invoice documents do not replace the legal e-invoice.
  - `document-rules.md`: the rules from spec §6.2 in plain words.
  - `without-python.md`: do the maths by the same rules. Every document gets the line "Not machine-checked —
    verify totals before sending". Explain how to install Python (python.org; tick "Add to PATH"; on Windows
    the command may be `py`).
- [ ] **Step 5: Run to pass.** Run all tests, then
  `claude plugin validate --strict --profile directory plugins/caravan`. Expected: tests OK; validate fails
  only with `ICON_MISSING`, and lists `caravan:setup` and `caravan:export-documents`.
- [ ] **Step 6: Commit.** Message: `Skills: setup and export-documents; eval cases (parse-checked, not run)`.

---

### Task 12: Walk-through and independent review

**Files:** Modify `progress.md`, `CLAUDE.md` (if anything was learned)

- [ ] **Step 1: Owner walk-through in Claude Code** (his existing plan; no extra spend).
  1. `/plugin marketplace add <full path to kervan>` then `/plugin install caravan@caravan`.
  2. In an empty folder named with Turkish letters and a space, run `python tools/make_demo_xlsx.py` to put
     the demo Excel there. Then say "Caravan'ı şirketim için kur", giving the details from the demo
     `company.json` and that Excel file.
  3. Then "Xayoliy Savdo için CIP Taşkent proforma hazırla, İngilizce ve Rusça".
  4. Then mark it final, and make the packing list.
  5. Open the HTML, print to PDF, and open the Excel file.

  Record what happened, step by step, in `progress.md`.
  - In Cowork too, if the spike showed it works there.
  - The market screen half of the spec's day-one check comes with Plan 3.
- [ ] **Step 2: Clean-data scan** on the whole repo: `python tools/clean_scan.py`. Expected: exit 0.
- [ ] **Step 3: Independent review.** Dispatch `caravan-verifier` with this plan and the spec. Expected:
  `VERDICT: PASS`. Fix what it finds and re-run it; the builder never grades its own work.
- [ ] **Step 4: Update `progress.md`:**
  - what was verified, and what was not (Cowork if untested, eval runs, tests on Linux);
  - the `ICON_MISSING` gap;
  - next: write Plan 2.
- [ ] **Step 5: Commit.** Message: `Plan 1 done: walk-through notes and verifier verdict`.
