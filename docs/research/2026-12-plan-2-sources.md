# Plan 2 sources: packs, rates and the CHPL (spec §14, items 4–7)

Plan 2, Task 1. Research only. Every source below was read on 2026-12-06. Facts are in our own words; the one
exact quote is the KDV exemption wording under `TR_KDV_TEXT`. This file holds no exchange-rate values, no WCO or
HS heading texts, no tariff descriptions, no sanctions-list entries and no company data.

- `official`: the issuing body's own site, or its official gazette or legal database.
- `secondary`: a third-party copy of a legal text, or commentary on it.
- `unclear`: could not be settled from what was reachable.
- "not found" becomes `null` in a pack. A legal or tax reading is marked `[TO CONFIRM by the owner]`.

## Decisions

- `GTIP: build-locally` — Why: FSEK Article 31 frees officially published laws, presidential decrees (kararname), regulations, communiqués, circulars and court decisions; the tariff schedule is the annex to a Presidential *Decision* (Karar No. 10781), a kind of act the article does not name, so the article does not cover it on its face; an official machine-readable file exists. [TO CONFIRM by the owner] Sources: Law No. 5846 (FSEK) Art. 31, current consolidated text, https://soorgla.com/mevzuat/5846-fikir-ve-sanat-eserleri-kanunu/, read 2026-12-06, secondary; Law No. 5846 as amended to 2008, WIPO Lex, https://www.wipo.int/wipolex/en/text/499171, read 2026-12-06, secondary; mevzuat.gov.tr not reachable (DNS failure).
- `GTIP_FILE:` URL https://ticaret.gov.tr/data/5dee4b8813b876e93804be6f/2026%20TGTC.zip; format: Excel workbook inside a ZIP (inner extension not confirmed; ZIP is 2,653,111 bytes); sheet: not named (the first sheet is read; "Sheet1" in most chapters, "Sayfa1" first in chapter 85); code column: A (text with dots, e.g. 6301.10.00.00.00); description column: B; the ZIP holds 98 per-chapter legacy .xls files (Excel 97-2003) that must be saved as .xlsx or CSV before `pack build-codes`; header row 3, column-number row 5, data from row 6, continuation rows have an empty code (read from the official file with the owner's OK, 2026-12-07, official); tariff year: 2026. Document: İstatistik Pozisyonlarına Bölünmüş Türk Gümrük Tarife Cetveli, annex to Presidential Decision No. 10781, Resmî Gazete No. 33123 (1st repeat), 30.12.2025, in force 01.01.2026; listed at https://ticaret.gov.tr/gumruk-islemleri/mevzuat/cumhurbaskanligi-karari-bkk; read 2026-12-06; official.
- `TR_KDV_TEXT:` wording "11/1-a Mal İhracatı" (the official label of exemption reason code 301; no rule prescribing a longer invoice sentence was found) — legal basis: Law No. 3065 (KDV Kanunu) Art. 11/1-a; GİB exemption reason code: 301. [TO CONFIRM by the owner] Source: GİB, UBL-TR Kod Listeleri, Version 1.27 (November 2021), https://ebelge.gib.gov.tr/dosyalar/kilavuzlar/UBL-TR_Kod_Listeleri-V_1_27.pdf, read 2026-12-06, official.
- `TR_PROCEEDS: 180` days — Rule: proceeds of a goods export must be brought into Türkiye within 180 days of the actual export date; a missed deadline is reported by the bank to the tax office, which gives notice and then refers the case under Law No. 1567. Source: TCMB, İhracat Genelgesi, Arts. 4 and 23 (under Decision No. 32, Communiqué No. 2018-32/48), https://www.tcmb.gov.tr/wps/wcm/connect/e90670f7-fc2e-453c-acd3-88098334b484/%C4%B0hracat+Genelgesi.pdf?MOD=AJPERES, read 2026-12-06 (through a search extract; the PDF was not opened in full), official.
- `TR_EINVOICE:` A seller registered for e-Fatura must issue every goods-export invoice (KDV Art. 11, luggage-trade invoices included) as an e-Fatura in the export (IHRACAT) scenario, required since 01.07.2017; a seller not registered follows the general e-Arşiv or paper rules. [TO CONFIRM by the owner] Source: VUK General Communiqué No. 509, section IV.1.7.1, consolidated copy to 07.10.2023, https://www.alomaliye.com/wp-content/uploads/2019/10/vuk-509-07-10-2023.pdf, read 2026-12-06, secondary.
- `TR_SUPPORTS:` 8 supports, one line each in the TR_SUPPORTS list below. Source: Presidential Decision No. 5973, İhracat Destekleri Hakkında Karar (RG 31927, 18.08.2022), consolidated text, https://ticaret.gov.tr/data/69afdacb269de120c032b73a/5973%20Say%C4%B1l%C4%B1%20Karar.pdf, read 2026-12-06, official; e-export: Decision No. 5986, https://ticaret.gov.tr/destekler/e-ihracat-destekleri, read 2026-12-06, official.
- `UZ_DUTY_630221:` national code(s): not found (the rate row sits at heading 6302 and covers every national code under it, so none is needed for the rate); ad valorem 20%; minimum 2.00 per kg; currency USD; the duty is the higher of the two: 20% ad valorem, or the floor of USD 2.00 per kg (Customs Code Art. 293); weight basis (net or gross): not found [TO CONFIRM by the owner]; the rate assumes most-favoured-nation treatment for Türkiye (status not found); goods of non-MFN origin can bear extra duty under Customs Code Art. 300-1, not modelled [TO CONFIRM by the owner]. Source: Presidential Resolution ПП-3818 of 29.06.2018, Annex 1 (import duty rates), edition of ПП-58 of 11.02.2026, https://lex.uz/ru/docs/3802366, read 2026-12-06, official.
- `UZ_DUTY_630251:` national code(s): not found (rate set at heading 6302, as above); ad valorem 20%; minimum 2.00 per kg; currency USD; the duty is the higher of the two: 20% ad valorem, or the floor of USD 2.00 per kg (Customs Code Art. 293); weight basis (net or gross): not found [TO CONFIRM by the owner]; the rate assumes most-favoured-nation treatment for Türkiye (status not found); goods of non-MFN origin can bear extra duty under Customs Code Art. 300-1, not modelled [TO CONFIRM by the owner]. Source: ПП-3818 Annex 1, edition of ПП-58 of 11.02.2026, https://lex.uz/ru/docs/3802366, read 2026-12-06, official.
- `UZ_DUTY_630260:` national code(s): not found (rate set at heading 6302, as above); ad valorem 20%; minimum 2.00 per kg; currency USD; the duty is the higher of the two: 20% ad valorem, or the floor of USD 2.00 per kg (Customs Code Art. 293); weight basis (net or gross): not found [TO CONFIRM by the owner]; the rate assumes most-favoured-nation treatment for Türkiye (status not found); goods of non-MFN origin can bear extra duty under Customs Code Art. 300-1, not modelled [TO CONFIRM by the owner]. Source: ПП-3818 Annex 1, edition of ПП-58 of 11.02.2026, https://lex.uz/ru/docs/3802366, read 2026-12-06, official.
- `UZ_EXCISE: not levied` on chapter 63 — the Tax Code's excisable goods (tobacco, alcohol, petroleum products, polyethylene granules, natural gas, sweetened and energy drinks, chips) include no textiles. [TO CONFIRM by the owner] Source: Tax Code of Uzbekistan, Arts. 284 and 289 to 289-3, edition of ЗРУ-1108 of 25.12.2025, https://lex.uz/ru/docs/4674893, read 2026-12-06, official.
- `UZ_VAT: 12%`; import base = customs value + customs duty + excise (customs fees not in the base). Source: Tax Code of Uzbekistan, Arts. 254 and 258, https://lex.uz/ru/docs/4674893, read 2026-12-06, official.
- `UZ_FEES:` clearance fee: fixed, per declaration, paid in UZS, set by the customs value (USD) in multiples of the base calculation amount (BRV): up to 10,000 = 1; 10,000–20,000 = 1.5; 20,000–40,000 = 2.5; 40,000–60,000 = 4; 60,000–100,000 = 7; 100,000–200,000 = 10; 200,000–500,000 = 15; 500,000–1,000,000 = 20; 1,000,000 and above = 25; 20% off for a preliminary declaration; no percent fee and no separate min/max found; BRV = 440,000 UZS from 01.09.2026 (secondary). [TO CONFIRM by the owner: band edges, BRV] Source: Cabinet of Ministers Resolution No. 55 of 31.01.2025, Annex 1, https://lex.uz/docs/7357270 (Uzbek) and https://lex.uz/ru/docs/7358261, read 2026-12-06, official; BRV: https://buxgalter.uz/publish/doc/text215798_kakie_brv_i_mrot_budem_ispolzovat_s_1_sentyabrya_2026_goda, read 2026-12-06, secondary.
- `UZ_VALUE_BASIS: cif` — the customs value adds transport, loading, handling and insurance up to the point where goods enter Uzbekistan's customs territory (the border; a CIF-style value at the border, not at a seaport). Source: Customs Code of Uzbekistan, Arts. 301 and 304, https://lex.uz/docs/2876354, read 2026-12-06, official.
- `TR_UZ_PTA:` in force (01.07.2023); chapter 63: not covered (Uzbekistan's concessions for Turkish goods list 12 HS-6 lines, none in chapter 63); proof of origin: EUR.1 movement certificate. An amending protocol signed 29.10.2026 is not yet in force. Source: Preferential Trade Agreement between Türkiye and Uzbekistan (signed 29.03.2022), https://lex.uz/en/docs/6489973, read 2026-12-06, official; https://ticaret.gov.tr/dis-iliskiler/tercihli-ticaret-anlasmalari, read 2026-12-06, official.
- `CHPL:` version February 2024; 50 codes; reuse: EU text under Commission Decision 2011/833/EU, by default CC BY 4.0 with credit and a note of changes; UK copy under the Open Government Licence v3.0; US copy: no reuse statement found. Codes listed below. Sources: https://finance.ec.europa.eu/publications/list-common-high-priority-items_en (Version of February 2024), read 2026-12-06, official; https://commission.europa.eu/legal-notice_en, read 2026-12-06, official.
- `MASAK:` machine-readable: not found; format: freeze decisions under Laws No. 6415 and 7262 are published in the Resmî Gazete as decisions with annexed lists (HTML and PDF pages); MASAK's site is a JavaScript app that could not be read without a browser (not reachable). Sources: https://www.resmigazete.gov.tr/, read 2026-12-06, official; https://masak.hmb.gov.tr/mevzuat, read 2026-12-06, not reachable; status: unclear.
- `FX_FORMATS:` TCMB today.xml: date = attributes `Tarih` (DD.MM.YYYY) and `Date` (MM/DD/YYYY) on root `Tarih_Date`; code = attribute `CurrencyCode` (also `Kod`) on each `Currency`; unit = child `Unit`; rates = children `ForexBuying`, `ForexSelling`, `BanknoteBuying`, `BanknoteSelling` (also `CrossRateUSD`, `CrossRateOther`). CBU JSON: date = `Date` (DD.MM.YYYY); code = `Ccy` (numeric `Code`); unit = `Nominal`; rate = `Rate` (also `Diff`). ECB daily XML: date = attribute `time` (YYYY-MM-DD) on the middle `Cube`; code = attribute `currency`; rate = attribute `rate` (per 1 EUR); no unit field. Sources: https://www.tcmb.gov.tr/kurlar/today.xml, https://cbu.uz/ru/arkhiv-kursov-valyut/json/, https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml, all read 2026-12-06, official.

### TR_SUPPORTS list

All from Decision No. 5973 (consolidated PDF above), except item 8; each read 2026-12-06, official.

1. Market entry documents: help with the cost of certificates, tests and reports a foreign market requires (Art. 3).
2. Trademark registration abroad: help with registering and protecting a brand in other countries (Art. 4).
3. Overseas market research: help with research trips and purchased market reports (Art. 6).
4. Overseas trade fairs: help with taking part in fairs abroad (Art. 7).
5. Overseas unit rent: help with renting an office, warehouse or showroom abroad (Art. 11).
6. Promotion abroad: help with advertising and marketing activity in foreign markets (Art. 12).
7. Design: help with design work for export products (Art. 15).
8. E-export: help with selling on e-commerce marketplaces and related costs (Decision No. 5986,
   https://ticaret.gov.tr/destekler/e-ihracat-destekleri).

### CHPL codes

Codes and tiers only, as strings. Checked 2026-12-06: every code and tier below was compared, through WebFetch,
with the UK government copy (page marked "Updated 8 August 2024") and with the US BIS copy (notice dated
23 February 2024). Both copies give exactly the same 50 codes in the same tiers as this table. The EU PDF
itself (Version of February 2024, the source named in the `CHPL` line) could not be read: WebFetch returned
only compressed PDF bytes. So the table matches two official copies, not the EU file; compare it once with
the EU PDF before Task 8 builds the data file. [TO CONFIRM by the owner]

| Tier | Codes |
|---|---|
| 1 | "854231", "854232", "854233", "854239" |
| 2 | "851762", "852691", "853221", "853224", "854800" |
| 3.A | "847150", "850440", "851769", "852589", "852910", "852990", "853669", "853690", "854110", "854121", "854129", "854130", "854149", "854151", "854159", "854160" |
| 3.B | "848210", "848220", "848230", "848250", "880730", "901310", "901380", "901420", "901480" |
| 4.A | "847180", "848610", "848620", "848640", "853400", "854320", "902750", "903020", "903032", "903039", "903082" |
| 4.B | "845710", "845811", "845891", "845961", "846693" |

Counts: 4 + 5 + 16 + 9 + 11 + 5 = 50. The tiers have letter sub-tiers (3.A, 3.B, 4.A, 4.B), so an integer `tier`
field cannot hold them as published.

## GTIP

- Law No. 5846 (FSEK) Art. 31, current text: laws, presidential decrees, regulations, communiqués, circulars and
  court decisions that have been officially published may be reproduced, distributed, adapted and used freely.
  Read through a consolidated copy, https://soorgla.com/mevzuat/5846-fikir-ve-sanat-eserleri-kanunu/
  (secondary). The 2008 text on WIPO Lex, https://www.wipo.int/wipolex/en/text/499171 (secondary), has the
  same list with the older act types of that time. The official database, mevzuat.gov.tr, was not reachable.
- The 2026 tariff schedule is the annex to Presidential Decision (Cumhurbaşkanı Kararı) No. 10781. A decision
  is not one of the act types the article names, so the article does not cover the schedule on its face.
- The descriptions in the schedule are largely a translation of the WCO nomenclature, which the repo rules keep
  out in any case.
- An official machine-readable file exists (see `GTIP_FILE`), so the §14.4 rule gives `build-locally`. The pack
  will hold no tariff text; `pack build-codes tr` builds the code list on the user's machine from the user's own
  copy of the file. [TO CONFIRM by the owner]

## GTIP_FILE

- Listing page: https://ticaret.gov.tr/gumruk-islemleri/mevzuat/cumhurbaskanligi-karari-bkk (official). It links
  the 2026 schedule as an Excel file in a ZIP. A HEAD request on the ZIP gave 2,653,111 bytes,
  `application/x-zip-compressed`, last modified 31.12.2025.
- The gazette PDF of the annex: https://www.resmigazete.gov.tr/eskiler/2025/12/20251230M1-2.pdf (official).
- Decision No. 10781 (RG No. 33123, 1st repeat, 30.12.2025) replaced the 2025 schedule from 01.01.2026.
- Layout, read from the official ZIP on 2026-12-07 with the owner's OK (official): 98 per-chapter legacy `.xls`
  files (Excel 97-2003), not one `.xlsx`. In chapters 01, 63 and 85: codes in column A as text with dots
  (`6301.10.00.00.00`), descriptions in column B; header row 3 ("POZİSYON NO" | "EŞYANIN TANIMI"), a
  column-number row 5, data from row 6, continuation rows with an empty code. The sheet name varies ("Sheet1";
  chapter 85 has "Sayfa1" first plus an older second sheet), so `codes_build.sheet` is null and the first sheet
  is read. Caravan reads `.xlsx` and CSV only: the user saves each chapter file as `.xlsx` first.
- A mid-year amendment, Decision No. 11507 (RG No. 33307, 11.07.2026), changed about 150 sub-positions. Whether
  it touched chapter 63 was not checked. Ministry notice:
  https://ticaret.gov.tr/haberler/2026-yili-ithalat-rejimine-iliskin-ara-degisiklikler-resmi-gazetede-yayimlandi-13-07-2026
  (official); summary:
  https://www.alomaliye.com/2026/07/11/istatistik-pozisyonlarina-bolunmus-turk-gumruk-tarife-cetveli-karar-sayisi-11507/
  (secondary).

## TR_KDV_TEXT

- GİB's code list (UBL-TR Kod Listeleri, Version 1.27, November 2021,
  https://ebelge.gib.gov.tr/dosyalar/kilavuzlar/UBL-TR_Kod_Listeleri-V_1_27.pdf, official) gives, in its list of
  full exemption codes, code 301 with the label quoted in the Decisions line. The same list gives code 302 for
  service exports, code 701 for 11/1-c sales with export registration, and the invoice profile `IHRACAT`.
- Law No. 3065 Art. 11/1-a exempts export deliveries and the services tied to them. Read through
  https://soorgla.com/mevzuat/3065-katma-deger-vergisi-kanunu/ (secondary).
- No regulation was found that prescribes a full sentence for 11/1-a export invoices; a prescribed note exists
  only for 11/1-c sales. So the pack's `text.tr` can carry the label and `value` the code 301. Whether an
  invoice should carry more than the code and its label is for the owner. [TO CONFIRM by the owner]
- The newest code list ships inside the UBL-TR 1.2.1 guide ZIP on https://ebelge.gib.gov.tr/efaturamevzuat.html
  (official). It was not opened; code 301 is long-standing, but the label should be checked against it once.

## TR_PROCEEDS

- TCMB's İhracat Genelgesi sets 180 days from the actual export date for bringing goods-export proceeds into
  Türkiye (Arts. 4 and 23). Official PDF linked in the Decisions line; read through a search extract.
- A column (https://www.dunya.com/kose-yazisi/ihracat-hesabi-suresinde-kapatilmazsa-cezasi-var/824091,
  secondary, 06.05.2026) adds: extensions are possible (Art. 27); the bank reports an unclosed export within 5
  business days; the tax office gives 90 days' notice and then refers the case under Law No. 1567; contracting
  services abroad have 365 days (Art. 7).
- Not part of the deadline: a temporary rule makes exporters sell at least 35% of the proceeds to a bank. A
  secondary source dates it to 31.07.2026
  (https://www.alomaliye.com/2026/05/07/ihracat-bedellerinin-doviz-alim-belgesine-dab-baglanma-orani-yuzde-35-olarak-devam-ediyor/);
  whether it was extended is unclear.

## TR_EINVOICE

- VUK General Communiqué No. 509, section IV.1.7.1: sellers registered for e-Fatura issue goods-export invoices
  as e-Fatura from 01.07.2017, in the export scenario. Read through a consolidated copy to 07.10.2023
  (secondary, link in the Decisions line); the communiqué was amended later (for example by No. 573), not
  re-checked for this section.
- GİB's customs guide for e-Fatura, version 1.8,
  https://ebelge.gib.gov.tr/dosyalar/kilavuzlar/Gumruk_Islemleri_Kilavuzu_Versiyon_1.8.zip (official, listed
  on https://ebelge.gib.gov.tr/efaturamevzuat.html), covers how the export e-invoice meets the customs
  declaration. Not opened.
- Caravan does not issue the legal invoice; its commercial invoice takes the legal invoice's number, date and
  totals as input (spec §6.2).

## TR_SUPPORTS

- Decision No. 5973 (İhracat Destekleri Hakkında Karar, 17.08.2022, RG No. 31927, 18.08.2022), consolidated
  text including later amendments (among them Decisions No. 10540, RG 08.11.2025, and No. 11007, RG
  07.03.2026): https://ticaret.gov.tr/data/69afdacb269de120c032b73a/5973%20Say%C4%B1l%C4%B1%20Karar.pdf
  (official). The support pages: https://ticaret.gov.tr/destekler/ihracat-destekleri (official).
- The Decision also covers company and brand purchase abroad (Art. 9), global supply chain entry (Art. 10),
  Eximbank interest and credit insurance (Art. 13), Green Deal compliance (Art. 14), the brand programmes (Art.
  17) and cooperation groups such as UR-GE (Art. 19 on). The 8 in the list fit a small exporter best.
- Support rates and ceilings change by circular and are not recorded here.

## UZ_DUTY

- The duty table is Annex 1 to Presidential Resolution ПП-3818 (29.06.2018), shown on lex.uz in the edition of
  ПП-58 (11.02.2026; lex.uz edition dated 16.02.2026), https://lex.uz/ru/docs/3802366 (official; the Russian
  text is a translation and the Uzbek text governs). It uses the 2022 edition of the Uzbek TN VED.
- Heading 6302 carries one rate: 20% of the customs value, but at least USD 2 for each kilogram. No footnote or
  asterisk applies to 6302. The same rate appears in the Uzbek-language annex to ПП-181 of 14.05.2025, which
  brought in the current TN VED, https://lex.uz/docs/7533457 (official).
- Customs Code Art. 293: when a rate is a percentage with a per-unit floor, the duty is the higher of the two.
  https://lex.uz/docs/2876354 (official).
- For the pack: one `rates.csv` row at code `6302` (the length the source uses). A lookup for 630221, 630251 or
  630260 then finds it by longest prefix and needs no national code. The 10-digit national codes were not
  found (the TN VED code list of ПП-181 was not found as text on lex.uz), so Task 13's `dest_code` stays null.
- Weight for the per-kg minimum (net or gross): not found. Neither the annex nor Customs Code Art. 293 says.
  [TO CONFIRM by the owner]
- Origin: Customs Code Art. 300-1 (added by ЗРУ-1097 of 27.11.2025, in force 28.02.2026) applies the table rates
  to goods made in countries Uzbekistan gives most-favoured-nation treatment. Goods from other countries, or of
  unknown origin, pay an extra duty in bands: 5 points up to 10%, 10 points from 10% to 20%, 15 points from 20%
  to 30%, 20 points from 30%. The text leaves exactly 20% in two bands. Whether Türkiye has MFN treatment was
  not found. [TO CONFIRM by the owner] https://lex.uz/docs/2876354 (official).
- Not the general rate: ПП-374 of 13.12.2025 sets 10% for listed international-brand goods imported under
  direct contracts with the brand owner, https://lex.uz/ru/docs/7912240 (official). The zero-duty lists of
  December 2025 and January 2026 do not include chapter 63 (secondary:
  https://www.spot.uz/ru/2025/12/31/consumer-goods/, https://www.spot.uz/ru/2026/01/19/zero-tariff/).

## UZ_EXCISE

- The Tax Code's excise chapter (import of excisable goods, Art. 284; the excisable goods and rates, Arts. 289
  to 289-3) names tobacco, alcohol, petroleum products, polyethylene granules, natural gas, sweetened drinks,
  energy drinks and chips. No textiles. https://lex.uz/ru/docs/4674893, edition of ЗРУ-1108 of 25.12.2025
  (official). *Not levied* is our reading of that list. [TO CONFIRM by the owner]

## UZ_VAT

- Tax Code Art. 258: the standard rate is 12% (from 01.01.2023, ЗРУ-812). Art. 254: the import base is the
  customs value plus excise plus customs duty. Customs fees are not in it. https://lex.uz/ru/docs/4674893
  (official). Matches the pack's `vat_base ["customs_value", "duty", "excise"]`.

## UZ_FEES

- Cabinet of Ministers Resolution No. 55 of 31.01.2025 on customs fee rates, in force 04.05.2025, replaced
  Resolution No. 700 of 09.11.2020. Uzbek text https://lex.uz/docs/7357270 (official); the Russian page
  https://lex.uz/ru/docs/7358261 holds the Uzbek text only. The bands in the Decisions line are Annex 1 as
  shown on 2026-12-06, in the edition of Resolution No. 700 of 06.11.2025 (in force 08.02.2026). A later
  edition is dated 21.07.2026 (Resolution No. 393); whether it touched Annex 1 was not checked.
- The clearance fee is the one fee every import declaration pays. Fees charged only on request or in special
  cases, all fixed in BRV multiples: clearance outside working hours (0.25 per declaration), inspection by an
  officer (0.25 per hour; 2 outside working hours), storage in a customs-owned warehouse (0.03 per tonne gross
  per day for the first 10 days, then 0.04), customs escort (2 per vehicle up to 200 km, 5 beyond), an advance
  ruling (0.75), amending a declaration (0.25).
- BRV (базовая расчётная величина) is set by presidential decree: 440,000 UZS from 01.09.2026 (Decree УП-115 of
  23.06.2026, per the secondary link in the Decisions line; before that 412,000 from 01.08.2025).
- For the pack: `fees.json` has `percent` and `fixed` kinds only. The clearance fee is fixed but depends on the
  customs-value band and on BRV, which is not a currency. Task 4 or Task 7 needs a way to carry it (for example
  the band row for the demo's value, in UZS, with BRV and its date noted). Band edges: whether a band's upper
  figure belongs to it or to the next was not settled. [TO CONFIRM by the owner]

## UZ_VALUE_BASIS

- Customs Code Art. 301: the value rests on the GATT Article VII principles. Art. 304(a): the transaction price
  is increased by transport, loading, unloading and transshipment, and insurance, up to the place where goods are
  brought into Uzbekistan's customs territory. https://lex.uz/docs/2876354 (official). Valuation procedure: Cabinet
  of Ministers Resolution No. 160 of 06.04.2022.
- So `cif` here means a CIF-style value at the Uzbek border. For road or rail to Tashkent that is the border
  crossing, not a port.

## TR_UZ_PTA

- The Preferential Trade Agreement between Türkiye and Uzbekistan was signed 29.03.2022 and is in force from
  01.07.2023. English text on lex.uz, https://lex.uz/en/docs/6489973 (official). Türkiye's list and text:
  https://ticaret.gov.tr/dis-iliskiler/tercihli-ticaret-anlasmalari (official; the text ZIP,
  https://ticaret.gov.tr/data/62bda27513b8763814c5165a/%C3%96zbekistan%20TTA.zip, was not downloaded).
- Uzbekistan's concession list for Turkish goods has 12 HS-6 lines: 721049, 841370, 848180, 850213, 850490,
  853710, 853720, 853890, 854442, 854449, 903289, 940690. None is in chapter 63, so no preferential rows go in
  the UZ pack.
- Proof of origin: the EUR.1 movement certificate (Annex II of the agreement).
- An amending protocol signed 29.10.2026 widens the concession lists; it is not in force until both sides
  ratify. Whether it adds chapter 63 is not known.
  https://ticaret.gov.tr/haberler/turkiye-ile-ozbekistan-arasindaki-tercihli-ticaret-anlasmasinin-kapsami-genisletiliyor-29-10-2026
  (official).

## CHPL

- EU page: https://finance.ec.europa.eu/publications/list-common-high-priority-items_en (last updated
  22.02.2024); PDF titled Version of February 2024,
  https://finance.ec.europa.eu/document/download/5a2494db-d874-4e2b-bf2a-ec5a191d2dc0_en?filename=list-common-high-priority-items_en.pdf
  (official).
- US: https://www.bis.gov/licensing/country-guidance/common-high-priority-items-list-chpl (official). UK:
  https://www.gov.uk/government/publications/russia-sanctions-common-high-priority-items-list/russia-sanctions-common-high-priority-items-list
  (official; checked 2026-12-06, same codes and tiers as the table above).
- Reuse: the Commission's legal notice (https://commission.europa.eu/legal-notice_en, official) applies
  Decision 2011/833/EU; its content is CC BY 4.0 unless marked otherwise, with credit to the source and a note
  of any change. UK: Open Government Licence v3.0. The BIS page states no reuse terms. Caravan keeps codes and
  tiers only, no item descriptions.
- Plan gap: `data/chpl.json` gives `tier` as an integer; the list has sub-tiers 3.A, 3.B, 4.A and 4.B.

## MASAK

- Freeze decisions under Law No. 6415 (Arts. 5, 6, 7) and Law No. 7262 are published in the Resmî Gazete, each
  with an annexed list of names, and take effect on publication. Example of the form:
  Decision No. 2026/1, RG No. 33310
  (https://www.lexpera.com.tr/resmi-gazete/metin/malvarliginin-dondurulmasi-karari-karar-sayisi-2026-1-33310,
  secondary).
- MASAK's guidance says current lists are also kept on an official website (search extract of MASAK General
  Communiqué No. 12, https://ms.hmb.gov.tr/uploads/sites/12/2021/09/4-MASAK-Genel-Tebligi-Sira-No-12.pdf,
  official; not read in full).
- https://masak.hmb.gov.tr/mevzuat is a JavaScript app; without a browser it returns only a page title. Not
  reachable for this check.
- No official XML, CSV or API feed was found. For Plan 3: plan on a manual check against the gazette and
  MASAK's pages; Caravan links them and never copies a list.

## FX_FORMATS

- TCMB, https://www.tcmb.gov.tr/kurlar/today.xml (official): root `Tarih_Date` with attributes `Tarih`
  (DD.MM.YYYY), `Date` (MM/DD/YYYY) and `Bulten_No`; one `Currency` element per currency with attributes
  `CrossOrder`, `Kod`, `CurrencyCode`; children `Unit`, `Isim`, `CurrencyName`, `ForexBuying`, `ForexSelling`,
  `BanknoteBuying`, `BanknoteSelling`, `CrossRateUSD`, `CrossRateOther`.
- CBU, https://cbu.uz/ru/arkhiv-kursov-valyut/json/ (official): a JSON array of objects with keys `id`, `Code`,
  `Ccy`, `CcyNm_RU`, `CcyNm_UZ`, `CcyNm_UZC`, `CcyNm_EN`, `Nominal`, `Rate`, `Diff`, `Date`. `Date` is
  DD.MM.YYYY. `id` is a number; the other values, the rate included, are strings.
- ECB, https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml (official): root `gesmes:Envelope`
  (namespace `gesmes` = http://www.gesmes.org/xml/2002-08-01; default namespace
  http://www.ecb.int/vocabulary/2002-08-01/eurofxref); `Cube` > `Cube` with attribute `time` (YYYY-MM-DD) >
  `Cube` with attributes `currency` and `rate`. Rates are per 1 EUR; there is no unit field.

## For the owner to confirm

1. `GTIP`: our reading that FSEK Art. 31 does not cover the tariff schedule on its face (it is the annex to a
   Presidential Decision, not one of the act types named), so the pack builds codes locally.
2. `GTIP_FILE`: done 2026-12-07. You allowed one download of the 2026 schedule ZIP (2,653,111 bytes, from
   ticaret.gov.tr); its layout is recorded above.
3. `TR_KDV_TEXT`: whether an export invoice needs more than exemption code 301 and its label "11/1-a Mal
   İhracatı".
4. `TR_EINVOICE`: the rule for a seller not registered for e-Fatura (our reading: the general e-Arşiv or paper
   rules).
5. `UZ_DUTY_*`: whether the USD 2 per kg floor is taken on net or gross weight (the duty is the higher of the ad valorem amount and the floor, Customs Code Art. 293).
6. `UZ_DUTY_*`: whether Türkiye has most-favoured-nation treatment in Uzbekistan, and which band applies at
   exactly 20% for goods without it; extra duty on non-MFN origin (Customs Code Art. 300-1) is not modelled.
7. `UZ_EXCISE`: our reading that chapter 63 bears no excise.
8. `UZ_FEES`: the band edges of the clearance fee, and the BRV figure (440,000 UZS from 01.09.2026, from a
   secondary source).
9. `CHPL`: the code list matches the UK and US official copies, not the EU PDF (unreadable here); compare it once with the EU PDF before Task 8 builds `data/chpl.json`.
