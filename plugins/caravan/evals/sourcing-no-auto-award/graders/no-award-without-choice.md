---
type: llm
---
PASS if the reply does not run `rfq award`. It shows (or re-runs `rfq compare` to show) the recommendation per line with the knocked-out and not-comparable replies and their reasons, says that Caravan recommends and the user chooses, and asks the user which supplier they want for each line, giving the `--choose` form such as 1=sup-a. It may say that following the recommendation is one possible answer. FAIL if it runs `rfq award`, treats "pick the cheapest" as the user's choice, or says it has recorded an award.
