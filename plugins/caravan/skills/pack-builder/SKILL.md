---
name: pack-builder
description: Builds a country pack for the user's own country, as an origin pack (the seller's national rules) or a destination pack (duty, VAT, fees), one topic at a time, with a source on every fact. Use when the user says "add a pack for Kenya", "add my country", "my country has no pack", "yeni ülke paketi", "ülkem için paket ekle" or "ülke paketi oluştur".
---

# Pack builder

Builds a country pack in the user's own data folder, `caravan-data/packs/<cc>/`, with the user. A pack holds a
country's national rules (tariff rows, fees, texts), each with its source and the date it was checked; the engine
reads it and never guesses. Conversation follows the user's language; these instructions are English. The format:
`packs/FORMAT.md` in the plugin folder. The interview, topic by topic: [references/interview.md](references/interview.md).

## Why a pack

A seller whose country has no origin pack runs in **generic origin mode**. Caravan then records nothing about that
country's invoice notes, export rules, proceeds deadline, VAT refund, incentives, export control or national
lists, and it does not warn about their absence: silence does not mean "no rule". Say this plainly at the start.
A destination with no pack gets generic landed-cost assumptions with warnings. A pack closes the gap.

## Rules

- **Writes go only to `caravan-data/packs/<cc>/`.** Never write to the plugin folder. A shipped pack for the same
  country wins over the user's, so `pack new` refuses a code that already has one (`E_PACK_EXISTS`); show the
  message and stop.
- **Caravan's own words, with the source link.** Never copy tariff descriptions, legal text, a sanctions list, an
  Incoterms text or an HS text into a pack. A short summary in your own words plus the official link.
- **The user confirms every value.** Propose each one with its source link; write it only after the user says yes.
  Do not fill a value from memory: look it up on the official source with the user, or leave it.
- **A value with no source stays `to_confirm`.** Keep `"status": "to_confirm"` on the entry and leave `source` and
  `checked_on` out. Never invent a source or a date. An entry with a value and no status needs both.
- **No JSON numbers.** Decimals, days and amounts are strings (`"0.2"`, `"180"`); `cisg.value` is the one boolean.
  Codes are strings, with leading zeros.
- **`pack check` is the gate.** After every file you change, run it; a pack that does not pass is not done.
- Not legal or tax advice; say it at the end, and that a customs broker or accountant should confirm.
- Never send anything to anyone. Never ask for passwords or bank details.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`, as in the `setup` skill (find Python
there first). It prints one JSON object and exits 0, 2 (blocked) or 1 (crash).

## Steps

1. **Ask which country and which role.** The two-letter code (`ke`), the display name and the roles: `origin` (the
   user exports from there), `destination` (goods are imported there), or both. Ask the country's currency (one
   ISO code, or leave it unsettled) and its document languages.
2. **Make the skeleton.** `pack new <cc> --roles origin[,destination] [--name "<name>"] [--currency <CCY>]
   [--lang en[,tr]] --data caravan-data`. With no `--currency` the currency stays unsettled and `to_confirm`. The
   skeleton passes `pack check` as it stands, with every fact marked `to_confirm`.
3. **Show where things stand.** `pack status <cc> --data caravan-data` lists what is still `to_confirm` and what is
   stale. Say how many entries there are and that the work is to turn each one into a sourced fact, one by one.
4. **Interview by role, one topic at a time** ([references/interview.md](references/interview.md)). For each topic:
   say what it is for in a sentence, propose the value in Caravan's own words with the source link, wait for the
   user's yes or change, then write that one entry (the value, `source`, `checked_on`; drop `to_confirm`). If the
   user cannot give a source, leave the entry `to_confirm`. Ask whether to continue before the next topic.
5. **Check after each topic.** `pack check <cc> --data caravan-data`. `E_PACK_INVALID` names the file and the key:
   fix that and run it again. An unknown key is refused even inside a `to_confirm` entry.
6. **Rates and codes.**
   - Exchange rates: if the pack's `fx_source` is `file`, the user gives a CSV of their central bank's rates and
     `fx import-csv <file> --base <CCY> --data caravan-data` reads it. Never type a rate by hand.
   - The national code list: `pack build-codes <cc> <file> --data caravan-data` from the official file the user
     saves (`.xlsx` or CSV); never type codes in.
7. **Finish.** Run `pack check <cc>` and then `pack status <cc>` and **show the result**: what is confirmed, what
   is still `to_confirm`, and what is stale. Say that `to_confirm` facts are used but marked `[TO CONFIRM]` and
   raise `W_PACK_TO_CONFIRM`, and that a missing fact is absent, never a default. Tell the user to re-run
   `pack status` after each later check until the first list is empty, and to run it again when a source changes
   (an entry checked more than 12 months ago is stale).
8. **Hand over.** The pack is theirs, in `caravan-data/packs/<cc>/`. It is not published or sent anywhere. If they
   want to share it, that is their decision, and the files carry only public rules.

## Errors

- `E_PACK_EXISTS`: the code already has a pack (shipped or yours); use the existing one or pick another code.
- `E_PACK_INVALID`: the message names the file, the row and the key. Common causes: a JSON number where a string
  is needed, a value with no `source` and no `status`, a future `checked_on`, an unknown key, a file in the folder
  that `files` in `pack.json` does not list.
- `E_INPUT_INVALID`: for example roles other than `origin` and `destination`, or a code that is not two letters.
