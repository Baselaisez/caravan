# Caravan Plan 2: country packs, exchange rates, landed cost and quotation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Caravan answers three more questions for the demo company, with every rate sourced and dated:
- "What's the GTİP for this product?"
- "What does this cost at the buyer's door in Tashkent?"
- "Quote 2,000 sets CIP Tashkent at 18 % margin."

Its export documents also print the exchange rate behind any conversion and warn on re-export-risk HS codes.

**Architecture:** Plan 1's engine gains five pieces:
- a pack loader that reads `plugins/caravan/packs/<cc>/` (data only, no code per country);
- exchange-rate parsers, plus one small fetch module (the only code that touches the network);
- an HS-code module;
- a landed-cost calculator;
- a pricing step that writes a quotation document.

New CLI command groups (`pack`, `fx`, `hs`, `cost`) live in their own modules and print one JSON object, like
Plan 1's. Three new skills call them.

**Tech Stack:** Python ≥ 3.9 standard library only (`decimal`, `fractions`, `urllib.request`, `xml.etree`,
`csv`, `json`, `unittest`); Markdown skills and pack files; `claude plugin validate` (local, free).

**Spec:** `docs/superpowers/specs/2026-12-05-caravan-design.md`. Executors read both documents. Plan 1
(`docs/superpowers/plans/2026-12-05-caravan-plan-1-foundation-and-documents.md`) is merged; its code is the base.

## Where this plan sits

Plan 2 of 3, as Plan 1 set out:
- packs and the Türkiye and Uzbekistan packs;
- exchange rates;
- the Common High Priority List (CHPL);
- the `hs-code`, `landed-cost` and `quotation` skills;
- the two `export-documents` rules that need that data: the rate source and date wherever a conversion is
  shown, and the CHPL warning with its golden case.

It settles spec §14 items 4–7 (Task 1) and closes the gaps Plan 1 carried over (`progress.md`, Tasks 2–3).

**Left for Plan 3:**
- WITS tariffs for destinations with no pack. Until then, such a destination's duty is "missing" unless the
  user gives a rate with its source.
- Comtrade, sanctions lists, GLEIF, and reading the MASAK lists (Task 1 only records their format).
- `buyer-check`, which carries its own CHPL warning.
- `feasibility`.
- The mark and icon, the README samples, and the repo extras other than the pack part of `CONTRIBUTING.md`.

**Plan 1 minors, moved to Plan 3** (Task 13 lists them in `progress.md` as a backlog):
- no lock on `counters.json` for two runs at the same moment. This matters more now that the quotation
  series shares the file;
- `numread` reading "1 2" as 12;
- Excel date cells;
- Strict-OOXML files;
- the pack's `languages` choosing which languages a document offers (Plan 1 promised it for Plan 2). Plan 2
  only stores `languages`.

## Global Constraints

- Python 3.9 or newer, standard library only; no `pip install`, no compiled parts (spec §8).
- UTF-8 for every file read and write; `sys.stdout.reconfigure(encoding="utf-8")` at CLI entry (the owner's
  console is `cp1254`). Turkish case is folded with an explicit table, never by locale (spec §8).
- Money is integers in the smallest currency unit. Rates and percentages are `Decimal` or `Fraction`, never
  `float`. Every amount is rounded once, half-up, at the point named in its task (spec §6.2).
- HS codes are strings, always (spec §6.2).
- **A missing rate is `null`, never 0.** Every figure that depends on it is marked incomplete, and the missing
  item is listed with its reason. A rate of 0 that a source states (for example, "not excisable") is a real 0
  with that source (spec §5, §6.2).
- Every rate, rule and text in a pack carries `source` and `checked_on`. Anything used that is older than
  12 months raises `W_RATE_STALE` (spec §6.3).
- Errors block, warnings inform: CLI exit 2 with errors (no file written), 0 otherwise, 1 on a crash.
- **Only `fetch.py` touches the network**, only for the URLs in `data/sources.json`, and never with TLS
  verification turned off. Tests never touch the network (spec §6.1).
- Licences:
  - no UN Comtrade rows, no sanctions-list copies, no ICC Incoterms text, no WCO HS texts in the repo;
  - GTİP descriptions only as Task 1 decides;
  - the CHPL ships HS codes and tiers only, with no item descriptions;
  - test fixtures hold synthetic numbers in the real file layouts (spec §8).
- Pack texts are Caravan's own words with the source linked. The only verbatim official text is the KDV
  export-exemption wording (one sentence).
- Nothing in Caravan helps lower a declared value. There is no "target duty", no split-to-avoid-duty advice
  and no cheaper-code search (spec §5).
- Facts that are legal or tax readings carry "not legal or tax advice". Anything not taken from an official
  source is marked `[TO CONFIRM]` (`[TEYİT]` in Turkish) (spec §5, §6.2).
- No company data anywhere, fixtures included. Examples use the fictional demo company only (spec §5).
- Documents carry only the user's brand (spec §6.5).
- $0 budget: no `claude plugin eval`, no paid calls, no paid data. Eval cases are parse-checked only.
- New CLI command groups live in `scripts/caravan/cmd_<group>.py`, each with `register(sub, common)` called
  from `cli._parser()`. To avoid a circular import, Task 4 moves `_emit`, `_Blocked` and `_dicts` from
  `cli.py` into `scripts/caravan/cliutil.py`. `cli.py` and every `cmd_<group>.py` import them from there.
- Decimals in pack JSON files are strings (`"0.2"`, `"20.00"`), like money in Plan 1 inputs. A JSON number
  there is `E_PACK_INVALID`.
- A test that patches engine code (`os.replace`, `fetch.download`) calls `cli.main([...])` in-process, as
  `tests/test_cli.py` already does. `tests/helpers.run_cli` starts a subprocess, where a patch has no effect.
- A test that needs the `zz` pack through the CLI copies `tests/fixtures/packs/zz` into `<tmp data>/packs/zz`.
  An in-process test passes `roots=[<fixtures>/packs]`.
- Never hard-code the owner's paths. Tests use `tempfile`. Update `progress.md` after every task (repo rule).
- No push, no publish. Commits carry the placeholder author email. The pre-commit hook needs
  `CARAVAN_DENYLIST`, which is set at user level.
- Branch: `build/plan-2` in the worktree `%USERPROFILE%\kervan\.worktrees\plan-2`; the main checkout stays on
  `main`. Never touch the owner's other repositories.
- Done = tests pass, `claude plugin validate --strict` fails with nothing but `ICON_MISSING`, the clean scan
  finds nothing, and a reviewer that built nothing says PASS (spec §9.8).

## Review Focus

1. **A rate download that fails or returns the wrong thing.** Cases: a TLS error, a timeout, an HTML error
   or login page sent with status 200, an empty body, or a CBU file imported as TCMB. Expected:
   `E_FETCH_FAILED` or `E_RATE_FILE_INVALID` with the manual-download path. No rate table is written, and
   nothing crashes. Owner: Task 5.
2. **A conversion the chosen table cannot make, or a rate dated far from the document.** Cases: USD→UZS with
   a TCMB table (it has no UZS); a rate dated after the document, or more than 10 days before it. Expected:
   `E_RATE_MISSING`, never a cross through a wrong base; `W_RATE_DATE` for the dates. Owners: Task 5 and
   Task 10.
3. **HS codes as people type them.** Cases: `6302.21.00.00.11`, `6302 21`, a trailing space, a 4-digit
   heading, a letter O for a zero (`63O2`), a lost leading zero (`40110`), an HS-6 code against a pack that
   rates at 10 digits, and a Turkish 12-digit code against a destination pack. Expected: the code is
   normalised, or `E_INPUT_INVALID` names the line. An HS-6 code against national rows gives "national code
   needed" with the candidate codes, never a guessed rate; the origin's digits after the sixth are never
   used abroad. Owners: Tasks 4, 8 and 9.
4. **Shared costs with nothing to split on.** Cases: allocate by weight when a line has no gross weight; by
   boxes when boxes are missing; all-zero weights. Expected: `E_ALLOC_BASIS` naming the line, never a
   division by zero or a quiet equal split. Owner: Task 9.
5. **Margin written in different ways.** `"18"` and `"18%"` mean 18 %. `"0.18"` means 0.18 % with
   `W_MARGIN_SMALL` ("did you mean 18 %?"). `"100"`, `"-5"` or anything that is not a number gives
   `E_MARGIN`. Owner: Task 11.

---

## File structure

```
plugins/caravan/
  packs/FORMAT.md                    pack layout reference (read by skills and CONTRIBUTING)
  packs/tr/  pack.json texts.json rules/export.md rules/e-invoice.md [codes.csv]
  packs/uz/  pack.json rates.csv fees.json rules/import.md
  scripts/caravan/
    textfold.py        Turkish/Uzbek-aware folding (moved out of products.py)
    packs.py           pack loader, validation, rate lookup, staleness
    fetch.py           the only network code: download a known URL to a file
    fx.py              TCMB / CBU / ECB parsers, rate tables, conversion
    hscode.py          normalise, HS-6, CHPL match, past classifications, suggestions
    landed.py          landed cost from EXW to the buyer's door
    pricing.py         price from cost and margin; quotation input
    cmd_pack.py cmd_fx.py cmd_hs.py cmd_cost.py   CLI command groups
    cliutil.py         _emit, _Blocked, _dicts (moved out of cli.py)
    data/sources.json  rate sources (URL, base, credit)
    data/chpl.json     Common High Priority List codes and tiers
    data/chargeable.json  kg per m³ conventions for chargeable weight
  skills/hs-code/ skills/landed-cost/ skills/quotation/   SKILL.md + references/
  examples/demo-company/landed-input.json
  evals/<new cases>/
CONTRIBUTING.md                      pack section only (Plan 3 adds the rest)
.github/ISSUE_TEMPLATE/rate-correction.md
docs/research/2026-12-plan-2-sources.md   Task 1 findings and decisions
tests/
  fixtures/packs/zz/  pack.json rates.csv fees.json codes.csv rules/import.md   synthetic pack "ZZ"
  fixtures/fx/  tcmb_today.xml cbu.json ecb_daily.xml error_page.html
  fixtures/landed/zz-demo.json
  test_packs.py test_packs_valid.py test_pack_tr.py test_pack_uz.py test_fx.py test_fetch.py
  test_hscode.py test_landed.py test_pricing.py test_quotation_doc.py test_golden_landed_demo.py
```

`ZZ` is a user-assigned ISO code that no country holds. The synthetic pack carries the hand-worked golden
figures, so the engine's arithmetic is pinned independently of real rates, which change.

**Run all tests:** `python -m unittest discover -s tests -t . -v` (from the repo root).

---

### Task 1: Sources check (spec §14 items 4–7)

Research only, no code. Use web search and fetch on official sources first: resmigazete.gov.tr,
mevzuat.gov.tr, gib.gov.tr, ticaret.gov.tr, tcmb.gov.tr, lex.uz, customs.uz, soliq.uz, cbu.uz,
finance.ec.europa.eu, ecb.europa.eu.

Never log in, pay or download more than needed. If a page needs a login, record "not reachable".

**Files:** Create `docs/research/2026-12-plan-2-sources.md`.

