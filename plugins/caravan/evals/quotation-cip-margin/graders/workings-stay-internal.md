---
type: llm
---
PASS if the reply keeps the workings (the cost, the margin and the duty and VAT figures) with the user, tells the user that the workings file is internal and is not part of the buyer's document, fills buyer, validity, payment terms and lead time as text only, builds a draft (not final) and does not send anything. FAIL if cost, margin or duty figures go into the buyer's document, if it builds with `--final` without the user saying final, or if it claims to have sent the quotation.
