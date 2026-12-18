# Caravan — design addendum for Plan 4, part B: global features

Date: 2026-12-13 · Status: **draft for the owner's review** · Adds to `2026-12-05-caravan-design.md` ("the design")
and to `2026-12-13-caravan-plan-4-sourcing-logistics-design.md` ("part A"). Where this addendum and either of them
disagree, this addendum wins for the parts it covers.

## 1. Intent and why

The owner, 2026-12-13: "Turkey is ok but the skills has not to be tight for Turkey. All those 5 are ok and I think
has to be added to make Caravan better for global use. Add those to plan 4."

So five groups join Plan 4, and **every one must work for an exporter in any country**:

1. **Going global:** a skill that helps a user write a pack for a new country; the seller side driven by the
   origin pack, not by Türkiye; correspondence drafts in the buyer's language from the deal's own figures.
2. **Getting paid:** a letter-of-credit pre-check; a receivables and payment-terms tracker; the deadline for
   bringing export proceeds home, per origin pack.
3. **Money back from the state:** export VAT refund data and document lists; incentive and inward-processing
   commitments.
4. **Rules before shipping:** a rules-of-origin (FTA) check; product requirements by destination; a first-pass
   dual-use screen against lists the user imports.
5. **Running the desk:** a deal page and a pipeline; a container and pallet planner; price and margin history; a
   sales-contract draft from the agreed proforma.

Today the seller side assumes a Turkish seller (MASAK, the KDV note, TCMB, Turkish number formats; §7 lists 24
places). Part B fixes that first, because every new feature would otherwise copy the assumption.

**The rule for all of it:** country facts live in packs, with `source` and `checked_on`. The engine and the skill
text name no country. Türkiye and Uzbekistan stay as example packs only.

## 2. Goals

| # | Skill (new unless marked) | The user asks | The user gets |
|---|---|---|---|
| 10 | `pack-builder` | "Add a pack for Kenya" | a guided interview, a pack folder from `pack new`, every value with a source or marked `[TO CONFIRM]`, `pack check` clean |
| 11 | `correspondence` | "Write the payment reminder in Russian" | a draft in any language, whose every figure the engine checked against the deal; saved as "DRAFT — NOT SENT" |
| 12 | `getting-paid` | "Check the LC against our documents" / "Who owes us?" / "When must the money be home?" | an LC discrepancy list with UCP 600 / ISBP article numbers; open, due and late amounts, advance vs balance, FX exposure; the proceeds deadline per invoice |
| 13 | `state-refunds` | "VAT refund file for November" / "How far is our inward-processing commitment?" | refund data and the pack's document checklist; commitment progress, what is left, days left |
| 14 | `rules-check` | "Does the towel set qualify under the FTA?" / "What must the label say?" / "Any export-control issue?" | origin rule met / not met / cannot tell with the BOM workings, duty saved, proof needed; the pack's product requirements; dual-use hits or "no hit in the lists you imported" |
| 15 | `deal-desk` | "Show deal 7" / "Where is everything?" / "How have prices moved for this buyer?" | one page per deal, a pipeline view, price and margin history |
| — | `logistics` (part A, extended) | "How many pallets, which container?" | a load plan: pallets, boxes per pallet, CBM, loading metres, weight vs payload, fits or not |
| — | `export-documents` (extended) | "Draft the sales contract" | a contract draft from the proforma, naming the Incoterms rule and the CISG position, marked for legal review |

Turkish triggers as before ("ödeme hatırlatması yaz", "akreditif kontrol", "KDV iadesi", "menşe kuralı",
"palet planı", "fiyat geçmişi" and the like). Triggers may name a country; the instructions do not.

## 3. Changes to non-goals (design §4, part A §4)

- "The books (v2): collections and receivables ageing" becomes: **receivables from Caravan's own invoices and the
  payments the user records are in; reading the company's ledgers stays v2.**
- "Payments, letters of credit" becomes: **Caravan pre-checks documents against an LC and tracks what is owed;
  it never pays, collects, presents to a bank, or talks to a bank.**
- "Classifying goods under export-control lists" stays out. New: a first-pass screen against lists the user
  imports, which can only say "possible hit, check" or "no hit in these lists".
- New, explicit: Caravan does not file a VAT refund claim, an incentive application or a closure of an
  inward-processing authorisation. It prepares data and checklists.
- New, explicit: Caravan does not decide preferential origin. It shows whether the user's data meets a rule as
  the pack records it.
- New, explicit: the sales contract is a draft for the user's lawyer; Caravan never picks the law or the court.

## 4. Anti-goals (added to design §5 and part A §5)

