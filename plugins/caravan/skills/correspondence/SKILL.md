---
name: correspondence
description: Drafts a letter to a buyer, a supplier or a forwarder in any language, with every figure and date taken from a fact block the engine builds and checked by the engine before the user sees it. Use when the user says "ödeme hatırlatması yaz", "teklif mektubu yaz", "tedarikçiye hatırlatma yaz", "write the payment reminder in Russian", "draft a cover letter for the proforma", "write to the forwarder" or "send the documents to the buyer".
---

# Correspondence

Writes a draft letter in the language the user asks for. Claude writes the words; the engine owns the figures. Every
amount, date, quantity and document number in the letter must be a **shown form** from the engine's fact block, and
`draft check` refuses anything else. **Caravan never sends a draft.** The user sends it, from their own mail.

Conversation follows the user's language; these instructions are English. Any language works for a draft: Caravan
gives en, tr and ru their own number and date forms, the seller's own language its pack's number format, and every
other language plain forms (`19488.00 USD`, `2026-12-17`).

## Rules

- **Figures only from the block.** Copy a fact's `shown` text exactly, as it stands. Never convert, round, re-group,
  re-spell or translate a figure or a date, never write a currency symbol (write the code: `USD`), and never do
  arithmetic in the letter. If the letter needs a figure the block lacks, say so; do not make it up. The user may add a
  figure as `--extra` only in a shown form of the block; text of their own that holds other figures goes in as
  `--extra own_<key>=...`, which the check reports as not checked by Caravan.
- **Never tie a figure to a supplier, a forwarder, a cost or a margin.** Even a figure the sale document states (the
  freight line of the proforma) is written as the buyer's charge, never as "what the forwarder charges us" or "our
  cost". The check proves a figure, not the sentence around it.
- **Quantities and dates in words are figures too.** Keep "34 days" as the block's number; do not write "five weeks".
- **No numbered lists.** The check reads "1." as a figure. Use dashes.
- **Confidentiality.** A letter to a buyer never names a supplier or a forwarder, never quotes their prices, the
  landed cost or the margin. A letter to a supplier or a forwarder never names the buyer or states a sale price.
  `draft check` refuses these as `E_DRAFT_LEAK`; fix the letter, do not argue with the check.
- **Mark every draft.** The first line is exactly `DRAFT — NOT SENT` (em dash). Leave it for the user to delete when
  they send it themselves.
- **No promises the data does not support.** State what the facts say: what is owed, what was shipped, which documents
  go with it. Do not threaten, set penalties or quote law; for a legal step say a lawyer should write it.
- Never send, post or file anything. Never ask for passwords or bank details.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`, as in the `setup` skill (find Python there
first). It prints one JSON object and exits 0, 2 (blocked) or 1 (crash).

## Kinds

| `--kind` | To | What the block holds |
|---|---|---|
| `offer_cover` | buyer | the linked quotation (or proforma): lines, unit prices, totals, validity |
| `proforma_cover` | buyer | the linked proforma, the same way |
| `payment_reminder` | buyer | each invoice part still open: amount, due date, days late |
| `shipment_advice` | buyer | planned and actual dates, status, references, cargo counts |
| `document_dispatch` | buyer | the linked documents, invoice number, date and total |
| `supplier_follow_up` | supplier (or forwarder with `--extra audience=forwarder`) | lines and quantities, the shipping date; no buyer, no sale price |
| `lc_amendment` | buyer (the LC's applicant, who asks the issuing bank) | the saved LC terms and, if `lc check` was run, each discrepancy by name and article; build it after `lc check` |

## Steps

1. **Ask what is missing, once.** The shipment id, the kind, the language, and anything the letter must say that the
   block cannot know (a contact name, a request, a deadline). A contact name or a request is a plain
   `--extra key=value`. A deadline or any other date or figure the block does not hold is the user's own text:
   `--extra own_deadline="31 January 2027"`, which the check lets through and reports as not checked by Caravan; a
   plain extra holding a figure is refused unless it is exactly a shown form. In a buyer draft, wherever it appears (the
   body, a plain extra or an `own_` extra), the check refuses: a supplier's or forwarder's name or price, the awards and
   landed costs, a purchase invoice linked to the shipment (supplier, net, VAT and their sums, the input VAT a refund
   claims), a BOM value, a unit or line cost, and the margin (as an amount, or as a percent with the sign or a percent
   word such as `percent`, `yüzde` or `процентов`, exact or rounded to one or no decimals; a percent of the sale
   documents' payment terms, such as the 30 % advance, is never taken for the margin, nor is one another fact of the
   block shows). An amount is caught with its code, a symbol or a currency word, inflected forms too (`TL`, `liralık`,
   `dollars`, `рублях`, `сум`). Each extra is
   shown back as the fact `extra:<key>`. The date of the draft is `--as-of` (default today).
2. **Build the block.** `draft facts --shipment <id> --kind <kind> --lang <code> --as-of <YYYY-MM-DD> [--extra k=v ...]
   --data caravan-data`. The output lists every fact: `key`, `kind` (`amount`, `date`, `number`, `text`, `code`) and
   `shown`. Read the `warnings`: a missing document or a due date not known yet means the letter cannot state it. The
   block is also saved as `drafts/<kind>-<as-of>-<lang>.facts.json` in the shipment folder. Build it again after any payment, status or document
   change: `draft check` refuses an older block (`E_DRAFT_FACTS`).
3. **Write the draft** in the user's language, using only `shown` forms for figures, dates and codes. Text facts
   (document numbers, names of goods, the terms) are copied as they are. Save it as
   `drafts/<kind>-<as-of>-<lang>.md` in the shipment folder, first line `DRAFT — NOT SENT`.
4. **Check it.** `draft check --shipment <id> --file drafts/<kind>-<as-of>-<lang>.md --data caravan-data`. It exits 2
   and lists the issues with their lines: `E_DRAFT_MARK` (the first line), `E_DRAFT_FIGURE` (a figure that is not a
   shown form, naming it) and `E_DRAFT_LEAK` (a confidential name or price). Fix each, save, and run it again until
   `ok` is true. Never tell the user a draft is checked until the last run says so.
5. **Show the draft** marked "DRAFT — NOT SENT", with the facts it used. If the last check reported
   `W_DRAFT_UNCHECKED`, quote each unchecked text it names and say plainly that Caravan did not check it and the user
   vouches for it; show any `W_MARGIN_NOT_KNOWN` or `W_REFERENCE_SKIPPED` warning too. Say that the engine checked the figures, not
   the tone, the grammar or the legal effect, and that the user reads and sends it themselves.

## What the check does and does not prove

It proves that every number, date, currency code and amount in the letter outside the block's text facts is one of the
shown forms, that no currency symbol is used, and that the names and prices Caravan knows to be confidential for this
reader (a buyer letter: suppliers, forwarders, their prices and the margin; a supplier or forwarder letter: the buyer and
the sale prices) do not appear. The reader comes from the draft kind, and the check refuses a fact block that is not the
one the engine builds now. It does not check wording, translation, politeness, the sense of a sentence, or digits inside
text facts (document numbers, names of goods) and inside `own_` extras, which it reports as not checked. Details and codes:
[references/drafts.md](references/drafts.md).