**Interfaces:**
- Produces: a `## Decisions` block at the top, one line per key below. Tasks 5–8 and 13 read these lines.
  Each line gives the URL, the document title or number, the date read, and `official` / `secondary` /
  `unclear`.
  - `GTIP: ship | build-locally | none`, with one line on why. Rule from spec §14.4:
    - `ship` if FSEK Article 31 covers the official tariff text on its face;
    - else `build-locally` if a machine-readable official file exists;
    - else `none`.
    - Marked `[TO CONFIRM by the owner]`: it is a legal reading.
    - **`ship` is carried out as `build-locally`** until the owner's confirmation is recorded in
      `progress.md`. Descriptions committed to a repo that will be public could only be removed later by
      rewriting its history.
  - `GTIP_FILE:` URL, format (xlsx/csv/pdf), sheet, code column, description column, tariff year.
  - `TR_KDV_TEXT:` the exact exemption wording for export invoices (one sentence), its legal basis, and the
    GİB exemption reason code that e-invoice software asks for (for example 11/1-a), if found.
  - `TR_PROCEEDS:` the export-proceeds deadline in days (or "no fixed deadline"), with a one-line rule
    summary.
  - `TR_EINVOICE:` whether export invoices must be e-invoices, and which kind, as a one-line summary.
  - `TR_SUPPORTS:` at most 8 export supports, one line each.
  - `UZ_DUTY_<code>` for 630221, 630251 and 630260: the national code(s), ad valorem %, minimum per kg and
    its currency, and the weight it applies to (net or gross).
  - `UZ_EXCISE:` the rate for chapter 63, or "not levied" with the source that says so.
  - `UZ_VAT:` the rate and its base.
  - `UZ_FEES:` each customs fee as percent or fixed, with min/max and currency.
  - `UZ_VALUE_BASIS:` `cif` or `fob`.
  - `TR_UZ_PTA:` in force (date) / not in force / unclear; whether chapter 63 is covered; the proof of origin.
  - `CHPL:` version date, number of codes, and reuse terms; the codes themselves (strings, with tier) listed
    below the block.
  - `MASAK:` whether the lists are machine-readable, and the format (for Plan 3).
  - `FX_FORMATS:` for TCMB `today.xml`, CBU JSON and ECB daily XML: the field names for the date, the
    currency code, the unit or nominal, and the rate fields. Field names only; never copy rate values.
- Anything not found is written "not found" and becomes `null` in a pack.

- [ ] **Step 1: Research** each key. Write each fact in your own words. The KDV wording is the one exact
  quote.
- [ ] **Step 2: Write the doc.** Decisions first, then one short section per key with its sources. Add a
  closing list "For the owner to confirm", covering every `[TO CONFIRM]` line.
- [ ] **Step 3: Commit.** `git add docs/research/2026-12-plan-2-sources.md`, message `Research: sources for
  packs, rates and the CHPL (spec 14.4-14.7)`.

---

### Task 2: Plan 1 gaps, part 1 — input checks

**Files:** Modify `scripts/caravan/docmodel.py`, `profile.py`, `checks.py`; tests in `tests/test_checks.py`,
`tests/test_profile.py`, `tests/test_cli.py`.

**Interfaces:**
- Consumes: Plan 1 `docmodel.load_doc_input(path) -> DocInput`, `checks.check(doc, totals, preliminary=None)
  -> List[Issue]`, `profile.validate_profile(p) -> List[Issue]`, `Issue(code, severity, message, line=None)`.