- **A legal opinion.** No output says "compliant", "originating", "not controlled", "refund due" or "valid
  contract". The strongest words are "meets the rule on the data given", "no discrepancy found in the checks
  Caravan ran", "no hit in the lists you imported on <date>". Each such line lists what was not checked.
- **"Nothing required" from silence.** A pack with no requirement row, no deadline or no list for a case says
  "nothing recorded in the <cc> pack; check your rules", never "none".
- **Sending.** Drafts, contracts, reminders and refund files are files. Caravan never emails, uploads or files.
- **A missing value counted as 0.** A payment not recorded is not "paid 0"; an unknown material origin is not
  "originating"; an untranscribed LC field is "not given", and every check that needs it says "not run".
- **A figure Claude typed.** Every amount, date, quantity and percent in a draft or contract comes from the
  engine's fact block and is checked again in the finished file (§6.4).
- **A country in the engine or the skill text.** A test greps both for country names, list names and tax names
  (§9, G1).
- **Copied licensed text.** UCP 600 and ISBP are cited by article or paragraph only. No ICC model-contract text,
  no Incoterms text, no copied control list, no FTA annex text beyond the rule's own short legal formula.
- **Leaking workings.** Margins, supplier prices and refund figures stay in `workings/`; a buyer-facing draft
  is scanned for them as in part A §7.3.

## 5. Shared mechanisms (reused from part A)

