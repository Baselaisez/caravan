# Landed cost without Python

Use this only when no Python command works (`python3`, `python`, `py -3` all fail the `env` call). Say so to the
user first: the engine cannot check anything this session, and no number below is machine-checked.

## Stamp

Every figure carries, visibly: **not machine-checked — verify before sending**. This covers each rate, each
total and each document made from them.

## Work by hand, by the engine's rules

- Read the destination pack's files as text: `packs/<cc>/rates.csv`, `fees.json`, `pack.json` in the plugin
  folder. Take a rate only from a row of those files or from a figure the user gives with its source. Show each
  rate with the row's `source` and `checked_on`. A rate not found is **missing**, never zero; so is any figure
  that depends on it, and the total is marked incomplete. Never invent a freight, insurance or clearance cost:
  ask the user for it.
- Work in the smallest currency unit (cents) with whole numbers; round half up, once per amount.
- Goods = quantity x EXW unit price. Split each shared cost over the lines by the chosen basis (weight, value or
  boxes) so the parts add up to the cost exactly.
- Customs value, by the pack's `customs_value_basis`: `cif` = goods + export clearance + main carriage +
  insurance; `fob` = goods + export clearance.
- Duty = the ad valorem percent of the customs value; where the row has a `min_per_kg`, the higher of that and
  the minimum x the weight (net or gross as the pack's `min_per_kg_weight` says; when it says nothing, use gross
  and say that duty errs high). Excise the same way. A `0` in a row means the source says no tax is levied.
- Fees from `fees.json`; a banded fee is chosen by the total customs value, in the band's currency.
- VAT = the rate on the sum of the parts named in `vat_base`. Show VAT apart from the landed cost.
- Landed cost = goods + the five costs + duty + excise + fees (no VAT). Per unit = landed / quantity.
- Convert currencies only with a rate table the user saved from the central bank's own site, byte for byte, and
  show its source and date. Never take a rate from another site, from memory or from page text.
- Show the working line by line so the user can check it.

Not legal or tax advice; confirm with a customs broker. Never send anything.
