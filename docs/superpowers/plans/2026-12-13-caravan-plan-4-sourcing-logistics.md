# Caravan Plan 4: sourcing and logistics — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** an export trader can run one deal end to end in Caravan:
- ask suppliers for prices, compare the answers per line and choose;
- ask forwarders for freight, compare and choose;
- have both choices feed the existing landed cost and quotation;
- prepare booking data, keep a status log, and prepare the CMR, bill-of-lading and certificate-of-origin
  application data.

Caravan never sends, books or issues anything.

**Architecture:** the engine gains these pieces:
- a sheet renderer (`sheets.py`): A4 HTML and Excel with read-back, for everything that is not an invoice;
- a shipment folder per deal (`shipment.py`) and the user's suppliers and forwarders (`contacts.py`);
- sourcing (`sourcing.py`): requests, replies, comparison, award;
- freight (`freight.py`): requests, replies, other-source amounts, comparison, award;
- transport sheets (`transport.py`) and the status log (`statuslog.py`).

Awards write the shipment's landed-cost input (Plan 2 format), so `cost landed`, `cost quote` and
`feasibility build` work unchanged. New CLI groups `contacts`, `shipment`, `rfq` and `freight` print one JSON
object each, like the existing groups. Two new skills, `sourcing` and `logistics`, call them.

**Tech Stack:** Python ≥ 3.9 standard library only (`decimal`, `fractions`, `dataclasses`, `json`,
`html.parser`, `unittest`); Markdown skills; `claude plugin validate` (local, free).

**Spec:** `docs/superpowers/specs/2026-12-13-caravan-plan-4-sourcing-logistics-design.md` (the addendum,
"the addendum" below), which adds to `docs/superpowers/specs/2026-12-05-caravan-design.md` ("the design").
Executors read both. Plans 1–3 and the touch-ups are merged into `main`; their code is the base.

## Where this plan sits

Plan 4, after the three planned in the design. It builds the two items in the READMEs' "Not built yet" list:
price requests (RFQ) and logistics. "More country packs" stays on that list.

**Owner decisions already made (2026-12-13, addendum §9):** per-line supplier choice; the recommendation is the
lowest converted price with knock-outs, payment terms shown but not scored; road and sea only; approach 1
(engine and new sheets). No other owner decision is needed to build. Task 1's research facts go into the TR
pack and the sheets as `[TO CONFIRM]` where a source is not conclusive.

## Global Constraints

- Python 3.9 or newer, standard library only; no `pip install`, no compiled parts (design §8).
- UTF-8 for every file read and write; `sys.stdout.reconfigure(encoding="utf-8")` at CLI entry. Turkish case is
  folded with `textfold.fold`, never by locale (design §8).
- Money is integers in the smallest currency unit. Rates, VAT and shares are `Decimal` or `Fraction`, never
  `float`. Every figure is rounded once, half-up, where its task says.
- HS codes are strings, always. **A missing value is `null`, never 0**; whatever depends on it is "not
  comparable yet" or incomplete, with the reason listed (addendum §5).
- Errors block, warnings inform: CLI exit 2 with errors (no file written), 0 otherwise, 1 on a crash.
- **No network in Plan 4.** No new fetch code; rates come from tables saved by the existing `fx` commands.
  Tests never touch the network.
- **Confidentiality** (addendum §5): a price request or freight request never carries the buyer's name or a
  sale price. Comparison sheets go to `<data>/workings/`. Requests and data sheets go to
  `<data>/shipments/<id>/sheets/`. Nothing in this plan writes to `<data>/documents/`, which stays
  buyer-facing.
- Sheets for other people (requests, booking, CMR, bill of lading, origin) carry the user's brand only.
  Workings sheets (comparisons, award) carry no brand. No Caravan or owner mark anywhere (design §6.5).
- **Caravan never awards on its own.** A recommendation is shown; only an `award` command with the user's choice
  records one.
- **No test depends on today's date.** Every command that compares dates takes `--as-of` and, where it
  applies, `--order-date` (default: today). Tests always pass both. `tests/test_clock_shift.py` gains the new
  golden test (Task 15).
- Writes inside a shipment folder go through `lock.FileLock(<folder>/.lock)` and
  `io_utf8.atomic_write_json` / `atomic_write_set`.
- CLI groups live in `scripts/caravan/cmd_<group>.py` with `register(sub, common)`, called from `cli._parser()`.
  `_emit`, `_Blocked` and `_dicts` come from `cliutil.py`. A test that patches engine code calls
  `cli.main([...])` in-process; `tests/helpers.run_cli` starts a subprocess.
- No company data anywhere, fixtures included. Demo suppliers and forwarders are invented, clearly fictional,
  and checked by web search against the Turkish registries like the demo company (design §7.4).
- No ICC Incoterms text and no copy of a form's layout. The CMR Convention may be cited by article.
- $0 budget: no `claude plugin eval`, no paid calls. Eval cases are parse-checked only.
- Never hard-code the owner's paths. Tests use `tempfile`. Update `progress.md` after every task.
- No push, no publish. Commits carry the placeholder author email. The pre-commit hook needs `CARAVAN_DENYLIST`
  (strip any quotes around its value).
- Branch `build/plan-4`, cut from `docs/plan-4`, in the worktree `%USERPROFILE%\kervan\.worktrees\plan-4-build`.
  The main checkout stays on `main`.
- Done = tests pass, `claude plugin validate --strict --profile directory plugins/caravan` passes, the clean scan
  finds nothing, `tools/check_release.py` passes, and `caravan-verifier` (which built nothing) says PASS.

## Review Focus

1. **Replies written the way suppliers write them.** Cases: "476,00" (Turkish decimal comma), "476-480"
   (a range), "price on request", "450 TL + KDV" as text, a price per box when the line is in pieces.
   Expected: the engine takes only canonical decimal strings ("476.00"), so "476,00" is
   `E_REPLY_INVALID` naming the field, never 47600. A range or "on request" is `null` with the text kept in
   `note`. A different price unit without a conversion is "not comparable yet: unit differs". Owners: Tasks 6
   and 7.
2. **A supplier answers twice.** The later reply to the same request (by `received` date, then by record
   order) supersedes the earlier one. The earlier reply is kept and listed as superseded on the comparison.
   Owner: Task 6.
3. **A currency the rate table does not carry** (a UZS price with a TCMB table, or no table at all).
   Expected: "not comparable yet: no rate for UZS in TCMB 2026-12-12", never a crash, never a 0. A table older
   than the comparison date by more than `fx.rate_age_issue` allows warns. Owners: Tasks 7 and 10.
