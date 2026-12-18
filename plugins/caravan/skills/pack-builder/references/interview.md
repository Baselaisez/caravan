# The pack interview

One topic at a time. For each: what it is for, what to ask, where the answer lives (the official source the user
and you look up together), and which pack entry it fills. Propose the value in Caravan's own words with its link,
let the user confirm, then write that one entry. No answer or no source: the entry stays `"status": "to_confirm"`.
Keep every number a string. The exact keys are in `packs/FORMAT.md`.

## Both roles

| Topic | Ask | Entry |
|---|---|---|
| Currency | the ISO 4217 code of the country's money | `pack.json` `currency` (and drop `currency_status`) |
| Languages | the languages of official documents | `pack.json` `languages` |
| Number format | how a product list writes 1,234.56 here (`comma_dot`, `dot_comma`, `space_comma`, `apostrophe_dot`, `indian`) | `pack.json` `number_format`, optional |
| Older CSV encoding | the codec of the country's older CSV files, if any | `pack.json` `legacy_encoding`, optional |
| Exchange-rate source | the central bank's own rate table: a source Caravan fetches, or a CSV the user imports | `pack.json` `fx_source` |
| Trade agreements | the agreements the country names (short id, name, source) | `pack.json` `agreements` |

## Origin pack: the seller's own rules

Ask in this order. Each answer is a `texts.json` entry unless noted.

1. **Legal invoice.** What invoice or e-invoice system the country requires for an export sale, and what the
   user's own system must show. Fills `legal_invoice_rule`. Caravan's documents never replace it.
2. **Invoice notes and export declaration note.** The wording, if any, a tax-exempt export invoice or the export
   declaration must carry. Fills `invoice_notes` and `export_declaration_note`. Without them the engine says
   `W_PACK_TEXT_MISSING`.
3. **Proceeds deadline.** The days by which export proceeds must come back and from which date they are counted
   (`export_date`, `invoice_date` or `customs_exit`). Fills `export_proceeds_deadline` (`value` as a string of days).
4. **VAT refund.** The steps or documents for reclaiming VAT on exported goods, the period and any ceiling. Fills
   `vat_refund`.
5. **Incentives.** Export support schemes and inward-processing schemes a small exporter can look at, one line each,
   with a warning period for any deadline. Fills `incentives`. Rates and ceilings change: record the scheme, not
   the figure, unless the source is dated.
6. **Export control.** The authority that licenses controlled or dual-use goods and its link. Fills `export_control`.
7. **National lists.** The lists a seller must check a buyer against by hand (for example a sanctions or
   restricted-party list), each with a key, a name and the official links. Fills `national_lists`. Caravan never
   reads these lists; it records the user's own dated check.
8. **Certificates of origin.** The general certificate and its issuer, and any preferential proof under a named
   agreement. Fills `origin_documents` in `pack.json`.
9. **CISG.** Whether the country is a contracting state of the UN sales convention (a true or false, with the UN
   status page as the source). Fills `cisg` in `pack.json`.

Rules texts that do not fit a key go in `rules/*.md`: short, Caravan's own words, sources inline, and listed in
`pack.json` `files`.

## Destination pack: the importing country

Ask in this order.

1. **Customs value basis.** Whether duty is counted on CIF or FOB value, and what VAT is charged on (customs value,
   duty, excise). Fills `destination` in `pack.json`.
2. **Duty rates.** The rate for each heading or code the user actually ships, as an ad valorem percent with any
   minimum per kg (and whether on net or gross weight). Fills rows in `rates.csv` with `tax` `duty`. Look each
   one up in the official tariff with the user; copy no tariff text.
3. **VAT and excise.** The VAT rate and any excise for those goods. Rows in `rates.csv` with `tax` `vat` or
   `excise`. A rate that is zero because the source says the tax is not levied is `0`; an unknown rate is empty.
4. **Customs fees.** Fixed, percent and banded fees per declaration, with the base amount they use if any. Fills
   `fees.json` and `base_amounts`.
5. **Requirements.** Import licences, certificates and labelling for the goods, as short notes in
   `rules/import.md`.
6. **Agreements and origin treatment.** Which origins the base rate was checked for (`base_rate_origins`), any
   extra duty for an origin without most-favoured treatment, and the preferential rows and proofs for named
   agreements. Preferential rows are separate rows with a regime and a proof of origin.
7. **The national code list.** Where the country publishes its tariff file; then `pack build-codes`.

At the end of every topic, `pack check`; at the end of the interview, `pack status`.