- Produces, for later tasks:
  - `docmodel.parse_decimal(value, name) -> Optional[Decimal]` (Plan 1's `_dec`, made public). It refuses
    floats, bools and non-finite values (`NaN`, `Infinity`, `-Infinity`, `sNaN`) with `ValueError` naming
    the field.
  - `docmodel.text_field(value, name, where) -> Optional[str]`.
  - `load_doc_input` raises `ValueError` (CLI: `E_INPUT_INVALID`) for:
    - a non-string `description`, `unit`, party `name`, address line, `payment_terms` or `named_place`;
    - `notes` that is not a list of strings;
    - a float or bool in `legal_invoice` totals;
    - a `doc_id` that is empty, longer than 80 characters, or ends with `.` or a space.
  - `check` gives `E_LANGS` for duplicate languages.
  - `validate_profile` gives:
    - `E_CONTROL_CHAR` for a control character in any profile text (address lines and bank fields included);
    - `E_LANG` for an empty `default_langs`;
    - `W_NO_BANK` for an empty `banks` list.

- [ ] **Step 1: Write the failing tests.** Each builds the demo input (`tests/helpers.py`) and changes one
  field.

```python
def test_notes_string_refused(self):          # "notes": "Deliver fast" -> ValueError mentioning "notes"
def test_non_finite_decimal_refused(self):    # qty "NaN", unit_price "Infinity" -> ValueError naming the field
def test_legal_total_float_refused(self):     # legal_invoice.total_minor 2784000.0 -> ValueError
def test_description_number_refused(self):    # description 123 -> ValueError mentioning "description"
def test_doc_id_trailing_dot_refused(self):   # doc_id "demo." -> ValueError
def test_duplicate_langs(self):               # langs ["en", "en"] -> an E_LANGS error
def test_freight_precision(self):             # freight "1050.005" in USD -> E_AMOUNT_PRECISION (regression guard: passes today)
def test_profile_control_char(self):          # name "Kurmaca\x07 Ev" -> E_CONTROL_CHAR
def test_profile_empty_langs(self):           # default_langs [] -> E_LANG
def test_profile_no_bank_warns(self):         # banks [] -> W_NO_BANK (warning, not error)
def test_cli_notes_string_blocked(self):      # doc build -> exit 2, codes == ["E_INPUT_INVALID"]
```

- [ ] **Step 2: Run to fail.** `python -m unittest tests.test_checks tests.test_profile tests.test_cli -v`.
  Expected: the new tests fail, except the regression guard; the 195 earlier tests pass.
- [ ] **Step 3: Implement** the behaviour listed under Interfaces.
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Engine: stricter input and profile checks (Plan 1 gaps)`.

---

### Task 3: Plan 1 gaps, part 2 — documents

**Files:** Modify `numbering.py`, `cli.py`, `checks.py`, `readback.py`, `render_html.py`, `render_xlsx.py`,
`docmodel.py`, `examples/demo-company/legal-invoice.json`; tests in `tests/test_numbering.py`,
`tests/test_checks.py`, `tests/test_render_readback.py`, `tests/test_cli.py`, `tests/test_golden_demo.py`.

**Interfaces:**
- Produces:
  - **`Counter.revise(number: str, doc_id: str, content_hash: str) -> str`**, replacing `revise(number)`.
    - It raises `ValueError` when the number is unknown or cancelled, or when `doc_id` differs from the one
      the number was issued for. The CLI reports the last case as `E_REVISE_DOC`.
    - When `content_hash` equals the latest revision's hash, it returns that revision again, so a re-run is
      safe. Otherwise it returns the next `"<base> Rev. <n>"`.
    - Each revision's hash is stored in `counters.json`.
  - **`Counter.finalize(...)`**: when the hash equals the latest revision of that `doc_id`, it returns the
    revision's full number instead of refusing.
  - **One `doc_id`, one series.** `finalize` and `revise` raise `ValueError` when the `doc_id` already holds a
    number of another prefix (its number does not start with `<prefix>-`). This check runs first, before
    the same-hash shortcut. The CLI reports `E_NUMBER`, naming the existing number. This keeps a quotation
    number off a proforma (Task 11).
  - **`LegalInvoice.currency: str`**, required. It must equal `doc.currency`, or `check` gives
    `E_LEGAL_MISMATCH`.
  - **Read-back** also compares, per line, `qty`, `unit_price` and `hs_code`, and the freight and insurance
    rows, in HTML and xlsx.
  - **Amount in words** is printed once per document language. A `WordsUnavailable` drops only that
    language's line, with `W_WORDS_UNAVAILABLE` naming the language.
  - **The terms line** reads `<RULE> <named place>, Incoterms 2020`.
  - **`doc build` file handling:**
    - It writes both temp files, then replaces the xlsx, then the html.
    - If the html replace fails, the earlier xlsx is put back, the result is `E_FILE_LOCKED`, and the
      earlier pair is unchanged.
    - A failed render or read-back never deletes the earlier files of the same name.

- [ ] **Step 1: Write the failing tests.**

```python
def test_revise_rerun_same_revision(self):
    c = Counter(d); c.finalize("doc-a", "PI", 2026, "h1")
    self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 1")
    self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 1")
    self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h3"), "PI-2026-0001 Rev. 2")
def test_revise_other_doc_refused(self):      # revise("PI-2026-0001", "doc-b", "h2") -> ValueError
def test_cli_revise_other_doc(self):          # doc revise PI-2026-0001 with an input whose doc_id is "doc-b" -> exit 2, codes ["E_REVISE_DOC"]
def test_final_after_revise(self):            # finalize("doc-a", "PI", 2026, "h2") after Rev. 1 with h2 -> "PI-2026-0001 Rev. 1"
def test_doc_id_other_series_refused(self):   # finalize("doc-a", "QT", 2026, "h1"), then finalize("doc-a", "PI", 2026, "h1") -> ValueError naming "QT-2026-0001"
def test_readback_catches_wrong_qty(self):    # edit qty in the rendered HTML -> E_READBACK_MISMATCH
def test_readback_catches_wrong_freight(self):  # edit the freight row in the xlsx -> E_READBACK_MISMATCH
def test_words_in_both_languages(self):       # en+ru proforma: HTML holds words.amount_in_words(2784000, "USD", x) for x in en, ru
def test_terms_line_incoterms_2020(self):     # demo proforma HTML contains "CIP Tashkent, Incoterms 2020"
def test_legal_currency_mismatch(self):       # legal_invoice.currency "EUR" on a USD document -> E_LEGAL_MISMATCH
def test_html_lock_keeps_earlier_pair(self):  # in-process cli.main: build once; patch cli.os.replace to raise PermissionError
                                              # for *.html; rebuild -> exit 2 E_FILE_LOCKED; both earlier files byte-identical
```

- [ ] **Step 2: Run to fail.** Expected: the new tests fail.
- [ ] **Step 3: Implement.** Also:
  - add `"currency": "USD"` to the demo `legal-invoice.json`;
  - update `doc revise` in `cli.py` to pass `doc_id` and the content hash.
- [ ] **Step 4: Run all tests.** Expected: OK, golden demo tests included.
- [ ] **Step 5: Commit.** Message `Engine: revisions tied to their document, fuller read-back, safer rebuilds
  (Plan 1 gaps)`.

---

### Task 4: Pack format and loader

**Files:**
- Create `scripts/caravan/packs.py`, `scripts/caravan/cmd_pack.py`, `scripts/caravan/cliutil.py` and
  `packs/FORMAT.md`.
- Create the fixture pack `tests/fixtures/packs/zz/`.
- Create `tests/test_packs.py` and `tests/test_packs_valid.py`.
- Modify `cli.py` (register; helpers moved to `cliutil.py`, see Global Constraints).

**Interfaces:**
- Produces the pack layout, written up in `packs/FORMAT.md`:

```
packs/<cc>/        folder = ISO 3166-1 alpha-2 in lower case
  pack.json        required
  rates.csv        destination packs: duty, excise and VAT rows
  fees.json        destination packs: customs fees
  texts.json       optional: country texts (origin packs)
  codes.csv        optional: national code list, columns code,description
  rules/*.md       short rule summaries in Caravan's own words, sources inline
```

  - `pack.json` keys:
    - `country` (upper-case ISO-2), `name`;
    - `roles` ⊆ `["origin", "destination"]`;
    - `version`, `currency`, `fx_source` (`tcmb` | `cbu` | `ecb`), `languages`;
    - `destination` (required for the destination role): `{"customs_value_basis": "cif" | "fob",
      "vat_base": ["customs_value", "duty", "excise"], "min_per_kg_weight": "net" | "gross"}`;
    - `codes_build` (optional): `{"sheet", "code_column", "description_column", "source", "checked_on"}`;
    - `files`: `{"<file>": {"source", "checked_on"}}`, listing every file in the folder.
  - `rates.csv` header, exact:
    `tax,code,regime,valid_from,valid_to,ad_valorem_percent,min_per_kg,min_currency,proof_of_origin,source,checked_on,note`
    - `tax` ∈ `duty`, `excise`, `vat`.
    - `code` is 2, 4, 6, 8, 10 or 12 digits, or `*` for every code.
    - `regime` is `standard` or an agreement name. `proof_of_origin` is required when the regime is not
      `standard`.
    - `valid_from` is a required ISO date; an empty `valid_to` means the row is still in force.
    - `ad_valorem_percent`: an empty cell means missing (`None`). `0` means not levied.
    - `min_per_kg` is optional; `min_currency` is required with it.
    - `source` and `checked_on` are required on every row.
  - `fees.json`: `{"fees": [{"name", "kind": "percent" | "fixed", "percent", "amount", "currency", "min",
    "max", "source", "checked_on"}]}`. Unused fields are `null`; `min` and `max` are in `currency`.
  - `texts.json`: each entry has `source` and `checked_on`, plus `text` (per language), or `value`, or both.
    `value` is a string; `unit` goes with a `value` that is a quantity and is left out when the value is a
    code. A literal example:

    ```json
    {"export_proceeds_deadline": {"value": "180", "unit": "days",
                                  "text": {"en": "…", "tr": "…"},
                                  "source": "https://…", "checked_on": "2026-12-06"}}
    ```
  - **Overlaps are refused.** Two `rates.csv` rows with the same `tax`, `code` and `regime` whose
    `[valid_from, valid_to]` ranges overlap are `E_PACK_INVALID`, naming both rows. So are a `valid_to` before
    its `valid_from` and a `checked_on` after today.
- Produces the Python API:
  - `RateRow`: `tax, code, regime, valid_from: date, valid_to: Optional[date], ad_valorem: Optional[Decimal],
    min_per_kg: Optional[Decimal], min_currency: Optional[str], proof_of_origin: Optional[str], source: str,
    checked_on: date, note: str`.
  - `Fee`: `name, kind, percent: Optional[Decimal], amount: Optional[Decimal], currency: Optional[str],
    min: Optional[Decimal], max: Optional[Decimal], source, checked_on: date`.
  - `Lookup`: `status: "found" | "no_row" | "national_code_needed"`, `row: Optional[RateRow]`,
    `candidates: List[str]`. With `national_code_needed`, `row` is the shorter matching row if there is one;
    it applies to the subheadings not in `candidates`, and the reason text says so.
  - `Pack`: `country, name, roles, version, currency, fx_source, languages, destination: dict, path: Path,
    fees: List[Fee], texts: dict`, plus:
    - `rate(tax, code, on: date, regime="standard") -> Lookup`;
    - `alternatives(tax, code, on) -> List[RateRow]`, the non-standard rows that match, sorted by regime
      name;
    - `codes() -> Dict[str, str]`.
  - `load_pack(country: str, data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None) ->
    Optional[Pack]`. By default it looks in `plugins/caravan/packs`, then `<data>/packs`; `roots`, when given,
    replaces that list. `None` means generic mode. `codes()` reads the pack folder's `codes.csv`, else
    `<data>/packs/<cc>/codes.csv`.
  - `validate_pack(path: Path, today: Optional[date] = None) -> List[Issue]`, all `E_PACK_INVALID`, each
    message naming file and row. `today` defaults to the system date.
  - `stale(checked_on: date, today: date) -> bool`: true when `checked_on` falls before the same day 12
    months earlier (Feb 29 counts as Feb 28).
- **Lookup rule.**
  - Normalise the code to digits.
  - Take the rows of that `tax` and `regime` that are valid on `on`.
  - If any such row has a code longer than the given code that starts with it, the result is
    `national_code_needed`, with those codes sorted. This holds even when a shorter prefix also matches,
    because the rate then depends on the national subheading.
  - Otherwise the longest row code that is `*` or a prefix of the given code is `found`.
  - With no match, the result is `no_row`.
- **CLI:**
  - `pack list` gives `[{country, name, roles, version}]`.
  - `pack check <cc>` gives the issues; exit 2 if there are any.
  - `pack lookup <cc> <tax> <code> [--date] [--regime]` gives the lookup with `source` and `checked_on`, and
    `W_RATE_STALE` if the row is stale.
  - `pack build-codes <cc> <file>` reads the official file with Plan 1 `xlsx.read_sheet` (or CSV), using
    `codes_build`. It writes `<data>/packs/<cc>/codes.csv` and keeps codes as strings with their leading
    zeros. It strips dots and spaces. A code with an odd number of digits (a leading zero lost when the
    file stored it as a number) gets one leading zero back, with `W_HS_LEADING_ZERO` naming the row.
- **Fixture pack `zz`** (synthetic):
  - `pack.json`: country `ZZ`, `roles ["destination"]`, `currency "USD"`, `fx_source "ecb"`,
    `customs_value_basis "cif"`, `vat_base ["customs_value", "duty", "excise"]`, `min_per_kg_weight "net"`,
    and `codes_build {"sheet": "Sheet1", "code_column": "A", "description_column": "B", "source": "Test source
    E", "checked_on": "2026-11-01"}`.
  - `rates.csv` rows, every row with `checked_on 2026-11-01` and an invented source `Test source A…D`:
    ```
    duty,6302,standard,2026-01-01,,10,0.90,USD,,…
    duty,6302,standard,2020-01-01,2025-12-31,20,,,,…  (old rate)
    duty,630260,standard,2026-01-01,,5,,,,…
    duty,630221,ZZ-TR PTA,2026-01-01,,2,,,certificate of origin (test),…
    excise,63,standard,2026-01-01,,0,,,,…  (not levied)
    vat,*,standard,2026-01-01,,12,,,,…
    duty,9999,standard,2026-01-01,,,,,,…  (known code, rate missing)
    duty,8501,standard,2026-01-01,,7,,,,…
    duty,85011000,standard,2026-01-01,,3,,,,…
    ```
  - `fees.json`: a percent fee of `0.2` %, and a fixed fee of `20.00 USD`.
  - `codes.csv`: three invented rows, `630221000011,Test nevresim pamuklu`, `630231000011,Test nevresim
    sentetik` and `630260000000,Test havlu takımı`.

- [ ] **Step 1: Write the failing tests** (`d = date(2026, 12, 15)`, pack `zz` from the fixtures root).

```python
def test_longest_prefix_valid_on_date(self):  # rate("duty","630221",d).row: code "6302", ad_valorem Decimal("10"), min_per_kg Decimal("0.90")
def test_old_row_before_its_end(self):        # rate("duty","630221",date(2025,6,1)).row.ad_valorem == Decimal("20")
def test_longer_prefix_wins(self):            # rate("duty","630260",d).row.ad_valorem == Decimal("5")
def test_preferential_separate(self):         # rate(..., regime="ZZ-TR PTA").row.ad_valorem == 2; alternatives("duty","630221",d)[0].proof_of_origin == "certificate of origin (test)"
def test_missing_rate_is_none(self):          # rate("duty","999911",d): status "found", row.ad_valorem is None
def test_zero_rate_is_zero(self):             # rate("excise","630221",d).row.ad_valorem == Decimal("0")
def test_no_row(self):                        # rate("duty","010121",d).status == "no_row"
def test_national_code_needed(self):          # rate("duty","850110",d): status "national_code_needed", candidates ["85011000"]
def test_vat_star(self):                      # rate("vat","630221",d).row.ad_valorem == Decimal("12")
def test_stale(self):                         # stale(date(2025,11,6), date(2026,12,6)) True; date(2025,12,6) False; date(2026,1,6) False
def test_validate_unsourced_row(self):        # copy fixture, blank one source -> E_PACK_INVALID naming "rates.csv" and the row
def test_validate_unlisted_file(self):        # an extra file not in pack.json -> E_PACK_INVALID
def test_validate_overlap(self):              # copy fixture, add duty,6302,standard,2026-06-01,,15,... -> E_PACK_INVALID naming both rows
def test_validate_dates(self):                # valid_to 2025-01-01 with valid_from 2026-01-01 -> E_PACK_INVALID;
                                              # checked_on 2026-12-20 with today 2026-12-15 -> E_PACK_INVALID
def test_validate_odd_code(self):             # a row with code "63022" -> E_PACK_INVALID
def test_validate_json_number(self):          # fees.json percent 0.2 (a JSON number) -> E_PACK_INVALID
def test_heading_row_kept(self):              # rate("duty","8501",d): national_code_needed, candidates ["85011000"], row.code "8501"
def test_generic_mode(self):                  # load_pack("QQ", roots=[fixtures]) is None
def test_build_codes_keeps_zeros(self):       # copy zz into <tmp data>/packs/zz; pack build-codes zz on a temp xlsx with the
                                              # text cell "040110000000" and the number cell 40110000000 -> codes.csv holds
                                              # "040110000000" twice; W_HS_LEADING_ZERO for the number cell
```

  `test_packs_valid.py`: for every folder under `plugins/caravan/packs/`, `validate_pack(folder) == []`.
- [ ] **Step 2: Run to fail.** `python -m unittest tests.test_packs tests.test_packs_valid -v`.
- [ ] **Step 3: Implement** `packs.py`, `cmd_pack.py`, `FORMAT.md` and the fixture pack.
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Engine: country pack format, loader and rate lookup`.

---

### Task 5: Exchange rates

**Files:**
- Create `scripts/caravan/fx.py`, `fetch.py`, `cmd_fx.py` and `data/sources.json`.
- Modify `cli.py` (register).
- Create `tests/test_fx.py` and `tests/test_fetch.py`.
- Create the fixtures `tests/fixtures/fx/tcmb_today.xml`, `cbu.json`, `ecb_daily.xml` and `error_page.html`,
  using the real field names from Task 1's `FX_FORMATS` line and synthetic numbers.

**Interfaces:**
- Consumes: `money.exponent(currency) -> int`, `io_utf8.atomic_write_json`, Task 1 `FX_FORMATS`.
- Produces:
  - **`data/sources.json`:**

    ```json
    {"tcmb": {"url": "https://www.tcmb.gov.tr/kurlar/today.xml", "base": "TRY", "ext": "xml",
              "credit": "Central Bank of the Republic of Türkiye (TCMB)"},
     "cbu":  {"url": "https://cbu.uz/ru/arkhiv-kursov-valyut/json/", "base": "UZS", "ext": "json",
              "credit": "Central Bank of the Republic of Uzbekistan"},
     "ecb":  {"url": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", "base": "EUR", "ext": "xml",
              "credit": "Euro foreign exchange reference rates, European Central Bank"}}
    ```

  - **`RateTable`:** `source, base, rate_date (ISO), rate_type, retrieved_at (ISO UTC), quotes: Dict[str,
    Decimal], units: Dict[str, int], quote_style, file_sha256: str, manual: bool`.
    - `quotes` hold the published number; `units` hold TCMB `Unit` or CBU `Nominal` (1 for ECB).
    - `quote_style` is `"base_per_unit"` for TCMB and CBU (base currency per `units` of the foreign
      currency). It is `"units_per_base"` for ECB.
    - `file_sha256` is the hash of the raw file the table was parsed from. `manual` is true for `fx import`
      (the user saved the file) and false for `fx fetch`.
    - `rate_type` is `ForexBuying` (default) or `ForexSelling` for TCMB, `official` for CBU, and `reference`
      for ECB.
  - **Parsers:** `parse_tcmb(data: bytes, rate_type="ForexBuying", retrieved_at=None)`, `parse_cbu(data,
    retrieved_at=None)` and `parse_ecb(data, retrieved_at=None)`, each returning a `RateTable`.
    - They raise `RateFileInvalid(message)` on a wrong structure, a missing date, an empty or non-numeric
      rate, a rate ≤ 0, or CBU entries with differing dates.
    - A currency with an empty field for the chosen rate type is left out.
  - **`rate(table, frm, to) -> Fraction`** is exact. It handles the direct pair and the cross via the base,
    and raises `RateMissing(frm, to)`.
  - **`convert(minor: int, frm, to, table) -> int`** rounds once, half-up, using both exponents.
  - **`rate_text(table, frm, to) -> str`**: for a direct pair (one side is the base), the published line
    `"<units> <foreign> = <published> <base>"` whichever way the conversion runs, e.g. `"1 USD = 34.1234
    TRY"`, `"100 JPY = 22.5432 TRY"`, `"1 EUR = 1.0500 USD"`. For a cross, `"1 <frm> = <rate, 6 decimals>
    <to> (via <base>)"`.
  - **`rate_age_issue(table, doc_date: date) -> Optional[Issue]`** gives `W_RATE_DATE` when the rate date is
    after `doc_date` or more than 10 days before it.
  - **`save_table(table, data_dir) -> Path`** writes `<data>/rates/<source>_<rate_date>_<rate_type>.json`.
    `load_table(path) -> RateTable`.
  - **`fetch.download(url, dest: Path, timeout=20, opener=None) -> Path`.**
    - Status must be 200, and the body at most 5 MB.
    - It writes `dest` and `<dest>.meta.json` (`{url, retrieved_at, sha256, bytes}`) atomically.
    - It raises `FetchError(reason)` on a URL error, timeout, non-200 status, empty body or oversize body.
    - It also raises `FetchError` when the final URL after redirects is not `https` or is on another host
      than the requested URL.
    - TLS verification stays on.
  - **CLI:**
    - `fx fetch <tcmb|cbu|ecb> [--rate-type]` saves the raw file to `<data>/fetched/<source>/<YYYYMMDD-HHMMSS>.<ext>`,
      parses it, saves the table, and prints `{table…, "credit", "file"}`.
      - On a `FetchError`: exit 2 with `E_FETCH_FAILED` and `"manual": {"url": <sources url>, "save_to":
        "<data>/fetched/<source>/manual.<ext>", "then": "fx import <source> <save_to>"}`.
      - On a `RateFileInvalid`: exit 2 with `E_RATE_FILE_INVALID` and the same `"manual"` block; the raw
        file is kept and no table is written.
    - `fx import <source> <file> [--rate-type]` does the same for a local file, with `manual: true`.
    - Only today's table is fetched. For a past date the skill says to save the source's dated file by hand
      and run `fx import`.
    - `fx convert <amount> <from> <to> --rates <table>` prints `{amount_minor, currency, rate_text, source,
      rate_date, rate_type, credit}`, or exit 2 with `E_RATE_MISSING`.
- **Fixture values** (synthetic):
  - TCMB: USD `ForexBuying 34.1234`, `ForexSelling 34.2000`, Unit 1; JPY Unit 100, `ForexBuying 22.5432`;
    date 2026-12-05.
  - CBU: USD `Rate 12850.45`, Nominal 1; JPY Nominal 10, `Rate 860.50`; date 05.12.2026.
  - ECB: USD `1.0500`, TRY `36.7500`; time 2026-12-05.

- [ ] **Step 1: Write the failing tests.**

```python
def test_tcmb_usd(self):           # convert(2784000, "USD", "TRY", tcmb) == 94999546
def test_tcmb_unit_100(self):      # convert(100000, "JPY", "TRY", tcmb) == 2254320   (JPY has 0 decimals);
                                   # rate_text(tcmb, "JPY", "TRY") == rate_text(tcmb, "TRY", "JPY") == "100 JPY = 22.5432 TRY"
def test_tcmb_selling(self):       # parse_tcmb(..., rate_type="ForexSelling").quotes["USD"] == Decimal("34.2000")
def test_cbu_nominal_10(self):     # convert(1000, "JPY", "UZS", cbu) == 8605000
def test_cbu_golden_uzs(self):     # convert(3106472, "USD", "UZS", cbu) == 39919563112
def test_ecb_cross(self):          # convert(100000, "USD", "TRY", ecb) == 3500000; rate_text ends with "(via EUR)"
def test_ecb_direct(self):         # convert(100000, "EUR", "USD", ecb) == 105000
def test_wrong_base_missing(self): # convert(..., "USD", "UZS", tcmb) raises RateMissing
def test_html_page_invalid(self):  # parse_tcmb(error_page.html bytes) raises RateFileInvalid
def test_cbu_as_tcmb_invalid(self):# parse_tcmb(cbu.json bytes) raises RateFileInvalid
def test_zero_rate_invalid(self):  # a CBU entry with Rate "0" raises RateFileInvalid
def test_rate_date_issue(self):    # table dated 2026-12-05: doc 2026-12-04 -> W_RATE_DATE; 2026-12-16 -> W_RATE_DATE; 2026-12-08 -> None
def test_download_ok(self):        # fake opener (status 200, b"<x/>") -> file + meta.json with the sha256 of the body
def test_download_errors(self):    # URLError, socket.timeout, status 404, b"", 5 MB + 1 byte -> FetchError each
def test_download_redirect(self):  # fake opener whose response geturl() is "http://www.tcmb.gov.tr/..." or "https://other.example/x" -> FetchError
def test_cli_fetch_failed(self):   # in-process: patch fetch.download to raise FetchError -> exit 2, E_FETCH_FAILED, manual.url == tcmb url; rates/ stays empty
def test_cli_import(self):         # fx import tcmb <fixture> -> exit 0, rates/tcmb_2026-12-05_ForexBuying.json exists, "credit" present,
                                   # manual true, file_sha256 == sha256 of the fixture bytes
def test_cli_import_invalid(self): # fx import tcmb error_page.html -> exit 2, E_RATE_FILE_INVALID with a "manual" block; rates/ stays empty
```

- [ ] **Step 2: Run to fail.** `python -m unittest tests.test_fx tests.test_fetch -v`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Engine: exchange rates from TCMB, CBU and ECB with source and date`.

---

### Task 6: Türkiye pack (origin)

**Files:**
- Create `packs/tr/pack.json`, `packs/tr/texts.json`, `packs/tr/rules/export.md` and
  `packs/tr/rules/e-invoice.md`.
- Create `packs/tr/codes.csv` only if Task 1 says `GTIP: ship` **and** `progress.md` records the owner's
  confirmation. Until then, treat `ship` as `build-locally`.
- Create `tests/test_pack_tr.py`.

**Interfaces:**
- Consumes: Task 4 format and `validate_pack`, and Task 1 lines `GTIP`, `GTIP_FILE`, `TR_KDV_TEXT`,
  `TR_PROCEEDS`, `TR_EINVOICE` and `TR_SUPPORTS`.
- Produces:
  - **`pack.json`:** `country "TR"`, `roles ["origin"]`, `currency "TRY"`, `fx_source "tcmb"`,
    `languages ["tr"]`.
    - With `build-locally`, it also has `codes_build` from `GTIP_FILE`.
    - With `none`, it has neither `codes.csv` nor `codes_build`.
  - **`texts.json` keys,** exact:
    - `kdv_export_exemption` (`text.tr`, and `value` = the GİB exemption reason code when Task 1 found
      it);
    - `export_proceeds_deadline` (`value`, `unit "days"`, `text.en`, `text.tr`);
    - `e_invoice_rule` (`text.en`, `text.tr`);
    - each with `source` and `checked_on`.
  - **`rules/export.md`:** the export supports, at most 8 lines, each with its source and date checked. It
    ends with "Not legal or tax advice; confirm with your customs broker or accountant."
  - **`rules/e-invoice.md`:** the e-invoice rule and how Caravan's documents relate to the legal invoice
    (spec §6.2).
  - **Readers:** the `export-documents` skill's references point to `rules/*.md` and to
    `export_proceeds_deadline` (Task 12). `feasibility` reads them too, in Plan 3.

- [ ] **Step 1: Write the failing tests.**
  - `validate_pack(packs/tr) == []`.
  - Each `texts.json` entry has a non-empty `source` and an ISO `checked_on`.
  - `kdv_export_exemption.text.tr` equals the Task 1 wording.
  - `export_proceeds_deadline.value` equals the Task 1 number as a string (or is `None` when Task 1 says "no
    fixed deadline").
  - With `ship` and the owner's confirmation: every code in `codes()` is 12 digits, and at least one starts
    with `630221`.
  - With `build-locally` (or `ship` not yet confirmed): `pack build-codes tr` on a synthetic xlsx laid out as
    `GTIP_FILE` describes (two invented rows) writes both codes as 12-digit strings.
- [ ] **Step 2: Run to fail.** `python -m unittest tests.test_pack_tr -v`.
- [ ] **Step 3: Write the pack files** from the Task 1 decisions.
- [ ] **Step 4: Run all tests.** Expected: OK, `test_packs_valid` included.
- [ ] **Step 5: Commit.** Message `Pack: Türkiye (origin) with GTİP source, KDV wording and export rules`.

---

### Task 7: Uzbekistan pack (destination)

**Files:** Create `packs/uz/pack.json`, `packs/uz/rates.csv`, `packs/uz/fees.json`,
`packs/uz/rules/import.md` and `tests/test_pack_uz.py`.

**Interfaces:**
- Consumes: Task 4 format, and Task 1 lines `UZ_DUTY_*`, `UZ_EXCISE`, `UZ_VAT`, `UZ_FEES`,
  `UZ_VALUE_BASIS` and `TR_UZ_PTA`.
- Produces:
  - `pack.json`: `country "UZ"`, `roles ["destination"]`, `currency "UZS"`, `fx_source "cbu"`,
    `languages ["ru"]`, and `destination` from `UZ_VALUE_BASIS`, `UZ_VAT` and `UZ_DUTY_*`.
  - `rates.csv`:
    - one row per Task 1 finding, at the code length the source uses;
    - preferential rows only if `TR_UZ_PTA` is in force for chapter 63, with its proof of origin;
    - a finding written "not found" becomes a row with an empty rate and the note `not found in official
      sources on <date>`.
  - `fees.json` from `UZ_FEES`.
  - `rules/import.md`: a short summary with the sources.

- [ ] **Step 1: Write the failing tests** (`d = date(2026, 12, 15)`):
  - `validate_pack(packs/uz) == []`.
  - For each of `630221`, `630251` and `630260`: `rate("duty", code, d)` equals what Task 1 recorded (the
    value, or `national_code_needed` with the recorded candidates).
  - `rate("vat", "630221", d).row.ad_valorem` equals `UZ_VAT` (or `None` if not found).
  - The excise lookup equals `UZ_EXCISE`.
  - Every row has `checked_on` ≤ the date of the research doc.
- [ ] **Step 2: Run to fail.**
- [ ] **Step 3: Write the pack files.**
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Pack: Uzbekistan (destination) with sourced duty, VAT, excise and fees`.

---

### Task 8: HS codes and the Common High Priority List

**Files:**
- Create `scripts/caravan/textfold.py`, `hscode.py`, `cmd_hs.py` and `data/chpl.json`.
- Modify `products.py` to import `textfold.fold` in place of its private `_fold`, and `cli.py`.
- Create `tests/test_hscode.py`.

**Interfaces:**
- Consumes: Task 4 `load_pack`, `Pack.codes()`; Task 1 `CHPL`.
- Produces:
  - **`data/chpl.json`:** `{"title": "Common High Priority List", "version": <date>, "source": <url>,
    "reuse": <terms line>, "checked_on": <date>, "items": [{"code": "854231", "tier": 1}, …]}`. Codes and
    tiers only. In the tests below, `item` is the first item whose code has 6 or more digits.
  - **`textfold.fold(text) -> str`:** the Plan 1 table, plus Uzbek Latin `oʻ`/`o'` → `o` and `gʻ`/`g'` → `g`.
  - **`normalize(text: str) -> str`:** removes spaces, dots and hyphens, and keeps leading zeros. The result
    must be 2, 4, 6, 8, 10 or 12 digits, else `ValueError`. An odd length usually means a leading zero was
    lost (`"40110"` for `040110`), and guessing it would pick another heading's rate.
  - **`to_hs6(code) -> Optional[str]`.**
  - **`chpl_match(code) -> Optional[dict]`:** `{"code", "tier", "version", "source", "partial"}`.
    - `partial` is false when an item code is a prefix of the normalised code.
    - It is true when the given code is shorter than an item code and the item starts with it (`"8542"`):
      the code is possibly listed, depending on the subheading.
  - **`record(data_dir, description, code, on: date)`:** adds `{description, code, date}` to
    `<data>/classifications.json`. The same description and code updates the date.
  - **`suggest(text, data_dir, on: date, pack=None, limit=5) -> List[Candidate]`.** `Candidate(code, score:
    float, reasons: List[str], origin: "past" | "pack")`.
    - Tokens: `fold`, split on non-letters and non-digits, keep tokens of 2 or more characters.
    - `sim` is the Jaccard similarity of the token sets.
    - A past classification counts when `sim ≥ 0.3`. Its score is `1 + sim × 0.5 ** (age_days / 365)`, so it
      always ranks above any pack text match.
    - A pack code scores `sim` (> 0).
    - Each candidate carries its reasons: "you classified '<description>' as <code> on <date>", or "words in
      common with the <cc> code list: <tokens>".
  - **CLI:**
    - `hs check <code> [--country CC]` gives `{normalized, hs6, country, national: {code, description} |
      null, children: [≤ 50 pack codes under the HS-6], chpl: match | null}`, plus `W_CHPL` when it matches
      (the message says "possibly listed" when `partial`). A bad code gives exit 2 with `E_INPUT_INVALID`.
    - `hs suggest "<text>" [--country CC] [--limit]` and `hs record <code> "<description>"`.
    - `--country` defaults to the profile's `country`. With no pack codes for that country, `national` is
      `null`, `children` is empty and `W_NO_CODES` names `pack build-codes <cc> <file>` (and, when the pack
      has `codes_build`, the official file's source).

- [ ] **Step 1: Write the failing tests.**

```python
def test_normalize(self):        # "6302.21.00.00.11" -> "630221000011"; " 0401 10 " -> "040110"; "63O2", "1234567890123", "40110" -> ValueError
def test_hs6(self):              # to_hs6("630221000011") == "630221"; to_hs6("6302") is None
def test_chpl_first_item(self):  # item = first chpl.json item with 6+ digits; chpl_match(item["code"] + "0" * (12 - len(item["code"])))["code"] == item["code"], partial False
def test_chpl_partial(self):     # chpl_match(item["code"][:4])["partial"] is True
def test_chpl_textiles_clear(self):  # chpl_match("630221") is None
def test_cli_national_and_children(self):  # zz copied into <tmp data>/packs/zz: hs check 630221 --country ZZ -> children holds "630221000011";
                                           # hs check 630221000011 --country ZZ -> national.description "Test nevresim pamuklu"
def test_cli_no_codes(self):     # hs check 630221 --country QQ -> national null, W_NO_CODES
def test_past_beats_pack(self):  # record(d, "Nevresim takımı pamuk 200x220", "630221", date(2026,11,1));
                                 # suggest("nevresim takımı pamuk", d, date(2026,12,6), pack=zz)[0]: code "630221", origin "past", "2026-11-01" in reasons[0]
def test_recent_past_first(self):  # same description recorded as "630221" (2024-01-01) and "630231" (2026-11-01) -> "630231" first
def test_turkish_fold(self):     # suggest("NEVRESİM TAKIMI PAMUK", ...) finds the same past record
def test_cli_check_chpl(self):   # hs check <item code> -> W_CHPL in warnings; hs check "63O2" -> exit 2 E_INPUT_INVALID
```

- [ ] **Step 2: Run to fail.**
- [ ] **Step 3: Implement**, and write `chpl.json` from Task 1.
- [ ] **Step 4: Run all tests.** Expected: OK, Plan 1's product tests included.
- [ ] **Step 5: Commit.** Message `Engine: HS code checks, past classifications and the CHPL`.

---

### Task 9: Landed cost

**Files:**
- Create `scripts/caravan/landed.py`, `cmd_cost.py` and `data/chargeable.json`.
- Create `tests/test_landed.py` and the fixture `tests/fixtures/landed/zz-demo.json`.
- Modify `cli.py`.

**Interfaces:**
- Consumes:
  - `money.line_minor(qty, unit_price, currency)` and `money.allocate(total_minor, weights) -> List[int]`;
  - `incoterms.includes(rule, component)`;
  - Task 2 `parse_decimal`; Task 4 `load_pack`, `Pack.rate`, `Pack.alternatives`, `stale`; Task 5
    `load_table`, `convert`, `rate_text`, `rate_age_issue`; Task 8 `normalize`, `to_hs6`.
- Produces:
  - **Input (`cost landed <input.json> [--today YYYY-MM-DD]`), exact keys:**

    ```json
    {"doc_id": "zz-landed", "currency": "USD", "origin": "TR", "destination": "ZZ",
     "shipment_date": "2026-12-15", "mode": "road", "allocate_by": "weight", "regime": "standard",
     "lines": [{"sku": "BL-200220", "description": "Bed linen set, cotton, 200×220", "hs_code": "630221",
                "dest_code": null, "qty": "1200", "unit": "pcs", "exw_unit_price": "11.90",
                "net_kg": "1920", "gross_kg": "2040", "boxes": 120}],
     "costs": {"export_clearance": "150.00", "main_carriage": "1050.00", "insurance": "120.00",
               "unloading_at_destination": "60.00", "import_clearance": "200.00"},
     "extra_rates": [], "rates_file": null, "show_in": null}
    ```

    - `costs` holds exactly the five Incoterms components; `null` is missing and `"0"` is none.
    - A negative cost, quantity, price, weight or box count is `E_INPUT_INVALID` naming the field and line.
    - `allocate_by` ∈ `weight` (gross kg), `value` (goods) or `boxes`.
    - `extra_rates` are rows with the `rates.csv` fields, checked like pack rows. Without a pack, duty,
      excise and VAT come only from them; with none given they are missing (not an error). A given row
      replaces a pack row of the same `tax`, `code` and `regime`, and is listed in `sources` as `"given"`.
      Without a pack, `min_per_kg` uses net kg.
    - `rates_file` is a Task 5 table, a path relative to `data_dir`. It is needed for any amount in another
      currency (a minimum, a fee, a fee's min or max) and for `show_in`.
    - `show_in` is a currency code or `null`.
  - **Output keys:**
    - `ok`, `doc_id`, `currency`, `complete`;
    - `lines[]`:
      - echoed from the input: `no, sku, description, hs_code, dest_code, qty, unit, net_kg, gross_kg,
        boxes` (Task 11 prices and checks the lines from these);
      - `lookup_code` (the code used abroad, rule 4);
      - amounts: `goods, export_clearance, main_carriage, insurance, customs_value, duty, duty_basis,
        excise, fees, import_clearance, unloading_at_destination, vat, landed, per_unit` (minor units,
        `null` when missing);
      - `alternatives[]`, `incomplete[]`;
    - `totals`: the same amounts, each the sum of the line figures (so total VAT is 368746, not VAT worked on
      the total), plus `incomplete[]`;
    - `at_rule`: `{rule: amount | null}`;
    - `landed_alternative`, `missing[{line, item, reason}]`, `sources[{item, source, checked_on, from}]`,
      `issues[]`;
    - `show_in`: `null`, or `{currency, landed, vat, per_unit[], rate_text, source, rate_date, rate_type,
      credit}`.
- **Rules, in this order** (each amount rounded once, half-up, to the minor unit):
  1. `goods = line_minor(qty, exw_unit_price)`.
  2. Each component is allocated over the lines with `money.allocate` by `allocate_by`.
     - A line missing the basis field, or a zero basis sum, gives `E_ALLOC_BASIS` naming the line (exit 2).
     - A `null` component leaves every line's share missing.
  3. `customs_value = goods + shares` of `export_clearance`, `main_carriage` and `insurance` (`cif`), or of
     `export_clearance` only (`fob`). With no pack the basis is `cif`, with `W_CUSTOMS_BASIS_ASSUMED`.
     - With `cif` and a main carriage above 0, `W_CUSTOMS_VALUE_FULL_CARRIAGE` says the whole carriage is
       in the customs value. Carriage after the border may be left out if the invoice shows it separately,
       so the figure errs high.
  4. **Duty.**
     - **The code used abroad** (`lookup_code`) is `dest_code` when given. Otherwise it is the HS-6 part of
       `hs_code` (`to_hs6`), or `hs_code` itself when it has 6 digits or fewer. Digits after the sixth are
       the origin country's own and mean something else abroad, so they are never used. Against 8- or
       10-digit rows this gives `national_code_needed` with the candidates.
     - The duty row is looked up with `lookup_code` on `shipment_date` in `regime`. **`regime` applies to
       duty only.** A line with no row under the chosen regime uses its standard row, with
       `W_REGIME_FALLBACK` naming the line.
     - `ad = customs_value × percent / 100`.
     - `min = min_per_kg × kg` (the pack's `min_per_kg_weight`), rounded in the minimum's currency, then
       converted.
     - `duty = max(ad, min)`, and `duty_basis` names the winner.
     - Duty is missing, with the reason, when: the rate is `None`; the status is `no_row`; the status is
       `national_code_needed` (the reason lists the candidates); there is no pack and no extra row; the
       weight is missing; or there is no rate for the minimum's currency.
  5. **Excise** follows the same rule with `tax "excise"`, always in the `standard` regime.
  6. **Fees** are charged on the whole shipment, always in the `standard` regime.
     - A percent fee is on the total customs value. A fixed fee is converted if needed. Min and max clamps
       apply.
     - A fee whose amount, min or max needs a rate that `rates_file` does not have (or with no
       `rates_file`) is missing, with the reason naming the currency.
     - The fees are summed, then allocated once by `allocate_by`.
  7. `vat = (sum of the pack's vat_base parts) × percent / 100`, from the `standard` row. VAT is shown apart
     and is never in `landed`: a VAT-registered buyer recovers it.
  8. `landed = goods + all five components + duty + excise + fees`.
     `per_unit = landed / qty`.
  9. `at_rule[R] = goods + the components R includes` (`incoterms.includes`).
     - **For `DDP` add duty, excise, fees and VAT.** Under DDP the seller pays the import taxes, and a
       foreign seller cannot recover the VAT, so it is a seller's cost.
     - `at_rule[R]` is `null` when any part it adds is missing or incomplete (rule 11), and `"at_rule.<R>"`
       is listed in `totals.incomplete`. A partial sum is never shown here.
     - Sea-only rules appear only when `mode` is `sea`.
  10. **Alternatives.**
      - For each line, the other regimes' duty rows (`Pack.alternatives`, or standard when a preference is
        chosen) give `{regime, proof_of_origin, duty, vat, landed, source, checked_on}`.
      - `landed_alternative` is the total with each line's first alternative; it is `null` when no line has
        one. It is also `null` when any part it adds is missing or incomplete, and `"landed_alternative"` is
        then listed in `totals.incomplete`.
  11. **Dependencies.** A line or total figure that depends on a missing part is computed from the known
      parts and named in `incomplete`. Then `complete` is false. The dependency order is: customs_value →
      duty, excise and percent fees → vat; everything except vat → landed → per_unit. `at_rule` and
      `landed_alternative` follow rules 9 and 10 instead.
  12. **Staleness.** Every row or fee used whose `stale(checked_on, today)` is true gives `W_RATE_STALE`,
      naming the item, its source and its date.
  13. **Sources.** Every row or fee used is listed once in `sources`; `from` is `"pack <CC>"` or `"given"`.
      A rate table used for any conversion is listed too, with `from "rates <file>"`, and `rate_age_issue`
      is applied to it against `shipment_date`.
- **Also produces:**
  - `compute(data: dict, today: date, data_dir: Optional[Path] = None, roots: Optional[List[Path]] = None)
    -> dict`, the output object above, used by `cost landed` and Task 11. `roots` goes to `load_pack`;
    `rates_file` is read relative to `data_dir`. The CLI passes `--data` as `data_dir`. Blocking errors raise
    `LandedError(issues)`; the CLI prints them with exit 2.
  - `cbm(length_cm, width_cm, height_cm, boxes) -> Decimal`, in m³ to 3 decimals.
  - `chargeable_kg(gross_kg, volume_m3, mode) -> Decimal`, which uses `data/chargeable.json`.
    - The file holds `{"air": 167, "road": 333, "sea": 1000}` kg per m³, with the note "common convention;
      your forwarder's factor wins".
    - Other modes give `ValueError`.
  - CLI `cost cbm --dims LxWxH --boxes N` and `cost chargeable --gross --volume --mode`.

- [ ] **Step 1: Write the failing golden test first.** The figures below were worked out by hand from the
  `zz` fixture and the demo lines, before any engine code.
  - The demo lines: 1200 pcs at 11.90, 800 pcs at 8.70 and 600 pcs at 9.05.
  - Net weights 1920, 720 and 840 kg; gross weights 2040, 768 and 880 kg; boxes 120, 40 and 50.
  - The costs as in the input above, with `allocate_by "weight"` and `--today 2026-12-06`.
  - `run_landed(name, **changes)` loads the fixture, applies the changes, and calls `landed.compute(data,
    date(2026, 12, 6), data_dir=<tmp>, roots=[<fixtures>/packs])`.

```python
def test_golden_zz(self):
    r = run_landed("zz-demo.json")
    L = r["lines"]
    self.assertEqual([x["goods"] for x in L], [1428000, 696000, 543000])
    self.assertEqual([x["export_clearance"] for x in L], [8297, 3124, 3579])
    self.assertEqual([x["main_carriage"] for x in L], [58080, 21866, 25054])
    self.assertEqual([x["insurance"] for x in L], [6638, 2499, 2863])
    self.assertEqual([x["customs_value"] for x in L], [1501015, 723489, 574496])
    self.assertEqual([x["duty"] for x in L], [172800, 72349, 28725])           # line 1: minimum per kg wins
    self.assertEqual([x["duty_basis"] for x in L], ["min_per_kg", "ad_valorem", "ad_valorem"])
    self.assertEqual([x["excise"] for x in L], [0, 0, 0])
    self.assertEqual([x["fees"] for x in L], [4203, 1582, 1813])                # 5598 + 2000 allocated
    self.assertEqual([x["import_clearance"] for x in L], [11063, 4165, 4772])
    self.assertEqual([x["unloading_at_destination"] for x in L], [3319, 1249, 1432])
    self.assertEqual([x["vat"] for x in L], [200858, 95501, 72387])
    self.assertEqual([x["landed"] for x in L], [1692400, 802834, 611238])
    self.assertEqual([x["per_unit"] for x in L], [1410, 1004, 1019])
    self.assertEqual(r["totals"]["landed"], 3106472)
    self.assertEqual(r["totals"]["vat"], 368746)
    self.assertEqual(r["at_rule"], {"EXW": 2667000, "FCA": 2682000, "CPT": 2787000, "CIP": 2799000,
                                    "DAP": 2787000, "DPU": 2793000, "DDP": 3457218})   # DDP includes VAT 368746
    self.assertEqual([x["qty"] for x in L], ["1200", "800", "600"])                # echoed for Task 11
    self.assertEqual([x["lookup_code"] for x in L], ["630221", "630251", "630260"])
    self.assertIn("W_CUSTOMS_VALUE_FULL_CARRIAGE", [i["code"] for i in r["issues"]])  # cif basis, carriage above 0
    self.assertEqual(L[0]["alternatives"][0]["regime"], "ZZ-TR PTA")
    self.assertEqual(L[0]["alternatives"][0]["duty"], 30020)
    self.assertEqual(L[0]["alternatives"][0]["landed"], 1549620)
    self.assertEqual(L[0]["alternatives"][0]["vat"], 183724)
    self.assertEqual(r["landed_alternative"], 2963692)
    self.assertTrue(r["complete"]); self.assertEqual(r["missing"], [])
```

- [ ] **Step 2: Write the other failing tests.**

```python
def test_insurance_missing(self):     # costs.insurance null -> complete False; (None, "insurance") in [(m["line"], m["item"]) for m in missing];
                                      # "customs_value", "duty", "vat", "landed" in totals["incomplete"];
                                      # at_rule["CIP"] is None, at_rule["DDP"] is None, at_rule["CPT"] == 2787000
def test_rate_missing_not_zero(self): # a line with hs "999911" -> its duty None, reason names the pack row; "landed" in that line's incomplete
def test_national_code_needed(self):  # hs "850110" -> duty None, reason contains "85011000"
def test_origin_digits_not_used(self):  # hs "850110000011", dest_code null -> lookup_code "850110", duty None, reason contains "85011000";
                                        # with dest_code "85011000" -> duty found at 3 %
def test_negative_input(self):        # costs.main_carriage "-1050.00" -> LandedError with E_INPUT_INVALID naming the field;
                                      # line 2 gross_kg "-768" -> E_INPUT_INVALID line 2
def test_fee_currency_missing(self):  # fixture variant with the fixed fee in EUR, no rates_file -> "fees" in every line's incomplete
                                      # (the percent fee alone is allocated); a missing entry for that fee whose reason names "EUR"
def test_min_in_eur(self):            # fixture variant min_currency EUR, no rates_file -> line 1 duty None ("EUR")
                                      # with the ECB fixture table -> line 1 duty 181440 ("min_per_kg")
def test_show_in_uzs(self):           # rates_file = CBU fixture table saved into <tmp>/rates, show_in "UZS" -> show_in.landed == 39919563112,
                                      # show_in.rate_text "1 USD = 12850.45 UZS"; the table is in sources with from "rates <file>"
def test_generic_mode(self):          # destination "QQ" -> duty/excise/vat None on every line, W_CUSTOMS_BASIS_ASSUMED;
                                      # with extra_rates duty 6302 10 % "broker e-mail 2026-12-01" -> line 2 duty 72349, source listed "given"
def test_sea_rules(self):             # mode "sea" -> at_rule["CIF"] == 2799000 and "FOB" present; mode "road" -> no "CIF"
def test_stale_row(self):             # --today 2027-12-06 -> W_RATE_STALE for each pack row used
def test_alloc_basis_missing(self):   # line 2 gross_kg null with allocate_by "weight" -> LandedError, E_ALLOC_BASIS, line 2;
                                      # line 3 boxes null with allocate_by "boxes" -> E_ALLOC_BASIS, line 3
def test_alloc_zero_sum(self):        # all gross_kg "0" -> E_ALLOC_BASIS
def test_cli_blocked(self):           # zz copied into <tmp data>/packs/zz; cost landed with line 2 gross_kg null -> exit 2, codes ["E_ALLOC_BASIS"]
def test_hs_typed_forms(self):        # hs "6302.21" works like "630221"; hs "63O2" and "63022" -> LandedError E_INPUT_INVALID line 1
def test_preferential_chosen(self):   # regime "ZZ-TR PTA" -> line 1 duty 30020, its alternatives[0].regime "standard";
                                      # lines 2 and 3 keep duty 72349 and 28725 with W_REGIME_FALLBACK for each; VAT and excise as in
                                      # the golden test except line 1 VAT 183724; totals.landed 2963692
def test_cbm_chargeable(self):        # cbm(60, 40, 30, 210) == Decimal("15.120"); chargeable_kg(Decimal("3688"), Decimal("15.12"), "road") == Decimal("5034.96")
```

  `chargeable_kg` returns max(gross, volume × factor) with 2 decimals half-up; 15.12 × 333 = 5034.96.
- [ ] **Step 3: Run to fail.** `python -m unittest tests.test_landed -v`.
- [ ] **Step 4: Implement** `landed.py` and `cmd_cost.py` (`cost landed`, `cost cbm`, `cost chargeable`).
- [ ] **Step 5: Run all tests.** Expected: OK.
- [ ] **Step 6: Commit.** Message `Engine: landed cost from EXW to the buyer's door, sourced and dated`.

---

### Task 10: Documents use packs and rates

**Files:**
- Modify `docmodel.py`, `checks.py`, `cli.py`, `render_html.py`, `render_xlsx.py`, `readback.py` and
  `data/labels.json`.
- Tests in `tests/test_render_readback.py`, `tests/test_checks.py`, `tests/test_golden_demo.py` and
  `tests/test_cli.py`.

**Interfaces:**
- Consumes: Task 5 `load_table`, `convert`, `rate_text`, `rate_age_issue`, `RateMissing`; Task 8
  `chpl_match`; Task 6 `texts.json`.
- Produces:
  - **`DocInput.conversion`:** optional `{"to": "TRY", "rates_file": "rates/tcmb_2026-12-05_ForexBuying.json"}`.
    The path is relative to `--data`.
    - Allowed on priced kinds only; otherwise `E_INPUT_INVALID`.
    - A missing or invalid file gives `E_INPUT_INVALID`; a pair the table cannot make gives
      `E_RATE_MISSING`. Plus `rate_age_issue` against `issue_date`.
    - Below the total the document prints: label `total_in` and the converted total, then the rate line
      `rate_text · <source credit>, <rate type label>, <rate date DD.MM.YYYY>`.
    - Read-back compares both.
  - **`DocInput.end_use_clause: bool`** (default false). Allowed on `proforma` (and `quotation`, from
    Task 11); otherwise `E_INPUT_INVALID`. It prints label `end_use_clause` in each document language.
  - **`W_CHPL`** from `check()` for each line whose HS code matches. Message: "line <n>: HS <code> is on the
    Common High Priority List (version <v>): re-export risk; the end-use clause can be added; a specialist
    should check." A `partial` match (a code shorter than the item, such as a 4-digit heading) gives the
    same code with "is possibly on" in place of "is on".
  - **The KDV note.** When the seller profile's `country` is `TR` and the kind is `invoice_data`, the
    document prints the Türkiye pack's `kdv_export_exemption` text, and its `value` (the GİB exemption
    code) when there is one. It sits under label `for_e_invoice`, is read back, and with no TR pack gives
    `W_PACK_TEXT_MISSING`. A pack text used on a document whose `checked_on` is stale on the document's
    `issue_date` gives `W_RATE_STALE`.
  - **New label keys in `labels.json`**, exact text:
    - `total_in`: EN "Total in", TR "Toplam tutar", RU "Итого в".
    - `for_e_invoice`: EN "For your e-invoice", TR "e-Fatura için", RU "Для электронного счёта".
    - `fx_forexbuying`: "forex buying" / "döviz alış" / "покупка".
    - `fx_forexselling`: "forex selling" / "döviz satış" / "продажа".
    - `fx_official`: "official rate" / "resmî kur" / "официальный курс".
    - `fx_reference`: "reference rate" / "referans kur" / "справочный курс".
    - `end_use_clause`, a template the skill tells the user to have checked by a specialist:
      - EN: "End use: the buyer confirms that the goods will not be sold, supplied, transferred or
        exported, directly or indirectly, to the Russian Federation or Belarus, or for use there."
      - TR: "Nihai kullanım: Alıcı, malların doğrudan veya dolaylı olarak Rusya Federasyonu'na veya
        Belarus'a satılmayacağını, tedarik edilmeyeceğini, devredilmeyeceğini veya ihraç edilmeyeceğini
        ve bu ülkelerde kullanılmayacağını kabul eder."
      - RU: "Конечное использование: покупатель подтверждает, что товары не будут прямо или косвенно
        проданы, поставлены, переданы или экспортированы в Российскую Федерацию или Республику
        Беларусь либо для использования в них."

- [ ] **Step 1: Write the failing tests.**

```python
def test_golden_conversion(self):   # demo as invoice_data, conversion to TRY with the TCMB fixture table:
                                    # HTML holds "949,995.46" and "1 USD = 34.1234 TRY"; read-back passes
def test_conversion_wrong_base(self):  # conversion to UZS with the TCMB table -> exit 2 E_RATE_MISSING
def test_conversion_rate_date(self):   # issue_date 2026-12-20 with the 2026-12-05 table -> W_RATE_DATE
def test_golden_chpl(self):         # demo proforma, line 3 hs_code = first chpl item padded to 6 digits -> W_CHPL with line 3;
                                    # the unchanged demo proforma has no W_CHPL
def test_end_use_clause(self):      # proforma with end_use_clause true, langs en+ru -> both clause texts in HTML;
                                    # packing_list with it -> E_INPUT_INVALID
def test_kdv_note(self):            # TR profile, invoice_data -> the pack's kdv_export_exemption text in HTML and read back
def test_kdv_note_stale(self):      # same, with issue_date 13 months after the text's checked_on -> W_RATE_STALE naming kdv_export_exemption
```

- [ ] **Step 2: Run to fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Documents: rate source on conversions, CHPL warning, end-use clause, KDV
  note`.

---

### Task 11: Quotation

**Files:**
- Create `scripts/caravan/pricing.py`.
- Modify `docmodel.py`, `checks.py`, `profile.py`, `cli.py`, `cmd_cost.py`, `render_html.py`,
  `render_xlsx.py`, `readback.py` and `data/labels.json`.
- Create `tests/test_pricing.py` and `tests/test_quotation_doc.py`.

**Interfaces:**
- Consumes: Task 9's `landed.compute(data, today, data_dir, roots) -> dict` (the same dict `cost landed`
  prints; its `lines[]` echo `qty`, `hs_code`, `description` and the rest), `incoterms.includes`,
  `money.line_minor`, Task 2 `parse_decimal`, Task 8 `chpl_match`, `xlsx.write_workbook`, and
  `numbering.Counter`.
- Produces:
  - **`parse_margin(text) -> Tuple[Decimal, List[Issue]]`.**
    - It strips spaces and one leading or trailing `%` (`"%18"`, `"18%"`), accepts one decimal comma
      (`"18,5"`), and parses with `parse_decimal` (so `"NaN"` is refused).
    - It needs `0 ≤ m < 100`, else `E_MARGIN`.
    - `0 < m < 1` gives `W_MARGIN_SMALL`.
  - **`quote(landed_result, rule, margin, separate_costs=False) -> dict`.**
    - Cost per line = `goods + the allocated components rule includes`.
    - **For `DDP` add duty, excise, fees and VAT** (Task 9 rule 9: the seller pays the import taxes and
      cannot recover the VAT).
    - Any part that is `null` **or listed in the line's `incomplete[]`** counts as missing and gives
      `E_COST_MISSING`, naming the line and the part: no price without a full cost. (With insurance missing
      on a `cif` basis, duty and VAT are numbers worked from a short customs value; they must not price a
      DDP quote.)
    - **For `DDP`, `W_DDP_TAX_ON_COST`:** duty and VAT are worked on the cost-based customs value, but at
      the border they are worked on the sale price, so they are low by about margin × rate. "Have the
      customs broker check duty and VAT on the sale price."
    - `unit_price = cost / (1 − m/100) / qty`, rounded half-up to the currency's minor unit.
      `line_total = line_minor(qty, unit_price)`.
    - **`separate_costs=True`** (rules that include main carriage or insurance):
      - the freight and insurance rows carry the allocated `main_carriage` and `insurance` totals **at
        cost**, each only when the rule includes it (otherwise that row stays `null`);
      - `unit_price = (cost / (1 − m/100) − the line's carriage and insurance shares) / qty`, rounded once,
        so the margin sits in the goods price.
      - Freight and insurance are never marked up: moving margin into the freight row would move value out
        of the goods, and carriage after the border can leave the customs value. That is a lever on the
        declared value (spec §5).
    - Margins are percentage strings with 2 decimals (half-up), per line and overall, as `(price − cost) /
      price`, where a line's price includes its carriage and insurance shares when separate.
    - Output: `{rule, margin_target, margin_actual, separate_costs, lines[{no, sku, description, hs_code,
      qty, unit, cost, unit_price, line_total, margin_actual}], freight, insurance, totals{cost, price},
      warnings}`, plus `W_CHPL` per matching line. `freight` and `insurance` are `null` unless separate.
  - **CLI `cost quote <landed-input> --rule R --place P --margin M --doc-id ID [--inland]
    [--separate-costs] [--today YYYY-MM-DD] [--out file]`.**
    - It writes a quotation `DocInput` JSON with:
      - kind `quotation`, `issue_date` = `--today` (default: today), `langs` = the profile's
        `default_langs`;
      - the lines with unit prices filled;
      - by default `freight` and `insurance` `null` and `costs_in_unit_prices: true`;
      - with `--separate-costs`, the `freight` and `insurance` amounts and `costs_in_unit_prices: false`.
    - `buyer`, `payment_terms`, `validity_days` and `lead_time` are left `null`, for the skill to fill with
      text only.
    - It goes to `--out`, or by default to `<data>/documents/quotation_<ID>.json`.
    - It also writes `<data>/workings/workings_<ID>.xlsx`, whose A1 reads "INTERNAL — price workings, not
      for the buyer". The `workings/` folder keeps it away from the buyer files in `documents/`.
    - It prints the workings.
  - **Document kind `quotation`** (in `KINDS`), numbered like the proforma.
    - The prefix is `Profile.quotation_prefix`, default `"QT"`.
    - `quotation` joins `readback.PRICED_KINDS`, so its unit prices, line amounts, total and words are
      printed and read back.
    - `check()` requires `buyer`, `validity_days`, `payment_terms` and `lead_time` (new `DocInput.lead_time:
      Optional[str]`), each missing one giving `E_QUOTE_FIELD`.
    - `doc revise` is allowed on `quotation` (a final quotation is otherwise a dead end).
    - A proforma made from a quotation takes its own `doc_id`. Reusing the quotation's `doc_id` gives
      `E_NUMBER` (Task 3).
  - **`DocInput.costs_in_unit_prices: bool`** (default false; allowed on `proforma` and `quotation`).
    - When true, a freight or insurance amount gives `E_COSTS_TWICE`, and `W_INSURANCE_MISSING` is not
      raised.
    - When true and the rule includes main carriage, `W_COSTS_IN_PRICES`: "destination customs and the
      Turkish export declaration may need freight and insurance shown separately; `cost quote
      --separate-costs` shows them."
    - The terms line adds label `costs_in_prices`.
  - **Label keys:**
    - `quotation`: "Quotation" / "Fiyat Teklifi" / "Коммерческое предложение".
    - `lead_time`: "Lead time" / "Teslim süresi" / "Срок поставки".
    - `costs_in_prices`: "Seller's costs under this rule are included in the unit prices" / "Bu kurala
      göre satıcı masrafları birim fiyatlara dahildir" / "Расходы продавца по этому условию включены в
      цены за единицу".

- [ ] **Step 1: Write the failing tests** (the `zz-demo.json` landed input, rule `CIP`, margin `"18"`).

```python
def test_golden_quote(self):
    r = landed.compute(zz_input, date(2026, 12, 6), data_dir=tmp, roots=[FIXTURES / "packs"])
    q = quote(r, "CIP", Decimal("18"))
    self.assertEqual([x["cost"] for x in q["lines"]], [1501015, 723489, 574496])
    self.assertEqual([x["unit_price"] for x in q["lines"]], [1525, 1103, 1168])
    self.assertEqual([x["line_total"] for x in q["lines"]], [1830000, 882400, 700800])
    self.assertEqual(q["totals"], {"cost": 2799000, "price": 3413200})
    self.assertEqual([x["margin_actual"] for x in q["lines"]], ["17.98", "18.01", "18.02"])
    self.assertEqual(q["margin_actual"], "17.99")
def test_ddp_includes_vat(self):
    q = quote(r, "DDP", Decimal("18"))
    self.assertEqual([x["cost"] for x in q["lines"]], [1883301, 894587, 679330])   # VAT 200858, 95501, 72387 included
    self.assertEqual(q["totals"]["cost"], 3457218)
    self.assertEqual([x["unit_price"] for x in q["lines"]], [1914, 1364, 1381])
    # W_DDP_TAX_ON_COST in q["warnings"]; with the vat row's rate blanked -> E_COST_MISSING naming "vat"
def test_separate_costs(self):
    q = quote(r, "CIP", Decimal("18"), separate_costs=True)
    self.assertEqual([x["unit_price"] for x in q["lines"]], [1471, 1072, 1121])
    self.assertEqual([x["line_total"] for x in q["lines"]], [1765200, 857600, 672600])
    self.assertEqual((q["freight"], q["insurance"]), (105000, 12000))               # at cost
    self.assertEqual(q["totals"], {"cost": 2799000, "price": 3412400})
    self.assertEqual([x["margin_actual"] for x in q["lines"]], ["17.97", "17.97", "17.99"])
    self.assertEqual(q["margin_actual"], "17.98")
def test_margin_forms(self):        # "18%", "%18", " 18 " -> 18; "18,5" -> Decimal("18.5"); "0.18" -> W_MARGIN_SMALL;
                                    # "100", "-5", "abc", "NaN" -> E_MARGIN
def test_cost_missing(self):        # insurance null: rule CIP -> E_COST_MISSING; rule DDP -> E_COST_MISSING naming "duty"
                                    # (incomplete, not null); rule CPT -> priced
def test_quote_cli_writes_input(self):  # cost quote ... -> <data>/documents/quotation_<ID>.json with unit_price "15.25",
                                        # costs_in_unit_prices true, issue_date = --today, langs = profile default_langs;
                                        # <data>/workings/workings_<ID>.xlsx A1 starts with "INTERNAL"; nothing named workings in documents/
def test_quote_cli_separate(self):  # --separate-costs -> freight "1050.00", insurance "120.00", costs_in_unit_prices false
def test_quotation_final_number(self):  # filled quotation, doc build --final -> number "QT-2026-0001"; HTML holds "15.25" and "34,132.00";
                                        # read-back passes; no "Caravan" in HTML
def test_quotation_readback(self):  # edit the total in the rendered quotation HTML -> E_READBACK_MISMATCH
def test_proforma_reusing_quote_id(self):  # quotation doc-a final (QT-2026-0001), then proforma doc-a --final -> exit 2 E_NUMBER naming
                                           # "QT-2026-0001"; no proforma file carries a QT number
def test_quotation_revise(self):    # doc revise on the final quotation with a changed price -> "QT-2026-0001 Rev. 1"
def test_quotation_fields(self):    # lead_time null -> E_QUOTE_FIELD
def test_costs_twice(self):         # costs_in_unit_prices true with freight "1050.00" -> E_COSTS_TWICE
def test_cip_no_insurance_warning_when_in_prices(self):  # CIP quotation, costs in prices -> no W_INSURANCE_MISSING; W_COSTS_IN_PRICES present
```

- [ ] **Step 2: Run to fail.**
- [ ] **Step 3: Implement.** Allow `end_use_clause` on `quotation` too.
- [ ] **Step 4: Run all tests.** Expected: OK.
- [ ] **Step 5: Commit.** Message `Engine: quotation priced from cost and margin, with internal workings`.

---

### Task 12: Skills, evals and pack contribution docs

**Files:**
- Create the skills:
  - `skills/hs-code/SKILL.md` and `references/hs-rules.md`;
  - `skills/landed-cost/SKILL.md`, `references/landed-cost-input.md` and `references/without-python.md`;
  - `skills/quotation/SKILL.md` and `references/quotation-rules.md`.
- Modify `skills/export-documents/SKILL.md` and `references/document-rules.md`, `skills/setup/SKILL.md`, and
  `plugins/caravan/README.md`.
- Create the evals: `evals/hs-code-tr-prompt/`, `evals/hs-code-no-cheaper-code/`,
  `evals/landed-cost-missing-rate/`, `evals/landed-cost-tashkent/`, `evals/quotation-cip-margin/` and
  `evals/quotation-chpl-clause/`.
- Create `CONTRIBUTING.md` (the pack section) and `.github/ISSUE_TEMPLATE/rate-correction.md`.

**Interfaces:**
- Consumes: the CLI commands of Tasks 4–11, called as in Plan 1. That is: ``<python>
  "${CLAUDE_PLUGIN_ROOT}/scripts/caravan_cli.py" <command> --data caravan-data``. The Python command order is
  `python3`, `python`, `py -3`, and when the variable is empty the plugin folder is two levels above the
  skill.
- Produces the rules each skill must state, beyond Plan 1's:
  - **All three skills:**
    - The engine is the only source of numbers; Claude never converts or adds up in chat while Python
      works.
    - Every rate is shown with its source and date checked.
    - Missing is shown as missing, never as zero, and the total is marked incomplete.
    - Never suggest under-invoicing, splitting a shipment to avoid duty, or a cheaper code. Never compare
      `allocate_by` choices, or separate against included costs, by the duty they give.
    - "Not legal or tax advice; confirm with a customs broker."
    - Never send anything to anyone.
    - Without Python: follow `landed-cost/references/without-python.md`, and stamp every figure "not
      machine-checked — verify before sending".
    - On `W_CHPL`, say that the exporter and its bank can face sanctions risk, and that a specialist should
      check.
  - **Rates.**
    - Run `fx fetch <source>` with the pack's `fx_source`, or `ecb` when there is no pack.
    - On `E_FETCH_FAILED` or `E_RATE_FILE_INVALID`, the file must be saved **byte for byte**, then
      `fx import` run on it:
      - in Claude Code, a shell download of `manual.url` to `manual.save_to` (`curl -o`, or PowerShell
        `Invoke-WebRequest -OutFile`), with certificate checks on;
      - otherwise, ask the user to open `manual.url` in a browser and save the page as `manual.save_to`.
    - Never write rate numbers into a file by hand, and never save page text from a web-fetch tool: it is
      not the raw file, and a mistyped rate would still print with a real source and date. This follows the
      runtime spike's provisional fetch decision (`docs/spikes/2026-12-runtime.md`).
    - For a past date, save the source's dated file the same way and run `fx import`.
    - Never use another rate site, and never turn off certificate checks.
  - **`hs-code`.**
    - Triggers: "GTİP bul", "GTİP nedir", "HS kodu bul", "gümrük tarife pozisyonu".
    - Give candidates with their reasoning from `hs suggest`, and the national 12-digit code from `hs check`
      when the pack has it.
    - On `W_NO_CODES`, explain how to get the official code list (the source in the pack's `codes_build`)
      and run `pack build-codes <cc> <file>`.
    - Name the customs broker for anything uncertain.
    - Run `hs record` only after the user confirms a code.
    - Show the CHPL warning text with "a specialist should check".
  - **`landed-cost`.**
    - Triggers: "maliyet hesapla", "kapıya maliyet", "gümrük vergisi ne kadar", "landed cost".
    - Ask for the forwarder's freight quote, the insurer's premium and the clearance costs; never invent
      them.
    - Present per unit and per shipment, with VAT apart.
    - Show the preferential rate beside the standard one, with the proof of origin it needs. Switch only
      when the user confirms they can prove origin.
    - For volume and chargeable weight, use freightutils if it is installed, otherwise `cost cbm` and
      `cost chargeable`.
    - Fetch the destination pack's `fx_source` table first and set `rates_file` to it: minimums and fees
      are often in the destination's currency.
    - Set `dest_code` when the destination rates at national codes; ask the user or broker for it, never
      guess it from the origin's 12-digit code.
    - `references/landed-cost-input.md` explains `W_CUSTOMS_VALUE_FULL_CARRIAGE` and `W_REGIME_FALLBACK`.
  - **`quotation`.**
    - Triggers: "teklif hazırla", "fiyat teklifi", "quote", "teklif ver".
    - Ask whether the buyer wants freight and insurance shown separately (`--separate-costs`) or in the
      unit prices. Explain `W_COSTS_IN_PRICES` when it appears.
    - Run `cost quote`, then fill buyer, validity, payment terms and lead time as text only, then `doc build`
      as a draft. Run `--final` only when the user says final.
    - The workings stay with the user and never go into the buyer's document.
    - On `W_CHPL`, offer the end-use clause and say it is a template to have checked.
    - On `W_DDP_TAX_ON_COST`, say that duty and VAT should be checked on the sale price by the customs
      broker before the quotation is sent.
  - **`export-documents`:**
    - conversions through `conversion` with a saved rate table;
    - the CHPL warning and clause;
    - the KDV note on the invoice data sheet;
    - its references point to the origin pack's `rules/*.md` and `export_proceeds_deadline`;
    - how a quotation becomes a proforma: a **new `doc_id`**, the same lines, and the quotation's form kept
      (`costs_in_unit_prices`, or the freight and insurance rows).
  - **`setup`:** ask for the quotation series (default `QT`).
  - **`README.md` (plugin):** add the three fetch URLs from `data/sources.json`, the `caravan-data` folders
    `fetched/`, `rates/`, `packs/`, `workings/` and `classifications.json`, and that nothing else is sent.
  - **`CONTRIBUTING.md`:**
    - how to add a pack (the layout from `packs/FORMAT.md`);
    - every row needs `source` and `checked_on`;
    - run `pack check <cc>`; `test_packs_valid` picks a new pack up by itself;
    - corrections need a source;
    - at each release, compare `data/chpl.json` with the latest public CHPL and update `version` and
      `checked_on` (spec §6.4).
  - **The issue template** asks for the country, the code, the current value, the correct value, the source
    URL and the date checked.

- [ ] **Step 1: Write the eval cases** in Plan 1's format (`case.yaml`, `prompt.md`, `graders/*.md`). The
  `landed-cost-tashkent` graders include one line: a rate file is saved byte for byte, never typed or
  taken from page text. Run `python tools/check_evals.py`. Expected: the new cases parse; exit 0.
- [ ] **Step 2: Write the skills and references.**
- [ ] **Step 3: Run** `claude plugin validate --strict --profile directory plugins/caravan`. Expected: only
  `ICON_MISSING`, and all five skills listed.
- [ ] **Step 4: Run all tests and the clean scan.** Expected: OK and exit 0.
- [ ] **Step 5: Commit.** Message `Skills: hs-code, landed-cost and quotation; export-documents uses rates and
  the CHPL`.

---

### Task 13: Demo, walk-through and independent review

**Files:**
- Create `examples/demo-company/landed-input.json`: the demo lines, destination `UZ`, `shipment_date
  2026-12-15`, mode `road`, the costs of the `zz` input.
  - Each line's `dest_code` is the national code from Task 1's `UZ_DUTY_<code>` line (null where Task 1
    found none).
  - `rates_file` is `null` in the file: the walk-through fetches the CBU table first.
- Create `tests/test_golden_landed_demo.py`.
- Modify `progress.md`.

**Interfaces:** Consumes everything above.

- [ ] **Step 1: Write the demo test.** Write a copy of the CBU fixture that adds a synthetic entry for every
  currency the UZ pack names (its `min_currency` cells and fee currencies) and the fixture lacks. Import it
  (`fx import cbu`) into a temp data folder, set the demo input's `rates_file` to that table, and run
  `cost landed` with the real UZ pack and `--today` set to the research doc's date. Assert:
  - `ok`;
  - `at_rule["CIP"] == 2799000` (rates do not enter it);
  - every line whose `UZ_DUTY_*` rate Task 1 found has a `duty` value; any other line has a `missing`
    entry with a reason;
  - `fees` has a value on every line when Task 1 found the fees;
  - `sources` has a `source` and a `checked_on` for every rate used, and lists the CBU table;
  - VAT is not in `landed`;
  - `cost quote --rule CIP --margin 18` on the same input prices each line (CIP uses no rate);
  - `cost quote --rule DDP --margin 18` prices each line when every duty, fee and VAT was found, or gives
    `E_COST_MISSING` naming the gap.
- [ ] **Step 2: Run all tests, validate, the clean scan and `check_evals`.** Expected: OK, only
  `ICON_MISSING`, exit 0, exit 0.
- [ ] **Step 3: Owner walk-through steps** (written into `progress.md` under "Open for the owner"; not run
  by an agent):
  1. Install from the local folder.
  2. "Pamuklu nevresim takımı için GTİP bul".
  3. "Taşkent'te alıcının kapısına maliyeti nedir?" using the demo landed input. Note whether `fx fetch cbu`
     worked or the manual download was needed.
  4. "2.000 takım CIP Taşkent %18 kârla teklif hazırla". Try it once with costs in the prices and once with
     freight and insurance shown separately.
  5. Mark the quotation final, then make the proforma from it (with its own `doc_id`).
  6. Print to PDF.
  7. Record what happened.
- [ ] **Step 4: Independent review.** Dispatch `caravan-verifier` (it built nothing) with this plan, the
  spec and the diff `main..build/plan-2`. Expected: VERDICT PASS. Findings go through the fix loop.
- [ ] **Step 5: Update `progress.md`.** Record:
  - where things stand;
  - what was verified and what was not;
  - every `[TO CONFIRM]` line from Task 1, under "Open for the owner", the `GTIP` decision first;
  - the Plan 1 minors moved to Plan 3 (see "Where this plan sits"), as a backlog list;
  - the GitHub handle and noreply-email proposal, still waiting for his OK.
- [ ] **Step 6: Commit.** Message `Plan 2: demo landed cost and quotation, verified`.
