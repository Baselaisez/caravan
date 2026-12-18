---
name: setup
description: Set up Caravan for a company - finds Python, writes the company profile (letterhead, tax number, bank details, brand colour) and reads the product list from the user's own Excel or CSV. Use when the user says "Caravan'ı kur", "Caravan'ı şirketim için kur", "şirket bilgilerimi gir", "ürün listemi yükle", "set up Caravan" or "load my product list".
---

# Setup

Sets up the working folder `caravan-data/` for one company: a company profile (`company.json`) and a product list
(`products.json`). Conversation follows the user's language; these instructions are English.

## Rules

- Never ask for a password, a bank login, an online-banking code or a card number. An IBAN or an account number
  is not a secret, but the user types it; never read it from a bank screen.
- Never invent company data. A field the user does not give stays empty (`null`).
- Never send anything to anyone.
- Say once in the conversation: Caravan's invoice documents do not replace the legal invoice your country requires (the origin pack names it).
- Always quote file paths; folders can contain spaces and letters outside English.

## How to call the engine

Every engine call is: `<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`. It prints one
JSON object and exits 0 (ok), 2 (blocked by errors) or 1 (crash, `{"crash": ...}`).

- `<plugin>` is `${CLAUDE_PLUGIN_ROOT}`. If that is empty, it is the plugin folder two levels above this skill's
  own base directory (the folder that contains `skills/`).
- `caravan-data` is a folder in the user's working folder.

## Steps

1. **Find Python.** Try `python3`, then `python`, then `py -3`, each as `<python> "<plugin>/scripts/caravan_cli.py"
   env --data caravan-data`. The first one that prints JSON is used for the rest of the session. If none works,
   tell the user Python is missing, point to `../export-documents/references/without-python.md` for the
   fallback and for how to install Python, and stop the engine steps. Ask whether to continue without Python.
2. **Company profile.** If `caravan-data/company.json` exists, show it and ask what to change. Otherwise collect
   the fields in [references/profile-fields.md](references/profile-fields.md), a few at a time, from the user's
   words or from a file they point to. Write `caravan-data/company.json` (create the folder if needed), then run
   `profile-check`. Show each issue in the user's language. Errors must be fixed; for each warning get a
   decision from the user. Also ask which **number series** to use. There are four, and all four must differ,
   with no prefix starting with another and a hyphen (`E_PROFILE_PREFIX`): `proforma_prefix` (default `PI`),
   `quotation_prefix` (default `QT`, giving `QT-2026-0001`), `rfq_prefix` (default `RFQ`, for price requests to
   suppliers) and `freight_prefix` (default `FRQ`, for freight requests to forwarders). The defaults are fine
   unless the user already uses one of them for something else.
3. **Product list.** Ask for the user's Excel or CSV file (the engine reads it; it does not change it). Run
   `import-products "<file>" --data caravan-data` (add `--sheet "<name>"` for a named sheet). Show the
   `mapping_used` (which source column became which field), the `header_row` and every issue. If a column is
   ambiguous (for example a number column whose decimal comma or point cannot be told, or two columns that
   could be the price), ask the user; never guess. `products.json` is written only when there are no errors,
   so fix the cause and run the import again.
4. **Origin pack.** Run `pack list --data caravan-data` and look for the profile's country with the role `origin`. If
   there is one, say its name: its invoice notes, rules, deadline and national lists are used. If there is none,
   say plainly: Caravan then runs in generic origin mode. For a seller with no pack Caravan records nothing about the
   country's invoice notes, export rules, proceeds deadline or national lists, and it does not warn about their
   absence. The `pack-builder` skill builds a pack for the user's own country ("add a pack for <country>"); offer
   it, but do not start it unasked.
5. **Optional keys (only if the user wants them).** Two optional keys make the research skills better; both work
   without them.
   - **UN Comtrade key** (free; for `market-research`): the environment variable `COMTRADE_API_KEY` is the
     preferred way. A key file, with `--key-file`, is the alternative.
   - **EU sanctions token** (the user's own free FSF token; for `buyer-check`): the environment variable
     `CARAVAN_EU_TOKEN`, or a file with `--eu-token-file`. Without it the EU list is "not checked (no token)".
   Caravan never writes a key or token anywhere, and the user never types one into the chat: ask the user to set
   the variable themselves (or to save the file themselves). A key file belongs outside `caravan-data/`, because
   that folder may be shared with others. Never read a key back to the user or print it.
6. **Finish.** Say what exists now (`company.json`, `products.json`), and that the next step is a proforma
   (the `export-documents` skill). Do not make documents here.
