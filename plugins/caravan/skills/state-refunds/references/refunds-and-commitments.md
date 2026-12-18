# Refunds and commitments: field notes

## Purchase (refund purchase)

| Field | Form | Note |
|---|---|---|
| supplier | text | as on the invoice |
| number | text or null | a duplicate (same supplier and number) warns |
| date | YYYY-MM-DD | |
| net, vat | text amount | `"400000.00"`, never a number |
| vat_rate | text percent | `"20"`; net x rate is checked against vat (`W_VAT_ARITHMETIC`) |
| currency | code | one in the currency list |
| shipment | id or null | links the VAT to that shipment's exports |

## Commitment (commit add)

```json
{"id": "IP-1", "scheme": "<pack scheme key>", "authorisation": "<as written>", "issued": "2026-06-01",
 "deadline": "2027-06-30", "value": "100000.00", "currency": "USD",
 "quantities": [{"product": "towel", "quantity": "20000", "unit": "pcs"}],
 "inputs_allowed": {"value": "40000.00", "quantities": [{"product": "yarn", "quantity": "5000", "unit": "kg"}]}}
```

- `value` and `quantities` are each optional, but one is needed. `inputs_allowed` is optional.
- With an origin pack that lists schemes, `scheme` must be one of its keys. With none, any text is kept.

## Imports (commit import)

`{"date": "2026-09-01", "reference": "IMP-1", "currency": "USD", "value": "30000.00", "quantities": {"yarn": "3000"}}`,
one object or a list. Value and quantities are plain decimals as text (`"12.50"`, not `"12,5"` or `"1e3"`). The whole list is checked first: one bad item, or a reference already recorded, refuses all of it. An import cannot cancel; take a link back with `commit link --cancels`.

## How the counting works

- An export counts when its invoice date is on or before `--as-of` and on or before the deadline.
- An export in another currency counts only when a rate table converts it; otherwise it is listed as not converted.
- Percent is the counted value over the committed value, two decimals, rounded half-up once.
- Days left is the deadline minus `--as-of`; a negative number is said as "passed N days ago".

## Never say

"refund due", "commitment met", "closed", "compliant". Say what was counted, what is left, and what was not checked.
