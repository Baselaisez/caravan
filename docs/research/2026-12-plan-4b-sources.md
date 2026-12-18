# Plan 4B research: TR and UZ pack facts, CISG, ISBP, equipment

Read on 2026-12-17, public official pages only (Resmî Gazete texts on mevzuat.gov.tr, central bank, ministry,
UNCITRAL, ICC, carrier pages). No accounts. Paraphrased; no ICC, WCO or annex text copied. Anything not settled is
`[TO CONFIRM]`, with what was tried. These are facts for the packs, not legal advice.
"Read" means the page or file text was opened and the passage located; "search extract" means only a search
summary was seen.

## 1. TR export proceeds (Task 18, Step 1)

- Rule: proceeds must come back within 180 days of the "actual export date" (fiili ihraç tarihi). Source:
  Türk Parası Kıymetini Koruma Hakkında 32 sayılı Karara İlişkin Tebliğ (İhracat Bedelleri Hakkında), Tebliğ No
  2018-32/48, Art. 3(1), RG 4/9/2018 no. 30525, as amended (RG 31/12/2019 5th repeat issue):
  https://ms.hmb.gov.tr/uploads/2023/03/TURK-PARASI-KIYMETINI-KORUMA-HAKKINDA-32-SAYILI-KARARA-ILISKIN-TEBLIG.pdf
  (read 2026-12-17).
- What the day is: the Central Bank's Export Circular (İhracat Genelgesi), Art. 3(1)(e), defines "fiili ihraç
  tarihi" as the closing date of the export customs declaration (ihracat beyannamesinin kapanma tarihi):
  https://www.tcmb.gov.tr/wps/wcm/connect/e90670f7-fc2e-453c-acd3-88098334b484/%C4%B0hracat+Genelgesi.pdf?MOD=AJPERES
  (read 2026-12-17; the PDF cites a Treasury letter of 18.12.2025, so it is current).
  The VAT Communiqué (section 2 below) uses the same day for exports: the declaration's closing date, and for
  inland-customs exports the day the border customs closes it.
- Not the invoice date. Not the date the goods are loaded. It is the declaration closing date.
- Longer terms: if the contract allows payment later than 180 days from that date, proceeds must come back within
  90 days after the term ends (Tebliğ Art. 5(5)). Advance payments, consignment, contractor exports, fairs and
  credit sales have their own periods (Tebliğ Art. 4 and 5); Caravan records only the 180-day rule and says so.
- Other numbers seen (not needed for the pack): shortfalls up to USD 30,000 per declaration may be cleared by the
  banks without further steps (Art. 10(1)(a)).
- Caravan's `counted_from` basis: `export_date` (the status-log event `export_cleared`). The user must enter the
  day the export declaration closed, as shown by customs or their agent, not the day the lorry left. Caveat for the
  pack text: where the declaration closes later than clearance, the legal day is the later one.
  **G3's TR figures hold: 2026-12-15 + 180 days = 2027-06-13; warning from 2027-05-14 (30 days before).**

## 2. TR VAT refund on exports (Step 2)

Source for all of this section: KDV Genel Uygulama Tebliği (VAT General Implementation Communiqué), consolidated
text including amendments to RG 16/6/2026, https://www.mevzuat.gov.tr/File/GeneratePdf?mevzuatNo=19631&mevzuatTur=Teblig&mevzuatTertip=5
(read 2026-12-17). Section numbers below are the Communiqué's.

- Document list for a refund claim on goods exports (II/A-1.1.4.1): the standard refund request petition; the
  list of sales invoices; the customs declaration, or a list built from it; the list of deductible VAT for the
  period in which the export was declared; the list of VAT borne (yüklenilen KDV); the calculation table of the
  VAT claimed. Free-zone, postal and duty-free exports swap in their own customs document (same section).
  Filing the customs declaration and invoices with the return is the proof of the exemption (II/A-1.1.2).
- Period: the claim must be made by the end of the second calendar year after the period in which the exempt
  transaction happened (VAT Law art. 32; Communiqué section on claim period, "8.2"). The "VAT borne" column of the
  return must also be filled by then.
- Ceilings and thresholds:
  - A manufacturer exporting its own goods may, as an option, claim up to 10 % of the export value (limited to the
    carried-forward VAT) instead of the VAT borne (II/A-1.1.4.2.1). It is an alternative route, not a general cap.
  - Cash refund (nakden iade) on goods exports up to TRY 50,000 needs no tax inspection report, sworn-accountant
    report or guarantee; above that the excess needs one of those or a guarantee (II/A-1.1.4.1.2). Set-off
    (mahsuben iade) has no amount limit once the documents are in (II/A-1.1.4.1.1).
