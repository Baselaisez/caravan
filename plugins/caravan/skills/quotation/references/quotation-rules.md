# Quotation rules, in plain words

Use this page to explain a price or a message to the user. The engine enforces these.

## How the price is made

- The cost is what the seller pays under the chosen Incoterms 2020 rule: the goods and each cost the rule puts on
  the seller (export clearance, main carriage, insurance, unloading and import clearance, as the rule says). Under
  DDP the import duty, excise, fees and VAT are part of the cost as well, because the seller cannot recover them.
- Price = cost / (1 - margin). The margin is a share of the **price**: 18 % on a price of 100 leaves 18 of margin,
  not 18 on a cost of 100. The engine also prints the actual margin after rounding.
- Each unit price is worked once and rounded half-up to the currency's smallest unit; the line total is quantity x
  that price, so the document adds up exactly.
- No price without a full cost. A cost that is missing (`null`) or worked from a missing part stops the quote.
- Shown apart (`--separate-costs`): the freight and insurance the rule includes go in their own rows **at cost**,
  never marked up; the margin sits in the goods price. In the unit prices (default): they are inside the price,
  and `W_COSTS_IN_PRICES` reminds that customs may want them shown apart.
- Under DDP the duty and VAT are worked on the cost-based customs value, but at the border they are worked on the
  sale price, so they are low by about margin x rate (`W_DDP_TAX_ON_COST`). The customs broker checks it.

## Two files, two readers

- The quotation (HTML and Excel under `documents/`) is for the buyer. It holds lines, unit prices, totals, the rule
  and place, payment terms, validity and lead time.
- The workings (Excel under `workings/`, marked "INTERNAL — price workings, not for the buyer") hold each cost
  part, the cost, the margin and the warnings. They are for the user alone. Cost and margin never go into the
  buyer's document.

## From quotation to proforma

When the buyer accepts, the quotation becomes a proforma through the `export-documents` skill: a **new `doc_id`**,
the same lines, and the quotation's form kept (`costs_in_unit_prices`, or the freight and insurance rows). The
proforma has its own number series (`PI-...`); the quotation's (`QT-...`) is separate.

## Never

- Never use the margin, the allocation basis or the choice between separate and included costs to lower the duty
  or the declared value. Never split a shipment to avoid duty.
- Not legal or tax advice; confirm with a customs broker. Never send the document to anyone.
