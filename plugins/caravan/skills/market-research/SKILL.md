---
name: market-research
description: Screen an export market for one product - import size, growth, who supplies it, how concentrated it is and where the exporter's country stands, scored with every factor's points, from UN Comtrade through the Caravan engine, and written up as a checked report. Use when the user says "pazar araştırması yap", "pazarı değerlendir", "hangi ülkeye satabilirim", "market research", "screen this market" or "is there demand for this in Uzbekistan".
---

# Market research

Screens one destination market for one product code and writes a checked report: market size, growth, partner
shares, concentration, the exporter's position and a mirror check, scored by rules printed in the report.
Conversation follows the user's language; these instructions are English. How the score is
built: [references/screen-method.md](references/screen-method.md). No Python:
[references/without-python.md](references/without-python.md).

## Rules

- **The engine is the only source of numbers.** Never add up, average, convert or round anything in chat while
  Python works.
- **Missing is shown as missing, never as zero.** A year or figure that is not there is a data gap; say so, and
  never fill it in, never read a gap as "no trade".
- The source and the date are on every figure: "UN Comtrade, retrieved <date>" (the report carries it).
- **Show the score with each factor's points and weight, never a bare verdict.** A factor that scored the
  neutral 50 because its figure is missing is named as such.
- The trend figures are not a forecast of the user's sales. Say it with the result.
- Never send anything to anyone. Never write a Comtrade key into any file, command line or reply; it is only
  ever sent as a request header. Never ask the user to paste a key into the chat.
- Only the fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, follow `without-python.md`.

## Steps

1. **Ask** for the destination country (two-letter code, such as `UZ`), the product's HS code at 2, 4 or 6 digits
   (use the `hs-code` skill if the user has none) and the origin country (usually `TR`). Optionally the user's
   own price per kg in USD (`--price-usd-per-kg`): it is compared with the market unit price and is never scored.
2. **Say what leaves the computer, then ask for the OK.** `market fetch` sends only the importing country, the HS
   code, the years and the origin country (from `--origin`: its exports to the destination are fetched for the
   mirror check) to `comtradeapi.un.org` over https; nothing about the company or its prices. A free Comtrade
   key is optional (without one: at most 500 records per call; the engine already makes one call per
   year). If the user has one, it is read from the environment variable `COMTRADE_API_KEY` (preferred) or from
   `--key-file "<file>"`, sent only as a header. Run the fetch only after the user agrees.
3. **Fetch.** `market fetch <reporter> <hs> --origin <cc> --data caravan-data` (`--years 2020-2025` for another
   range; the default is the last six complete years). It saves one file per year under `caravan-data/` and
   prints `files`, `capped` and warnings. `--origin` also fetches the origin's exports, for the mirror check.
   - `W_COMTRADE_CAP`: the answer hit the call limit and may be cut; partners may be missing. Say so.
   - `E_FETCH_FAILED` or `E_COMTRADE_INVALID`: the result holds `manual` (the `url` and where to save). Ask the
     user to open the address in a browser and save the response, then run
     `market import "<file>" --reporter <cc> --hs <hs> --flow M --year <year> --data caravan-data` (`--flow X`
     for the origin's exports). Never type figures in by hand and never save text from a web-fetch tool: only
     the file as the browser saved it.
   - A key that was refused comes back as `E_FETCH_FAILED` too; fix the key, or continue without one.
   - `E_COUNTRY`: not a country code; ask again. `E_INPUT_INVALID`: the HS code or the year range is not usable.
4. **Screen.** `market screen <reporter> <hs> --origin <cc> [--price-usd-per-kg N] --data caravan-data`. It reads
   only the saved files and writes `caravan-data/reports/market-<reporter>-<hs>-<date>.json`. `E_NO_FETCHES`:
   nothing usable saved for those years; its message names any saved file that could not be read. Go back to
   step 3. `market import` refuses a year before 1988 or after this year (`E_INPUT_INVALID`) and a file with
   no usable rows (`E_COMTRADE_INVALID`).
5. **Report.** `report market "<screen file>" --lang tr|en --data caravan-data` writes the checked report
   (Markdown and HTML beside the JSON) to `caravan-data/reports/`. `report render "<report file>"` re-renders one.
   With `--lang tr` the screen's gaps and warnings are said in Turkish in the report too; the screen file itself
   keeps them in English. The three report files are written as one set: if one cannot be written, none changes
   (`E_WRITE_FAILED`).
6. **Present** the report in the user's language: the verdict with the score and each factor's points and
   weight, the size and growth by year, the largest partners and the origin's share, the concentration band, the
   mirror check, then the `gaps` and warnings. End with "Trend figures, not a forecast of your sales." A weak or
   conditional result is a reason to look closer, not an instruction.
7. **Destination tariff (optional).** If the user wants the duty: `tariff wits <reporter> <hs6> --partner <cc>
   --data caravan-data`. It sends the two country codes and the HS-6 code to the World Bank's WITS service. The
   rows it returns are HS-6 averages over the national lines, not the rate of one line (`W_TARIFF_AVERAGE`); say
   so, and add `[TO CONFIRM]` until a customs broker confirms the line. `E_WITS_NO_DATA`: WITS has nothing for
   that pair. `E_COUNTRY`: unknown country.
8. **Hand over** the files and say that the decision is the user's. The next steps are `buyer-check` for a named
   buyer and `feasibility` for the whole deal. Caravan sends nothing.