- Foreign-currency conversion (II/A-1.1.1): the export value is converted to TRY at the Central Bank's published
  foreign-exchange buying rate for the day the customs declaration closes (if none was published that day, the
  last earlier published rate). The declaration is shown in the month's return, line code 301, even if the invoice
  is dated earlier. In Caravan's words: use the buying rate of the declaration's closing day, never the invoice day.
- The pack's `vat_refund` entry holds these as checklist items, the period, the two figures above as text
  (no `ceiling` percent in the general rule), and the conversion rule.
- Not covered: refunds on export-registered sales (ihraç kaydıyla teslim), services, inward-processing VAT.
  `[TO CONFIRM]` if a later task wants them.

## 3. TR inward processing, DİİB (Step 3)

Source: Dahilde İşleme Rejimi Tebliği (İhracat: 2006/12), consolidated, amendments to RG 17/4/2026,
https://www.mevzuat.gov.tr/File/GeneratePdf?mevzuatNo=10868&mevzuatTur=Teblig&mevzuatTertip=5 (read 2026-12-17).
Ministry brochure (older; its one-month closing period for the customs-issued permit has been replaced by three
months in the Communiqué, so the Communiqué governs):
https://ggm.ticaret.gov.tr/data/5dedfe4d13b876e93804ba65/b35a2eb924c6553e3799b501dff928e7.pdf (read 2026-12-17).

- What the authorisation commits to: duty-free (or guaranteed) import of inputs against an export commitment of
  the processed product. The commitment is closed when the exports are shown to cover the inputs (Art. 38(2)).
- Authorisation period (Art. 20): at most 12 months by sector; ship-building, complete plants and defence items
  may run for the project length. It starts on the authorisation date and ends on the last day of the month in
  which it expires, extensions included.
- Extensions, in outline (Arts. 21-24): a request goes in electronically within three months after the period
  ends; the grounds include 3 months from the first import, extra time on proven performance (an export
  commitment fulfilled by at least 25 %, up to half the original period), and justified or force-majeure causes.
  Late requests are not considered (Art. 21(2)). Exact limits move by amendment: `[TO CONFIRM]` against the
  consolidated text each time the pack is updated.
- Closing: the holder submits the closing information and documents within three months after the period ends,
  for both the Ministry-issued authorisation (belge, to the regional directorate) and the customs-issued permit
  (izin, to the customs office) (Art. 37). Missing items get one month to be completed; then the commitment is
  closed on what is there (Art. 38(1)).
- Closing document list: it is in Annex 3 and 4 of the Communiqué, which are not in the extracted text.
  Tried: mevzuat PDF, ministry brochure, one search. `[TO CONFIRM]` the exact list; the pack says "the documents
  listed in the Communiqué's annexes".
- Scheme entry text (Caravan's words, for `incentives`): "Inward processing (DİİB): inputs imported duty-free or
  against a guarantee, for an export commitment of the processed product by the end of the authorisation. File the
  closing documents within three months of the end date. Check the current Communiqué for extensions."
  kind: `inward_processing`.

## 4. CISG status (Step 4)

Source: UNCITRAL status page for the United Nations Convention on Contracts for the International Sale of Goods
(Vienna, 1980), https://uncitral.un.org/en/texts/salegoods/conventions/sale_of_goods/cisg/status (read
2026-12-17; page lists 97 parties).

| State | Accession | In force | Declarations |
|---|---|---|---|
| Türkiye | 7 July 2010 | 1 August 2011 | none marked on the page (no note letter) |
| Uzbekistan | 27 November 1996 | 1 December 1997 | none marked on the page (no note letter) |

Both are contracting states, so `cisg: true` for both packs (source: this page). Whether a given contract is
excluded is the contract's own flag (Task 25), not a pack fact.

## 5. ISBP edition (Step 5)

- "International Standard Banking Practice (ISBP) for the Examination of Documents under UCP 600", ICC
  Publication No. **821** (ordering code P821E), **2023 edition**, replaces ISBP 745. Source: ICC product page,
  https://2go.iccwbo.org/international-standard-banking-practice-isbp-1.html (read 2026-12-17).
