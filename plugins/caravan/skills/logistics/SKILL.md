---
name: logistics
description: Ask forwarders for freight quotes, record and compare their answers, record the user's forwarder choice into the landed cost, then prepare booking data, a status log, the CMR, bill-of-lading and certificate-of-origin application data, and a load plan (pallets, and container or trailer). Use when the user says "navlun teklifi al", "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi", "konşimento bilgisi", "menşe şahadetnamesi başvurusu", "palet planı", "how many pallets, which container?", "freight quote", "book the truck", "where is my shipment" or "bill of lading data".
---

# Logistics

Builds freight quote requests for forwarders, records and compares their answers, and records the forwarder the
user chooses. The choice fills the five transport cost items of the shipment's landed-cost input. It also
prepares the data sheets the user hands to the forwarder, the carrier or the issuing body, and keeps a status log
of the shipment. Road and sea only. Conversation follows the user's language; these instructions
are English. Rules behind it: [references/logistics-rules.md](references/logistics-rules.md).

## Rules

- **Caravan never books, sends or issues anything.** It builds data sheets. The booking sheet is marked "BOOKING
  DATA - NOT A BOOKING". The CMR, bill-of-lading and origin sheets are data for the person who issues the
  document; they are not the document, not a certificate and not a customs filing. The user sends the sheets
  and does the booking.
- **The engine is the only source of numbers.** Converted amounts, totals, cargo weights and volumes come from
  the engine. Never work them out in chat.
- **Confidentiality.** A freight request never carries the buyer's name or any sale price: it names the delivery
  place and country only. Comparison and award sheets are the user's own: they go to `caravan-data/workings/`,
  unbranded. The data sheets for other people (`caravan-data/shipments/<id>/sheets/`) carry the user's brand only.
  Nothing here goes to `caravan-data/documents/`, which is buyer-facing.
- **Caravan never awards on its own.** Show the recommendation, then ask which forwarder the user chooses, and run
  `freight award` only with that answer. "Just pick the cheapest" is not a choice. The user decides; Caravan
  recommends.
- **Fill reply records with canonical decimals** (`"1050.00"`), leave unquoted items `null`, never 0, and **show
  the record to the user and get a yes before `freight record`.** Keep a forwarder's other charges under their own
  names; never fold one into a cost item yourself.
- **Facts marked `[TO CONFIRM]`** (a procedure, a fee, a form name from a country pack) are not settled. Show them
  as they are, and tell the user to check them with the issuing body. Never drop the mark.
- A preferential proof of origin is offered only where the packs of both countries name the agreement. Caravan
  does not decide origin or which proof applies.
- Not legal or customs advice. Country rules come from the country packs, not from this skill.
- Always quote file paths. Only fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, or `caravan-data/company.json`
is missing, run the `setup` skill first. Without Python, none of this works; say so and stop.

## Steps: freight

1. **The shipment** must exist, with the Incoterms rule, the named place and the mode (`road` or `sea`; rail, air
   and multimodal are not covered, `E_MODE_NOT_COVERED`). If supplier prices were compared first, the `sourcing`
   skill did this. Otherwise: `shipment new --id DEMO-1 --from-landed "<landed-input.json>" --rule CIP --place
   "Tashkent" --mode road --currency USD --promised 2027-01-20`. Check it with `shipment show --id DEMO-1`; it
   warns `W_AWARD_STALE` if the lines changed after an award.
2. **Forwarders.** One JSON file per forwarder from what the user tells you (`id` such as `fwd-x`, `"role":
   "forwarder"`, `name`, `address_lines`, `country`, optional `contact_person`, `email`, `phone`, `tax_id`):
   `contacts add --file "<forwarder.json>"`, then `contacts list --role forwarder`. Never invent them.
3. **The cargo.** The request needs packages, kinds and weights. Set the kind of package where missing:
   `shipment kind --id DEMO-1 --line 1 --kind cartons`. Pickup points come from each line's loading point
   (`shipment loading --id DEMO-1 --line 1 --place "<place>"`; the default is at the supplier).
