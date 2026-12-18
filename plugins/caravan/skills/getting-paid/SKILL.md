---
name: getting-paid
description: Shows who owes what on a shipment, how late it is and what the exchange rate puts at risk, tracks the export-proceeds deadline the origin pack records, and pre-checks the documents against a letter of credit before they go to a bank. Use when the user says "kim borçlu", "ihracat bedeli ne zaman gelmeli", "akreditif kontrol", "ödeme kaydet", "who owes me", "when must the export proceeds arrive", "check the LC", or "record the advance".
---

# Getting paid

Two parts: **receivables** (`pay`) and the **letter-of-credit pre-check** (`lc`). Caravan keeps what the user tells it
and checks the arithmetic and the dates. **Caravan never pays, collects, presents documents to a bank or talks to one.**
The user does all of that, and a bank decides on its own reading.

Conversation follows the user's language; these instructions are English. Find Python as in the `setup` skill, then
`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`. It prints one JSON object and exits 0, 2
(blocked, nothing written) or 1 (crash).

## Rules

- **Records come from the user.** Claude fills `terms.json` (payment parts), the payment records and the LC record from what
  the user pastes or says, **shows them back, and records only after the user confirms.** Caravan reads invoices that are
  its own (a commercial invoice linked to the shipment) and payments the user records; it imports no ledger.
- **A missing value is "not known yet" or "not run", never zero.** Say what is missing. Never fill an LC field the
  user did not give.
- **LC values are canonical.** The LC record takes plain decimals (`27840.00`) and ISO dates (`2026-12-20`). When the user
  pastes what a bank wrote (`USD 27.840,00`, `261220`, `+/-5 PCT`, "ABOUT"), Claude converts it **with the user**, one
  field at a time, and asks about any field it cannot read for certain. `about` is a switch (`"about": true`) that means
  the ten percent margin; it is never a number.
- **No legal opinion.** Use only Caravan's words: "N discrepancies found" or "no discrepancy found in the checks Caravan
  ran", always with the list of what was not checked (signatures, originals and copies, stamps, how the bank reads the
  documents, the ISBP paragraphs) and the checks not run. Never write "compliant", "complying presentation", "the bank
  will pay" or "the documents are clean". The articles are cited by number with Caravan's own short words; the ISBP
  paragraph number is still to confirm, so never invent one.
- **Deadlines come from the origin pack.** `pay status` states the export-proceeds deadline only from the origin pack's
  record. With nothing recorded it says "nothing recorded in the pack; check your rules". Never infer "nothing required".
- Confidential figures (margins, supplier prices) never go in a letter to the buyer; see the `correspondence` skill.

## Receivables

1. **Terms.** `pay terms --shipment <id> [--invoice <no>] --file terms.json`, parts such as `[{"percent": "30", "due":
   "before_shipment"}, {"percent": "70", "due": "against_documents"}]`. The percents add up to 100.
2. **Documents date.** `pay documents --shipment <id> --on <YYYY-MM-DD>`: the day the documents are issued, which starts
   an "against documents" part.
3. **Payments.** `pay record --shipment <id> --invoice <no> --part <n> --on <date> --amount <x> --currency <CUR>
   [--charges <x>] [--reference <text>]`. A correction is a new entry with `--cancels <id>`; nothing is edited or deleted. A
   currency other than the invoice's is refused; an overpayment is a warning, never a negative amount.
4. **Status.** `pay status --shipment <id> --as-of <date> [--rates <file>] [--shift <percent>] [--lang en]`: per part the
   amount, received, open, due date, days late and bucket (not due, 1-30, 31-60, 61-90, over 90); the exposure at the saved rate
   table in the home currency, and with `--shift` the effect of a rate move both ways; the proceeds deadline and when
   the warning starts. Read the `warnings` aloud. The sheet is saved in `workings/`.

## The LC pre-check

1. **Record** the credit's terms: `lc record --shipment <id> --file lc.json` (see `references/lc-and-receivables.md` for the
   fields). Fields the user does not know stay out; the checks that need them say "not run".
2. **Describe the presentation** the user plans: `presentation.json` holds `presented_on`, `transport` (`kind` one of
   `cmr`, `rail_note`, `bl`, `sea_waybill`, `charter_bl`, `awb`, `multimodal`; `date`; `count`), `insurance` (`amount`,
   `currency`, `cover_from`) and `documents_held`. Same canonical values.
3. **Check:** `lc check --shipment <id> --presentation presentation.json --as-of <date> [--packing packing.json] [--lang en]`.
   It reads the linked commercial invoice by itself. Give `--packing` to compare the packing list with the invoice.
4. **Report** the `words`, then each discrepancy with its article, what the credit says and what the document says. Then the
   `not_run` checks and the `not_checked` list, in every report. One root cause is counted once: a wrong applicant name
   is one discrepancy even if it appears on two documents.
5. **Fix, or amend.** A discrepancy the user can fix in the documents: say which document. One that only an amendment fixes
   (a late shipment date, a short expiry): offer a draft, `draft facts --kind lc_amendment`, then the `correspondence` steps. The
   draft asks the issuing bank, through the applicant; Caravan sends nothing.

## What this does not do

It does not decide whether a bank will accept the documents, does not read signatures or stamps, and does not check ISBP
practice. It checks the data the user gave against the credit's own terms and Caravan's short notes on UCP 600 articles.
Say this in one line when you report.
