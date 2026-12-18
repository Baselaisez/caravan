# Plan 4 research: CMR, shipping instructions, certificates of origin

Read on 2026-12-13, public pages only (web search extracts and page text; nothing downloaded, no accounts).
Paraphrased; no ICC, WCO or form-layout text copied. Anything not settled is `[TO CONFIRM]`.
Facts here feed Task 13 (sheets) and the TR pack. They are not legal advice.

## 1. CMR consignment note (road)

Source: CMR Convention, consolidated text, https://jus.uio.no/english/services/library/treaties/07/7-02/cmr-consolidated.html
(read 2026-12-13). IRU FAQ (search extract, not opened): the Convention prescribes no form, only the content.

Art. 6(1), always required (paraphrased, lettering as in the Convention):
(a) date and place the note is made out; (b) sender name and address; (c) carrier name and address;
(d) place and date of taking over, and place designated for delivery; (e) consignee name and address;
(f) common description of the goods and method of packing (dangerous goods: their recognised description);
(g) number of packages, their marks and numbers; (h) gross weight or other quantity; (i) charges relating to the
carriage; (j) instructions for customs and other formalities; (k) statement that the carriage is subject to the
Convention despite any contrary clause.
Art. 6(2), only where applicable: no-transhipment statement, charges the sender takes on, cash on delivery,
declared value, sender's insurance instructions, agreed time limit, list of documents handed to the carrier
(from search extracts of art. 6(2); wording not re-read in full: `[TO CONFIRM]` before quoting).
Art. 6(3): the parties may add any other useful particulars.
Art. 5: three originals signed by sender and carrier. Art. 7(1): the sender answers for errors in (b), (d)-(h), (j).
Art. 11: sender attaches the customs documents or makes them available to the carrier.

Box numbers: the Convention text has no box numbers; it names particulars only. Numbered boxes belong to the
customary printed forms, not the Convention. Caravan therefore names fields and does not number them (decided;
the addendum's open point can close, though a printed-form match remains the user's check).
Not captured by the addendum list: carrier, place/date made out, packing method, other charges, Convention
statement, special agreements.

## 2. Bill of lading shipping instructions (sea)

Carrier public guides used. For each, facts were seen in a search extract on 2026-12-13; the page was not opened:
- Maersk (seen in search extract, page not opened; fetches timed out): https://www.maersk.com/support/faqs/party-step-shipping-instructions (parties: shipper and consignee
  mandatory; first and additional notify party optional, but a notify party is required when the consignee is
  "to order"); https://www.maersk.com/support/faqs/2021/10/13/mandatory-information-shipping-instructions
  (shipment number, container number, total packages, package type, gross weight, payment terms, cargo
  description, shipper and consignee name and address, local customs extras);
  https://www.maersk.com/support/faqs/included-in-a-bill-of-lading (adds ports of loading and discharge, volume,
  bill type); document step: waybill or bill of lading chosen first, release instructions only for a bill of lading.
- Hapag-Lloyd (seen in search extract, page not opened; fetch returned 403): https://www.hapag-lloyd.com/en/online-business/olb-user-guide/documents/shipping-instructions-user-guide.html
  Facts: shipper and consignee with tax ID, notify
  party (optional on a straight bill; on an order bill it should be the real consignee), container and seal
  numbers if known, commodity description, bill type (waybill or original), payment terms stated clearly; HS code
  is only "preferable" on some country sheets; buyer and seller data mandatory for EU-bound cargo (ICS2).
Not found in either guide: number of originals, prepaid/collect wording. Both are normal shipping-instruction
items, so they stay on the list, flagged `[TO CONFIRM]` against a carrier form when Task 13 is checked.

## 3. Türkiye: general certificate of origin

- A general certificate (menşe şahadetnamesi) proves non-preferential origin; it is not mandatory for export and
  is issued when the importing country asks. It gives no tariff reduction. A supplier declaration does not
  replace it. Source: Ministry of Trade FAQ, https://ticaret.gov.tr/gumruk-islemleri/sikca-sorulan-sorular/ticari/mense
  (read 2026-12-13).
