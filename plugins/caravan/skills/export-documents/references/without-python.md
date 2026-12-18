# Without Python

Use this only when no Python command works (`python3`, `python`, `py -3` all fail the `env` call). Say so to the
user first: the engine cannot check anything this session.

## Do the maths by the same rules

Follow [document-rules.md](document-rules.md) exactly.

- Work in the smallest currency unit (cents) with whole numbers; line total = quantity x unit price, rounded to
  the cent; goods total = sum of the line totals; document total = goods + freight + insurance.
- Freight and insurance only when the Incoterms 2020 rule includes them (never freight or insurance under EXW).
- If a total must be split over lines, split so the parts add up to the total exactly (give the leftover cents
  to the largest remainders).
- Net weight must not exceed gross weight; boxes x pieces per box should equal the quantity; say so when not.
- A commercial invoice uses the legal invoice's number, date and totals from the user; never invent them.
- A proforma gets no official number: write "PI-<year>-____" and let the user fill it in, because the engine's
  counter is not running.
- Show your working so the user can check it. Never send anything.

## Mark every document

Every document made this way carries this line, visibly, on every page:

**Not machine-checked — verify totals before sending**

## How to install Python

1. Go to python.org, Downloads, and get the current Python 3 for your system (3.9 or newer).
2. On Windows, run the installer and **tick "Add python.exe to PATH"** on the first screen, then Install Now.
3. Close and reopen Claude (or the terminal), then ask again. On Windows the command may be `py` instead of
   `python`; Caravan tries `python3`, `python` and `py -3` by itself.
4. Caravan needs nothing else: no extra packages, no internet.
