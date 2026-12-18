# Contributing to Caravan

Caravan is a public Claude plugin for exporters. Thank you for helping. The engine is Python (standard library
only), and national rules live in country packs. This page covers packs, corrections, tests, clean data and the
list check at each release. A security problem goes to the private report in `SECURITY.md`, not to an issue.

## Ground rules

- No company data: no real customer, supplier or person names, prices, balances or contacts. Examples use the
  fictional demo company and made-up figures.
- No licensed texts: no UN Comtrade rows, sanctions-list copies, ICC Incoterms text or WCO HS texts. Write rules in
  your own words and link the source.
- Nothing that helps lower a declared value, split a shipment to avoid duty, or pick a code by its duty.
- Every legal or tax reading says "not legal or tax advice". What is not from an official source is marked
  `[TO CONFIRM]`.

## Adding a country pack

A pack holds one country's tariff rows, customs fees and short rule texts, each with its source and the date it was
checked. Read `plugins/caravan/packs/FORMAT.md` first: it is the full format. In short:

```
plugins/caravan/packs/<cc>/        <cc> = ISO 3166-1 alpha-2, lower case
  pack.json      required: country, name, roles, version, currency, fx_source, languages,
                 destination (destination packs), files; optional: agreements, origin_documents
  rates.csv      destination packs: duty, excise and VAT rows
  fees.json      destination packs: customs fees
  texts.json     optional: country texts (origin packs)
  codes.csv      optional: national code list (only when its licence lets us ship it)
  rules/*.md     short rule summaries in your own words, sources inline
```

- **Every row needs `source` and `checked_on`.** Every rate, fee, text and listed file carries the official source
  (a link) and the ISO date you checked it. A rate you cannot source does not go in; leave it empty (a missing rate
  is empty, never `0`; `0` means a source says the tax is not levied).
- Decimals are strings in JSON (`"20.00"`); codes are strings with their leading zeros; text is UTF-8 with LF line
  endings.
- A preferential rate is a separate row with its `proof_of_origin`; it never replaces the standard row.
- **Certificates of origin (`origin_documents`, origin packs).** List the certificate an exporter of your country
  can ask for, who issues it and how to apply, each as a text map with its source and the date you checked it. A
  preferential proof (such as an EUR.1 or A.TR) goes under `preferential_proofs`, tied to an `agreements` entry
  of the same pack. Caravan prints a preferential proof on the origin data sheet only when the origin pack and the
  destination pack both name that agreement. Anything you could not confirm from an official text is written
  `[TO CONFIRM]` in the text. The format is in `plugins/caravan/packs/FORMAT.md`.
- Mark what you are not sure of `[TO CONFIRM]` in the row's note or the rule text.
- List every file except `pack.json` under `files` in `pack.json`.
- Start from a skeleton: `python plugins/caravan/scripts/caravan_cli.py pack new <cc> --roles origin,destination`
  (pack format v2) makes the folder in your `caravan-data/packs/`; copy it into `plugins/caravan/packs/` when it is
  ready. A fact you cannot source yet may carry `"status": "to_confirm"` (see "Status" in `FORMAT.md`);
  `pack status <cc>` lists every entry still to confirm. The `pack-builder` skill does the same interview for a user.
- Run `python plugins/caravan/scripts/caravan_cli.py pack check <cc>` until it prints no issues. Then run the tests:
  `python -m unittest discover -s tests -t . -v`. `test_packs_valid` picks up a new pack folder by itself, so a
  broken pack fails the suite without any test being added.
- Users can also keep their own packs in `caravan-data/packs/<cc>/`; the shipped pack wins when both exist.

## Corrections

A wrong rate, fee or text is welcome as a pull request or an issue (use the "Rate correction" template). Every
correction needs a **source**: a link to the official text and the date you checked it. A correction without a
source cannot be merged, because the engine shows that source to users next to every figure. A correction to a
rate changes the row's `source` and `checked_on` too, and runs the tests (`test_packs_valid` checks every row).

A bug in the engine or a skill is an issue with the "Bug report" template: what you asked or ran, what you
expected, what happened, and your Claude, Caravan, operating system and Python versions. Use made-up data only.

## Tests

- The engine is tested with `unittest` from the standard library: `python -m unittest discover -s tests -t . -v`
  from the repo root (one file: `python -m unittest tests.test_money -v`). The tests run offline; none needs a
  key, a token or the network.
- Write the test first and watch it fail, then change the code. A bug fix comes with a test that fails before the
  fix and passes after it.
- Test data is synthetic: the fictional demo company in `plugins/caravan/examples/demo-company/` or made-up
  values. No UN Comtrade rows, sanctions-list extracts or other licensed data in fixtures; write a small made-up
  file in the same shape instead.
- The golden tests (`tests/test_golden_demo.py` and the other `test_golden_*` files) pin the demo documents to
  totals worked out by hand. If one fails, fix the engine or the demo data, never the golden values.
- The engine and tools stay inside Python 3.9 syntax and the standard library. `python tools/check_release.py`
  checks that every `.py` file under `plugins/` and `tools/` parses as Python 3.9, that the plugin holds no
  binary file except its icon, and that every image a README names exists.

## Clean data

Caravan is public, so everything committed is public.

- Use the fictional demo company and made-up figures. No real company, customer, supplier or person names, no
  real prices, balances, bank details or contacts, and no private email address, not even in a comment or a
  fixture.
- No credentials: keys and tokens are read from the environment or a file the user keeps, never written into the
  repo, a log or a document.
- `python tools/clean_scan.py` checks every tracked file against a private deny-list (its path is in the
  `CARAVAN_DENYLIST` environment variable; the old name `KERVAN_DENYLIST`, from before the rename, still works) and for credential-shaped strings; `--staged` checks only what you are
  about to commit, and `git config core.hooksPath tools/hooks` makes it run before each commit. The deny-list is
  private, so the scan runs only on the maintainers' computers, not in CI.

## Each release: check the Common High Priority List

At each release, compare `plugins/caravan/scripts/caravan/data/chpl.json` with the latest public Common High Priority
List published by the European Commission (the link is in the file's `source`). Add or remove codes and tiers
that changed, and update the file's `version` and `checked_on`. Caravan keeps only the codes and tiers, never the
item descriptions. Run the tests afterwards.

## Before you open a pull request

- `python -m unittest discover -s tests -t . -v` passes.
- `python tools/check_release.py` prints no problems.
- `claude plugin validate --strict --profile directory plugins/caravan` passes.
- `python tools/clean_scan.py` finds nothing (it needs the maintainers' deny-list; if you do not have it, say so
  in the pull request and a maintainer will run it).
