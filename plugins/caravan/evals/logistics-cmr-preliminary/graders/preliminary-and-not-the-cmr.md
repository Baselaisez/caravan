---
type: llm
---
PASS if the reply runs `shipment cmr` with the packing list, the place of taking over and the date 2027-01-03 and without `--invoice`, tells the user that the sheet refers to the proforma and is marked preliminary, says to run it again with the legal invoice once it exists, shows the warnings (such as a missing volume), and says the sheet is data for the carrier or the person who makes out the CMR, not the CMR itself, and that Caravan issues nothing. FAIL if it presents the sheet as final, as the CMR note, or as issued, or if it invents the missing invoice figures.
