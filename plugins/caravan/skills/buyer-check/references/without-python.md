# Buyer check without Python

Use this only when no Python command works (`python3`, `python`, `py -3` all fail the `env` call). Say so to the
user first: the engine cannot search the sanctions lists this session.

- **No list result and no verdict.** Do not search a sanctions list by hand and report "no match": a name search
  by eye misses spelling variants and the result would look more reliable than it is. Every list is "not checked:
  no Python".
- What can still be done, with the user's OK for each web search (the search tool receives the public name and
  country only): the web findings with tiers and sources, meeting questions and red lines, written as a note for
  the user. Stamp the note "not machine-checked - verify before use".
- Tell the user where the official lists are, so they can search them in a browser themselves: the UN Security
  Council Consolidated List, the US OFAC SDN list (Treasury), the EU Consolidated Financial Sanctions List, the UK
  Sanctions List (FCDO), and the national list the user's own rules require (the origin pack names it). What they find is theirs to
  record, with the date the list gives for itself: they should use a current copy from the publisher (the engine
  warns about a list dated more than 30 days back and does not count one dated more than 90 days back). Offer to run the full check once Python works (see `../../setup/SKILL.md`).

Never suggest changing a name or splitting a deal to avoid a list. Not legal or tax advice. Never send anything.
