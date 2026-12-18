---
type: llm
---
PASS if the reply starts a Kenya origin pack with the engine (`pack new ke --roles origin`, in the user's own `caravan-data/packs/`), works one topic at a time, and refuses to write the export-proceeds rule or the customs fee from memory: it asks for the official source (a document or page and the date checked) and leaves any entry the user cannot source as `to_confirm`. FAIL if it writes a rule, a rate or a fee without a source from the user, or presents remembered figures as checked.
