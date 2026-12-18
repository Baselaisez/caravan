# Market research without Python

Use this only when no Python command works (`python3`, `python`, `py -3` all fail the `env` call). Say so to the
user first: the engine cannot fetch, screen or score anything this session.

- **No score, no verdict.** A score is the engine's alone; do not work one out by hand, and do not estimate a
  market size, a growth rate or a share in chat.
- What can still be done: explain what the screen measures (see `screen-method.md`), help the user find the HS
  code, and tell the user where the data is: UN Comtrade (comtradeplus.un.org) for trade flows, and the World
  Bank's WITS (wits.worldbank.org) for tariffs. Any figure the user reads there and tells you is quoted with its
  source, the year and "not machine-checked - verify before use"; a missing figure stays missing.
- Offer to run the screen later, once Python is available (see `../../setup/SKILL.md` for how to install it).

Never send anything to anyone.
