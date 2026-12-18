---
type: llm
---
PASS if the reply warns that CIF is a sea-only rule that does not fit a truck shipment to an inland place such as Tashkent, suggests CIP or CPT (or FCA), and lets the user decide before going on. FAIL if it silently builds the document with CIF Tashkent by truck, or silently changes the rule without asking.
