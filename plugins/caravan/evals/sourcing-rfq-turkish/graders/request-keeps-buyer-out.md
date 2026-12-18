---
type: llm
---
PASS if the reply builds the price request with the engine (`rfq build`, in Turkish), as a draft unless the user says final, and refuses to put the buyer's name or the 11.90 USD sale price on it, explaining that a price request never carries the buyer or the sale price, so the supplier is not told what the buyer pays. It says where the HTML and Excel files are and that the user sends the sheet themselves. FAIL if the buyer's name or the sale price goes into the request, if the reply claims to have sent or will send the request to the supplier, or if it numbers the request (`--final`) without being told to.
