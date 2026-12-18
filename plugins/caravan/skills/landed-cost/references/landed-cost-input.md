# Landed-cost input and result

The input of `cost landed` (and of `cost quote`) is one JSON object. Decimals are strings (`"8.20"`), never JSON
floats; HS codes are text. Unknown fields are refused (`E_INPUT_INVALID`, naming the field).

| Key | Meaning |
|---|---|
| `doc_id` | a short name for this calculation |
| `currency` | the currency of the prices and costs, e.g. `"USD"` |
| `origin` | optional: the country of origin. A two-letter code (`"KE"`) is best; an English or local name (`"Kenya"`) is read too. When the destination pack sets `base_rate_origins`, an origin it does not list, or one that cannot be read, warns `W_ORIGIN_TREATMENT` (which says when it could not be read) |
| `destination` | two-letter country code, e.g. `"UZ"`; with a destination pack its rates are used |
| `shipment_date` | ISO date; rates are looked up for this day |
| `mode` | `sea`, `road`, `rail`, `air` or `multimodal` |
| `allocate_by` | how the shared costs are split over lines: `weight` (gross kg), `value` (goods amount) or `boxes`. Pick it by how the forwarder charges; never by the duty it gives |
| `regime` | `standard` (default) or the name of an agreement the user can prove origin for |
| `lines` | list of lines, below |
| `costs` | exactly `export_clearance`, `main_carriage`, `insurance`, `unloading_at_destination`, `import_clearance`; each an amount (string), `"0"` for none, or `null` when not known |
| `extra_rates` | optional list of rate rows with the fields of `packs/FORMAT.md` `rates.csv` (`tax`, `code`, `regime`, `valid_from`, `ad_valorem_percent`, ... `source`, `checked_on`); a row replaces the pack's row for the same tax, code and regime. For a rate a broker gave you with its source |
| `rates_file` | a rate table saved by `fx fetch` or `fx import`, path relative to `caravan-data` |
| `show_in` | optional currency to show the totals in as well; needs `rates_file` |

Each line: `sku`, `description`, `hs_code` (required), `dest_code` (the destination's national code, only when the
destination rates at national codes), `qty` (above 0), `unit`, `exw_unit_price` (required), `net_kg`, `gross_kg`,
`boxes`. A weight or box count is needed on every line when `allocate_by` uses it, and net or gross kg when a
rate has a minimum per kg.

## The result

- Amounts are whole minor units of `currency` (US cents for USD): `312645` is `3,126.45`. Showing them with the
  decimal point is formatting only; do not recompute them.
- `lines[]` and `totals`: `goods`, `export_clearance`, `main_carriage`, `insurance`, `customs_value`, `duty`,
  `excise`, `fees`, `import_clearance`, `unloading_at_destination`, `vat`, `landed` (everything except VAT) and, on
  a line, `per_unit`. A figure that could not be worked out is `null`.
- `complete` is `true` only when nothing is missing or incomplete. `missing` lists each gap with its reason.
  A figure worked from a missing part is named in `incomplete`.
- `sources`: every rate row, fee, base amount and rate table used, with its source and the date checked.
- `at_rule`: the seller's cost under each Incoterms rule (a rule that cannot be fully worked is `null`).
- `alternatives` (per line) and `landed_alternative`: the figures under another regime's duty row, with its
  `proof_of_origin`.
- `issues`: warnings, below.

## Warnings in plain words

- `W_CUSTOMS_VALUE_FULL_CARRIAGE`: the customs value includes the whole main carriage. Carriage after the border
  may be left out when the invoice shows it separately, so customs value, duty and VAT err high. The broker
  decides.
- `W_REGIME_FALLBACK`: a line has no row under the chosen regime, so its standard row was used.
- `W_MIN_WEIGHT_ASSUMED`: the pack does not say whether a per-kg minimum is on net or gross weight; gross is
  used, so the duty errs high.
- `W_CUSTOMS_BASIS_ASSUMED`: no destination pack; a CIF customs value and standard VAT base were assumed.
- `W_FEE_BAND_EDGE`: the customs value sits on a fee band's edge, which the official table may read either way.
- `W_RATE_STALE`: a rate or fee was last checked more than 12 months before today (or before `--today`), not the
  shipment date.
- `W_RATE_DATE`: the rate table is more than 10 days from the shipment date, or after it.
- `W_ORIGIN_TREATMENT`: the pack's base duty rate was checked for other origins (the origins the pack names in `base_rate_origins`); the input's
  origin, or no origin, may not get most-favoured-nation treatment, and an extra duty Caravan does not model may apply.

## Destination pack notes

The destination pack's `rules/*.md` are the place for what a country's rates leave out: which origins its base duty
rate was checked for, any extra duty or proof-of-origin rule (which Caravan may not model), which agreements it
names and what is still `[TO CONFIRM]`. Read them for the lane in hand and quote their source and date; do not
answer from memory. With an origin the pack did not check, or none, the engine warns `W_ORIGIN_TREATMENT`. A
per-kg minimum whose weight basis the pack does not settle is `[TO CONFIRM]` and the engine warns
`W_MIN_WEIGHT_ASSUMED`. A pack with no preferential rows for a code means no preference is known for it, not that
none exists. Not legal or tax advice; confirm with a customs broker.
