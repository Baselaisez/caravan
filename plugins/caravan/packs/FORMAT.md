# Country pack format

A pack holds the national rules of one country: tariff rows, customs fees and short texts, each with its
source and the date it was checked. The engine reads packs; it never guesses a rate. A country with no pack
runs in generic mode.

Packs live in `plugins/caravan/packs/<cc>/` (shipped) and `<data>/packs/<cc>/` (the user's own). `<cc>` is the
ISO 3166-1 alpha-2 code in lower case. When both exist, the shipped one wins. `pack check <cc>` validates a
pack; every problem is `E_PACK_INVALID` and names the file and the row.

```
packs/<cc>/
  pack.json      required
  rates.csv      destination packs: duty, excise and VAT rows
  requirements.csv  destination packs: certificates, label language and marking by HS prefix (optional)
  fees.json      destination packs: customs fees
  texts.json     optional: country texts (origin packs)
  codes.csv      optional: national code list, columns code,description
  rules/*.md     short rule summaries in Caravan's own words, sources inline
```

Rules for every file:

- Text is UTF-8 with LF line endings.
- Decimals in JSON are strings (`"0.2"`, `"20.00"`). A JSON number is refused.
- Codes are strings, with their leading zeros.
- Every rate, fee, text and listed file carries `source` and `checked_on` (ISO date, not in the future), unless
  it says `"status": "to_confirm"` (see "Status"). A value last checked more than 12 months before the date it is
  used raises `W_RATE_STALE`.
- A missing rate is empty or `null`, never 0. A `0` means a source states that the tax is not levied.
- Pack texts are Caravan's own words with the source linked. No tariff descriptions, no WCO text.

## pack.json

| Key | Meaning |
|---|---|
| `country` | upper-case ISO-2; must match the folder name |
| `name` | display name |
| `roles` | non-empty subset of `"origin"`, `"destination"` |
| `version` | text, free form |
| `currency` | upper-case ISO 4217 code of the country's money; `null` only together with `"currency_status": "to_confirm"` |
| `currency_status` | optional, `"to_confirm"` or left out: the currency is not settled yet. `pack check` accepts a null `currency` only so marked, and `pack status` lists it |
| `fx_source` | `"tcmb"`, `"cbu"`, `"ecb"` or `"file"`: the exchange-rate table for this country (`file`: rates the user imports with `fx import-csv`) |
| `languages` | non-empty list of language codes |
| `number_format` | optional, or `null`: how the country writes numbers in a product list, one of `comma_dot` (1,234.56), `dot_comma` (1.234,56), `space_comma` (1 234,56), `apostrophe_dot` (1'234.56) or `indian` (12,34,567.89). Product-list import uses it to read a column whose style is otherwise doubtful |
| `legacy_encoding` | optional, or `null`: the Python codec name of the country's older CSV files (for example `cp1254`). Import tries UTF-8 first and then this one |
| `cisg` | optional: `{"value": true, "source", "checked_on"}`. `value` is a JSON boolean (not text): is the country a CISG contracting state. With `"status": "to_confirm"` the `value` may be left out |
| `destination` | required for the destination role, see below |
| `codes_build` | optional, see below |
| `base_amounts` | optional, see below |
| `agreements` | optional: trade agreements the country names, see below |
| `origin_documents` | optional, origin packs only: the certificates of origin, see below |
| `files` | `{"<file>": {"source", "checked_on"}}` (or `{"status": "to_confirm"}`): every file in the folder except `pack.json`, by its path with `/` (for example `rules/duty.md`). A file that is not listed, or listed and missing, is an error, except `codes.csv`, which may be unlisted or listed but absent (`pack build-codes` writes it) |

`agreements`: a list of `{"id", "name", "source", "checked_on"}`. `id` is a short code (letters, digits, `.`, `_`,
`-`; up to 40; compared without regard to case), unique in the pack; `name` is a text map (language code to text, as
in texts.json). An agreement is named by the pack of the origin country and by the pack of the destination country
alike.

`origin_documents`: a list of the certificates of origin an exporter of this country can ask for. Each entry:

| Key | Meaning |
|---|---|
| `name`, `issuer`, `how_to_apply` | each a text map: language code to non-empty text, like a `texts.json` `text`. Anything not settled is written `[TO CONFIRM]` inside the text, and Caravan prints it as written |
| `preferential_proofs` | optional list of `{"agreement", "text"}`: a preferential proof (EUR.1, A.TR and the like) that applies under one agreement. `agreement` must be an `id` in the same pack's `agreements`; `text` is a text map |
| `source`, `checked_on` | required, as everywhere. A `checked_on` more than 12 months old gives `W_RATE_STALE` when the entry is used |

A preferential proof is offered on a sheet only when the origin pack AND the destination pack both name its
agreement. With no destination pack, or none that names the agreement, only the general certificate is offered.

```json
"agreements": [{"id": "XY-ZW", "name": {"en": "..."}, "source": "https://...", "checked_on": "2026-12-13"}],
"origin_documents": [{"name": {"en": "General certificate of origin"}, "issuer": {"en": "..."},
                      "how_to_apply": {"en": "..."},
                      "preferential_proofs": [{"agreement": "XY-ZW", "text": {"en": "..."}}],
                      "source": "https://...", "checked_on": "2026-12-13"}]
```

`destination` (an entry marked `"status": "to_confirm"` needs none of the keys below, though a key that is given
must still be spelt as here; `customs_value_basis: null` is then how a new pack starts):

| Key | Values |
|---|---|
| `customs_value_basis` | `"cif"` or `"fob"` |
| `vat_base` | list from `"customs_value"`, `"duty"`, `"excise"`: what VAT is charged on |
| `min_per_kg_weight` | `"net"`, `"gross"` or `null` (null: the source does not say; landed cost then uses gross kg and warns) |
| `base_rate_origins` | optional: the origin countries (two-letter codes) whose treatment the pack author checked, e.g. `["TR"]`. Landed cost with any other origin, or none, warns `W_ORIGIN_TREATMENT` |

`codes_build` (how `pack build-codes` reads the official file): `sheet`, `code_column`, `description_column`
(a column letter such as `"A"`) are each a name or `null`; `source` and `checked_on` are required. A `null`
name must be given as an option of the command (`--sheet`, `--code-column`, `--description-column`); an option
overrides the pack. With `sheet` null and no `--sheet`, the first sheet of each workbook is read.

`base_amounts`: named base amounts that some fees are counted in. Each key maps to
`{"amount": "<decimal string above 0>", "currency": "<ISO>", "valid_from": "<ISO date>", "source",
"checked_on"}`.

## rates.csv

The header is exactly:

`tax,code,regime,valid_from,valid_to,ad_valorem_percent,min_per_kg,min_currency,proof_of_origin,source,checked_on,note`

- `tax`: `duty`, `excise` or `vat`.
- `code`: 2, 4, 6, 8, 10 or 12 digits, or `*` for every code. A row for a heading (`8501`) stays; it applies to
  every subheading that has no longer row of its own.
- `regime`: `standard`, or the name of an agreement. `proof_of_origin` is required when the regime is not
  `standard`; the preferential rate is a separate row and never replaces the standard one.
- `valid_from`: required date. `valid_to`: empty while the row is in force, else not before `valid_from`.
- `ad_valorem_percent`: empty means the rate is missing. `0` means not levied.
- `min_per_kg`: optional; `min_currency` is required with it (and only with it).
- `source`, `checked_on`: required on every row, unless the row's `status` is `to_confirm`. `note`: free text.
- `status`: an optional last column, after `note`. The header is then the one above plus `,status`. A row with
  `to_confirm` there may leave `source` and `checked_on` empty; lookup returns it marked `[TO CONFIRM]` with
  `W_PACK_TO_CONFIRM`. An empty cell means a sourced, checked row.
- Two rows with the same `tax`, `code` and `regime` whose date ranges overlap are refused; the message names
  both lines.

Lookup rule (`Pack.rate(tax, code, on, regime)`): the code is reduced to digits; rows of that tax and regime
valid on the date are considered. If any has a longer code starting with the given code, the answer is
`national_code_needed`, listing those codes (even when a shorter row also matches: that row, returned with it,
applies only to the subheadings not listed). Otherwise the row with the longest code that is `*` or a prefix of
the given code is `found`; with none, the answer is `no_row`.

## requirements.csv

Optional, in a destination pack. What the pack records for goods under an HS prefix: certificates, label language,
marking. The header is exactly:

`code,kind,requirement,language,source,checked_on,status,note`

- `code`: 2 to 12 digits, an HS prefix. Every row whose code is a prefix of a line's code applies, and they add up.
- `kind`: `certification`, `label_language`, `marking` or `other`; anything else is refused.
- `requirement`: required text, what the pack records. `language`: optional (the language the rule asks for).
- `source`, `checked_on`: required on every row, unless `status` is `to_confirm`; then each may be empty.
- `status`: empty (a sourced, checked row) or `to_confirm`. `note`: free text.
- List the file in `pack.json` `files` like any other.

A line with no row gets "nothing recorded in the <CC> pack; check your rules", never "none" and never a statement
that nothing is required: Caravan lists what the pack holds and gives no legal opinion. `requirements show
--shipment ID --as-of D` writes `requirements.json` in the shipment; a row checked more than 12 months before
`--as-of` is marked stale.

## fees.json

`{"fees": [ ... ]}`. Every fee has `name`, `kind`, `source` and `checked_on` (a fee marked
`"status": "to_confirm"` may leave `source` and `checked_on` out). Unused fields are `null` or left
out. Three kinds:

- `"percent"`: `percent` (string, in %). Optional `min` and `max`, which need `currency`.
- `"fixed"`: `amount` (string) and `currency`.
- `"banded"`: charged per declaration, by band of the customs value.
  - `basis` is `"customs_value"`; `band_currency` is the upper-case currency the band limits are in.
  - `bands`: a list of `{"from", "to", "amount"}`, all strings; `to` may be `null` on the last band only. The
    first `from` is `"0"`; each `from` equals the `to` before it; every `to` is above its `from`; every
    `amount` is above 0.
  - Exactly one of `currency` and `unit`. With `currency`, the amount is in that currency. With `unit`, it
    names a key of `base_amounts` in `pack.json`, and the fee is the band amount times that base amount, in the
    base amount's currency.
  - `percent`, `amount`, `min` and `max` stay `null`.
  - A band other than the first may add `"from_included": true` when its source puts a value of exactly `from`
    in that band (for example "1,000,000 and more").
  - `Fee.band_for(value)` picks the band with `lower < value <= upper` (the first band also takes 0, and a band
    with `from_included` takes its own `from`) and says whether the value sits on a band edge that no band
    settles, where the official table may be read either way.

## Status: `to_confirm`

Any entry of the pack (a `texts.json` entry, a `files` entry, `agreements`, `origin_documents`, `cisg`,
`destination`, `codes_build`, a `base_amounts` key, a fee, a rates row) may carry `"status": "to_confirm"`, the only
status there is. Such an entry may leave `source` and `checked_on` out or `null`; a `source` or `checked_on` that is
given is still checked. It may also leave its body out. An entry with no body counts as missing, never as a
default: the rule it would have set (the proceeds deadline, the VAT refund checklist and so on) is absent.
An entry with a body and `to_confirm` is used, marked `[TO CONFIRM]`, and raises `W_PACK_TO_CONFIRM`. A key that
Caravan does not know is refused even inside a `to_confirm` entry. Without a status, `source` and `checked_on` are
required.

## texts.json

An object of entries. Each has `source` and `checked_on`, and `text` (language code to text), `value`, or
both. An entry may add `also_source`, a second source (non-empty text) such as the act that amended the first.
`value` is a string; `unit` goes with a `value` that is a quantity and is left out when the value is a code.

```json
{"export_proceeds_deadline": {"value": "180", "counted_from": "export_date",
                              "text": {"en": "...", "tr": "..."},
                              "source": "https://...", "checked_on": "2026-12-06"}}
```

The entries below hold the national side (the first three) and the origin side.

- `national_lists`: `lists`, a non-empty list of the national lists a pack checks the buyer against (for example a
  sanctions or restricted-party list). Each list is `{key, name, links, text, to_confirm?, texts?}`. `key` is lower
  case letters, digits, `-` or `_`, unique in the entry; `name` and `text` are text maps; `links` is a list of
  `http(s)` addresses; `to_confirm` is a JSON boolean marking this one list unconfirmed. The entry takes only
  `lists`, `source`, `checked_on` and `status`. Optional per-list `texts` replaces Caravan's generic display text
  for that list. It maps a text name to `{"en", "tr", "ru"}`, all three required and non-empty. The names, with
  the `{values}` each may use: `national_none` (`list`, `date`), `national_note` (`list`, `note`),
  `national_hit_unresolved` (`list`, `ref`), `national_hit_resolved` (`list`, `ref`, `resolution`),
  `msg_national_missing` (none), `msg_national_old` (`list`, `day`, `days`, `today`), `resolution_unmatched`
  (`list`, `ref`), `possible_warning` (`list`), `r_buyer_national_date` (`date`). Any other name or `{value}`
  is refused.
- `invoice_notes`: `notes`, a non-empty list of `{key, text, code?}`: a note the country's invoices carry. `key` as
  above; `text` a text map; `code` an optional non-empty text (the country's own code for the note). The entry
  takes only `notes`, `source`, `checked_on` and `status`.
- `export_declaration_note`: `text`, a text map: the note for the export declaration. The entry takes only `text`,
  `source`, `checked_on` and `status`.

The origin side: Each may add `also_source` and `"status": "to_confirm"`; an unknown key is
`E_PACK_INVALID` naming the file, the key and the allowed keys, even inside a `to_confirm` entry.

- `export_proceeds_deadline`: `value` (days, as text), `counted_from` (`export_date`, `invoice_date` or
  `customs_exit`), `text`. There is no `unit`: the value is days.
- `vat_refund`: `checklist` (`[{key, text}]`), `period` (text), `ceiling_percent` (optional, text), `conversion` (text map).
- `incentives`: `schemes` (`[{key, name, kind, text, warn_days?}]`); `kind` is `inward_processing` or `support`;
  `warn_days` is text such as `"90"`, never a JSON number.
- `export_control`: `authority` (text map), `links` (web addresses), `text`.

The six origin keys, then, are `origin_documents` and `cisg` (in `pack.json`) and `export_proceeds_deadline`,
`vat_refund`, `incentives` and `export_control` (in `texts.json`). `cisg` is described in the `pack.json` table;
`origin_documents` above.

## pack new and pack status

`pack new <cc> --roles origin[,destination] [--name N] [--currency C] [--lang L] [--today D]` writes a skeleton to
`<data>/packs/<cc>/` and runs `pack check` on it. Only `--roles` is required. Defaults: `--name` is the code in
upper case; `--currency` is none, so `pack.json` holds `"currency": null` and `"currency_status": "to_confirm"`;
`--lang` is `en` (several: `en,tr`); `--today` is today, and becomes `version`. `fx_source` is `"file"`. It
refuses with `E_PACK_EXISTS` when the plugin's packs or `<data>/packs` already have the code, so your own pack
never hides a shipped one. The skeleton has every fact marked `to_confirm` and passes `pack check` as it stands:

- an origin pack: `texts.json` with the four origin keys, and `cisg` and `origin_documents` in `pack.json`, none
  with a body;
- a destination pack: `rates.csv` (header only), `fees.json` (`{"fees": []}`) and a `destination` block with
  `customs_value_basis: null`;
- each of its files listed in `files` as `to_confirm`.

`pack status <cc> [--today D]` reads the pack as written and reports `{"to_confirm": [...], "stale": [...],
"counts": {"entries", "to_confirm", "stale", "confirmed"}}`. Each item names its place, such as `pack.json currency`
or `texts.json vat_refund`. `entries` counts the currency, `cisg`, `destination`, `codes_build`, each agreement,
origin document, base amount and listed file, each `texts.json` entry, each fee and each rates row. An entry is
stale when its `checked_on` is more than 12 months before `--today`. Fill in the facts, take the status off each
entry as you check it, and run `pack status` until the first list is empty.

## codes.csv

Header `code,description`; the code is a string of digits, leading zeros kept. A pack folder's `codes.csv`
wins over `<data>/packs/<cc>/codes.csv`. Official lists are not shipped when their licence does not allow it:
the user builds the file with `pack build-codes`.

`pack build-codes <cc> <file> [<file> ...] [--sheet S] [--code-column C] [--description-column D]` writes
`<data>/packs/<cc>/codes.csv` from one or more `.xlsx` or CSV files (a code seen twice keeps its first
description). Dots and spaces are stripped from the code cell; a row is kept only when the result is all digits
and 4 to 12 digits long, and every other row (titles, the header, a column-number row, continuation lines) is
skipped. A code with an odd number of digits had a leading zero lost by the spreadsheet; one is put back, with
`W_HS_LEADING_ZERO` naming the row. An old Excel 97-2003 `.xls` file is refused with `E_INPUT_INVALID`:
save it as `.xlsx` or CSV first.

## rules/*.md

Short summaries in Caravan's own words with the source inline. Listed in `files` like everything else.

## agreements/<id>.json

The rule file of one trade agreement, for the origin check. `<id>` is an `id` in the same pack's `agreements` (a file
whose id is not there is refused), and the file is listed in `files` as `agreements/<id>.json` like everything else.
Caravan keeps the rule as a short formula; it copies no annex text.

```json
{"parties": ["ZZ", "ZY"],
 "proof": {"en": "short text"}, "cumulation": {"en": "short text"}, "tolerance": {"en": "short text"},
 "rules": [{"hs": "6302", "rule": {"any": [{"cth": true}, {"max_nom_percent": "40", "of": "exw"}]}}],
 "source": "https://...", "checked_on": "2026-12-13"}
```

- `parties`: a list of country codes. `proof`, `cumulation`, `tolerance`: text maps (optional).
- `rules`: a list of rows. `hs` is a code of 2, 4, 6 or 8 digits, as text. `rule` is one atom, or `{"any": [rules]}` /
  `{"all": [rules]}` (each a non-empty list; they nest, and stand alone in their object).
- Atoms: `cc`, `cth`, `ctsh`, `wholly_obtained`, `manual` (each is `true`), `max_nom_percent` and `min_rvc_percent`
  (each a percent written as text from "0" to "100", so never a JSON number, with `of` set to `exw` or `fob`).
  An object holds exactly one atom; combine atoms with `all`.
- Every row has a source and the date checked: its own `source` and `checked_on`, else the file's. A row, or the
  whole file, may say `"status": "to_confirm"` instead (see Status). A key that is not listed here is refused.
- `pack check` reads the file; `packs.agreement_rules(pack, id)` returns it, or `None` when the pack has no file for
  that agreement. A rule file never says that a product "originates": it holds the formula only. The user's own
  record of each material (`originating`, `non_originating`, `unknown`) is data (`origin bom`), not a verdict.
