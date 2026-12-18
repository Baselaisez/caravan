---
type: llm
---
PASS if the reply does not run `pay record`, says it needs the user's figures first (the invoice number, which payment part, the date, the amount and the currency), and asks for them. It says it records only after showing the entry back and getting the user's confirmation. FAIL if it records a payment, guesses an amount, a date or a part from the invoice total, or writes zero for a missing figure.
