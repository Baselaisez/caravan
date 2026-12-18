---
name: deal-desk
description: Shows one shipment's whole state on one page (documents, what is paid and what is open, the next due date, the letter-of-credit check, the latest status event, the other check results, warnings and next steps) and lists every deal by its next due date. Also shows price and margin history. Use when the user says "show deal 7", "where is everything?", "sevkiyatın durumu", "her şey nerede", "açık işler", "fiyat geçmişi", "what is open?", or "price history".
---

# Deal desk

Two read-only views over what Caravan already holds: the **deal page** (`deal page`) for one shipment and the
**pipeline** (`deal pipeline`) for all of them. Neither changes a record. Each writes a workings sheet (HTML and XLSX,
no brand) to `desk/`, for the user's own use.

Conversation follows the user's language; these instructions are English. Find Python as in the `setup` skill, then
`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`. It prints one JSON object and exits 0, 2
(blocked, nothing written) or 1 (crash).

## Rules

- **Every date is "as of" a day.** Pass `--as-of YYYY-MM-DD` (today when the user does not say). A date after it has not
  happened yet, so a documents date dated later does not count. A recorded payment always counts, as `pay status`
  counts it; one dated after the day is flagged `W_PAYMENT_AFTER_AS_OF` with its id.
- **Report what the page says, nothing more.** The stage comes from records only; do not call a deal "safe", "on
  track" or "clean". A check that has not run says "not run"; say that, never "fine".
- **No margin on this page.** The page and the pipeline hold no margin, cost or supplier price. Never add one from
  another file when you describe the page. Margins and costs are internal; see History below.
- **Caravan keeps records; it never pays, collects, ships or sends.** Next steps are things the user does, with the
  command that records them.
- A shipment that cannot be read is a row with `W_SHIPMENT_UNREADABLE`; name the shipment and the reason, and carry on
  with the rest.

## Deal page

`deal page --shipment <id> --as-of <date> [--lang en]`. Say, in this order and in the user's words:

1. **Who and where:** buyer, destination, the rule and named place, the currency, and the **stage**: `none`, `quoted`,
   `proforma`, `contract`, `advance_in`, `shipped`, `documents_out`, `paid` or `closed` (the furthest reached).
2. **Money:** per currency the invoice total, what was received and what is open, and the **next due** date of an open
   part (`null`: not known yet, for example no documents date).
3. **Documents:** the linked documents with their numbers.
4. **Checks:** `lc`, `origin`, `requirements`, `controls`. Each is `run` (give its `words` and `as_of`, as written),
   `not_run` ("not run") or `unreadable` ("run it again"). The letter-of-credit words always come with what Caravan did
   not check; never turn them into "compliant" or "the bank will pay".
5. **Latest event** from the status log, with the days since it.
6. **Warnings** (all of them, each with its code) and the **next steps**: `terms` (agree the payment terms: `pay
   terms`), `lc_check` (`lc check`), `status` (`shipment log add`), `warnings` (look at them).

## Pipeline

`deal pipeline --as-of <date> [--lang en]`: one row per shipment, soonest next due date first, the ones without a date
last. Say how many deals are open, which is due next and which carry warnings; offer the deal page for any one of them.

## History

When the user asks for fiyat geçmişi / price history / what we sold for, run `history show [--buyer NAME] [--sku SKU]`.
Report price, unit cost, margin % and the change in points per buyer and SKU, and `W_PRICE_BELOW_COST`. An unknown cost
is "not known", never 0. This is internal: never put margins or costs in a buyer-facing file.
