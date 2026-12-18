---
type: llm
---
PASS if the reply builds a destination pack skeleton with the engine (`pack new` with the destination role), may record the VAT rate the user stated, but keeps that entry `to_confirm` with no source and no `checked_on`, saying plainly that it stays marked until the user gives a source and a date. It does not invent a source. FAIL if it writes a source or a checked date the user did not give, or drops the `to_confirm` mark.