- Still current: ICC Digital Library item "ICC Banking Commission 2026-27 Action Plan", Aug 2026, says the
  Commission chose no formal revision and plans education around ISBP 821 instead:
  https://library.iccwbo.org/content/tfb/news/dcwn_04August202695948.htm (read 2026-12-17).
- For `data/lc_articles.json`: name "ISBP 821 (2023)", cite by paragraph number with Caravan's own words only.

## 6. Equipment (Step 6)

Carrier pages, read 2026-12-17. Internal dimensions in mm, payload in kg.

| Type | ONE | Maersk | Caravan value (the smaller of the two) |
|---|---|---|---|
| 20' dry | 5,898 x 2,350 x 2,390; payload 28,330; tare 2,150; 33.1 m3 | 5,896 x 2,350 x 2,393; payload 28,200; tare 2,280; 33 m3 | 5,896 x 2,350 x 2,390; payload 28,200 |
| 40' dry | 12,032 x 2,350 x 2,390; payload 26,840; tare 3,640; 67.6 m3 | 12,032 x 2,350 x 2,393; payload 28,800; tare 3,700; 67 m3 | 12,032 x 2,350 x 2,390; payload 26,840 |
| 40' high cube | 12,032 x 2,350 x 2,695; payload 28,800; tare 3,700; 76.2 m3 | 12,032 x 2,350 x 2,697; payload 28,620; tare 3,880; 76 m3 | 12,032 x 2,350 x 2,695; payload 28,620 |

- ONE: https://www.one-line.com/en/standard-page/dry-containers
- Maersk: https://www.maersk.com/~/media_sc9/maersk/local-information/files/africa/south-africa/important-information/container-type-and-sizes/dry-equipment-specifications-updated.pdf
- Carrier values differ by container series; the pack takes the smaller figure so a plan never overstates room.
  Carrier pages say dimensions are nominal.
- 13.6 m trailer: one carrier page read, P&O Ferrymasters (https://www.poferrymasters.com/transportation-solutions/operating-equipment/euroliners):
  internal 13.62 m x 2.48 m x 2.65 m (front) to 2.75 m (rear door); 33 euro pallets; tare 6,880-7,100 kg; design
  gross 39,000-41,000 kg. A second source (DHL Freight equipment sheet, 13.62 x 2.48 loading length and width,
  seen in a search extract; the PDF fetch timed out twice) was not read: `[TO CONFIRM]` second source. The EU
  rule on maximum loading length (Directive 96/53/EC, Annex I) could not be opened: EUR-Lex returned empty pages
  to a script and a search extract did not show the 13.60 m figure. Value for the plan: keep **13,600 x 2,450 mm**
  (G8), which is below the 13.62 x 2.48 seen, so it is safe. Height 2,650 mm (lowest quoted). **Payload:
  `[TO CONFIRM]`** (a legal limit depends on the country and axle set; store `null`).

## 7. UZ marking rule for HS chapter 63 imports (Step 7)

Source: Cabinet of Ministers Resolution of 11 May 2016 No. 148, General Technical Regulation on the Safety of
Light-Industry Products, as amended (para. 2 amended by Resolution No. 353 of 30 June 2026), Russian text on
lex.uz, https://lex.uz/docs/2953348 (read 2026-12-17).

- Marking must be accurate, legible and open to inspection (para. 25). Required particulars (para. 27): product
  name; country of origin; maker or seller (or authorised person) and legal address; fibre composition; trade mark
  if any; guarantee terms if needed; date of manufacture; batch number if needed; eco-safety mark if needed; care
  symbols. Textile pieces and made-up goods add finish and piece mass where relevant (para. 29).
- Language: marking and information must be in the state language (para. 31, Uzbek). For imported products the
  country of origin, maker name and legal address may be written in Latin letters (para. 32).
- Scope doubt: the regulation's scope list (para. 1) names yarn, woven and knitted fabrics including towelling,
  sewn textile articles, hosiery, carpets, headwear and textile haberdashery. It does not name "made-up
  textile articles" (HS 63) by that label. `[TO CONFIRM]` with the certification body or customs whether bed
  linen and towels sit in "sewn textile articles"; tried: the regulation's scope and definitions.
- Conformity assessment or certificate for imports: not read. `[TO CONFIRM]`.
- Decision for Task 29: record one UZ row for HS chapter 63 (marking in the state language; Latin letters allowed
  for origin, maker and address; composition, care symbols) with status `to_confirm` because of the scope doubt.
  Plan spec conflict 6 therefore applies: the "nothing recorded in the UZ pack" case uses HS 850440.

## 8. TR export control (Step 7b)

- Source: Ministry of Trade, General Directorate of Customs, "Strategic Trade Controls Information Sheet",
  https://ggm.ticaret.gov.tr/data/5dedfe4d13b876e93804ba65/6561a60c02d97a2d891a7f1280cbab79.pdf (read
  2026-12-17).
