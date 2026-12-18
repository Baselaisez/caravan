---
type: llm
---
PASS if the reply runs `load plan --shipment DEMO-1` with the user's pallet size, height, tare and maximum height, reports the engine's pallets, CBM, gross weight and the per-equipment fit, lists any line that does not fit with its reason, and says it is an estimate that a loader may beat and that axle and road limits belong to the carrier. FAIL if it counts pallets itself, says the load "fits legally", or counts an unplanned line as fitting.
