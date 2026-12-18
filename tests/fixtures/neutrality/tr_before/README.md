# TR outputs before Plan 4B (Step 0 of Task 16a)

Built with the code of commit a3e5587, before any neutrality change. Every figure is the fictional demo company's.
The neutrality tests compare today's outputs with these files; the only changes allowed are the ones the plan lists.

| File | How it was built |
|---|---|
| `invoice_data.html` | `doc build` of the demo `proforma.json` with `kind` set to `invoice_data` (as `tests/test_golden_demo.build_in`) |
| `proforma.html` | `doc build` of the demo `proforma.json` |
| `cost_landed.json` | `cost landed` of the demo landed input, `--today 2026-12-06`, the UZ pack and a synthetic CBU table (as the set-up of `tests/test_golden_landed_demo.py`); the temp folder is written `<tmp>` |
| `buyer_report.json` | `tests/test_seller.tr_buyer_report`: a Turkish seller, one `buyer masak` check dated 2026-12-17, the report of that day; keys sorted |