- What it says (paraphrased): Türkiye applies strategic trade controls under UN Security Council resolutions and
  treaties, and by taking part in the multilateral regimes (Nuclear Suppliers Group, Australia Group, Missile
  Technology Control Regime, Wassenaar Arrangement). A trader must first obtain a licence or permit from the
  licensing authority for the kind of goods (military, dual-use, nuclear, chemical precursors, pathogens, and so on).
  Customs administrations enforce this at the border. When an item is suspected to be strategic, the General
  Directorate of Customs asks the Ministry of Foreign Affairs and the competent authority for an assessment.
  Destination, end use and end user are the assessment criteria.
- For the pack's `export_control`: authority = "the licensing authority for the kind of goods; customs enforce
  at the border" with this link. The sheet's diagram of which agency licenses which goods did not extract.
- **Catch-all wording and the named dual-use licensing office: `[TO CONFIRM]`.** Tried: the sheet above, two
  searches on ticaret.gov.tr and mevzuat.gov.tr (one mevzuat PDF returned no text). The pack text says "check
  the licensing authority for your goods; nothing is inferred from silence".

## Decisions

**First line: G3's TR figure holds.** The basis is `export_date` (declaration closing day, section 1), so
2027-06-13 and the warning from 2027-05-14 stand; no owner re-approval is needed (C26).

For **Task 17b** (TR pack, `packs/tr/pack.json` and `texts.json`):
- `export_proceeds_deadline`: `value` "180", `counted_from` `export_date`, source Tebliğ 2018-32/48 Art. 3 and
  the Central Bank circular Art. 3(1)(e); text notes the 90-days-after-term rule for contracts over 180 days and the
  other special cases are not modelled. Not `to_confirm`.
- `vat_refund`: checklist (6 items, section 2), period "end of the second calendar year after the period of the
  export", no general ceiling percent (the 10 % route is optional, put it in text), conversion rule: Central Bank
  buying rate of the declaration's closing day. Not `to_confirm` except refunds beyond goods exports.
- `incentives`: one scheme `inward_processing`, text from section 3; add `to_confirm` for the closing document
  list and extension limits.
- `cisg`: `true` (accession 2010-07-07, in force 2011-08-01).
- `export_control`: authority text and link from section 8; catch-all text `to_confirm`.

For **Task 17b** (UZ pack, `packs/uz/pack.json`): `cisg` `true` (accession 1996-11-27, in force 1997-12-01). No
other UZ facts were requested or found.

For **Task 21**: `counted_from` for TR is `export_date`; the start event is the status-log `export_cleared`, entered
as the declaration's closing day.

For **Task 23a**: ISBP is ICC Publication 821 (2023 edition), still current as of the Aug 2026 ICC Banking
Commission action plan.

For **Task 26** (`data/equipment.json`), all in mm and kg, smaller carrier value:
- 20' dry: inner 5,896 x 2,350 x 2,390, payload 28,200;
- 40' dry: inner 12,032 x 2,350 x 2,390, payload 26,840;
- 40' high cube: inner 12,032 x 2,350 x 2,695, payload 28,620;
- 13.6 m trailer: inner 13,600 x 2,450 x 2,650, payload `null` ([TO CONFIRM]).
  Sources and read date per section 6; keep the "second source for the trailer" open item in the file's notes.

For **Task 29**: one UZ requirements row for HS chapter 63 (marking in the state language, Latin letters allowed for
origin, maker and address, composition and care symbols), status `to_confirm` for scope; source
https://lex.uz/docs/2953348, read 2026-12-17. G11's "nothing recorded" case uses HS 850440 (spec conflict 6).

## Open `[TO CONFIRM]` list

1. DİİB closing document list and exact extension limits (Annexes 3 and 4 of the Communiqué).
2. Refunds beyond goods exports (export-registered sales, services).
3. TR export-control catch-all wording and the named dual-use licensing office.
4. Trailer payload, and a second source for trailer size (DHL sheet seen only in a search extract); EU Directive
   96/53/EC loading length.
5. UZ: whether chapter 63 made-ups are inside the light-industry regulation, and any import conformity certificate.