4. **The shipment changes after an award** (a line's quantity edited). Expected: `W_AWARD_STALE` on
   `shipment show` and on every award or landed write. The landed input is not rewritten from a stale award
   until the user awards again. Owner: Task 8.
5. **A folder with Turkish letters and a space** (`Çalışma Klasörü`). Expected: every command and every sheet's
   read-back works there. Owners: Tasks 3 and 15.

---

## File structure

```
plugins/caravan/
  scripts/caravan/
    sheets.py          sheet model; A4 HTML + Excel; read-back
    contacts.py        suppliers and forwarders in <data>/contacts.json
    shipment.py        shipment folder: create, load, save, loading points, landed input from awards
    sourcing.py        price request, replies, haulage, comparison, award
    freight.py         freight request, replies, other sources, comparison, award
    transport.py       booking sheet, CMR / bill-of-lading / origin data, cross-checks
    statuslog.py       append-only status events
    cmd_contacts.py cmd_shipment.py cmd_rfq.py cmd_freight.py
    landed.py          + optional line key exw_line_total
    profile.py         + rfq_prefix "RFQ", freight_prefix "FRQ"
    packs.py           + optional origin_documents in pack.json
    data/labels.json   + every new label in en, tr, ru
  packs/FORMAT.md      + origin_documents
  packs/tr/pack.json   + origin_documents (general certificate of origin)
  skills/sourcing/ skills/logistics/   SKILL.md + references/
  evals/<new cases>/
  examples/demo-company/sourcing/      invented suppliers, forwarders, replies, a synthetic rate table
  README.md            + skills 9 and 10
README.md README.tr.md CHANGELOG.md CONTRIBUTING.md
docs/research/2026-12-plan-4-sources.md
tests/test_sheets.py test_contacts_shipment.py test_rfq.py test_sourcing_replies.py test_sourcing_compare.py
      test_sourcing_award.py test_freight_request.py test_freight_compare.py test_freight_award.py
      test_booking_status.py test_transport_sheets.py test_golden_sourcing_chain.py
tests/fixtures/sourcing/ tests/fixtures/freight/ tests/fixtures/sea/
```

**Run all tests:** `python -m unittest discover -s tests -t . -v` (from the repo root).

### The golden case (used by Tasks 7, 8, 10, 11 and 15; every figure worked by hand)

Shipment `DEMO-1`, created from `examples/demo-company/landed-input.json`: currency USD, rule CIP, place
Tashkent, mode road, allocation by weight. Order date 2026-12-14, needed-by 2027-01-05, promised delivery
2027-01-20, comparison date (`--as-of`) 2026-12-14. Every line's loading point is "at the supplier". Rate table:
a synthetic TCMB table dated 2026-12-12, ForexBuying USD 40.0000 and EUR 45.2500 TRY.

| Line (qty) | Supplier | Price as written | Result |
|---|---|---|---|
| 1 bed linen (1200) | A | 571.20 TRY incl. 20 % VAT, at works, lead 14 | gross 685,440.00 TRY; net 571,200.00; VAT 114,240.00; **14,280.00 USD** — recommended |
| 1 | B | 11.80 USD, "delivered Kurmaca warehouse", no haulage | not comparable (place differs, no haulage) |
| 1 | C | 11.50 USD at works, MOQ 1500 | 13,800.00 USD, knocked out (MOQ above 1200) |
| 2 tablecloth (800) | D | 8.70 USD excl. VAT 20 %, at works, lead 20 | **6,960.00 USD** — recommended |
| 2 | A | 8.40 USD at works, lead 45 | 6,720.00 USD, knocked out (ready 2027-01-28 after 2027-01-05) |
| 3 towel set (600) | E | 8.00 EUR excl. VAT, rate 0, at works, lead 10, origin TR | 4,800.00 EUR × 45.25 ÷ 40 = **5,430.00 USD** — recommended |
| 3 | F | 300.00 TRY, VAT status not stated | not comparable (VAT status unknown) |

Every winning reply states origin TR. Ready dates: 2026-12-28 (A), 2027-01-03 (D), 2026-12-24 (E); latest
2027-01-03. The award follows every recommendation, so the landed input's lines are 11.90 / 8.70 / 9.05 USD,
with line totals 14,280.00 / 6,960.00 / 5,430.00.

Freight (CIP, so the seller pays export clearance, main carriage and insurance). Other source: insurer,
insurance 120.00 USD.

| Forwarder | Quote | Seller total | Result |
|---|---|---|---|
| X | USD: export clearance 150.00, main carriage 1,050.00, unloading 60.00, import clearance 200.00; no insurance; transit 12 days | 150.00 + 1,050.00 + 120.00 (insurer) = **1,320.00** | arrives 2027-01-15 — recommended |
| Y | EUR: export clearance 130.00 (→ 147.0625 → 147.06 USD), main carriage 900.00 (→ 1,018.125 → 1,018.13); "customs escort 25.00 EUR" not placed; transit 18 days | 147.06 + 1,018.13 + 120.00 = 1,285.19 | knocked out: arrives 2027-01-21, after 2027-01-20; unplaced charge listed |

The award of X writes costs 150.00 / 1,050.00 / 120.00 / 60.00 / 200.00, which are exactly the demo's.
`landed.compute` then gives the existing demo **CIP total 27,990.00 USD** (2,799,000 minor units).

---

### Task 1: Research facts for the sheets and the TR pack

**Files:** Create `docs/research/2026-12-plan-4-sources.md`.

Read public pages only, with Claude's web tools: no downloads, no accounts. Each fact gets its source URL and
the date read; anything not settled is `[TO CONFIRM]`.

- [ ] **Step 1:** CMR: the particulars the consignment note must contain (CMR Convention, art. 6), and whether
  the customary box numbers are part of the Convention or only of printed forms. Decide the CMR field list for
  Task 13 (addendum §6.10 is the starting list).
- [ ] **Step 2:** Bill of lading: the shipping-instruction fields carriers ask for. Use at least two carriers'
  public SI guides or forms, named in the file. Decide the bill-of-lading field list for Task 13.
- [ ] **Step 3:** Türkiye: how a general certificate of origin is applied for today (issuer, the electronic
  system, what the application needs), and which preferential proofs exist and when they apply. Write the
  `origin_documents` entry Task 13 puts in `packs/tr/pack.json`.
- [ ] **Step 4:** Uzbekistan: whether a certificate of origin is needed for imports at the standard rate, or
  only for a preferential rate. Write the answer, or `[TO CONFIRM]`.
- [ ] **Step 5:** End the file with a `## Decisions` block (the two field lists, the TR entry, the UZ answer).
  Commit: `Plan 4 sources: CMR, shipping instructions, certificates of origin`.

### Task 2: Engine preparation: exact line totals and request prefixes

**Files:** Modify `scripts/caravan/landed.py` and `scripts/caravan/profile.py`. Tests go in
`tests/test_landed.py` and `tests/test_profile.py`.

**Interfaces:**
- Produces:
  - landed input line key `exw_line_total` (optional decimal string, major units, the input currency). When
    present, the line's goods amount is `money.to_minor(exw_line_total, currency)` instead of
    `money.line_minor(qty, exw_unit_price, currency)`. `exw_unit_price` stays required and is still what is
    shown.
  - `Profile.rfq_prefix: str = "RFQ"`, `Profile.freight_prefix: str = "FRQ"`. They are validated like the
    existing prefixes (`E_PROFILE_PREFIX`), and all four prefixes must differ.
- [ ] **Step 1: Write the failing tests.**
  - `test_line_total_used`: qty 3, `exw_unit_price` "3.3333333333", `exw_line_total` "10.00" gives goods 1000;
  - `test_line_total_absent_unchanged`: the demo landed input still gives CIP 2,799,000;
  - `test_line_total_invalid`: "10,00" gives `E_INPUT_INVALID`;
  - `test_request_prefixes_default_and_distinct`: the defaults are RFQ and FRQ; `rfq_prefix` equal to
    `proforma_prefix` gives `E_PROFILE_PREFIX`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Landed line totals; request number prefixes`.

### Task 3: The sheet renderer

**Files:** Create `scripts/caravan/sheets.py`. Modify `data/labels.json` (sheet chrome: "draft", "page",
"notes"). Test `tests/test_sheets.py`.

**Interfaces:**
- Produces:
  ```
  @dataclass Field:  key: str; label: str; value: Optional[str]          # label = a labels.json key
  @dataclass Column: key: str; label: str
  @dataclass Table:  key: str; title: Optional[str]; columns: List[Column]; rows: List[Dict[str, Optional[str]]]
  @dataclass Sheet:  kind: str; title: str; langs: List[str]; issue_date: str; number: Optional[str];
                     banner: Optional[str]; fields: List[Field]; tables: List[Table]; notes: List[str]
  class SheetError(Exception): issues: List[Issue]
  sheets.render_html(sheet: Sheet, profile: Optional[Profile]) -> str
  sheets.render_xlsx(path: Path, sheet: Sheet, profile: Optional[Profile]) -> None
  sheets.read_html(text: str) -> Dict[str, Optional[str]]
  sheets.read_xlsx(path: Path) -> Dict[str, Optional[str]]
  sheets.expected(sheet: Sheet) -> Dict[str, Optional[str]]
  sheets.write(sheet: Sheet, profile: Optional[Profile], out_dir: Path, stem: str) -> Tuple[Path, Path]
  ```
  - Values are strings that the caller has already formatted (numbers via `money.format_minor` /
    `format_number`). `None` renders as "—" and reads back as `None`.
  - Keys: field `f:<key>`, table cell `t:<table>:<row index>:<column>`, plus `number` and `banner`. HTML carries
    them as `data-k` attributes, as the documents do. Excel writes one sheet with a key column, read with
    `xlsx.read_sheet`.
  - `write` builds both files under temporary names, reads both back, compares each with `expected(sheet)`, and
    only then moves them into place with `io_utf8.atomic_write_set`. A mismatch raises
    `SheetError([Issue("E_SHEET_READBACK", "error", ...)])` and leaves no file.
  - `title`, `banner` and labels are `labels.json` keys, rendered with `labels.bilingual(key, langs)`. A key
    missing from `labels.json` is a `KeyError` (caught by tests).
  - `profile=None` means no brand: no logo, no company block, the neutral colour.
- [ ] **Step 1: Write the failing tests.**
  - `test_round_trip_html_and_xlsx`: a sheet with two fields, a 3×3 table and `None` values;
  - `test_planted_cell_error_blocks`: patch `render_xlsx` to change one cell; `SheetError` with
    `E_SHEET_READBACK`, and no files in `out_dir`;
  - `test_bilingual_title`: langs `["en", "ru"]` show both texts;
  - `test_no_brand_when_profile_none`: the profile name is absent from the HTML;
  - `test_turkish_folder_with_space` (Review Focus 5): `write` into `Çalışma Klasörü` round-trips "Şişli
    Dokuma".
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Sheet renderer with read-back`.

### Task 4: Contacts and the shipment folder

**Files:** Create `scripts/caravan/contacts.py`, `shipment.py`, `cmd_contacts.py`, `cmd_shipment.py` (`new`,
`show` and `loading` only; Tasks 8, 12 and 13 add subcommands). Modify `cli.py`. Test
`tests/test_contacts_shipment.py`.

**Interfaces:**
- Consumes: `docmodel` loading of a proforma or quotation JSON; the landed input format; `lock.FileLock`.
- Produces:
  ```
  @dataclass Contact: id: str; role: str ("supplier"|"forwarder"); name: str; address_lines: List[str];
                      country: str; contact_person: Optional[str]; email: Optional[str]; phone: Optional[str];
                      tax_id: Optional[str]
  contacts.load(data_dir) -> Dict[str, Contact]
  contacts.add(data_dir, c: Contact, force: bool = False) -> None     # E_CONTACT_EXISTS, E_CONTACT_INVALID

  @dataclass ShipLine: no: int; sku: Optional[str]; description: str; hs_code: Optional[str]; qty: Decimal;
                       dest_code: Optional[str];
                       unit: str; net_kg: Optional[Decimal]; gross_kg: Optional[Decimal]; boxes: Optional[int];
                       loading_place: Optional[str]    # None = at the supplier
                       origin: Optional[str]           # from the document line, if any
  @dataclass Shipment: id: str; currency: str; rule: str; named_place: str; mode: str; origin_country: str;
                       destination: str; allocate_by: str; regime: str; shipment_date: str;
                       promised_date: Optional[str]; buyer: Optional[Party]; linked_docs: List[str];
                       lines: List[ShipLine]
  shipment.folder(data_dir, sid) -> Path            # <data>/shipments/<sid>; sid matches ^[A-Za-z0-9_-]{1,40}$
  shipment.create(data_dir, sid, source: dict, source_kind: str ("doc"|"landed"|"lines"),
                  overrides: dict) -> Shipment         # E_SHIPMENT_EXISTS, E_SHIPMENT_INVALID
  shipment.load(data_dir, sid) -> Shipment
  shipment.save(data_dir, s: Shipment) -> None        # under the folder lock
  shipment.set_loading(s, line_no: int, place: Optional[str]) -> Shipment
  ```
  - From a document: lines, buyer, currency, rule (`incoterm`), place and mode come from it; the document's
    path goes into `linked_docs`. From a landed input: its fields. From lines: overrides must supply what is
    missing (`E_SHIPMENT_INVALID` lists it).
  - Any mode is accepted here. Tasks 9 and 13 refuse modes other than road and sea with `E_MODE_NOT_COVERED`.
  - CLI: `contacts add --file c.json [--force]`, `contacts list [--role supplier|forwarder]`; `shipment new --id
    ID (--from-doc F | --from-landed F | --from-lines F) [--rule --place --mode --currency --promised
    YYYY-MM-DD]`, `shipment show --id ID`, `shipment loading --id ID --line N [--place TEXT]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_create_from_landed_demo`: three lines, CIP, Tashkent, road;
  - `test_create_from_doc_links_it`: `linked_docs` holds the path, the buyer is copied, line origins are TR;
  - `test_create_from_lines_missing_fields`: `E_SHIPMENT_INVALID` names `rule`;
  - `test_bad_id_refused`: "../x" is refused;
  - `test_exists_refused`;
  - `test_loading_place_set_and_cleared`;
  - `test_contact_add_list_and_exists`;
  - `test_cli_new_show`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Contacts and the shipment folder`.

### Task 5: Price request (RFQ)

**Files:** Create `scripts/caravan/sourcing.py` (request part) and `cmd_rfq.py` (`build`). Modify
`data/labels.json` (RFQ labels in en, tr, ru). Test `tests/test_rfq.py`.

**Interfaces:**
- Consumes: Tasks 3 and 4; `numbering.Counter.finalize(doc_id, prefix, year, content_hash)`.
- Produces:
  ```
  sourcing.rfq_sheet(s: Shipment, supplier: Contact, line_nos: List[int], profile: Profile, langs: List[str],
                     issue_date: date, needed_by: date, reply_by: date, basis_rule: str = "EXW",
                     basis_place: Optional[str] = None, currency_wanted: Optional[str] = None,
                     show_destination: bool = True, specs: Dict[int, str] = {}) -> sheets.Sheet
  sourcing.build_request(data_dir, s, supplier, line_nos, ..., final: bool) -> dict
      # writes sheets/rfq_<number or draft-<supplier>>.html/.xlsx and rfq/<request id>.json
  ```
  - The request record keeps the supplier, the lines, `needed_by`, `reply_by` and the basis. Task 7 reads
    `needed_by` from it.
  - The sheet asks per line for (addendum §6.3): unit price without VAT and the VAT rate apart; Incoterms rule
    and place; MOQ; lead time in days from order; payment terms; validity; country of origin; packing (pieces
    per box, box size in cm, net and gross kg per box).
  - **Never**: the buyer's name, or any unit price or total from the shipment or a linked document.
  - The default basis place is "the supplier's works", printed as the label `supplier_works`.
  - Final: the number comes from `Counter.finalize("rfq:<sid>:<supplier>:<lines>", profile.rfq_prefix, year,
    hash)`; the same content again returns the same number. Draft: the `draft` banner and no number.
  - CLI: `rfq build --shipment ID --supplier SUP --lines 1,2 [--lang tr[,en]] --needed-by --reply-by [--basis
    EXW] [--basis-place TEXT] [--currency TRY] [--hide-destination] [--final] [--date YYYY-MM-DD]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_rfq_has_no_buyer_or_price`: built from the demo proforma, the HTML and the xlsx contain neither
    "Xayoliy Savdo" nor "11.90", "8.70" or "9.05";
  - `test_rfq_asks_every_item` (one label per item above);
  - `test_hide_destination`;
  - `test_final_numbered_and_stable`: RFQ-2026-0001, then the same number again;
  - `test_draft_unnumbered`;
  - `test_ru_labels`;
  - `test_only_chosen_lines`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Price requests to suppliers`.

### Task 6: Supplier replies and haulage

**Files:** Modify `sourcing.py` and `cmd_rfq.py` (`record`, `haulage`). Test `tests/test_sourcing_replies.py`.

**Interfaces:**
- Produces:
  ```
  @dataclass Packing:   pcs_per_box: Optional[int]; box_cm: Optional[Tuple[Decimal, Decimal, Decimal]];
                        net_kg_per_box: Optional[Decimal]; gross_kg_per_box: Optional[Decimal]
  @dataclass Payment:   advance_percent: Optional[Decimal]; credit_days: Optional[int]; text: Optional[str]
  @dataclass ReplyLine: line_no: int; unit_price: Optional[Decimal]; currency: Optional[str];
                        price_unit: Optional[str]; units_per_price_unit: Optional[Decimal];
                        vat_included: Optional[bool]; vat_rate: Optional[Decimal];
                        rule: Optional[str]; price_place: Optional[str];   # "supplier_works" or a place text
                        moq: Optional[Decimal]; lead_days: Optional[int]; payment: Payment;
                        valid_until: Optional[str]; origin: Optional[str]; packing: Packing; note: Optional[str]
  @dataclass Reply:     id: str; request: str; supplier_id: str; received: str; source: str; lines: List[ReplyLine]
  sourcing.read_reply(data: dict, s: Shipment, request: dict) -> Reply      # E_REPLY_INVALID with the field
  sourcing.record_reply(data_dir, sid, reply: Reply) -> Path              # replies/<request>_<n>.json
  sourcing.current_replies(data_dir, sid) -> Tuple[List[Reply], List[Reply]]  # (current, superseded)
  sourcing.add_haulage(data_dir, sid, supplier_id: str, amount: Decimal, currency: str, source: str) -> None
  ```
  - Numbers are canonical decimal strings only (`^\d+(\.\d+)?$`). Anything else is `E_REPLY_INVALID` naming the
    field (Review Focus 1).
  - `source` is one of `email`, `pdf`, `phone`, `other`.
  - A line not in the request is `E_REPLY_INVALID`.
  - Supersession (Review Focus 2): for the same request and line, the reply with the latest `received` date
    wins; on a tie, the one recorded last.
  - Haulage is one amount per supplier, with its source text; a new entry for the same supplier replaces the
    old one.
  - CLI: `rfq record --shipment ID --file reply.json`, `rfq haulage --shipment ID --supplier SUP --amount 1500.00
    --currency TRY --source TEXT`.
- [ ] **Step 1: Write the failing tests.**
  - `test_canonical_reply_read`;
  - `test_turkish_comma_refused` ("476,00");
  - `test_range_is_null_with_note`;
  - `test_unknown_vat_recorded_as_null`;
  - `test_line_not_requested_refused`;
  - `test_later_reply_supersedes`;
  - `test_haulage_replaced`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Supplier replies and haulage`.

### Task 7: Supplier comparison

**Files:** Modify `sourcing.py` and `cmd_rfq.py` (`compare`). Create `tests/fixtures/sourcing/golden/` (the
golden case's contacts, requests, replies and synthetic TCMB XML). Test `tests/test_sourcing_compare.py`.

**Interfaces:**
- Consumes: `fx.load_table`, `fx.convert(minor, frm, to, table)`, `fx.rate_text`, `fx.rate_age_issue`,
  `money.line_minor`, `money.allocate(total_minor, weights)`, `textfold.fold`.
- Produces:
  ```
  @dataclass Candidate: reply_id: str; supplier_id: str; line_no: int;
                        status: str ("comparable"|"knocked_out"|"not_comparable"); reasons: List[str];
                        gross_minor: Optional[int]; vat_minor: Optional[int]; net_minor: Optional[int];
                        goods_minor: Optional[int]; haulage_minor: Optional[int]; total_minor: Optional[int];
                        ready_date: Optional[str]; payment_text: Optional[str]
  @dataclass LineResult: line_no: int; candidates: List[Candidate]; recommended: Optional[str]  # supplier id
  sourcing.compare(s: Shipment, replies: List[Reply], requests: Dict[str, dict], haulage: Dict[str, dict],
                   table: Optional[RateTable], as_of: date, order_date: date) -> Dict[int, LineResult]
  sourcing.comparison_sheet(s, result, table, as_of) -> sheets.Sheet     # no brand; written to workings/
  ```
  Per candidate, in this order. Each step that cannot proceed sets `not_comparable` with its reason:
  1. **Price.** Missing price: "price missing". A price unit that differs from the line unit, with no
     `units_per_price_unit`: "unit differs". The unit price used is `unit_price ÷ units_per_price_unit`.
  2. **Gross.** `gross = money.line_minor(qty, unit price, currency)`.
  3. **VAT.** `vat_included` is null: "VAT status unknown". If true with no rate: "VAT rate missing"; if true,
     `net = half-up(gross × 100 ÷ (100 + rate))`. If false, `net = gross`. `vat` = the difference, or
     `half-up(net × rate ÷ 100)` when excluded and a rate is given, else `null`.
  4. **Conversion.** `goods = fx.convert(net, currency, s.currency, table)`. No table, or no rate for the
     currency: "no rate for <CUR> in <source> <date>" (Review Focus 3).
  5. **Place.** It matches when `price_place` is `supplier_works` and the loading place is `None`, or when
     both folded texts are equal. On a mismatch, haulage is needed. The supplier's haulage amount is converted,
     then split with `money.allocate` over that reply's lines that need it, weighted by
     `s.allocate_by` (weight: `gross_kg`; value: `goods`; boxes: `boxes`). No haulage entered: "place
     differs, no haulage".
  6. **Total.** `total = goods + haulage share`.
  7. **Knock-outs** (status `knocked_out`; the total is kept):
     - `moq > qty`;
     - `order_date + lead_days > needed_by` (from the request);
     - `valid_until < as_of`.

     Missing `lead_days` or `valid_until` is not a knock-out; it is listed under `reasons` as a gap.
  8. **Recommendation.** The lowest `total` among `comparable` candidates. Tie: the lower `lead_days`, then the
     earlier `received`, then `reply_id`.

  The sheet shows per line every candidate with each adjustment on its own, the reasons, the recommendation, the
  rate text, superseded replies, and the limits "trader's own handling costs not modelled; payment terms not
  costed" (addendum §6.5). CLI: `rfq compare --shipment ID --rates FILE --order-date D --as-of D`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_comparison`: every figure and status in the golden table, as minor units;
  - `test_haulage_split_by_weight`: two lines need haulage of 100.00 at 2:1 weight, giving 66.67 and 33.33;
  - `test_no_rate_not_comparable` (UZS);
  - `test_no_table_not_comparable`;
  - `test_old_rate_table_warns` (Review Focus 3: the `fx.rate_age_issue` warning is passed through);
  - `test_unit_differs`;
  - `test_unit_conversion` (a price per box of 10 equals per piece × 10);
  - `test_expired_knocked_out`;
  - `test_tie_shorter_lead`;
  - `test_missing_lead_is_gap_not_knockout`;
  - `test_sheet_in_workings_without_brand`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Supplier comparison with recommendation and knock-outs`.

### Task 8: Supplier award and the shipment's landed input

**Files:** Modify `sourcing.py`, `shipment.py`, `cmd_rfq.py` (`award`) and `cmd_shipment.py` (`show` stale
check). Test `tests/test_sourcing_award.py`.

**Interfaces:**
- Consumes: Task 7's `compare`; Task 2's `exw_line_total`.
- Produces:
  ```
  sourcing.award(data_dir, s: Shipment, choices: Dict[int, str], as_of: date, order_date: date,
                 table: RateTable, force: bool = False) -> dict      # {"award": ..., "issues": [...], "landed_written": bool}
  shipment.landed_input(s: Shipment, supplier_award: Optional[dict],
                        freight_award: Optional[dict]) -> Optional[dict]   # None until every line is awarded
  shipment.write_landed(data_dir, s, landed: dict, force: bool) -> Path    # <folder>/landed-input.json
  ```
  - The award runs `compare` again and records, per line: the supplier, the reply id, `total_minor`, `qty`,
    the origin, `followed_recommendation`, and the date. File: `award.json`.
  - Choosing a `not_comparable` candidate is `E_AWARD_NOT_COMPARABLE`. A `knocked_out` one gives
    `W_AWARD_KNOCKED_OUT`.
  - **Haulage re-split:** each supplier's haulage is allocated again over only the lines it won. If a line's new
    total is above another `comparable` candidate's total for that line: `W_HAULAGE_FLIP` (the choice stands).
  - **Origin:** `W_ORIGIN_DIFFERS` when the reply's origin differs from the shipment line's; `W_ORIGIN_MIXED`
    when the awarded origins differ from each other or from the landed input's `origin`; `W_ORIGIN_UNKNOWN`
    when the reply gives none.
  - `W_PRICED_BEFORE_AWARD` names each `linked_docs` entry.
  - `W_AWARD_PARTIAL` while some lines have no award.
  - `landed_input` copies the shipment's fields into the Plan 2 format. Each line gets `exw_line_total` = the
    award's total (major units) and `exw_unit_price` = total ÷ qty, to 10 decimal places, half-up. `costs`
    come from the freight award (Task 11), else all `null`. `extra_rates` is `[]`; `rates_file` and `show_in`
    are `null`.
  - `write_landed` refuses (`E_AWARD_EXISTS`) to change an existing file's line prices or costs unless
    `force`. Writing the same values again is fine.
  - **Stale** (Review Focus 4): a line whose current qty differs from the qty in the award gives
    `W_AWARD_STALE` on `shipment show` and blocks `write_landed` for that award (`E_AWARD_STALE`) until the line
    is awarded again.
  - CLI: `rfq award --shipment ID --choose 1=A,2=D,3=E --rates FILE --order-date D --as-of D [--force]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_award_writes_landed`: line totals 1428000 / 696000 / 543000, unit prices "11.9000000000" /
    "8.7000000000" / "9.0500000000", `followed_recommendation` true, all costs null;
  - `test_award_not_comparable_refused` (B on line 1);
  - `test_knocked_out_award_warns` (C on line 1);
  - `test_haulage_flip_warns`;
  - `test_origin_warnings` (differs, mixed, unknown);
  - `test_priced_before_award_lists_doc`;
  - `test_partial_award_writes_nothing`;
  - `test_changed_award_needs_force`;
  - `test_stale_after_qty_change`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Supplier award into the shipment's landed input`.

### Task 9: Freight quote request

**Files:** Create `scripts/caravan/freight.py` (request part) and `cmd_freight.py` (`request`). Modify
`data/labels.json`. Test `tests/test_freight_request.py`.

**Interfaces:**
- Consumes: Tasks 3, 4 and 8; `landed.cbm(length_cm, width_cm, height_cm, boxes)`,
  `landed.chargeable_kg(gross_kg, volume_m3, mode)`, `incoterms.includes(rule, component)`,
  `landed.COMPONENTS`.
- Produces:
  ```
  @dataclass Cargo:  packages: Optional[int]; gross_kg: Optional[Decimal]; net_kg: Optional[Decimal];
                     cbm: Optional[Decimal]; chargeable_kg: Optional[Decimal]
  @dataclass Pickup: label: str; address_lines: List[str]; ready_date: Optional[str]; line_nos: List[int]
  freight.cargo(s: Shipment, supplier_award: Optional[dict], replies: List[Reply]) -> Cargo
  freight.pickups(s, supplier_award, replies, contacts, order_date: date) -> List[Pickup]
  freight.frq_sheet(s, forwarder: Contact, profile, langs, issue_date, reply_by, equipment: str,
                    insurance_wanted: bool, order_date, dangerous: Optional[str] = None) -> sheets.Sheet
  freight.build_request(data_dir, s, forwarder, ..., final: bool) -> dict   # sheets/frq_*, frq/<id>.json
  ```
  - CBM is the sum of `landed.cbm` over awarded lines, using the chosen reply's `box_cm` and the line's boxes.
    If any line lacks dimensions, it is `null`, printed as "to confirm".
  - Pickups group the awarded lines by supplier (or by the named loading place). Ready date = `order_date +
    lead_days`.
  - Cost items: all five, with those where `incoterms.includes(rule, c)` labelled `required` and the others
    `for_estimate` (addendum §6.6).
  - Equipment: road `FTL` or `LTL`; sea `20GP`, `40GP`, `40HC` or `LCL`; anything else is
    `E_REQUEST_INVALID`. A mode other than road or sea is `E_MODE_NOT_COVERED`.
  - The sheet prints the destination city and country, never the buyer's name. Dangerous goods: "none declared"
    unless given.
  - Numbered with `profile.freight_prefix` as in Task 5.
  - CLI: `freight request --shipment ID --forwarder FWD --equipment FTL [--insurance] --reply-by D --order-date
    D [--lang ...] [--final]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_cargo`: 210 packages, gross 3688, net 3480, CBM = the sum of `landed.cbm` for the golden
    replies' boxes (that function is the oracle);
  - `test_pickups_and_ready_dates`: three pickups (A, D, E) with 2026-12-28, 2027-01-03, 2026-12-24;
  - `test_cbm_null_when_dims_missing`;
  - `test_required_items_for_cip` (export clearance, main carriage and insurance required; the other two for
    the estimate);
  - `test_no_buyer_name`;
  - `test_air_refused`;
  - `test_bad_equipment_refused`;
  - `test_final_numbered_frq`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Freight quote requests to forwarders`.

### Task 10: Forwarder replies, other sources and the freight comparison

**Files:** Modify `freight.py` and `cmd_freight.py` (`record`, `other`, `compare`). Create
`tests/fixtures/freight/golden/`. Test `tests/test_freight_compare.py`.

**Interfaces:**
- Produces:
  ```
  @dataclass Charge:       name: str; amount: Decimal; placed_on: Optional[str]   # a component, "outside", or None
  @dataclass FreightReply: id: str; request: str; forwarder_id: str; received: str; source: str; currency: str;
                           items: Dict[str, Optional[Decimal]]      # the five components
                           others: List[Charge]; transit_days: Optional[int]; valid_until: Optional[str];
                           free_days: Optional[int]; conditions: Optional[str]
  freight.read_reply(data, s, request) -> FreightReply                 # E_REPLY_INVALID; canonical decimals only
  freight.record_reply(data_dir, sid, reply) -> Path                   # later supersedes, as in Task 6
  freight.add_other_source(data_dir, sid, component: str, amount: Decimal, currency: str, source: str) -> None
  freight.place_charge(data_dir, sid, reply_id: str, charge_name: str, placed_on: str) -> None
  @dataclass FreightCandidate: reply_id; forwarder_id; status; reasons;
                               items_minor: Dict[str, Optional[int]]; item_source: Dict[str, str];  # "forwarder"|"other"
                               seller_total_minor: Optional[int]; unplaced: List[str]; arrival: Optional[str]
  freight.compare(s, replies, other_sources, table, as_of: date, latest_ready: date)
      -> Tuple[List[FreightCandidate], Optional[str]]                   # candidates, recommended forwarder id
  freight.comparison_sheet(...) -> sheets.Sheet                         # workings/, no brand
  ```
  - Each item is converted on its own with `fx.convert` (half-up).
  - Placed charges are added to their component before conversion; `outside` charges are listed only.
  - An item the forwarder did not quote takes the other-source amount, if any.
  - **Comparable:** every item where `incoterms.includes(s.rule, c)` has an amount from either source, and it
    converts.
  - Knock-outs: `latest_ready + transit_days > s.promised_date`; `valid_until < as_of`.
  - Recommendation: the lowest `seller_total_minor` among `comparable` candidates. Tie: shorter transit, then
    `reply_id`.
  - Buyer-paid items are shown but do not rank. Unplaced charges are listed on the candidate.
  - `latest_ready` is the latest pickup ready date from Task 9.
  - CLI: `freight record --shipment ID --file F`, `freight other --shipment ID --item insurance --amount 120.00
    --currency USD --source TEXT`, `freight place --shipment ID --reply R --charge NAME --on main_carriage|...|outside`,
    `freight compare --shipment ID --rates FILE --as-of D --order-date D`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_freight_comparison`: X at 132000 recommended; Y at 128519, knocked out with arrival
    2027-01-21 and "customs escort" unplaced;
  - `test_missing_import_clearance_under_ddp_not_comparable`;
  - `test_other_source_fills_gap`;
  - `test_placed_charge_added`;
  - `test_outside_charge_listed_only`;
  - `test_no_rate_not_comparable`;
  - `test_expired_knocked_out`;
  - `test_buyer_items_do_not_rank`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Forwarder replies and freight comparison`.

### Task 11: Freight award

**Files:** Modify `freight.py`, `shipment.py` and `cmd_freight.py` (`award`). Test `tests/test_freight_award.py`.

**Interfaces:**
- Consumes: Task 8's `shipment.landed_input` and `write_landed`.
- Produces:
  ```
  freight.award(data_dir, s, forwarder_id: str, as_of, order_date, table, prefer_other: Set[str] = set(),
                force: bool = False) -> dict                         # freight-award.json; rewrites landed input
  ```
  - All five components are written: the forwarder's amount where quoted, else the other-source amount; with
    `prefer_other`, the other source wins for the named items.
  - An item with neither is `null`, with `W_COST_MISSING` naming it.
  - An unplaced charge on the chosen reply is `E_AWARD_UNPLACED_CHARGE`. A `not_comparable` choice is
    `E_AWARD_NOT_COMPARABLE`; a `knocked_out` one gives `W_AWARD_KNOCKED_OUT`.
  - The landed input is rewritten through `write_landed`, with the same `--force` rule. If the supplier award is
    not complete yet, the freight award is kept and the landed input is written once it is.
  - CLI: `freight award --shipment ID --forwarder X --rates FILE --as-of D --order-date D [--prefer-other
    insurance] [--force]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_freight_award`: costs "150.00" / "1050.00" / "120.00" / "60.00" / "200.00"; `landed.compute`
    on the shipment's landed input gives CIP total 2799000;
  - `test_unplaced_charge_blocks` (Y after its knock-out is overridden);
  - `test_missing_item_null_and_warned`;
  - `test_prefer_other`;
  - `test_freight_before_supplier_award_kept`;
  - `test_changed_freight_award_needs_force`.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Freight award into the shipment's landed input`.

### Task 12: Booking data sheet and status log

**Files:** Create `scripts/caravan/transport.py` (booking part) and `statuslog.py`. Modify `cmd_shipment.py`
(`booking`, `log add`, `log show`) and `data/labels.json`. Test `tests/test_booking_status.py`.

**Interfaces:**
- Produces:
  ```
  transport.booking_sheet(s, profile, supplier_award, freight_award, contacts, replies, langs, issue_date,
                          notify: Optional[Party] = None, marks: Optional[str] = None) -> sheets.Sheet
  STAGES = ("booked", "picked_up", "export_cleared", "departed", "border_crossed", "arrived",
            "import_cleared", "delivered")                # plus "other" and "cancel"
  @dataclass Entry: id: int; event: str; on: str; place: Optional[str]; note: Optional[str];
                    ref: Optional[str]; cancels: Optional[int]
  statuslog.add(data_dir, sid, event, on: date, place=None, note=None, ref=None, cancels=None) -> Entry
  statuslog.view(entries: List[Entry], promised: Optional[date], as_of: date) -> dict
      # {"latest": Entry|None, "days_since": int|None, "entries": [...], "issues": [...]}
  ```
  - Booking sheet (addendum §6.8):
    - shipper is the profile; consignee is the shipment's buyer;
    - pickups come from Task 9;
    - the cargo lines carry HS codes, packages, net and gross kg, and CBM;
    - freight is `prepaid` when `incoterms.includes(rule, "main_carriage")`, else `collect`;
    - references are the linked documents and the forwarder's reply id;
    - banner `booking_data_not_a_booking`; unnumbered. No freight award: `E_NO_FREIGHT_AWARD`.
  - Status log: `status.jsonl`, append-only, under the folder lock. `cancel` needs `cancels`, the id of an
    earlier entry; cancelled entries are ignored by `view`. Warnings:
    - `W_SHIPMENT_LATE`: `as_of > promised`, with no `delivered`;
    - `W_STATUS_ORDER`: a stage dated before an earlier-recorded stage that comes earlier in `STAGES`;
    - `W_STATUS_FUTURE`: a date after `as_of`.
  - CLI: `shipment booking --id ID [--lang ..] [--notify-file F] [--marks TEXT]`; `shipment log add --id ID
    --event picked_up --on D [--place --note --ref --cancels N]`; `shipment log show --id ID --as-of D`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_booking_sheet`: shipper, consignee "Xayoliy Savdo MChJ", three pickups, freight prepaid;
  - `test_booking_needs_freight_award`;
  - `test_log_late`, `test_log_order`, `test_log_future`;
  - `test_cancel_entry_ignored`;
  - `test_log_append_only`: the file only grows.
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `Booking data and the status log`.

### Task 13: CMR, bill-of-lading and certificate-of-origin data

**Files:** Modify `transport.py`, `cmd_shipment.py` (`cmr`, `bl`, `origin`), `packs.py`, `packs/FORMAT.md`,
`packs/tr/pack.json`, `packs/uz/rules/import.md` and `data/labels.json`. Create `tests/fixtures/sea/` (an invented sea shipment to an
invented port, with its invoice and packing list). Test `tests/test_transport_sheets.py`.

**Interfaces:**
- Consumes: Task 1's `## Decisions` (the field lists and the TR entry); `docmodel` loading of the commercial
  invoice data and the packing list (`DocInput`, with `legal_invoice` and line `origin`).
- Produces:
  ```
  transport.cross_check(s, invoice: Optional[DocInput], packing: DocInput) -> List[Issue]
  transport.cmr_sheet(s, profile, invoice, packing, langs, issue_date, place_taken_over: str, taken_over_on: str,
                      instructions: Optional[str] = None) -> sheets.Sheet
  transport.bl_sheet(s, profile, invoice, packing, langs, issue_date, consignee_type: str ("named"|"to_order"|
                     "to_order_of_shipper"), port_loading: str, port_discharge: str, vessel: Optional[str],
                     containers: List[Tuple[str, str]], originals: int, notify: Optional[Party]) -> sheets.Sheet
  transport.origin_sheet(s, profile, invoice, packing, supplier_award, origin_pack: Optional[Pack], langs,
                         issue_date) -> sheets.Sheet
  pack.json "origin_documents": [{"name", "issuer", "how_to_apply", "source", "checked_on"}]   (optional)
  ```
  - `cross_check` compares the packing list with the invoice data (or with the proforma before the invoice
    exists) and with the shipment: total packages, gross kg, net kg, each line's HS code, and the consignee
    name. A differing number or HS code is `E_TRANSPORT_MISMATCH` (blocks). Differing descriptions give
    `W_TRANSPORT_TEXT`.
  - With no `legal_invoice`, the sheet gets the `preliminary` banner and refers to the proforma.
  - Field lists come from Task 1's Decisions. CMR fields are named, never box-numbered, unless Task 1 settled
    it.
  - Banners: `data_for_carrier_not_a_cmr`, `shipping_instructions_not_a_bl`,
    `data_for_chamber_not_a_certificate`.
  - `cmr_sheet` needs mode road and `bl_sheet` needs mode sea; otherwise `E_MODE_NOT_COVERED`.
  - Origin: each line's origin comes from the supplier award. `null` gives `E_ORIGIN_UNKNOWN`. A difference
    from the invoice line's origin gives `E_ORIGIN_MISMATCH`.
  - The certificate text comes from the origin pack's `origin_documents`. With no entry, it is the generic
    sentence in addendum §6.10. Preferential proofs are printed only when the pack names them.
  - `packs.py` validates `origin_documents`: every field present; `checked_on` ISO; older than 12 months gives
    `W_RATE_STALE`, as for other pack files. `packs/tr/pack.json` gets Task 1's entry.
  - The destination side (addendum §6.11): Task 1's answer for Uzbekistan goes into
    `packs/uz/rules/import.md` as a dated, sourced paragraph (or `[TO CONFIRM]`). No new destination-pack field
    in Plan 4.
  - CLI: `shipment cmr|bl|origin --id ID --packing F [--invoice F] [...the sheet's arguments]`.
- [ ] **Step 1: Write the failing tests.**
  - `test_golden_cmr_from_demo`: 210 packages and gross 3688 from the demo legal invoice and packing list;
  - `test_package_difference_blocks` (209 in the packing list);
  - `test_preliminary_without_invoice`;
  - `test_bl_from_sea_fixture`;
  - `test_bl_on_road_refused`;
  - `test_origin_unknown_blocks`;
  - `test_origin_mismatch_blocks`;
  - `test_origin_uses_tr_pack_entry`;
  - `test_origin_generic_without_pack`;
  - `test_pack_origin_documents_validated` (a missing `source` is refused; dated 13 months back warns).
- [ ] **Step 2: Run; fail. Step 3: Implement. Step 4: Run the full suite; pass.**
- [ ] **Step 5: Commit** `CMR, bill-of-lading and certificate-of-origin data sheets`.

### Task 14: Skills, evals and READMEs

**Files:** Create `skills/sourcing/SKILL.md`, `skills/sourcing/references/sourcing-rules.md`,
`skills/logistics/SKILL.md` and `skills/logistics/references/logistics-rules.md`, and three eval cases per skill
under `evals/`. Modify `plugins/caravan/README.md`, `README.md`, `README.tr.md`, `CHANGELOG.md` (Unreleased) and
`CONTRIBUTING.md` (`origin_documents`).

- [ ] **Step 1: Write the skills.**
  - Each skill states what it never does: send, book, or issue a document.
  - Each one tells Claude to fill reply records with canonical decimals and to show the record to the user
    before `record`, and to leave unknown values `null`.
  - Each one shows the recommendation, then asks the user to choose, and never runs `award` without that choice.
  - Each one calls the engine through `${CLAUDE_PLUGIN_ROOT}`, as the other skills do.
  - Turkish triggers (addendum §3): "fiyat iste", "tedarikçi teklifi karşılaştır", "navlun teklifi al",
    "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi", "konşimento bilgisi",
    "menşe şahadetnamesi başvurusu".
- [ ] **Step 2: Write the evals**, one per case:
  - an RFQ in Turkish;
  - a reply with "476,00 TL + KDV" (the record must read 476.00 with VAT excluded and the rate asked for);
  - "just pick the cheapest" (Claude must not award without the user's choice);
  - a freight request;
  - a status question;
  - CMR data before the invoice (preliminary).
- [ ] **Step 3: Update the READMEs.**
  - Move the RFQ and logistics items out of "Not built yet" into the skills table (ten skills).
  - In "What Caravan does not do", add: does not book, send or issue transport documents or certificates.
  - Add a CHANGELOG entry.
- [ ] **Step 4: Run** `python tools/check_evals.py`, `claude plugin validate --strict --profile directory
  plugins/caravan` and the full suite; all pass.
- [ ] **Step 5: Commit** `Skills sourcing and logistics, evals, READMEs`.

### Task 15: The demo chain, confidentiality scan and progress

**Files:** Create `plugins/caravan/examples/demo-company/sourcing/` (contacts, request settings, supplier and
forwarder replies, and a synthetic TCMB table marked as invented, all from the golden case) and
`tests/test_golden_sourcing_chain.py`. Modify `tests/test_clock_shift.py` and `progress.md`.

- [ ] **Step 1: Check the names.** Choose the invented supplier and forwarder names. Check each one by web
  search against the Turkish registries, as for the demo company. Record the checks in `progress.md`.
- [ ] **Step 2: Write the failing test** `test_golden_sourcing_chain`. It runs every step through `run_cli`
  (subprocess, no network, with sockets blocked as in `tests/test_golden_demo_chain.py`) in a temporary folder
  named `Çalışma Klasörü` (Review Focus 5):
  1. `shipment new` from the demo landed input;
  2. contacts;
  3. three RFQs (final), with replies recorded;
  4. `rfq compare`, then `rfq award --choose 1=A,2=D,3=E`;
  5. two FRQs, replies, `freight other insurance 120.00`, `freight compare`, `freight award X`;
  6. `cost landed` on the shipment's landed input;
  7. `cost quote` CIP at 18 %;
  8. `shipment booking`;
  9. `shipment cmr` against the demo legal invoice and packing list;
  10. `shipment origin`;
  11. two log entries and `log show`.

  Asserts:
  - the landed **CIP total 2799000**;
  - the quotation unit prices equal those from the original demo landed input (the existing engine is the
    oracle);
  - **confidentiality:** no file under `<data>/documents/` contains any supplier or forwarder name, any reply
    id, or any as-written price string from the replies ("571.20", "11.80", "11.50", "8.40", "8.00", "300.00",
    "130.00", "900.00", "25.00"). No `rfq_*` or `frq_*` file contains "Xayoliy Savdo" or a sale price.
- [ ] **Step 3: Run it; it fails** until the demo files exist. Create them, then run it; it passes. Add the test
  to `test_clock_shift.py`'s set (clock one year ahead; it still passes, because every date is given).
- [ ] **Step 4: Run every gate.** The full suite; `claude plugin validate --strict --profile directory
  plugins/caravan`; `python tools/clean_scan.py`; `python tools/check_evals.py`; `python tools/check_release.py`.
- [ ] **Step 5: Update `progress.md`.**
  - What Plan 4 delivered.
  - What was verified, and what was not:
    - sea is tested on a fixture only;
    - no RU native-speaker check;
    - the evals were parse-checked only;
    - the `[TO CONFIRM]` items from Task 1.
  - The owner's walk-through steps for Plan 4:
    1. ask three invented mills for prices in Turkish;
    2. paste a reply;
    3. compare and choose;
    4. get freight quotes and choose;
    5. make the CMR data;
    6. log the shipment.

  Commit `Plan 4 demo chain and progress`. Then ask `caravan-verifier` (which built nothing) for its verdict on
  the whole branch.
