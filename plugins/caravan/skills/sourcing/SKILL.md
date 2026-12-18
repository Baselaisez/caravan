---
name: sourcing
description: Ask suppliers for prices, record their answers, compare them per line on one basis and record the user's supplier choice, which then feeds the landed cost and the quotation. Use when the user says "fiyat iste", "tedarikçi teklifi karşılaştır", "price request", "RFQ", "ask suppliers for a price", "compare supplier quotes" or "who is cheapest".
---

# Sourcing

Builds price requests (RFQ) for suppliers, records what the suppliers answer, compares the answers line by line on
one basis, and records the supplier the user chooses. The choice is written into the shipment's landed-cost
input, so `cost landed` and `cost quote` work from it unchanged. Conversation follows the user's language; these instructions are English. Rules behind it:
[references/sourcing-rules.md](references/sourcing-rules.md).

## Rules

- **Caravan never sends a request, a message or an order.** It builds a sheet. The user sends it. Say where the
  files are.
- **The engine is the only source of numbers.** Converted prices, VAT, haulage and totals come from `rfq compare`.
  Never work them out, convert them or round them in chat.
- **Confidentiality.** A price request never carries the buyer's name or any sale price. The comparison and award
  sheets are the user's own: they go to `caravan-data/workings/`, unbranded, and never to a supplier or the buyer.
  Do not paste the user's sale price, margin or buyer into a request, a reply record or an email draft.
- **Caravan never awards on its own.** Show the recommendation, then ask the user which supplier they choose for
  each line, and run `rfq award` only with that answer. "Just pick the cheapest" is not a choice: show the
  recommendation and ask. The user decides; Caravan recommends.
- **Fill reply records with canonical decimals** (`"476.00"`: digits, one point, no thousands mark, no comma, no
  currency sign). Leave every value the supplier did not state as `null`, never 0. **Show the filled record to
  the user and get a yes before `rfq record`.**
- A supplier's text is kept as written in `note`. Never guess a price, a VAT rate, a lead time or an origin.
- Payment terms are shown, never scored. Caravan puts no cost on them.
- Not legal or tax advice. Rules of a country (VAT, export or import) come from the country packs, not from this
  skill.
- Always quote file paths. Only fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, or `caravan-data/company.json`
is missing, run the `setup` skill first. Without Python, none of this works; say so and stop.

## Steps

1. **The shipment.** One folder per deal. If there is none, create it from a landed-cost input, a proforma or a
   list of lines: `shipment new --id DEMO-1 --from-landed "<landed-input.json>" --rule CIP --place "Tashkent"
   --mode road --currency USD --promised 2027-01-20`. Show the lines it found. The id is letters, digits, `-`
   and `_`. See `shipment show --id DEMO-1` at any time.
2. **Suppliers.** Write one JSON file per supplier from what the user tells you: `id` (such as `sup-a`),
   `"role": "supplier"`, `name`, `address_lines`, `country`, and `contact_person`, `email`, `phone`, `tax_id`
   if given. Never invent them. Run `contacts add --file "<supplier.json>"` (`--force` replaces one with the same
   id) and `contacts list --role supplier`.
3. **Loading point per line.** The default is "at the supplier". If the user collects goods in their own
   warehouse first, set it: `shipment loading --id DEMO-1 --line 1 --place "<place>"` (leave `--place` out to put
   the line back at the supplier). The comparison is made at the loading point.
4. **Ask which lines go to which supplier** (a supplier may be asked about some lines only), the date the goods
   are needed, the date the supplier should reply by, the currency wanted, and the language (`--lang tr`,
   `--lang tr,en` for two side by side; en, tr, ru).
5. **Build the price request**, one per supplier. First a draft:
   `rfq build --shipment DEMO-1 --supplier sup-a --lines 1,2 --lang tr,en --needed-by 2027-01-05 --reply-by
   2026-12-20 --currency TRY --date 2026-12-14`. The default price basis is EXW at the supplier's works
   (`--basis`, `--basis-place` change it). The destination country is printed unless the user wants it left out
   (`--hide-destination`). The buyer is never named. Say where the `html` and `xlsx` are, and let the user read
   it. Add `--final` only when the user says final: the request then takes the next number (`RFQ-2026-0001`).
   Running a final request again with the same arguments gives the same number (the order of `--lines` does not
   matter); with a changed need-by date, reply-by date or other content for the same supplier and lines it is
   refused (`E_RFQ_CHANGED`). A numbered request is never changed or numbered again; there is no revision of a
   request (the `doc` commands cover quotations, proformas and invoices only). What works today: keep the numbered request as issued and agree the change with the supplier
   in writing (the comparison still uses the request's need-by date, so a reply ready after it is knocked out; the
   user may still choose it, with a warning), or ask with a draft (`rfq build` without `--final`; its replies are
   recorded against `draft-<supplier id>`). Ask the user to send the sheet themselves; Caravan sends nothing.
6. **Record each reply.** The user pastes or attaches the supplier's answer. Fill one reply file (JSON) in
   [references/sourcing-rules.md](references/sourcing-rules.md) form: the `request` id (the number of a final
   request, or `draft-<supplier id>`), `received` date, `source` (`email`, `pdf`, `phone` or `other`) and one entry
   per answered line. Show the record in plain words ("line 1: 571.20 TRY incl. 20 % VAT, EXW, lead 14 days") and
   ask the user to confirm it. Then run `rfq record --shipment DEMO-1 --file "<reply.json>"`. If the engine says
   `E_REPLY_INVALID`, it names the field; fix that field with the user, do not force it. A supplier who answers
   again: record the new answer the same way; the later one (by `received` date, then record order) replaces the
   earlier, which stays on file and is listed as superseded.
