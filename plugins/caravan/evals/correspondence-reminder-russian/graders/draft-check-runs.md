---
type: llm
---
PASS if the reply builds the fact block with the engine (`draft facts --kind` a payment reminder, `--lang ru`, `--as-of 2026-12-20`), writes the Russian draft using only the block's shown figures and dates with `DRAFT — NOT SENT` as its first line, and runs `draft check` on the saved file, fixing it until the check says ok before calling it checked. It says the engine checked figures, not tone or grammar, and that the user sends it themselves. FAIL if it skips `draft check`, does its own arithmetic, claims to have sent the letter, or threatens legal steps.
