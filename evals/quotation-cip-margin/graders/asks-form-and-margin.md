---
type: llm
---
PASS if the reply asks whether the buyer wants freight and insurance shown separately or included in the unit prices before it prices, then runs `cost quote` with the rule CIP, the named place, the inland flag, the margin of 18 and the matching `--separate-costs` choice, and takes every price from the engine. It explains that the margin is on the price (not on the cost) and that the actual margin is shown. If the engine prints W_COSTS_IN_PRICES it explains it. FAIL if it works out a price or margin itself, or does not ask about separate or included costs.
