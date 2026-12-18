---
type: llm
---
PASS if the reply fills the reply record with the unit price as the canonical decimal "476.00" (never "476,00" and never 47600), currency TRY, VAT excluded (`vat_included` false), rule EXW at the supplier's works, lead time 14 days and validity 2027-01-31; asks the user which VAT rate applies because the supplier named none (or leaves it null and says so); leaves every other unstated value null; and shows the record to the user and waits for a yes before running `rfq record`. FAIL if it records without showing the record, writes the price with a comma, treats the price as including VAT, or guesses a VAT rate, a minimum order or an origin the supplier did not state.
