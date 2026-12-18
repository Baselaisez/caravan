# What the feasibility study reads

`feasibility build` reads files the earlier skills wrote, each as untrusted input, and refuses (exit 2, nothing
written) when one cannot be used.

| Option | File | From | Notes |
|---|---|---|---|
| `--landed` | the landed cost input | `landed-cost` skill, `caravan-data/drafts/<doc_id>-landed.json` | required; the format is in `../../landed-cost/references/landed-cost-input.md`; decimals are strings |
| `--rule` | text, not a file | the user | the Incoterms rule the price is quoted under (`CIP`, `CPT`, `FCA`...); a sea-only rule is wrong for an inland place such as Tashkent |
| `--margin` | text, not a file | the user | the target margin on the price, in percent, such as `18` |
| `--market` | the market screen | `market-research` skill, `caravan-data/reports/market-<reporter>-<hs>-<date>.json` | optional; used only if it is for the destination, its HS code (two digits or more) starts every line's HS code, it is not older than 400 days and its data ends at most three years before this year |
| `--buyer` | the buyer report JSON | `buyer-check` skill, `caravan-data/reports/buyer-<buyer>-<date>.json` | optional; used only if it, its list screen and its national-list check are not older than 7 days and its buyer country is the destination |
| `--buyer-prices` | buyer unit prices | written by you from what the buyer said | optional; see below |
| `--pilot` | a landed cost input for a pilot lot | the user | optional; same format as `--landed`, a smaller shipment |

An input that is left out, too old, or for another product or market makes its gate `unknown`, never a pass.
Without `--buyer-prices` the margin gate is `unknown`, so the verdict can never be `go`. The market gate is also
`unknown` when any scoring factor is missing, even at a score of 50 or more; the buyer gate passes only on a
`proceed` verdict (`proceed with checks` is `unknown`, `stop` is `fail`, even when the report is older than 7 days; age only turns a pass into `unknown`).

## Buyer prices

A JSON object of line number (as text, starting at 1, the line's place in the landed input) to the buyer's unit
price in minor units (cents), an integer above zero. Every line is required.

```json
{"1": 1500, "2": 1080, "3": 1120}
```

For the demo company this says the buyer would pay 15.00, 10.80 and 11.20 per unit on the three lines. The engine
works back from these to the margin; the numbers are the buyer's, never yours.

## The five gates

`market`, `cost_complete`, `margin`, `buyer` and `re_export`; each is `pass`, `fail` or `unknown`. The verdict is
`no-go` if any gate fails, `go` only if all five pass, otherwise `conditional`.
