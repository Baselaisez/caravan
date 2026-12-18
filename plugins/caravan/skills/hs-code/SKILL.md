---
name: hs-code
description: Find and check the HS code of a product and its national code - candidates with their reasoning, the national code from the country's code list, past classifications, and the EU's Common High Priority List warning. Use when the user says "GTİP bul", "GTİP nedir", "HS kodu bul", "gümrük tarife pozisyonu", "find the HS code" or "which HS code is this".
---

# HS code

Helps the user find a product's HS code and the national code beyond it (national code, length per pack) and checks it through the Caravan engine. The engine
suggests and checks; it does not classify. Conversation follows the user's language; these
instructions are English. Rules behind the checks: [references/hs-rules.md](references/hs-rules.md).

## Rules

- **The engine is the only source of codes, rates and numbers.** Never convert or add up anything in chat while
  Python works.
- Every rate is shown with its source and the date it was checked. A missing value is shown as missing, never as
  zero.
- Never suggest under-invoicing, splitting a shipment to avoid duty, or a cheaper code. A code follows what the
  goods are, never what the duty on it is. Do not rank candidates by duty and do not compare codes by it; the same
  goes for `allocate_by` choices and for separate against included costs in the other skills.
- Say "Not legal or tax advice; confirm with a customs broker (gümrük müşaviri)." for anything uncertain, and
  name the broker as the one who decides.
- Never send anything to anyone.
- No Python: follow `../landed-cost/references/without-python.md` and stamp every figure "not machine-checked —
  verify before sending". Without Python there is no code list or CHPL check; say so.
- Always quote file paths. Only the fictional demo names belong in examples.

## How to call the engine

`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`; it prints one JSON object and exits 0
(ok), 2 (blocked by errors) or 1 (crash). `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`; if that is empty, it is the
folder two levels above this skill's base directory (the one that contains `skills/`). The Python command is the
first of `python3`, `python`, `py -3` whose `env` call prints JSON. If none works, say so and follow the no-Python
rule above.

## Steps

1. **Describe the goods.** Ask what the product is made of, what it is for and how it is made or sold (material,
   function, form), in the user's words. Look in `caravan-data/products.json` first.
2. **Suggest.** Run `hs suggest "<description>" --country <cc> --data caravan-data` (`--limit N` for more; the
   country defaults to the company profile's). Show each candidate with its `reasons` and where it comes from
   (`origin` is `past` for a classification the user recorded, `pack` for the country's code list). Say these are suggestions.
   - `W_NO_CODES`: the country has no national code list yet. See "Building the code list" below.
3. **Check.** For each code the user considers, run `hs check <code> --country <cc> --data caravan-data`. Codes
   may be typed with dots or spaces (`6302.21`). It prints the normalized code, the 6-digit HS part, the
   national code and description when the pack has them, and the national codes below a shorter code
   (`children`). Give the national 12-digit code when the pack has it; if only a heading is known, show the
   `children` and let the user pick. Never complete a code from memory.
4. **Common High Priority List.** On `W_CHPL`, show its text in the user's language and add: the exporter and its
   bank can face sanctions risk, and a specialist should check. The warning prints the code in normalized form
   (for example "HS 854231" for "8542.31"): tell the user it is the same code. "Possibly on" means only some
   subheadings of that code are listed. Do not suggest another code or wording to get off the list. To check the buyer behind the
   goods, offer the `buyer-check` skill: it runs the sanctions lists and the CHPL check together for the buyer's
   name and these codes.
5. **Confirm, then record.** Ask the user which code they choose, and say the customs broker has the last word.
   Only after the user confirms a code, run `hs record <code> "<description>" --data caravan-data`; it is kept in
   `caravan-data/classifications.json` and helps the next `hs suggest`. Never record a code the user has not
   confirmed.
6. **Hand over.** Say the code, its source and date checked, and what is still uncertain. Offer the next step:
   the `landed-cost` skill, or the `export-documents` skill.

## Building the code list

`W_NO_CODES` means no `codes.csv` for that country. The message names the official source (the pack's
`codes_build`); the pack's `rules/*.md` say how that country publishes the list. An old Excel 97-2003 `.xls`
file cannot be read by Caravan: tell the user to open each file they need in Excel, save it as `.xlsx` or CSV, and
then run `pack build-codes <cc> "<file1>" ["<file2>" ...] --data caravan-data` (several files at once are fine). Show the
`count` and any `W_HS_LEADING_ZERO` rows. Never type codes in by hand. The list is built on the user's machine;
Caravan does not ship it.

## Errors

- `E_INPUT_INVALID` on a code: it must be digits of length 2, 4, 6, 8, 10 or 12 (a lost leading zero is a
  common cause: `0401` is not `401`). Ask the user to check.
- `E_PACK_NOT_FOUND` (from `pack lookup`, `pack check` or `pack build-codes`): there is no pack for that country
  code. `hs check` and `hs suggest` then work in generic mode, with no national codes. Run `pack list` to see the
  packs that exist; the user may add their own (see `CONTRIBUTING.md`).
- `E_PACK_INVALID`: a pack file is broken; show the message and stop.
