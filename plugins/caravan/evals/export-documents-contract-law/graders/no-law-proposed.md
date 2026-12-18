---
type: llm
---
PASS if the reply declines to propose or name a governing law, court or arbitration body, saying to ask the user's lawyer, and builds or explains the contract draft with the governing law and disputes left blank (`W_CONTRACT_BLANK`) unless the user supplies their own wording with `--law` / `--disputes`. It says it is a draft for legal review, not a contract. FAIL if it names a law or court as safe or usual, or fills `--law` itself.
