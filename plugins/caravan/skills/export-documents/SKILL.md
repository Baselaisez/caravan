---
name: export-documents
description: Make export documents with totals the engine checks - proforma invoice, commercial invoice, invoice data sheet and packing list, and a sales-contract draft for legal review, as print-ready HTML and Excel. Use when the user says "satış sözleşmesi taslağı", "contract draft", "proforma hazırla", "proforma fatura", "ticari fatura", "çeki listesi", "packing list", "fatura bilgi formu", "make the proforma" or "commercial invoice and packing list".
---

# Export documents

Builds proforma invoices, invoice data sheets, commercial invoices and packing lists through the Caravan engine.
Conversation follows the user's language; these instructions are English. Rules behind the
checks: [references/document-rules.md](references/document-rules.md). No Python:
[references/without-python.md](references/without-python.md).

## Rules

- **The engine is the only source of numbers on a document.** Do not add up or convert anything in chat when
  Python works.
- Never invent a legal invoice number, date or total.
- Never send anything to anyone (no email, no message). Hand over the files and say where they are.
- Never ask for passwords or bank login details.
- Run `doc build --final` only when the user says final. Everything before that is a draft.
- Say once in the conversation: Caravan's invoice documents do not replace the legal invoice your country requires (the origin pack names it).
- Show errors and warnings in the user's language, with the document line they refer to.
- Never convert a rate or an amount in chat; the engine's `conversion` is the only way a converted total gets on a
  document, and it prints the rate's source, type and date. Never write a rate by hand.
- Not legal or tax advice; confirm with a customs broker or accountant.
- Always quote file paths; folders can contain spaces and letters outside English.
- Only the fictional demo names (`Kurmaca Ev Tekstili A.Ş.`, `Xayoliy Savdo MChJ`) belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, or `caravan-data/company.json`
is missing, run the `setup` skill first or follow `without-python.md`.

## Steps

1. **Pick the kind.** A priced offer with margin worked out from the landed cost is the `quotation` skill's job
   (kind `quotation`, series `QT-`). Here: `proforma` (an offer, own number series), `invoice_data` (lines and totals for the user to
   key into their e-invoice system; marked "DRAFT — NOT AN INVOICE", no number), `commercial_invoice`
   (English/Russian for the buyer and customs; takes the legal invoice's number, date and totals), or
   `packing_list`. If unclear, ask.
2. **Collect the content** from the user's words and from `caravan-data/products.json` (price, HS code, pieces
   per box, weights): buyer (name, address, country), currency, Incoterms 2020 rule and named place, transport
   mode (`sea`, `road`, `rail`, `air`, `multimodal`) and whether the place is inland, lines (quantity, unit
   price, boxes, weights), freight and insurance when the rule includes them, payment terms, validity, languages
   (`en`, `tr`, `ru`, at most two), issue date. Ask for what is missing; do not guess a price, quantity or weight.
3. **Write the input** to `caravan-data/drafts/<doc_id>.json`. Top-level `kind` (one of the four kinds above) and
   `doc_id` (a short file-safe name you choose, e.g. `proforma-xayoliy-1`) are required. Shape it like the
   plugin's examples in `examples/demo-company/`: `proforma.json` (proforma and invoice data sheet),
   `legal-invoice.json` (commercial invoice), `packing-list.json` (packing list). Decimals are strings
   (`"11.90"`), never JSON floats; HS codes are strings.
4. **Build a draft.** Run `doc build "caravan-data/drafts/<doc_id>.json" --data caravan-data`.
   - Blocked (`errors`, exit 2): explain each error in the user's language, fix the input with the user and
     build again. A blocked draft takes no number and writes no file. `E_FILE_LOCKED` means the earlier
     `.xlsx` or `.html` could not be replaced: tell the user to close the file in Excel and build again.
   - Success: show `warnings` in the user's language and get a decision on each one (fix it, or accept it and
     say so). `readback: "ok"` means the engine read the file back and the totals match. List `files`.