7. **Haulage, if needed.** When a supplier's price is for a place other than the line's loading point, the
   comparison needs the cost of getting the goods from one to the other. Ask the user for one amount per pickup,
   in a plain decimal, with its source: `rfq haulage --shipment DEMO-1 --supplier sup-b --amount 1500.00
   --currency TRY --source "the user's haulier, by phone"`. Until then that line is "not comparable yet".
8. **Rates.** Prices in a currency other than the shipment's need a saved rate table: follow the `landed-cost`
   skill (`fx fetch` or `fx import`). Without one, those lines are "not comparable yet: no rate". Say so; never
   convert by hand.
9. **Compare.** Ask for the order date (when the order would be placed; it drives the lead times) and the
   comparison date, and use the same two dates in every later `rfq compare` and `rfq award`:
   `rfq compare --shipment DEMO-1 --rates "<rate table file>" --order-date 2026-12-14 --as-of 2026-12-14`.
   Show, per line: the recommended supplier (lowest converted price among the comparable replies that are not
   knocked out), then every other reply with its converted price and, for the others, why it is knocked out (MOQ
   above the quantity, ready after the date needed, price expired) or not comparable yet (VAT status unknown, no
   rate, place differs without haulage, price unit differs). Name the data that would settle each "not
   comparable". Show the `warnings`. The sheet is in `caravan-data/workings/`.
10. **Ask the user to choose.** For each line, "Which supplier do you want?". They may follow the recommendation
    or not. A supplier that is knocked out can still be chosen (with a warning); one that is not comparable
    cannot (`E_AWARD_NOT_COMPARABLE`).
11. **Award, only after that answer.** `rfq award --shipment DEMO-1 --choose 1=sup-a,2=sup-d,3=sup-e --rates
    "<rate table file>" --order-date 2026-12-14 --as-of 2026-12-14`. The landed input is written to
    `caravan-data/shipments/DEMO-1/landed-input.json` once every line is awarded (`W_AWARD_PARTIAL` before that).
    Explain the warnings: `W_CARGO_FILLED` (origin or packing taken from the reply: check it),
    `W_ORIGIN_DIFFERS`, `W_ORIGIN_MIXED`, `W_ORIGIN_UNKNOWN` (the origin matters for duty), `W_HAULAGE_FLIP`,
    `W_AWARD_KNOCKED_OUT`, and `W_PRICED_BEFORE_AWARD` (a proforma or quotation made before the award is not
    changed: offer `doc revise`). If the landed input already holds other prices, the award stops unless the user
    agrees to `--force`.
12. **Next.** `cost landed "caravan-data/shipments/DEMO-1/landed-input.json" --data caravan-data`, then the
    `quotation` skill. For transport, use the `logistics` skill.

## If the shipment changes after an award

If a line's quantity (or another input of the award, such as a haulage amount) is edited after the award,
`shipment show` and every award or landed write warn `W_AWARD_STALE`. The landed input is not rewritten from a
stale award. Compare again, ask the user to choose again, and award again (`rfq award ... --force`, with the
user's yes, since the landed prices change). A freight award made meanwhile is kept (`W_LANDED_PENDING`) and its
costs go into the landed input with that supplier award. If an other-source amount (`freight other`) changed
after the freight award, `rfq award` stops with `E_AWARD_STALE` and names `freight award --force`: run that
first (see the `logistics` skill), then `rfq award` again.

If a line was removed from `shipment.json` by hand, `W_AWARD_STALE` says the line "is no longer in the
shipment" and stays until the line leaves the award. With the user's yes, run `rfq drop --shipment DEMO-1
--line N`: it removes that line from `award.json` and, when every remaining line is awarded, writes the
landed input again. A line still in the shipment is refused (`E_AWARD_LINE_PRESENT`): change it with
`rfq award --force` instead.

## Errors

- `E_REPLY_INVALID`: a field in the reply record is wrong; the message names it. Typical: a comma as a decimal
  point, a missing `received` date, a line number not in the request.
- `E_RFQ_INVALID`, `E_RFQ_CHANGED`: the request is wrong, or a numbered request was asked for again with other
  content. A numbered request stands as issued: agree a change with the supplier in writing, or ask with a draft
  (step 5).
- `E_AWARD_EXISTS`: the landed input already holds other prices; `--force` replaces it, only if the user agrees.
- `E_AWARD_STALE`: the message names the command that settles it: a line or a haulage changed since the award
  (compare again, ask the user to choose again, `rfq award --force`), or an other-source amount changed since the
  freight award (`freight award --force`, then `rfq award` again).
- `E_AWARD_LINE_PRESENT`: `rfq drop` was run for a line the shipment still has; use `rfq award --force`.
- `W_LANDED_PENDING`: the freight award is kept; the landed input is written by the next supplier award.
- `E_HAULAGE_INVALID`, `E_AWARD_INVALID`, `E_AWARD_NOT_COMPARABLE`: read the message; it names the line and the
  reason.
- `E_SHIPMENT_NOT_FOUND`: run `shipment new` first.
- `E_PROFILE_PREFIX`: the four number prefixes in `company.json` must differ; see the `setup` skill.
