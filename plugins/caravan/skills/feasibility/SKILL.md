---
name: feasibility
description: Write the feasibility study for an export deal - landed cost scenarios, the price worked back from the buyer's own prices, five gates (market, cost complete, margin, buyer, re-export) and a go / conditional / no-go verdict with a pilot lot, through the Caravan engine, as a checked report. Use when the user says "fizibilite yaz", "fizibilite çalışması", "bu iş yapılır mı", "feasibility study" or "is this deal worth it".
---

# Feasibility

Brings the market screen, the landed cost, the quotation terms and the buyer report together into one checked
study with a verdict that comes first. Conversation follows the user's language; these
instructions are English. What goes in: [references/inputs.md](references/inputs.md). No Python:
[references/without-python.md](references/without-python.md).

## Rules

- **The engine is the only source of numbers.** Never add up, convert, round or work out a margin in chat while
  Python works.
- **Missing is shown as missing, never as zero.** A gate with no input is `unknown`, never a pass; an incomplete
  cost is not a failure of the deal, it is a gap to close.
- The source and the date are on every figure and every input (the report carries them). Anything not from an
  official source is `[TO CONFIRM]` (`[TEYİT]` in Turkish).
- **The verdict comes first**, then the gates with their reasons, then the scenarios. Never show a bare "go": it
  is `go` only when all five gates pass.
- Never suggest under-invoicing, splitting a shipment to avoid duty, a cheaper code, or any change of the buyer's
  name or route to get around a list or a gate.
- "Not legal or tax advice." The report ends with it. Say it with the result.
- Never send anything to anyone. The decision to go ahead is the user's.
- Only the fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, follow `without-python.md`.

## Steps

1. **Gather what exists, and say what is missing.** Look in `caravan-data/reports/` and `caravan-data/drafts/` for:
   - the **market screen** (`market-<reporter>-<hs>-<date>.json`, from `market-research`): for the destination,
     with an HS code of two digits or more that is the start of every line's HS code, not older than 400 days,
     and with data that ends at most three years before this year;
   - the **landed cost input** (the `landed-cost` skill's file, with its costs and rates);
   - the **quotation terms**: the Incoterms rule the price is quoted under (such as `CIP` or `CPT` for an inland
     place; not a sea-only rule for Tashkent) and the target margin in percent;
   - the **buyer report** (`buyer-<buyer>-<date>.json`, from `buyer-check`) for this deal's buyer, in the
     destination country: its date, its list screen and its national-list check all within the last 7 days;
   - optionally the **buyer's own unit prices** and a **pilot lot** input
     ([references/inputs.md](references/inputs.md)).
   **Without the buyer's own prices the margin gate is `unknown`, so the verdict can never be `go`.** Say so.
   Ask the user for anything missing, or offer to run the matching skill first. If they choose to go on without
   one, that gate will be `unknown`; say so now.
2. **Buyer prices.** If the buyer has named unit prices, write `caravan-data/drafts/<id>-buyer-prices.json`: each
   line number (as text) to the unit price in minor units (cents), with every line of the landed input present,
   as in the reference. Never guess a price.
3. **Build.** `--market` takes the screen file `market-<reporter>-<hs>-<date>.json` that `market screen` wrote,
   not a report file made by `report market`. `feasibility build --landed "<landed file>" --rule <RULE> --margin
   <percent> [--market "<screen>"]
   [--buyer "<buyer report>"] [--buyer-prices "<file>"] [--pilot "<pilot input>"] --lang tr|en --data
   caravan-data`. It writes the checked report (JSON, Markdown, HTML) to `caravan-data/reports/` and prints `files`,
   `verdict` and each gate's status (with `--lang tr` the report, including each gate's `reason`, is in
   Turkish). If it is blocked, explain each error in the user's language and fix the
   input with the user:
   - `E_INPUT_INVALID`: a file cannot be read or a field is wrong; the message names it.
   - `E_UNKNOWN_INCOTERM`, `E_MARGIN`: the rule or the margin is not usable.
   - `E_BUYER_PRICES_INVALID`: a price must be a positive whole number in minor units, one per line.
   - `E_MARKET_INVALID`, `E_BUYER_REPORT_INVALID`: the file is not the one the engine wrote; run that step again.
4. **Present the verdict first** (`go`, `conditional` or `no-go`), in the user's language, then the five gates
   with their reasons:
   - `market`: `fail` below a score of 50. `unknown` when there is no screen, it is for another product or
     market, its HS code does not cover every line (the reason names the lines), it is older than 400 days, its
     data ends more than three years before this year, or any scoring factor is missing, even at a score of 50
     or more. It passes only with a score of 50 or more and every factor present.
   - `cost_complete`: whether every cost and rate is known, and no landed-cost warning says the cost may be
     understated (`W_ORIGIN_TREATMENT`, `W_CUSTOMS_BASIS_ASSUMED`, `W_RATE_STALE` keep it `unknown`). Every
     landed-cost warning is listed in the result (`landed_warnings`) and in the report's limits.
   - `margin`: comes only from the buyer's prices (`--buyer-prices`) against the target margin; `unknown`
     without them, or while the cost is incomplete.
   - `buyer`: passes only when the buyer report's verdict is `proceed` and every list was checked. `proceed with
     checks` gives `unknown`; `stop` gives `fail` even when the report is older than 7 days (age only turns a pass into `unknown`); a missing report is `unknown`.
     The age is taken from the oldest of the report date, the list screen (its local calendar day) and the
     hand check (the national lists); a report that does not record when the buyer was screened is
     `unknown`. A report whose buyer country differs from the landed input's destination, or does not record
     one, is `unknown`. The report names the buyer and the country it used.
   - `re_export`: `unknown` when a line's HS code is on the EU Common High Priority List or cannot be read; say
     that the exporter and its bank can face sanctions risk and a specialist should check.
   Then the scenarios and, if given, the price worked back from the buyer's prices and the pilot lot. Say what
   would change each `unknown` or `fail` into a pass: more information, never a change in the code, the name or
   the paperwork.
5. **Hand over** the files and say: "Not legal or tax advice." The user decides; Caravan sends nothing. If the
   deal goes ahead, the next steps are `quotation` and `export-documents`.