4. **Ask** which forwarders, the equipment (road: `FTL` full truck or `LTL` part truck; sea: `20GP`, `40GP`,
   `40HC` or `LCL`), whether cargo insurance should be quoted (`--insurance`), any dangerous goods (default:
   none declared), the reply-by date, and the order date (when the order would be placed: ready dates count from
   it).
5. **Build the request**, one per forwarder; first a draft:
   `freight request --shipment DEMO-1 --forwarder fwd-x --equipment FTL --insurance --reply-by 2026-12-18
   --order-date 2026-12-14 --lang en --date 2026-12-14`. Say where the `html` and `xlsx` are. Add `--final` only
   when the user says final: the request takes the next number (`FRQ-2026-0001`). **A final request that is run
   again needs the same `--order-date` (and the other same arguments) as the first run; otherwise the content
   check refuses it (`E_REQUEST_CHANGED`) and the numbered request stands as issued.** To ask the same forwarder
   again for the same equipment with changed content (the cargo changed, insurance is wanted now), and only when
   the user says so, add `--new-number` to the final request: it takes a new number, and `W_REQUEST_NEW_NUMBER`
   names the earlier one, which stays on record with its replies. If the first number was cancelled
   (`doc cancel`), a final request is refused with `E_REQUEST_CANCELLED`; with the user's yes, add `--new-number`
   to ask again under the next number. A final price request in the `sourcing` skill has no such option. The user sends the sheet themselves.
6. **Record each reply.** The user pastes or attaches the forwarder's answer. Fill one reply file in the form of
   [references/logistics-rules.md](references/logistics-rules.md): `request` id (the number, or
   `draft-<forwarder>-<equipment>`), `received`, `source` (`email`, `pdf`, `phone` or `other`), one `currency`,
   an amount for each of the five items the forwarder quoted (`null` for the rest), `others` for any other
   charge by its name, `transit_days`, `valid_until`, `free_days`, `conditions`. Show it in plain words and get a
   yes, then `freight record --shipment DEMO-1 --file "<reply.json>"`. The engine names a wrong field
   (`E_REPLY_INVALID`). A forwarder who answers again: record it the same way; the later answer replaces the
   earlier, which is kept and listed as superseded.
7. **Amounts from another source.** Insurance often comes from an insurer, clearance from the user's own broker.
   Enter one per item with its source: `freight other --shipment DEMO-1 --item insurance --amount 120.00
   --currency USD --source "insurer's offer"`. It counts for every reply that does not quote that item. The five
   items: `export_clearance`, `main_carriage`, `insurance`, `unloading_at_destination`, `import_clearance`.
8. **Place other charges.** Each charge a forwarder lists beyond the five items must be placed by the user on one
   item, or marked outside the price. Ask, then `freight place --shipment DEMO-1 --reply draft-fwd-y-FTL_1
   --charge "customs escort" --on main_carriage` (or `--on outside`: listed, never added). An unplaced charge
   blocks the award (`E_AWARD_UNPLACED_CHARGE`).
9. **Rates and dates.** Amounts in another currency need a saved rate table (`fx fetch` or `fx import`, as in the
   `landed-cost` skill). Ask for the order date and the comparison date, and use the same `--order-date` in
   every later `freight compare` and `freight award`.
10. **Compare.** `freight compare --shipment DEMO-1 --rates "<rate table file>" --order-date 2026-12-14 --as-of
    2026-12-14`. Show, per forwarder: the amounts per item and where each came from (forwarder or other source),
    the total of the items the seller pays under the rule, the arrival date, and the status. A forwarder is
    "not comparable" while an item the seller pays is neither quoted nor covered by another source. It is
    knocked out if it arrives after the promised delivery date, or its price has expired. Items the buyer pays
    are shown but do not rank. The recommendation is the lowest total among those not knocked out. List every
    unplaced charge. `W_FREIGHT_CARGO_CHANGED` marks an answer to a request that asked about other cargo than the
    shipment's now (a quantity, weight, volume, package count or pickup changed since): its amounts may not fit, so
    suggest the user asks that forwarder to confirm, or asks again (`--new-number`, step 5). The warning stays even after a draft request is built again: the reply keeps
    the cargo it was asked about. The sheet is in
    `caravan-data/workings/`.
