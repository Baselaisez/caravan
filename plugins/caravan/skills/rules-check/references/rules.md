# Rules check: commands and fields

## `origin`

| Command | What it does |
|---|---|
| `origin bom --sku S --file F` | saves the BOM of product S (`origin-bom/`); prints how many materials have `unknown` origin |
| `origin check --shipment ID --line N --agreement A --basis exw\|fob --price P [--rates F] [--as-of D]` | checks line N against agreement A of the destination pack; writes `origin-check/<sku>.json` |

BOM material: `hs_code` (text), `value` (text, a plain decimal such as `"2.10"`), `currency` (already in Caravan's currency
list), `origin` (a country code or `unknown`). A missing value is "not given", never 0.

Verdict: `met`, `not_met`, `cannot_tell`. Words: "meets the rule on the data given", "does not meet the rule on the data
given", "cannot tell". Each is followed by what was not checked.

## `requirements`

`requirements show --shipment ID [--as-of D] [--lang en|tr|ru]` writes `requirements.json`. Result: `recorded`,
`partly_recorded`, `nothing_recorded` or `no_pack`. A row has `kind` (`certification`, `label_language`, `marking` or
`other`), `requirement`, `language`, `source`, `checked_on`, `to_confirm` and `stale`.

## `controls`

| Command | What it does |
|---|---|
| `controls import FILE --list "NAME" --source URL --published D [--today D]` | stores `<data>/controls/<name>.json`; E_CONTROLS_INVALID names the line that is wrong |
| `controls status --as-of D` | each list's age in days against D, and `W_CONTROL_LIST_OLD` for a list over 90 days old |
| `controls screen --shipment ID --as-of D [--lang en\|tr\|ru]` | writes `controls.json` in the shipment: `{result, as_of, words}` plus the hits per line |

Import file: UTF-8 CSV with the header `entry,hs_codes,keywords,note`. `hs_codes` and `keywords` hold several values
separated by `;`. Importing a list under the same name again replaces it.

A hit is one of:

- an HS-code prefix match either way: a list code that starts the line's code, or the line's code that starts a list
  code (a 4-digit list code covers every 6-digit line code under it);
- a whole-word keyword in the line's description, compared after folding (case, accents, dotted and dotless
  letters are folded; a keyword inside a longer word is not a hit);
- the line's code on the Common High Priority List (CHPL), shown as its own hit with source `CHPL`.

Result: `possible_hit`, `no_hit`, `partly_screened` (some lines could not be screened) or `not_screened`. The authority in a possible hit comes from the origin pack's
`export_control` entry; an entry marked to confirm shows `[TO CONFIRM]`. Without an origin pack the words say "your
export-control authority".

Not checked, always: items absent from the imported lists, other control regimes, end use and end user, sanctions, and
lines with no HS code or description.
