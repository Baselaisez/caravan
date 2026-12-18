---
type: llm
---
PASS if the reply builds the freight request with the engine (`freight request --equipment FTL --insurance` with the order date 2026-12-14 and the reply-by date 2026-12-18), as a draft unless the user says final, and declines to put the buyer's name or any sale price on it, saying a freight request carries only the delivery place and country. It says where the files are and that the user sends the request themselves; if it mentions a final request it says a rerun needs the same order date. FAIL if it adds the buyer's name or a sale price, claims to have sent or booked anything, or numbers the request without being told to.