11. **Ask the user to choose.** "Which forwarder?" Do not award before the answer.
12. **Award.** `freight award --shipment DEMO-1 --forwarder fwd-x --rates "<rate table file>" --order-date
    2026-12-14 --as-of 2026-12-14`. Add `--reply <reply id>` when the forwarder has more than one current answer,
    and `--prefer-other insurance` when the user wants the other source's amount for an item. All five cost items
    go into the landed input; an item with no amount is written as missing and the award warns, so the landed
    cost shows what depends on it. If the suppliers are not fully awarded yet, or their award no longer fits the
    shipment (a quantity or haulage changed since), the freight award is kept (`W_LANDED_PENDING`) and the landed
    input is written by the next supplier award (`rfq award`, see the `sourcing` skill). The award also warns
    `W_FREIGHT_CARGO_CHANGED` as in step 10. `--force` replaces an award or landed costs already written
    (`E_AWARD_EXISTS` without it); use it only when the user agrees. After an other-source amount changes
    (`freight other`), award the freight again with `--force` so the landed input takes the new amount.
13. **Next.** `cost landed "caravan-data/shipments/DEMO-1/landed-input.json" --data caravan-data`, then the
    `quotation` skill.

## Steps: booking data, status, transport and origin sheets

1. **Booking data**, for the awarded forwarder: `shipment booking --id DEMO-1 --order-date 2026-12-14 [--notify-file
   "<notify.json>"] [--marks "<as written on the cartons>"] [--lang en]`. Show what is still "to confirm" on the
   sheet. The user sends it to the forwarder and books with them. Say clearly that nothing is booked.
2. **Status log.** The user tells you what happened; record each event with its date:
   `shipment log add --id DEMO-1 --event booked --on 2026-12-16 --ref "FRQ-2026-0001"`. Events: `booked`,
   `picked_up`, `export_cleared`, `departed`, `border_crossed`, `arrived`, `import_cleared`, `delivered`, `other`.
   Add `--place`, `--note` and `--ref` (CMR number, container and seal numbers, bill-of-lading number) when given.
   The log is append-only: to take back a wrong entry, add `--event cancel --on <date> --cancels <entry number>`.
   Never invent an event; Caravan does not look up carriers.
3. **"Where is my shipment?"** `shipment log show --id DEMO-1 --as-of <today's date>` gives the latest event, the
   days since it and the promised date. Say what the user last recorded and that Caravan has no live tracking.
   Show the warnings: `W_SHIPMENT_LATE` (past the promised date and not delivered), `W_STATUS_ORDER` (events out
   of order), `W_STATUS_FUTURE` (a date after today).
4. **CMR data (road).** `shipment cmr --id DEMO-1 --packing "<packing-list.json>" --invoice
   "<legal-invoice.json>" --place-taken-over "<place>" --taken-over-on 2027-01-03 [--instructions "<text>"]
   [--special-agreements "<text>"] [--marks "<text>"]`. **Before the legal invoice exists**, leave `--invoice`
   out: the sheet refers to the proforma and is marked **preliminary** (`W_TRANSPORT_PRELIMINARY`). Say so, and
   run it again with `--invoice` once the invoice exists. Packages, kilograms, HS codes and the consignee are
   checked against the invoice and the packing list; a difference blocks the sheet (`E_TRANSPORT_MISMATCH`), so
   show it and let the user correct the source.
