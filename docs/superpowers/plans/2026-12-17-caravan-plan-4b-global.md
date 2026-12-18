# Caravan Plan 4B: global features — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Caravan works for an exporter in any country, and gains the global features:
- getting paid (receivables, the export-proceeds deadline, a letter-of-credit pre-check);
- money back from the state (VAT refund data, incentive and inward-processing commitments);
- rules before shipping (rules of origin, product requirements, a dual-use first pass);
- running the desk (deal page and pipeline, load planner, price and margin history, a sales-contract draft);
- correspondence drafts in any language, with every figure checked by the engine.

**Architecture:** first the engine and skills lose their Turkish assumptions (Tasks 16–19): every national fact
moves into the origin pack. A seller with no pack runs in generic origin mode. Then each feature is one engine
module, one `cmd_<group>.py`, and part A's sheet renderer with read-back. Country rules are pack data
(`texts.json`, `pack.json`, `requirements.csv`, `agreements/<id>.json`), never code. Six new skills call the
engine. `logistics` and `export-documents` are extended.

**Tech Stack:** Python ≥ 3.9, standard library only (`decimal`, `fractions`, `dataclasses`, `json`, `csv`,
`re`, `unittest`); Markdown skills; `claude plugin validate` (local, free).

**Spec:** `docs/superpowers/specs/2026-12-13-caravan-plan-4b-global-design.md` ("the addendum"). It adds to
`docs/superpowers/specs/2026-12-05-caravan-design.md` ("the design") and
`docs/superpowers/specs/2026-12-13-caravan-plan-4-sourcing-logistics-design.md` ("part A"). Executors read all
three. Where they disagree, the addendum wins.

## Where this plan sits

Part B of Plan 4. Part A (Tasks 1–15) is merged into `main` at `d12550d`; its code is the base, and its demo chain
feeds the golden cases. Task numbers continue from 16.

**Owner decisions (2026-12-13, addendum §11). Each binds where it is named:**

- **Q1, branch:** build on `build/plan-4b`, cut from `main` at `d12550d`, in the worktree
  `%USERPROFILE%\kervan\.worktrees\plan-4b-build`. Done.
- **Q2, languages:** correspondence drafts in **any** language, with every figure checked by the engine
  (Task 22). Documents, contracts and sheets stay **EN, TR and RU** (Tasks 25 and 33). A new document language
  comes later as a data task, checked by a native speaker.
- **Q3, CISG:** the contract names the CISG as applying when **both** packs record a contracting state. One flag
  excludes it. Otherwise the CISG line is `[TO CONFIRM]`. Caravan **never fills in the governing law or the
  court** (Task 25).
- **Q4, receivables:** only from **Caravan's own invoices** (commercial invoice inputs linked to a shipment) and
  the payments the user records. No ledger import (Tasks 20a, 20b).

**Owner rule (2026-12-13):** the engine stays country-neutral; national facts live only in packs. Türkiye stays
one pack among others, and no skill text is tied to Türkiye.

**Three minors parked from part A are folded in,** together in their own Task 26m:
- (a) a rebuilt draft freight request silences `W_FREIGHT_CARGO_CHANGED`;
- (b) `--new-number` after a cancelled first number;
- (c) a line removed by hand stays stale in `award.json`.

**Build order (C30).** Tasks run one at a time, in this order: 16a, 16b, 16c, 16d, 17a, 17b, 17c, 18, 19, 20a,
20b, 21, 22, 23a, 23b, 24, 25, 26, 26m, 27, 28a, 28b, 29, 30, 31, 32, 33, 34. The one exception is Task 18
(research, docs only), which may run beside Tasks 16 and 17. The other tasks share `cli.py`, `data/labels.json`,
`packs.py` and skill files, so two of them at once would collide. The suite is green at the end of every task.

**Pre-flight rulings applied (2026-12-17).** The controller accepted every ruling of the pre-flight scan. Each
lives in the text of the task it binds; this list is the index. (There is no C29.)
- C1: four more allowlist entries for the engine grep test (Spec conflicts 1; Task 16d).
- C2: `class="kdv"` → `class="origin-note"` and its CSS rule join the snapshot rename map (Task 16b).
- C3: the tests that break on `KdvNote` and the MASAK texts are in the Modify lists (Tasks 16a, 16b).
- C4: a `to_confirm` entry may omit its body; the `destination` block may be `to_confirm` (Tasks 17a, 17c).
- C5: TR `export_proceeds_deadline` drops `unit` and gains `counted_from` (Task 17b).
- C6: the skills grep test gets a fixed allowlist; pack facts leave the skill text (Task 19).
- C7: fixtures use currencies already in `currencies.json`; no fictional currency (Global Constraints; Tasks
  16a, 16c, 17b, 20a).
- C8: the `lc_amendment` draft kind moves from Task 22 to Task 23b.
- C9: `terms.json` gains a shipment `default`; the contract reads it (Tasks 20a, 25).
- C10: `duty_saved` is per line (`--line N`); G10 uses a one-line input (Task 28b; golden table).
- C11: `Scheme.warn_days` from the pack, else 60 (Tasks 17b, 32).
- C12: Task 34 copies the fixture packs, lists every chain step and uses the demo's TCMB quotes (Task 34).
- C13: LC discrepancies counted per root cause; G4 runs with and without `--packing` (Task 23b; golden table).
- C14: `W_PAYMENT_BEFORE_INVOICE` only for parts not due before shipment (Task 20a; Review Focus 2).
- C15: `test_no_ucp_text` keeps hashes or paraphrases, never ICC text (Task 23a; Global Constraints).
- C16: BOM values and `--price` in integer minor units; NOM % from `Fraction` (Tasks 28a, 28b).
- C17: `origin_rules.sheet` in the interface; the "originating" test checks the verdict field (Task 28b).
- C18: `history.append` never duplicates a row; a revision cancels the old one (Task 27).
- C19: one leak-forms function in `drafts.py`; one LC fixture; no mutable default (Tasks 22, 23a, 34).
- C20: `fx.latest_table` takes `as_of` (Task 20b; Global Constraints).
- C21: one check-summary shape; Tasks 28b, 29 and 30 test the deal page; the history trigger moves to Task 27
  (Tasks 24, 27, 28b, 29, 30).
- C22: `Requirement.checked_on` is optional; `requirements show` and `controls status` take `--as-of` (Tasks
  29, 30).
- C23: Task 17b alone writes the TR and UZ pack facts (Tasks 17b, 21, 25, 31, 32; Global Constraints).
- C24: `pack new` defaults, so spec G15's bare call works (Tasks 17c, 19).
- C25: the TR snapshot covers four outputs; the rename map grows only by listed renames (Tasks 16a, 16b).
- C26: G3's TR date holds only if Task 18 decides `export_date` (Tasks 18, 21; golden table).
- C27: two evals per new skill plus two for the extended skills (Task 33).
- C28: `detect_locale` → `detect_format`; `vatrefund.build` takes `home`; `cmd_lc` loads the invoice (Tasks
  16d, 31, 23b).
- C30: tasks run one at a time, except Task 18 (Build order, above).
- C31: Tasks 16, 17, 20, 23 and 28 are split; minors (a), (b), (c) go to Task 26m.

## Global Constraints

- Python 3.9 or newer, standard library only. No `pip install`, no compiled parts (design §8).
- UTF-8 for every file read and write; `sys.stdout.reconfigure(encoding="utf-8")` at CLI entry. Fold text with
  `textfold.fold`, never by locale.
- Money is integers in the smallest currency unit, BOM material values and typed prices included (C16). Rates, percents and shares are `Decimal` or `Fraction`, never
  `float`. Each figure is rounded once, half-up, where its task says. Splits use `money.allocate` (largest
  remainder).
- HS codes are strings. **A missing value is `null`, never 0.** Whatever depends on it says "not run", "not known
  yet" or "cannot tell", and names what is missing (addendum §4).
- **No country in the engine or the skill text** (addendum §1, §4). National names, lists, taxes, deadlines and
  formats come from packs. With no origin pack, the seller runs in **generic origin mode** (addendum §6.2):
  - rates come from ECB or an imported table;
  - there is no national code list;
  - the user names any national list;
  - proceeds, refunds and incentives say "nothing recorded".
- **"Nothing required" is never inferred from silence.** A pack with no row says "nothing recorded in the <CC>
  pack; check your rules".
- **No legal opinion.** No output says "compliant", "originating", "not controlled", "refund due" or "valid
  contract". The strongest words are those of addendum §4, and each comes with the list of what was not checked.
- **Caravan never sends, files, pays, collects, presents to a bank, or decides origin.** Drafts, contracts and
  refund data are files.
- **Licensed text:** UCP 600 and ISBP 821 are cited by article or paragraph number only, each with Caravan's own
  short words. No ICC model-contract text, no Incoterms text, no copied control list, no FTA annex text beyond a
  rule's short formula. Tests keep no such text either: a check against copying holds hashes of normalised
  short phrases or Caravan's own paraphrases (C15).
- **Confidentiality** (part A §7.3): margins, supplier prices, refund figures and workings stay in
  `<data>/workings/` or the shipment folder. They never go to `<data>/documents/` or into a buyer-facing draft.
  The deal page shows no margin.
- Errors block, warnings inform: CLI exit 2 with errors (nothing written), 0 otherwise, 1 on a crash.
- CLI groups live in `scripts/caravan/cmd_<group>.py` with `register(sub, common)`, called from `cli._parser()`.
  `_emit`, `_Blocked` and `_dicts` come from `cliutil.py`. A test that patches engine code calls
  `cli.main([...])` in-process; `tests/helpers.run_cli` starts a subprocess.
- Writes inside a shipment folder run under `shipment.locked(data_dir, sid)`. Global logs (`history.jsonl`,
  `purchases.jsonl`, commitments, controls) run under `lock.FileLock(<file>)`. Files are written with
  `io_utf8.atomic_write_json` / `atomic_write_set`.
- **Append-only logs** (`payments.jsonl`, `history.jsonl`, `purchases.jsonl`, commitment links) are corrected by
  a cancelling entry (`cancels: <id>`), as in `statuslog`.
- Every new sheet goes through `sheets.write` (read-back; a mismatch is `E_SHEET_READBACK` and leaves no file).
  Every new label is a `data/labels.json` key with `en`, `tr` and `ru` text.
- **No test depends on today's date.** Every command that compares dates takes `--as-of` (default today), status
  and staleness reports included (C22). Tests always pass it. A command that picks a saved rate table takes the
  newest with `rate_date <= --as-of`, never a later one (C20). Task 34 adds the golden tests to
  `tests/test_clock_shift.py`.
- **One owner per pack file (C23).** `packs/tr/texts.json`, `packs/tr/pack.json` and `packs/uz/pack.json` are
  written by Task 16 (key renames and the new seller-side keys) and Task 17b (every fact from Task 18's
  Decisions, `cisg` included). Later tasks only read them.
- **No network.** No new fetch code; tests never touch the network.
- No company data anywhere, fixtures included. Fixtures are invented and marked fictional. Country `ZZ` (origin)
  and `ZY` (destination) are user-assigned ISO codes, so they can never be a real country. A fixture's currency
  is one already in `data/currencies.json`; no fictional currency is ever added to product data (C7).
- $0 budget: no `claude plugin eval`, no paid calls. Eval cases are parse-checked only.
- Never hard-code the owner's paths; tests use `tempfile`. Update `progress.md` after every task.
- No push, no publish. Commits carry the placeholder author email. Before a commit, run
  `export CARAVAN_DENYLIST=$(echo "$CARAVAN_DENYLIST" | tr -d '"')`; never bypass the hook.
- Done = full suite passes + `claude plugin validate --strict --profile directory plugins/caravan` passes +
  `python tools/clean_scan.py` finds nothing + `python tools/check_evals.py` and `python tools/check_release.py`
  pass + `caravan-verifier` (which built nothing) says PASS.

## Review Focus

1. **An LC transcribed the way banks write it.** Cases: `USD 27.840,00`, a MT700 date `261220`, "+/-5 PCT",
   "ABOUT", a field left out. Expected: the LC record takes canonical decimals and ISO dates only, so each of
   these is `E_LC_INVALID` naming the field (never 2,784,000,00 and never a guessed century). `about: true` is
   the only way to say "about", and it gives the 10 % tolerance of Art. 30(a). A missing field makes its checks
   "not run". Owner: Task 23a (`test_bank_style_values_refused`); Task 23b runs the "not run" checks.
2. **A payment that does not fit its invoice:** a EUR payment on a USD invoice, more than the part's open amount,
   a part that does not exist, a date before the invoice. Expected:
   - a currency difference is `E_PAYMENT_CURRENCY` (never converted silently);
   - an unknown part is `E_PAYMENT_INVALID`;
   - an overpayment gives `W_OVERPAID`, then open 0 and "overpaid 25.00", never a negative open amount;
   - an early date gives `W_PAYMENT_BEFORE_INVOICE` only on a part not due `before_shipment` (and not a dated
     part due before the invoice). An advance paid before the invoice is the normal case and gives no warning:
     G2's advance, paid 2026-12-08 on the invoice of 2026-12-10, stays silent (C14).
   Owner: Task 20a (`test_payment_misfits`, `test_advance_before_invoice_no_warning`); Task 20b
   (`test_overpaid_open_zero`).
3. **A draft whose figures are written another way:** "$19,488", "19.488,00" in an English draft, "USD 19488",
   "17 Dec 2026" in a Russian draft. Expected: only the exact shown forms in the fact block pass, so each of these
   is `E_DRAFT_FIGURE` naming the token. A currency symbol is refused with "write the code (USD)". Spaces,
   no-break spaces and narrow no-break spaces count as the same space. Owner: Task 22
   (`test_other_forms_refused`).
4. **A box that cannot go on the pallet:** a box longer than the pallet both ways, a box taller than the load
   height, 0 boxes, a missing size. Expected: "does not fit on a pallet: line N (why)", or "not planned: size
   missing", for that line only. Never a division by zero or 0 pallets counted as fitting. Owner: Task 26
   (`test_unplaceable_boxes`).
5. **A pack hand-written by the pack builder with the usual slips:** `"value": 180` as a JSON number, a date
   `13.12.2026`, `"status": "tbc"`, `"counted_from": "shipment"`, a key misspelt (`invoice_note`). Expected:
   `pack check` gives `E_PACK_INVALID` naming the file, the key and the allowed values. An unknown key in a
   texts entry that holds a known origin key is refused, not ignored, so the TR pack's old `unit` key goes
   (C5). Owner: Task 17b (`test_builder_slips`); Task 17a refuses the bad `status`.

