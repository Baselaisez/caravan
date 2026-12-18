# LC record, presentation and receivables: the fields

## `lc record` (`lc/terms.json`)

Every field is optional; one that is left out is "not given". A field may be `{"value": ..., "tag": "32B"}` to keep the
bank-message tag the user copied it from.

| Field | Written as | Used by |
|---|---|---|
| `amount`, `currency` | `"27840.00"`, `"USD"` | invoice amount and currency |
| `tolerance_percent` | `"5"` (plain decimal) | amount limit |
| `about` | `true` | the ten percent margin; leave `tolerance_percent` out |
| `applicant`, `beneficiary` | text as the credit writes it | name checks |
| `expiry_date`, `latest_shipment` | `"2027-01-15"` | expiry and shipment-date checks |
| `presentation_days` | whole number | presentation period, counted from the shipment date |
| `partial_shipments`, `transhipment` | `true` / `false` | partial shipments |
| `goods` | list of descriptions | goods description per credit line |
| `incoterm` | the rule only, `"CIP"` | the draft |
| `documents_required` | list of names | documents held |
| `insurance_percent` | `"110"` | insurance amount |

A value written the way a bank writes it is refused with the field named (`E_LC_INVALID`); Caravan never guesses a
century or a decimal separator.

## `lc check`: what each check cites

| Check | Article | Needs |
|---|---|---|
| invoice amount | UCP 600 Art. 18(b); 30(a) with `about` | `amount`, `currency`, a linked invoice |
| invoice currency, applicant, beneficiary | UCP 600 Art. 18(a) | `currency`, `applicant`, `beneficiary` |
| goods | UCP 600 Art. 18(c) | `goods` |
| data across invoice and packing list | UCP 600 Art. 14(d) | `--packing` |
| shipment date | the credit's own latest shipment date (tag 44C) | `latest_shipment`, transport date |
| presentation period, expiry | UCP 600 Art. 14(c) | `presentation_days`, `expiry_date`, `presented_on` |
| partial shipments | UCP 600 Art. 31 | `partial_shipments`, `transport.count` |
| kind of transport document | UCP 600 Art. 19 to 24 | `transport.kind` |
| insurance amount and cover start | UCP 600 Art. 28 | `insurance_percent`, `insurance` |
| documents held | UCP 600 Art. 14(d) | `documents_required`, `documents_held` |

The result is a count of root causes. The saved summary is `lc/last-check.json` (`result`, `as_of`, `discrepancies`,
`not_run`, `words`, `findings`). The `lc_amendment` draft reads it.

## Receivables, in short

`pay status` reports per payment part. The exposure is the open amount in the home currency at the newest saved rate
table dated on or before `--as-of`; with no table it says "not converted". The export-proceeds deadline is the pack's
record (days and the day they are counted from). A pack with no entry gives "nothing recorded in the pack; check your
rules".