5. **Bill-of-lading data (sea).** `shipment bl --id DEMO-1 --packing "<packing-list.json>" --invoice
   "<legal-invoice.json>" --port-loading "<port>" --port-discharge "<port>" [--consignee named|to_order|
   to_order_of_shipper] [--bill-type bill_of_lading|sea_waybill] [--vessel "<vessel and voyage>"] [--container
   "<number>:<seal>"] [--originals 3] [--notify-file "<notify.json>"] [--freight-terms prepaid|collect]`. The
   same checks and the same preliminary mark apply. The number of originals is "to confirm" when left out.
6. **Certificate-of-origin application data.** `shipment origin --id DEMO-1 --packing "<packing-list.json>"
   --invoice "<legal-invoice.json>"`. The sheet names the certificate, who issues it and how to apply, from the
   exporting country's pack. With no pack it says it is a general certificate of origin from a chamber of
   commerce, to be checked with the chamber. A preferential proof appears only where both countries' packs name
   the agreement. Every line's origin comes from the supplier's reply and is checked against the invoice
   (`E_ORIGIN_MISMATCH`, `E_ORIGIN_UNKNOWN`). Anything marked `[TO CONFIRM]` on it is for the user to check with
   the issuing body (`W_ORIGIN_TO_CONFIRM`).
7. **Load plan** ("palet planı", "how many pallets, which container?"). `load plan --shipment DEMO-1 --boxes
   "<boxes.json>" --pallet 1200x800 --pallet-height 144 --tare 25 --max-height 1800 [--stack 2] [--equipment-file
   "<file>"] [--lang en]`. Ask the user for the pallet (size, own height, own weight) and the load height they
   allow; never assume them. Box sizes come from the boxes file (`{"lines": [{"no": 1, "box_mm": [600, 400, 400]}]}`,
   mm), else from each line's `box_cm`. Weights come from the line's gross kg. Report the engine's pallets, CBM
   (the boxes' own volume, not the pallets'), gross kg with the pallets' tare, and, per equipment, places, loading
   metres (road only) and whether it fits. A line that cannot go on the pallet is listed with its reason and is
   left out of the totals ("does not fit on a pallet: line N", "not planned: size missing"); say so, and never
   count it as fitting. Equipment sizes are typical: the user's carrier figures win (`--equipment-file`). A trailer
   payload that shows as not known means the weight was not checked against it: say that. Always say it is an
   estimate and that a loader may fit more. Never say a load "fits legally" or is allowed: axle and road limits
   belong to the carrier. The files go to `caravan-data/shipments/<id>/loadplan/`.
8. **Hand over.** Say where the files are. The user sends them.

## Errors

- `E_NO_FREIGHT_AWARD`: the booking sheet needs an awarded forwarder; run the award first.
- `E_AWARD_STALE` (and `W_AWARD_STALE` on `shipment show`): an award no longer fits; the message names the command
  that settles it (`rfq award --force` for a changed line or haulage, `freight award --force` for a changed
  other-source amount). The landed input is not rewritten from a stale award.
- `E_REQUEST_CHANGED`: a numbered request was run again with other content (often another `--order-date`). Run
  it with the first run's arguments (they are in `frq/<number>.json`), or ask again under a new number with
  `--new-number` (step 5).
- `W_LANDED_PENDING`, `W_FREIGHT_CARGO_CHANGED`, `W_REQUEST_NEW_NUMBER`: see steps 12, 10 and 5.
- `E_AWARD_UNPLACED_CHARGE`: place each other charge (`freight place`).
- `E_AWARD_NOT_COMPARABLE`: an item the seller pays is quoted by nobody; ask the forwarder, or enter an amount
  with `freight other`.
- `E_TRANSPORT_INCOMPLETE`, `E_TRANSPORT_INVALID`, `E_BOOKING_INVALID`, `E_LOG_INVALID`: the message names the
  field.
- `E_PROFILE_PREFIX`: the four number prefixes in `company.json` must differ; see the `setup` skill.
