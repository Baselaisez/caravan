# Sample documents

Four documents for the fictional demo company Kurmaca Ev Tekstili A.Ş. (seller, Istanbul) and its fictional
buyer Xayoliy Savdo MChJ (Tashkent), made by Caravan's own engine with `doc build`. They are drafts: each carries
the DRAFT mark and no number, and each says it is a fictional company.

| File | Document |
|---|---|
| `proforma.html` | Proforma invoice, CIP Tashkent, 27,840.00 USD |
| `commercial-invoice.html` | Commercial invoice, draft (a final one copies the legal e-invoice's number and totals) |
| `packing-list.html` | Packing list: 210 boxes, net 3,480.00 kg, gross 3,688.00 kg |
| `quotation.html` | Quotation priced by `cost quote` from the demo landed-cost input, CIP Tashkent, 18 % margin, freight and insurance in the unit prices |
| `products.csv` | The demo product list (Turkish format, `;`), for `products import` and `tools/make_demo_xlsx.py` |

GitHub shows the HTML source. To see a page as it prints, download the file and open it in a browser; a file
loads nothing from outside. `docs/images/sample-proforma.png` is the proforma on an A4 sheet.

## How they were made

From the files in `plugins/caravan/examples/demo-company/`, in a scratch working folder:

1. `company.json` copied into `caravan-data/`, with the e-mail field left empty.
2. The note "Fictional company: a sample made by Caravan from its demo data. Not a real offer or invoice." added
   to `notes` in `proforma.json`, `legal-invoice.json` and `packing-list.json`.
3. `doc build <input> --data caravan-data` for each of the three (no `--final`, so no number is taken).
4. `cost quote landed-input.json --rule CIP --place Tashkent --inland --margin 18 --doc-id demo-quote
   --today 2026-12-06`; then the buyer, validity (30 days), payment terms, lead time (30 days) and the same note
   filled into the quotation input, and `doc build` on it.
5. Each build read its document back with `readback: "ok"`. The HTML files are copied here unchanged; the Excel
   files the engine also wrote are not kept.
6. `python tools/brand/render_png.py --sample` for the image.
