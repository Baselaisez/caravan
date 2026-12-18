# Changelog

All notable changes to Caravan. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

Country-neutral engine and the export desk's second half (Plan 4B), then sourcing and logistics (Plan 4).

### Changed (name)

- Renamed from Kervan to Caravan (2026-12-18), so the name reads the same worldwide: the plugin, the marketplace,
  the Python package, the CLI, the data folder (`caravan-data`), the environment variables (`CARAVAN_EU_TOKEN`,
  `CARAVAN_DENYLIST`) and the banner's wordmark. The clean-data scan still reads the old `KERVAN_DENYLIST` when
  `CARAVAN_DENYLIST` is not set.

### Fixed

- Plugin directory (2026-12-18): the eval cases moved from `plugins/caravan/evals/` to `evals/` and the demo
  `products.csv` to `docs/samples/`, since the directory's first validation refused both inside the plugin folder
  (an eval grader key and a CSV file). `tests/test_directory_ready.py` keeps them out.
- Python 3.9 (2026-12-18): the first public CI run failed on Python 3.9 with 24 errors from calls that need 3.10
  (`Path.write_text(newline=...)` and one-argument `traceback.format_exception` in the tests; the downloader closed
  an HTTP error reply that had no body). All fixed; `tests/test_py39_compat.py` now catches those calls.

### Added (Plan 4B)

- Six skills, `pack-builder`, `correspondence`, `getting-paid`, `deal-desk`, `rules-check` and `state-refunds`
  (sixteen in all), with Turkish trigger phrases such as "yeni ülke paketi", "ödeme hatırlatması yaz",
  "akreditif kontrol", "fiyat geçmişi", "ihracat kontrolü" and "DİİB taahhüdü ne durumda".
- Pack format v2: `pack new` makes a pack skeleton in the user's own data folder, `pack status` lists what a pack
  still has to confirm, and any entry may carry `"status": "to_confirm"`, shown with `[TO CONFIRM]` and a warning.
  The engine no longer assumes a country: Türkiye and Uzbekistan are example packs.
- Correspondence: `draft facts` builds the figures and dates of a letter, `draft check` refuses a figure that is
  not the block's, a missing `DRAFT — NOT SENT` mark and a confidential name or price. Nothing is sent.
- Getting paid: payment terms and payments per invoice (`pay terms`, `pay documents`, `pay record`, `pay status`)
  with ageing, exchange-rate exposure and the export-proceeds deadline the origin pack records; a letter-of-credit
  pre-check (`lc record`, `lc check`) whose strongest words are "no discrepancy found in the checks Caravan ran".
- Deal desk: `deal page` and `deal pipeline`, and `history show` for price and margin history (internal only).
- Rules check: the rule of origin an agreement of the destination pack records (`origin bom`, `origin check`), the
  product requirements the destination pack records (`requirements show`) and a first-pass screen against a
  dual-use list the user imports (`controls import`, `controls status`, `controls screen`).
- State refunds: purchase VAT log and the data for a VAT refund file (`refund purchase`, `refund prefill`,
  `refund build`), and incentive or inward-processing commitments tracked against the user's own exports
  (`commit add`, `commit link`, `commit import`, `commit status`).
- `logistics`: a load plan (`load plan`) with pallets, CBM, gross weight and the fit per equipment.
- `export-documents`: a sales-contract draft for legal review (`contract build`), built from an issued proforma,
  with the governing law and disputes left blank unless the user gives their own wording.
- Fourteen eval cases for the new and extended skills, parse-checked only.

### Not done (Plan 4B)

- Caravan files, pays and collects nothing, and presents nothing to a bank. It does not import a ledger, decide
  origin or a contract's governing law, or print documents beyond English, Turkish and Russian.

### Added (Plan 4)


### Added

- Two skills, `sourcing` and `logistics` (ten in all), with Turkish trigger phrases such as "fiyat iste",
  "navlun teklifi al" and "sevkiyat nerede".
- Price requests to suppliers and freight requests to forwarders, as A4 HTML and Excel with their own number
  series (`rfq_prefix`, `freight_prefix`; the four prefixes must differ). A request never names the buyer or a
  sale price.
- Supplier replies recorded as canonical decimal strings, compared per line on one basis (currency, VAT, haulage,
  minimum order, lead time, validity) with a recommendation; forwarder replies compared on the five transport cost
  items. Caravan recommends and never awards: only the user's choice is recorded, and it feeds the landed cost and
  the quotation unchanged.
- A shipment folder per deal, contacts for suppliers and forwarders, booking data, an append-only status log, and
  CMR, bill-of-lading and certificate-of-origin application data, cross-checked against the invoice and the
  packing list.
- `origin_documents` in country packs (the certificate of origin, its issuer, how to apply, and preferential
  proofs by agreement). A preferential proof is offered only where the packs of both countries name the agreement.
- Six eval cases, parse-checked only.

### Changed

- Brand: new mark, a pixel camel (a Bactrian camel in square cells, "a digital view of a traditional caravan"),
  replacing the caravanserai gate in the mark, small mark, banner, plugin icon and social preview.

### Not done

- Caravan does not book, send or issue anything: the booking, CMR, bill-of-lading and origin sheets are data for the
  person who does.

## [0.1.0] - unreleased

The first version: the deal chain from market research to the proforma.

### Added

- Eight skills: `setup`, `hs-code`, `landed-cost`, `quotation`, `export-documents`, `market-research`,
  `buyer-check` and `feasibility`, with Turkish trigger phrases.
- A Python engine (standard library only) behind every number and document: money in whole minor units, number
  reading with the 1000× trap caught, Incoterms 2020 rules with a warning for sea-only rules at inland places,
  and amounts in words in English, Turkish and Russian.
- Documents: proforma, commercial invoice (checked against the legal e-invoice), invoice data sheet, packing list
  and quotation, as print-ready A4 HTML and Excel. Each is read back by the engine and compared with its input
  before handover. A draft takes no number; a final document takes the next number, and a revision keeps it
  with "Rev. n".
- HS code candidates, the national code list built from the user's own official file, past classifications and
  the EU Common High Priority List warning.
- Landed cost from EXW to the buyer's door, with sourced and dated duty, excise, VAT and fees; exchange rates from
  the TCMB, the Central Bank of Uzbekistan and the ECB; WITS tariffs when there is no country pack.
- Market screen from UN Comtrade (size, growth, shares, concentration, unit prices, mirror check, score) and a
  market report.
- Buyer check: the UN, OFAC SDN, EU (with the user's own token) and UK sanctions lists searched on the user's
  computer, the GLEIF LEI register, the user's own MASAK check, and a buyer report whose verdict the engine caps.
- Feasibility: three scenarios, the price worked back from the buyer's prices, five gates, a go / conditional /
  no-go verdict and a pilot lot.
- Country packs `tr` (origin) and `uz` (destination), each row sourced and dated.
- Brand: the caravanserai-gate mark, banner, plugin icon and social preview.
- README in English and Turkish, sample documents from the fictional demo company, `CONTRIBUTING.md`,
  `SECURITY.md`, issue templates, a CI workflow and a release check.
