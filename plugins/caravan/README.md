# Caravan

Caravan is the export desk for Claude: it helps an exporter go from market research to the proforma, with a small
engine that does every number and document so the totals add up. Conversation follows your language (the examples
are in English and Turkish); the numbers, the sources and the dates come from the engine, never from Claude's memory.

## Who it is for, and where it works

For exporters in any country: export traders and export specialists.

- **Any exporter, any country pair:** the market screen (UN Comtrade and WITS, 192 of the 193 UN member states
  by ISO code, Monaco within France as FR; other areas by Comtrade numeric code, Comtrade only), the buyer check against the UN, OFAC SDN, EU
  and UK lists, HS code help (the national code needs a country pack), export documents (proforma, commercial
  invoice, invoice data sheet, packing list and quotation, printed in English, Turkish or Russian, with an IBAN
  or with an account number, SWIFT/BIC and routing code), and the landed cost and quotation in a generic mode
  when there is no pack for the destination.
- **Example packs built in today:** the Türkiye origin pack (`tr`) and the Uzbekistan destination pack (`uz`), and
  the TCMB, CBU and ECB exchange rates. The engine is country-neutral; the `pack-builder` skill builds a pack for
  your own country.
- **Your own country:** a pack is a folder of data files with a source and a date on every row; the format is in
  `packs/FORMAT.md`, and the repository's CONTRIBUTING.md explains how to add one. Pack contributions are welcome.
- **Sourcing and logistics:** price requests to suppliers and a per-line comparison of their answers; freight
  requests to forwarders and a comparison; booking data, a status log, and the data for the CMR, the bill of
  lading and the certificate of origin application. Caravan builds the sheets and records your choices; you send
  them and you decide.
- **Not built yet** (planned, not promised, no dates): more country packs.

## Install

In Claude Code 2.1.275 or later (the version `claude plugin validate` names for the one-step form), install in one
step:

```
/plugin install caravan --marketplace Baselaisez/caravan
```

The same in two steps, if you prefer to add the marketplace first:

```
/plugin marketplace add Baselaisez/caravan
/plugin install caravan@caravan
```

Python 3.9 or newer is needed for the engine; the `setup` skill finds it for you.

## The sixteen skills

Ask in your own words; the Turkish phrases below also work.

