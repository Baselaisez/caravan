---
name: state-refunds
description: Prepares the data for a VAT refund file and tracks incentive and inward-processing commitments against the user's own exports, with the days left before the deadline. Use when the user says "KDV iadesi dosyası", "DİİB taahhüdü ne durumda", "VAT refund file for November", "record purchase VAT", "how much of my export commitment is done", or "link this invoice to the commitment".
---

# Money back from the state

Two parts: the **refund data** (`refund`) and the **commitment tracker** (`commit`). Caravan keeps what the user tells it
and counts. **Caravan never files a claim, an application or a closure, and never says money is due.** The user's accountant
or adviser does the filing.

Conversation follows the user's language; these instructions are English. Find Python as in the `setup` skill, then
`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`. It prints one JSON object and exits 0, 2
(blocked, nothing written) or 1 (crash).

## Rules

- **Records come from the user.** Claude fills each purchase and commitment from what the user pastes or says, **shows it
  back, and records only after the user confirms.** Amounts and rates go in as text (`"400000.00"`, `"20"`).
- **Everything the state's rules say comes from the origin pack.** The scheme's name, the refund checklist, the period
  and any ceiling are read from the pack. With no pack, or a pack that records nothing, Caravan says "nothing recorded in
  the <CC> pack; check your rules" (or "no <CC> pack installed"). Never infer "nothing required" from that.
- **A [TO CONFIRM] mark stays.** If the pack marks an entry to be confirmed, show the mark and tell the user to confirm it
  with the authority. Never fill it in from memory.
- **A missing value is "not converted", "not known yet" or "not run", never zero.** An export in another currency with no
  rate table is listed, not counted.
- **No legal opinion.** Say "input VAT recorded" and "27.84 % of the committed value counted". Never "refund due",
  "commitment met", "closed" or "compliant". Every report ends with the not-checked list the output carries.
- **Corrections append.** A wrong purchase or link is answered by an entry that cancels it (`"cancels": <id>`); nothing is
  edited or deleted.
- Refund figures and workings are confidential: they stay in `workings/` and never go in a letter to a buyer.
- Every command that compares dates takes `--as-of`; always pass it.

## Refund data

1. **Purchases.** `refund purchase --file p.json` (supplier, number, date, net, vat, vat_rate, currency, shipment). A
   shipment's supplier award gives drafts: `refund prefill --shipment <id>`; complete the number, date, rate and VAT with
   the user. Read the `warnings` aloud (arithmetic, duplicates, unknown shipment).
2. **Sheet.** `refund build --period <YYYY-MM|YYYY> --as-of <date> [--rates <file>] [--marks marks.json] [--lang en]`: the
   exports of the period in the home currency, the input VAT recorded for those shipments, the pack's checklist as the
   user marked it (present, missing, not applicable), and a ceiling only if the pack has one. Saved in `workings/`.
3. **Report** the figures, the missing checklist items, and the not-checked list. Hand the sheet to the accountant.

## Commitments

1. **Add.** `commit add --file c.json`: `id`, `scheme` (a key of the pack's schemes, or plain text when the pack has none),
   `authorisation` (as the authority wrote it), `issued`, `deadline`, `value` with `currency` and/or `quantities` per
   product, and `inputs_allowed` if the authorisation states a limit.
2. **Link exports.** `commit link --id <C> --invoice <number> --shipment <id> [--qty product=quantity]`. Only Caravan's own
   linked commercial invoices count. A wrong link: `commit link --id <C> --cancels <link>`.
3. **Record inputs.** `commit import --id <C> --file imports.json`: date, reference, currency, value, quantities.
4. **Status.** `commit status --id <C> --as-of <date> [--rates <file>]`: the percent counted, the amount left, the days to
   the deadline, inputs against what is allowed, and the warnings (`W_COMMITMENT_DEADLINE` from the scheme's warning days in
   the pack, else 60 days before; `W_INPUTS_OVER`). Exports dated after the deadline are listed, not counted.
5. **Report** the words, the warnings, and the not-checked list (the authorisation's own terms, the closing documents and
   their deadline, extensions, how the authority counts, whether the goods match). See
   `references/refunds-and-commitments.md`.

## What this does not do

It does not decide that a refund is due or a commitment is met, does not prepare the closing documents, and does not
read the authority's rules beyond what the pack records. Say this in one line when you report.
