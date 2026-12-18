# Progress

## Published (2026-12-18)

- **Plugin directory, first validation (branch `fix/directory`):** at claude.ai/directory/manage the submission
  (repo Baselaisez/caravan, path `plugins/caravan`, main @ 1192966) showed 2 blocking issues: the demo
  `examples/demo-company/products.csv` (non-Verified submitters may ship only Markdown, text, JSON, YAML and
  images) and the eval graders' `input_match` frontmatter key. Fixed by moving `plugins/caravan/evals` to `evals/`
  and the CSV to `docs/samples/products.csv`; `tests/test_directory_ready.py` keeps them out (failed before).
  Also shown: "will be refused, may use a credential from the user's machine" (2: the optional
  `COMTRADE_API_KEY` and `CARAVAN_EU_TOKEN` read from the environment; a `userConfig` sensitive value cannot
  reach a skill's Bash command, so the owner chooses: appeal or change), and 3 "download-and-run" warnings
  (files not shown; the list is folded on the page). The reviewer notes a re-validation may still flag
  `packs/uz/rates.csv`, `requirements.csv`, the demo `.xml` and the `.py` engine, which were not flagged this time.
- **Python 3.9 fix (branch `fix/py39`):** the first public CI run (#1) failed on both 3.9 jobs with 24 errors;
  3.12 passed. Cause: 3.10-only calls (`Path.write_text(newline=)` in `test_evals_parse`/`test_golden_demo`,
  one-argument `traceback.format_exception` in `test_fetch`) and `fetch.download` calling `close()` on an
  `HTTPError` with no body, which raises `KeyError` on 3.9. Fixed with `tests.helpers.write_lf`, the three-argument
  call and a `fp is not None` guard. New `tests/test_py39_compat.py` scans for those calls (fails on the old code).
  Reproduced and checked locally on Python 3.9.25 (installed with `uv python install 3.9`).
  Pushed to the public repo with the owner's OK as 1192966 (with the publishing notes); CI run #2 passed on all
  four jobs (Python 3.9 and 3.12, Windows and Ubuntu), 2026-12-18.
- Public repo **https://github.com/Baselaisez/caravan**, owner's OK in chat ("Yes, publish"). Pushed from a separate
  clean copy (`%USERPROFILE%\caravan-publish`, `git archive` of `main` 49d7e88): one commit 16995e0, 588 files,
  author and committer `63426284+Baselaisez@users.noreply.github.com`; this repo's own history was not pushed.
  Before the push: full suite 1920 OK on that copy, validate / clean_scan / check_evals / check_release pass, no
  PC path or private email in it. GitHub shows the one commit and the full tree; CI run #1 (`tests`) was queued.
- Done with the owner's OK: private vulnerability reporting on, social preview uploaded (both 2026-12-18).
- Still open for the owner (`docs/publishing.md`, "When the repo goes public"): the first CI result, the CHANGELOG date before tagging 0.1.0; the trademark search
  for "Caravan"; marketplace (step 7) and Anthropic directory (step 8), each with its own OK.
- Marketplace: listed in the owner's `mete-plugins` marketplace (`docs/publishing.md` row 7); install tested in a
  throwaway config. Anthropic directory: submission started by the owner at claude.ai/directory/manage (row 8).
- Later changes: make them here, then carry them to the public repo as normal commits (each push needs the owner's OK).

## Renamed from Kervan to Caravan (2026-12-18)

- **Work-context scrub (2026-12-18, same branch):** the owner decided his work context may ship as method only,
  with no data, and reports the employer's OK. Every tracked file was read for the employer, its group, customers,
  suppliers, banks, people, real figures, internal systems, real routes and "at my work" phrasing; the methods,
  country rules and the fictional demo company stay. Reworded in the design spec (§1 route, §6.3 proceeds note,
  §7.1 palette note, §7.4, §8, §9.4, §9.9, §11), the Plan 1 deny-list step and the brand preview.
  `docs/publishing.md`: step 1 done (employer's OK), step 2 notes Caravan AI's `caravan-call-skills` plugin,
  step 5 (`docs/` review) done, outside testers moved to after publishing; the README keeps "Not yet tried by
  exporters other than the author". History findings for the controller: `.superpowers/sdd/caravan-scrub-report.md`.

- **Rename (2026-12-18, branch `rename/caravan`, worktree `.worktrees/rename`, from `main` 6f16ce9):** the owner chose
  "Caravan" so the plugin can go global, and a full rename. `plugins/caravan`, the package `scripts/caravan`,
  `caravan_cli.py`, the marketplace and plugin name `caravan`, the data folder `caravan-data`, `CARAVAN_EU_TOKEN`,
  `CARAVAN_CLOCK_SHIFT_DAYS`, `caravan-verifier`, the brand files and the docs. `tools/clean_scan.py` reads
  `CARAVAN_DENYLIST` and falls back to the old `KERVAN_DENYLIST` (tests in `test_clean_scan.py`). The banner's
  drawn serif gains a C (`build_mark.py`; the unused K and e are gone); `social-preview.png` and the kit's board
  slides 3 and 4 re-rendered and checked by eye. Headless Edge wrote no screenshots that day, so those PNGs were
  rendered with headless Chrome. Old names kept on purpose: the deny-list fallback, the CHANGELOG line, the Turkish
  word *kervan* (README.tr, logo guide, design spec), and paths to things outside the repo that keep their names
  (`.superpowers/` folders, `%USERPROFILE%\kervan` and its worktrees, `kervan-private`, the `kervan-spike` plugin).
  The trademark search must now be for "Caravan" (`docs/publishing.md` row 2). Not merged, not pushed.
  Full suite **1920 tests OK** (the rename adds 3: two deny-list fallback tests, one banner wordmark test);
  READMEs say 1920; validate, clean scan, `check_evals` and `check_release` pass. `caravan-verifier`: still to ask.
  Report: `.superpowers/sdd/rename-caravan-report.md`.

## Plan 4B merged (2026-12-18): global features, Tasks 16–34

- Branch `build/plan-4b` (worktree `.worktrees/plan-4b-build`, from `main` d12550d). Plan:
  `docs/superpowers/plans/2026-12-17-caravan-plan-4b-global.md` (19 tasks; owner answers Q1–Q4 written in where
  they bind; the three part-A minors folded into Tasks 24 and 26). All tasks built and reviewed clean, in this
  order: 18, 16a, 16b, 16c, 16d, 17a, 17b, 17c, 19, 20a, 20b, 21, 22, 23a, 26m, 25, 26, 23b, 27, 28a, 28b, 24, 29,
  30, 31, 32, 33, 34. Squash-merged into `main` locally on 2026-12-18 (owner's OK). Not pushed.
- **Task 18 done (2026-12-17):** research facts for the TR and UZ packs and the sheets are in `docs/research/2026-12-plan-4b-sources.md` (`## Decisions`). TR `counted_from` = `export_date`, so G3's TR figure (2027-06-13) stands; CISG true for TR and UZ; ISBP 821 (2023); equipment from two carriers; open `[TO CONFIRM]`: DİİB closing list, TR export-control catch-all, trailer payload, UZ chapter 63 scope.
- **Task 16a done (2026-12-17):** `seller.py` (country, origin pack, `national_lists`, `find_list`); the buyer check reads its national list from the origin pack (TR pack key `national_lists`, list `masak`); `buyer national --list <key>`, `buyer masak` is its alias and records into `national.json`; an old `masak.json` is read as the list `masak`; `list_status.national` (a report with `masak` still passes the feasibility gate). An unknown or unreadable seller country is generic origin mode: the user names the list. TR snapshot in `tests/fixtures/neutrality/tr_before/`; `tests/test_seller.py`. Not yet reviewed by `caravan-verifier`; skill and README text still say MASAK (Tasks 16d, 19).
- **Task 16b done (2026-12-17):** the origin invoice notes and the declaration note come from the origin pack: `seller.invoice_notes`, `seller.declaration_note`, `docextras.origin_notes`, `readback.OriginNote` (replaces `KdvNote`); TR pack keys `kdv_export_exemption` -> `invoice_notes` (note `export_exemption`, code 301), `e_invoice_rule` -> `legal_invoice_rule`, new `export_declaration_note`; the HTML/xlsx keys are `origin-note-<n>` and `origin-note-code-<n>`, class `origin-note`; `W_COSTS_IN_PRICES` names no country (the pack's note fills in). `tests/test_neutrality.py::test_tr_outputs_unchanged` holds all four snapshot outputs equal after the rename map. A seller with no origin pack, or a pack with no `invoice_notes`, gets no note and no `W_PACK_TEXT_MISSING`. Not yet reviewed by `caravan-verifier`.
- **Task 16c done (2026-12-17):** `fx import-csv FILE --base CCY` (CSV `date,currency,rate,units,source`; source `file`, rate type `imported`, one date, bad number/unit is `E_RATE_FILE_INVALID`); `RateTable.credit` (saved only when set), `fx.credit_of`, `fx.FETCHABLE`, `packs.FX_SOURCES` gains `file`; `landed` and `docextras` take credits via `fx.credit_of`; label `fx_imported`; `fx` help names no source. TR outputs unchanged. Tests: `tests/test_fx_csv.py`.
- **Task 16d done (2026-12-17):** `numread.FORMATS`, `detect_format(texts, prefer)` (replaces `detect_locale`; `tr`/`us` became `dot_comma`/`comma_dot`; adds `space_comma`, `apostrophe_dot`, `indian`), `read_number_column(cells, prefer)`; `Pack.number_format` and `Pack.legacy_encoding` (checked by `pack check`; TR pack: `dot_comma`, `cp1254`); `import-products` takes both from the origin pack, no pack means a non-UTF-8 CSV is `E_CSV_ENCODING`; `W_CSV_ENCODING` names the codec; `test_no_country_in_engine` closes the engine grep (allowlist in tests/test_neutrality.py, 13 entries incl. 4 from C1 and one for `data/country_names.json`, open for the controller). The old malformed example `12,34,567.8` is now valid Indian grouping, so that test uses `12,34,56.8`.
- **Task 17a done (2026-12-17):** pack format v2 `status: "to_confirm"` on every entry (`texts.json`, `pack.json` `files`, `agreements`, `origin_documents`, `base_amounts`, `destination`, each fee, `rates.csv` optional last column `status`); `source`/`checked_on` may be null and the body is not checked under it; any other status is `E_PACK_INVALID`; a missing source now says to write `"status": "to_confirm"`. `packs.STATUS`, `is_to_confirm`, `confirm_issue`; `landed` adds `W_PACK_TO_CONFIRM` per used row, fee, base amount and destination block (and marks `sources` items `[TO CONFIRM]`); `feasibility.UNDERSTATED` gains it, so the cost gate cannot pass. `[TO CONFIRM]` also on `pack lookup`, invoice notes, the declaration note and origin documents. `tests/test_pack_v2.py` (18 tests). `packs/FORMAT.md` (incl. `national_lists`, `texts`, 16b-16d keys) is left for 17c. Not yet reviewed by `caravan-verifier`.
- **Task 17b done (2026-12-17):** origin keys `export_proceeds_deadline` (`counted_from`, no `unit`), `vat_refund`, `incentives`, `export_control` and pack.json `cisg`, with `packs.proceeds_rule`, `vat_refund_rule`, `schemes`, `export_control`, `Pack.cisg`/`cisg_to_confirm`; an unknown key is `E_PACK_INVALID` even inside a `to_confirm` entry; TR and UZ pack facts written from Task 18 (TR proceeds 180 days from `export_date`, not to_confirm; `incentives` and `export_control` `to_confirm`; `cisg` true for both); `zz` fixture gains the origin role and `texts.json`.
- **Tasks 17c–33 (2026-12-17):** 17c `pack new|status` and FORMAT.md; 19 neutral skills and the pack-builder skill;
  20a/20b terms, payments, `pay status`, ageing and exposure; 21 export-proceeds deadlines; 22 correspondence drafts
  (`draft facts|check`); 23a/23b the LC record and pre-check; 24 the deal page and pipeline; 25 the contract draft;
  26/26m the load plan; 27 price and margin history; 28a/28b origin BOMs and the origin check; 29 market
  requirements; 30 export-control screening; 31 VAT-refund data; 32 state commitments; 33 evals, READMEs, CHANGELOG.
- **Task 34 done (2026-12-17), Plan 4B built.** `tests/test_golden_global_chain.py`: one chain per seller (TR, and the fictional ZZ with its pack copied into `<data>/packs`, C12), every step through the CLI in `Çalışma Klasörü`, sockets blocked: part A's chain to the award and `cost landed`, final proforma (27,840.00), legal invoice linked, terms 30/70, advance, `export_cleared` and `departed`, documents date, RU reminder check (G5), LC record and clean pre-check, contract draft, load plan (G8), requirements, controls screen, deal page and pipeline (G7), balance with charges (G2), a second shipment for the planted LC (G4: 4 with and without `--packing`). Both sellers land at CIP 2,799,000. G3: TR 2027-06-13, warns from 2027-05-14; ZZ 2027-04-14. G1: no ZZ file holds MASAK, KDV, GİB, TCMB, Türkiye or Turkish (a ZZ seller writes its price requests in English; Turkish requests say KDV, which is the Turkish word). Confidentiality uses `drafts.leak_forms` plus one literal "571,20" check. Demo folder gains `payments/`, `lc/`, `history/`; fixture `tests/fixtures/global/zz-rates.csv`. Four golden tests plus three more join `test_clock_shift.py` (a year ahead, still pass).
- **Gates (2026-12-17):** full suite **1868 tests OK**; READMEs say 1868; `claude plugin validate --strict --profile directory plugins/caravan`, `clean_scan`, `check_evals`, `check_release` all pass (validate passed, clean scan exit 0, `check_evals` exit 0, `check_release` no problems). `caravan-verifier` verdict on the whole branch: still to ask.
- **Final review fixes (2026-12-17):** I1 zero-line screen is `not_screened`; I2 buyer drafts refuse the 4B stores
  (purchases, BOM values, costs and history, margins with %) in the body and in every extra; I3 a new LC record drops
  `lc/last-check.json`; I4 leak forms (any case, `US$`/`$`, apostrophes, never a tail of a larger amount); M1–M12.
  Full suite **1886 tests OK**; READMEs say 1886. Report: `.superpowers/sdd/2026-12-17-kervan-plan-4b-global/final-fix-report.md`.
- **Verified:** every golden figure above through the CLI, offline, for both sellers. **Not verified:** the RU and TR texts (no native speaker); evals are parse-checked only; the `[TO CONFIRM]` facts from Task 18 stay open; equipment sizes are typical; no real LC was used; G9, G10, G13 and G14 (history, origin, VAT refund, commitments) are covered by their own task tests, not by this chain; "no entry means nothing recorded" (G3, a seller with no pack) is covered by `test_proceeds`.
- **Open for the owner, walk-through:** (1) add a pack for a new country (`pack new`); (2) record terms and a payment; (3) pre-check an LC; (4) write a Russian reminder; (5) draft the contract; (6) plan the pallets; (7) read the deal page. Then the publishing pass. Nothing pushed.
- **Final checks (2026-12-17):** whole-branch review (no Critical; three must-fix and some smaller items) and one fix
  wave; scoped re-review clean; `caravan-verifier` PASS; single-process full suite 1886 OK; validate, clean scan, evals
  and release check pass. Squashed because one mid-branch commit carried an internal notes file and two failed tests.
- **First follow-up fixed (2026-12-18, branch `fix/leak-checks`, merged into `main` with the owner's OK):** the buyer-draft leak check now catches
  an amount after a year or a line number when it cannot be the tail of a larger amount (four digits before, or a
  space with a decimal point; `Line 2 488,00` and `qty 12 150` stay ambiguous and pass, said in drafts.md), apostrophe
  decimals (`1'460.00`), the margin rounded to one or no places and with percent words (`data/draft_formats.json`
  `percent_words`, en/tr/ru), and whole amounts with currency words (`data/currencies.json` `everyday`, en/tr/ru, plus
  the amount-in-words names). A percent another fact of the block shows (the 30 % terms) is no longer taken for the
  margin. A `history.jsonl` line that is not a row now refuses the check with `E_DRAFT_INVALID`. Tests:
  `tests/test_leak_followups.py` (19). Report:
  `.superpowers/sdd/2026-12-17-kervan-plan-4b-global/leak-followups-report.md`.
  Review round 2 (`leak-followups-review.md`): the sale documents' payment-terms percents are never the margin in any
  buyer draft (I1); currency words may be stems in data (`lira*`, `рубл*`) plus `руб`, `р.`, `so'm`, `сўм` (M1);
  percent signs in data (`%`, `％`, `٪`) and more words (`percentage points`, `процент*`, `проц`) (M2); a bad
  `history.jsonl` line is named by number with "fix or delete that line", and a UTF-8 BOM is read (M4); a percent
  refusal says it reads as the margin (M5). M3 left as is. `test_leak_followups.py` now 28 tests. Full suite
  **1917 tests OK**; READMEs say 1917. `caravan-verifier`: still to ask.
  Round 2 re-review PASS. Left as rare minors: `900 euroluk`, `soʻm` with the Uzbek ʻ (U+02BB), `26-процентная` pass;
  `Avrora`, `rublex`, `рублевка`, `р. Волга`, `сумах` (sumac) are refused with a figure next to them; a margin equal
  to a terms percent passes as that percent (by design).
- **Owner OK asked:** the UN Comtrade help-desk and subscriptions addresses now credited in the TR/UZ packs and README.
- **Logo:** the pixel-camel mark and kit (`brand/caravan-logo`) merged into `main` on 2026-12-18 (owner's OK); the blind
  test was redone on 2026-12-18 (`docs/images/blind-test.md`): read as a camel, no logo copied; two readers placed it
  near the Perl camel and Camel cigarettes, so a trademark search before release is advised. Full suite on `main` after both merges: 1889 tests OK (the logo adds 3);
  READMEs say 1889.
- **Next step:** `caravan-verifier` on `fix/leak-checks`, then the owner's OK to merge it.

## Plan 4 part A merged (2026-12-17): sourcing and logistics

- Merged into `main` locally on 2026-12-17 (fast-forward from `build/plan-4`, owner's OK). Not pushed. All 15 tasks
  built; final whole-branch review fixed; `caravan-verifier` PASS; full suite re-run on `main` after the merge.
- Owner decisions open from Plan 4: the `EU-TR` / `GSP` agreement ids in the TR pack; whether missing CMR fields
  (packages, gross kg, HS, goods) should block instead of warn; package kind is not taken from supplier replies;
  the "Caravan never awards on its own" note on the internal award sheets.
- Next for Caravan: the logo redesign (digital traditional caravan, sketch round first), then Plan 4 part B
  (global features; design `docs/superpowers/specs/2026-12-13-caravan-plan-4b-global-design.md`, branch `build/plan-4b`).
- **What Plan 4 delivered:** the sheet renderer (A4 HTML and Excel, read back before a file is kept); suppliers and
  forwarders (`contacts`); the shipment folder (`shipment new|show|loading|kind`); price requests, replies,
  haulage, per-line comparison and award (`rfq build|record|haulage|compare|award`); freight requests, replies,
  other-source amounts, placed charges, comparison and award (`freight request|record|other|place|compare|award`);
  booking data, the status log, CMR, bill-of-lading and certificate-of-origin data
  (`shipment booking|log|cmr|bl|origin`); the skills `sourcing` and `logistics` (ten skills now); six eval cases;
  RFQ/FRQ numbering and the TR/RU/EN labels. Awards write the shipment's landed-cost input, so `cost landed`,
  `cost quote` and `feasibility build` work unchanged.
- **Task 15:** `plugins/caravan/examples/demo-company/sourcing/` (six invented suppliers `sup-a` to `sup-f`, two
  forwarders `fwd-x`, `fwd-y`, their replies, the insurer amount and a synthetic TCMB table marked invented) and
  `tests/test_golden_sourcing_chain.py`: the whole chain through the CLI in subprocesses, in a folder named
  `Çalışma Klasörü`, sockets blocked in the child by a `sitecustomize`. Asserted: landed CIP total **2,799,000**
  minor (27,990.00 USD); goods 14,280.00 / 6,960.00 / 5,430.00; forwarder X recommended; the quotation's unit
  prices and totals equal those of the original demo landed input quoted the same way; goods agree across
  `landed` (the `exw_line_total`), `pricing` and `feasibility` (qty x unit price equals the line total to the minor
  unit on every awarded line; this closes the item carried from Task 2).
- **Confidentiality, scanned on the files the run wrote** (html, xlsx cells read part by part, json):
  - under `documents/`: no supplier or forwarder name, reply id or as-written price;
  - requests: a second shipment (`DEMO-2`, made from the demo proforma, so it knows the buyer and links the proforma
    with the sale prices) gets one final RFQ and one final FRQ; those files, and all of DEMO-1's 24 request files,
    hold neither the buyer's name nor a sale price. The price matcher reads each secret amount as written by the
    engine or a supplier ("571.20", "571.2", the landed input's "571.2000000000", "571,20", "1,050.00", "1.050,00",
    and the minor-unit integer "57120" on token boundaries), and a test plants the buyer name and a price in copies
    of real request files to show the scan sees them;
  - comparison and award sheets exist only under `workings/`, with no company name or brand colour; the logo check is
    weak (the demo company has no logo);
  - no leak was found. The award sheets' notes say "Caravan never awards on its own" as plain text (wording, not a mark).
- **Gates (2026-12-13):** full suite 1392 tests (the 1385 of the first Task 15 run plus 7 added in fix round 1; 60 modules run one process per module in parallel, all OK before the fix, the touched modules OK after; was 986);
  `claude plugin validate --strict --profile directory plugins/caravan` passes; clean-data scan exit 0;
  `check_evals` exit 0; `check_release` exit 0, no problems. READMEs say 1392 tests.
- **Final review fixes (2026-12-13):** the two awards no longer block each other (a freight award is kept while the supplier award is stale, `W_LANDED_PENDING`; each `E_AWARD_STALE` names the one command that settles it); freight requests keep the cargo they asked about, and compare/award warn `W_FREIGHT_CARGO_CHANGED`; `freight request --final --new-number` asks a forwarder again under a new number; request writers and `rfq build|record|compare` run under the shipment folder lock; strict dates and line numbers in `rfq`; a damaged haulage.json is `E_HAULAGE_INVALID`; RFQ lines sorted; skills no longer send numbered requests to `doc revise`. 24 tests in `tests/test_plan4_final_fixes.py`; full suite 1416 OK; validate, clean scan, check_evals, check_release pass. Checked 2026-12-17: scoped re-review clean (no Critical/Important; CIP 2,799,000 holds) and `caravan-verifier` PASS (full suite 1416 OK re-run; validate, clean scan, check_evals, check_release pass). Parked for Plan 4B: rebuilding a draft freight request overwrites its cargo record and silences `W_FREIGHT_CARGO_CHANGED` for replies already recorded; `--new-number` fails when the first number was cancelled; a line removed from shipment.json by hand stays stale in award.json.
- **Demo names:** the invented names (Örnek Dokuma Ltd., Deneme Tekstil A.Ş., Kurgu Ev Ürünleri Ltd., Hayali Masa
  Örtüsü San., Uydurma Havlu A.Ş., Sahte Pamuk Ltd., Hayali Nakliyat Ltd., Sahte Spedisyon A.S.) were checked by web
  search on 2026-12-13: no company of those names turned up (only unrelated firms with similar words). The Turkish
  trade registry (MERSIS, Ticaret Sicil Gazetesi) cannot be searched from here, so that check is **not done**;
  the owner can search it before publishing.
- **Not verified, honestly:**
  - sea is tested on a fixture only (`tests/fixtures/sea/`), never on a real bill of lading;
  - no native-speaker check of the RU labels, and no human has read the new Turkish texts;
  - the Excel files were read back by the engine and by tests, not opened in Excel; the A4 sheets were not printed
    or checked in a print preview;
  - the evals were parse-checked only, never run ($0 budget); the skills were not used by a live Claude session;
  - no real carrier form, CMR, bill of lading or certificate of origin was compared with the sheets; the sheets
    carry data, not the form layout;
  - the `[TO CONFIRM]` items from Task 1 stay open: CMR fields and box numbers, bill-of-lading shipping
    instructions, how a Turkish certificate of origin is applied for, whether Uzbekistan needs one at the standard
    rate, and the USD 2/kg floor;
  - the demo chain uses six price requests (one per supplier) so the whole golden table is reproduced, not three;
  - the clock-shift test hack handed `FakeDate.today()` a plain `date`, which the engine's own `isinstance` check
    (rightly) refused under the shift; fixed in the hack (it now returns the subclass), the engine is unchanged;
- **Your walk-through of Plan 4 (not done yet):**
  1. ask three invented mills for prices in Turkish (`rfq build --lang tr,en`, then read the sheet);
  2. paste a reply (fill a reply file, say yes, `rfq record`);
  3. compare and choose (`rfq compare`, then `rfq award --choose ...` with your own answer);
  4. get freight quotes and choose (`freight request`, `record`, `compare`, `award`);
  5. make the CMR data (`shipment cmr` against the invoice and packing list);
  6. log the shipment (`shipment log add`, `log show`).

## Plan 4 written (2026-12-13): sourcing and logistics

- On branch `docs/plan-4` (worktree `.worktrees/plan-4`, from `main` `f4def70`). Not merged, not pushed, nothing built.
- Design addendum, approved by you on 2026-12-13:
  `docs/superpowers/specs/2026-12-13-caravan-plan-4-sourcing-logistics-design.md`. Your decisions: choose a
  supplier per product line; the table recommends the lowest converted price, with knock-outs (MOQ, lead time,
  validity), and shows payment terms without scoring them; road (CMR) and sea (bill of lading) only; the engine
  makes every request and sheet through a new sheet renderer with read-back. A builder-reviewer read the draft;
  its seven gaps were settled as Claude's calls, listed in the addendum's §10 for you to check.
- Plan: `docs/superpowers/plans/2026-12-13-caravan-plan-4-sourcing-logistics.md`, 15 tasks. The golden chain
  (invented suppliers and forwarders → awards → landed cost) must reproduce the existing demo CIP total
  27,990.00 USD. Its figures were worked by hand and rechecked by a short script.
- Build, `build/plan-4`: Task 2 built (2026-12-13): landed input line key `exw_line_total`; profile `rfq_prefix` and `freight_prefix`, all four prefixes must differ.
- Task 1 done (research sources committed as 32cc11c).
- Task 4 done (2026-12-13): `contacts.py` and `shipment.py` (the shipment folder), CLI groups `contacts` and `shipment` (`new`, `show`, `loading`).
- Task 5 built (2026-12-13): `sourcing.py` (price request: sheet, numbering `RFQ-YYYY-NNNN`, record in `rfq/`) and CLI `rfq build`; no buyer, sale price or linked-document value is read into a request; RFQ labels in en, tr, ru.
- Task 3 built (2026-12-13): `sheets.py`, the sheet renderer (HTML and one Excel sheet from one model, both read back before any file is kept); `io_utf8.atomic_write_set` now also takes bytes; labels key `page`.
- Task 6 built (2026-12-13): supplier replies and haulage in `sourcing.py` and `rfq record` / `rfq haulage`; a price must be a plain decimal string ("476,00" is refused, a range or "on request" is null with the text in `note`); a later reply supersedes an earlier one per line (kept, listed as superseded); sheets now compare line ends as "\n" and refuse control characters (`E_SHEET_INVALID`).
- Task 7 built (2026-12-13): supplier comparison in `sourcing.py` and `rfq compare` (each reply line worked to the shipment currency: VAT, rate, haulage split; knock-outs for MOQ, lead time and expiry; a recommendation only; no rate is "not comparable yet", never 0); workings sheet without brand; also: a moq or box weight of 0 and a lone surrogate are refused in a reply, and a control character in specs on a final request is `E_SHEET_INVALID`.
- Task 8 built (2026-12-13): `rfq award --choose 1=sup-a,...` records your supplier choice per line (`award.json`, workings sheet, haulage re-split, origin / knock-out / priced-before warnings) and writes the shipment's `landed-input.json` once every line is awarded (`--force` to change; `W_AWARD_STALE` after a quantity change); shipment writers now hold the folder lock across read and write, corrupt decimals are `E_SHIPMENT_INVALID`.
- Task 9 built (2026-12-13): `freight request` builds the freight quote request to a forwarder (`freight.py`, `cmd_freight.py`; road FTL/LTL or sea 20GP/40GP/40HC/LCL, air and rail are `E_MODE_NOT_COVERED`): cargo (packages, kg, CBM from the awarded replies' boxes, chargeable kg, "to confirm" when any figure is missing or 0), pickups with ready dates (order date + lead days), all five cost items as required or for the estimate, FRQ numbering, no buyer name or price; only a changed request is `E_REQUEST_CHANGED` (`numbering.ContentChanged`).
- Task 10 built (2026-12-13): `freight record|other|place|compare` (`freight.py`, `cmd_freight.py`): forwarder replies (`freplies/`, canonical decimals only, later answer to a request supersedes), amounts from other sources (`other_sources.json`), charges placed on an item or `outside`, and the freight comparison (each item converted on its own, buyer-paid items shown but not ranked, knock-outs for arrival after the promised date and for an expired quote, unplaced charges listed) to `workings/` without a brand; a stale supplier-award line is not read as current.
- Task 11 built (2026-12-13): `freight award` (`freight.py`, `cmd_freight.py`, `shipment.py`): the user's forwarder (and `--reply` when it has two current answers) writes the five cost items to `freight-award.json` and the landed input (forwarder amount, else other source; `--prefer-other`; a missing item is null with `W_COST_MISSING`); `E_AWARD_UNPLACED_CHARGE` / `E_AWARD_NOT_COMPARABLE` block, a knocked-out choice warns; kept until the supplier award is complete; workings sheet, no brand. Carried fixes: a forced supplier re-award keeps the freight costs; `award.json` records the haulage it was shared from (optional `haulage` key) and `write_landed` refuses a changed haulage with `E_AWARD_STALE` naming the supplier. `freight compare` gains `recommended_reply`, `recommended_unplaced` and `W_RECOMMENDED_UNPLACED`. Tests: `tests/test_freight_award.py`.
- Task 12 built (2026-12-13): `shipment booking` (`transport.py`) writes the booking data sheet for the awarded forwarder to `shipments/<id>/sheets/booking.html/.xlsx` (shipper, consignee, notify, pickups with contact and ready date, cargo, prepaid or collect, references; no price; `E_NO_FREIGHT_AWARD` without a freight award) and `shipment log add|show` (`statuslog.py`) keeps the append-only `status.jsonl` (a wrong entry is cancelled by a new one; `W_SHIPMENT_LATE`, `W_STATUS_ORDER`, `W_STATUS_FUTURE`). Tests: `tests/test_booking_status.py`.
- Task 13 built (2026-12-13): `shipment cmr|bl|origin` (`transport.py`) write the CMR data, the bill-of-lading shipping instructions and the certificate-of-origin application data to `shipments/<id>/sheets/` (no number, no price; `E_TRANSPORT_MISMATCH` for a differing package count, weight, HS code or consignee, `E_ORIGIN_UNKNOWN` / `E_ORIGIN_MISMATCH`, `E_MODE_NOT_COVERED`); packs gain optional `agreements` and `origin_documents` (text maps, validated; a preferential proof is offered only where both packs name the agreement); `shipment kind` and the line's `package_kind` (also on the booking cargo table); UZ `import.md` carries the dated Art. 300-1 certificate paragraph, still `[TO CONFIRM]`. Tests: `tests/test_transport_sheets.py`, fixtures `tests/fixtures/sea/`.
- Task 14 built (2026-12-13): skills `sourcing` and `logistics` with their rules references, six eval cases (parse-checked only, never run), READMEs (ten skills; "Not built yet" now only more country packs), CHANGELOG Unreleased, CONTRIBUTING (`origin_documents`), and `rfq_prefix`/`freight_prefix` in the setup skill and `profile-fields.md`. Every command example was run against the golden fixtures in a `Çalışma Klasörü` folder. A re-run final RFQ is refused when its content changed (`E_RFQ_CHANGED`), a final freight request when `--order-date` changed (`E_REQUEST_CHANGED`); the skills say so. Not verified: the evals were not run; the skills were not used by a live Claude session.
- Next: the owner's walk-through of Plan 4 (steps in the completion section above), then the choice of how to
  merge `build/plan-4` (locally; nothing is pushed).
- Open, to confirm while building (addendum §12): CMR fields and box numbers, bill-of-lading shipping
  instructions, how a Turkish certificate of origin is applied for, whether Uzbekistan needs one at the
  standard rate, and the RU labels by a native speaker.

## Where things stand (2026-12-12)

- **Touch-ups before publishing are built** on branch `build/touch-ups` (worktree `.worktrees/touch-ups`,
  branched from `main` `3e72bc0`), on your request "Do all necessities except my walkthrough". **Merged into `main`
  locally** (your choice "Merge locally", 2026-12-13; fast-forward to `8610bf6`; branch and worktree removed). On
  merged `main`: 986 tests OK, validate passes, clean scan 0, check_release no problems. Not pushed.
  - Engine: every "Before publishing" defect below is fixed (Turkish reports carry no English engine text, one
    `fetches/` folder and quoted paths, HHI from the unrounded value, the market gate checks every line's HS code
    and the data year, local screen dates, a lock on the check history, the three report files written as one
    set, an unrecorded screen date is `unknown`).
  - For exporters in any country: bank accounts without an IBAN (account number + SWIFT/BIC, optional routing
    code such as ABA or IFSC); the MASAK step is now a recorded **national-list check** (a Turkish seller records
    MASAK, any other seller names the list its own rules require; a possible match on any list keeps the buyer
    capped; per list the latest check date wins, a tie goes to the possible match); origin names read as
    countries ("Turkey", "Türkiye" → TR); the feasibility study carries the landed-cost warnings, and an origin
    without MFN treatment, an assumed customs basis or a stale rate stop a "go".
  - Data and packs: Monaco removed from `m49.json` (Comtrade 492 is a group; Monaco is inside France 251); CHPL
    cross-checked (50 codes match); TR e-invoice text no longer states a date; UZ: Türkiye's MFN treatment and
    no chapter-63 excise settled, the BRV cites Decree ПФ-115, a value of exactly USD 1,000,000 now takes the
    top fee band (was one band low). The USD 2/kg floor (net or gross) stays `[TO CONFIRM]`.
  - Repo: the 3 tests that failed on any day after 2026-12-11 now pass on any day (guarded by a test with the
    clock a year ahead); CI uses `actions/checkout@v7`, `actions/setup-python@v7` and `ubuntu-24.04` (ubuntu-latest
    has no Python 3.9); READMEs say who it is for worldwide, what is built in, how to add a country pack, and
    what is not built yet; your name is "Mehmet Beyazit Mete" everywhere; no author mark; this PC's user folder
    path removed from the plan files.
  - Checked: each task reviewed by an agent that did not build it; the whole-branch review's findings fixed over
    four fix rounds, each re-reviewed; `caravan-verifier` PASS on `b8100ed`: 986 tests OK, validate passes, clean
    scan 0, check_evals 0, check_release no problems.
  - Note: a recorded list check counts until checked again; a stale check (older than 7 days) on any list keeps
    the buyer at "proceed with checks" until that list is checked again. No command retires a list yet.
  - Not checked: no live network run; the GitHub CI has never run; no human has read the new Turkish texts.
- **Plan 3 is finished and merged into `main` locally** (your choice "Merge locally", 2026-12-12; a
  fast-forward to `1832d11`; branch `build/plan-3` and its worktree removed). All 15 tasks done
  (`docs/superpowers/plans/2026-12-11-caravan-plan-3-market-buyer-feasibility-launch.md`, subagent-driven, your
  choice of 2026-12-11). Each task was reviewed by an agent that did not build it; the final whole-branch
  review's fixes passed their re-review, and `caravan-verifier` said PASS. Nothing is pushed (there is no
  remote).
- **Gates on merged `main` (2026-12-12):** 884 tests OK, validate passes, clean-data scan exit 0,
  `check_release` no problems.
- **Gates after the final-review fixes (2026-12-11):** 884 tests OK (847 at Task 15); `claude plugin validate
  --strict --profile directory plugins/caravan` passes (no `ICON_MISSING` any more); clean-data scan exit 0;
  `check_evals` exit 0; `check_release` exit 0.
- What each task delivered:
  1. Your four decisions recorded: header-only requests, EU list only with your own token, no Comtrade sample in
     the README, drawn letters for the wordmark.
  2. Plan 1 and Plan 2 leftovers: counters lock, number and Excel-date reading, strict workbooks refused,
     `cost quote` keeps a filled file unless `--force`, pack-author checks, `W_LANG_UNUSUAL`.
  3. Safer downloads: size caps per source, keys only in headers, EU token hidden, redirects to other hosts
     refused, a total time limit, an XML guard over the whole file.
  4. Comtrade reading and market figures: size, growth, shares, HHI, unit prices.
  5. Forecast, mirror check and the 0-100 market score (golden case 69, "conditional").
  6. `market fetch / import / screen` (last six complete years, missing years listed) and `tariff wits`.
  7. Sanctions lists (UN, OFAC SDN, EU with your token, UK) read as a stream into a local index that expires
     after 24 hours; Cyrillic names in Russian and Uzbek Latin forms.
  8. Name matching (legal forms ignored) and `buyer screen`, which searches only on your computer.
  9. `buyer lei` (GLEIF; it says what it sends) and `buyer masak` (your own manual check, kept as a history).
  10. The report model (every figure sourced or marked to confirm), the market and buyer reports in Markdown
      and A4 HTML, English and Turkish; the engine caps the buyer verdict.
  11. `feasibility build`: three scenarios, the price worked back from the buyer's prices, five gates, a
      go / conditional / no-go verdict, a pilot.
  12. Skills `market-research`, `buyer-check`, `feasibility` (eight in all), six eval cases, the plugin README.
  13. The final mark, banner, icon (`ICON_MISSING` gone) and social preview; blind test passed.
  14. README in English and Turkish, sample documents, `SECURITY.md`, `CHANGELOG.md`, issue template, CI
      workflow, `tools/check_release.py`, `docs/publishing.md`.
  15. The demo chain test `tests/test_golden_demo_chain.py` and the demo files in
      `plugins/caravan/examples/demo-company/feasibility/` (invented buyer findings, buyer prices, pilot input).
- **The demo chain (Task 15)** runs offline: market screen → market report → buyer screen → buyer report →
  feasibility. Result: `conditional`. Market (score 69, all five factors), cost (CIP 27,990.00 USD), margin
  (19.34 % at the demo buyer's prices, target 18 %) and re-export gates pass. The buyer gate is unknown only
  because the EU list was not checked; the findings file proposes "proceed" and the engine caps it to "proceed
  with checks". It is the first end-to-end proof that a matching market screen passes the market gate.
- Network drops during Tasks 7 and 9 (2026-12-11) cut off two builders and one reviewer. Checked afterwards: no
  stray files, the tests written in those runs fail on the code before them, the stopped review was redone.
- Source facts for Plan 3: `docs/research/2026-12-plan-3-sources.md` (documentation pages and header-only
  requests; no list was downloaded). The UK OFSI list closed on 2026-01-28 (now the FCDO UK Sanctions List).

- **The final review of the whole branch (2026-12-11)** ran (an agent that built none of it). Its four
  Important findings are fixed, each with a test that failed before the fix:
  1. a Comtrade key or EU token with a second line or odd characters could reach an error message: the first
     line is used, unsafe characters are refused without showing the value, more encoded forms are hidden and
     fetch errors use a fixed message;
  2. an imported sanctions list counted as fresh for 24 hours whatever its age: an import now dates from the
     file's time, a list dated over 30 days warns (`W_LIST_STALE`), and one over 90 days, or an imported list
     with no date, is "not checked";
  3. the 7-day windows stacked: the buyer gate now ages from the oldest of the report date, the list screen
     and the MASAK check;
  4. a buyer report was not tied to the deal: the feasibility report names the buyer and country, and a buyer
     in another country than the destination (or none recorded) makes the gate `unknown`.
  Its Minor findings are fixed too: three damaged-file crashes now exit 2 with a named code (with a test that
  feeds odd JSON to every top-level key), `market import` refuses a year outside 1988 to this year and an empty
  file, `E_NO_FETCHES` names the files it skipped, README and skill wording match the engine, and errors in the
  pilot input say so. Report: `.superpowers/sdd/2026-12-11-kervan-plan-3-market-buyer-feasibility-launch/
  final-fix-report.md` (not tracked).

### Before publishing (all fixed on `build/touch-ups`, 2026-12-12)

- Some engine strings stay English inside Turkish reports.
- Paths: `fetched/` in some places and `fetches/` in others; some paths in messages are not quoted.
- HHI rounding is applied once at the band edges.
- The market gate passes on any line's HS code, and its 400-day age measures the screen date, not
  `latest_year`.
- `buyer screen` uses the UTC clock where `buyer report` uses the local date (it fails safe; harmless in
  UTC+3).
- The MASAK history file has no lock.
- The three report files (JSON, Markdown, HTML) are not written as one set.
- A buyer report with no `screened_at` (only possible if hand-edited) skips that date in the feasibility
  age check instead of counting as unknown.
- The three plan files in `docs/superpowers/plans/` contain this PC's user folder path; the samples carry
  the note "a sample made by Caravan" (decide whether it stays).

## What was verified, and what was not (Plan 3)

Verified (Windows 11, Python 3.13, 2026-12-11):
- the gates above, at the final commit;
- the golden figures, each worked by hand before the code (market score 69; feasibility no-go case; the demo
  chain's margin 19.34 %, cost gap -46,400 minor units, pilot 166,000 / 202,400);
- the demo chain opens no network connection (the test blocks sockets and checks none was tried);
- each task passed its own reviewer.

Not verified:
- no live fetch of Comtrade, GLEIF, WITS or the sanctions lists (tests use synthetic saved files);
- the evals were only parse-checked (budget $0);
- CI has never run (no push yet), so Linux, macOS and Python 3.9 are untested;
- Cowork is untried;
- no human read the mark (the blind readers were three Claude models);
- no walk-through in Claude Code; the skills were read by reviewers, not used.

## Next step

1. Your walk-throughs below (a real market fetch, real lists, the feasibility, the README read-through).
2. Your decisions in "Open for the owner", then the "Before publishing" pass.
3. Publishing follows `docs/publishing.md`. **Every push or publish needs your OK.**

## Open for the owner

### Walk-throughs (yours; no agent has run them)

**Plan 3.** Install the plugin from the local folder. Use the demo company.
1. Market screen with a real fetch: ask "Özbekistan'da nevresim (HS 6302) pazarı nasıl?". Note whether
   `market fetch` worked or the manual import was needed, and whether the score and its sources look right.
2. Buyer check with real lists: ask "Xayoliy Savdo MChJ alıcısını kontrol et". Note whether `lists fetch` read
   each list (the first real test of the list formats); give your EU token only if you have one. Record your own
   MASAK check when asked.
3. The feasibility study: ask for it with the demo landed input and the files in
   `plugins/caravan/examples/demo-company/feasibility/` (buyer prices, pilot). Compare with the demo chain:
   `conditional` unless every list is checked.
4. README read-through: read `README.md` and `README.tr.md` as a first-time user. Note anything wrong, unclear
   or promised but not true, and whether the images show.
5. Record what happened here.

**Plan 2.** Use the demo landed input `plugins/caravan/examples/demo-company/landed-input.json`:
1. Install the plugin from the local folder.
2. Ask "Pamuklu nevresim takımı için GTİP bul".
3. Ask "Taşkent'te alıcının kapısına maliyeti nedir?". Note whether `fx fetch cbu` worked or the manual
   download (`fx import cbu <file>`) was needed.
4. Ask "2.000 takım CIP Taşkent %18 kârla teklif hazırla". Try it once with the costs in the prices and once
   with freight and insurance shown separately.
5. Mark the quotation final, then make the proforma from it (with its own `doc_id`).
6. Print to PDF.
7. Record what happened here.

**Plan 1.** Install from the local folder, set up the demo company, make a proforma in English and Russian,
mark it final, make the packing list, print to PDF, open the Excel file. Record what happened here.

**Runtime spike (Plan 1 Task 1).** Install the spike plugin in Claude Code from a literal path, and run the
spike zip in Cowork (files in `%USERPROFILE%\kervan-spike`).

### Items to decide or check

1. Confirm the UZ pack `languages` `["ru","en"]` (it was `["ru"]`; English documents to an Uzbek buyer now give
   no warning).
2. Settled 2026-12-12: `data/m49.json` checked against Comtrade's reference list (Monaco removed).
3. The sanctions-list element names are not verified live; the EU ones are the least certain
   ([publishing.md](docs/publishing.md), `[TO CONFIRM]` 9).
4. Rule (b') widens name matching: a generic listed name such as "General Trading" matches any buyer name with
   both words, so you get more possible matches to check. Keep it, or ask to narrow it.
5. The drawn wordmark departs from spec §7.1 (an OFL serif); it follows your decision 4. See
   `docs/images/README.md`.
6. The blind readers of the mark were three Claude models; one human reader is suggested before launch.
7. Settled 2026-12-12: your name is "Mehmet Beyazit Mete" everywhere.
8. Settled 2026-12-12: no author mark (all three copies draw "Bayezid"); the author line is text.
9. Turn on private vulnerability reporting and confirm the answer time in `SECURITY.md` (same section).
10. Action versions and the Ubuntu runner updated 2026-12-12; still open until the first real CI run.
11. Everything else in [docs/publishing.md](docs/publishing.md): the TÜRKPATENT search for "Caravan", the GTİP
    copyright reading, the identity rewrite, the public repo, the marketplace, the directory submission, two
    outside testers (after publishing), the `[TO CONFIRM]` items 1-10, the MERSİS and
    orginfo.uz name check, the social preview, the first CI run, the CHANGELOG date.
12. GitHub handle and commit email: an earlier proposal (the account the GitHub connector shows, and its noreply
    address, so no personal email enters the history) waits for your OK. Nothing is applied.
13. Check by eye: open one Caravan-written `.xlsx` in Excel (no repair prompt); confirm the English currency
    words (Turkish liras / kurus, Uzbek soms, penny / pence) and Turkish "avro".

## Earlier (2026-12-07)

- **Plan 2 of 3 is finished and merged into `main` locally (owner's choice "Merge locally", 2026-12-07; a
  fast-forward of `build/plan-2`, which was then removed). Nothing pushed: there is no remote yet.** The independent
  whole-branch review ran (opus, read-only, built nothing): VERDICT PASS, "ready with fixes". The final-review fix wave then
  fixed its findings (rate tables with impossible units or an unknown source, a malformed HS code silently
  dropping `W_CHPL`, no magnitude bound on numbers from files, a double failure in the workbook/page swap, HS
  digits in packs, one source for a rule's cost parts, skill text, the quotation title in capitals); its scoped
  re-review found all nine items fixed and nothing new broken (2026-12-07). Tasks 1-12 are done, one task per step below; Task 13 is the demo landed-cost input and its golden
  test against the real Uzbekistan pack. Task commits (on `main` after `c5adf02`):
  - Task 1 (sources): `c18acbb`, `58cd574`
  - Task 2 (Plan 1 gaps, part 1): `7dc6003`; Task 3 (part 2): `14ec51f`, `a765436`, `39ca681`
  - Task 4 (pack format): `8469812`, `88d7420`
  - Task 5 (exchange rates): `13d649d`, `8e602b5`
  - Task 6 (TR pack): `6e6ece0`; Task 7 (UZ pack): `6f05e4f`
  - Task 8 (HS codes, CHPL): `ce27812`
  - Task 9 (landed cost): `9561275`, `14fa8a3`
  - Task 10 (documents use packs and rates): `7a2f600`, `d77d2f3`
  - Task 11 (quotation): `78ed1b5`
  - Task 12 (skills): `e3ba965`
- **Plan 2 as it was planned (2026-12-06):**
  `docs/superpowers/plans/2026-12-06-caravan-plan-2-packs-and-landed-cost.md`. 13 tasks:
  - sources check (spec §14 items 4–7);
  - the Plan 1 gaps below;
  - the pack format, and the Türkiye and Uzbekistan packs;
  - exchange rates (TCMB, CBU, ECB);
  - HS codes and the CHPL;
  - landed cost and the quotation;
  - three skills: `hs-code`, `landed-cost`, `quotation`;
  - demo, walk-through and review.

  A synthetic test pack "ZZ" pins the arithmetic. Every golden figure was worked out with the Plan 1 engine
  before any code. An independent reviewer that did not write the plan recomputed them all: APPROVE WITH
  FIXES (1 Critical, 13 Important, 24 Minor). All were applied:
  - DDP now includes the import VAT;
  - `at_rule` never shows a partial sum;
  - the origin's national digits are never used for the destination's rate;
  - odd-length HS codes and overlapping pack rows are refused;
  - a quotation is read back like a proforma, and its number never lands on a proforma;
  - a rate file saved by hand must be the raw file;
  - freight and insurance can be shown separately, at cost.

  A second reviewer then checked only those edits and recomputed the new figures. All held. It found one
  more gap and nine smaller items, all now fixed. The gap: a DDP quote could be priced from a duty worked
  on a short customs value. A cost part marked incomplete now blocks the price, like a missing one.
- Design approved by the owner (2026-12-05): `docs/superpowers/specs/2026-12-05-caravan-design.md`.
- Plan 1 of 3 written and self-reviewed: `docs/superpowers/plans/2026-12-05-caravan-plan-1-foundation-and-documents.md`.
  It covers the runtime spike, engine core, the four export documents, `setup` and `export-documents`.
  Plans 2 (packs and cost) and 3 (market, buyer, feasibility, launch) are written once Plan 1 is done.
- Brand preview (draft mark, palette, README first screen, sample document): `docs/brand/caravan-brand-preview.html`.
- Plan 1 ran subagent-driven on branch `build/plan-1` (owner's choice, 2026-12-05) and is merged into
  `main`. Each task was built by one agent and checked by a separate reviewer agent; a final whole-branch
  review and its fixes followed. Tasks 1–12 are done (Task 12's walk-through is the owner's):
  - Task 1: runtime spike notes in `docs/spikes/2026-12-runtime.md`. Two owner steps are still open (below).
  - Task 2: manifests, MIT licence, `caravan-verifier` agent, clean-data scan with a pre-commit hook.
  - Tasks 3–6: money in minor units, Turkish/US number columns, Excel read and write, amount in words
    (EN/TR/RU), Incoterms 2020 seller costs with the sea-only warning.
  - Task 7: company profile with IBAN check; product import from Excel or CSV (header found below a title
    row, HS codes typed as numbers handled, Windows-1254 CSV read with a warning).
  - Task 8: document model, blocking checks, proforma numbering (a re-run returns the same number; a
    cancelled number is never reused).
  - Task 9: the four documents as print-ready A4 HTML and Excel, each read back and compared before it is
    kept; CLI commands `env`, `profile-check`, `import-products`, `doc build / revise / cancel /
    match-packing`. Checked in a browser at A4 width with long HS codes and large amounts: fits one page.
  - Task 10: fictional demo company in `plugins/caravan/examples/demo-company/` and golden-document tests.
    The demo names are "Kurmaca Ev Tekstili A.Ş." (seller) and "Xayoliy Savdo MChJ" (buyer); the first
    working names were dropped because similar real companies exist.
  - Task 11: skills `setup` and `export-documents` with references; six eval cases in
    `plugins/caravan/evals/`, parse-checked by `python tools/check_evals.py` (never run: $0 budget). The
    skills call the engine through `${CLAUDE_PLUGIN_ROOT}`, falling back to the folder two levels above
    the skill (whether the variable resolves is still an owner spike step).
- Final-review fix wave (F1-F10) done on `build/plan-1`: negative freight/insurance blocked; a changed `--final`
  re-run needs `doc revise` (content hash in counters.json); a packing list citing a proforma is preliminary;
  both files built under temporary names then moved (`E_FILE_LOCKED`); input types checked at load; control
  characters, oversized totals and unreadable workbooks blocked; `match-packing` compares the ref; a non-whole
  pieces per box warns; LF line endings; skill text corrected. A scoped re-review found all ten fixed.
- 195 engine tests pass (Windows only). The clean-data scan finds nothing. Nothing pushed or published.
- `claude plugin validate --strict --profile directory plugins/caravan` fails only with `ICON_MISSING`
  (expected until Plan 3) and lists both skills.
- The independent `caravan-verifier` (it built nothing) checked all of Plan 1 against the spec twice on
  2026-12-05, before and after the final-review fixes: **VERDICT: PASS** both times for everything an agent
  can check. Final run at 11624ba: 195 tests OK (the new tests fail on the pre-fix code), validate only
  `ICON_MISSING`, clean scan exit 0, `check_evals` exit 0, and each fix exercised through the CLI. It also
  built the demo documents from a folder with Turkish letters and a space: totals match the hand-checked
  values, no "Caravan" or owner name in any document, no owner paths, no real email addresses, no binaries.

### Plan 2 execution

- Task 1 done: sources research in docs/research/2026-12-plan-2-sources.md
- Task 2 done: stricter input and profile checks (Plan 1 gaps, part 1); `parse_decimal` and `text_field` are now public in docmodel.py
- Task 3 done: revisions tied to their document, fuller read-back, safer rebuilds (Plan 1 gaps, part 2); `Counter.revise(number, doc_id, content_hash)`, `LegalInvoice.currency` required, amount in words once per language
- Task 4 done: country pack format, loader and rate lookup (`packs.py`, `cmd_pack.py`, `cliutil.py`, `packs/FORMAT.md`, fixture pack `zz`); `_emit`/`_Blocked`/`_dicts` moved to `cliutil.py`, command groups register via `register(sub, common)`
- Task 5 done: exchange rates from TCMB, CBU and ECB with source, date and type (`fx.py`, `fetch.py`, `cmd_fx.py`, `data/sources.json`); `fx fetch`/`import`/`convert`, exact `Fraction` rates, no network in tests
- Task 6 done: Türkiye origin pack (`packs/tr`: `pack.json`, `texts.json`, `rules/export.md`, `rules/e-invoice.md`); GTİP is `build-locally` (no `codes.csv`; official file is 98 legacy `.xls` chapters, save as .xlsx first); KDV label, 180-day proceeds rule and e-invoice rule carry [TO CONFIRM] where Task 1 says so
- Task 7 done: Uzbekistan destination pack (`packs/uz`: `pack.json`, `rates.csv`, `fees.json`, `rules/import.md`); duty 20% or USD 2/kg at heading 6302 (higher of the two), excise 0 (reading, [TO CONFIRM]), VAT 12%, banded clearance fee in BRV (440,000 UZS, secondary source); weight basis and MFN status [TO CONFIRM]; no preferential rows (PTA does not cover chapter 63)
- Task 8 done: HS code checks, past classifications and the CHPL (`hscode.py`, `textfold.py`, `cmd_hs.py`, `data/chpl.json`); `hs check`/`suggest`/`record`; `textfold.fold` replaces Plan 1's private `_fold` (adds Uzbek o'/g'); `normalize` takes ASCII digits only and 2/4/6/8/10/12 lengths; CHPL ships 50 codes with string tiers ("3.A" etc.), codes and tiers only; owner item 9 (compare once with the EU PDF) still open
- Task 9 done: landed cost from EXW to the buyer's door (`landed.py`, `cmd_cost.py`, `data/chargeable.json`); `cost landed`/`cbm`/`chargeable`; golden `zz` figures met as worked by hand (landed 3106472, VAT 368746, DDP 3457218); a missing rate is null with its reason, dependants flagged `incomplete`; banded fees in BRV, minimum duty per kg on gross when the pack says neither (`W_MIN_WEIGHT_ASSUMED`); `landed.compute` is the contract Task 11 calls
- Task 10 done: documents use packs and rates (`docmodel.py`, `checks.py`, `cli.py`, `render_html.py`, `render_xlsx.py`, `readback.py`, `data/labels.json`); optional `conversion` (`to`, `rates_file`) prints the converted total with `rate_text`, source credit, rate type and date, read back in both files, `E_RATE_MISSING`/`W_RATE_DATE`; `end_use_clause` on a proforma (Task 11 adds the quotation); `W_CHPL` per line; the TR pack's KDV note under `for_e_invoice` on a Turkish seller's invoice data sheet (`W_PACK_TEXT_MISSING`, `W_RATE_STALE`); end-use clause wording still to be checked by a specialist
- Task 11 done: quotation priced from landed cost and margin (`pricing.py`, `cmd_cost.py`, `docmodel.py`, `checks.py`, `profile.py`, `cli.py`, `render_html.py`, `render_xlsx.py`, `data/labels.json`); `cost quote` writes the quotation input to `documents/` and the internal workings xlsx to `workings/` (never `documents/`); golden CIP/DDP/separate-costs figures met (units 1525/1103/1168, total 3413200, margin 17.99 %); `quotation` kind numbered `QT-` (`quotation_prefix`, `E_PROFILE_PREFIX`), read back and revisable; `costs_in_unit_prices` (`W_COSTS_IN_PRICES`, `E_COSTS_TWICE`), `lead_time`, `E_QUOTE_FIELD`, `W_DDP_TAX_ON_COST`, `W_MARGIN_SMALL`; re-running `cost quote` overwrites a filled quotation input
- Task 12 done: skills and docs for the new engine commands (`skills/hs-code`, `skills/landed-cost`, `skills/quotation`; `export-documents`, `setup` and the plugin README updated; six eval cases; `CONTRIBUTING.md` pack section and `.github/ISSUE_TEMPLATE/rate-correction.md`); rate files are saved byte for byte, never typed; eval cases parse-checked only (no paid run)
- Final-review fix wave done: `fx.load_table` refuses units <= 0, an unknown source and out-of-range numbers (shared by `fx convert`, `doc build`, `cost landed`); `W_HS_CODE_FORMAT` on a malformed line HS code; magnitude bounds on pack numbers and the margin; a failed restore in the workbook/page swap keeps the backup and names it; `pack lookup` normalizes the code and packs accept ASCII digits only; `landed.rule_parts` is the one source of a rule's cost parts; skill text; quotation title in capitals

## Closed: known gaps carried into Plan 2

Closed by Plan 2 Task 2 (`7dc6003`: profile text and input type checks) and Task 3 (`14ec51f`, `a765436`:
revisions tied to their document, fuller read-back, the terms line, the legal invoice currency, the
locked-file rebuild). None is open.

## What was verified, and what was not (Plan 2)

Verified (Windows 11, Python 3.13, 2026-12-07):
- 463 engine tests pass after the final-review fix wave (455 before it), including the golden landed-cost figures (`zz` pack: CIP 2799000, DDP 3457218, CPT
  2787000; quotes 1525 / 1103 / 1168, total 3413200) and the new demo test `tests/test_golden_landed_demo.py`
  (shown failing before `plugins/caravan/examples/demo-company/landed-input.json` existed, then passing);
- the demo test runs the real UZ pack with a synthetic CBU table and no network: CIP 2799000, a duty on every
  line (heading 6302 row, USD 2 per kg floor wins), clearance fees on every line, sources dated, VAT outside
  `landed`, a CIP quote and a DDP quote that price every line;
- `claude plugin validate --strict --profile directory plugins/caravan`: only `ICON_MISSING` (plus advice
  that the plugin README has no marketplace install line);
- clean-data scan exit 0; `check_evals` exit 0;
- each task passed its own reviewer.

Independent whole-branch review (diff `main..build/plan-2`, opus, read-only): **VERDICT PASS, ready with fixes**;
at that review all gates passed (455 tests, validate only `ICON_MISSING`, clean scan 0, `check_evals` 0). The
final-review fix wave fixed its findings; a scoped re-review of the fix range found all nine fixed and nothing new
broken, and the controller re-ran the gates on it: 463 tests OK, validate only `ICON_MISSING`, clean scan 0,
`check_evals` 0.

Not verified:
- no walk-through in Claude Code or Cowork;
- no rendered quotation or proforma opened in a browser or Excel by a person;
- no `claude plugin eval` (budget $0); eval cases are parse-checked only;
- `fx fetch` against the live TCMB, CBU and ECB endpoints is not run by any test (tests use saved fixtures);
- the skills used live, and the walk-through (the review read them, nobody ran them);
- an `.xlsx` opened in Excel or LibreOffice;
- the CHPL list compared with the EU PDF;
- the pack legal facts (the `[TO CONFIRM]` owner items);
- the RU and UZ labels, by a native speaker;
- the Python 3.9 floor (tests ran on the local Python only);
- the UZ and TR pack contents are our reading of the sources, with the `[TO CONFIRM]` items below;
- Python 3.9, Linux and macOS.

## What was verified, and what was not (Plan 1)

Verified by agents (Windows 11, Python 3.13):
- engine tests (195), golden demo documents, read-back of every document before it is kept;
- A4 fit of the HTML documents, measured in a browser at print width with stress values (Task 9);
- `claude plugin validate` (only `ICON_MISSING`), clean-data scan, eval parse check;
- Python 3.9: a static check only (39 files parse under the 3.9 grammar; no 3.10+ annotations or APIs
  from a short list). No 3.9 interpreter was run.

Not verified:
- Cowork, and plugin install in Claude Code from a local path (Task 1 owner steps), so also whether
  `${CLAUDE_PLUGIN_ROOT}` resolves in skills and which Python command a fresh machine has;
- the owner walk-through (Task 12 step 1): real use of the two skills, Excel opening the `.xlsx` without
  a repair prompt, print to PDF, the currency words by eye;
- eval cases: parse-checked only, never run ($0 budget), so skill triggering from Turkish prompts is untested;
- tests on Linux or macOS, and on a real Python 3.9;
- a real "file open in Excel" lock (simulated with a directory at the target path);
- the demo company names in the official registers (MERSİS, orginfo.uz).

## Decided with the owner

- Audience: Turkish SME exporters; general core plus country packs so it works beyond Türkiye.
- v1 = the deal chain: market research, buyer check, HS/GTİP, landed cost, quotation, export documents,
  feasibility, plus setup. v2 = collections, stock, executive briefing.
- Name: Caravan, "the export desk for Claude".
- Approach B: skills plus a Python standard-library engine; documents as print-ready HTML and Excel.
- Data plan: no Caravan server, works without keys, free Comtrade key optional, sources and dates on every rate.
- Branding and README: left to Claude (2026-12-05); calls listed in spec section 13.
- Spec approved: "Approve, write plan" (2026-12-05).

## Closed by Plan 3

- The Plan 1 minors moved to Plan 3 (counters lock, `numread` reading "1 2" as 12, Excel date cells,
  Strict-OOXML files, the pack's `languages`): Task 2.
- "Left for Plan 3" (WITS tariffs, Comtrade, sanctions lists, GLEIF, MASAK, `buyer-check`, `feasibility`, the
  mark and icon, README samples, repo extras, the marketplace install line): Tasks 3-14.

## Plan 2 review leftovers (can wait)

- private helpers used across modules (landed/pricing/cmd_cost/cmd_pack/profile) and small duplicates
  (`_half_up`, `_MODES`, two W_CHPL wordings in cmd_hs and checks);
- `Pack.alternatives` skips a preference regime whose rows are all longer than the line's code: fix before a pack
  ships preference rows that need a national code;
- `show_in` has no `incomplete` marker of its own;
- `cost quote` writes the workings xlsx before the quotation JSON (not a pair);
- a bad rate table is E_RATE_FILE_INVALID in `cost landed` and `fx convert` but E_INPUT_INVALID in `doc build`;
- owner decisions: a user pack in `<data>/packs/<cc>/` cannot override a shipped pack (FORMAT.md says so);
  `dest_code` is not cross-checked against the line's HS-6.

Done in Plan 3: the `cost quote` overwrite and the pack-author checks (Task 2); the redirect, time-limit and
XML-guard items of `fetch` (Task 3).
- Task 17c (Plan 4B): `pack new` (skeleton, all to_confirm, passes `pack check`; `--roles` alone works, C24) and `pack status`; null `currency` allowed only with `currency_status: "to_confirm"`; `packs/FORMAT.md` now documents national_lists (+ per-list texts), invoice_notes, declaration note, number_format, legacy_encoding, cisg, status, the origin keys, rates.csv status column. Reviewer pending.
- Task 19 (Plan 4B): skill text neutral (S1-S9, C6): the scan `test_no_country_in_skills` with the fixed `SKILL_ALLOWLIST` (only "Turkish" as the TR document language or "[TEYİT] in Turkish"); `buyer-check` now says the national lists come from the origin pack (no MASAK step; a seller with no pack names the list), README and plugin README fixed to match; pack facts moved to `packs/tr/rules/export.md` (GTİP archive) or made neutral examples; new skill `pack-builder` (+ `references/interview.md`) and `tests/test_golden_pack_builder.py` (G15). Generic origin mode is said plainly in `setup`, `export-documents` and `pack-builder`.
- Task 20a (Plan 4B): receivables base: `shipment link --id --doc` (`shipment.link_doc`), `Profile.home_currency` (validated, `E_PROFILE_INVALID`), new `receivables.py` (linked commercial invoices with a legal invoice only, terms parts with the shipment `default` that invoices inherit unless they have their own (C9), documents date, append-only `payments.jsonl` with `cancels` entries) and `cmd_pay.py` (`pay terms|documents|record`). Payment checks: `E_PAYMENT_CURRENCY`, `E_PAYMENT_INVALID`, `W_OVERPAID`, `W_PAYMENT_BEFORE_INVOICE` (never on a part due `before_shipment`, C14). 26 tests in `tests/test_receivables.py`. Reviewer pending. Next: Task 20b.
- Task 20b (Plan 4B): `pay status --shipment --as-of [--rates] [--shift] [--lang]`: ageing per part (buckets not_due, 1-30, 31-60, 61-90, over_90; "not known yet" while a due date lacks its documents or shipped date), short payments stay open with charges shown, overpaid parts show open 0 plus `overpaid_minor`, exposure in `receivables.home_currency` at `--rates` or `fx.latest_table(..., as_of)` (newest with `rate_date <= as_of`, C20; "not converted" with no table) with an optional `--shift` percent, and a read-back sheet in `<data>/workings/receivables-<shipment>-<as_of>`. New labels `rc_*` (en, tr, ru). 20 tests added to `tests/test_receivables.py` (46 in all). Reviewer pending. Next: Task 21.
- Task 21 (Plan 4B): export-proceeds deadline in `pay status`: `receivables.export_date` (export_cleared / border_crossed / invoice date, by the pack's `counted_from`, C26) and `receivables.proceeds` (nothing_recorded / not_known_yet / open / settled; `W_PROCEEDS_SOON` from 30 days before, `W_PROCEEDS_PASSED`, `[TO CONFIRM]` + `W_PACK_TO_CONFIRM`); a `proceeds` block per invoice in `pay status` and a sheet section; labels `rc_pr_*` (en, tr, ru). TR 2026-12-15 -> 2027-06-13, ZZ -> 2027-04-14. 17 tests in `tests/test_proceeds.py`. Reviewer pending. Next: Task 22.
- Task 22 (Plan 4B): correspondence drafts in any language: `drafts.py` (`facts` fact block of amount/date/number/text/code facts in shown forms from `data/draft_formats.json`, the origin pack's `number_format` or plain; `check` refuses a figure that is not a shown form, a currency symbol, a missing `DRAFT — NOT SENT` first line, and any confidential name or price; `leak_forms` is the one place the leak forms live, C19; `secrets` by audience, a figure the sale documents state is not a secret), `cmd_draft.py` (`draft facts|check`), skill `correspondence`. Kinds: offer_cover, proforma_cover, payment_reminder, shipment_advice, document_dispatch, supplier_follow_up (`lc_amendment` is Task 23b, C8). 30 tests in `tests/test_drafts.py`. Reviewer pending. Next: Task 23a.
- Task 23a (Plan 4B): LC record: `lc.read_record` (canonical decimals and ISO dates only; bank-style `USD 27.840,00`, `261220`, `+/-5 PCT`, text "ABOUT" are `E_LC_INVALID` naming the field; absent or null = not given; `about: true` gives tolerance 10), `lc.save_record`/`load_record` (`lc/terms.json`), `lc record --shipment --file`, `data/lc_articles.json` (UCP 600 by article, ISBP as ICC Publication 821 (2023); the ISBP paragraph number is still [TO CONFIRM]), `tests/test_lc.py` with hash-only copy guard (C15), fixture `tests/fixtures/global/lc/lc-demo.json`.
- Task 26m (Plan 4B): part A minors: (a) `FreightReply.asked_cargo` copied from the request record when the reply is recorded, so `cargo_changes` still warns `W_FREIGHT_CARGO_CHANGED` after a draft request is rebuilt (old reply files load, falling back to the request record); (b) `freight._finalize` passes over a cancelled FRQ number: `--new-number` takes the next free `...:k`, without it `E_REQUEST_CANCELLED`; (c) `rfq drop --shipment --line N` (`sourcing.drop_line`) removes a line no longer in the shipment from award.json (`E_AWARD_LINE_PRESENT` if still there), rewrites the landed input when every remaining line is awarded, `stale_issues` says "run rfq drop --line N"; sourcing and logistics skills updated. Tests in `test_plan4_final_fixes.py` (5 fail before, 1 guard).
- Task 25 (Plan 4B): sales-contract draft: `contract.py` (`cisg_line`: both packs record a contracting state and none is to-confirm -> applies, `--exclude-cisg` -> excluded, else `[TO CONFIRM]` + `W_PACK_TO_CONFIRM`; `contract_sheet`; refusals `E_CONTRACT_NOT_FINAL`, `E_CONTRACT_MISMATCH`), `cmd_contract.py` (`contract build --shipment --proforma [--lang en,ru] [--exclude-cisg] [--law] [--disputes] [--as-of]`, output `shipments/<id>/contract/contract_<number>`), labels `ct_*` and banner `draft_for_legal_review` in en/tr/ru, payment terms from `receivables.terms_for(.., None)` else the proforma text (C9); law and disputes always blank unless given (`W_CONTRACT_BLANK`; `W_CONTRACT_TERM_MISSING` for delivery/payment); `export-documents` skill and rules extended. No pack file touched (C23). Tests: `tests/test_contract.py`.
- Task 26 (Plan 4B): load planner: `loadplan.py` (`plan_line`: the box's better floor orientation, layers = (load height - pallet height) // box height, no mixed pallets; a box longer than the pallet both ways, taller than the load height, 0 boxes or no size is listed for that line only with its reason and is never counted as fitting; `fit`: better of two uniform grids, LDM road only, two high only with `--stack 2` and when two loaded pallets fit under the roof; `plan`; `sheet` with the banner and the note that a loader may fit more), `cmd_load.py` (`load plan --shipment --boxes --pallet 1200x800 --pallet-height --tare --max-height [--stack] [--equipment-file] [--lang] [--as-of]`, output `shipments/<id>/loadplan/loadplan`), `data/equipment.json` (Task 18 values, each with source and date read; the trailer's payload is `null` and its payload and second source stay `to_confirm`), labels `lp_*` in en/tr/ru (these entered the tree inside the Task 25 fix commit), `logistics` skill step 7 and rules extended. G8 holds: 16/20/16, 14 pallets, CBM 18.40, LDM 5.6, 4,038 kg, trailer 14 of 34, 20' 8 places (no), 40' 20 places. Tests: `tests/test_loadplan.py`.
- Task 23b (Plan 4B): LC pre-check: `lc.read_presentation`, `lc.check` (amount/currency, applicant and beneficiary, goods, invoice vs packing data, shipment date, presentation period and expiry, partial shipments, transport-document kind, insurance amount and cover start, documents held; each `discrepancy`/`passed`/`not_run`, cites from `lc_articles.json`; discrepancies counted per root cause, C13), `lc.sheet` (workings, read back), `lc.save_last` (`lc/last-check.json`), `lc check --shipment --presentation --as-of [--packing] [--lang]` in `cmd_lc` (loads the invoice from `Invoice.doc_path`, C28); words are "N discrepancies found" or "no discrepancy found in the checks Caravan ran" plus the not-run and not-checked lists (never "compliant"); `drafts.KINDS` gains `lc_amendment` (facts from `lc/terms.json` and `lc/last-check.json`, buyer audience, same reader binding and leak check, C8); skill `getting-paid` (+ reference) and the `correspondence` kinds table; labels `lc_*` (en, tr, ru). G4: clean set no discrepancy, planted set exactly 4 with and without `--packing`. Tests in `tests/test_lc.py` and `tests/test_drafts.py`. Reviewer pending. Next: Task 24.
- Task 27 (Plan 4B): price and margin history: `history.py` (`append`, `show`, `costs_file`, `write_costs`) and `cmd_history.py` (`history show [--buyer] [--sku]`); `cost quote` writes `workings/costs_<doc_id>.json` (per-unit `cost_minor`); `doc build --final [--cost-from DOC_ID]` and `doc revise` append one row per line of a final quotation, proforma or invoice to `workings/history.jsonl` under `FileLock` (append-only; a (number, sku) already present is skipped; a revision adds a `cancels` entry for each old row, C18); a failed append is `W_HISTORY_NOT_WRITTEN`, never a block; a missing or other-currency cost is null (never 0). Margin = `pricing._margin(line_total, qty x unit cost)`; the unit cost is rounded to a minor unit, so a line can differ by 0.01 point from the quote's own margin. G9: 15.00 % to 18.00 %, +3.00 points. `tests/test_pricing.py` write-order test now expects the costs file as a third JSON write. Open: the `deal-desk` skill does not exist yet (Task 24 not built), so the history trigger "fiyat geçmişi" / `history show` (C21) is not added; text is in `.superpowers/sdd/2026-12-17-kervan-plan-4b-global/task-27-report.md` for Task 24 to include. Reviewer pending.
- Task 28a (Plan 4B): agreement rule files and the BOM record: `packs.py` reads `agreements/<id>.json` in `pack check` (atoms `cc cth ctsh max_nom_percent min_rvc_percent wholly_obtained manual`, `any`/`all`, percents as text with `of` exw/fob, a source or `to_confirm` per row; an id outside `agreements` refused) and `packs.agreement_rules(pack, id)`; `origin_rules.py` (`Material`, `save_bom`/`load_bom`, values as text into `value_minor` ints, origin `originating|non_originating|unknown` as the user's record, `E_BOM_INVALID`) and `cmd_origin.py` (`origin bom --sku --file`); fixtures `tests/fixtures/packs/zy` and `tests/fixtures/global/boms/`; FORMAT.md documents the rule file. Evaluation and duty saved follow in 28b.
- Task 28b (Plan 4B): origin check: `origin_rules.evaluate` (atoms against the BOM; unknown origin counts against the rule; NOM percent one Fraction rounded once half-up; a percent atom whose `of` differs from `--basis` says cannot tell; `manual` always cannot tell; `any`/`all` combine), `rule_for` (longest HS prefix), `check` (no rule recorded says so, nothing inferred), `duty_saved` (that line's duty only, standard run less agreement-regime run; None when the regime has no row), `sheet` and `summary` (verdict is one of three phrases; 'originating' appears only in the column labelled 'origin as you recorded it'); `origin check --shipment --line --agreement --basis --price [--rates] [--as-of] [--lang]` writes `shipments/<id>/origin-check/<sku>.html|.xlsx` plus `<sku>.json` {result, as_of, words}. Open: `test_deals.test_deal_page_shows_origin_result` left to Task 24 (owner of test_deals.py); G10 BOMs are `tests/fixtures/global/origin/g10-bom-*.json` because `bom_a.json` (28a) has a third material.
- Task 29 (Plan 4B): product requirements by destination: `packs.REQ_HEADER/REQ_KINDS`, `Requirement` (`checked_on`/`source` empty only on a `to_confirm` row, C22), `packs.requirements(pack)`, `requirements.csv` validated in `pack check` and listed in FORMAT.md; `requirements.for_line` (every row whose code prefixes the HS), `requirements.build` and `requirements show --shipment ID [--as-of D] [--lang]` write `shipments/<id>/requirements.json` with the C21 summary `{result, as_of, words}` (results `recorded`, `partly_recorded`, `nothing_recorded`, `no_pack`; a row older than 12 months before `--as-of` is stale; `[TO CONFIRM]` rows marked; labels `rq_*`). `packs/uz/requirements.csv` has ONE row (HS 63 marking, state language, Latin letters for origin/maker/address, Resolution 148) status `to_confirm`; pack.json files entry added, version stays 2026-12-17 (already that day). Fixture `tests/fixtures/packs/zy/requirements.csv` (6302 label_language + marking); `tests/test_requirements.py`, `test_deals.test_deal_page_shows_requirements_result`. Never 'none' or 'nothing required'. Focused tests only, full suite not run.
- Task 24 (Plan 4B): deal page and pipeline: `deals.py` (`stage` from records only, `page`, `page_sheet`, `pipeline`, `pipeline_sheet`, `read_check` for the C21 summary `{result, as_of, words}` in `lc/last-check.json`, `origin-check/*.json`, `requirements.json`, `controls.json`; a missing file is "not run", one without the summary is `W_CHECK_UNREADABLE`) and `cmd_deal.py` (`deal page --shipment ID --as-of D`, `deal pipeline --as-of D`; sheets in `desk/`, no brand, no margin); skill `deal-desk` carries the history trigger from Task 27; `tests/test_deals.py` (14). Tasks 28b, 29 and 30 each add a test that `deal page` shows their check result. Full suite not run.
- Task 30 (Plan 4B): control-list import and first-pass screen, and the `rules-check` skill: `controls.import_list` (CSV `entry,hs_codes,keywords,note`, `;` separators, `<data>/controls/<slug>.json`, E_CONTROLS_INVALID), `lists`, `status(as_of)` (age against `--as-of`, C22), `screen` (HS prefix either way, folded whole-word keyword, CHPL as its own hit; results `possible_hit`/`no_hit`/`not_screened`; authority from the origin pack's `export_control`, `[TO CONFIRM]` shown never filled, generic 'your export-control authority'; `W_CONTROL_LIST_OLD` over 90 days) writing `shipments/<id>/controls.json` with the C21 summary `{result, as_of, words}`; `controls import|status|screen`; labels `ct_*`; `tests/fixtures/global/zz-control-list.csv` (invented); `tests/test_controls.py`, `test_deals.test_deal_page_shows_controls_result`. No list ships. Focused tests only, full suite not run.
- Task 31 (Plan 4B): purchase VAT log and refund data sheet: `vatrefund.py` (`record_purchase` to `<data>/purchases.jsonl`, append-only with `cancels`, under `FileLock`, E_PURCHASE_INVALID, W_VAT_ARITHMETIC; `prefill` from `award.json`; `build` = exports of a period by invoice date in the home currency (profile `home_currency`, else origin pack, C28; no rate = "not converted"), input VAT linked to them, the pack's checklist present/missing/not_applicable/not marked, a ceiling only if the pack has one; `sheet` = `workings/vat-refund-<period>`), `cmd_refund.py` (`refund purchase|prefill|build`), `vr_*` labels. Words: "input VAT recorded", never "refund due"; no pack rule = "nothing recorded in the <CC> pack" / "no <CC> pack installed". Caravan files nothing. Not yet run: full suite, validate, clean scan, verifier.
- Task 32 (Plan 4B): commitment tracker and the `state-refunds` skill: `commitments.py` (`add` with scheme key checked against the origin pack's schemes, free text in generic mode or with no scheme; `link` append-only `<id>.links.jsonl` under `FileLock` with `cancels`; `status(as_of)`: percent half-up, left, days left, exports after `--as-of` not yet counted, after the deadline listed not counted, other-currency export "not converted" without a table (never 0), quantities per product, inputs vs allowed; `W_COMMITMENT_DEADLINE` at `Scheme.warn_days` else 60 (C11), `W_INPUTS_OVER`, `W_NOT_CONVERTED`, `[TO CONFIRM]` + `W_PACK_TO_CONFIRM` for the TR entry; no pack scheme = "nothing recorded in the <CC> pack", no pack = "no <CC> pack installed"), `cmd_commit.py` (`commit add|link|import|status`, sheet `workings/commitment-<id>`), labels `cm_*` (en, tr, ru; they entered the tree inside the Task 31 fix commit d08b835), skill `state-refunds` (+ reference) covering Tasks 31 and 32. G14: 27.84 %, 7,216,000 left, 197 days. 17 tests in `tests/test_commitments.py`. No pack file touched (C23). Reviewer pending. Next: Task 33.
- Task 33 (Plan 4B): 14 eval cases (two per new skill, one each for the load plan and the contract; Turkish triggers inside them; parse-checked only, `check_evals` ok) and READMEs (sixteen skills, "for exporters in any country", Türkiye and Uzbekistan as example packs, still-out list), CHANGELOG Plan 4B section, CONTRIBUTING `pack new`. The README test count (1416) is left for Task 34.

- 2026-12-17 brand/caravan-logo: the pixel camel replaces the gate mark (build_mark.py, tests, SVGs, PNGs, docs); blind test to redo for the camel; merged into main 2026-12-18 (owner's OK).
- Logo kit (2026-12-17): `docs/brand/logo-guide.md` (colours, clear space, sizes, backgrounds, misuse) and `docs/brand/kit/` (camel alone, one-colour and reversed, favicon and web/app icons from the pixel-aligned cuts, board slides with mockups). Not checked: print colours, blind test for the camel, trademark search.
