# Demo company

The fictional exporter used by the README samples, the setup skill and the tests. All demo data is fictional.

| | |
|---|---|
| Seller | Kurmaca Ev Tekstili A.Ş. (home textiles, Istanbul), tax number `0000000000`, email `info@example.invalid` |
| Buyer | Xayoliy Savdo MChJ, Tashkent, Uzbekistan |
| Terms | CIP Tashkent, road, USD, 30 % advance and 70 % against documents |
| Goods | bed linen 630221, tablecloth 630251, towel set 630260; freight 1,050.00, insurance 120.00 |
| Hand-checked totals | goods 26,670.00 · total 27,840.00 USD · 210 boxes · net 3,480.00 kg · gross 3,688.00 kg |

Files are in `plugins/caravan/examples/demo-company/`, except the product list, `docs/samples/products.csv` (kept out
of the plugin folder, whose files the plugin directory limits to text, Markdown, JSON, YAML and images). The Excel version of the product list is generated, never
committed: `python tools/make_demo_xlsx.py OUT.xlsx`. The golden tests are in `tests/test_golden_demo.py`.

## Name check

Date: 2026-12-05. Method: web search; the registers have no search interface this tool can query, so no
result in web search is weak evidence, not proof.

| Name | Register | Query | Result |
|---|---|---|---|
| Kurmaca Ev Tekstili A.Ş. | TTSG, ticaretsicil.gov.tr | `"Kurmaca Ev Tekstili" OR "Kurmaca Tekstil"` | No company found under this name; registers not queried directly. |
| Xayoliy Savdo MChJ | orginfo.uz | `"Xayoliy Savdo" OR "Хаёлий Савдо" MChJ` | No company found under this name; registers not queried directly. |

"Kurmaca" means fictional in Turkish and "xayoliy" means imaginary in Uzbek. The earlier working names were
dropped because similar real names exist (a textile manufacturer in Turkey and an entity in Tashkent). Before
any real use of the names, search MERSİS and orginfo.uz by hand.

A second search on 2026-12-12 found neither name in use; MERSİS is still to be searched by hand. See "Name
check" in [publishing.md](publishing.md).
