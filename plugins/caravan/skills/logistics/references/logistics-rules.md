# Logistics rules

What the `logistics` skill relies on. The engine (`freight` and `shipment`) does the work; this page says what it
expects and how it decides, so Claude can explain it. The design is in the repository's `docs/superpowers/specs/`.

## The five cost items

Caravan's landed cost has five transport items. A freight request asks the forwarder for all five. The ones the
seller pays under the shipment's Incoterms 2020 rule are marked required; the others are asked "for our cost
estimate at destination", because the landed cost to the buyer's door needs them.

| Item | Key |
|---|---|
| clearance at export | `export_clearance` |
| main carriage | `main_carriage` |
| cargo insurance | `insurance` |
| unloading at destination | `unloading_at_destination` |
| clearance at import | `import_clearance` |

Example: under CIP the seller pays export clearance, main carriage and insurance. The engine knows which items
each rule gives to the seller; do not work it out.

## The freight reply record

One JSON file per reply, canonical decimal strings, one currency per reply.

```json
{
  "request": "FRQ-2026-0001",
  "received": "2026-12-16",
  "source": "email",
  "currency": "USD",
  "items": {
    "export_clearance": "150.00",
    "main_carriage": "1050.00",
    "insurance": null,
    "unloading_at_destination": "60.00",
    "import_clearance": "200.00"
  },
  "others": [{"name": "customs escort", "amount": "25.00", "placed_on": null}],
  "transit_days": 12,
  "valid_until": "2027-01-31",
  "free_days": 3,
  "conditions": "Rate holds for one truck; payment 30 days after delivery"
}
```

| Field | Meaning |
|---|---|
| `request` | the request id: its number, or `draft-<forwarder id>-<equipment>` for a draft |
| `items` | an amount for each item the forwarder quoted; `null` for an item not quoted. Never 0 |
| `others` | any other charge by its name and amount, with `placed_on` `null` until the user places it |
| `transit_days` | days from pickup to arrival |
| `valid_until` | the last day the rate holds |
| `free_days` | free time for the container or truck; `null` if not stated |
| `conditions` | the forwarder's conditions, as written |

A reply's id is `<request id>_<n>`. A forwarder who answers again: the later reply (by `received`, then record
order) replaces the earlier in the comparison; the earlier stays on file, listed as superseded.

## Comparison

- **Comparable:** every item the seller pays is quoted by the forwarder, or covered by an amount from another
  source (`freight other`), converted to the shipment currency with a dated rate table. Otherwise "not comparable
  yet", with the missing item named.
- **Knocked out:** the goods, ready on the latest ready date, would arrive after the promised delivery date; or the
  rate expired on the comparison date. Ready dates count from the order date (`--order-date`) plus the awarded
  lead times.
- **Recommended:** the lowest converted total of the items the seller pays, among those not knocked out. Buyer-paid
  items are shown but do not rank.
- **Other charges** (terminal handling, border fees and the like) are placed by the user on one of the five items,
  or marked outside the price. Outside charges are listed, never added. Caravan adds no sixth item.
- The comparison is a recommendation. Only `freight award` with the user's choice records anything.

## The award

Writes all five cost items into the shipment's landed-cost input: the forwarder's amount where it quoted the item,
otherwise the other-source amount (`--prefer-other` makes the other source win for a named item). An item with
neither is `null`, so the landed cost marks what depends on it as incomplete, and the award warns. A changed award
needs `--force`. The award stands only while the shipment's lines are unchanged (`E_AWARD_STALE`).

## Numbers and dates

- A numbered request (`FRQ-...`) is issued once. Running `--final` again with the same arguments, the same
  `--order-date` included, gives the same number. Changed content is refused, because the number belongs to the
  content already issued.
- Every command that compares dates takes `--as-of` (and `--order-date` where it applies). Give them explicitly
  and use the same values in `freight compare` and `freight award`.

## Booking data

For the awarded forwarder: the shipper (the user's company), the consignee (the buyer, from the proforma or
invoice), the optional notify party, the pickups with addresses and ready dates, the cargo lines (description, HS
code, packages and kind, net and gross kg, volume), marks and numbers, the Incoterms rule and place, whether
freight is prepaid or collect (from the rule), and the references (document numbers, the forwarder's quote
reference). It is unnumbered and marked as booking data, not a booking.

