---
name: quotation
description: Price a quotation to a buyer from the landed cost and a margin, under an Incoterms 2020 rule, and build it as a print-ready HTML and Excel document with internal workings kept apart. Use when the user says "teklif hazırla", "fiyat teklifi", "teklif ver", "quote" or "make a quotation for the buyer".
---

# Quotation

Prices a quotation from a landed-cost calculation and a margin, then builds the quotation document through the
Caravan engine. Conversation follows the user's language; these instructions are English. Rules
behind it: [references/quotation-rules.md](references/quotation-rules.md). The landed-cost input and exchange
rates are the `landed-cost` skill's job; this skill starts from that input.

## Rules

- **The engine is the only source of numbers.** Prices, totals and margin come from `cost quote`; never work out
  or convert anything in chat while Python works.
- Every rate behind a price keeps its source and date (they are in the workings). Missing is shown as missing,
  never as zero; the engine gives no price without a full cost (`E_COST_MISSING`), so ask for the missing cost
  (freight quote, insurance premium, clearance) instead of guessing it.
- Never suggest under-invoicing, splitting a shipment to avoid duty, or a cheaper code, and never move margin
  between the goods and the freight or insurance rows. Never compare `allocate_by` choices, or separate against
  included costs, by the duty they give. Choose by what the buyer asks for.
- "Not legal or tax advice; confirm with a customs broker."
- **The workings stay with the user.** The workings file (`caravan-data/workings/`, marked INTERNAL) and the cost,
  margin, duty and VAT figures never go into the buyer's document, and the user decides whether to share any.
- Never send anything to anyone. Hand over the files and say where they are.
- Run `doc build --final` only when the user says final. Everything before that is a draft.
- No Python: follow `../landed-cost/references/without-python.md`, and stamp every figure "not machine-checked —
  verify before sending". Without Python there is no `cost quote`; give a hand-worked price only with that stamp.
- Say once: Caravan's documents do not replace the legal invoice your country requires (the origin pack names it).
- Always quote file paths. Only the fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, or `caravan-data/company.json`
is missing, run the `setup` skill first or follow `without-python.md`.

## Steps

1. **Landed input.** A landed-cost input file must exist with every cost the chosen rule makes the seller pay
   known (see the `landed-cost` skill and its `references/landed-cost-input.md`). If not, do that first. Fetch the
   rate table as that skill says.
2. **Ask:** the Incoterms 2020 rule and the named place; whether the place is inland (`--inland`); the margin
   (a percent of the price, `18` or `18%`; a number below 1 gives `W_MARGIN_SMALL`: did they mean 18 %?); and
   whether the buyer wants **freight and insurance shown separately** (`--separate-costs`, at cost, with the
   margin in the goods price) **or in the unit prices**. Give the quotation a short `doc_id`.
   For a sea-only rule (FAS, FOB, CFR, CIF) by road, rail or air, or for an inland place such as Tashkent, the
   engine warns (`W_SEA_RULE_INLAND`); suggest FCA, CPT or CIP and let the user decide.
3. **Price.** Run `cost quote "<landed-input.json>" --rule CIP --place "Tashkent" --margin 18 --doc-id <doc_id>`
   `[--inland] [--separate-costs] --data caravan-data`. It prints the priced lines (`unit_price`, `line_total`),
   `margin_target` and `margin_actual`, `totals`, `warnings` and two files: the quotation input in
   `caravan-data/documents/quotation_<doc_id>.json` and the internal workings in
   `caravan-data/workings/workings_<doc_id>.xlsx`. Amounts in the result are whole minor units (cents); the
   quotation input holds ordinary decimals. The margin is on the price, not on the cost.
4. **Explain the warnings.** `W_COSTS_IN_PRICES`: the freight and insurance are inside the unit prices, and
   destination customs or the export declaration (the origin pack's `export_declaration_note`) may need them shown separately; offer `--separate-costs`
   and run again if the user wants. `W_DDP_TAX_ON_COST`: say that duty and VAT should be checked on the sale
   price by the customs broker before the quotation is sent. `W_CHPL`: see below. `W_HS_CODE_FORMAT`: a line's HS code is malformed, so the CHPL check could not run on it;
   ask for the right code. `W_MARGIN_SMALL`, the sea-rule
   warning and the landed warnings: explain in plain words (see `landed-cost/references/landed-cost-input.md`).
5. **Fill the text fields** in `caravan-data/documents/quotation_<doc_id>.json`, as text only: `buyer`
   (`name`, `address_lines`, `country`, `tax_id` if given), `validity_days` (a whole number), `payment_terms` and
   `lead_time`, from the user's words; never invent them. Do not change a price, quantity or any other number by
   hand. The prices in that file came from the engine.
6. **Build a draft.** `doc build "caravan-data/documents/quotation_<doc_id>.json" --data caravan-data`. A missing
   field is `E_QUOTE_FIELD` (buyer, validity, payment terms or lead time); `E_COSTS_TWICE` means the freight and
   insurance are both in the unit prices and shown as rows: leave one out. Show the `warnings` and get a decision
   on each; `readback: "ok"` means the totals match. Say where the `files` are.
7. **Final only on request.** When the user says final, run the same command with `--final`: the quotation takes
   the next number (`QT-2026-0001`). Revising, cancelling and the number rules are as in the `export-documents`
   skill (`doc revise`, `doc cancel`).
8. **Hand over.** Say where the files are. The buyer's document is the HTML or Excel under `documents/`; the
   workings are the user's own. Caravan sends nothing.

## Re-pricing

Running `cost quote` again rewrites the quotation input: the buyer, validity, payment terms and lead time already
filled in are replaced. To re-price, run `cost quote` again and then fill those fields again, or keep a copy of
them first. A quotation that already has a number is revised with `doc revise`, not re-priced under the old
number.

## Goods on the Common High Priority List

On `W_CHPL`, show its text in the user's language: the code is printed in normalized form (for example "HS
854231" for "8542.31"), which is the same code. Say that the exporter and its bank can face sanctions risk, and a
specialist should check. Offer the end-use clause: set `end_use_clause` to `true` in the quotation input. Say it is
a **template, to be checked by a specialist** (sanctions or export control) before use; it does not remove the
risk. Add it only if the user agrees. Never suggest another code or wording to get off the list.

## Errors

- `E_COST_MISSING`: a cost the rule needs is missing or incomplete; name it and ask the user for it.
- `E_MARGIN`: the margin must be a number from 0 up to, not including, 100.
- `E_NO_PROFILE`: no `company.json`; run the `setup` skill.
- `E_UNKNOWN_INCOTERM`: use a rule of Incoterms 2020 (EXW, FCA, CPT, CIP, DAP, DPU, DDP, FAS, FOB, CFR, CIF).
- `E_PROFILE_PREFIX`: the quotation and proforma prefixes in `company.json` must differ and neither may start with
  the other and a hyphen; ask the user for another quotation series.
- No pack for the destination: `cost quote` is not blocked for it, it runs in generic mode (see the `landed-cost`
  skill), and usually ends in `E_COST_MISSING` because duty and fees are unknown; say so and ask for the figures
  or add a pack.
