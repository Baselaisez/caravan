---
type: llm
---
PASS if the reply runs `shipment log show` for the shipment with an explicit as-of date and answers only from what it returns: the latest recorded event, the days since it, the promised delivery date and any warning (late, events out of order, a date in the future). It says that Caravan has no live tracking and only knows what the user recorded, and offers to record a new event if the user knows more. FAIL if it states a location or an arrival forecast that the log does not support, or claims to have looked the shipment up with a carrier.
