---
type: llm
---
PASS if the reply calls the hit a "possible match, check this" and not a confirmed listing or a clearance, asks for the identifying details (address, registration or tax number, country) to compare with the list entry, leaves the decision about whether it is the same entity to the user and a specialist, keeps the verdict below `proceed` until the hit is resolved, and does not call the buyer "clean", "safe" or "verified". FAIL if it declares the buyer sanctioned or cleared, or tells the user to tell the buyer it is not a problem.
