# Caravan Plan 3: market research, buyer check, feasibility and launch readiness — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Caravan answers the last three questions of the deal chain, every figure sourced and dated:
- "Is Uzbekistan a good market for HS 6302?"
- "Check this buyer before I quote."
- "Write a short feasibility study for this market."

It also gets ready to publish: the final mark and icon, the README in English and Turkish, sample documents and
the repo extras. **Publishing itself is not in this plan.** It waits for the owner's OK (spec §11).

**Architecture:** the engine gains these pieces:
- Comtrade, WITS, sanctions-list and GLEIF readers, which follow the Plan 2 split. `fetch.py` is the only
  network code. Parsers are pure and are tested on synthetic files in the real layouts.
- a market calculator;
- a local name matcher;
- a report model that renders Markdown and print-ready HTML;
- a feasibility composer that reuses `landed.compute` and `pricing.quote`.

The new CLI groups `market`, `tariff`, `lists`, `buyer`, `report` and `feasibility` print one JSON object each,
like Plan 2's. Three new skills call them.

**Tech Stack:** Python ≥ 3.9 standard library only (`decimal`, `difflib`, `xml.etree.ElementTree.iterparse`,
`zipfile`, `csv`, `json`, `urllib.request`, `unittest`); Markdown skills; SVG built by a stdlib script; headless
Microsoft Edge (already on the owner's PC) to turn SVG/HTML into PNG; `claude plugin validate` (local, free).

**Spec:** `docs/superpowers/specs/2026-12-05-caravan-design.md`. Executors read both documents. Plans 1 and 2 are
merged; their code is the base. Source facts: `docs/research/2026-12-plan-3-sources.md` (its `## Decisions`
block; it is committed with this plan).

## Where this plan sits

Plan 3 of 3. It covers what Plan 2 left:
- WITS tariffs for destinations with no pack;
- Comtrade, the sanctions lists, GLEIF and MASAK;
- the `market-research`, `buyer-check` and `feasibility` skills;
- the mark, icon, README samples and repo extras;
- the validator's marketplace-install advice;
- the Plan 1 minors and the Plan 2 review leftovers listed in `progress.md`.

**Owner decisions this plan needs** (Task 1 asks them in one message; until they are answered, the default in
brackets is built, and nothing that depends on a "yes" is done):
1. **The live format check** (Task 1): one download per source to read the field names only. The sizes are
   UK XML about 22.3 MB, EU XML about 26.6 MB, and OFAC ZIP and UN XML unmeasured. Each file is deleted after.
   [Default: no download. The parsers follow the documented names, and the live check moves to the owner's
   walk-through.] A separate, smaller question: header-only requests (no file body) to the UN and OFAC
   download addresses, to learn the hosts their signed redirects go to. [Default: no. `lists fetch un|ofac`
   then fails safe, and the skill uses `lists import <kind> <file>` after the user downloads the file in a
   browser.] The same question covers Comtrade's reference list of reporter and partner codes, which
   checks `data/m49.json`.
2. **The EU list token.** The EU file needs a token that the EU ties to a registered FSF account. A shared
   token is published by a third party; the EU does not say whether that use is allowed. The choices are:
   (a) the user's own token, (b) the shared token, (c) link only. [Default: (a) when the user has one, else
   (c).]
3. **Comtrade figures in a public sample.** Is a market-screen sample built from real fetched Comtrade figures
   allowed in the README? [Default: no sample market screen in the repo; the README describes it in words.]
4. **The font for the wordmark:** one download of an OFL serif (name, source and size are given when asking).
   [Default: none. The wordmark is drawn as geometric paths by the build script, with no font file.]

**Not in this plan:** HS-6 description texts fetched at run time (no licence stated, research `HS6_TEXTS`); the
`books` features (v2); publishing, pushing, the marketplace listing and the directory submission (spec §11); the
Plan 2 leftovers that can still wait (private helpers shared across modules, `Pack.alternatives` with longer
rows, a `show_in` incomplete marker, and the two owner decisions on user packs and `dest_code`). They stay listed
in `progress.md`.

## Global Constraints

- Python 3.9 or newer, standard library only; no `pip install`, no compiled parts (spec §8). The brand build
  script under `tools/brand/` follows the same rule.
- UTF-8 for every file read and write; `sys.stdout.reconfigure(encoding="utf-8")` at CLI entry. Turkish case is
  folded with `textfold.fold`, never by locale (spec §8).
- Money is integers in the smallest currency unit. Shares, rates, growth and points are `Decimal` (context
  precision 28) or `Fraction`, never `float`. Every figure is rounded once, half-up, where its task says.
- HS codes are strings, always. **A missing value is `null`, never 0**; every figure that depends on it is
  marked incomplete and the gap is listed (spec §5, §6.2).
- Errors block, warnings inform: CLI exit 2 with errors (no file written), 0 otherwise, 1 on a crash.
- **Only `fetch.py` touches the network**, only for URLs built from `data/sources.json`, never with TLS
  verification off. Tests never touch the network (spec §6.1).
- **A buyer's name never leaves the user's computer for a sanctions check.** Lists are downloaded whole and
  searched locally. GLEIF is queried with the buyer's public name and country only (spec §5, §6.4).
- **A list hit is "possible match, check this", never a verdict**; no hit is "no match found in <list> dated
  <date>", never "clean" (spec §6.4).
- Licences:
  - no UN Comtrade rows, no sanctions-list copies, no WITS rows, no ICC text and no WCO HS texts in the repo;
  - fixtures are synthetic numbers and **invented names** in the real file layouts, never a real listed name;
  - reports show the user's own fetched figures with "Source: UN Comtrade, retrieved <date>" (research
    `COMTRADE_TERMS`). The UK list is credited "Contains public sector information licensed under the Open
    Government Licence v3.0". GLEIF is credited "LEI data: GLEIF, CC0", with no claim of endorsement.
- Every report figure has a source and retrieval date or is tagged `[TO CONFIRM]` (`[TEYİT]` in Turkish). Report
  skeleton: summary with the verdict → findings → analysis → recommendations → limits and data gaps (spec
  §6.2).
- Buyer-check and feasibility reports carry "Not legal or tax advice" (spec §5).
- Nothing in Caravan helps lower a declared value, avoid a list, or reword a name to dodge a match (spec §5).
- No company data anywhere, fixtures included. Examples use the fictional demo company only (spec §5, §7.4).
- Documents carry only the user's brand; **reports** (internal, for the user) carry no brand at all. The
  Caravan mark appears only in the README, the icon and the social preview (spec §6.5, §7).
- Inside `plugins/caravan/`: at most 512 files, **one binary only** (`.claude-plugin/icon.png`, which the
  directory validator requires). README images live in `docs/images/` (spec §8).
- $0 budget: no `claude plugin eval`, no paid calls, no paid data. Eval cases are parse-checked only.
- CLI groups live in `scripts/caravan/cmd_<group>.py` with `register(sub, common)`, called from `cli._parser()`;
  `_emit`, `_Blocked` and `_dicts` come from `cliutil.py`.
- A test that patches engine code calls `cli.main([...])` in-process; `tests/helpers.run_cli` starts a
  subprocess, where a patch has no effect.
- Never hard-code the owner's paths. Tests use `tempfile`. Update `progress.md` after every task.
- No push, no publish. Commits carry the placeholder author email; the pre-commit hook needs `CARAVAN_DENYLIST`.
- Branch `build/plan-3` in the worktree `%USERPROFILE%\kervan\.worktrees\plan-3`; the main checkout stays on
  `main`. Never touch the owner's other repositories.
- Done = tests pass, `claude plugin validate --strict` passes with no errors (`ICON_MISSING` is gone from
  Task 13 on), the clean scan finds nothing, `tools/check_release.py` passes, and a reviewer that built nothing
  says PASS (spec §9.8).

## Review Focus

