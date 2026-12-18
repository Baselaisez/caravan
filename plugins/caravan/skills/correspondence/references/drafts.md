# Draft kinds, facts and check codes

Reference for the `correspondence` skill. The engine builds each block (`draft facts`); the keys below are the fact
`key` values. Write a figure only as the fact's `shown` text.

## Fact kinds

| kind | what `shown` is | in the check |
|---|---|---|
| `amount` | the amount and its currency code, in the draft language's form (`19,488.00 USD`, `19 488,00 USD`, `19488.00 USD`) | must match exactly |
| `date` | `17 Dec 2026` (en), `17.12.2026` (tr, ru), `2026-12-17` (any other language) | must match exactly |
| `number` | a quantity or count in the language's grouping | must match exactly |
| `code` | a currency code | allowed as a bare code |
| `text` | a document number, a name of goods, the terms, a user extra | copied as it is; digits inside it are not figures |

Spaces of any kind (no-break, narrow no-break) count as one plain space. A currency symbol is never allowed: write the code.

## Keys by draft kind

- Every buyer kind: `shipment`, `draft_date`, `buyer`.
- `offer_cover`, `proforma_cover`: `document_id`, `issue_date`, `validity_days`, `valid_until`, `terms`, `payment_terms`,
  `lead_time`, `currency`, `line<N>_sku|description|qty|unit|unit_price|total`, `goods_total`, `freight`, `insurance`, `total`.
- `payment_reminder`: `invoice_number:<n>`, `invoice_date:<n>`, `invoice_total:<n>`, `currency:<CUR>`, and per invoice part
  `part_amount:<n>:<part>`, `received:<n>:<part>`, `open:<n>:<part>`, `due_date:<n>:<part>`, `days_late:<n>:<part>`;
  `open_total:<CUR>`.
- `shipment_advice`: `terms`, `shipment_date`, `promised_date`, `shipped_on`, `latest_event`, `latest_event_date`,
  `reference:<id>` (only a plain reference number; anything else is skipped with `W_REFERENCE_SKIPPED`), `document_ref:<i>`,
  `boxes_total`, `gross_kg_total`, `net_kg_total`, line facts.
- `document_dispatch`: `terms`, `document:<i>:number|kind`, `invoice_number|date|total:<n>`, `documents_date`.
- `supplier_follow_up`: `shipment`, `draft_date`, `shipment_date`, line facts. No buyer, no sale price.

## Extras

`--extra key=value` becomes the text fact `extra:<key>`. A figure inside it must be an exact shown form of another fact in the
block (otherwise `draft facts` refuses it with `E_DRAFT_FIGURE`). Text of the user's own that holds figures Caravan cannot
know is passed as `--extra own_<key>=...`; the check lets it through and reports `W_DRAFT_UNCHECKED`: Caravan did not check it,
the user vouches for it. Control keys, not facts: `audience=forwarder` and `supplier=<contact id>` (supplier follow-up only).

## What the leak check catches

In a buyer draft, in the body and in every extra, `own_` ones included:

- a confidential amount in any form `leak_forms` lists (plain, en, tr, ru grouping, an apostrophe group such as
  `1'460.00`, the short fraction, the minor-unit integer), and a whole amount (`1460`, `4.321`) next to its code, a
  symbol or a currency word of `data/currencies.json` (`TL`, `lira`, `dollars`, `долл.`, `руб.`, `сум`); a word
  there that ends in `*` is a stem, so its inflections count too (`lira*`: `liralık`, `liraya`; `рубл*`: `рублях`);
- the margin as a percent: next to a sign of `data/draft_formats.json` (`%`, `％`, `٪`) or one of its percent words
  (`percent`, `percentage points`, `yüzde`, `процентов`, `проц`), exactly or rounded half-up to one or no decimals
  (`26.09`, `26.1`, `26`); the refusal says that the figure reads as the margin (rounded). A bare number is not a
  percent. A percent of the sale documents' payment terms (the 30 % advance) is never the margin, in any buyer draft,
  and neither is a percent another fact of the block shows;
- only whole numbers, never the tail of a larger one: `488,00` in `19 488,00` or `488.00` in `19'488.00` passes.
  After four digits (`17 Dec 2026 488.00`) or in a style no language writes (a space with a decimal point,
  `Line 2 488.00`) it is not a tail and is refused. A space with a decimal comma after one to three digits
  (`Line 2 488,00`), or a whole amount there (`qty 12 150 USD`), reads as one larger amount and passes: write
  your own figures so they cannot be read both ways.

## What a draft never does

- Never ties any figure to a supplier, a forwarder, a cost or a margin ("our cost", "the forwarder charges", "we earn"),
  even when the figure itself is one the sale document states. The check proves the figure, not the sentence around it.
- Never carries the other side's name or price: a buyer letter has no supplier or forwarder; a supplier or forwarder letter
  has no buyer and no sale price.

## Check codes

| code | meaning |
|---|---|
| `E_DRAFT_MARK` | the first line is not `DRAFT — NOT SENT` |
| `E_DRAFT_FIGURE` | a number, date, currency code or symbol that is not a shown form; the message names it |
| `E_DRAFT_LEAK` | a confidential name or price in any written form; it wins over `E_DRAFT_FIGURE` |
| `E_DRAFT_FACTS` | the fact block is missing, belongs to another draft or shipment, or is no longer what the engine builds now: run `draft facts` again |
| `E_DRAFT_INVALID` | a bad kind, language or extra, or a source file (a linked document, `landed-input.json`, `purchases.jsonl`, a BOM, `costs_<doc_id>.json`, `history.jsonl`, which must hold no line that is not a row: the message names the line to fix or delete, never delete the file) that cannot be read |
| `W_DRAFT_UNCHECKED` | an `own_` extra appears in the draft |
| `W_MARGIN_NOT_KNOWN` | a landed cost or line total is not known exactly, so the margin cannot be worked out and kept out of the draft; do not state any margin |

The reader is taken from the draft kind, never from the file on disk. Rebuild the block after any payment, status or
document change; the check refuses an older one.