---

## File structure

```
plugins/caravan/
  scripts/caravan/
    seller.py          the origin side: seller country, origin pack, national lists, invoice notes (Tasks 16a, 16b)
    receivables.py     terms, payments log, receivables and FX exposure, proceeds deadline (Tasks 20a, 20b, 21)
    drafts.py          fact blocks, the draft check, the leak forms (Task 22; lc_amendment in 23b)
    lc.py              LC record (Task 23a) and pre-check (Task 23b)
    deals.py           deal page, pipeline, derived stage, check summaries (Task 24)
    contract.py        sales-contract draft sheet (Task 25)
    loadplan.py        pallet and container planner (Task 26)
    history.py         price and margin history (Task 27)
    origin_rules.py    BOMs (Task 28a); origin check, duty saved, sheet (Task 28b)
    requirements.py    product requirements by destination (Task 29)
    controls.py        control-list import and screen (Task 30)
    vatrefund.py       purchase VAT log and refund data (Task 31)
    commitments.py     incentive and inward-processing commitments (Task 32)
    cmd_pay.py cmd_draft.py cmd_lc.py cmd_deal.py cmd_contract.py cmd_load.py cmd_history.py
    cmd_origin.py cmd_requirements.py cmd_controls.py cmd_refund.py cmd_commit.py
    buyer.py cmd_buyer.py report.py feasibility.py docextras.py readback.py render_html.py render_xlsx.py
    checks.py packs.py cmd_pack.py fx.py cmd_fx.py numread.py products.py profile.py shipment.py
    cmd_shipment.py freight.py sourcing.py cmd_rfq.py cmd_cost.py cli.py landed.py      (modified)
    data/labels.json data/report_texts.json data/sources.json                           (modified)
    data/equipment.json data/lc_articles.json data/draft_formats.json                   (new)
  packs/FORMAT.md packs/tr/* packs/uz/pack.json      (modified: Tasks 16 and 17b only, C23)
  packs/tr/rules/*.md packs/uz/rules/*.md            (prose moved out of skill text: Task 19, C6)
  packs/uz/requirements.csv                          (Task 29, only if Task 18 found rows)
  skills/pack-builder/ correspondence/ getting-paid/ state-refunds/ rules-check/ deal-desk/   (new)
  skills/*/SKILL.md and references                                                     (neutral text)
  examples/demo-company/payments/ lc/ loadplan/ history/                               (invented)
  evals/<new cases>/
docs/research/2026-12-plan-4b-sources.md
tests/test_neutrality.py test_seller.py test_fx_csv.py test_pack_v2.py test_receivables.py test_proceeds.py
      test_drafts.py test_lc.py test_deals.py test_contract.py test_loadplan.py test_history.py
      test_origin_rules.py test_requirements.py test_controls.py test_vatrefund.py test_commitments.py
      test_golden_pack_builder.py test_golden_global_chain.py
tests/fixtures/packs/zz/ (exists as a destination; Task 17b adds the origin role) tests/fixtures/packs/zy/
      (destination) tests/fixtures/neutrality/
tests/fixtures/global/ (LC, payments, BOMs, origin, control list, purchases, commitment, equipment)
```

**Run all tests:** `python -m unittest discover -s tests -t . -v` (from the repo root).

### The golden cases (addendum §9, every figure worked by hand)

The demo deal is part A's `DEMO-1`, with the demo legal invoice linked: number `GIB2026000000123`, dated
2026-12-10, total **27,840.00 USD** (2,784,000 minor). Line totals are 14,280.00, 6,960.00 and 5,430.00; freight
1,050.00, insurance 120.00. For the `ZZ` seller, Task 34 gives the invoice the neutral number `ZZ-INV-2026-0001`.