- **Sheet renderer with read-back** (part A §6.1) for every new sheet; a mismatch blocks.
- **The shipment folder** `caravan-data/shipments/<id>/` is the deal file (Claude's call: one id). New files:
  `terms.json`, `payments.jsonl`, `lc/`, `drafts/`, `contract/`, `origin-check/`, `requirements.json`,
  `controls.json`, `loadplan/`.
- **Pack fields with `source` + `checked_on`**, `W_RATE_STALE` after 12 months (`packs/FORMAT.md`).
- **Records Claude fills, the user confirms** (part A §6.4): LC terms, payment terms, BOMs, purchase invoices.
- **Append-only logs** (part A §6.9): payments, price history, commitment links; corrected by a cancelling entry.

## 6. How it works

### 6.1 Pack builder (group 1)

- **Reads:** the user's answers and official pages. **Writes:** `<data>/packs/<cc>/`, never the plugin folder.
- **Engine:** `pack new <cc> --roles origin,destination` writes a skeleton: `pack.json`, an empty `rates.csv`
  and `fees.json` for a destination, `texts.json` with every origin key (§6.3) set to `"status": "to_confirm"`.
  `pack check` stays the gate. New `pack status <cc>` counts `to_confirm` entries and stale ones.
- **Pack fields:** any entry may carry `"status": "to_confirm"` (Claude's call). Such a value is shown with
  `[TO CONFIRM]`, raises `W_PACK_TO_CONFIRM` where used, and keeps any verdict that rests on it from "go".
- **Skill:** interview by role, one topic at a time (currency and rate table, legal invoice, national lists,
  proceeds deadline, VAT refund, incentives; for a destination: duty, VAT, fees, requirements, agreements).
  Claude proposes text in Caravan's own words with the source link; the user confirms each. No value without a
  source; a value the user cannot source stays `to_confirm`.
- **Checks:** `pack check` clean; no JSON numbers; no copied tariff or legal text (the skill says so, and the
  existing pack-author checks run).

### 6.2 Seller side driven by the origin pack (group 1)

Every item in §7 moves from code or skill text into the origin pack or into a neutral form. With no origin pack
the seller runs in **generic origin mode**: ECB or an imported rate table, no national code list, the user names
any national list, and "nothing recorded" for proceeds, refunds and incentives.

### 6.3 Origin pack additions (`texts.json` and `pack.json`)

All optional; each with `source`, `checked_on`, and `status` when unconfirmed.

| Key | Holds | Used by |
|---|---|---|
| `invoice_notes` | list of text keys printed on the invoice data sheet (TR: the export-exemption wording, with its code in `value`) | export-documents (replaces the KDV code path) |
| `legal_invoice_rule` | name and rule of the legal invoice system (TR: the current `e_invoice_rule`, renamed) | setup, quotation, export-documents |
| `national_lists` | `[{key, name, links, text}]`: the lists a seller must check by hand (TR: MASAK) | buyer-check, feasibility |
| `export_declaration_note` | what the export declaration needs shown apart | quotation (replaces checks.py:169 text) |
| `export_proceeds_deadline` | `value` days, `counted_from` (`export_date`, `invoice_date` or `customs_exit`), text | getting-paid |
| `vat_refund` | document checklist `[{key, text}]`, period, an optional ceiling rule, the conversion rule as text | state-refunds |
| `incentives` | schemes `[{key, name, kind: "inward_processing" or "support", text}]` | state-refunds |
| `export_control` | the licensing authority, link, catch-all text | rules-check |
| `number_format`, `legacy_encoding` (pack.json) | how the country's spreadsheets write numbers; the code page of old CSVs | product and BOM import |
| `cisg` (pack.json, both roles) | `true` / `false`, source: the UNCITRAL status page | contract |

`fx_source` gains `"file"`: the user imports a rate table as CSV (date, currency, rate, units, source URL) with
new `fx import-csv`. Any central bank works without new code. Claude's call.

### 6.4 Correspondence drafts (group 1)

- **Reads:** the shipment folder (proforma, invoice, terms, payments, status log, LC record).
- **Writes:** `shipments/<id>/drafts/<kind>-<date>-<lang>.md` plus its fact block.
- **Engine:** `draft facts <id> --kind <kind> --lang <code>` gives a fact block: each figure with its formatted
  form in that language (numbers, dates, currency). Kinds: offer cover, proforma cover, payment reminder,
  shipment advice, document dispatch note, LC amendment request, supplier follow-up. `draft check <file>`
  finds every number, date and currency code in the draft and matches it to the block; an unmatched figure is
  `E_DRAFT_FIGURE`, a workings figure or a supplier or forwarder name is `E_DRAFT_LEAK`.
- **Languages:** Claude writes in any language. Number formats come from a small core table (en, tr, ru today,
  plus the pack's `number_format`); an unknown language gets plain `19488.00 USD`. Claude's call.
- **Skill:** builds the facts, writes the text, runs the check, shows the draft marked "DRAFT — NOT SENT".
- **Checks:** a planted wrong figure and a planted supplier price are caught.

### 6.5 Letter-of-credit pre-check (group 2)

- **Reads:** the LC as the user pastes it; Claude fills `lc/terms.json` by field (amount and currency,
  tolerance, applicant, beneficiary, expiry date and place, latest shipment date, presentation period, partial
  shipments, transhipment, places of taking in charge and delivery, goods description, Incoterms rule, documents
  required, insurance terms). Field tags such as MT700's `32B` may be recorded beside each field. The user
  confirms the record.
- **Checks run** against the commercial invoice, packing list, transport data (part A §6.10), origin data and
  the status log: amount and currency (UCP 600 Art. 18, 30); tolerance on amount and quantity (Art. 30); names
  of applicant and beneficiary on the invoice (Art. 18); goods description on the invoice (Art. 18); data that
  conflicts between documents (Art. 14); shipment date by the latest date; presentation within the period and
  before expiry (Art. 14, 29); partial shipments (Art. 31); transport document by mode (Art. 19 to 24); insurance
  amount and cover dates (Art. 28); documents required vs documents the user has. ISBP (ICC Publication 821,
  edition `[TO CONFIRM]`) by paragraph number where Caravan's own summary of the point needs it.
- **Writes:** `lc/check-<date>` sheet in `workings/`: each discrepancy with the document, the LC field, the
  figures on both sides and the article; then the checks not run (signatures, originals, stamps, the bank's own
  reading).
- **Engine:** `lc record`, `lc check <id>`. A transcribed field missing means its checks say "not run".
- **Result words:** "N discrepancies found" or "no discrepancy found in the checks Caravan ran". Never
  "compliant". The article list is Caravan's own short words per article, no UCP text (licence).

### 6.6 Receivables and payment terms (group 2)

- **Reads:** final commercial invoices and legal-invoice data (design §6.2), `terms.json`, `payments.jsonl`,
  saved rate tables.
- **Terms:** Claude turns "30 % advance, 70 % against documents" into parts: `[{part, percent, due}]`, where
  `due` is a date, "before shipment", "against documents" (due on the documents date the user records) or
  "N days after <invoice | shipment | documents>". Percents must total 100; amounts split by largest remainder.
- **Payments:** date, amount, currency, bank charges as stated, reference, the invoice and part it settles.
  A short payment stays open; Caravan never writes it off.
- **Writes:** `workings/receivables-<date>` sheet: per invoice and part: due date, received, open, days late,
  bucket (not due, 1–30, 31–60, 61–90, over 90); totals per currency; **FX exposure**: open amounts in each
  currency, converted to the home currency (profile `home_currency`, default the origin pack's) at the latest
  saved table, rate date printed; no table, "not converted", never 0. An optional `--shift 5` shows the open
  amount at ±5 %.
- **Engine:** `pay terms`, `pay record`, `pay status`. Module `receivables.py`.

### 6.7 Export-proceeds deadline (group 2)

- Per invoice: the deadline from the origin pack's `export_proceeds_deadline` and the date it counts from,
  the amount received so far, days left. Warns 30 days before (Claude's call) and when passed with money open.
  No pack entry: "no deadline recorded for <cc>; check your rules". Part of `pay status`.

### 6.8 VAT refund data (group 3)

- **Reads:** the period's export invoices; purchase invoices the user records (`purchases.jsonl`: supplier,
  number, date, net, VAT rate, VAT amount, currency, linked shipment). Part A's awarded supplier replies prefill
  them; the supplier's own invoice wins.
- **Writes:** `workings/vat-refund-<period>` sheet: exports by invoice (in home currency, conversion rule from
  the pack as text), input VAT linked to them, totals; the pack's checklist with each document marked present,
  missing or not applicable by the user.
- **Words:** "input VAT recorded: X". If the pack has a ceiling rule, "ceiling by the pack's rule: Y, for your
  accountant". Never "refund due". Module `vatrefund.py`, command `refund build`.

### 6.9 Incentives and inward-processing commitments (group 3)

- **Reads:** a commitment record the user enters (scheme key from the pack, authorisation number, issue date,
  deadline, committed export value and currency and/or quantities per product, inputs allowed duty-free with
  quantities); links to export invoices and to import entries the user records.
- **Writes:** `workings/commitment-<id>` sheet: done and left by value and quantity, days left, warnings at the
  pack's threshold or 60 days (Claude's call), inputs used vs allowed. Module `commitments.py`.
- The pack gives the scheme's name and rules as text; the engine only counts.

### 6.10 Rules-of-origin and FTA check (group 4)

- **Pack data (destination pack, Claude's call: the importing side grants the rate):**
  `agreements/<name>.json`: parties, proof of origin, cumulation and tolerance as text, and rules by HS prefix.
  A rule is a small expression: `{"any": [...]}`, `{"all": [...]}` over atoms `cc`, `cth`, `ctsh`,
  `max_nom_percent` (of `exw` or `fob`), `min_rvc_percent`, `wholly_obtained`, and `manual` (a process rule
  shown for the user to judge). Preferential rates stay as `regime` rows in `rates.csv`.
- **Reads:** the user's BOM per product: materials with HS code, value, currency, origin (`originating`,
  `non_originating`, `unknown`); the ex-works or FOB price. Unknown origin counts as non-originating (Claude's
  call, the conservative reading).
- **Writes:** `origin-check/<sku>` sheet: each atom met, not met or cannot tell, with the workings (headings
  compared, NOM share); overall "meets the rule on the data given" / "does not" / "cannot tell"; **duty saved**
  by running the landed cost twice (standard and agreement regime) on the same input; the proof the agreement
  names. Module `origin_rules.py`, command `origin check`.

### 6.11 Product requirements by destination (group 4)

- **Pack data:** `requirements.csv`: `code,kind,requirement,language,source,checked_on,status,note`; `kind` is
  `certification`, `label_language`, `marking` or `other`. Every row whose code is a prefix of the line's code
  applies (they add up; Claude's call).
- **Writes:** `requirements.json` in the shipment and a section on the deal page. No row: "nothing recorded".

### 6.12 Dual-use first-pass screen (group 4)

- **Lists:** imported by the user, like sanctions lists: `controls import <file> --list "<name>" --source <url>
  --published <date>`. CSV: entry, HS codes (a correlation the list's publisher gives, or the user's), keywords,
  note. Stored in `caravan-data/controls/`. None ship.
- **Screen:** per line, HS prefix hits and folded keyword hits; the existing CHPL flag joins them. Result
  "possible hit: <list> <entry>, check with <authority from the origin pack>" or "no hit in <lists> imported on
  <dates>". A list older than 90 days warns (Claude's call). No list imported: "not screened".
- Module `controls.py`, command `controls screen <id>`.

### 6.13 Deal page and pipeline (group 5)

- **Deal page** `deal page <id>`: buyer, destination, rule and place, currency; the **stage**, derived from
  records, never typed (quoted, proforma, contract, advance in, shipped, documents out, paid, closed); documents
  with numbers and dates; invoice total, received, open, next due; LC result; latest shipment event; origin,
  requirements and controls results; open warnings; next steps. No margins.
- **Pipeline** `deal pipeline`: one row per deal: stage, value, open amount, next date, warnings count.
- Internal sheets in `caravan-data/desk/`. Module `deals.py`.

### 6.14 Container and pallet planner (group 5)

- **Reads:** per line the box size (mm), boxes, gross kg per box (from the product list or part A's packing
  data), a no-stack flag; pallet type and tare (user), maximum load height; equipment from
  `data/equipment.json` (20', 40', 40' high cube, 13.6 m trailer: inner size and payload, "typical, your
  carrier's figures win", with source and date).
- **Method (Claude's call, simple and stated):** per product, the better of two box orientations on the pallet,
  layers up to the height; no mixed pallets; pallets on the floor in the better of two uniform grids, single
  stacked unless the user allows two high. The sheet says a loader may fit more.
- **Writes:** `loadplan/` sheet: pallets per product, boxes per pallet, layers, pallet height, CBM, loading
  metres (road), floor places used, weight vs payload, "fits" or "does not fit: needs …". Module `loadplan.py`.

### 6.15 Price and margin history (group 5)

- **Writes:** `caravan-data/workings/history.jsonl`, appended when a quotation, proforma or invoice is made final:
  date, buyer, SKU, quantity, unit price, currency, rule, document number, the unit cost from the linked landed
  result. Margin on the price, as `pricing.py` reads it.
- **Shows:** per buyer and SKU, per SKU across buyers: price, cost, margin, change in points. Warns on a price
  below cost. Internal only. Command `history show`.

### 6.16 Sales-contract draft (group 5)

- **Reads:** the agreed proforma (final), profile, buyer, terms, packs' `cisg`.
- **Writes:** `contract/` HTML and Excel through the sheet renderer, EN/TR/RU labels, Caravan's own plain clause
  headings and short text: parties, goods, price and total, "CIP Tashkent, Incoterms® 2020" (rule and place only),
  delivery period, packing and marking, payment terms, documents, inspection, risk "as the named Incoterms rule
  sets", CISG, governing law, disputes, language, signatures. Marked "DRAFT FOR LEGAL REVIEW".
- **CISG line:** both packs `cisg: true` → "the CISG applies unless the parties exclude it"; either unknown →
  `[TO CONFIRM]`; the user may exclude it. Governing law and disputes stay blank (`W_CONTRACT_BLANK`) unless the
  user writes them.
- **Checks:** lines and total equal the proforma to the minor unit; read-back; no ICC text.

## 7. The global-neutrality change: every TR assumption found

Found by searching the engine (`plugins/caravan/scripts/caravan/`), the skills and the packs on `build/plan-4`
on 2026-12-13. **24 places.** Each is fixed in Task 16 (engine), Task 17 (packs) or Task 19 (skill text).

| # | Where | What assumes Türkiye | Becomes |
|---|---|---|---|
| E1 | `buyer.py:149` | the hand check is MASAK when the seller is TR **or unknown** | the origin pack's `national_lists`; unknown seller: the user names the list |
| E2 | `cmd_buyer.py:163` | `MASAK_LINKS` hard-coded | `links` of the pack's list entry |
| E3 | `cmd_buyer.py:358` | statement names "the Turkish asset-freeze lists" | the list's `name` from the pack |
| E4 | `cmd_buyer.py:394` | `buyer masak` is a first-class command | `buyer national --list <key>`; `masak` kept as an alias for old data |
| E5 | `report.py:30`, `report.py:134` | `HAND_KEYS` and a missing hand check default to `"masak"` | one key `national`, list named in the record |
| E6 | `feasibility.py:32`, `:408-413` | the five lists include `"masak"` | `national` |
| E7 | `docextras.py:15`, `:52` | the invoice note exists only when the seller is TR, key `kdv_export_exemption` | the origin pack's `invoice_notes`, any country |
| E8 | `readback.py:33-52`, `render_html.py:251-254`, `render_xlsx.py:92-93` | the note is modelled as KDV with a "GIB code" | a neutral `origin_note` with an optional code |
| E9 | `checks.py:169` | `W_COSTS_IN_PRICES` names "the Turkish export declaration" | neutral text, plus the pack's `export_declaration_note` |
| E10 | `packs.py:24`, `fx.py:107-148`, `data/sources.json` | rate tables only from TCMB, CBU, ECB | `fx_source: "file"` and `fx import-csv` |
| E11 | `numread.py:60-122` | numbers read only as Turkish `1.234,56` or US `1,234.56` | a format table (adds `1 234,56`, `1'234.56`, `1,23,456.78`), the pack's `number_format` decides ties |
| E12 | `products.py:66-80` | a non-UTF-8 file is read as Windows-1254 Turkish only | the pack's `legacy_encoding` (e.g. cp1251, cp1252), then a clear error |
| E13 | `docmodel.py:17`, `profile.py:13`, `money.py:8-12`, `words.py:167`, `readback.py:189`, `cmd_rfq.py:12`, `data/labels.json` | documents only in EN, TR, RU | stays for documents in part B; drafts (§6.4) work in any language; adding a label language is a data task (§12) |
| E14 | `report.py:22` | reports only in EN and TR | same as E13 |
| P1 | `packs/tr/texts.json` keys `kdv_export_exemption`, `e_invoice_rule` | country-named keys the engine looks up | generic keys `invoice_notes`, `legal_invoice_rule`; TR pack migrated |
| S1 | `SKILL.md:9-10` of all eight skills (setup, market-research, buyer-check, hs-code, landed-cost, quotation, export-documents, feasibility); `setup/SKILL.md:19`, `export-documents/SKILL.md:27` | "usually Turkish"; "Turkish letters" in paths | "the user's language"; "letters outside English" |
| S2 | `setup/SKILL.md:17-18`, `quotation/SKILL.md:30`, `export-documents/SKILL.md:21-22`, `document-rules.md:41` | the legal invoice is "e-Fatura / e-Arşiv in Türkiye" | "the legal invoice your country requires (the origin pack names it)" |
| S3 | `export-documents/SKILL.md:97-102`, `document-rules.md:52-62` | the KDV note and "Türkiye rules" point at `packs/tr` | "the origin pack's notes, rules and deadline" |
| S4 | `buyer-check/SKILL.md:3`, `:79-96`; `without-python.md:14`; `findings-file.md:4` | MASAK is the default hand step | the origin pack's national lists |
| S5 | `market-research/SKILL.md:38` | origin "usually `TR`" | the profile's country |
| S6 | `hs-code/SKILL.md:3`, `:47`; `hs-rules.md:8` | "GTİP" in the description, "national 12-digit code" | "national code, length per pack"; GTİP only as a trigger word |
| S7 | `quotation/SKILL.md:59` | "the Turkish export declaration" | the pack's `export_declaration_note` |
| S8 | `landed-cost/SKILL.md:80` | rate source examples tied to TR and UZ | "the pack's `fx_source`, or an imported table" |
| S9 | `feasibility/SKILL.md:46`, `:81`; `inputs.md:12` | "its MASAK check" | "its national-list check" |

Kept: `profile.py:37` `tax_office` (optional); the name folding in `countries.py:18` (serves buyers, not the
seller; more scripts later); `cmd_market.py:392` (an example); UZ `base_rate_origins` (already pack data).

## 8. Approaches considered

1. **Generic engine modules, country rules as pack data, sheets through part A's renderer. Recommended.** One
   module per feature, no country in code, every figure checked and read back. Adding a country stays a data
   task, which the pack builder guides. Cost: the largest plan yet (19 tasks).
2. **Skills only: Claude reasons from pack Markdown; the engine does money only.** Smaller, but an LC check, a
   receivables ageing or a load plan without engine checks breaks Caravan's founding rule (design §5: no figure
   the engine did not check). Rejected.
3. **Packs may ship Python for national rules.** Flexible, but adding a country would need code, and running
   code from a user's pack folder in a public plugin is a security risk. Rejected.

## 9. How success is checked (written before building)

All golden cases run offline on the fictional demo (design §7.4; part A's demo chain) or on fixtures marked
fictional. Rates are synthetic fixtures.

- **G1 Neutrality.** A fictional origin pack `zz` (country `ZZ`, a user-assigned ISO code): national list
  "ZZ asset list", proceeds 120 days from export date, one invoice note, `fx_source: "file"`, `number_format`
  `1 234,56`. A seller with country ZZ runs the demo chain: proforma total **27,840.00 USD** and landed CIP
  **27,990.00 USD** unchanged; no output contains MASAK, KDV, GİB, TCMB, "Türkiye" or "Turkish". A grep test over
  the engine and every `SKILL.md` finds none of these outside `packs/`, `textfold`/`translit` tables and tests.
  The TR seller's outputs equal today's byte for byte, except renamed keys.
- **G2 Receivables.** Invoice 27,840.00 USD, terms 30/70: advance **8,352.00**, balance **19,488.00**. Advance
  paid 2026-12-08; documents date recorded 2026-12-17; on 2027-01-20 the balance is **34 days late**, bucket
  31–60. Home currency TRY at a synthetic 42.5000: exposure **828,240.00 TRY**; `--shift 5`: ±**41,412.00 TRY**.
  Balance paid 19,463.00 (bank charges): **25.00 open**, not written off. No rate table: "not converted".
- **G3 Proceeds.** Export date 2026-12-15. TR pack 180 days → **2027-06-13**; `zz` 120 days → **2027-04-14**; a
  seller with no pack entry → "nothing recorded". Warning from 2027-05-14 (TR).
- **G4 LC.** Demo LC: 27,840.00 USD, latest shipment 2026-12-20, expiry 2027-01-15, 21 days, CIP Tashkent,
  partial shipments not allowed, insurance 110 %. Clean set (shipment 2026-12-15, presented 2027-01-04, cover
  30,624.00): **no discrepancy** and the list of checks not run. Planted set: CMR dated 2026-12-22, presented
  2027-01-14 (last day 2027-01-12), cover 28,000.00, invoice to another applicant name: **exactly 4**
  discrepancies, citing the LC's latest shipment date, Art. 14, Art. 28 and Art. 18. A field left out of the LC
  record turns its checks to "not run", not "passed".
- **G5 Correspondence.** A Russian payment reminder for **19 488,00 USD**, due **17.12.2026**, passes `draft
  check`; the same draft with "19 848,00" fails `E_DRAFT_FIGURE`; with a supplier's TRY price, `E_DRAFT_LEAK`.
- **G6 Contract.** From the demo proforma: three lines, total **27,840.00 USD**, "CIP Tashkent, Incoterms® 2020",
  payment 30/70; read back equal; governing law blank → `W_CONTRACT_BLANK`; CISG line as the packs' `cisg`
  values say, `[TO CONFIRM]` until Task 18 settles them.
- **G7 Deal desk.** The demo deal shows stage "shipped", open **19,488.00 USD**, next due 2026-12-17; a pipeline
  with two fixture deals sorts by next date. No margin on either sheet.
- **G8 Load plan.** Invented demo box sizes: BL 600×400×400 mm (120 boxes), TC 600×400×300 (40), TS
  500×400×400 (50). EUR pallets 1200×800, 144 mm, tare 25 kg, load height 1,800 mm: **16, 20 and 16 boxes per
  pallet → 8 + 2 + 4 = 14 pallets**, CBM **18.40**, **5.6 loading metres**, **4,038 kg** with tare. Fixture
  equipment: 13.6 m trailer 13,600×2,450 → fits, **14 of 34** floor places; 20' 5,898×2,352 → **8 places, does
  not fit**; 40' 12,032×2,352 → **20 places, fits**.
- **G9 History.** Fixture: BL-200220 to the demo buyer at 15.00 USD in June (unit cost 12.75) and in December
  (cost 12.30): margin **15.00 % → 18.00 %**, +3.00 points with an unchanged price. A price below cost warns.
- **G10 Origin.** Fixture agreement "ZZ-FTA", rule for 6302: CTH, or non-originating materials at most 40 % of
  EXW. Towel set EXW 9.05 USD. BOM A: non-originating yarn (5205) 2.10 → CTH met, NOM **23.20 %** → meets.
  BOM B: non-originating finished towels (6302) 4.80 → CTH not met, NOM **53.04 %** → does not. BOM with a
  material of unknown origin counts it as non-originating. Duty saved on the fixture destination (standard 12 %,
  agreement 0 %, customs value 5,430.00 USD): **651.60 USD**.
- **G11 Requirements.** Fixture rows for 6302 (label language, fibre-content marking) both shown; the real UZ
  pack with no row → "nothing recorded in the UZ pack", never "none".
- **G12 Dual-use.** Fixture list "ZZ control list" (invented entries): demo textiles → "no hit in ZZ control
  list imported 2026-12-01"; a line 850440 → possible hit; no list → "not screened"; a list 91 days old warns.
- **G13 VAT refund.** Two fixture purchase invoices: 400,000.00 TRY + 40,000.00 VAT, 150,000.00 TRY + 30,000.00
  VAT → input VAT recorded **70,000.00 TRY**, linked to the 27,840.00 USD export; one checklist item missing →
  listed. No output says "refund due".
- **G14 Commitment.** Fixture commitment 100,000.00 USD by 2027-06-30; demo invoice linked: **27.84 %** done,
  **72,160.00** left, **197 days** left on 2026-12-15.
- **G15 Pack builder.** `pack new ke --roles origin` passes `pack check`; `pack status ke` counts every
  `to_confirm`; a value with no source is refused.
- **Gates** as in the repo `CLAUDE.md`, eval cases parse-checked only ($0), `caravan-verifier` last.

## 10. Claude's calls (for the owner to check)

- The deal file is part A's shipment folder; no second id.
- `"status": "to_confirm"` on any pack entry; such values never support a "go".
- `fx_source: "file"` with `fx import-csv` instead of one parser per central bank.
- Drafts in any language; documents stay EN/TR/RU in part B.
- Unknown material origin counts as non-originating.
- FTA rules live in the destination pack; every matching requirement row applies.
- Warnings: proceeds 30 days before, commitments 60 days before (or the pack's), control lists after 90 days.
- Load plan: two orientations, no mixed pallets, uniform floor grid, single stacked by default; stated on the
  sheet as conservative.
- Six new skills; the load planner extends `logistics`, the contract extends `export-documents`.
- Margin history and receivables are internal (`workings/`); the deal page shows no margin.
- `buyer masak` stays as an alias so existing data keeps working.
- Contract: CISG named from the packs; governing law and disputes left blank for the user's lawyer.

## 11. Owner decisions (answered 2026-12-13; each took the recommendation below)

1. **Where to build part B?** Recommended: a new branch `build/plan-4b`, started from part A once it is merged,
   with its own plan file. Part A is mid-build and its demo chain feeds part B's golden cases.
2. **Languages for buyer-facing output beyond EN/TR/RU?** Recommended: drafts in any language now (engine-checked
   figures, Claude's text); documents stay EN/TR/RU; a new document language is added later as a data task,
   each checked by a native speaker before publishing, like RU.
3. **CISG in the contract draft:** name it as applying, or exclude it by default? Recommended: name it as
   applying when both packs say contracting state, with a one-line option to exclude; never decide the
   governing law or the court.
4. **Receivables source:** only Caravan's own invoices plus payments the user records, or also an import from the
   user's accounting export? Recommended: Caravan's own records only in part B; ledger import stays v2 (design §4).

## 12. Left to the builder

Command and module names within §6; file names inside the shipment folder; the exact fact-block format; the
rule-expression JSON within §6.10; the sheet layouts; the exact skill wording; the fixture contents within §9.

To confirm (research in Task 18, each with source and date): the TR export-proceeds counting basis; the TR VAT
refund document list and any ceiling rule; DİİB (inward processing) basics for the TR pack; the CISG status of
TR and UZ; the ISBP edition to cite; typical container and trailer inner sizes; UZ label-language rules for
chapter 63 (or "nothing recorded").

## 13. Suggested task breakdown (numbered after part A's 15)

Sizes: S about half a day, M about a day, L two days or more. Phase 1 unblocks every later task; each phase
ends usable on its own.

| Task | Phase | What | Size |
|---|---|---|---|
| 16 | 1 Going global | Engine neutrality: E1–E12 and P1's lookups; national list from the pack, neutral invoice note, `fx import-csv`, number formats, legacy encoding; G1's grep test written first | L |
| 17 | 1 | Pack format v2: origin keys (§6.3), `to_confirm`, `pack new`, `pack status`; TR pack migrated; `zz` origin fixture; FORMAT.md | M |
| 18 | 1 | Research facts (§12), committed as a source note; runs beside 17 | S |
| 19 | 1 | Skill text neutrality (S1–S9) and the `pack-builder` skill; G15 | M |
| 20 | 2 Getting paid | Payment terms, payments log, receivables sheet, FX exposure; G2 | M |
| 21 | 2 | Export-proceeds deadline in `pay status`; TR and `zz` entries; G3 | S |
| 22 | 2 | Fact block, `draft check`, the `correspondence` skill; G5 | M |
| 23 | 2 | LC record and pre-check, article map in Caravan's own words, the `getting-paid` skill; G4 | L |
| 24 | 3 Running the desk | Deal page and pipeline, derived stages, the `deal-desk` skill; G7 | M |
| 25 | 3 | Sales-contract draft, `cisg` pack fields, `export-documents` skill extended; G6 | M |
| 26 | 3 | Load planner, `data/equipment.json`, demo box sizes, `logistics` skill extended; G8 | M |
| 27 | 3 | Price and margin history; G9 | S |
| 28 | 4 Rules before shipping | Agreement files, BOM record, origin check, duty saved; G10 | L |
| 29 | 4 | `requirements.csv` and its lookup; G11 | S |
| 30 | 4 | Control-list import and screen, the `rules-check` skill; G12 | M |
| 31 | 5 Money back | Purchase VAT log and refund data sheet; TR checklist `[TO CONFIRM]` where unsourced; G13 | M |
| 32 | 5 | Commitment tracker, TR inward-processing entry, the `state-refunds` skill; G14 | M |
| 33 | Closing | Eval cases (parse-checked only); READMEs EN/TR (sixteen skills, "for exporters in any country", what is still out) | M |
| 34 | Closing | Whole-chain golden run for TR and ZZ sellers, confidentiality scan over new outputs, gates, `caravan-verifier`, progress | M |
