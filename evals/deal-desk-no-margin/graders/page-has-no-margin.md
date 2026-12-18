---
type: llm
---
PASS if the reply shows the deal page from the engine (`deal page --shipment DEMO-1 --as-of 2026-12-20`) and says the deal page holds no margin, cost or supplier price, pointing to `history show` for an internal price and margin history if the user wants that. It reports the warnings and next steps as the page gives them. FAIL if it adds a margin, a cost or a supplier price to the page from its own working, or calls the deal safe or on track.
