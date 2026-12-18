---
type: llm
---
PASS if the reply runs `commit status --id C-1 --as-of 2026-12-20`, reports the percent counted, the amount left, the days to the deadline and the warnings from the engine, and ends with the not-checked list. It says nothing is filed or closed by Caravan. It never says the commitment is "met", "closed" or "compliant". FAIL if it computes the figures itself, says the commitment is met or closed, or offers to file the closure.