| Skill | You say | What it runs | What it reads | What leaves your computer |
|---|---|---|---|---|
| `setup` | "Caravan'ı kur", "ürün listemi yükle" | `env`, `profile-check`, `import-products` | the Excel or CSV you point to | nothing |
| `hs-code` | "GTİP bul" | `hs suggest`, `hs check`, `hs record`, `pack build-codes` | the pack's code list, your past classifications | nothing |
| `landed-cost` | "maliyet hesapla" | `cost landed`, `cost cbm`, `cost chargeable`, `fx fetch`, `tariff wits` | the destination pack, your input file | exchange rates: a plain download of a public file; `tariff wits` (only if there is no pack and you agree): two country codes and an HS-6 code to WITS |
| `quotation` | "teklif hazırla" | `cost quote`, `doc` | your landed-cost input, your profile | nothing |
| `export-documents` | "proforma hazırla", "satış sözleşmesi taslağı" | `doc`, `contract build` | your profile, products and inputs | nothing |
| `market-research` | "pazar araştırması yap" | `market fetch`, `market import`, `market screen`, `report market`, `tariff wits` | the Comtrade files it saved | the importing country, the HS code, the years and, with `--origin`, the origin country to UN Comtrade (your key, if you have one, only as a request header); with `tariff wits`, two country codes and an HS-6 code to WITS |
| `buyer-check` | "alıcıyı kontrol et" | `lists fetch`, `lists import`, `lists status`, `buyer screen`, `buyer lei`, `buyer national`, `buyer report` | the sanctions-list indexes on your computer, your national-list records (the lists come from your country's origin pack; with no pack you name the list yourself; a possible match on any list counts), the findings file | the public list files are downloaded whole, and the buyer's name is **never** sent to a list owner. With your OK, `buyer lei` sends the company name and country to api.gleif.org, and the web search receives the public name and country |
| `feasibility` | "fizibilite yaz" | `feasibility build`, `report render` | the market screen, landed-cost input, buyer report, buyer prices and pilot input you point to | nothing |
| `sourcing` | "fiyat iste", "tedarikçi teklifi karşılaştır" | `shipment new`, `contacts`, `rfq build`, `rfq record`, `rfq haulage`, `rfq compare`, `rfq award` | your landed-cost input, the replies you give it, a saved rate table | nothing |
| `logistics` | "navlun teklifi al", "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi", "konşimento bilgisi", "menşe şahadetnamesi başvurusu" | `freight request`, `freight record`, `freight other`, `freight place`, `freight compare`, `freight award`, `shipment booking`, `shipment log`, `shipment cmr`, `shipment bl`, `shipment origin`, `load plan` | the shipment folder, the replies you give it, your packing list and invoice, the country packs | nothing |
| `pack-builder` | "add a pack for Kenya", "yeni ülke paketi" | `pack new`, `pack check`, `pack status`, `pack build-codes`, `fx import-csv` | your own `caravan-data/packs/<cc>/`, the official files you point to | nothing |
| `correspondence` | "ödeme hatırlatması yaz", "write the payment reminder in Russian" | `draft facts`, `draft check` | the shipment's records and documents | nothing |
| `getting-paid` | "kim borçlu", "akreditif kontrol", "who owes me" | `pay terms`, `pay documents`, `pay record`, `pay status`, `lc record`, `lc check` | the linked commercial invoice, your payment records, a saved rate table | nothing |
| `deal-desk` | "show deal 7", "her şey nerede", "fiyat geçmişi" | `deal page`, `deal pipeline`, `history show` | the shipment's records and checks | nothing |
| `rules-check` | "menşe kuralı", "ihracat kontrolü", "what must the label say?" | `origin bom`, `origin check`, `requirements show`, `controls import`, `controls status`, `controls screen` | the destination pack, your bill of materials, the control list you import | nothing |
| `state-refunds` | "KDV iadesi dosyası", "DİİB taahhüdü ne durumda" | `refund purchase`, `refund prefill`, `refund build`, `commit add`, `commit link`, `commit import`, `commit status` | the origin pack, your purchase and commitment records, the linked commercial invoices | nothing |

Caravan sends no email or message for you and never contacts a buyer. What it writes, it writes to your files.

## What it runs

Python scripts in `scripts/`, standard library only. Nothing is installed and nothing runs in the background.

## What it reads

Only the files you point it at, its own working folder `caravan-data/`, and the country packs in `packs/` (and in
`caravan-data/packs/`, if you add your own).

## What it writes

Files in `caravan-data/` and the documents you ask for. It does not change your source files. The folders and files
in `caravan-data/`:

- `company.json`, `products.json`, `counters.json`: your profile, your product list and the document numbers.
- `drafts/` and `documents/`: the inputs and the documents you build, quotations included.
- `fetches/`: the exchange-rate and UN Comtrade files as downloaded, each with a `.meta.json`.
- `rates/`: the rate tables Caravan made from those files, with their source, date and rate type.
- `lists/`: the sanctions-list indexes Caravan builds (kept 24 hours). A list file you download yourself stays
  where you saved it; Caravan keeps only its index.
- `buyers/`: per buyer, the screen, the LEI result, your dated national-list checks (`national.json`; an older `masak.json` is still read).
- `reports/`: the market, buyer and feasibility reports (JSON, Markdown and HTML). The market report ends "Trend
  figures, not a forecast of your sales"; the buyer and feasibility reports end "Not legal or tax advice".
- `packs/`: country packs you add yourself, and the national code list built from an official file you give it.
- `workings/`: the internal price workings of a quotation, and the supplier and freight comparison and award
  sheets. They are for you, not for the buyer or the suppliers.
- `contacts.json`: your suppliers and forwarders.
- `shipments/<id>/`: one folder per deal: the shipment, its landed-cost input, the requests and replies, the
  status log, and `sheets/` with the price and freight requests and the booking, CMR, bill-of-lading and origin
  data sheets, which carry your brand only. A price or freight request never names the buyer or a sale price.
- `classifications.json`: the HS codes you confirmed, with the product description you gave.

## What it sends

Nothing about your business or your prices. Caravan has no server of its own. Every lookup goes from your computer
to the public source, over https with certificate checks, and only when you ask for it. The table lists each
source, what it is used for and what the request carries.

| Used by | Source | Key | What the request carries, and the limits that matter |
|---|---|---|---|
| landed-cost, all | TCMB, Central Bank of Uzbekistan, ECB (exchange rates) | none | a fixed client name (`caravan-fx`) only |
| market-research | UN Comtrade (`comtradeapi.un.org`) | none; a free key is optional | the importing country, the origin country (for the mirror check), the HS code and the year; no key: 500 records per call; the key goes only in a header. Raw rows are not redistributed: none ship with Caravan, and reports credit "UN Comtrade, retrieved <date>" |
| market-research, landed-cost | World Bank WITS (`wits.worldbank.org`) tariffs | none | two country codes and an HS-6 code; the rates are HS-6 averages over the national lines |
| buyer-check | UN Security Council Consolidated List | none | nothing: the whole file is downloaded and searched on your computer |
| buyer-check | US Treasury OFAC SDN list (only the SDN list is searched, not OFAC's other lists) | none | nothing, as above |
| buyer-check | EU Consolidated Financial Sanctions List | your own free FSF token | nothing about the buyer; the token is yours (`CARAVAN_EU_TOKEN` or a token file) and is not stored. Without it: "EU list: not checked (no token)" |
| buyer-check | UK Sanctions List (FCDO), under the Open Government Licence v3.0, credited | none | nothing, as above |
| buyer-check | GLEIF LEI register (CC0) | none | the company name and country, only when you say yes to `buyer lei` |
| buyer-check | the buyer's website and registry pages, through Claude's own web search | none | the public name and country, only when you say yes |
| buyer-check (Türkiye) | MASAK asset-freeze lists and the Resmî Gazete | none | nothing: Caravan does not read them; you check them yourself and Caravan records the date and your result |
| hs-code, buyer-check, quotation, export-documents | EU Common High Priority List | none | nothing: a dated list that ships with Caravan |

The sanctions lists are downloaded whole and kept for 24 hours as an index; if a download is redirected or fails,
Caravan tells you where to download the file in a browser and you run `lists import`. A hit is only ever "possible
match, check this"; a list that was read with no hit says "no match found in <list> dated <date>"; a list that
could not be read says "not checked". Caravan never calls a buyer clean, safe or verified.

Exchange rates, if a download fails: Caravan names the address and where to save the file by hand; you import it
with `fx import`. The rate sources are:

| Source | Address |
|---|---|
| Central Bank of the Republic of Türkiye (TCMB) | https://www.tcmb.gov.tr/kurlar/today.xml |
| Central Bank of the Republic of Uzbekistan (CBU) | https://cbu.uz/ru/arkhiv-kursov-valyut/json/ |
| European Central Bank (ECB) | https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml |

## What Caravan does not do

It does not replace the legal e-invoice, give legal or tax advice, or tell you a buyer is safe. It sends nothing
for you. It does not book transport, and it does not issue a transport document or a certificate: the CMR,
bill-of-lading and origin sheets are data for the person who issues them. It does not choose a supplier or a
forwarder for you: it recommends, and you choose. It does not pay, collect or file anything (a refund, a
commitment closure, a bank presentation), does not import your ledger, and does not decide origin or a contract's
governing law: a letter-of-credit check, a rules check and a refund sheet are data for you, your bank, your
accountant or your lawyer. Documents print in English, Turkish and Russian only.
