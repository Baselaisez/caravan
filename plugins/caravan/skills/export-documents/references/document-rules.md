# Document rules, in plain words

The engine enforces these. Use this page to explain a message to the user.

## Errors stop the document; warnings inform

- **Errors** (missing buyer, no lines, totals that do not add up, impossible weights, an unknown Incoterms rule,
  a cost the rule does not allow): nothing is built and no number is taken.
- **Warnings** (quantity is not boxes x pieces, net above gross, a line without an HS code, a sea-only rule
  for a road shipment, missing insurance under CIF/CIP, a packing list without a reference): the document is
  built; the user decides on each one.

## Money

- Amounts are exact: whole units of the smallest currency unit (cents, kurus, tiyin). Never float arithmetic.
- When a total is split over lines or packages, the parts always add up to the total exactly.
- The amount in words is written by the engine in Turkish, English or Russian with the currency's own names.
- A converted amount (`conversion`) shows the rate, its source, the rate type and its date, and is read back with the
  document. The rate table must be a file saved by the engine (`fx fetch` or `fx import`), never typed.

## Freight and insurance follow the Incoterms rule

- A freight or insurance line appears only when the Incoterms 2020 rule includes it. EXW with a freight line is
  a blocking error.
- CIF and CIP need an insurance amount (warning if missing).
- FAS, FOB, CFR and CIF are sea rules. For road, rail or air, or for an inland place such as Tashkent, suggest
  FCA, CPT or CIP.

## One invoice per shipment

Two invoices with different numbers or values for one shipment look like double invoicing and can be challenged
at destination customs.

- **Proforma**: an offer, not a tax document. Its own series, `PI-2026-0001` (per year).
- **Invoice data sheet**: lines, totals and amount in words for the user to key into their e-invoice system.
  Marked "DRAFT — NOT AN INVOICE"; never carries a number.
- **Commercial invoice**: takes the legal invoice's number, date and totals from the user. It has no number
  series of its own. Any line or total that differs from the legal invoice is a blocking error.
- **Packing list**: refers to the invoice number. Before the invoice exists it refers to the proforma and is
  marked preliminary. It is read back and matched against the invoice (lines, quantities, packages, weights).
- Caravan's invoice documents do not replace the legal invoice your country requires (the origin pack names it).

## Numbers

- A number is taken only when the user marks the document final. Drafts carry a DRAFT mark and no number; a
  draft blocked by an error takes none. A final build blocked after numbering (read-back, or a file that could
  not be replaced) keeps its number, and a re-run with the same content returns it; changed content needs
  `doc revise`.
- A revised proforma keeps its number with a revision mark (`PI-2026-0007 Rev. 1`); earlier revisions are kept.
- A cancelled number is recorded as cancelled and never reused.

## Quotation, CHPL and origin notes

- **Quotation**: an offer priced by `cost quote` (kind `quotation`, series `QT-2026-0001`). It needs a buyer,
  validity, payment terms and lead time (`E_QUOTE_FIELD`). Freight and insurance are either in the unit prices
  (`costs_in_unit_prices`, with `W_COSTS_IN_PRICES`) or in their own rows; both at once is `E_COSTS_TWICE`. A
  proforma made from it takes a new `doc_id` and keeps that form.
- **Common High Priority List**: a code on it gives `W_CHPL` for the line. A proforma or quotation can carry the
  end-use clause (`end_use_clause`), a template a specialist should check. The code appears normalized (`854231`).
- **The origin pack**: for the legal invoice rule, export supports and the export proceeds deadline, read the origin
  pack's `rules/*.md` and its `legal_invoice_rule` and `export_proceeds_deadline` texts. The invoice data sheet
  carries the pack's invoice notes (`invoice_notes`). A seller with no pack gets none, and no warning.
- The commercial invoice's `legal_invoice` block has `number`, `date`, `currency`, `total_minor` and
  `line_totals_minor`; the currency must equal the document's.

## Languages

Labels exist in Turkish, English and Russian. One or two languages per document; two are placed side by side.

## Sales-contract draft

- A contract draft is made only from a final proforma that is also the one linked to the shipment: same lines, same
  total to the minor unit. Otherwise `E_CONTRACT_NOT_FINAL` or `E_CONTRACT_MISMATCH` stops it.
- It is a draft for legal review. It says what Caravan has recorded (figures, rule and place, payment terms) and leaves
  to the user's lawyer the governing law and the court or arbitration: they stay blank, with `W_CONTRACT_BLANK`, until
  the user gives them in their own words.
- The CISG line needs both country packs to record a contracting state; one flag (`--exclude-cisg`) excludes it; in any
  other case it is `[TO CONFIRM]`.
- Languages: English, Turkish and Russian only. No ICC model-contract text and no Incoterms text is used.
