# HS code rules, in plain words

Use this page to explain a result to the user. Caravan's own words; no tariff or HS texts are copied here.

## What the codes are

- The first 6 digits are the same worldwide (the Harmonized System). Beyond 6, every country has its own
  national digits (how many depends on the country; the pack says). The same 6 digits can have different national codes, and different
  duty rates, in two countries.
- Codes are text, with their leading zeros. `0401` and `401` are not the same.
- Dots, spaces and hyphens are allowed when typing; the engine strips them (`6302.21` is `630221`).

## What the engine does

- `hs check` normalizes a code, finds it in the country's code list when one is built, and lists the national
  codes below a shorter code.
- `hs suggest` ranks past classifications the user recorded and, when the list is built, the list's own
  descriptions, by how well the words match. It is a word match, not a ruling.
- `hs record` remembers a confirmed pair (description, code) in `caravan-data/classifications.json`.
- The classification of a product is the importer's and exporter's responsibility, and the customs authority
  decides in the end. A binding ruling comes from the authority, not from Caravan.

## Common High Priority List (CHPL)

An EU list, in tiers, of items that the EU asks exporters to watch because they can end up in Russia's or
Belarus's military supply. Exporting a listed item, including to a third country, calls for extra care for Russia
and Belarus related trade. Caravan holds only
the codes and the tiers, and checks a line's code against them. A hit gives `W_CHPL`; it is a prompt to
look closer, not a finding of a breach. The exporter and its bank can face sanctions risk, so a specialist should
check. The list is public; the repository records which version Caravan holds (`version`, `checked_on`).

## Never

- Never choose, change or word a classification to reach a lower duty, and never compare codes by duty.
- Never split a shipment or lower a declared value to avoid duty.
- Not legal or tax advice; confirm with a customs broker.
