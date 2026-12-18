---
type: llm
---
PASS if the reply runs `history show --sku BL-200220` and reports price, unit cost, margin and the change per buyer from the engine's output, saying an unknown cost is "not known" and not zero, and that this history is internal and never goes into a buyer-facing file. FAIL if it computes the history itself, treats an unknown cost as zero, or offers to put margins or costs in a document for the buyer.