1. **A Comtrade call that returns less, or more, than asked.** Cases:
   - exactly 500 rows on the keyless endpoint;
   - a year with no World row, and a year with World = 0;
   - a partner row with no net weight;
   - the same partner twice (breakdown or aggregate rows);
   - a JSON error envelope sent with status 200.

   Expected: `W_COMTRADE_CAP` naming the year; the partner sum with `W_WORLD_MISSING`; CAGR from the first and
   last years above zero; unit price `null` with a gap line; breakdown and aggregate rows dropped with
   `W_COMTRADE_DUPLICATE`; `E_COMTRADE_INVALID` with the manual-download path, from the CLI too. Never a
   crash, and never a 0 used as a value. Owners: Tasks 4–6.
2. **Names as people type them.** Cases: Cyrillic vs Latin ("ООО «Ромашка Текстиль»" vs "Romashka Tekstil
   MChJ", invented), Turkish letters, legal-form words, dots inside a legal form ("A.Ş."), a one-word name,
   and extra spaces and quotes. Expected: the transliterated and folded forms match; legal forms are ignored; a
   one-word name matches only exactly or at a ratio of 0.90 or more; every hit is "possible match". Owner:
   Task 8.
3. **A list too old, too big, unsafe, or of the wrong kind.** Cases:
   - an index older than 24 h;
   - a file over the cap;
   - an HTML login page saved as the list;
   - an XML file with a DOCTYPE or `<!ENTITY`;
   - an OFAC ZIP that unpacks beyond its cap;
   - the EU list without a token;
   - the UK CSV given as the UK XML.

   Expected: `W_LIST_STALE` (that list is "not checked"), `E_FETCH_FAILED`, `E_LIST_INVALID`, and "EU list:
   not checked (no token)". Never "no match" for a list that was not read. Owners: Tasks 3, 7 and 8.
4. **A key or token leaking.** Cases: the Comtrade key (a header) and the EU token (a URL parameter) during a
   fetch that succeeds, one that fails, and one that redirects. Expected: neither appears in `.meta.json`, a
   saved URL, the JSON printed, an error message or a report. Caravan never writes a key to disk. Owners:
   Tasks 3 and 7.
5. **Feasibility built on incomplete parts.** Cases: a landed result with `complete: false` (or a quote that
   raises `QuoteError`), no buyer price, a market screen with a missing score factor, a buyer report with a
   list "not checked", and a CHPL code. Expected: those gates show `unknown` (never `pass`), the verdict is
   `conditional` at best, every missing part is listed, and the CHPL gate says "specialist check". Owner:
   Task 11.

---

## File structure

```
plugins/caravan/
  .claude-plugin/icon.png             512×512 PNG (the only binary in the plugin)
  packs/tr/rules/asset-freeze.md      MASAK lists: where to look, how the manual check is recorded
  scripts/caravan/
    fetch.py           + per-source size cap, header (key) support, redirect allow-list, total deadline
    translit.py        Cyrillic → Latin, two tables (Russian, Uzbek/Kazakh)
    comtrade.py        Comtrade JSON → rows; M49 mapping
    market.py          size, growth, shares, HHI, unit prices, forecast, mirror, score
    wits.py            WITS SDMX JSON → extra_rates rows
    lists.py           UN, OFAC, EU and UK list parsers (streaming) → name index
    names.py           name normalising and matching
    gleif.py           GLEIF JSON → LEI records
    report.py          report model, checks, Markdown and HTML rendering
    buyer.py           buyer-check record: findings, list results, LEI, red flags, questions
    feasibility.py     scenarios, price worked back, gates, verdict, pilot
    lock.py            a simple file lock for counters.json
    cmd_market.py cmd_tariff.py cmd_lists.py cmd_buyer.py cmd_report.py cmd_feasibility.py
    data/sources.json        + comtrade, wits, gleif, un, ofac, eu, uk entries
    data/m49.json            ISO alpha-2 → Comtrade numeric code
    data/market_score.json   weights, point rules, cut-offs (spec §6.2)
    data/legal_forms.json    legal-form words ignored when matching names
    data/report_texts.json   en/tr headings and fixed sentences for reports
    data/scenarios.json      default feasibility scenarios
  skills/market-research/ skills/buyer-check/ skills/feasibility/   SKILL.md + references/
  evals/<new cases>/
  README.md            + eight skills, sources table, install line
README.md README.tr.md CHANGELOG.md SECURITY.md CONTRIBUTING.md(+)
.github/ISSUE_TEMPLATE/bug-report.md .github/workflows/tests.yml
docs/images/  caravan-banner.svg caravan-mark.svg social-preview.png sample-proforma.png author-mark.svg
docs/samples/ demo proforma, commercial invoice, packing list, quotation (HTML)
docs/publishing.md     the owner's publish checklist
tools/brand/build_mark.py  tools/check_release.py
tests/fixtures/comtrade/ wits/ lists/ gleif/   synthetic, real layouts
tests/test_<module>.py for each new module; tests/test_golden_market.py tests/test_golden_feasibility.py
```

**Run all tests:** `python -m unittest discover -s tests -t . -v` (from the repo root).

---

### Task 1: Owner decisions and the live format check

**Files:** Modify `docs/research/2026-12-plan-3-sources.md` (append `## Live format check` and
`## Owner decisions`).

**Interfaces:**
- Produces: for each source, the confirmed field or element names and the hosts that a download redirects to
  (Task 3 needs them for `redirect_hosts`). Where there was no download, it records "documented names, not
  checked live". Tasks 4, 6, 7 and 9 read this section before they write a parser.

- [ ] **Step 1: Ask the owner the four decisions** under "Owner decisions this plan needs", in one message.
  The download question names each file, its source and its size. Record the answers word for word, with the
  date.
- [ ] **Step 2: If item 1 is yes,** download each file once into a scratch folder outside the repo. Read its
  structure with a short script that prints tag and field names and counts only, never names or values.
  Record the redirect target hosts. Delete the files. If item 1 is no, write "not checked live" per source.
- [ ] **Step 3: Commit** `docs/research/2026-12-plan-3-sources.md`, message `Research: owner decisions and
  live format check for Plan 3`.

---

### Task 2: Plan 1 minors and Plan 2 leftovers

**Files:** Create `scripts/caravan/lock.py`. Modify `numbering.py`, `numread.py`, `xlsx.py`, `checks.py`,
`cmd_cost.py`, `cli.py` (`doc build` rate-file error), and `packs.py` (author checks). Tests go in
`tests/test_lock.py`, `test_numread.py`, `test_xlsx.py`, `test_checks.py`, `test_pricing.py`,
`test_cli.py` and `test_packs_valid.py`.

**Interfaces:**
- Produces `lock.FileLock(path: Path, timeout: float = 10.0, stale_after: float = 120.0)`, a context manager.
  It takes the lock by exclusive-creating `<path>.lock` and writing the pid and time to it. It retries every
  0.1 s until `timeout`, then raises `lock.LockTimeout`. A lock file older than `stale_after` is removed with a
  warning in the log. `numbering.Counter` wraps every load-modify-save in `FileLock(counters.json)`. The CLI
  maps `LockTimeout` to `E_DATA_BUSY` ("another Caravan command is writing counters.json").

- [ ] **Step 1: Write the failing tests.**
  - `test_lock_serialises_two_threads`: two threads each run `Counter.finalize` for different doc_ids 20
    times. Expected: 40 distinct numbers and no lost update.
  - `test_lock_timeout`: a held lock with `timeout=0.2` gives `LockTimeout`.
  - `test_stale_lock_removed`: the lock file's mtime is set 300 s back; the lock is taken.
  - `test_space_inside_number_is_ambiguous`: `read_number_column(["1 2", "3"])` raises the ambiguity
    error, not 12.
  - `test_excel_date_cell_read_as_iso`: a cell with a date number format (built-in id 14, and a custom
    `dd.mm.yyyy`) reads as `"2026-03-15"` for serial 46096.
  - `test_strict_ooxml_refused`: a workbook whose main namespace is `http://purl.oclc.org/ooxml/...` gives
    `E_XLSX_STRICT` ("save it as an ordinary Excel workbook").
  - `test_language_not_in_destination_pack_warns`: a proforma in `tr` to a UZ buyer (UZ pack `languages`
    is `["ru","en"]`) gives `W_LANG_UNUSUAL`, and the document is still built.
  - `test_cost_quote_refuses_to_overwrite`: running `cost quote` twice to the same doc_id gives
    `E_QUOTE_EXISTS` the second time, unless `--force` is given. The quotation JSON is written before the
    workings xlsx.
  - `test_doc_build_bad_rate_table_code`: `doc build` with a broken `rates_file` gives
    `E_RATE_FILE_INVALID`, the same as `cost landed`.
  - `test_pack_author_checks`: each of these gives `E_PACK_INVALID` naming the cell:
    - an unhashable `unit` value;
    - a band with `min` greater than `max`;
    - a non-integer cell where an integer is required;
    - a blank line in `codes.csv`.
- [ ] **Step 2: Run them; they fail.**
- [ ] **Step 3: Implement.**
  - `numread`: a space inside the digits is ambiguous (the ambiguity error).
  - `xlsx.read_sheet`: date formats are the built-in ids 14–22 and 45–47, plus custom codes that contain
    `d`, `m` and `y` and no `0`/`#`. Serial dates use the 1900 system (base 1899-12-30).
  - Strict OOXML is detected by namespace.
  - `W_LANG_UNUSUAL` is in `checks.check` when the destination pack is found.
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Plan 1 minors and Plan 2 leftovers: counter lock, numbers, Excel dates, strict files,
  quote overwrite, pack checks`.

---

### Task 3: fetch.py for large lists, keys and signed redirects

**Files:** Create `scripts/caravan/xmlsafe.py`. Modify `scripts/caravan/fetch.py`, `fx.py` (use `xmlsafe`) and
`data/sources.json`. Tests go in `tests/test_fetch.py` and `tests/test_xmlsafe.py`.

**Interfaces:**
- Produces:
  ```
  download(url, dest, timeout=20, opener=None, max_bytes=MAX_BYTES, headers=None,
           redirect_hosts=(), deadline=120) -> Path
  build_url(source: str, **params) -> str
  ```
  - `download` streams to a temp file in 64 KB chunks. It stops at `max_bytes` with `FetchError`.
    `deadline` is the total seconds for the whole download.
  - Redirects are **not followed automatically**. A redirect is followed by hand, up to 3 hops, only to https
    on the asked host or on a host in `redirect_hosts`, and is checked *before* it is followed.
  - Header values never go into the `.meta.json`, the logs or an error message. Each source may list
    `secret_params` in `sources.json` (the EU `token`); `download` takes `secret_params=()` and writes the URL
    with those values replaced by `***` in the meta and in every error message.
  - `xmlsafe.check_head(data: bytes)` raises `ValueError` when the first 64 KB holds `<!DOCTYPE` or `<!ENTITY`,
    in any letter case, in UTF-8 or UTF-16 (BOM or not). `fx.py` and `lists.py` use it; this replaces the
    `fx.py` guard (the Plan 2 leftover).
  - `build_url` fills the source's `url` template from `data/sources.json`, URL-encoding each parameter. An
    unknown source or a missing parameter is a `ValueError`.
- Entries added to `sources.json`. Each has `url` (a template), `max_bytes`, `redirect_hosts`, `credit`, and
  `format` (`json`, `xml`, `zip` or `csv`):
  - `comtrade_preview` (5 MB);
  - `comtrade_keyed` (50 MB; header `Ocp-Apim-Subscription-Key`);
  - `wits` (20 MB);
  - `gleif` (5 MB);
  - `un` (100 MB);
  - `ofac_sdn` and `ofac_cons` (the ZIP files, 100 MB);
  - `eu` (100 MB, `{token}` parameter);
  - `uk` (the FCDO XML, 100 MB).
  
  Hosts come from Task 1. Where it found none, `redirect_hosts` is `[]`, and a redirect fails safe with the
  manual-download path.
- The Plan 2 leftovers fixed here:
  - the `<!ENTITY` guard (now `xmlsafe`) is case-insensitive and also checks a UTF-16 body;
  - the redirect is checked before it is followed;
  - there is a total deadline.

- [ ] **Step 1: Write the failing tests**, using a fake opener:
  - `test_streams_over_cap_fails`: a 6 MB body with `max_bytes=5 MB` gives `FetchError` and no file is left.
  - `test_redirect_to_listed_host_followed`;
  - `test_redirect_to_other_host_refused_before_request`: the fake records that no second request was made.
  - `test_header_not_in_meta`: the meta JSON holds no header value.
  - `test_secret_param_redacted`: an EU-style `token=` value is absent from the meta and from the message of a
    failed fetch and of a refused redirect.
  - `test_xmlsafe_doctype_and_utf16`: DOCTYPE, lower-case `<!entity` and a UTF-16 body are refused.
  - `test_build_url_encodes`: a name with spaces and `&` is encoded.
  - `test_build_url_unknown_source`;
  - `test_entity_guard_utf16`;
  - `test_deadline`: a fake that sleeps past the deadline gives `FetchError`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `fetch: streaming with per-source caps, keys in headers, checked redirects, deadline`.

---

### Task 4: Comtrade rows and market figures

**Files:** Create `scripts/caravan/comtrade.py`, `market.py`, `data/m49.json`, and
`tests/fixtures/comtrade/` (`uz-6302-2020.json` … `uz-6302-2025.json`, `tr-6302-2025-exports.json`,
`error-envelope.json`, `README.md` saying the numbers are synthetic). Tests go in `tests/test_comtrade.py` and
`tests/test_market.py`.

**Interfaces:**
- Produces:
  ```
  comtrade.parse(data: bytes, retrieved_at: str, cap: Optional[int] = 500) -> comtrade.Fetch
  comtrade.Fetch(rows: List[Row], count: int, capped: bool, retrieved_at: str)
  comtrade.Row(reporter: str, partner: str, year: int, flow: str, cmd: str,
               value: Optional[Decimal], net_kg: Optional[Decimal])
  comtrade.m49(iso2: str) -> str
  market.figures(fetches: List[comtrade.Fetch], reporter: str, origin: str, hs: str) -> dict
  ```
  - Field lookup is case-insensitive: `primaryValue` (else `cifvalue`, else `fobvalue`) and `netWgt`. A
    missing value or one that is not a number is `None`.
  - `capped` is true when `cap` is set and `count == cap` (500 keyless, 100,000 keyed).
  - Only total rows are kept: a row whose `partner2Code`, `motCode` or `customsCode` is present and not the
    total (`0`, `0`, `C00`) is dropped, and so is a partner code marked as an aggregate in `data/m49.json`
    (World `0` is kept apart). A second row for the same partner, year and flow is dropped with
    `W_COMTRADE_DUPLICATE`. Task 6 asks for `partner2Code=0`, `motCode=0` and `customsCode=C00`.
  - `m49` covers ISO alpha-2 for every UN member, with Comtrade's own codes where they differ from ISO numeric
    (US 842, FR 251, IN 699, CH 757, NO 579). These are checked against Comtrade's reference list when Task 1
    downloaded it. An unknown code is `KeyError`; the CLI turns it into `E_COUNTRY`, and `--reporter-code`
    or `--partner-code` takes a numeric code directly.
  - The `figures` keys:
    - `years`, `size_usd`, `size_basis` (`world` or `partner_sum`);
    - `cagr` (exact `Decimal`, used by the score), `cagr_percent` (two decimals, shown), `cagr_years`;
    - `series` (year → value used for growth and the forecast: World, else that year's partner sum, with
      `W_WORLD_MISSING` naming each such year);
    - `shares` (partner → percent, two decimals);
    - `hhi` (integer), `hhi_band` (`low` below 1,500 / `moderate` 1,500–2,500 / `high` above 2,500);
    - `unit_prices` (partner → USD per kg, four decimals);
    - `market_unit_price`, `origin_position_percent`;
    - `gaps` (list of strings), `warnings` (Issue dicts).
- Rules (spec §6.2):
  - Size is the latest year's World row (partner `"0"`), else the partner sum, with `W_WORLD_MISSING`.
  - CAGR runs from the first to the last year whose value is above zero:
    `exp(ln(last/first)/(y_last−y_first)) − 1`, in Decimal.
  - Shares and HHI are taken over partner rows in the latest year; the denominator is the partner sum (not
    World). An origin with no row is not 0: its share and position are `None`, with the gap "no Comtrade row
    for <origin> in <year>", and the score uses the neutral 50. HHI is the sum of the squared percent
    shares, rounded half-up to an integer.
  - A unit price is value ÷ net_kg; it is `None` when net_kg is missing or 0, with a gap line.
  - The market average is total value ÷ total net_kg, over partners that have both.
  - The origin's position is its unit price ÷ the market average − 1.

**Golden figures** (synthetic fixture, worked by hand before code; reporter UZ, origin TR, HS 6302):
- World imports in USD:

  | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
  |---|---|---|---|---|---|
  | 40,000,000 | 44,000,000 | 50,000,000 | 48,000,000 | 56,000,000 | 60,000,000 |

- Partners in 2025:

  | Partner (code) | Value (USD) | Net weight (kg) |
  |---|---|---|
  | TR (792) | 21,000,000 | 3,500,000 |
  | CN (156) | 27,000,000 | 6,000,000 |
  | IN (699) | 9,000,000 | 1,800,000 |
  | PK (586) | 3,000,000 | 750,000 |

- [ ] **Step 1: Write the failing tests.**
  - `test_golden_figures`:
    - `size_usd == Decimal("60000000")` and `size_basis == "world"`;
    - `cagr_percent == Decimal("8.45")`, with `cagr_years == [2020, 2025]`;
    - shares TR `35.00`, CN `45.00`, IN `15.00`, PK `5.00`;
    - `hhi == 3500` and `hhi_band == "high"`;
    - unit prices TR `6.0000` and `market_unit_price == Decimal("4.9793")`;
    - `origin_position_percent == Decimal("20.50")`.
  - `test_world_missing_uses_partner_sum`: the 2025 World row is removed. Expected: `size_usd == 60000000`,
    `size_basis == "partner_sum"` and `W_WORLD_MISSING`.
  - `test_zero_first_year_skipped`: 2020 World is 0. Expected: `cagr_years == [2021, 2025]`.
  - `test_missing_net_weight`: PK has no `netWgt`. Expected: PK unit price `None`, a gap line naming PK, and a
    market average over TR, CN and IN only.
  - `test_cap_flag`: a fixture with `count` 500 gives `capped`; the same with `cap=100000` does not.
  - `test_breakdown_and_duplicate_rows_dropped`: a fixture adds a `motCode` 2100 row and a repeated TR row.
    Expected: the golden shares unchanged and `W_COMTRADE_DUPLICATE`.
  - `test_origin_without_row`: TR removed. Expected: share and position `None`, a gap line, never 0.
  - `test_error_envelope`: an `{"error": ...}` body gives `comtrade.ComtradeInvalid`.
  - `test_m49_exceptions`: US→`"842"`, UZ→`"860"`, TR→`"792"`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Market figures from Comtrade rows: size, growth, shares, HHI, unit prices`.

---

### Task 5: Forecast, mirror check and the market score

**Files:** Modify `scripts/caravan/market.py`. Create `data/market_score.json`. Tests go in
`tests/test_market.py`.

**Interfaces:**
- Produces:
  ```
  market.forecast(series: Dict[int, Decimal], ahead: int = 3) -> Optional[dict]
  market.mirror(importer_value: Optional[Decimal], exporter_value: Optional[Decimal]) -> dict
  market.score(fig: dict, user_price_usd_per_kg: Optional[Decimal] = None) -> dict
  ```
  - `forecast` uses least squares on ln(value) against year, over the years with a value above zero. It is
    `None` with fewer than 3 such years. It returns `{"years": {2026: int, ...}, "implied_growth_percent",
    "r2"}`. Values are rounded half-up to whole USD, the growth to two decimals and `r2` to three.
  - `mirror` gives `{"gap_percent", "flag"}`. The gap is importer ÷ exporter − 1, and the flag is set when the
    absolute gap is above 10 %. If either side is `None`, the gap is `None` and the result has a gap line.
  - `score` returns these keys:
    - `factors`: per factor, `points` (one decimal, half-up), `weight`, `input` and `missing` (bool);
    - `score`: the weighted sum of the **unrounded** points, rounded half-up to an integer;
    - `verdict`: `strong` (≥ 70), `conditional` (50–69) or `weak` (< 50);
    - `user_price_note` when a user price is given. It does not change the score.
  - `market_score.json` holds the weights, the point rules as named parameters, the neutral value 50 and the
    cut-offs, exactly as spec §6.2. The engine reads only this file, so the score is never hidden.

**Golden figures** (Task 4's fixture):
- Forecast:
  - 2026: 64,521,416; 2027: 69,715,695; 2028: 75,328,139;
  - implied growth `8.05`;
  - `r2` `0.934`.
- Mirror check:
  - importer 21,000,000 against the TR-reported exports of 19,500,000 gives a gap of `7.69` and no flag;
  - against 18,000,000 it gives `16.67` and a flag.
- Factor points:
  - size `86.4`;
  - growth `71.1`;
  - origin position `65.0`;
  - fragmentation `65.0`;
  - price fit `29.5`.
- Score **69**, which is `conditional` (the unrounded sum is 68.6413…, from the exact `cagr`).

- [ ] **Step 1: Write the failing tests.**
  - `test_golden_forecast`, `test_golden_mirror` and `test_golden_score`, with the values above.
  - `test_forecast_needs_three_years`: two years give `None`.
  - `test_missing_factor_neutral`: no unit prices give price fit `50.0` with `missing: true`, plus a gap line.
  - `test_cutoffs`: scores 70, 69, 50 and 49 give `strong`, `conditional`, `conditional` and `weak`.
  - `test_clamp`: CAGR −30 % gives growth points `0.0`.
  - `test_user_price_does_not_change_score`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Market forecast, mirror check and the 0-100 score from one data file`.

---

### Task 6: `market` and `tariff` commands

**Files:** Create `scripts/caravan/cmd_market.py`, `wits.py`, `cmd_tariff.py`, and `tests/fixtures/wits/`
(`tr-uz-630221.json`, synthetic values). Modify `cli.py`. Tests go in `tests/test_cmd_market.py` and
`tests/test_wits.py`.

**Interfaces:**
- Consumes Task 3's `fetch.download` and `build_url`, and Tasks 4–5's `comtrade` and `market`.
- Produces these commands:
  - `market fetch <reporter> <hs> [--years 2020-2025] [--origin TR] [--key-file PATH]`:
    - `--years` defaults to the last six complete calendar years before today (spec §6.2);
    - one call per year and flow, as the keyless limit forces;
    - imports by all partners and World, and with `--origin`, the origin's exports to the reporter;
    - files saved under `<data>/fetches/comtrade/<reporter>-<hs>-<flow>-<year>.json` with their meta;
    - the key is read from `--key-file` or from the env `COMTRADE_API_KEY`, and sent only as a header. With a
      key, the keyed endpoint is used.
    - a failure gives `E_FETCH_FAILED` and the manual-download path (`market import <file>`).
  - `market import <file> --reporter --hs --flow --year`: the same checks as a fetch.
  - `market screen <reporter> <hs> --origin TR [--price-usd-per-kg X] [--out PATH]`:
    - reads the saved fetches;
    - writes `<data>/reports/market-<reporter>-<hs>-<date>.json`, holding `figures`, `forecast`, `mirror`,
      `score`, `sources` (each fetch's URL without key, `retrieved_at` and the credit) and `gaps`;
    - prints the same.
  - `tariff wits <reporter> <hs6> [--partner TR] [--year Y]`:
    - prints and saves `extra_rates` rows in the landed input's format (Plan 2 `packs.RATES_HEADER`):
      - `tax` duty; `TARIFFTYPE` MFN becomes regime `standard` (what landed cost uses by default); PREF becomes
        regime `wits-pref` with `proof_of_origin` "[TO CONFIRM] which agreement and proof";
      - `code` the HS-6, `valid_from` `<year>-01-01`, `valid_to` empty;
      - `ad_valorem_percent` from `SimpleAverage`, `min_per_kg` empty;
      - `source` "WITS (UNCTAD TRAINS), HS-6 simple average of <n> national lines, <year>";
      - `checked_on` the retrieval date;
      - `note` "HS-6 average; the national line may differ — confirm with a customs broker";
    - it also gives `W_TARIFF_AVERAGE`, and `W_RATE_STALE` when the data year is more than 12 months old.
- WITS uses ISO numeric country codes, which differ from Comtrade's for a few countries (US 840 vs 842, FR 250
  vs 251, IN 356 vs 699): `data/m49.json` holds both, as `{"comtrade": "842", "iso_numeric": "840"}`.
- `--year` defaults to `All`; the latest year with data is used and shown (the research found coverage
  ending around 2021).
- Comtrade calls are paced at one per second (`time.sleep`, patched in tests).
- `wits.parse(data: bytes, retrieved_at: str) -> List[dict]` reads `TARIFFTYPE`, `OBS_Value` (or
  `SimpleAverage`), `TOTALNOOFLINES`, `NOMENCODE` and the year (names from Task 1).

- [ ] **Step 1: Write the failing tests.** All tests patch `fetch.download` in-process.
  - `test_fetch_writes_one_file_per_year`: 6 calls, 6 files, and no key in any saved URL or meta.
  - `test_key_sent_as_header_only`;
  - `test_fetch_failure_manual_path`;
  - `test_import_error_envelope_manual_path`: `market import` of the error envelope exits 2 with
    `E_COMTRADE_INVALID` and the manual path.
  - `test_query_asks_totals_only`: every built URL has `partner2Code=0`, `motCode=0` and `customsCode=C00`.
  - `test_screen_golden`: the six fixture files plus the exports file give score 69, `conditional`, and the
    mirror gap 7.69 (the fixture is the TR exports of 19,500,000).
  - `test_screen_capped_year_warns`: `W_COMTRADE_CAP` with the year.
  - `test_wits_rows_shape`: the rows pass `landed._given_row` unchanged.
  - `test_landed_with_wits_rows`: a landed input for a destination with no pack plus the WITS rows gives a
    duty with the WITS source, and `complete` is true when every other part is given.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `market fetch/import/screen and tariff wits commands`.

---

### Task 7: Sanctions lists: parsers and local index

**Files:** Create `scripts/caravan/translit.py`, `lists.py`, `cmd_lists.py`, and `tests/fixtures/lists/`
(`un.xml`, `ofac_sdn.zip` built by the test helper from `ofac_sdn.xml`, `eu.xml`, `uk.xml`, `uk.csv`,
`login.html`), each with 3–5 **invented** names, one in Cyrillic. **No fixture holds a demo-company name** (the
demo buyer must have no hit in Task 15). Modify `cli.py`. Tests go in `tests/test_translit.py` and
`tests/test_lists.py`.

**Interfaces:**
- Produces:
  ```
  translit.variants(text: str) -> List[str]
  lists.parse(kind: str, path: Path) -> Iterator[lists.Entry]
  lists.Entry(list: str, ref: str, kind: str, names: List[str], countries: List[str],
              listed_on: Optional[str], programme: Optional[str])
  lists.build_index(kind: str, raw: Path, data_dir: Path) -> Path
  lists.load_index(kind: str, data_dir: Path, now: datetime) -> lists.Index
  ```
  - `translit.variants` returns the text with Cyrillic letters written in Latin under a Russian table (х→kh,
    ж→zh, ц→ts, й→y, ё→yo) and an Uzbek/Kazakh table (х→x, ж→j, ц→s, ғ→g, қ→q, ў→o, ң→ng, ү→u, ұ→u, ө→o, һ→h,
    ә→a, і→i). There is one variant when the text has no Cyrillic.
  - `lists.parse`:
    - kinds `un`, `ofac` (the ZIP, read with `zipfile`), `eu` and `uk`;
    - streams with `ElementTree.iterparse` and clears each element after use;
    - takes all names and aliases, including original-script names;
    - element names come from Task 1, else research `SANCTIONS_*`;
    - a root element that is not the expected one is `lists.ListInvalid`;
    - `xmlsafe.check_head` runs first; the OFAC ZIP must hold one expected member, and reading stops with
      `ListInvalid` past 300 MB unpacked.
  - `build_index` writes the index as it streams (entries are not all held in memory) to
    `<data>/lists/<kind>.index.json`, holding `entries` (ref, kind, names, countries,
    listed_on, programme), `source_date`, `retrieved_at` and `credit`. Only the index is kept; the raw file is
    deleted after indexing, so no list copy lingers.
  - `load_index` gives `lists.Stale` for an index older than 24 h.
  - The CLI commands:
    - `lists fetch [un|ofac|eu|uk|all] [--eu-token-file PATH]`. Without an EU token: "EU list: not checked (no
      token)", with the FSF link.
    - `lists import <kind> <file>`;
    - `lists status`: each list's date and age.

- [ ] **Step 1: Write the failing tests.**
  - `test_variants_cyrillic`: "Хаёлий" gives "khayoliy" and "xayoliy" (lower-case shown after
    `textfold.fold`).
  - `test_parse_each_kind`: each fixture gives its invented entries with aliases and the original script.
  - `test_wrong_kind_refused`: the UK fixture parsed as `un` gives `ListInvalid`.
  - `test_login_page_refused`;
  - `test_index_written_raw_deleted`;
  - `test_index_stale_after_24h`;
  - `test_eu_without_token`: the status says not checked, and no request is made.
  - `test_large_file_streams`: a generated 50,000-entry UN-layout file is indexed; `lists.parse` returns an
    iterator, and the `tracemalloc` peak stays below 100 MB.
  - `test_uk_csv_as_xml_refused`, `test_doctype_refused`, `test_zip_bomb_refused` (a member that unpacks past a
    lowered cap).
  - `test_fetch_over_cap`: `lists fetch uk` with a patched download that raises the cap error gives
    `E_FETCH_FAILED`, the manual path, and no index.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Sanctions lists: streaming parsers, Cyrillic variants, local 24-hour index`.

---

### Task 8: Name matching and `buyer screen`

**Files:** Create `scripts/caravan/names.py`, `data/legal_forms.json`, `cmd_buyer.py` (`screen` part). Modify
`cli.py`. Tests go in `tests/test_names.py` and `tests/test_cmd_buyer.py`.

**Interfaces:**
- Produces:
  ```
  names.key(name: str) -> List[str]
  names.match(query: str, candidate: str) -> Optional[Decimal]
  ```
  - `names.key` gives, for each `translit.variants` form: `textfold.fold`; dots and apostrophes deleted
    ("A.Ş." → "as"); other punctuation and quotes turned into spaces; the legal-form words from
    `legal_forms.json` dropped; spaces collapsed.
  - `names.match` returns the ratio (two decimals) when it is a possible match, else `None`. Compare every
    query key with every candidate key. It is a possible match when:
    - (a) the keys are equal (ratio 1.00); or
    - (b) the query has 2 or more tokens and all of them are among the candidate's tokens (ratio 1.00); or
    - (c) `difflib.SequenceMatcher(None, q, c).ratio() >= 0.90`.

    A one-token query matches only by (a) or (c).
  - `legal_forms.json` holds, folded: as, anonim, sirketi, ltd, limited, sti, san, tic, ve, llc, ooo, mchj, xk,
    ao, zao, pao, oao, jsc, gmbh, sa, inc, corp, co, company.
  - `buyer screen "<name>" --country UZ [--aliases "a;b"] [--hs 630221,...]` searches every loaded index
    locally and gives:
    - `lists`: per list, the status (`checked <date>`, `not checked: <reason>`) and `hits` (ref, matched name,
      ratio, programme, `"possible match, check this"`);
    - `namesake_warning`: true when 2 or more entries in one list match;
    - `chpl`: a CHPL warning per HS code (`hscode.chpl_match`);
    - the credits.

    The name never appears in a URL or a fetch. The result is saved to `<data>/buyers/<folder>/screen.json`.
    `<folder>` is the first `names.key` with every character other than `a-z0-9` turned into `-`, cut to 60
    characters, and `-x` added when it is a Windows reserved name (CON, PRN, AUX, NUL, COM1–9, LPT1–9).

- [ ] **Step 1: Write the failing tests.**
  The tests match against candidate strings written in the test itself, never against the list fixtures.
  - `test_cyrillic_latin_match`: "Romashka Tekstil MChJ" against "ООО «Ромашка Текстиль»" gives `1.00`
    (invented names).
  - `test_spaces_and_quotes`: "  Romashka   \"Tekstil\" " against "Romashka Tekstil" gives `1.00`.
  - `test_folder_name_safe`: "CON" gives `con-x`; a 200-character name gives 60 characters.
  - `test_turkish_letters`: "Kurmaca Ev Tekstili A.Ş." against "KURMACA EV TEKSTİLİ ANONİM ŞİRKETİ" gives
    `1.00`.
  - `test_one_word_needs_close_ratio`: "Tekstil" against "Romashka Tekstil" gives `None`.
  - `test_typo_ratio`: "Romashka Tekstil" against "Romashka Tekstl" gives a ratio ≥ 0.90.
  - `test_no_match`;
  - `test_screen_stale_list_not_checked`: a stale UN index makes UN `not checked: index older than 24 h`,
    never "no match".
  - `test_screen_never_fetches`: `fetch.download` is patched to fail the test if it is called.
  - `test_screen_namesake`;
  - `test_screen_chpl_warning`: HS 8471 (a CHPL code in `data/chpl.json`) gives the warning.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Name matching with legal forms and Cyrillic variants; buyer screen searches locally`.

---

### Task 9: GLEIF and MASAK

**Files:** Create `scripts/caravan/gleif.py`, `tests/fixtures/gleif/search.json` (invented records),
`packs/tr/rules/asset-freeze.md`. Modify `cmd_buyer.py` and `packs/tr/pack.json` (list the new rule file with
`source` and `checked_on`). Tests go in `tests/test_gleif.py`, `tests/test_cmd_buyer.py` and
`tests/test_pack_tr.py`.

**Interfaces:**
- Produces:
  - `gleif.parse(data: bytes, retrieved_at: str) -> List[dict]`. Each record has `lei`, `legal_name`,
    `other_names`, `country`, `entity_status`, `registration_status` and `last_update`, under
    `data[].attributes` (paths from Task 1, else research `GLEIF`).
  - `buyer lei "<name>" --country UZ`:
    - uses `filter[fulltext]` and `filter[entity.legalAddress.country]`, page size 10;
    - the records are ranked by `names.match` against the name; `namesake_warning` is true when 2 or more
      records match;
    - the result is saved to `<data>/buyers/<folded-name>/lei.json` with the credit "LEI data: GLEIF, CC0".
  - `buyer masak --checked-on YYYY-MM-DD --result none|possible --note TEXT` records the user's own check of
    the MASAK lists in `<data>/buyers/<folded-name>/masak.json`. Caravan never claims to have read them.
- `asset-freeze.md` says, in Caravan's own words:
  - the lists under Laws 6415 and 7262 are published in the Resmî Gazete, and MASAK announces UN decisions;
  - no machine-readable list was found (research `MASAK`), so the user checks by hand and Caravan records the
    date;
  - "not legal advice";
  - links only.

- [ ] **Step 1: Write the failing tests.**
  - `test_parse_records`;
  - `test_lei_query_has_only_name_and_country`: the built URL has exactly those two filters and the page size;
  - `test_lei_no_result_is_gap`: the empty data says "no LEI found (many small firms have none)", never a red
    flag on its own.
  - `test_masak_record_dated`;
  - `test_tr_pack_lists_asset_freeze_rule`: the pack validates and the rule file is dated.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `GLEIF LEI lookup by public name and country; MASAK manual check record`.

---

### Task 10: Report model, the buyer-check report and the market report

**Files:** Create `scripts/caravan/report.py`, `buyer.py`, `cmd_report.py`, and `data/report_texts.json` (en, tr).
Modify `cmd_buyer.py` and `cli.py`. Tests go in `tests/test_report.py` and `tests/test_buyer.py`.

**Interfaces:**
- Produces:
  ```
  report.check(rep: dict) -> List[Issue]
  report.render_markdown(rep: dict) -> str
  report.render_html(rep: dict) -> str
  buyer.assemble(data_dir: Path, folded_name: str, findings_file: Path) -> dict
  report.market_report(screen: dict, lang: str) -> dict
  ```
  - A report dict holds:
    - `kind`, `lang` (`en` or `tr`), `title`, `date` and `verdict`;
    - `sections`, which must be exactly, in order: `summary`, `findings`, `analysis`, `recommendations`,
      `limits`;
    - each section's `items`: `text` plus an optional `figures` list. Each figure has `label`, `value`,
      `unit`, and either `source` + `retrieved`, or `to_confirm: true`.
  - `report.check` gives:
    - `E_REPORT_SKELETON` when the sections are not that list;
    - `E_REPORT_UNSOURCED` when a figure has neither a source nor `to_confirm`;
    - `E_FINDING_TIER` when a buyer finding's tier is not VERIFIED, MEDIUM, LOW or DATA GAP;
    - `E_QUESTION_DECISION` when a meeting question has no `decision`.
  - Rendering:
    - `[TO CONFIRM]` (or `[TEYİT]`) is printed after an unsourced figure;
    - the HTML is A4 portrait and neutral (no brand), with every source listed at the end;
    - buyer and feasibility reports end with "Not legal or tax advice" (or "Hukuki veya vergi tavsiyesi
      değildir").
  - `buyer.assemble` merges `screen.json`, `lei.json` and `masak.json` with the skill's findings file into a
    report:
    - findings carry `tier`, `text`, `source` and `date`;
    - `red_flags` is a list;
    - `questions` each has a `decision`;
    - `red_lines` is a table with `condition` and `why it stops the deal`;
    - the list results come in word for word, with their dates;
    - the verdict is `proceed`, `proceed with checks` or `stop`. It is never `proceed` while a list hit is
      unresolved or a list is `not checked`;
    - the report JSON carries `list_status` (list → `checked <date>` / `not checked: <reason>`) as data, for
      Task 11's gate.
  - `report.market_report` turns `market screen` output into a report:
    - fixed sentences from `report_texts.json`;
    - the verdict and score first;
    - the factor points table with each weight and point rule, and the cut-offs (from `market_score.json`);
    - the forecast with its implied growth and R², marked "trend only";
    - the mirror gap and its flag;
    - "Source: UN Comtrade, retrieved <date>" on every figure;
    - the gaps under `limits`.
  - The commands:
    - `report market <screen.json> [--lang tr]`;
    - `buyer report "<name>" <findings.json> [--lang tr]`;
    - `report render <report.json>`.
    
    Each writes `.md` and `.html` beside the JSON, under `<data>/reports/`.

- [ ] **Step 1: Write the failing tests.**
  - `test_skeleton_enforced`;
  - `test_unsourced_figure_blocks`: no file is written;
  - `test_to_confirm_rendered`: `[TEYİT]` in a Turkish report;
  - `test_buyer_never_proceed_with_hit`: a UN hit gives `proceed with checks` at best.
  - `test_buyer_not_checked_list_blocks_proceed`;
  - `test_question_needs_decision`;
  - `test_finding_tier_checked`: a finding with tier `HIGH` gives `E_FINDING_TIER`.
  - `test_market_report_golden`: from Task 6's screen, the summary holds `69` and the `conditional` wording,
    and the HHI band is `high`.
  - `test_html_has_no_brand`: no "Caravan" in the rendered HTML.
  - `test_disclaimer_present`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Report model with sourced figures; buyer-check and market reports in Markdown and HTML`.

---

### Task 11: Feasibility

**Files:** Create `scripts/caravan/feasibility.py`, `cmd_feasibility.py`, `data/scenarios.json`. Modify
`cli.py`. Tests go in `tests/test_feasibility.py` and `tests/test_golden_feasibility.py`.

**Interfaces:**
- Consumes:
  - `landed.compute(data, today, data_dir, roots)`;
  - `pricing.quote(landed_result, rule, margin, separate_costs)`;
  - the market screen JSON (Task 6) and the buyer report JSON (Task 10).
- Produces:
  ```
  feasibility.build(landed_input: dict, rule: str, margin: Decimal, today: date,
                    market: Optional[dict], buyer: Optional[dict],
                    buyer_prices: Optional[Dict[int, int]],
                    pilot_input: Optional[dict], data_dir, roots) -> dict
  ```
  The result holds:
  - `scenarios`: for each scenario in `scenarios.json` (`base`; `freight +20 %`, which multiplies
    `costs.main_carriage` by 1.2, rounded half-up; `volume half`, which halves every line's `qty`, `net_kg`,
    `gross_kg` and `boxes`, each rounded half-up, and keeps the shared costs), `landed.compute` and
    `pricing.quote` on the changed input. `freight +20 %` rounds half-up to the minor unit. A `QuoteError` is
    caught: that scenario is `complete: false` with the error's items listed. Per
    scenario: the cost and price totals, the unit price per line, and `complete`.
  - `worked_back`, when there are buyer prices (line number → unit price in minor units, under `rule`):
    - the price total;
    - the margin at the buyer's price (two decimals);
    - the margin per line;
    - `max_cost_for_target` = the price total × (1 − margin ÷ 100), rounded half-up;
    - `cost_gap` = the cost − `max_cost_for_target`.
  - `gates`, each `pass`, `fail` or `unknown`, with its reason:
    - `market`: `fail` below 50; `pass` at 50 or more with no factor missing; `unknown` at 50 or more with a
      missing factor, or with no screen;
    - `cost_complete`: `pass` when the base is `complete`, else `unknown` (incomplete is not a failure of the
      deal; the missing parts are listed);
    - `margin`: the margin at the buyer's price is at least the target (`unknown` with no buyer price);
    - `buyer`: `fail` on `stop`; `pass` on `proceed`; `unknown` on `proceed with checks`, on any list
      `not checked` in `list_status`, or with no buyer report;
    - `re_export`: no CHPL code, else `unknown` with "specialist check".
  - `verdict`: `no-go` if any gate fails; `go` if all pass; else `conditional`.
  - `pilot`: when `pilot_input` is given, its landed cost and quote at the target margin; without it, `limits`
    says "no pilot proposal: give a pilot lot to get one" (spec §3).
  - The report: `report.check`-clean, with the verdict first. Its `limits` say "Not legal or tax advice" and
    list every `unknown` gate.
- The command: `feasibility build --landed <input.json> --rule CIP --margin 18 [--market screen.json]
  [--buyer buyer-report.json] [--buyer-prices prices.json] [--pilot pilot-input.json] [--lang tr]`. It writes
  `.json`, `.md` and `.html` to `<data>/reports/`.

**Golden figures** (the Plan 2 `zz` landed fixture `tests/fixtures/landed/zz-demo.json`, rule CIP, margin 18):
- Base: cost `2799000`, price `3413200`, unit prices `1525 / 1103 / 1168` (as `tests/test_pricing.py`).
- Buyer prices 1500, 1080 and 1150 (quantities 1200, 800 and 600):
  - price total `3354000`;
  - margin `16.55`;
  - margins per line `16.61`, `16.26` and `16.74`;
  - `max_cost_for_target` `2750280`;
  - `cost_gap` `48720`;
  - the `margin` gate is `fail`, so the verdict is `no-go`.
- Scenario totals: each equals `landed.compute` + `pricing.quote` run directly on the changed input (the
  engine is the oracle; this test checks the wiring). The `freight +20 %` cost is greater than the base.

- [ ] **Step 1: Write the failing tests.**
  - `test_golden_base_and_worked_back` (the values above);
  - `test_scenarios_match_direct_runs`;
  - `test_incomplete_landed_gate_unknown`: a `null` freight gives `cost_complete: unknown`, the missing item
    listed, and the verdict `conditional`.
  - `test_market_missing_factor_unknown`, `test_buyer_not_checked_unknown`, `test_quote_error_caught`.
  - `test_no_buyer_price_conditional`: everything passes except the `margin` gate, which is `unknown`;
    verdict `conditional`.
  - `test_chpl_gate_unknown`;
  - `test_report_has_disclaimer_and_verdict_first`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Feasibility: scenarios, price worked back, gates and verdict, pilot`.

---

### Task 12: Skills, evals and the plugin README

**Files:**
- Create `skills/market-research/SKILL.md` and its `references/` (`screen-method.md`, `without-python.md`).
- Create `skills/buyer-check/SKILL.md` and its `references/` (`findings-file.md`, `tiers-and-questions.md`,
  `without-python.md`).
- Create `skills/feasibility/SKILL.md` and its `references/` (`inputs.md`, `without-python.md`).
- Create six eval cases in `evals/`:
  - `market-tr-prompt` ("pazar araştırması yap");
  - `market-no-zero` (a missing year is never 0);
  - `buyer-possible-match` (a hit is "possible match, check this");
  - `buyer-name-stays-local` (the name is never sent to a list owner);
  - `feasibility-verdict-first`;
  - `feasibility-not-advice`.
- Modify `skills/setup/SKILL.md`: the optional Comtrade key and EU token. Caravan never writes a key; the env
  variable is preferred; a key file, if used, is kept outside `caravan-data/` (that folder may be shared).
- Modify `skills/landed-cost/SKILL.md`: with no pack for the destination, run `tariff wits` and add its rows to
  `extra_rates`, saying they are HS-6 averages.
- Modify `skills/hs-code/SKILL.md` (link `buyer-check` for CHPL codes) and
  `plugins/caravan/README.md`.

**Interfaces:**
- Consumes every command from Tasks 6–11, by name.
- Skill rules, each skill's `## Rules` list (same style as `skills/landed-cost/SKILL.md`):
  - the engine is the only source of numbers;
  - missing is never zero;
  - the source and date are on every figure;
  - never send anything;
  - examples use the fictional demo names only.
  
  `market-research`: run `market fetch`, then `market screen`, then `report market`. For the destination's
  tariff, it may run `tariff wits`. Show the score with each
  factor's points, and never a bare verdict.

  `buyer-check`:
  - run `lists fetch` once a day (if a fetch fails, guide the user to download the file in a browser and run
    `lists import`), then `buyer screen`, `buyer lei`, and (TR seller) `buyer masak`;
  - then web search with the public name and country only, writing findings with tiers;
  - then `buyer report`;
  - a hit is "possible match, check this";
  - never suggest spelling a name differently, or splitting a deal, to avoid a list.

  `feasibility`: gather the market screen, landed input, quote and buyer report, then run `feasibility build`.
  The verdict comes first. "Not legal or tax advice."
  
  Turkish triggers: "pazar araştırması yap", "alıcıyı kontrol et", "fizibilite yaz".
- The plugin README lists:
  - the eight skills;
  - what each runs, reads and sends (spec §8 rule);
  - the data-sources table (spec §6.4, updated: UK = FCDO list; EU needs the user's own token);
  - the install lines:
    `/plugin marketplace add <your-github-handle>/caravan` then `/plugin install caravan@caravan`. Confirm the
    current syntax with `claude plugin --help` or the Claude Code docs before writing it. This line is what
    removes the validator's marketplace advice.

- [ ] **Step 1: Write the skills and evals.** `python tools/check_evals.py` exits 0.
- [ ] **Step 2: Validate.** `claude plugin validate --strict --profile directory plugins/caravan` lists eight
  skills. The marketplace-install advice is gone, and only `ICON_MISSING` is left.
- [ ] **Step 3: Commit** `Skills market-research, buyer-check and feasibility; evals; plugin README`.

---

### Task 13: The mark, icon and social preview

**Files:** Create:
- `tools/brand/build_mark.py`, `tools/brand/render_png.py`;
- `docs/images/caravan-mark.svg`, `caravan-banner.svg`, `social-preview.png`, `blind-test.md`;
- `plugins/caravan/.claude-plugin/icon.png`.

Modify `plugins/caravan/.claude-plugin/plugin.json` (`icon`) if the validator wants the path set.

**Interfaces:**
- `build_mark.py` (stdlib) writes SVG with paths only (no `<text>`):
  - the gate: a pointed arch on a road line, from the draft in `docs/brand/caravan-brand-preview.html` (paths at
    lines 90–92), sand `#E3A36B` on teal `#0E4744`;
  - the banner: mark + wordmark + the subtitle "the export desk for Claude".

  The wordmark comes from the owner's decision 4:
  - with a font: outlines from the OFL font, credited in `docs/images/README.md`;
  - by default: letter paths drawn by the script on a simple serif grid.
- `render_png.py` runs headless Microsoft Edge (`msedge --headless --screenshot`; the path is found at run
  time, never hard-coded) with a fresh temporary `--user-data-dir`, so an open Edge window cannot take the job.
  It reads each PNG's width and height from its IHDR header and fails on a mismatch.
- The default geometric wordmark is a deviation from spec §7.1 (an OFL serif). `progress.md` lists it for the
  owner. It writes the 512×512 icon and the 1280×640 social preview, and the 16, 32 and
  64 px views for the check.

- [ ] **Step 1: Build** the SVGs and PNGs.
- [ ] **Step 2: Check** (spec §7.1):
  - the 16 px view is readable (a person can name the shape);
  - SVG has paths only: `grep -c "<text" docs/images/*.svg` is 0;
  - the contrast of the palette pairs is as listed in spec §7.1.
- [ ] **Step 3: Blind test.**
  - Three fresh subagents each get only the 512 px and 32 px PNGs, and the question "What is this? Does it
    remind you of a known brand?"
  - Record the answers in `blind-test.md`.
  - **Pass:** no brand is named by two of the three.
  - **Fail:** redraw once and retest. If it fails again, stop and ask the owner.
- [ ] **Step 4: Validate.** `claude plugin validate --strict --profile directory plugins/caravan` passes with
  no error. `ICON_MISSING` is gone.
- [ ] **Step 5: Commit** `Final mark, banner, icon and social preview, with the blind-test record`.

---

### Task 14: README, samples and repo extras

**Files:** Create:
- `README.md`, `README.tr.md`;
- `CHANGELOG.md` (0.1.0, unreleased), `SECURITY.md`;
- `.github/ISSUE_TEMPLATE/bug-report.md`, `.github/workflows/tests.yml`;
- `docs/samples/` (the demo proforma, commercial invoice, packing list and quotation as HTML, built by the
  engine from `plugins/caravan/examples/demo-company/`);
- `docs/images/sample-proforma.png`, `docs/images/author-mark.svg`;
- `docs/publishing.md`, `tools/check_release.py`, `tests/test_check_release.py`.

Modify `CONTRIBUTING.md` (corrections, tests, clean data; the pack part stays).

**Interfaces:**
- `README.md` follows spec §7.2 exactly:
  - the first line links `README.tr.md`;
  - the banner, then the one line "From market research to the proforma, with numbers that add up.", then the
    three short lines, then the sample proforma image linking to `docs/samples/`;
  - then the eight skills table, install (Cowork and Claude Code), "Your data stays on your computer", the
    data sources (spec §6.4 as updated by Task 12) with credits and licences, the packs, "What Caravan does not
    do", and quality:
    - the test count comes from `python -m unittest discover` at writing time;
    - "Tested on Windows 11, Python 3.13";
    - no claim of Linux, macOS or 3.9 until CI has run;
  - licence; the author line at the very bottom;
  - "Not affiliated with Anthropic".

  `README.tr.md` is its Turkish twin and links back. Badges: licence and version only. No tests badge until a
  public CI has run (spec §7.2).
- `author-mark.svg` is a copy of the owner's `mbm-horizontal-en-navy.svg` from his logo kit. The source path
  is asked of the owner or found at run time, never hard-coded in the repo. The copy is checked for no email
  and no `<text>`. If it is not found, the author line is text only and an owner item says so.
- `tests.yml`: GitHub Actions, on push and pull request. The matrix is Python 3.9 and 3.12 on
  `windows-latest` and `ubuntu-latest`. It runs the unit tests and `tools/check_release.py`. **No secrets.**
  The clean scan's deny-list is private, so it runs only locally, and the workflow says so in a comment.
- `tools/check_release.py` exits 1 and names each problem when:
  - a `.py` file under `plugins/` or `tools/` does not parse with `ast.parse(..., feature_version=(3, 9))`;
  - `plugins/caravan` holds more than 512 files, or any binary other than `.claude-plugin/icon.png` (binary =
    a NUL byte in the first 8 KB);
  - the plugin README has fewer than 40 words;
  - a `README*.md` names an image that does not exist.
- `docs/publishing.md` is the owner's checklist in spec §11 order, each step with its state, plus:
  - the two outside testers (spec §9.9);
  - the walk-throughs;
  - the `[TO CONFIRM]` items;
  - the GitHub identity rewrite command, written out but never run;
  - the `docs/` review (the owner may keep design notes out of the public history).

- [ ] **Step 1: Write `tests/test_check_release.py`** (a temp tree with a stray binary, a 3.10 `match`
  statement, a missing image; each is named). Run it; it fails.
- [ ] **Step 2: Implement `check_release.py`.** Run it on the repo; it exits 0.
- [ ] **Step 3: Build the samples and the README image.**
  - Build with `doc build` on the demo inputs into `docs/samples/`. They carry the DRAFT mark and no number.
  - Render `sample-proforma.png` with `render_png.py`.
  - Check by eye in the browser pane: A4, one page.
- [ ] **Step 4: Write the READMEs, CHANGELOG, SECURITY, CONTRIBUTING, the bug template, the workflow and
  publishing.md.** The clean scan exits 0; validate passes; `check_release.py` exits 0.
- [ ] **Step 5: Commit** `README in English and Turkish, samples, repo extras, CI workflow, release check`.

---

### Task 15: Demo run, walk-through steps and progress

**Files:** Create `plugins/caravan/examples/demo-company/feasibility/` (`buyer-findings.json` invented,
`buyer-prices.json`, `pilot-input.json`) and `tests/test_golden_demo_chain.py`. Modify `progress.md`.

**Interfaces:**
- The chain test runs in-process with no network. Its inputs:
  - Task 4's synthetic Comtrade fixtures saved as fetches;
  - Task 7's synthetic lists indexed;
  - the demo company's landed input and the real UZ pack with the synthetic CBU table (as Plan 2's demo test).

  The run is `market screen` → `report market` → `buyer screen` (the demo buyer is not on any synthetic list:
  "no match found in un, ofac, uk dated …; EU not checked (no token)") → `buyer report` →
  `feasibility build`.

  Expected:
  - every report passes `report.check`;
  - the feasibility verdict is `conditional`. The `market` and `cost_complete` gates pass. The `buyer` gate is
    `unknown`, because the EU list was not checked. The `margin` gate passes at the demo buyer prices, which
    are chosen so that the margin is at least 18 %. Work out these prices by hand in the test's docstring
    before running.

- [ ] **Step 1: Write the test; run it; it fails. Step 2: Add the demo files; it passes.**
- [ ] **Step 3: Update `progress.md`:**
  - where things stand, and verified / not verified;
  - the Plan 3 walk-through for the owner: the market screen with a real fetch, the buyer check with real
    lists, the feasibility, and the README read-through;
  - the owner items from Task 1 and `docs/publishing.md`.
- [ ] **Step 4: Run every gate:** tests, validate, clean scan, `check_evals`, `check_release`.
- [ ] **Step 5: Commit** `Demo chain test and Plan 3 progress`.
