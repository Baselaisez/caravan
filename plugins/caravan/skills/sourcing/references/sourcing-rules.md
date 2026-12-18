# Sourcing rules

What the `sourcing` skill relies on. The engine (`rfq`) does the work; this page says what it expects and how it
decides, so Claude can explain it. The design is in the repository's `docs/superpowers/specs/`.

## The reply record

One JSON file per reply. The engine accepts **canonical decimal strings only**: digits, one point, no sign, no
thousands mark, no comma, no currency sign. Money and rates are never JSON numbers.

```json
{
  "request": "RFQ-2026-0001",
  "received": "2026-12-17",
  "source": "email",
  "lines": [
    {
      "line": 1,
      "unit_price": "571.20",
      "currency": "TRY",
      "price_unit": null,
      "units_per_price_unit": null,
      "vat_included": true,
      "vat_rate": "20",
      "rule": "EXW",
      "price_place": "supplier_works",
      "moq": "1000",
      "lead_days": 14,
      "payment": {"advance_percent": "30", "credit_days": null, "text": "30 % advance, balance before loading"},
      "valid_until": "2027-01-31",
      "origin": "TR",
      "packing": {"pcs_per_box": 10, "box_cm": ["60", "40", "30"], "net_kg_per_box": "16", "gross_kg_per_box": "17"},
      "note": null
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `request` | the request id: the number of a final request (`RFQ-2026-0001`), or `draft-<supplier id>` for a draft |
| `received` | the date the answer came in, `YYYY-MM-DD` |
| `source` | `email`, `pdf`, `phone` or `other` |
| `line` | the shipment line number; one entry per line the supplier answered |
| `unit_price`, `currency` | the price as written, per unit of the line (or per `price_unit`, below) |
| `vat_included` | `true`, `false`, or `null` when the supplier did not say |
| `vat_rate` | the VAT percent as a string (`"20"` means 20 %); `null` when not stated |
| `rule`, `price_place` | the Incoterms 2020 rule the price is on, and its place: `"supplier_works"` or a place text |
| `moq` | the minimum order quantity |
| `lead_days` | days from the order to the goods being ready |
| `payment` | `advance_percent`, `credit_days` and the text as written; shown, never scored |
| `valid_until` | the last day the price holds |
| `origin` | the country of origin of the goods (ISO code) |
| `packing` | pieces per box, box size in cm, net and gross kg per box |
| `note` | any text that does not fit: a range, "on request", a condition |

Anything the supplier did not state is `null`. Never 0, never a guess.

## Replies as suppliers write them

| The supplier wrote | The record |
|---|---|
| `476,00` (decimal comma) | `"476.00"`. A raw `"476,00"` is `E_REPLY_INVALID` naming the field; it is never read as 47600 |
| `450 USD + VAT` (a price without VAT, as many suppliers write it) | `"450.00"`, `currency` `USD`, `vat_included` false, and the VAT rate: ask the user which rate applies, so the VAT can be shown. If it is not known, `null`: the line is still comparable on the net price, and the missing rate is a gap on the sheet |
| `476-480` (a range) | `unit_price` `null`, the text in `note`. Ask the supplier for one price |
| "price on request", "call us" | `unit_price` `null`, the text in `note` |
| a price per box when the line is in pieces | `price_unit` `"box"` and `units_per_price_unit` the pieces in a box (`"10"`). Without the conversion the line is "not comparable yet: unit differs" |
| "incl. VAT" with no rate | `vat_included` true, `vat_rate` `null`: ask for the rate; the line is "not comparable yet: VAT rate missing" until it is known |
| nothing about VAT | `vat_included` `null`: "not comparable yet: VAT status unknown" |
| "delivered to our warehouse" | `rule` `DAP` (or what the supplier says), `price_place` the place. Haulage is then needed |

Show the filled record to the user and get a yes before `rfq record`.

## A supplier answers twice

The later reply to the same request (by `received` date, then by record order) replaces the earlier one in the
comparison. The earlier reply stays on file and is listed as superseded on the sheet.

## The common basis

Every price is brought to one basis, the **shipment currency, without VAT, at the line's loading point**, and the
adjustments are shown one by one:

- **Currency:** converted with a saved rate table; the rate, its source and its date are printed. No table, or no
  rate for that currency in it: "not comparable yet: no rate for XXX in <table>". A table older than the
  comparison date by more than the rate-age rule allows gives a warning.
- **VAT:** a price with VAT is brought to the net price with the stated rate; the VAT is shown apart.
- **Place:** if the price is for another place than the loading point, the haulage the user entered
  (`rfq haulage`) is added, shared over that supplier's lines on the shipment's allocation basis. No haulage
  entered: "not comparable yet".

## Knock-outs

A reply is shown but left out of the recommendation when:

- the minimum order is above the quantity asked;
- the goods would be ready (order date + lead days) after the date needed;
- the price had expired on the comparison date.

## The recommendation

Per line, the lowest converted price among the comparable replies that are not knocked out. A tie goes to the
shorter lead time, then the earlier reply. Payment terms are shown, never scored. It is a recommendation; only the
user's choice (`rfq award`) records anything.

Not modelled, and listed as limits on the comparison sheet: the trader's own handling costs before loading, and
the cost of money in payment terms.

## What the award does

- Writes each line's price into the shipment's landed-cost input once every line is awarded, so the line's goods
  value equals its converted total on the award sheet to the minor unit.
- Writes each line's origin from the chosen reply when the shipment line has none, and warns where it differs or
  where the lines do not share one origin (the landed input keeps one origin per shipment).
- Fills packing figures the user has not given; the user confirms them.
- Records the date and whether the choice followed the recommendation.
- Never changes a proforma or quotation already issued; it lists them so the user can revise.
- Replaces a landed input that holds other prices only with `--force`.

## Where the files go

| What | Where |
|---|---|
| price requests (sheets), for the supplier | `caravan-data/shipments/<id>/sheets/rfq_<number or draft-supplier>.html` and `.xlsx` |
| request and reply records | `caravan-data/shipments/<id>/rfq/` |
| comparison and award sheets | `caravan-data/workings/`, unbranded, internal |
| the landed-cost input | `caravan-data/shipments/<id>/landed-input.json` |

Nothing here goes to `caravan-data/documents/`, which holds the buyer's documents.
