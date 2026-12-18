---
name: landed-cost
description: Work out the landed cost of a shipment from EXW to the buyer's door - freight, insurance, customs duty, excise, fees and import VAT, each with its source and date, per unit and per shipment, through the Caravan engine. Use when the user says "maliyet hesapla", "kapıya maliyet", "gümrük vergisi ne kadar", "landed cost" or "what does it cost to land this in Tashkent".
---

# Landed cost

Works out what a shipment costs from the seller's gate (EXW) to the buyer's door, with the destination's duty,
VAT and customs fees from a country pack. Conversation follows the user's language; these
instructions are English. The input file: [references/landed-cost-input.md](references/landed-cost-input.md). No
Python: [references/without-python.md](references/without-python.md).

## Rules

- **The engine is the only source of numbers.** Never convert, add up or round anything in chat while Python
  works.
- Every rate is shown with its source and the date it was checked (the result's `sources`).
- **Missing is shown as missing, never as zero.** A result whose `complete` is `false` is shown with its
  `missing` list and marked incomplete; never give one total as if it were final.
- Ask the user for the forwarder's freight quote, the insurer's premium and the clearance costs; never invent
  them. Unknown means `null`, not `"0"`; `"0"` only when the user says there is none.
- Never suggest under-invoicing, splitting a shipment to avoid duty, or a cheaper code. Never compare
  `allocate_by` choices, or separate against included costs, by the duty they give. Choose `allocate_by` by how
  the forwarder charges, never by the tax it leads to.
- "Not legal or tax advice; confirm with a customs broker." Say it with the result. Anything not from an official
  source is `[TO CONFIRM]` (`[TEYİT]` in Turkish).
- Never send anything to anyone.
- No Python: follow [references/without-python.md](references/without-python.md), and stamp every figure "not
  machine-checked — verify before sending".
- Always quote file paths. Only the fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, follow `without-python.md`.

## Steps

1. **Collect.** Ask for: destination country, shipment date, transport mode (`sea`, `road`, `rail`, `air`,
   `multimodal`), currency, and per line the HS code, quantity, EXW unit price, net and gross kg and boxes. Then
   the five costs, from the people who know them: the forwarder's freight quote (`main_carriage`), the insurer's
   premium (`insurance`), export clearance, import clearance and unloading at destination. Take products from
   `caravan-data/products.json`. Do not guess a price, weight or cost. `W_CHPL` comes from `hs check` and from
   `cost quote`, not from `cost landed`: check the codes with `hs check` before pricing, and on `W_CHPL` say that
   the exporter and its bank can face sanctions risk and a specialist should check.
2. **Volume and chargeable weight.** If the user needs them for the freight quote: use freightutils when it is
   installed; otherwise `cost cbm --dims 60x40x30 --boxes 20 --data caravan-data` (outer box size in cm) and
   `cost chargeable --gross 480 --volume 2.4 --mode road --data caravan-data`. The factor behind the second is a
   common convention; the forwarder's own factor wins. Say so.
3. **Rates first.** Fetch the destination pack's exchange-rate table before the first run (see "Exchange
   rates"), and set `rates_file` to it: minimum duties and fees are often in the destination's currency.
4. **Destination code.** If the destination rates at national codes (the engine says so in `missing`:
   "put the national code in the line's dest_code"), ask the user or the customs broker for it and set
   `dest_code`. Never guess it from the origin's 12-digit code.
   **No pack for the destination?** After `pack lookup` says there is none (`E_PACK_NOT_FOUND`), offer
   `tariff wits <country> <hs6> --partner <origin> --data caravan-data`. Say first that it sends the two country
   codes and the HS-6 code to the World Bank's WITS service, and nothing about the company. Put the `extra_rates`
   rows it prints into the input's `extra_rates`. Say plainly that they are HS-6 averages over the national lines
   (`W_TARIFF_AVERAGE`), not the rate of one line, mark them `[TO CONFIRM]`, and keep the customs broker as the one
   who confirms the line's rate. `E_WITS_NO_DATA`: WITS has nothing for that pair; ask the broker for the rate.
5. **Write the input** to `caravan-data/drafts/<doc_id>-landed.json`, as in the reference. Decimals are strings.
6. **Run** `cost landed "caravan-data/drafts/<doc_id>-landed.json" --data caravan-data`. If it is blocked
   (`errors`, exit 2), explain each error in the user's language, fix the input with the user and run again.
7. **Present.** Per unit (`per_unit`) and per shipment (`totals`), with the VAT (`vat`) shown apart from the
   landed cost. Show the sources and dates, then the `missing` list and every warning in the user's language
   (see the reference for the common ones). If `show_in` is set, show it with its `rate_text`, source and date.
8. **Preferential rate.** If a line's `alternatives` hold a preferential regime, show it beside the standard
   rate with its `proof_of_origin`. Switch to it (set `regime`) only when the user confirms they can prove origin
   with that document; run again. Never switch on your own.
9. **Hand over** the figures and say that the user decides; Caravan sends nothing. A priced quotation is the
   `quotation` skill's job.

## Exchange rates

The engine downloads each rate table itself, over https with certificate checks.

1. Run `fx fetch <source> --data caravan-data`, with the source in the destination pack's `fx_source`, or `ecb` when there is no
   pack. A pack whose `fx_source` is `file` has no download: the user gives a CSV of rates and `fx import-csv
   <file> --base <CCY>` reads it (columns `date,currency,rate,units,source`). Where the source takes a rate type,
   `--rate-type` picks it (a source that offers buying and selling rates defaults to buying). It saves the table to `caravan-data/rates/` and prints `table_file`,
   `rate_date`, `rate_type` and `credit`. Set `rates_file` to the table's path relative to `caravan-data`
   (for example `rates/cbu_2026-12-07_official.json`).
2. On `E_FETCH_FAILED` or `E_RATE_FILE_INVALID`, the result holds `manual`: `url`, `save_to` and `then`. The file
   must be saved **byte for byte**, then imported:
   - in Claude Code: a shell download of `manual.url` to `manual.save_to`, with certificate checks on
     (`curl --fail -o "<save_to>" "<url>"`, or PowerShell `Invoke-WebRequest -Uri "<url>" -OutFile "<save_to>"`);
   - otherwise: ask the user to open `manual.url` in a browser and save the page as `manual.save_to`.

   Then run `fx import <source> "<save_to>" --data caravan-data`.
3. **Never** write rate numbers into a file by hand, and never save page text from a web-fetch tool: it is not
   the raw file, and a mistyped rate would still print with a real source and date. Never use another rate site.
   Never turn off certificate checks (no `-k`, `--insecure` or `-SkipCertificateCheck`).
4. For a past date, save that source's own dated file the same way (from the central bank's own site) and run
   `fx import`. Check that the printed `rate_date` is the day wanted. `W_RATE_DATE` means the table is more than
   10 days from the document date, or after it.

`fx convert <amount> <from> <to> --rates "<table_file>" --data caravan-data` converts one amount with a saved table.

## Errors

- `E_PACK_NOT_FOUND` (from `pack lookup`, `pack check` and `pack build-codes`): there is no pack for that country
  code. Landed cost then runs in **generic mode**; see below. Run `pack list` for the packs that exist.
- Generic mode (no destination pack): the destination's customs fees are unknown, so a landed result is never
  complete. Say so plainly and ask the user for the clearance costs, duty and VAT from the broker. A rate the
  broker gives, with its source and date, goes in `extra_rates` (shown as "given"), never as a guess.
- `E_ALLOC_BASIS`: a line lacks the weight, value or boxes used to split the shared costs. Ask for it.
- `E_RATE_FILE_INVALID`, `E_RATE_MISSING`: the rate table is not usable, or has no rate for that pair. Fetch or
  import the right table (above).
- `E_INPUT_INVALID`: the message names the field and the line.
- `E_PACK_INVALID`: a pack file is broken; show the message and stop.