- Issuer: the chambers (chamber of commerce / industry) check and approve; certificates are printed forms
  distributed to chambers through the unions (TOBB, TİM, TESK) under Customs Communiqué 149
  (https://www.alomaliye.com/2018/05/23/gumruk-tebligi-gumruk-islemleri-149/, search extract).
- System: MEDOS (origin and circulation documents automation). Electronic approval and visa since 24 April 2018
  covers the preferential and circulation documents (EUR.1, A.TR) (https://ticaret.gov.tr/duyurular/mense-ispat-ve-dolasim-belgelerinin-elektronik-ortamda-onaylanmasi-ve-vize-edilmesi-projesi,
  search extract). The general certificate went electronic on 8 April 2020 per TOBB's chambers letter, which says
  electronic and manual routes ran side by side then, with QR and verification codes on electronic ones
  (https://files.igmd.org.tr/doc/4042020-135016_mense-sahadetnamesi-elektronik-ortamda-duzenlenmesipdf.pdf,
  search extract, 2020 document: whether manual issue still exists is `[TO CONFIRM]`).
- Registration: exporter or customs consultant registers with the chamber/TOBB (one chamber page said by email
  with company name, tax number, representative). Exact current document list and fees: `[TO CONFIRM]`.
- Preferential proofs (Ministry FAQ above, Ministry notes via search): EUR.1 proves preferential origin (exporter
  fills, chamber checks, customs visas); invoice declaration is an alternative proof; A.TR shows free circulation
  (EU customs union), not origin; Form A is for GSP-type preferences. Which applies depends on the agreement and
  the destination. For Uzbekistan no Türkiye-Uzbekistan preferential proof was found: `[TO CONFIRM]`.

## 4. Uzbekistan: certificate of origin on import

- US trade.gov commercial guide (https://www.trade.gov/country-commercial-guides/uzbekistan-import-requirements-and-documentation,
  read 2026-12-13): a certificate of origin is supplied at the interested party's discretion and where
  Uzbekistan's international treaties require one. So not a standing lodging requirement at the standard rate;
  the proof for a treaty preference (CIS free trade rules, https://gov.uz/en/miit/sections/view/12775).
- Repo UZ pack, `plugins/caravan/packs/uz/rules/import.md` (checked 2026-12-12): goods without proof of origin
  may pay extra duty under Customs Code Art. 300-1 (https://lex.uz/docs/2876354); from 28.02.2026 this covers
  goods without a certificate of origin (law ZRU-1097). So the certificate is not mandatory to lodge at the
  standard rate, but its absence can trigger the extra duty. Türkiye has most-favoured-nation treatment, so the
  extra duty is about missing proof, not the origin itself. Caravan does not model the extra duty.
- Daryo, 2026-09-03 (news item, official text NOT checked): a certificate filed later can restore treatment,
  within one year of acceptance and duty payment for free-trade or most-favoured-nation treatment, three years
  for preferences (https://daryo.uz/en/2026/09/03/uzbekistan-to-cut-single-customs-payment-rate-to-20-from-2027/).
- Exact Art. 300-1 text and the late-filing rule against lex.uz: `[TO CONFIRM]`.

## Decisions

### CMR field list (road), field keys

`required` blocks the sheet if missing; `optional` does not. Cross-check = must agree with the commercial
invoice (INV) or packing list (PL) per addendum section 6.10: a differing figure blocks, other text warns.

| key | meaning | flag | cross-check |
|---|---|---|---|
| `made_out_place` | place the note is made out | required | none |
| `made_out_date` | date made out | required | none |
| `sender_name` | sender name | required | INV exporter (warn) |
| `sender_address` | sender address | required | INV exporter (warn) |
| `carrier_name` | carrier name (blank until booked) | optional | none |
| `carrier_address` | carrier address | optional | none |
| `consignee_name` | consignee name | required | INV consignee (blocks) |
| `consignee_address` | consignee address | required | INV consignee (blocks) |
| `taking_over_place` | place of taking over | required | none |
| `taking_over_date` | date of taking over | required | none |
| `delivery_place` | place designated for delivery | required | none |
| `documents_attached` | documents handed to the carrier | optional | none |
| `marks_numbers` | package marks and numbers | required | PL (warn) |
| `package_count` | number of packages | required | PL (blocks) |
| `package_kind` | kind of packages, packing method | required | PL (warn) |
| `goods_description` | common description of the goods | required | INV (warn) |
| `hs_codes` | HS code per line (strings) | required | INV (blocks) |
| `gross_kg` | gross weight | required | PL (blocks) |
| `volume_m3` | volume, cubic metres | optional | PL (warn) |
| `sender_instructions` | customs and other formality instructions | optional | none |
| `carriage_charges_payer` | who pays the carriage, from the Incoterms rule | required | INV terms (warn) |
| `convention_statement` | fixed text: carriage subject to the CMR Convention | required (fixed text) | none |
| `special_agreements` | no transhipment, time limit, cash on delivery, declared value (art. 6(2)) | optional | none |

Fields are named, not numbered. `carrier_*` is required by the Convention but cannot be known before booking:
optional on the data sheet, marked "carrier fills".

### Bill-of-lading shipping-instruction field list (sea), field keys

| key | meaning | flag | cross-check |
|---|---|---|---|
| `bill_type` | bill of lading or sea waybill | required | none |
| `shipper_name` | shipper name | required | INV exporter (warn) |
| `shipper_address` | shipper address | required | INV exporter (warn) |
| `shipper_tax_id` | shipper tax ID | optional | none |
| `consignee_mode` | named, "to order" or "to order of shipper" | required | none |
| `consignee_name` | consignee name (when named) | required | INV consignee (blocks) |
| `consignee_address` | consignee address (when named) | required | INV consignee (blocks) |
| `consignee_tax_id` | consignee tax ID | optional | none |
| `notify_name` | notify party name | optional (required when `consignee_mode` is "to order") | none |
| `notify_address` | notify party address | optional (same rule) | none |
| `place_of_receipt` | place of receipt | optional | none |
| `port_of_loading` | port of loading | required | none |
| `port_of_discharge` | port of discharge | required | none |
| `place_of_delivery` | place of delivery | optional | none |
| `vessel_voyage` | vessel and voyage, filled after booking | optional | none |
| `container_numbers` | container numbers, if known | optional | none |
| `seal_numbers` | seal numbers, if known | optional | none |
| `marks_numbers` | marks and numbers | required | PL (warn) |
| `package_count` | number of packages | required | PL (blocks) |
| `package_kind` | kind of packages | required | PL (warn) |
| `goods_description` | cargo description | required | INV (warn) |
| `hs_codes` | HS code per line (strings) | required | INV (blocks) |
| `gross_kg` | gross weight | required | PL (blocks) |
| `volume_cbm` | volume, CBM | optional | PL (warn) |
| `freight_terms` | freight prepaid or collect | required | INV terms (warn) |
| `originals_count` | number of original bills | optional | none |

`freight_terms` and `originals_count` stay `[TO CONFIRM]` against a carrier form.

### TR `origin_documents` entry (for `packs/tr/pack.json`, Task 13)

```json
"origin_documents": [
  {
    "document": "Menşe Şahadetnamesi (general certificate of origin)",
    "kind": "non-preferential",
    "issuer": "Chamber of commerce or industry, through MEDOS, the electronic system run with TOBB (general certificate electronic since 8 April 2020)",
    "how_to_apply": "Exporter or customs consultant registers with the chamber and applies in MEDOS; the chamber checks and approves. Not mandatory for export: asked for by the importing country. Does not give a tariff reduction. Current document list and fees: [TO CONFIRM] with your chamber.",
    "preferential_proofs": "EUR.1 and invoice declaration prove preferential origin; A.TR shows free circulation in the EU customs union, not origin; Form A is for GSP preferences. Named only where an agreement applies. None found for Uzbekistan: [TO CONFIRM].",
    "source": "https://ticaret.gov.tr/gumruk-islemleri/sikca-sorulan-sorular/ticari/mense",
    "checked_on": "2026-12-13"
  }
]
```

### UZ answer

Not mandatory to lodge at the standard rate, but missing proof of origin can trigger Customs Code Art. 300-1
extra duty (from 28.02.2026 this covers goods without a certificate of origin, law ZRU-1097; source: the UZ
pack `rules/import.md`, https://lex.uz/docs/2876354, plus the trade.gov guide). For a preferential rate (for
example CIS free trade) the certificate is the proof. A late filing may restore treatment (Daryo, 2026-09,
unchecked news item). So the sheet advises keeping the certificate with the goods. Confirm against lex.uz:
`[TO CONFIRM]`.