## The status log

Events: booked, picked up, export cleared, departed, border crossed, arrived, import cleared, delivered, other.
Each has a date, and may have a place, a note and a reference (CMR number, container and seal numbers,
bill-of-lading number). The log is append-only; a wrong entry is taken back by a `cancel` entry that names it.
`log show` gives the latest status, the days since it, the promised date, and warnings: past the promised date
and not delivered, events out of order, a date in the future. Caravan does not fetch anything from carriers.

## Transport and origin data sheets

The CMR (road), bill-of-lading shipping-instruction (sea) and certificate-of-origin application sheets are data
for the person who issues the document. They are unnumbered and say so.

- **Source of the figures:** the commercial invoice data (the legal invoice's figures) and the packing list.
- **Cross-check:** packages, gross and net kg, HS codes and the consignee must match across the invoice, the
  packing list and the shipment; on the origin sheet each line's country of origin must match too. A figure or
  origin that differs blocks the sheet; other differing text warns.
- **Preliminary:** with no invoice the sheet refers to the proforma and is marked preliminary. Run it again when the
  legal invoice exists.
- **CMR:** sender, consignee, place and date of taking over, place of delivery, documents attached, marks,
  packages and kind, goods, HS codes, gross kg, volume, the sender's instructions, who pays the carriage. Fields
  are named, not numbered. The CMR Convention governs the document; Caravan only prepares the data.
- **Bill of lading:** consignee named, to order, or to order of shipper; notify party; ports; vessel and voyage
  after booking; containers and seals; freight prepaid or collect; number of originals.
- **Certificate of origin:** the certificate, who issues it and how to apply come from the exporting country's
  pack (`origin_documents`). With no pack: "a general certificate of origin, issued by a chamber of commerce in your
  country; check with your chamber". A preferential proof appears only where the origin pack **and** the
  destination pack both name its agreement. Caravan does not decide origin. Facts marked `[TO CONFIRM]` are not
  settled; the user checks them with the issuing body.

## Where the files go

| What | Where |
|---|---|
| freight requests, for the forwarder | `caravan-data/shipments/<id>/sheets/frq_<number or draft-forwarder-equipment>.html` and `.xlsx` |
| booking, CMR, bill-of-lading, origin sheets | `caravan-data/shipments/<id>/sheets/` (the user's brand only) |
| request records | `caravan-data/shipments/<id>/frq/` |
| forwarder replies | `caravan-data/shipments/<id>/freplies/` |
| amounts from other sources, status log | `caravan-data/shipments/<id>/other_sources.json`, `status.jsonl` |
| the supplier award and the freight award (records) | `caravan-data/shipments/<id>/award.json`, `freight-award.json` |
| comparison and award sheets | `caravan-data/workings/`, unbranded, internal |
| the landed-cost input | `caravan-data/shipments/<id>/landed-input.json` |

Nothing here goes to `caravan-data/documents/`, which holds the buyer's documents.

## The load plan

- **Per line, no mixed pallets.** The box stands upright (its height is vertical). The planner takes the better of its two
  floor orientations on the pallet. Layers = (load height - the pallet's own height) // box height. Pallets for a line
  = boxes divided by boxes per pallet, rounded up.
- **Pallets into equipment.** The better of two uniform grids (the pallet's length along the equipment's length, or
  turned). Loading metres, road only, are the rows the floor places take times the pallet side along the length. Two
  high only with `--stack 2` and only when two loaded pallets fit under the roof.
- **CBM is the boxes' own volume**, never the pallets'. Gross kg is the lines' gross plus each pallet's tare.
- **A line that cannot be planned** is listed with its reason and left out of the totals: a box longer than the
  pallet both ways, a box taller than the load height, no boxes, no size. With nothing planned, nothing fits.
- **Equipment** is in `data/equipment.json`, typical sizes with their source and the date read. Your carrier's
  figures win. The trailer's payload and a second source for its size are `[TO CONFIRM]` (`null`): a plan with no
  payload is not checked against weight.
- **An estimate only.** A loader may fit more. Caravan states nothing about legal axle or road limits.
