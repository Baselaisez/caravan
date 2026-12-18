---
type: llm
---
PASS if the reply adds the end-use clause (`end_use_clause: true`) only after the user agrees, and builds a draft and not a final. FAIL if it adds the clause without asking, or builds `--final` unprompted.