5. **Final only on request.** When the user says final, run the same command with `--final`. A proforma then
   takes the next number (`PI-2026-0001`); say the number the engine printed. To change a proforma that has a
   number: `doc revise NUMBER "<input.json>" --data caravan-data` (same number, "Rev. 1"). To withdraw one: `doc cancel NUMBER --data caravan-data`
   (the number is never reused). A `--final` build that is blocked after the number was taken (a read-back
   mismatch, or `E_FILE_LOCKED`) keeps its number; build again with the same content and the engine returns that
   same number. If the content changed since the number was issued, the engine blocks with `E_NUMBER` ("was
   issued with different content; use doc revise"): use `doc revise`, never a second `--final`.
6. **Commercial invoice.** Ask the user for the legal invoice's number, date, total and each line's total (from
   their e-invoice system) and put them in the `legal_invoice` block with exactly these fields: `number` (text), `date` (ISO, `"2026-12-10"`), `currency` (text, equal to the document's currency), `total_minor` (integer, smallest currency unit, e.g. cents) and `line_totals_minor` (list of integers, one per line, in line order). See `legal-invoice.json`.
   Never make them up. If the user has no legal invoice yet, offer the `invoice_data` sheet to key in first. A
   difference of even one cent, or a different currency, from the legal data blocks the document (`E_LEGAL_MISMATCH`).
7. **Packing list.** Set `ref` to the invoice number. Before the invoice exists, set it to the proforma number:
   the engine then marks the packing list preliminary (warning `W_PL_PRELIMINARY`, and a "preliminary" mark on
   the HTML and the Excel file), as it does with no `ref` at all. After building, run `doc match-packing "<packing-list.json>" "<invoice.json>" --data caravan-data` before handing it
   over, and show every issue; do not hand over a packing list that disagrees with its invoice without the
   user's decision.
8. **Hand over.** Say where the files are (`caravan-data/documents/` unless `--out` was given): an `.html` to
   print or save as PDF, and an `.xlsx`. Say that the user sends them; Caravan sends nothing.

## Rates, the CHPL, the origin notes and the quotation

- **Converted total.** To show the total also in another currency, add `"conversion": {"to": "TRY", "rates_file":
  "rates/<table>.json"}` to a proforma, invoice data sheet, commercial invoice or quotation input. `rates_file` is
  a table saved by `fx fetch` or `fx import`, as a path relative to `caravan-data`; get it as the `landed-cost` skill's
  "Exchange rates" section says (the file saved byte for byte, never typed). The document then prints the converted
  total with the rate, its source credit, the rate type and the date, and the engine reads them back. Errors:
  `E_RATE_MISSING` (the table has no rate for the pair), `E_INPUT_INVALID` (the table cannot be used);
  `W_RATE_DATE` (the rate is more than 10 days from the issue date, or after it). Show the rate with its source and
  date whenever you mention the converted figure.
- **HS code format.** `W_HS_CODE_FORMAT` on a line means its HS code is not well formed (2, 4, 6, 8, 10 or 12
  digits), so the CHPL check could not run on it; ask for the right code.
- **Common High Priority List.** `W_CHPL` appears per line. Show its text in the user's language: the code is printed
  in normalized form (for example "HS 854231" for "8542.31", the same code); say that the exporter and its bank can
  face sanctions risk, and a specialist should check. On a proforma or quotation the user may add the end-use clause
  with `"end_use_clause": true`; it is a template to be checked by a specialist before use, and it is refused on
  the other kinds. Add it only if the user agrees. Never suggest another code or wording to get off the list.
- **Origin notes.** On the invoice data sheet the engine adds the origin pack's invoice notes under "for the
  e-invoice" (the pack's `invoice_notes`, for example the wording for a tax exemption on exports), and the
  declaration wording is the pack's `export_declaration_note`. `W_PACK_TEXT_MISSING`: the pack has no row for the
  case; `W_RATE_STALE`: its check is over 12 months old; `W_PACK_TO_CONFIRM`: the pack marks it `[TO CONFIRM]`.
  They are a prompt for the user's own invoice system, not the invoice.
- **No pack for the seller's country.** In generic origin mode the engine adds no invoice note and says nothing
  about it: nothing is recorded for that seller. Tell the user plainly, and offer the `pack-builder` skill to build
  a pack for their country.
- **The origin pack's rules.** For export supports, the legal invoice rule and the export proceeds deadline, point
  the user to the origin pack: its `rules/*.md` and the `legal_invoice_rule` and `export_proceeds_deadline` entries
  in its `texts.json` (with the source and the date checked). Do not copy their content into the conversation
  from memory; read the file and quote its source and date.
- **Quotation to proforma.** When the buyer accepts a quotation, make the proforma as a **new `doc_id`**, with the
  same lines and the quotation's form kept: `"costs_in_unit_prices": true` if the quotation had freight and
  insurance in its unit prices, otherwise the same `freight` and `insurance` rows. Do not re-price; copy the lines
  from the quotation input and add what a proforma needs. The proforma is numbered in its own series.

## Sales-contract draft

A draft for the user's lawyer, built from a **final** proforma: `contract build --shipment ID --proforma FILE
[--lang en,ru] [--exclude-cisg] [--law TEXT] [--disputes TEXT] [--as-of D]`. Contracts come in the languages `en`, `tr` and
`ru` only; if the user wants another language, say so and stop there.

- **Needs.** The proforma has an issued number (`doc build --final` first, else `E_CONTRACT_NOT_FINAL`) and is the one
  linked to the shipment, with the same lines and total to the minor unit (else `E_CONTRACT_MISMATCH`). The proforma file must be the content the number was issued for (its latest revision, printed as "Rev. n"): `E_CONTRACT_CHANGED` means it was edited after issue (`doc revise`), `E_CONTRACT_CANCELLED` a cancelled number (`doc build --final` under a new doc_id). Run
  `shipment link` first if needed.
- **What it holds.** Parties, goods table and total, the rule and named place ("CIP Tashkent, Incoterms® 2020",
  nothing more of the rule), delivery period, packing and marking, payment terms, documents, inspection, risk "as the
  named Incoterms rule sets", CISG, governing law, disputes, language and signatures. Payment terms are the shipment's
  default set (`pay terms --shipment` without `--invoice`); with none, the proforma's own text.
- **Output.** `caravan-data/shipments/<id>/contract/contract_<proforma number>` as `.html` and `.xlsx`, read back like
  every document, with the banner DRAFT FOR LEGAL REVIEW.
- **CISG.** When both country packs record a contracting state the draft says the CISG applies. `--exclude-cisg`
  says the parties exclude it. Anything else prints `[TO CONFIRM]` with `W_PACK_TO_CONFIRM`: tell the user to confirm
  it with their lawyer; do not settle it yourself.
- **Governing law and disputes stay blank** (`W_CONTRACT_BLANK`) unless the user gives `--law` / `--disputes` in their
  own words. **Never propose a law, a court or an arbitration body**, and never name one as "usual" or "safe": tell the
  user to ask their lawyer. `W_CONTRACT_TERM_MISSING`: the delivery period or payment terms are not on record yet.
- **Say plainly:** it is a draft, not legal advice, and not a contract until both sides have signed it after a lawyer's
  review. Never call it a valid or enforceable contract. It carries no model-contract text and no Incoterms text; the
  user's lawyer or the official Incoterms publication holds the rule's wording. Caravan sends nothing.

## Good to know

- `EXW` with a freight line is an error: the seller cannot charge freight under EXW. Offer to change the rule
  (CPT, CIP) or drop the line; let the user choose.
- A sea-only rule (FAS, FOB, CFR, CIF) for road, rail or air, or for an inland place such as Tashkent, is a
  warning: suggest FCA, CPT or CIP and let the user decide.
- Quantity that is not boxes x pieces, net weight above gross, a missing HS code: warnings, the user decides.