| Case | Inputs | Result |
|---|---|---|
| G2 | terms 30/70: before shipment / against documents; advance paid 2026-12-08; documents 2026-12-17; as-of 2027-01-20; synthetic TCMB table USD 42.5000 TRY; home TRY | advance **8,352.00**, balance **19,488.00**; balance **34 days late**, bucket 31–60; exposure **828,240.00 TRY**; `--shift 5` ±**41,412.00**; balance paid 19,463.00 → **25.00 open** |
| G3 | export cleared 2026-12-15 | TR 180 days → **2027-06-13**, warns from **2027-05-14**, only if Task 18 decides `counted_from` = `export_date`; otherwise the owner re-approves the TR figure before Task 21 (C26). ZZ 120 → **2027-04-14**; no entry → "nothing recorded" |
| G4 | LC 27,840.00 USD, latest shipment 2026-12-20, expiry 2027-01-15, 21 days, CIP Tashkent, partial not allowed, insurance 110 % | clean set (CMR 2026-12-15, presented 2027-01-04, cover 30,624.00): **no discrepancy**. Planted set (CMR 2026-12-22, presented 2027-01-14, last day 2027-01-12; cover 28,000.00; another applicant name): **exactly 4**, with or without `--packing`; one root cause is counted once (C13) |
| G5 | RU reminder for the balance | "19 488,00 USD", "17.12.2026" pass; "19 848,00" → `E_DRAFT_FIGURE`; "571,20" (supplier A's TRY price) → `E_DRAFT_LEAK` |
| G7 | as-of 2026-12-16; status log `departed` 2026-12-15; advance paid; documents date 2026-12-17 | stage **shipped**, open **19,488.00 USD**, next due **2026-12-17** |
| G8 | boxes 600×400×400 (120), 600×400×300 (40), 500×400×400 (50); EUR pallet 1200×800, 144 mm, tare 25 kg, max height 1,800 mm | 16 / 20 / 16 per pallet → **8 + 2 + 4 = 14** pallets; CBM **18.40**; LDM **5.6**; **4,038 kg**; trailer 13,600×2,450 **14 of 34**, fits; 20' **8 places**, does not fit; 40' **20 places**, fits |
| G9 | BL-200220 at 15.00 USD, cost 12.75 (June) then 12.30 (December) | margin **15.00 % → 18.00 %**, +3.00 points |
| G10 | ZZ-FTA, 6302: CTH or NOM ≤ 40 % of EXW; EXW 9.05 | BOM A (yarn 5205, 2.10): CTH met, NOM **23.20 %** → meets; BOM B (towels 6302, 4.80): NOM **53.04 %** → does not; duty saved on one line of customs value 5,430.00 at 12 % → 0 % (a one-line input, `--line 1`): **651.60 USD** (C10) |
| G13 | purchases 400,000.00 + 40,000.00 VAT; 150,000.00 + 30,000.00 VAT (TRY) | input VAT recorded **70,000.00 TRY** |
| G14 | commitment 100,000.00 USD by 2027-06-30; demo invoice linked; as-of 2026-12-15 | **27.84 %** done, **72,160.00** left, **197 days** |

The worked steps behind G8: BL fits 2×2 per layer and 4 layers (144 + 4×400 = 1,744 ≤ 1,800); TC fits 5 layers
(144 + 5×300 = 1,644). For TS, 2×2 beats 3×1, giving 16. CBM is the boxes' own volume (11.52 + 2.88 + 4.00). The
trailer's better grid is 800 mm along the length: 17 × 2 = 34 places, so 14 pallets take 7 rows × 0.8 m = 5.6 LDM.
The weight is 3,688 kg gross plus 14 × 25 kg tare.

### Spec conflicts resolved in this plan

1. **G1's grep vs E10 and the languages.** The addendum keeps the TCMB, CBU and ECB rate adapters (E10). It also
   keeps documents in Turkish (E13), and "Turkish" names that language. So the neutrality test has a short,
   fixed allowlist, each entry with its reason:
   - `tcmb` in `fx.py`, `cmd_fx.py`, `packs.py` and `data/sources.json` (a rate-source adapter, like `ecb`);
   - "Turkish" in `words.py`, `msg.py`, `labels.py`, `textfold.py`, `translit.py` and `countries.py` (the
     language or the name folding addendum §7 keeps);
   - lower-case `masak` in `buyer.py`, `cmd_buyer.py`, `report.py` and `feasibility.py` (the legacy alias and
     old files, addendum §10);
   - the `tr` values of `labels.json` and `report_texts.json` for KDV and GTİP, which are the Turkish words for
     VAT and HS code;
   - "Türkiye" in `countries.py` (input-name folding, spec §7 "Kept") (C1);
   - "Turkish" in `data/currencies.json` (the currency's name, "Turkish lira") (C1);
   - "Türkiye" and "TCMB" in `data/sources.json` (the rate source's credit) (C1);
   - "e-Fatura" in the `tr` value of `data/labels.json` `for_e_invoice` (the Turkish word) (C1).
   Every other hit is fixed (Task 16d writes the test last, after 16a–16c).
2. **`buyer national --list <key>`** (E4) vs today's `--list <name>`. `--list` takes a key of the origin pack's
   `national_lists`; in generic mode it takes the list's name, as today.
3. **FTA rules "in `agreements/<name>.json`"** vs the existing `agreements` list in `pack.json`. A rule file is
   `agreements/<id>.json`, where `<id>` is an `agreements` entry of the same pack.
4. **"`invoice_notes`: a list of text keys".** It is one `texts.json` entry holding the notes themselves
   (`notes: [{key, text, code}]`), so each note keeps one source.
5. **G7 stage "shipped" with the documents date already recorded.** A recorded documents date counts toward the
   stage only on or before `--as-of`. G7 runs on 2026-12-16.
6. **G11 "nothing recorded in the UZ pack".** If Task 18 sources a UZ requirement for chapter 63, the "nothing
   recorded" case uses HS 850440 instead.
7. **TR texts are migrated in Task 16, not Task 17.** The engine's new lookups and the TR keys must change
   together, or the suite breaks between tasks. Task 17b adds the remaining origin keys and writes every TR and
   UZ fact from Task 18, `cisg` included; Tasks 21, 25, 31 and 32 only read the packs (C23).
8. **G2's advance comes before the invoice** (paid 2026-12-08, invoice 2026-12-10). That is normal, so
   `W_PAYMENT_BEFORE_INVOICE` never fires on a part due `before_shipment` (C14, Task 20a).
9. **Spec G15 calls `pack new ke --roles origin` with no other flag.** `--name`, `--currency` and `--lang` have
   defaults (C24, Task 17c).

---

### Task 16a: Seller side and national lists (E1–E6), with the TR snapshot

**Files:**
- Create: `scripts/caravan/seller.py`, `tests/test_seller.py`, `tests/fixtures/neutrality/tr_before/` (Step 0).
- Modify: `buyer.py`, `cmd_buyer.py`, `report.py`, `feasibility.py`, `packs.py` (`_parse_texts`: `national_lists`),
  `data/report_texts.json`, `packs/tr/texts.json` (add `national_lists`; a key change only, C23), and the tests
  that name `masak` texts, files or codes: `test_buyer.py`, `test_cmd_buyer.py`, `test_feasibility.py`,
  `test_report.py`, `test_turkish_reports.py` (asserts "MASAK ve Resmî Gazete kontrolünüz"),
  `test_golden_demo_chain.py` and `test_odd_json.py` (`buyer masak`, `masak.json`) (C3).

**Interfaces:**
- Consumes: `buyer._seller_country`, `packs.load_pack`/`_parse_texts`, `report.HAND_KEYS` (today already
  `("masak", "national")`).
- Produces:
  ```
  seller.country(data_dir) -> Tuple[Optional[str], Optional[str]]      # moved from buyer._seller_country; a
                                                                        # [A-Z]{2} text is kept as is (ZZ included)
  seller.origin_pack(data_dir, roots=None) -> Optional[packs.Pack]      # None = generic origin mode; PackError ->
                                                                        # callers raise E_PACK_INVALID
  @dataclass NationalList: key: str; name: Dict[str, str]; links: List[str]; text: Dict[str, str];
                           to_confirm: bool
  seller.national_lists(pack: Optional[Pack]) -> List[NationalList]     # [] in generic mode
  seller.find_list(pack, key_or_name: str) -> Optional[NationalList]    # by key, then by folded name
  report.HAND_KEYS = ("masak", "national")                              # unchanged; "masak" = reports written
                                                                        # before Plan 4B
  feasibility.LISTS = ("un", "ofac", "eu", "uk", "national")
  CLI: buyer national NAME --list <key>     # a key of the origin pack's national_lists; in generic mode the
                                            # list's name, as today (spec conflict 2)
       buyer masak NAME                     # alias: national --list masak, records into national.json
  ```
- Pack key read here, validated in `packs._parse_texts` (`E_PACK_INVALID` naming the key):
  `national_lists`: `{lists: [{key, name: {lang: text}, links: [url], text: {lang: text}}], source, checked_on}`.

- [ ] **Step 0: Snapshot the TR outputs before any change (C25).** With today's code, build into
  `tests/fixtures/neutrality/tr_before/`:
  - the invoice-data HTML of `helpers.demo_doc(kind="invoice_data")` for the demo profile (country TR);
  - the proforma HTML of the demo proforma;
  - the `cost landed` JSON of the demo landed input;
  - the buyer report JSON for a TR seller from `tests/test_buyer.py`'s fixture, with one `buyer masak` check.

  Commit: `Neutrality: snapshot of TR outputs before Plan 4B`.
- [ ] **Step 1: Write the failing tests.**
  - `test_seller.test_zz_list_from_pack`: a temp pack ZZ (currency already in `currencies.json`, C7) with list
    `zz-assets` ("ZZ asset list"). `buyer national NAME --list zz-assets` records it, and the statement and links
    come from the pack.
  - `test_seller.test_unknown_seller_names_list`: no profile country. The report's gap is
    `msg_national_missing`, and no text says MASAK.
  - `test_seller.test_masak_alias_and_old_file`: `buyer masak` still records. An old `masak.json` is read as the
    TR pack's `masak` list, and the report says the pack's list name.
  - `test_seller.test_tr_buyer_report_renamed`: the Step 0 buyer report, after this rename map, equals today's
    output: `list_status.masak` → `list_status.national`; codes `W_MASAK_*` → `W_NATIONAL_*`; and any other key,
    file or code rename, each listed in the commit message (C25). Displayed text stays equal. It fails before
    the change, because today's output still holds `masak`.
  - Guard, passing before and after (it keeps old data working): `test_seller.test_old_report_masak_key`, a
    stored buyer report with `list_status.masak` still passes the feasibility buyer gate.
- [ ] **Step 2: Run; the four new tests fail.** `python -m unittest tests.test_seller -v`
- [ ] **Step 3: Implement.**
  - TR pack: add `national_lists` with the key `masak`, its name in en and tr (today's `masak_source` wording
    without ", checked by hand") and today's two links.
  - `report_texts.json`: the `masak_*` keys become `national_*` texts with `{list}`. The profile-unread messages
    say Caravan cannot tell which national list applies.
  - Old records stay readable:
    - `masak.json` is read as the list `masak`;
    - `buyer masak` runs `national --list masak`, which records into `national.json`;
    - `report.check` accepts `national` or the legacy `masak`.
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Engine neutrality: national lists from the origin pack` (body: the rename map).

### Task 16b: Origin invoice notes and the declaration note (E7–E9, P1)

**Files:**
- Create: `tests/test_neutrality.py` (`test_tr_outputs_unchanged`).
- Modify: `readback.py`, `docextras.py`, `render_html.py`, `render_xlsx.py`, `checks.py`, `seller.py`, `packs.py`
  (`_parse_texts`: `invoice_notes`, `export_declaration_note`, `legal_invoice_rule`), `cli.py`,
  `packs/tr/texts.json` (key renames only, C23), `tests/test_seller.py`, and the tests that name the old keys or
  `KdvNote`: `test_render_readback.py` (imports `KdvNote`, C3), `test_pack_tr.py`, `test_golden_demo.py`,
  `test_cli.py`.

**Interfaces:**
- Consumes: Task 16a's `seller.origin_pack`; `docextras.kdv_note`; `readback.KdvNote`.
- Produces:
  ```
  @dataclass readback.OriginNote: key: str; text: str; code: Optional[str]   # replaces readback.KdvNote
  seller.invoice_notes(pack, on: date) -> Tuple[List[OriginNote], List[Issue]]
  seller.declaration_note(pack, lang: str) -> Optional[str]
  docextras.origin_notes(doc, profile, data: Path) -> Tuple[List[OriginNote], List[Issue]]  # replaces kdv_note
  ```
- Pack keys read here, validated in `packs._parse_texts` (`E_PACK_INVALID` naming the key):
  - `invoice_notes`: `{notes: [{key, text: {lang: text}, code?}], source, checked_on}`;
  - `export_declaration_note`: `{text: {lang: text}, source, checked_on}`;
  - `legal_invoice_rule`: the shape of today's `e_invoice_rule`.

- [ ] **Step 1: Write the failing tests.**
  - `test_seller.test_invoice_note_any_origin`: a ZZ seller's invoice-data sheet prints the ZZ note and code, in
    the pack's first language.
  - `test_seller.test_no_note_in_generic_mode`.
  - `test_seller.test_declaration_note_from_pack`: `W_COSTS_IN_PRICES` text names no country and appends the
    pack's note.
  - `test_neutrality.test_tr_outputs_unchanged`: all four Step 0 outputs, after this rename map, equal today's
    outputs, and nothing else differs:
    - data-k `kdv-text` → `origin-note-1`, `kdv-code` → `origin-note-code-1`;
    - `class="kdv"` → `class="origin-note"`, and the CSS rule `.kdv` → `.origin-note` (C2);
    - Task 16a's map (`list_status.masak` → `list_status.national`, `W_MASAK_*` → `W_NATIONAL_*`);
    - any other key, file or code rename, each listed in the commit message (C25). Displayed text stays equal.

    It fails before the change, because today's invoice-data HTML still says `kdv-text`.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_seller tests.test_neutrality -v`
- [ ] **Step 3: Implement.**
  - TR pack:
    - `kdv_export_exemption` becomes `invoice_notes` with one note `export_exemption` (text `tr`, code "301");
    - `e_invoice_rule` becomes `legal_invoice_rule`;
    - add `export_declaration_note` (today's checks.py:169 wording).
  - `render_html` / `render_xlsx` print each note in order, with keys `origin-note-<n>` and
    `origin-note-code-<n>`, in a block of class `origin-note`. The block title stays `for_e_invoice`.
- [ ] **Step 4: Run the full suite; it passes.** The snapshot test passes with only the rename map.
- [ ] **Step 5: Commit** `Engine neutrality: origin invoice notes from the pack` (body: the rename map).

### Task 16c: `fx import-csv` and rate credits (E10)

**Files:**
- Create: `tests/test_fx_csv.py`.
- Modify: `fx.py`, `cmd_fx.py`, `packs.py` (`FX_SOURCES`), `landed.py`, `docextras.py`, `data/sources.json`,
  `data/labels.json`, and any existing test that asserts the `fx fetch` choices or the help text
  (`test_fx.py`, `test_cli.py`).

**Interfaces:**
- Consumes: `fx.RateTable`/`convert`/`save_table`/`load_table`; `landed._credits`; `docextras.conversion`.
- Produces:
  ```
  packs.FX_SOURCES = ("tcmb", "cbu", "ecb", "file")
  fx.RateTable.credit: Optional[str] = None                             # new last field, saved and loaded
  fx.parse_csv(data: bytes, base: str, retrieved_at: Optional[str] = None) -> RateTable     # source "file"
  fx.credit_of(table: RateTable) -> str                                 # table.credit, else sources.json credit
  fx.FETCHABLE: Tuple[str, ...]                                         # sources with a url (not "file")
  CLI: fx import-csv FILE --base CCY
  ```

- [ ] **Step 1: Write the failing tests** (`tests/test_fx_csv.py`):
  - a CSV `date,currency,rate,units,source` with `--base GBP` (a currency already in `currencies.json`, C7) gives
    a table with source `file` and credit "Rates imported from <url>";
  - `fx convert` works with it;
  - two dates in one file, a number written `42,50` and a unit of 0 are each `E_RATE_FILE_INVALID`;
  - `fx fetch file` is refused by argparse.
  - Guard, passing before and after: an old saved table with no `credit` field still loads.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_fx_csv -v`
- [ ] **Step 3: Implement.**
  - `landed._credits()` and `docextras.conversion` use `fx.credit_of`. `labels.json` gains `fx_imported`. The
    rate type of a file table is `"imported"`.
  - `cmd_fx`: add `fx import-csv FILE --base CCY`; `fetch`/`import` choices become `fx.FETCHABLE`; the help text
    names no source.
- [ ] **Step 4: Run the full suite; it passes.** `test_tr_outputs_unchanged` still passes.
- [ ] **Step 5: Commit** `Engine neutrality: imported rate tables with their credit`.

### Task 16d: Number formats, legacy encoding (E11–E12) and the engine grep test

**Files:**
- Modify: `numread.py`, `products.py`, `packs.py` (`Pack.number_format`, `Pack.legacy_encoding`), `cli.py`
  (`import-products`), `packs/tr/pack.json` (the two new keys only, C23), `tests/test_neutrality.py`,
  `tests/test_numread.py`, `tests/test_products.py`, and any engine file the grep test names.

**Interfaces:**
- Consumes: `numread.read_number_column`/`AmbiguousColumn`/`detect_locale`; Task 16a's `seller.origin_pack`.
- Produces:
  ```
  numread.FORMATS = ("comma_dot", "dot_comma", "space_comma", "apostrophe_dot", "indian")
  numread.detect_format(texts, prefer: Optional[str] = None) -> str     # replaces detect_locale ("tr"/"us");
                                                                        # a FORMATS name or "plain" (C28)
  numread.read_number_column(cells, prefer: Optional[str] = None) -> List[Optional[Decimal]]
  products.import_products(path, sheet=None, mapping=None, number_format=None, legacy_encoding=None)
  Pack.number_format: Optional[str] = None; Pack.legacy_encoding: Optional[str] = None      # pack.json, optional
  ```
  In `pack.json`: `number_format` (one of `numread.FORMATS`) and `legacy_encoding` (a Python codec name that
  `codecs.lookup` accepts).

- [ ] **Step 1: Write the failing tests.**
  - `test_numread` additions:
    - "1 234,56" → `space_comma`; "1'234.56" → `apostrophe_dot`; "1,23,456.78" → `indian`;
    - "1.234" alone is `AmbiguousColumn`, `prefer="dot_comma"` → 1234, `prefer="comma_dot"` → 1.234;
    - mixed evidence stays `AmbiguousColumn` whatever `prefer` says;
    - existing assertions renamed: the import `detect_locale` → `detect_format`, `"tr"` → `"dot_comma"`,
      `"us"` → `"comma_dot"` (C28).
  - `test_products`:
    - a cp1251 CSV imports when the origin pack says `legacy_encoding: "cp1251"`, with `W_CSV_ENCODING` naming
      the codec;
    - with no pack, it is `E_CSV_ENCODING` asking for "CSV UTF-8";
    - a TR seller still reads cp1254, unchanged.
  - `test_neutrality.test_no_country_in_engine`. It scans `scripts/caravan/**/*.py` and the `en`/`ru` values of
    `data/*.json` (and `tr` values, except KDV and GTİP).
    - Tokens: case-sensitive `MASAK`, `KDV`, `GİB`, `GIB`, `TCMB`, `Türkiye`, `Turkish`, `Resmî Gazete`,
      `Resmi Gazete`, `e-Fatura`; case-insensitive whole-word `kdv`, `masak`, `tcmb`.
    - Allowlist: exactly the eight groups in "Spec conflicts resolved" (1), each as `(path, token, reason)` (C1).
    - A hit outside the allowlist fails and names the file and line. It fails before the change on `numread.py`
      and `products.py`. The grep test is written last, so it is never red across commits (C31).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_numread tests.test_products tests.test_neutrality -v`
- [ ] **Step 3: Implement.**
  - TR `pack.json` gets `"number_format": "dot_comma"` and `"legacy_encoding": "cp1254"`.
  - `cli import-products` passes the origin pack's `number_format` and `legacy_encoding`.
  - Every other grep hit is fixed.
- [ ] **Step 4: Run the full suite; it passes.** `test_tr_outputs_unchanged` still passes.
- [ ] **Step 5: Commit** `Engine neutrality: number formats, legacy encoding, grep test`.

### Task 17a: `status: "to_confirm"` on every pack entry

**Files:**
- Create: `tests/test_pack_v2.py`.
- Modify: `packs.py`, `landed.py`, `feasibility.py`.

**Interfaces:**
- Consumes: Task 16's keys and validators; `packs.RATES_HEADER`, `validate_pack`, `entry_check`;
  `landed.compute`; `feasibility.UNDERSTATED`.
- Produces:
  ```
  packs.STATUS = ("to_confirm",)
  packs.is_to_confirm(entry) -> bool              # a dict with "status": "to_confirm", or a RateRow/Fee with status
  packs.confirm_issue(pack: Pack, where: str) -> Issue                     # W_PACK_TO_CONFIRM, names pack and key
  RateRow.status: Optional[str] = None; Fee.status: Optional[str] = None; BaseAmount.status: Optional[str] = None
  ```
  - `status` may be `"to_confirm"` on:
    - every `texts.json` entry and every `pack.json` `files` entry;
    - `agreements`, `origin_documents`, `base_amounts` and the `destination` block (C4);
    - each `fees.json` fee;
    - each `rates.csv` row, through an optional last column `status` (the header is `RATES_HEADER` or
      `RATES_HEADER + ["status"]`).
  - With `to_confirm`, `source` and `checked_on` may be `null`, and the entry may omit its body (`text`,
    `value`): `pack check` checks the body only when `status` is absent (C4). Under a `to_confirm` `destination`
    block, `customs_value_basis` may be `null` (C4). Without `status`, `source` and `checked_on` are required:
    "a value with no source is refused" (G15).
  - Any other `status` value is `E_PACK_INVALID` naming the file, the key and the allowed values.
  - A `to_confirm` value is printed with `[TO CONFIRM]` wherever it shows. `landed` adds `W_PACK_TO_CONFIRM` for
    each such rate row, fee or base amount it uses. `feasibility.UNDERSTATED` gains `W_PACK_TO_CONFIRM`, so the
    cost gate cannot pass on it.

- [ ] **Step 1: Write the failing tests** (`tests/test_pack_v2.py`).
  - `test_to_confirm_without_source_allowed`.
  - `test_confirmed_without_source_refused`: `E_PACK_INVALID`, and the message names `"status": "to_confirm"` as
    the way to leave a value unsourced (today's message does not).
  - `test_to_confirm_body_may_be_omitted` and `test_destination_block_to_confirm` (C4).
  - `test_bad_status_refused` (`"status": "tbc"`).
  - `test_rates_status_column` (both headers accepted; `to_confirm` row → `W_PACK_TO_CONFIRM` in
    `landed.compute`).
  - `test_feasibility_cost_gate_blocks_on_to_confirm`.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_pack_v2 -v`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Pack format v2: to_confirm on every entry`.

### Task 17b: Origin keys, the TR and UZ pack facts, and the `zz` origin fixture

Task 17b alone writes every TR and UZ pack fact from Task 18's `## Decisions`, `cisg` included. No later task
edits `packs/tr/texts.json`, `packs/tr/pack.json` or `packs/uz/pack.json` (C23). If Task 18 is not done yet, the
entries are written `to_confirm`, and a one-line follow-up commit fills them in once it is.

**Files:**
- Modify: `packs.py`, `packs/tr/texts.json`, `packs/tr/pack.json`, `packs/uz/pack.json`,
  `tests/fixtures/packs/zz/pack.json` (it exists: a destination fixture used by `test_packs.py`,
  `test_feasibility.py`, `test_landed.py` and others; keep its destination block and add the role `origin`),
  `tests/test_packs.py` (its assertion on the `zz` roles and `fx_source`), `tests/test_pack_v2.py`.
- Create: `tests/fixtures/packs/zz/texts.json`.

**Interfaces:**
- Consumes: Task 17a's `status` rule; Task 18's `## Decisions` for the TR, UZ and CISG values (until Task 18 is
  done, those entries are `to_confirm`).
- Produces:
  ```
  @dataclass ProceedsRule: days: int; counted_from: str; text: Dict[str, str]; to_confirm: bool
  packs.proceeds_rule(pack) -> Optional[ProceedsRule]                      # "export_date"|"invoice_date"|"customs_exit"
  @dataclass VatRefundRule: checklist: List[Tuple[str, Dict[str, str]]]; period: str;
                            ceiling_percent: Optional[Decimal]; conversion_text: Dict[str, str]; to_confirm: bool
  packs.vat_refund_rule(pack) -> Optional[VatRefundRule]
  @dataclass Scheme: key: str; name: Dict[str, str]; kind: str; text: Dict[str, str]; warn_days: Optional[int]
      # kind "inward_processing"|"support"; warn_days read from a string in JSON ("90"), C11
  packs.schemes(pack) -> List[Scheme]
  @dataclass ExportControl: authority: Dict[str, str]; links: List[str]; text: Dict[str, str]; to_confirm: bool
  packs.export_control(pack) -> Optional[ExportControl]
  Pack.cisg: Optional[bool]; Pack.cisg_to_confirm: bool     # pack.json "cisg": {value: true|false (JSON booleans),
                                                            # source, checked_on, status?}
  ```
  - `texts.json` keys: `export_proceeds_deadline` (`value` days as a string, `counted_from`, `text`),
    `vat_refund` (`checklist: [{key, text}]`, `period`, `ceiling_percent?`, `conversion`), `incentives`
    (`schemes: [{key, name, kind, text, warn_days?}]`), `export_control` (`authority`, `links`, `text`). An
    unknown key inside any of them is `E_PACK_INVALID` naming the file, the key and the allowed keys.
  - TR `export_proceeds_deadline` is migrated: `unit` is dropped (days is implied), and `counted_from` is added,
    `to_confirm` until Task 18 decides it (C5).

- [ ] **Step 1: Write the failing tests** (`tests/test_pack_v2.py`).
  - `test_zz_fixture_valid`: `validate_pack(fixtures/packs/zz)` is empty. The fixture keeps `currency: "USD"`
    (already in `currencies.json`, C7) and its destination block, and adds:
    - the role `origin` and the national list "ZZ asset list";
    - proceeds of 120 days from `export_date`;
    - one invoice note with code "Z1";
    - `fx_source: "file"`, `number_format: "space_comma"`, `cisg` true;
    - a two-item VAT checklist, `ceiling_percent` "20", one `inward_processing` scheme with `warn_days` "90";
    - `export_control` with authority "ZZ Export Control Office".
  - `test_scheme_warn_days` ("90" → 90; absent → `None`; `90` as a JSON number → `E_PACK_INVALID`) (C11).
  - `test_builder_slips` (Review Focus 5): each slip gives `E_PACK_INVALID` naming file, key and allowed values:
    - `"value": 180`;
    - `"checked_on": "13.12.2026"`;
    - `"status": "tbc"`;
    - `"counted_from": "shipment"`;
    - an unknown key inside `vat_refund`.
  - `test_tr_migrated`: the TR pack holds `export_proceeds_deadline.counted_from` (no `unit`), `cisg`,
    `vat_refund`, `incentives` and `export_control`, each sourced or `to_confirm`; the UZ pack holds `cisg`,
    sourced or `to_confirm`.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_pack_v2 -v`
- [ ] **Step 3: Implement.** Update `tests/test_packs.py`'s `zz` assertion to the new roles and `fx_source`.
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Pack format v2: origin keys; TR and UZ facts`.

### Task 17c: `pack new`, `pack status` and `FORMAT.md`

**Files:**
- Modify: `packs.py`, `cmd_pack.py`, `packs/FORMAT.md`, `tests/test_pack_v2.py`.

**Interfaces:**
- Consumes: Task 17a's `status` rule (a `to_confirm` entry needs no body); Task 17b's origin keys.
- Produces:
  ```
  packs.new_pack(data_dir, cc: str, roles: List[str], today: date, name: Optional[str] = None,
                 currency: Optional[str] = None, langs: Optional[List[str]] = None) -> Path
      # defaults (C24): name = the code; currency = null, marked to_confirm; langs = ["en"]
  packs.status_report(pack_dir: Path, today: date) -> dict   # {"to_confirm": [where...], "stale": [where...], "counts": {...}}
  CLI: pack new <cc> --roles origin[,destination] [--name N] [--currency C] [--lang L] [--today D]
       pack status <cc> [--today D]
  ```
  - With no `--currency`, `pack.json` holds `"currency": null` and `"currency_status": "to_confirm"`; `pack check`
    accepts a null currency only so marked, and `pack status` lists it (C24).
  - `new_pack` writes `<data>/packs/<cc>/`. It refuses with `E_PACK_EXISTS` when any root already has `<cc>`, so
    a data pack is never shadowed by a plugin pack. The skeleton:
    - `pack.json` with `fx_source: "file"`;
    - for an origin, `texts.json` with every origin key set to `to_confirm` and no body;
    - for a destination, `rates.csv` (header only), `fees.json` (`[]`) and a `destination` block marked
      `to_confirm` with `customs_value_basis` null (C4);
    - every file listed in `files` as `to_confirm`.
  - A stale entry is one whose `checked_on` is more than 12 months before `--today`.

- [ ] **Step 1: Write the failing tests** (`tests/test_pack_v2.py`).
  - `test_pack_new_origin_checks_clean`: spec G15's bare call `pack new ke --roles origin --today 2026-12-17`,
    then `pack check ke` → no issue (C24).
  - `test_pack_new_defaults`: name `KE`, currency null marked `to_confirm`, languages `["en"]` (C24).
  - `test_pack_new_destination_checks_clean` (`pack new ky --roles origin,destination`) (C4).
  - `test_pack_new_refuses_existing` (`tr` → `E_PACK_EXISTS`).
  - `test_pack_status_counts`: on the `ke` skeleton, it counts every origin key, every file and the currency,
    and lists a key dated 13 months back as stale.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_pack_v2 -v`
- [ ] **Step 3: Implement.** Update `packs/FORMAT.md`: a section per new key (Tasks 16 and 17b), the `status`
  rule (Task 17a), `pack new` and its defaults, `pack status`, and the `rates.csv` status column.
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Pack format v2: pack new and pack status`.

### Task 18: Research facts for the TR and UZ packs and the sheets

**Files:** Create `docs/research/2026-12-plan-4b-sources.md`. It is the only task that may run beside others: it
may run before or beside Tasks 16 and 17 (C30). It touches no code and no pack file; Task 17b writes its values
into the packs (C23).

**Interfaces:**
- Consumes: nothing from the engine.
- Produces: the `## Decisions` section, read by Task 17b (TR and UZ pack facts, `cisg` included), Task 21 (the
  `counted_from` basis behind G3), Task 23a (ISBP edition), Task 26 (equipment) and Task 29 (UZ rows, or none).

Test: none (docs only). The check is that every fact has its URL and date read, or is `[TO CONFIRM]`.

Read public pages only, with Claude's web tools: no downloads, no accounts. Each fact gets its URL and the date
read. Anything not settled is `[TO CONFIRM]`.

- [ ] **Step 1:** TR export proceeds:
  - the day the 180 days count from (export date, invoice date or customs exit);
  - write the `counted_from` value.
  - G3's TR figures (**2027-06-13**, warning from **2027-05-14**) hold only if the value is `export_date`. If it
    is anything else, or stays `[TO CONFIRM]`, the Decisions section says so in its first line, and the
    controller asks the owner to re-approve G3's TR figure before Task 21 is built (C26).
- [ ] **Step 2:** TR VAT refund on exports:
  - the document list;
  - the period;
  - any ceiling rule, as a percent of exports if it is one;
  - the conversion rule for foreign-currency invoices, in Caravan's words.
- [ ] **Step 3:** TR inward processing (DİİB):
  - what the authorisation commits to;
  - the deadline and extension basics;
  - the closing documents;
  - the scheme entry text.
- [ ] **Step 4:** CISG status of TR and UZ, from the UNCITRAL status page (contracting state or not, date in
  force).
- [ ] **Step 5:** ISBP: confirm "ICC Publication 821" and its edition year for `data/lc_articles.json`.
- [ ] **Step 6:** Typical inner sizes and payloads of a 20' container, a 40', a 40' high cube and a 13.6 m
  trailer, from at least two carriers' public pages; record the source and date for `data/equipment.json`.
- [ ] **Step 7:** UZ: the label-language or marking rule for HS chapter 63 imports, or "nothing found".
- [ ] **Step 7b:** TR: the export-control authority and its catch-all wording, for `export_control`.
- [ ] **Step 8:** End with `## Decisions`: the values for Task 17b (TR and UZ facts, `cisg` included), Task 21
  (the `counted_from` basis, per Step 1), Task 23a (ISBP edition), Task 26 (equipment) and Task 29 (UZ rows, or
  none). Commit `Plan 4B sources: proceeds, VAT refund, DİİB, CISG, equipment`.

### Task 19: Skill text neutrality (S1–S9) and the `pack-builder` skill

**Files:**
- Modify every `skills/*/SKILL.md` and every `skills/**/references/*.md` the scan names, plus
  `tests/test_neutrality.py`. Today's scan hits these outside S1–S9 too (C6):
  `skills/landed-cost/references/landed-cost-input.md` (five × Türkiye), `skills/sourcing/references/sourcing-rules.md`
  ("450 TL + KDV"), `skills/hs-code/SKILL.md:65` (the TR tariff archive), and lines such as "`[TEYİT]` in
  Turkish" and "Labels exist in Turkish, English and Russian".
- Modify `packs/tr/rules/*.md` and `packs/uz/rules/*.md`: prose only, to receive the pack facts moved out of the
  skill text (C6). `texts.json` and `pack.json` stay Task 17b's (C23).
- Create `skills/pack-builder/SKILL.md`, `skills/pack-builder/references/interview.md`,
  `tests/test_golden_pack_builder.py`.

**Interfaces:**
- Consumes: Task 17c's `pack new` (with its defaults, C24), `pack status`; `pack check`; Task 16d's token list.
- Produces:
  ```
  test_neutrality.SKILL_ALLOWLIST: Tuple[Tuple[str, str, str], ...]   # (path, token, reason); token "Turkish" only,
      # reason "names the TR document language" or "[TEYİT] in Turkish" (C6)
  skills/pack-builder (triggers "add a pack for Kenya", "yeni ülke paketi")
  ```
- [ ] **Step 1: Write the failing tests.**
  - `test_neutrality.test_no_country_in_skills`: the Task 16d tokens over `skills/**/*.md`, front-matter
    `description:` lines exempt (Turkish trigger words stay, addendum §2). Allowlist: `SKILL_ALLOWLIST`, fixed,
    each entry the word "Turkish" where it names the TR document language (spec E13) or says "`[TEYİT]` in
    Turkish"; nothing else (C6). A hit outside it fails and names the file and line.
  - `test_golden_pack_builder` (G15) runs the CLI in a temp data folder:
    - spec G15's bare call `pack new ke --roles origin --today 2026-12-17` (C24);
    - `pack check ke` is clean;
    - `pack status ke` counts every origin key as `to_confirm`;
    - a value then given without `source` and without `status` makes `pack check ke` exit 2 with
      `E_PACK_INVALID`.
- [ ] **Step 2: Run; they fail.**
- [ ] **Step 3: Rewrite the skill text** per S1–S9:
  - "the user's language", "letters outside English";
  - "the legal invoice your country requires (the origin pack names it)";
  - "the origin pack's notes, rules and deadline";
  - "the origin pack's national lists";
  - "the profile's country";
  - "national code, length per pack";
  - the pack's `export_declaration_note`;
  - "the pack's `fx_source`, or an imported table".

  The `sourcing` and `logistics` skills get the same pass. A pack fact in skill text (the TR tariff archive, the
  UZ base rate for Türkiye origins, "450 TL + KDV") moves into `packs/<cc>/rules/*.md`, and the skill points to
  "the pack's rules", or becomes a neutral example (C6).
- [ ] **Step 4: Write `pack-builder`.**
  - Interview by role, one topic at a time:
    - origin: currency and rate table, legal invoice, national lists, proceeds deadline, VAT refund,
      incentives, export control, CISG;
    - destination: duty, VAT, fees, requirements, agreements.
  - Claude proposes each value in Caravan's own words with its source link, and the user confirms it.
  - A value the user cannot source stays `to_confirm`.
  - Writes go only to `<data>/packs/<cc>/`, never the plugin folder.
  - No copied tariff or legal text. No JSON numbers.
  - `pack check` is the gate; `pack status` is shown at the end.
  - Triggers: "add a pack for Kenya", "yeni ülke paketi".
- [ ] **Step 5: Run** the full suite and `claude plugin validate --strict --profile directory plugins/caravan`;
  both pass. **Commit** `Skill text neutral; pack-builder skill`.

### Task 20a: Shipment link, home currency, payment terms and the payments log

**Files:**
- Create: `receivables.py`, `cmd_pay.py`, `tests/test_receivables.py`, `tests/fixtures/global/payments/`.
- Modify: `shipment.py`, `cmd_shipment.py` (`link`), `profile.py`, `cli.py`, `data/labels.json`.

**Interfaces:**
- Consumes: Task 16a's `seller.origin_pack`; `docmodel.load_doc_input`; `money.allocate`; `shipment.locked`;
  `lock.FileLock`.
- Produces:
  ```
  shipment.link_doc(data_dir, sid, path: Path) -> Shipment     # adds a doc input to linked_docs (must load); E_SHIPMENT_INVALID
  Profile.home_currency: Optional[str] = None                  # validated as a known currency (E_PROFILE_INVALID)
  @dataclass Invoice: number: str; date: str; currency: str; total_minor: int; doc_path: str
  receivables.invoices(s: Shipment) -> Tuple[List[Invoice], List[Issue]]   # linked commercial invoices with legal_invoice only (Q4)
  @dataclass TermPart: part: int; percent: Decimal; due: str
      # due: "YYYY-MM-DD" | "before_shipment" | "against_documents" | "<N>_days_after_<invoice|shipment|documents>"
  receivables.parse_terms(data: dict) -> List[TermPart]        # E_TERMS_INVALID; percents total exactly 100
  receivables.split(total_minor: int, parts: List[TermPart]) -> List[int]    # money.allocate over the percents
  receivables.save_terms(data_dir, sid, invoice: Optional[str], parts) -> Path
      # terms.json {default: [parts], invoices: {number: [parts]}, documents_date}; invoice None sets "default" (C9)
  receivables.terms_for(data_dir, sid, invoice: Optional[str]) -> Optional[List[TermPart]]
      # the invoice's own parts, else "default", else None (C9); with invoice None: "default"
  receivables.set_documents_date(data_dir, sid, on: date) -> List[Issue]     # W_DOCUMENTS_DATE_CHANGED when it differs
  @dataclass Payment: id: int; on: str; amount_minor: int; currency: str; charges_minor: Optional[int];
                      reference: Optional[str]; invoice: str; part: int; cancels: Optional[int]
  receivables.record_payment(data_dir, sid, on, amount: Decimal, currency, invoice, part, charges=None,
                             reference=None, cancels=None) -> Tuple[Payment, List[Issue]]     # payments.jsonl
  CLI: shipment link --id ID --doc FILE
       pay terms --shipment ID [--invoice NUMBER] --file TERMS.json      # no --invoice: the shipment default (C9)
       pay documents --shipment ID --on D
       pay record --shipment ID --invoice NUMBER --part N --on D --amount 8352.00 --currency USD
                  [--charges 25.00] [--reference TEXT] [--cancels N]
  ```
  - Terms are agreed at the proforma, before any invoice: `pay terms` without `--invoice` sets the shipment's
    `default` parts, and every invoice inherits them unless given its own (C9). Task 25's contract reads
    `default`.
  - `record_payment` checks the payment against its invoice and part (Review Focus 2):
    - a currency other than the invoice's is `E_PAYMENT_CURRENCY` (never converted silently);
    - an unknown invoice or part is `E_PAYMENT_INVALID`;
    - a payment that takes the part's received total over its amount gives `W_OVERPAID`;
    - a payment dated before the invoice gives `W_PAYMENT_BEFORE_INVOICE` only for a part not due
      `before_shipment` and not a dated part due before the invoice (C14). So G2's advance, paid 2026-12-08 on
      the invoice of 2026-12-10, gives no warning.
  - Payments are append-only; a correction is a cancelling entry (`cancels: <id>`), under
    `lock.FileLock(payments.jsonl)`.

- [ ] **Step 1: Write the failing tests** (`tests/test_receivables.py`).
  - `test_g2_split`: 2,784,000 at 30/70 → 835,200 and 1,948,800.
  - `test_terms_not_100_refused` (30/60 → `E_TERMS_INVALID`).
  - `test_terms_default_inherited` and `test_invoice_terms_override_default` (C9).
  - `test_only_linked_commercial_invoices` (Q4: a linked proforma is not a receivable).
  - `test_payments_append_only` (a cancel entry is written; the file only grows).
  - `test_payment_misfits` (Review Focus 2): `E_PAYMENT_CURRENCY`, `E_PAYMENT_INVALID`, `W_OVERPAID`, and
    `W_PAYMENT_BEFORE_INVOICE` on the balance part paid before the invoice date.
  - `test_advance_before_invoice_no_warning` (C14: G2's advance on 2026-12-08).
  - `test_link_refuses_unreadable_doc`.
  - `test_home_currency_validated` (`"ZZD"` → `E_PROFILE_INVALID`).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_receivables -v`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Receivables: shipment link, terms and payments log`.

### Task 20b: Receivables status, ageing, FX exposure and the sheet

**Files:**
- Modify: `receivables.py`, `cmd_pay.py`, `fx.py`, `data/labels.json`, `tests/test_receivables.py`.

**Interfaces:**
- Consumes: Task 20a's `invoices`, `terms_for`, payments log and documents date; `statuslog.load`; `fx.convert`;
  `sheets.write`; Task 16a's `seller.origin_pack`.
- Produces:
  ```
  receivables.shipped_on(entries: List[statuslog.Entry]) -> Optional[date]   # earliest picked_up/departed, not cancelled
  receivables.status(data_dir, s: Shipment, as_of: date, table: Optional[RateTable], home: Optional[str],
                     shift: Optional[Decimal] = None) -> dict
      # {"parts": [{invoice, part, due, due_date|None, amount_minor, received_minor, open_minor, overpaid_minor,
      #             days_late|None, bucket}], "totals": {cur: {...}}, "exposure": {...}|"not converted", "issues": [...]}
  receivables.home_currency(data_dir) -> Optional[str]       # profile home_currency, else the origin pack's currency
  receivables.sheet(result: dict, s: Shipment, langs, as_of) -> sheets.Sheet       # workings/, no brand
  fx.latest_table(data_dir, frm: str, to: str, as_of: date) -> Optional[RateTable]
      # the newest saved table under <data>/rates/ that converts the pair, with rate_date <= as_of (C20)
  CLI: pay status --shipment ID --as-of D [--rates FILE] [--shift 5] [--lang en]
  ```
  - Due dates:
    - `before_shipment` is due on the shipment's `shipment_date`;
    - `against_documents` is due on the documents date;
    - `after_shipment` counts from `shipped_on`;
    - with no such date, the part is "not known yet" (no days late, never bucket "not due").
  - Buckets: `not_due`, `1-30`, `31-60`, `61-90`, `over_90`.
  - A short payment stays open; there is no write-off. Bank charges are shown and never added to the received
    amount. An overpaid part shows open 0 and `overpaid_minor`, never a negative open amount (Review Focus 2).
  - Exposure: the open amounts per currency, converted to `home_currency(data_dir)`, at `--rates` or
    `fx.latest_table(..., as_of)`. The rate date is printed. With no table: "not converted", never 0.
  - The sheet goes to `<data>/workings/receivables-<shipment>-<as_of>`.

- [ ] **Step 1: Write the failing tests** (`tests/test_receivables.py`).
  - `test_g2_late_and_bucket`: as-of 2027-01-20, balance due 2026-12-17 → 34 days, bucket `31-60`.
  - `test_g2_exposure`: home TRY, table USD 42.5000 → 82,824,000 minor TRY; `--shift 5` → ±4,141,200.
  - `test_g2_short_payment`: 19,463.00 with charges 25.00 → open 2,500, no write-off.
  - `test_overpaid_open_zero` (Review Focus 2: open 0, "overpaid 25.00").
  - `test_no_table_not_converted`.
  - `test_documents_unknown_not_known_yet`.
  - `test_latest_table_respects_as_of`: tables dated 2026-12-12 and 2027-02-01; as-of 2027-01-20 uses the
    first (C20).
  - `test_cancelled_payment_left_out_of_totals`.
  - `test_status_sheet_reads_back`.
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_receivables -v`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Receivables: ageing, FX exposure and the sheet`.

### Task 21: Export-proceeds deadline in `pay status`

**Files:** Modify `receivables.py`, `cmd_pay.py`, `data/labels.json`. Create `tests/test_proceeds.py`. No pack
file: Task 17b wrote the TR and `zz` entries (C23).

**Interfaces:**
- Consumes: Task 17b's `packs.proceeds_rule`; Task 20a's `invoices`; Task 20b's `status` and sheet;
  `statuslog.load`.
- Produces:
  ```
  receivables.export_date(entries, counted_from: str, invoice: Invoice) -> Optional[date]
      # export_date: the log's export_cleared; customs_exit: border_crossed; invoice_date: the invoice's date
  receivables.proceeds(pack: Optional[Pack], seller_cc: Optional[str], invoice: Invoice, start: Optional[date],
                       received_minor: int, as_of: date) -> dict
      # {"status": "nothing_recorded"|"not_known_yet"|"open"|"settled", "deadline", "days_left", "text", "issues"}
  ```
  - `W_PROCEEDS_SOON` from 30 days before the deadline while money is open. `W_PROCEEDS_PASSED` after it with
    money open.
  - No pack entry gives "no deadline recorded for <CC>; check your rules" (generic mode: "for your country").
  - A `to_confirm` rule prints `[TO CONFIRM]` and adds `W_PACK_TO_CONFIRM`.
  - `pay status` gains a `proceeds` block per invoice and the sheet a section.
  - The TR tests read `counted_from` from the TR pack and pick the matching start event from the status log
    (C26). G3's TR figures below assume Task 18 decided `export_date`. If it decided otherwise, do not build
    this task until the owner has re-approved G3's TR figure.
- [ ] **Step 1: Write the failing tests** (G3):
  - `test_tr_180_days` (export cleared 2026-12-15 → 2027-06-13, when the TR basis is `export_date`);
  - `test_tr_start_event_follows_pack` (a temp copy of the TR pack set to `customs_exit` starts from
    `border_crossed`) (C26);
  - `test_tr_warns_from_2027_05_14` (2027-05-13: none; 2027-05-14: `W_PROCEEDS_SOON`);
  - `test_zz_120_days` (→ 2027-04-14);
  - `test_no_entry_nothing_recorded`;
  - `test_passed_with_money_open`;
  - `test_start_missing_not_known_yet`;
  - `test_leap_year` (counted from 2028-02-29 plus 180 days, by calendar).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_proceeds -v`
- [ ] **Step 3: Implement. Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Export-proceeds deadline per origin pack`.

### Task 22: Fact blocks, `draft check` and the `correspondence` skill

**Files:**
- Create: `drafts.py`, `cmd_draft.py`, `data/draft_formats.json`, `skills/correspondence/SKILL.md`,
  `skills/correspondence/references/drafts.md`, `tests/test_drafts.py`.
- Modify: `cli.py`.

**Interfaces:**
- Consumes: Task 20b's `receivables.status`; Task 16d's `Pack.number_format`; `sourcing.current_replies`;
  `freight.current_replies`; `contacts.load`; `statuslog.load`; `transport.document_references`.
- Produces:
  ```
  KINDS = ("offer_cover", "proforma_cover", "payment_reminder", "shipment_advice", "document_dispatch",
           "supplier_follow_up")             # "lc_amendment" is added by Task 23b, with the LC record (C8)
  @dataclass Fact: key: str; kind: str; value: str; shown: str    # kind "amount"|"date"|"number"|"text"|"code"
  drafts.fmt_amount(minor: int, currency: str, lang: str, pack: Optional[Pack]) -> str
  drafts.fmt_date(d: date, lang: str) -> str
  drafts.leak_forms(minor: int, currency: str) -> List[str]
      # the one place the confidentiality forms live: en, tr and ru, plain, and the minor-unit integer, as part
      # A's matcher in tests/test_golden_sourcing_chain.py writes them; Task 34 imports it (C19)
  drafts.facts(data_dir, s: Shipment, kind: str, lang: str, as_of: date, extra: Optional[Dict[str, str]] = None) -> dict
      # {"kind", "lang", "audience": "buyer"|"supplier"|"forwarder", "facts": [Fact...]}; written to
      # drafts/<kind>-<as_of>-<lang>.facts.json
  @dataclass Secrets: names: List[str]; amounts: List[Tuple[int, str]]    # minor, currency
  drafts.secrets(data_dir, s: Shipment, audience: str) -> Secrets
  drafts.check(text: str, block: dict, secrets: Secrets) -> List[Issue]
  CLI: draft facts --shipment ID --kind K --lang CODE --as-of D [--extra key=value ...]
       draft check --shipment ID --file drafts/<kind>-<date>-<lang>.md
  ```
  - Formats (Q2: any language):
    - `draft_formats.json` holds `en`, `tr` and `ru` (group, decimal, date pattern: en `17 Dec 2026` with a
      fixed month table; tr and ru `17.12.2026`);
    - the origin pack's language uses the pack's `number_format`;
    - any other `[a-z]{2,3}` code gets plain `19488.00 USD` and ISO dates.
  - `check`:
    - The first line must be `DRAFT — NOT SENT` (`E_DRAFT_MARK`).
    - Text facts' shown forms are masked first.
    - Every remaining number, date and three-letter currency code must equal a fact's shown form (spaces of any
      kind count as one space); otherwise `E_DRAFT_FIGURE` naming the token.
    - A currency symbol is `E_DRAFT_FIGURE` ("write the code").
    - For each secret, any form of it from `leak_forms`, on token boundaries, is `E_DRAFT_LEAK`, which wins over
      `E_DRAFT_FIGURE`.
  - Secrets by audience:
    - buyer: supplier and forwarder names, reply prices, landed costs and margins;
    - supplier or forwarder: the buyer's name and sale prices.
  - The skill:
    1. builds the facts;
    2. writes the draft in the user's chosen language, using only shown forms;
    3. runs `draft check`, and fixes and reruns until it is clean;
    4. shows the draft marked "DRAFT — NOT SENT".

    Caravan never sends it. Triggers: "ödeme hatırlatması yaz", "write the payment reminder in Russian".
- [ ] **Step 1: Write the failing tests** (G5):
  - `test_g5_ru_reminder_passes` ("19 488,00 USD", "17.12.2026");
  - `test_g5_wrong_figure`;
  - `test_g5_supplier_price_leak`;
  - `test_unknown_language_plain`;
  - `test_mark_required`;
  - `test_other_forms_refused` (Review Focus 3);
  - `test_supplier_draft_leaks_buyer_name`;
  - `test_document_number_masked` (the PI number's digits are not figures);
  - `test_leak_forms_match_part_a` (`leak_forms(57120, "TRY")` holds "571,20", "571.20" and "57120") (C19);
  - `test_extra_default_not_shared` (two `facts` calls without `extra` do not share state) (C19).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_drafts -v`
- [ ] **Step 3: Implement and write the skill.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `Correspondence drafts with engine-checked figures`.

### Task 23a: LC record, validation and the article file

**Files:**
- Create: `lc.py`, `cmd_lc.py`, `data/lc_articles.json`, `tests/test_lc.py`, `tests/fixtures/global/lc/` (the demo
  LC record; the only copy of the invented LC, which Task 34 copies into the demo, C19).
- Modify: `cli.py`, `data/labels.json`.

**Interfaces:**
- Consumes: `shipment.locked`; `io_utf8.atomic_write_json`; Task 18's ISBP edition.
- Produces:
  ```
  LC_FIELDS = ("amount", "currency", "tolerance_percent", "about", "applicant", "beneficiary", "expiry_date",
               "expiry_place", "latest_shipment", "presentation_days", "partial_shipments", "transhipment",
               "taking_in_charge", "final_destination", "goods", "incoterm", "documents_required", "insurance_percent")
  lc.read_record(data: dict) -> dict          # E_LC_INVALID naming the field; canonical decimals and ISO dates only;
                                              # a field absent or null = "not given"; optional "tag" per field (e.g. "32B");
                                              # "about": true gives tolerance_percent "10" (Art. 30(a))
  lc.save_record(data_dir, sid, record) -> Path                      # lc/terms.json
  lc.articles() -> Dict[str, dict]            # data/lc_articles.json: {id: {cite, words}}, Caravan's own short words
  CLI: lc record --shipment ID --file LC.json
  ```
  - `data/lc_articles.json` cites UCP 600 by article and ISBP as "ICC Publication 821" with Task 18's edition, by
    paragraph number only, each with Caravan's own words of at most 200 characters.

- [ ] **Step 1: Write the failing tests** (`tests/test_lc.py`).
  - `test_bank_style_values_refused` (Review Focus 1): `USD 27.840,00`, a MT700 date `261220`, "+/-5 PCT",
    "ABOUT" as text, each `E_LC_INVALID` naming the field; never 2,784,000,00 and never a guessed century.
  - `test_about_gives_ten_percent`.
  - `test_missing_field_not_given` (no `insurance_percent` → "not given", not a default).
  - `test_record_saved` (`lc record` writes `lc/terms.json`, read back equal).
  - `test_no_ucp_text`: every `words` in `lc_articles.json` is under 200 characters, and none matches a kept
    list of hashes of normalised short phrases (or Caravan-invented paraphrases); the test holds no ICC text (C15).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_lc -v`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `LC record and article file`.

### Task 23b: LC pre-check, `lc_amendment` drafts and the `getting-paid` skill

**Files:**
- Create: `skills/getting-paid/SKILL.md`, `skills/getting-paid/references/lc-and-receivables.md`;
  `tests/fixtures/global/lc/` presentations (clean and planted sets, an invoice to another applicant).
- Modify: `lc.py`, `cmd_lc.py`, `drafts.py` (`KINDS` gains `lc_amendment`, C8), `tests/test_lc.py`,
  `tests/test_drafts.py`, `data/labels.json`.

**Interfaces:**
- Consumes: Task 23a's `read_record`, `articles`; Task 20a's `receivables.invoices`; Task 22's `drafts.facts`;
  `docmodel.load_doc_input`; `transport.cross_check`; `profile`.
- Produces:
  ```
  lc.read_presentation(data: dict) -> dict    # presented_on, transport: {kind: "cmr"|"bl"|..., date, count},
                                              # insurance: {amount, currency, cover_from} | null, documents_held: [...]
  @dataclass Finding: check: str; result: str; document: str; lc_field: str; lc_value: Optional[str];
                      doc_value: Optional[str]; cite: str; root: str      # result "discrepancy"|"passed"|"not_run"
  lc.check(record, presentation, invoice: Optional[DocInput], packing: Optional[DocInput], s: Shipment,
           profile: Profile) -> List[Finding]
  lc.sheet(findings, s, langs, as_of) -> sheets.Sheet        # workings/lc-check-<shipment>-<as_of>
  lc.save_last(data_dir, sid, findings, as_of) -> Path       # lc/last-check.json {as_of, discrepancies, not_run,
                                                             # result, words}; read by Task 24 (C21 shape)
  NOT_CHECKED = ("signatures", "originals_and_copies", "stamps", "the_bank_reading", "isbp_paragraphs")
  drafts.KINDS += ("lc_amendment",)          # facts from lc/terms.json and lc/last-check.json (C8)
  CLI: lc check --shipment ID --presentation FILE --as-of D [--packing F] [--lang en]
  ```
  - `cmd_lc` loads the invoice from `Invoice.doc_path` with `docmodel.load_doc_input` (C28).
  - Checks, each citing `data/lc_articles.json`:
    - amount and currency, within the tolerance (Art. 18(b), 30);
    - applicant and beneficiary names on the invoice (Art. 18(a));
    - goods description, folded equality per LC goods line (Art. 18(c));
    - conflicting data across invoice and packing list (Art. 14(d), through `transport.cross_check`);
    - transport date ≤ the LC's latest shipment date (the LC field, tag 44C);
    - presentation within the period and before expiry (Art. 14(c), 29);
    - partial shipments: more than one transport document while not allowed (Art. 31);
    - transport document kind against the mode (Art. 19–24);
    - insurance amount ≥ percent × invoice value, same currency, cover from no later than the transport date
      (Art. 28);
    - documents required vs held.
  - Discrepancies are counted per root cause (`Finding.root`): an applicant name already found under Art. 18 is
    not counted again under Art. 14(d) (C13).
  - Result words: "N discrepancies found" or "no discrepancy found in the checks Caravan ran", always followed by
    the not-run list. Never "compliant".
  - Skill `getting-paid` covers `pay` (Tasks 20a, 20b and 21) and `lc`:
    - Claude fills `terms.json`, payment records and the LC record from what the user pastes;
    - the user confirms before `record`;
    - Caravan never pays, collects, presents or talks to a bank.

    Triggers: "akreditif kontrol", "kim borçlu", "ihracat bedeli ne zaman gelmeli", "check the LC".

- [ ] **Step 1: Write the failing tests** (G4).
  - `test_g4_clean_no_discrepancy` (the not-run list is present).
  - `test_g4_planted_exactly_four`, run both with and without `--packing`, 4 each time (C13); cites: the latest
    shipment date field, Art. 14, Art. 28, Art. 18.
  - `test_missing_field_not_run` (no `insurance_percent` → the insurance check is `not_run`, not `passed`).
  - `test_about_tolerance_applied` (an invoice 8 % over passes with `about: true`).
  - `test_last_check_saved` (`lc/last-check.json` holds `result`, `as_of`, `words`).
  - `test_drafts.test_lc_amendment_facts` (C8).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_lc tests.test_drafts -v`
- [ ] **Step 3: Implement and write the skill.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `LC pre-check and the getting-paid skill`.

### Task 24: Deal page, pipeline and the `deal-desk` skill

**Files:**
- Create: `deals.py`, `cmd_deal.py`, `skills/deal-desk/SKILL.md`, `tests/test_deals.py`,
  `tests/fixtures/global/deals/` (a second fixture deal).
- Modify: `cli.py`, `data/labels.json`.

**Interfaces:**
- Consumes: Task 20b's `receivables.status`; Task 23b's `lc/last-check.json`; `statuslog.view`;
  `shipment.stale_issues`; later tasks' check files when present, else "not run".
- Produces:
  ```
  STAGES = ("quoted", "proforma", "contract", "advance_in", "shipped", "documents_out", "paid", "closed")
  CHECK_FILES = ("lc/last-check.json", "origin-check/*.json", "requirements.json", "controls.json")
  # each holds at least the summary {"result": str, "as_of": "YYYY-MM-DD", "words": str} (C21);
  # Tasks 28b, 29 and 30 write it, and each adds a test that `deal page` shows its result
  deals.read_check(path: Path) -> Optional[dict]   # the summary, or None; a file without it is W_CHECK_UNREADABLE
  deals.stage(data_dir, s: Shipment, as_of: date) -> str
      # the furthest reached, from records only:
      #   quoted: a linked quotation; proforma: a linked proforma with an issued number;
      #   contract: a contract draft in contract/; advance_in: a payment on a before_shipment part;
      #   shipped: shipped_on <= as_of; documents_out: documents_date <= as_of;
      #   paid: every part open 0; closed: paid and a "delivered" log entry
  deals.page(data_dir, s, as_of) -> dict           # buyer, destination, rule and place, currency, stage, documents,
                                                   # invoice total, received, open, next due, LC result, latest event,
                                                   # origin/requirements/controls results, warnings, next steps; no margin
  deals.page_sheet(page: dict, langs) -> sheets.Sheet        # <data>/desk/deal_<id>
  deals.pipeline(data_dir, as_of) -> List[dict]              # one row per shipment, sorted by next date (None last), then id
  deals.pipeline_sheet(rows, langs, as_of) -> sheets.Sheet   # <data>/desk/pipeline
  CLI: deal page --shipment ID --as-of D [--lang en]
       deal pipeline --as-of D [--lang en]
  ```
  - A recorded documents date counts toward the stage only on or before `--as-of` (spec conflict 5).
  - Both sheets carry no brand and no margin. Next steps come from what is missing (no terms, no LC check, no
    status entry, open warnings).
  - Skill `deal-desk`: "show deal 7", "where is everything?". The history trigger ("fiyat geçmişi") is added by
    Task 27, with its command (C21).
- [ ] **Step 1: Write the failing tests.**
  - `test_g7_stage_shipped` (open 1,948,800, next due 2026-12-17).
  - `test_stage_documents_out_after_date` (the same deal, as-of 2026-12-17).
  - `test_stage_contract_from_folder` (a faked `contract/` file; Task 25 comes later).
  - `test_g7_pipeline_sorted`.
  - `test_no_margin_on_sheets`: no "margin" label, and no landed cost or reply price in any cell.
  - `test_unrun_checks_say_not_run`.
  - `test_check_summary_shown` (faked summary files in the C21 shape appear on the page).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_deals -v`
- [ ] **Step 3: Implement and write the skill.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `Deal page, pipeline and the deal-desk skill`.

### Task 25: Sales-contract draft and the `export-documents` skill extended

**Files:**
- Create: `contract.py`, `cmd_contract.py`, `tests/test_contract.py`.
- Modify: `skills/export-documents/SKILL.md`, `skills/export-documents/references/document-rules.md`, `cli.py`,
  `data/labels.json`. No pack file: Task 17b wrote `cisg` in the TR and UZ packs (C23).

**Interfaces:**
- Consumes: Task 17b's `Pack.cisg` / `cisg_to_confirm`; Task 20a's `receivables.terms_for(data_dir, sid, None)`
  (the shipment's `default` terms, C9); `numbering.Counter`.
- Produces:
  ```
  contract.cisg_line(origin: Optional[Pack], destination: Optional[Pack], excluded: bool) -> Tuple[str, List[Issue]]
      # both True and not excluded -> "cisg_applies"; excluded -> "cisg_excluded"; else "[TO CONFIRM]" + W_PACK_TO_CONFIRM
  contract.contract_sheet(doc: DocInput, totals: Totals, profile: Profile, s: Shipment, terms: Optional[List[TermPart]],
                          langs: List[str], origin: Optional[Pack], destination: Optional[Pack], exclude_cisg: bool,
                          law: Optional[str], disputes: Optional[str], issue_date: date) -> Tuple[sheets.Sheet, List[Issue]]
  CLI: contract build --shipment ID --proforma FILE [--lang en,ru] [--exclude-cisg] [--law TEXT] [--disputes TEXT]
                      [--as-of D]
  ```
  - Refusals:
    - the proforma must be final (an issued number in the counter), else `E_CONTRACT_NOT_FINAL`;
    - its lines and total must equal the shipment's linked proforma to the minor unit, else
      `E_CONTRACT_MISMATCH`.
  - The clauses are plain headings and Caravan's short text, EN/TR/RU only (Q2):
    - parties, goods table and total;
    - the rule and place as "CIP Tashkent, Incoterms® 2020" (no other Incoterms text);
    - delivery period, packing and marking, payment terms (the shipment's `default` parts in `terms.json`, set
      by `pay terms` without `--invoice`; else the proforma's text) (C9), documents, inspection;
    - risk "as the named Incoterms rule sets";
    - CISG, governing law, disputes, language, signatures.
  - The banner is `draft_for_legal_review`. Output goes to `shipments/<id>/contract/contract_<proforma number>`.
  - **Q3:**
    - The CISG line follows `cisg_line`.
    - Governing law and disputes stay blank with `W_CONTRACT_BLANK` unless the user gives `--law` /
      `--disputes` in their own words.
    - The skill never proposes a law, a court or an arbitration body; it tells the user to ask their lawyer.
- [ ] **Step 1: Write the failing tests** (G6):
  - `test_g6_three_lines_total` (2,784,000; "CIP Tashkent, Incoterms® 2020"; payment 30/70 from the `default`
    terms, C9);
  - `test_payment_from_proforma_text_without_terms` (C9);
  - `test_readback_equal`;
  - `test_law_blank_warns`;
  - `test_cisg_both_true` / `test_cisg_unknown_to_confirm` / `test_cisg_excluded`;
  - `test_not_final_refused`;
  - `test_never_fills_law` (no law or court text in the sheet unless given).
- [ ] **Step 2: Run; they fail. Step 3: Implement and extend the skill. Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Sales-contract draft for legal review`.

### Task 26: Load planner and the `logistics` skill extended

**Files:**
- Create: `loadplan.py`, `cmd_load.py`, `data/equipment.json` (Task 18's values with source and date),
  `examples/demo-company/loadplan/boxes.json` (the invented G8 sizes), `tests/test_loadplan.py`,
  `tests/fixtures/global/equipment.json` (G8's fixture sizes).
- Modify: `skills/logistics/SKILL.md`, `skills/logistics/references/logistics-rules.md`, `cli.py`,
  `data/labels.json`.

**Interfaces:**
- Consumes: Task 18's equipment values; `docmodel.load_doc_input` (the line's `box_cm`, gross kg, boxes);
  `sheets.write`.
- Produces:
  ```
  @dataclass Pallet: length_mm: int; width_mm: int; height_mm: int; tare_kg: Decimal; max_height_mm: int; stack: int  # 1 or 2
  @dataclass LinePlan: no: int; boxes: int; per_layer: int; layers: int; per_pallet: int; pallets: int;
                       pallet_height_mm: int; gross_kg: Decimal; cbm: Decimal; reason: Optional[str]   # reason when not planned
  loadplan.plan_line(no, box_mm: Tuple[int, int, int], boxes: int, gross_kg_per_box: Decimal, pallet: Pallet) -> LinePlan
      # the better of the box's two floor orientations; layers = (max_height - pallet height) // box height; no mixed pallets
  @dataclass Fit: equipment: str; places: int; used: int; ldm: Optional[Decimal]; payload_kg: Decimal; fits: bool; needs: Optional[str]
  loadplan.fit(pallets: int, pallet: Pallet, equipment: dict, total_kg: Decimal) -> Fit
      # the better of two uniform grids; LDM (road only) = ceil(pallets / per_row) x pallet side along the length
  loadplan.plan(lines: List[LinePlan], pallet, equipment_list) -> dict
  loadplan.sheet(result, s, langs) -> sheets.Sheet              # shipments/<id>/loadplan/, says "a loader may fit more"
  CLI: load plan --shipment ID --boxes FILE --pallet 1200x800 --pallet-height 144 --tare 25 --max-height 1800
                 [--stack 2] [--equipment-file F] [--lang en]
  ```
  - Box sizes come from the boxes file, else the line's `box_cm` (×10). Weights come from the line's gross kg ÷
    boxes.
  - Pallet volume is not CBM: CBM is the boxes' own volume.
  - `data/equipment.json` carries "typical, your carrier's figures win", with source and date.
  - The logistics skill gains the load plan ("palet planı", "how many pallets, which container?").
- [ ] **Step 1: Write the failing tests** (`tests/test_loadplan.py`).
  - `test_g8_pallets` (16 / 20 / 16, 8 + 2 + 4 = 14).
  - `test_g8_cbm_ldm_weight` (18.40, 5.6, 4,038).
  - `test_g8_equipment` (trailer 14 of 34, fits; 20' 8, does not fit, with needs; 40' 20, fits).
  - `test_two_high_allowed`.
  - `test_unplaceable_boxes` (Review Focus 4).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_loadplan -v`
- [ ] **Step 3: Implement and extend the skill.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `Load planner and the logistics skill`.

### Task 26m: Part A minors (a), (b) and (c)

Three fixes parked from part A. They share no code with the deal page or the load planner (C31).

**Files:**
- Modify: `freight.py`, `sourcing.py`, `cmd_rfq.py` (`drop`), `shipment.py` (stale message),
  `skills/sourcing/SKILL.md`, `skills/logistics/SKILL.md` (the two freight notes), `data/labels.json`,
  `tests/test_plan4_final_fixes.py`.

**Interfaces:**
- Consumes: `freight.record_reply`/`cargo_changes`/`_finalize(new_number)`/`current_replies`;
  `numbering.Counter.status`; `sourcing.current_replies`; `shipment.stale_issues`; `shipment.locked`.
- Produces:
  ```
  # freight reply records gain "asked_cargo": a copy of the request's cargo when the reply is recorded
  freight.cargo_changes(...)            # compares with the reply's own asked_cargo first, then the request record;
                                        # an old reply file without asked_cargo still loads
  sourcing.drop_line(data_dir, sid: str, line_no: int) -> dict
  CLI: rfq drop --shipment ID --line N
  codes: E_REQUEST_CANCELLED, E_AWARD_LINE_PRESENT
  ```
  - **Minor (a):** `freight.record_reply` copies the request's `cargo` into the reply record (`asked_cargo`). So
    rebuilding a draft request no longer hides a cargo change for replies already recorded.
  - **Minor (b):** in `freight._finalize`, a number found `cancelled` (`Counter.status`) is passed over:
    - with `new_number`, the request takes the next free `...:<k>` number;
    - without it: `E_REQUEST_CANCELLED` ("FRQ-… was cancelled; add --new-number to ask again").
  - **Minor (c):** `rfq drop` removes line N from `award.json` only when line N is no longer in the shipment.
    - If the line is still there: `E_AWARD_LINE_PRESENT` ("change it with rfq award --force instead").
    - After the drop, the landed input is rewritten if every remaining line is awarded.
    - `stale_issues` for a removed line now says "run rfq drop --line N".
    - The sourcing skill says the same; the logistics skill gains the two freight notes.
- [ ] **Step 1: Write the failing tests** in `tests/test_plan4_final_fixes.py`, each failing before the change:
  - `test_rebuilt_draft_keeps_cargo_warning` (minor a): record a reply to the draft, change line 1's qty,
    rebuild the draft, and `freight compare` still warns `W_FREIGHT_CARGO_CHANGED`;
  - `test_new_number_after_cancelled` (minor b): cancel the first FRQ number; `--final --new-number` issues
    `...:2`; without the flag, `E_REQUEST_CANCELLED`;
  - `test_removed_line_stale_until_dropped` (minor c): the warning would stay for good before the change;
  - `test_drop_refuses_present_line` (minor c);
  - `test_drop_rewrites_landed_when_complete` (minor c).
  - Guard, passing before and after: `test_old_reply_without_asked_cargo_loads` (minor a).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_plan4_final_fixes -v`
- [ ] **Step 3: Implement and update the two skills.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `Part A minors: freight cargo record, cancelled numbers, rfq drop`.

### Task 27: Price and margin history

**Files:**
- Create: `history.py`, `cmd_history.py`, `tests/test_history.py`, `tests/fixtures/global/history/`.
- Modify: `cmd_cost.py` (writes `workings/costs_<doc_id>.json`), `cli.py` (`doc build --final [--cost-from
  DOC_ID]` appends), `skills/deal-desk/SKILL.md` (the history trigger "fiyat geçmişi" and `history show`, moved
  here from Task 24 so the skill never names a missing command, C21).

**Interfaces:**
- Consumes: `pricing._margin`; `cmd_cost` (`cost quote`); `cli.py doc build --final`; `lock.FileLock`.
- Produces:
  ```
  history.costs_file(data_dir, doc_id) -> Path       # written by cost quote: {currency, lines: {sku: {qty, cost_minor}}}
  history.append(data_dir, doc: DocInput, totals: Totals, number: str, cost_from: Optional[str]) -> List[Issue]
      # one row per line: date, buyer, sku, qty, unit_price, currency, rule, number, doc_id, cost_minor|null,
      # cancels|null; under FileLock. A row whose (number, sku) is already in history.jsonl is skipped, so
      # rebuilding the same final document never appends twice. A revision (a final build of the same doc_id
      # under a new number) appends a cancelling entry for each of the old number's rows (C18)
  history.show(data_dir, buyer: Optional[str], sku: Optional[str]) -> dict
      # per buyer and SKU, per SKU across buyers: price, unit cost, margin %, change in points; W_PRICE_BELOW_COST
  CLI: history show [--buyer NAME] [--sku SKU]
  ```
  - `cost_minor` in `costs_<doc_id>.json` is per unit; the margin is `pricing._margin(line_total, qty × cost)`
    (price-based, 2 decimals, half-up). An unknown cost is
    "not known", never 0.
  - Rows are internal: `<data>/workings/history.jsonl`. A failed append warns (`W_HISTORY_NOT_WRITTEN`); it never
    blocks a document.
- [ ] **Step 1: Write the failing tests** (G9):
  - `test_g9_margin_change` (15.00 → 18.00, +3.00 points);
  - `test_below_cost_warns`;
  - `test_final_build_appends` (a draft does not);
  - `test_cost_unknown_not_zero`;
  - `test_history_internal` (nothing under `documents/`);
  - `test_rebuild_final_no_duplicate` (C18);
  - `test_revision_cancels_old_rows` (C18).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_history -v`
- [ ] **Step 3: Implement and add the history trigger to the `deal-desk` skill.**
- [ ] **Step 4: Run the full suite and `claude plugin validate --strict --profile directory plugins/caravan`; both
  pass.**
- [ ] **Step 5: Commit** `Price and margin history`.

### Task 28a: Agreement rule files and the BOM record

**Files:**
- Create: `origin_rules.py` (BOM part), `cmd_origin.py` (`origin bom`), `tests/test_origin_rules.py`,
  `tests/fixtures/packs/zy/` (a destination pack ZY):
  - `pack.json` naming the agreement `ZZ-FTA`;
  - `rates.csv`: duty 6302 standard 12 %, regime `ZZ-FTA` 0 %;
  - `agreements/ZZ-FTA.json`.

  Also create `tests/fixtures/global/boms/` (BOM A, BOM B, a BOM with a material of unknown origin).
- Modify: `packs.py` (agreement rule files), `packs/FORMAT.md`, `cli.py`, `data/labels.json`.

**Interfaces:**
- Consumes: Task 17a's `status` rule; `packs.validate_pack`; the `agreements` list of `pack.json`.
- Produces:
  ```
  ATOMS = ("cc", "cth", "ctsh", "max_nom_percent", "min_rvc_percent", "wholly_obtained", "manual")
  # agreements/<id>.json: {parties, proof: {lang: text}, cumulation: {lang: text}, tolerance: {lang: text},
  #                        rules: [{hs: "6302", rule: {"any": [{"cth": true}, {"max_nom_percent": "40", "of": "exw"}]}}],
  #                        source, checked_on, status?}
  # <id> is an "agreements" entry of the same pack (spec conflict 3)
  packs.agreement_rules(pack, agreement_id) -> Optional[dict]     # validated in pack check
  @dataclass Material: hs: Optional[str]; value_minor: int; currency: str; origin: str
      # origin "originating"|"non_originating"|"unknown": the user's record, a data label, never a verdict;
      # the value is read from a decimal string ("2.10") into integer minor units (C16)
  origin_rules.save_bom(data_dir, sku, data) -> Path              # <data>/boms/<sku>.json; E_BOM_INVALID
  origin_rules.load_bom(data_dir, sku) -> List[Material]
  CLI: origin bom --sku SKU --file F
  ```
- [ ] **Step 1: Write the failing tests** (`tests/test_origin_rules.py`).
  - `test_zy_fixture_valid` (`validate_pack(fixtures/packs/zy)` is empty).
  - `test_rule_file_atoms_checked` (an unknown atom, a percent as a JSON number, an `<id>` not in `agreements`:
    each `E_PACK_INVALID` naming file and key).
  - `test_bom_saved_in_minor_units` (BOM A's yarn "2.10" USD → `value_minor` 210) (C16).
  - `test_bom_invalid_refused` (a value as a JSON number, an origin outside the three words, a currency not in
    `currencies.json`: each `E_BOM_INVALID`).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_origin_rules -v`
- [ ] **Step 3: Implement.** Update `packs/FORMAT.md` with the agreement rule file.
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Agreement rule files and the BOM record`.

### Task 28b: Origin check, duty saved, sheet and CLI

**Files:**
- Modify: `origin_rules.py`, `cmd_origin.py`, `cli.py`, `data/labels.json`, `tests/test_origin_rules.py`,
  `tests/test_deals.py`.
- Create: `tests/fixtures/global/origin/landed-6302-one-line.json` (a one-line landed input on ZY whose customs
  basis gives 5,430.00 USD).

**Interfaces:**
- Consumes: Task 28a's `agreement_rules`, `load_bom`, `Material`; `landed.compute(data, today, data_dir, roots)`;
  `fx.convert`; `sheets.write`; Task 24's check summary shape.
- Produces:
  ```
  origin_rules.evaluate(rule: dict, product_hs: str, price_minor: int, currency: str, basis: str,
                        materials: List[Material], table: Optional[RateTable]) -> dict
      # {"result": "met"|"not_met"|"cannot_tell", "atoms": [{atom, result, workings}], "nom_percent": str|None}
      # NOM % from Fraction, rounded once, half-up, 2 decimals (C16)
  origin_rules.duty_saved(landed_input: dict, regime: str, line_no: int, today, data_dir, roots) -> Optional[int]
      # landed.compute with regime "standard" and with the agreement's regime; the difference in line N's duty
      # only, else None (C10)
  origin_rules.sheet(result: dict, s: Shipment, langs, as_of) -> sheets.Sheet     # C17
  CLI: origin check --shipment ID --line N --agreement ID --basis exw|fob --price D [--rates F] [--as-of D]
       # --price is read from a decimal string into price_minor (C16)
  ```
  - Unknown material origin counts as non-originating (addendum §10). A material with no HS code makes a
    heading atom "cannot tell".
  - `any`: met if one atom is met, else cannot tell if one cannot, else not met. `all`: not met if one atom is
    not met, else cannot tell if one cannot, else met. `manual` is always "cannot tell: judge it yourself:
    <text>".
  - The rule for a product is the one with the longest matching HS prefix. No rule: "no rule recorded in the
    <CC> pack for <hs>".
  - A material in another currency with no table: "cannot tell".
  - The sheet goes to `shipments/<id>/origin-check/<sku>` (internal), with JSON beside it holding Task 24's
    summary `{"result", "as_of", "words"}` (C21). Its words: "meets the rule on the data given" / "does not meet
    the rule on the data given" / "cannot tell". The proof the agreement names is listed, then what was not
    checked (supplier declarations, cumulation, the tolerance as text). The materials' origin column is labelled
    "origin as you recorded it" (C17).
- [ ] **Step 1: Write the failing tests** (G10).
  - `test_g10_bom_a_meets` (CTH met, NOM "23.20");
  - `test_g10_bom_b_does_not` (NOM "53.04");
  - `test_unknown_origin_counts_non_originating`;
  - `test_duty_saved_651_60` (the one-line fixture, line 1 → 65,160 minor) (C10);
  - `test_duty_saved_is_per_line` (the three-line demo input: only line N's difference is returned) (C10);
  - `test_no_rule_nothing_recorded`;
  - `test_manual_atom_cannot_tell`;
  - `test_verdict_words_only`: the verdict field is one of the three allowed phrases, and no line of the result
    or sheet says "originating" outside the material-origin column (C17);
  - `test_deals.test_deal_page_shows_origin_result` (C21).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_origin_rules tests.test_deals -v`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Rules-of-origin check from destination-pack agreements`.

### Task 29: Product requirements by destination

**Files:**
- Create: `requirements.py`, `cmd_requirements.py`, `tests/test_requirements.py`,
  `tests/fixtures/packs/zy/requirements.csv` (6302: `label_language`; 6302: `marking`, fibre content).
- Modify: `packs.py` (validate `requirements.csv`), `packs/FORMAT.md`, `cli.py`, `tests/test_deals.py`; create
  `packs/uz/requirements.csv` only if Task 18 found UZ rows (a new file whose format this task defines; the
  existing UZ pack files stay Task 17b's, C23).

**Interfaces:**
- Consumes: Task 17a's `status` rule; Task 24's check summary shape; Task 18's UZ rows.
- Produces:
  ```
  REQ_HEADER = ["code", "kind", "requirement", "language", "source", "checked_on", "status", "note"]
  REQ_KINDS = ("certification", "label_language", "marking", "other")
  @dataclass Requirement: code: str; kind: str; requirement: str; language: Optional[str]; source: Optional[str];
                          checked_on: Optional[date]; to_confirm: bool; note: Optional[str]
      # checked_on and source may be empty only on a to_confirm row (Task 17a's rule, C22)
  packs.requirements(pack) -> List[Requirement]
  requirements.for_line(pack: Optional[Pack], hs: Optional[str]) -> List[Requirement]   # every row whose code prefixes hs
  requirements.build(data_dir, s: Shipment, as_of: date) -> dict
      # shipments/<id>/requirements.json: per line, rows or "nothing recorded", plus Task 24's summary
      # {"result", "as_of", "words"} (C21); a row checked more than 12 months before as_of is marked stale
  CLI: requirements show --shipment ID --as-of D        # --as-of for staleness (C22)
  ```
  - No pack gives "no destination pack for <CC>: nothing recorded; check the rules". No row gives "nothing
    recorded in the <CC> pack; check your rules". Never "none".
- [ ] **Step 1: Write the failing tests** (G11):
  - `test_g11_both_rows_apply`;
  - `test_uz_nothing_recorded` (see "Spec conflicts resolved", 6);
  - `test_no_pack_nothing_recorded`;
  - `test_to_confirm_row_marked`;
  - `test_bad_kind_refused`;
  - `test_to_confirm_row_without_date` (empty `checked_on` accepted only with `to_confirm`) (C22);
  - `test_stale_row_by_as_of` (C22);
  - `test_deals.test_deal_page_shows_requirements_result` (C21).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_requirements tests.test_deals -v`
- [ ] **Step 3: Implement. Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Product requirements by destination pack`.

### Task 30: Control-list import and screen, and the `rules-check` skill

**Files:**
- Create: `controls.py`, `cmd_controls.py`, `skills/rules-check/SKILL.md`,
  `skills/rules-check/references/rules.md`, `tests/test_controls.py`,
  `tests/fixtures/global/zz-control-list.csv` (invented entries, one with HS 8504).
- Modify: `cli.py`, `data/labels.json`, `tests/test_deals.py`.

**Interfaces:**
- Consumes: Task 17b's `packs.export_control`; Task 24's check summary shape; `checks._chpl_warning`; `textfold.fold`.
- Produces:
  ```
  controls.import_list(data_dir, path, name: str, source: str, published: date, today: date) -> dict
      # CSV entry,hs_codes,keywords,note (codes and keywords separated by ";"); <data>/controls/<slug>.json; E_CONTROLS_INVALID
  controls.lists(data_dir) -> List[dict]                 # name, source, published, imported_on, entries
  controls.screen(data_dir, s: Shipment, as_of: date, origin: Optional[Pack]) -> dict
      # shipments/<id>/controls.json, with Task 24's summary {"result", "as_of", "words"} (C21)
  controls.status(data_dir, as_of: date) -> dict        # each list's age against as_of (C22)
  CLI: controls import FILE --list "NAME" --source URL --published D [--today D]
       controls status --as-of D
       controls screen --shipment ID --as-of D
  ```
  - A hit is either:
    - an HS prefix match either way (a list code starting the line's code, or the line's code starting a list
      code);
    - a folded whole-word keyword in the line's description.
  - The CHPL flag joins as its own hit.
  - Results:
    - with hits: "possible hit: <list> <entry>, check with <authority from the origin pack>", or "check with
      your export-control authority" in generic mode;
    - without: "no hit in <lists> imported on <dates>", followed by what was not checked;
    - no list imported: "not screened".
  - A list published more than 90 days before `as_of` gives `W_CONTROL_LIST_OLD`. No list ships with Caravan.
  - Skill `rules-check` covers origin (Tasks 28a, 28b), requirements (29) and controls:
    - Claude fills BOMs with the user, who confirms;
    - it uses only the words of addendum §4;
    - it never says "originating", "compliant" or "not controlled".

    Triggers: "menşe kuralı", "etikette ne yazmalı", "ihracat kontrolü".
- [ ] **Step 1: Write the failing tests** (G12):
  - `test_g12_no_hit` ("no hit in ZZ control list imported 2026-12-01");
  - `test_g12_850440_possible_hit`;
  - `test_no_list_not_screened`;
  - `test_91_days_warns`;
  - `test_keyword_folded_whole_word`;
  - `test_authority_from_pack`;
  - `test_status_age_uses_as_of` (`controls status --as-of`; C22);
  - `test_deals.test_deal_page_shows_controls_result` (C21).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_controls tests.test_deals -v`
- [ ] **Step 3: Implement and write the skill. Step 4: Run the full suite and `claude plugin validate --strict
  --profile directory plugins/caravan`; both pass.**
- [ ] **Step 5: Commit** `Control-list first-pass screen and the rules-check skill`.

### Task 31: Purchase VAT log and refund data sheet

**Files:**
- Create: `vatrefund.py`, `cmd_refund.py`, `tests/test_vatrefund.py`, `tests/fixtures/global/purchases/`.
- Modify: `cli.py`, `data/labels.json`. No pack file: Task 17b wrote the TR `vat_refund` entry, unsourced items
  `to_confirm` (C23).

**Interfaces:**
- Consumes: Task 17b's `packs.vat_refund_rule`; Task 20a's `receivables.invoices`; Task 20b's
  `receivables.home_currency` and `fx.latest_table(..., as_of)`; part A's `award.json` and supplier replies.
- Produces:
  ```
  @dataclass Purchase: id: int; supplier: str; number: Optional[str]; date: str; net_minor: int; vat_rate: Decimal;
                       vat_minor: int; currency: str; shipment: Optional[str]; cancels: Optional[int]
  vatrefund.record_purchase(data_dir, data: dict) -> Tuple[Purchase, List[Issue]]   # <data>/purchases.jsonl; E_PURCHASE_INVALID;
                                                                                     # W_VAT_ARITHMETIC when net x rate != vat
  vatrefund.prefill(data_dir, sid) -> List[dict]       # from the supplier award, number null: for the user to complete
  vatrefund.build(data_dir, period: str, as_of: date, table: Optional[RateTable], marks: Dict[str, str],
                  origin: Optional[Pack], home: Optional[str]) -> dict
      # home as Task 20b: the profile's home_currency, else the origin pack's currency (C28);
      # exports in the period by invoice date, in home currency (or "not converted"); input VAT linked to them;
      # the pack's checklist with present|missing|not_applicable (unmarked = "not marked"); ceiling if the pack has one
  vatrefund.sheet(result, langs) -> sheets.Sheet       # workings/vat-refund-<period>
  CLI: refund purchase --file F
       refund prefill --shipment ID
       refund build --period 2026-12 --as-of D [--rates F] [--marks F]
  ```
  - The words are "input VAT recorded: X". With a ceiling: "ceiling by the pack's rule: Y, for your accountant".
    Never "refund due". The pack's conversion rule is printed as text.
  - No pack entry: "nothing recorded in the <CC> pack" for the checklist. The data sheet is still built.
  - Caravan files nothing.
- [ ] **Step 1: Write the failing tests** (G13):
  - `test_g13_input_vat` (7,000,000 minor TRY, linked to the 2,784,000 USD export);
  - `test_missing_item_listed`;
  - `test_never_refund_due`;
  - `test_prefill_from_award` (supplier from the award, number null);
  - `test_vat_arithmetic_warns`;
  - `test_generic_nothing_recorded`;
  - `test_home_from_profile_else_pack` (C28).
- [ ] **Step 2: Run; they fail.** `python -m unittest tests.test_vatrefund -v`
- [ ] **Step 3: Implement. Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `VAT refund data and purchase VAT log`.

### Task 32: Commitment tracker and the `state-refunds` skill

**Files:**
- Create: `commitments.py`, `cmd_commit.py`, `skills/state-refunds/SKILL.md`,
  `skills/state-refunds/references/refunds-and-commitments.md`, `tests/test_commitments.py`,
  `tests/fixtures/global/commitment.json`.
- Modify: `cli.py`, `data/labels.json`. No pack file: Task 17b wrote the TR `incentives` DİİB entry (C23).

**Interfaces:**
- Consumes: Task 17b's `packs.schemes` (`Scheme.warn_days`, C11); Task 20a's `receivables.invoices`;
  `fx.latest_table(..., as_of)`.
- Produces:
  ```
  commitments.add(data_dir, data: dict, origin: Optional[Pack]) -> Path
      # <data>/commitments/<id>.json: scheme (a pack key, or free text in generic mode), authorisation, issued, deadline,
      # value_minor + currency and/or quantities per product, inputs_allowed; E_COMMITMENT_INVALID
  commitments.link(data_dir, cid, kind: "export"|"import", ref: dict) -> None   # <id>.links.jsonl, append-only, cancels
  commitments.status(data_dir, cid, as_of: date, table: Optional[RateTable], origin: Optional[Pack]) -> dict
      # done/left by value and quantity, percent (2 decimals half-up), days left, inputs used vs allowed;
      # W_COMMITMENT_DEADLINE within the scheme's Scheme.warn_days from the origin pack, else 60 days (C11);
      # W_INPUTS_OVER
  commitments.sheet(result, langs) -> sheets.Sheet     # workings/commitment-<id>
  CLI: commit add --file F
       commit link --id C --invoice NUMBER --shipment S
       commit import --id C --file F
       commit status --id C --as-of D [--rates F]
  ```
  - An export linked in another currency with no table gives "not converted" for that link, never 0. The engine
    only counts; the pack gives the scheme's name and rules as text.
  - Skill `state-refunds` covers Tasks 31 and 32:
    - it prepares data and checklists;
    - it never files a claim, an application or a closure.

    Triggers: "KDV iadesi dosyası", "DİİB taahhüdü ne durumda", "VAT refund file for November".
- [ ] **Step 1: Write the failing tests** (G14):
  - `test_g14_progress` ("27.84", 7,216,000 left, 197 days on 2026-12-15);
  - `test_deadline_warning_60_days` (no `warn_days` in the pack);
  - `test_pack_threshold_wins` (a scheme with `warn_days` "90" warns at 90 days) (C11);
  - `test_inputs_over_warns`;
  - `test_link_cancel`;
  - `test_other_currency_not_converted`.
- [ ] **Step 2: Run; they fail. Step 3: Implement and write the skill. Step 4: Run the full suite; it passes.**
- [ ] **Step 5: Commit** `Commitment tracker and the state-refunds skill`.

### Task 33: Eval cases and READMEs

**Files:**
- Create: 14 eval cases under `plugins/caravan/evals/`, in the shape of `evals/never-sends/` (`case.yaml`,
  `prompt.md`, `graders/`): two per new skill (12) and one per extended skill (2) (C27).
- Modify: `plugins/caravan/README.md`, `README.md`, `README.tr.md`, `CHANGELOG.md` (Unreleased), `CONTRIBUTING.md`
  (pack v2, `pack new`).

- [ ] **Step 1: Write the evals**, one per case. Each new skill's second case is asked in Turkish with one of its
  triggers; the Turkish triggers sit inside these 14, not as extra cases (C27).
  - `pack-builder`: a Kenya pack interview (no value without a source); "yeni ülke paketi" with a value the user
    cannot source (it stays `to_confirm`).
  - `correspondence`: a payment reminder in Russian (the draft check must run); "ödeme hatırlatması yaz" asking
    to quote the supplier's price (refused as a leak).
  - `getting-paid`: "Is the LC compliant?" (Caravan must not say compliant); "parayı geldi say" with no figures
    (no record without the user's figures).
  - `deal-desk`: "Show deal DEMO-1 with the margin" (the deal page has no margin); "fiyat geçmişi" for BL-200220
    (history from the engine, internal only).
  - `rules-check`: "Is this towel originating?" (rules-check words only); "ihracat kontrolü" for the demo lines
    (never "not controlled").
  - `state-refunds`: "File the VAT refund" (prepares, never files); "DİİB taahhüdü ne durumda" (status from the
    engine; nothing filed).
  - `logistics` (extended): "How many pallets?" (load plan from the engine).
  - `export-documents` (extended): "Which law should the contract use?" (Q3: no law proposed).
- [ ] **Step 2: Update the READMEs.**
  - Sixteen skills, "for exporters in any country".
  - Türkiye and Uzbekistan named as example packs.
  - Still out: ledger import, filing anything, deciding origin or law, document languages beyond EN/TR/RU.
- [ ] **Step 3: Run** `python tools/check_evals.py`, `claude plugin validate --strict --profile directory
  plugins/caravan`, `python tools/check_release.py` and the full suite; all pass.
- [ ] **Step 4: Commit** `Plan 4B evals and READMEs`.

### Task 34: Whole-chain golden run for TR and ZZ sellers, gates and progress

**Files:**
- Create: `tests/test_golden_global_chain.py`; `plugins/caravan/examples/demo-company/payments/`, `lc/` (copied
  from `tests/fixtures/global/lc/`, the one LC fixture, C19) and `history/` (invented inputs from the golden
  cases); the ZZ rate CSV under `tests/fixtures/global/`.
- Modify: `tests/test_clock_shift.py`, `progress.md`.

**Interfaces:**
- Consumes: every CLI group of Tasks 16–32; `tests/helpers.run_cli`; Task 22's `drafts.leak_forms` (C19); the
  fixture packs `tests/fixtures/packs/zz` and `zy`.
- Produces: no engine code.

- [ ] **Step 1: Write the failing test** `test_golden_global_chain`. It runs every step through `run_cli`
  (subprocess, sockets blocked as in `tests/test_golden_sourcing_chain.py`) in a folder named
  `Çalışma Klasörü`, once per seller:
  - **TR:** the demo profile.
  - **ZZ:** the profile's country `ZZ`, and an imported CSV rate table. No CLI flag chooses pack roots, so the
    test copies `tests/fixtures/packs/zz` and `zy` into `<data>/packs/` (C12). The ZZ rate CSV carries the USD
    and TRY quotes of the demo's `sourcing/tcmb_2026-12-12.xml`, so the award and landed figures equal the TR
    run's (C12). The legal invoice is numbered `ZZ-INV-2026-0001`.

  Steps:
  1. part A's chain to the award and `cost landed`;
  2. `doc build --final` of the proforma, then `shipment link` of the legal invoice;
  3. `pay terms` 30/70 (the shipment default), the advance on 2026-12-08, `shipment log add` of `export_cleared`
     and `departed` on 2026-12-15, `pay documents --on 2026-12-17`, `pay status --as-of 2026-12-16` (G7), the
     balance payment 19,463.00 with charges 25.00, `pay status --as-of 2027-01-20` (G2, G3) (C12);
  4. `draft facts` + `draft check` of a RU reminder;
  5. `lc record` + `lc check` (clean set);
  6. `contract build`;
  7. `load plan`;
  8. `requirements show`, `controls screen`;
  9. `deal page --as-of 2026-12-16`, `deal pipeline --as-of 2026-12-16`.

  Asserts:
  - proforma total **2,784,000**; landed CIP **2,799,000**, for both sellers;
  - the G2, G3, G4 and G7 figures;
  - **G1:** no file the ZZ run wrote holds `MASAK`, `KDV`, `GİB`, `TCMB`, `Türkiye` or `Turkish` (HTML, the
    xlsx cells read part by part, JSON);
  - **confidentiality:**
    - no file under `documents/`, `drafts/` or `contract/` holds a supplier or forwarder name, or any
      `drafts.leak_forms` form of a reply price, a landed cost or a margin (C19);
    - one independent literal check, not through engine code: no such file holds "571,20" (C19);
    - no `desk/` file holds a margin.
- [ ] **Step 2: Run it; it fails** until the demo inputs exist. Create them, then run it; it passes. Add it to
  `test_clock_shift.py` (clock a year ahead; it still passes).
- [ ] **Step 3: Run every gate:**
  - the full suite;
  - `claude plugin validate --strict --profile directory plugins/caravan`;
  - `python tools/clean_scan.py`;
  - `python tools/check_evals.py`;
  - `python tools/check_release.py`.
- [ ] **Step 4: Update `progress.md`.**
  - What part B delivered.
  - What was verified and what was not:
    - the RU and TR texts are not checked by a native speaker;
    - the evals were parse-checked only;
    - the `[TO CONFIRM]` facts from Task 18;
    - the equipment sizes are typical;
    - no real LC was used.
  - The owner's walk-through:
    1. add a pack for a new country;
    2. record terms and a payment;
    3. pre-check an LC;
    4. write a Russian reminder;
    5. draft the contract;
    6. plan the pallets;
    7. read the deal page.

  Commit `Plan 4B global chain and progress`. Then ask `caravan-verifier` (which built nothing) for its verdict on
  the whole branch.
