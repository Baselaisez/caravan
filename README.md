**English** · [Türkçe](README.tr.md)

![Caravan, the export desk for Claude](docs/images/caravan-banner.svg)

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-0E4744)](LICENSE)
[![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-0E4744)](CHANGELOG.md)

**From market research to the proforma, with numbers that add up.**

- For small and mid-sized exporters, and the one person who runs the export desk.
- It runs on your computer, inside Claude Cowork or Claude Code. No Caravan account, no Caravan server.
- It never issues the legal invoice, never gives legal or tax advice, and never sends anything for you.

[![A sample proforma made by Caravan for its fictional demo company](docs/images/sample-proforma.png)](docs/samples/)

*A draft proforma, exactly as the engine writes it, for the fictional demo company. The proforma, commercial
invoice, packing list and quotation are in [`docs/samples/`](docs/samples/).*

## Who it is for, and where it works

For exporters in any country: export traders and export specialists. What you get today:

- **Works for any exporter and any country pair:**
  - the market screen, from UN Comtrade and World Bank WITS, for 192 of the 193 UN member states by ISO code (Monaco is reported within France: use FR)
    (other areas by Comtrade numeric code, in Comtrade only);
  - the buyer check against the UN, OFAC SDN, EU and UK sanctions lists;
  - HS code help: HS-6 candidates with their reasoning, your past classifications and the Common High Priority
    List warning (the national code needs a country pack);
  - export documents: proforma, commercial invoice, invoice data sheet, packing list and quotation, printed in
    English, Turkish or Russian, with your bank details as an IBAN, or as an account number with a SWIFT/BIC and
    a routing code (ABA, IFSC, sort code and the like) where banks use no IBAN;
  - the landed cost and the quotation, in a generic mode when there is no pack for the destination (a feasibility
    study there is at most `conditional`).
- **Built in today:** the Türkiye origin pack (`tr`), the Uzbekistan destination pack (`uz`), and the exchange
  rates of the central banks of Türkiye (TCMB) and Uzbekistan (CBU) and of the European Central Bank (ECB).
- **Add your own country:** a country pack is a folder of data files with a source and a date on every row, set
  out in `plugins/caravan/packs/FORMAT.md` and [CONTRIBUTING.md](CONTRIBUTING.md). Pack contributions are
  welcome.

Language: ask in your own words; the examples here are in English and Turkish. Documents print in English,
Turkish or Russian, one or two languages per document; the market, buyer and feasibility reports in English or
Turkish.

## The sixteen skills

Ask in your own words; the Turkish phrases below also work. A small Python engine does
every number and every document, so the totals are worked out, not guessed, and the engine reads each document
back before you get it.

| Skill | You say | What you get | What leaves your computer |
|---|---|---|---|
| `setup` | "Caravan'ı kur", "ürün listemi yükle" | your company profile and your product list, read from your Excel or CSV | nothing |
| `hs-code` | "GTİP bul" | HS code candidates with their reasoning, the national code, your past classifications and the Common High Priority List warning | nothing |
| `landed-cost` | "maliyet hesapla" | the cost from EXW to the buyer's door: freight, insurance, duty, excise, fees and import VAT, each with its source and date | exchange rates: a plain download of a public file; with your OK and no country pack, two country codes and an HS-6 code to WITS |
| `quotation` | "teklif hazırla" | a quotation priced from the landed cost and your margin under an Incoterms 2020 rule, as HTML and Excel, with the workings kept apart | nothing |
| `export-documents` | "proforma hazırla" | proforma, commercial invoice, invoice data sheet and packing list, as print-ready A4 HTML and Excel | nothing |
| `market-research` | "pazar araştırması yap" | a market screen for one product: import size, growth, suppliers, concentration and a score with every factor's points | the importing country, the HS code, the years and the origin country to UN Comtrade; with `tariff wits`, two country codes and an HS-6 code to WITS |
| `buyer-check` | "alıcıyı kontrol et" | the buyer's name searched in the UN, OFAC SDN, EU and UK sanctions lists on your computer, the LEI register, your own national-list check (MASAK for a Turkish seller; for any other seller, the national list its own rules require), and a tiered report | the public list files are downloaded whole, and the buyer's name is **never** sent to a list owner; with your OK, the company name and country to GLEIF and to Claude's web search |
| `feasibility` | "fizibilite yaz" | three landed-cost scenarios, the price worked back from the buyer's prices, five gates and a go / conditional / no-go verdict with a pilot lot (at most conditional while a landed-cost warning says the cost may be understated) | nothing |
| `sourcing` | "fiyat iste", "tedarikçi teklifi karşılaştır" | price requests to your suppliers (never naming the buyer or a sale price), their answers recorded and compared per line on one basis (currency, VAT, haulage, minimum order, lead time), a recommendation, and your choice recorded into the landed-cost input | nothing |
| `logistics` | "navlun teklifi al", "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi", "konşimento bilgisi", "menşe şahadetnamesi başvurusu" | freight requests to forwarders (road and sea), their answers compared, your choice recorded into the landed cost, booking data, a status log, and the data for the CMR, the bill of lading and the certificate of origin application | nothing |
| `pack-builder` | "add a pack for Kenya", "yeni ülke paketi" | a country pack for your own country, built with you one topic at a time, with a source and a date on every fact; a fact you cannot source stays marked `to_confirm` | nothing |
| `correspondence` | "ödeme hatırlatması yaz", "write the payment reminder in Russian" | a draft letter to a buyer, a supplier or a forwarder in the language you ask for; every figure and date comes from a block the engine builds and is checked before you see it; marked `DRAFT — NOT SENT` | nothing |
| `getting-paid` | "kim borçlu", "akreditif kontrol", "who owes me" | who owes what on a shipment, how late, the exchange-rate exposure and the export-proceeds deadline the origin pack records; a letter-of-credit pre-check of your documents | nothing |
| `deal-desk` | "show deal 7", "her şey nerede", "fiyat geçmişi" | one page with a shipment's whole state, a list of deals by next due date, and your price and margin history (internal only) | nothing |
| `rules-check` | "menşe kuralı", "ihracat kontrolü", "what must the label say?" | a first-pass check against the origin rule and the product requirements the destination pack records, and against the dual-use list you imported, each with what it did not check | nothing |
| `state-refunds` | "KDV iadesi dosyası", "DİİB taahhüdü ne durumda" | the data for a VAT refund file and a tracker of incentive or inward-processing commitments against your exports, with the days left | nothing |

The plugin's own [README](plugins/caravan/README.md) lists the commands each skill runs and every file it reads
and writes.

## Install

**Claude Code** (2.1.275 or later for the one-step form):

```
/plugin install caravan --marketplace Baselaisez/caravan
```

The same in two steps, if you prefer to add the marketplace first:

```
/plugin marketplace add Baselaisez/caravan
/plugin install caravan@caravan
```

**Claude Cowork**: add the marketplace `Baselaisez/caravan` in Cowork's plugin settings and install
`caravan` from it. Caravan has not yet been tried in Cowork (see [Quality](#quality)).

Then say "Caravan'ı kur" or "set up Caravan". The `setup` skill finds Python on your computer. The engine needs
Python 3.9 or newer, uses the standard library only and installs nothing.

## Your data stays on your computer

- Everything Caravan keeps is in a `caravan-data/` folder inside your own working folder: your company profile,
  your product list, the document counters, the documents, and the files it downloaded with their dates. You
  can open it, back it up or delete it. Nothing is kept inside the plugin folder.
- Caravan itself sends your prices, products and bank details nowhere. It writes them only into the documents
  you ask for.
- Caravan runs inside Claude: what you share with Claude in the conversation, prices included, is handled under
  your Claude plan's terms.
- Caravan has no server and no Caravan account. Each lookup Caravan makes goes straight from your computer to the
  public source, over https, and only when you ask for it; the buyer web search runs through Claude's own web
  search. The table below says what each request carries.
- Caravan sends no email or message and never contacts a buyer. What it writes, it writes to your files.

## Data sources

Every figure taken from an outside source names its source and the date it was read. Caravan runs without
keys; the EU list needs your own free FSF token; a UN Comtrade key is optional.

| Used by | Source | Key | What the request carries, terms and credit |
|---|---|---|---|
| landed-cost, all | Central Bank of the Republic of Türkiye (TCMB), Central Bank of the Republic of Uzbekistan (CBU), European Central Bank (ECB) exchange rates | none | a fixed client name only; the rate date and source are printed with every rate, and the ECB is credited |
| market-research | UN Comtrade | none; a free key is optional | the importing country, the origin country, the HS code and the year; without a key, 500 records per call; a key goes only in a request header. Raw rows are not redistributed: none ship with Caravan, and reports credit "UN Comtrade, retrieved &lt;date&gt;" |
| market-research, landed-cost | World Bank WITS tariffs | none | two country codes and an HS-6 code; the rates are HS-6 averages over the national lines |
| buyer-check | UN Security Council Consolidated List | none | nothing about the buyer: the whole file is downloaded and searched on your computer |
| buyer-check | US Treasury OFAC SDN list (only the SDN list is searched) | none | nothing about the buyer, as above |
| buyer-check | EU Consolidated Financial Sanctions List | your own free FSF token | nothing about the buyer; the token is yours and is not stored. Without it the report says "not checked: list not fetched (needs your own EU token)" |
| buyer-check | FCDO UK Sanctions List | none | nothing about the buyer, as above; used under the Open Government Licence v3.0 and credited |
| buyer-check | GLEIF LEI register | none | the company name and country, only when you say yes; GLEIF data is CC0 |
| buyer-check | the buyer's website and registry pages, through Claude's own web search | none | the public name and country, only when you say yes |
| buyer-check (Türkiye) | MASAK asset-freeze lists and the Resmî Gazete | none | nothing: Caravan does not read them; you check them yourself and Caravan records the date and your result |
| hs-code, buyer-check, quotation, export-documents | EU Common High Priority List | none | nothing: a dated list of codes and tiers ships with Caravan, without the item descriptions |

The sanctions lists are kept for 24 hours as an index. A hit is only ever "possible match, check this"; a list
read with no hit says "no match found in &lt;list&gt; dated &lt;date&gt;"; a list that could not be read says
"not checked". Caravan never calls a buyer clean, safe or verified.

## Country packs

National rules live in country packs: data files with a source link and a checked-on date on every row. The two
packs below are examples of what a pack holds; the engine itself is country-neutral, and the `pack-builder` skill
builds a pack for your own country.

- `tr` (Türkiye, origin): export texts such as the KDV exemption and e-invoice notes. The national GTİP code
  list is built on your computer from your own copy of the official file; Caravan ships no GTİP list.
- `uz` (Uzbekistan, destination): duty, excise, VAT and customs fees for the demo goods (HS 6302).

Without a pack for the destination, `landed-cost` and `quotation` still run in a generic mode, and WITS can
give the duty with your OK. Readings not yet confirmed from an official text are marked `[TO CONFIRM]`. To add
or correct a pack, see [CONTRIBUTING.md](CONTRIBUTING.md); `plugins/caravan/packs/FORMAT.md` is the full format.

## Not built yet

Planned, not promised, and with no dates:

- more country packs.

## What Caravan does not do

- It does not replace the legal e-invoice. A commercial invoice copies the legal invoice's number, date and
  totals and is checked against them; before that there is only an unnumbered draft.
- It does not give legal or tax advice, and it does not tell you a buyer is safe.
- It does not forecast your sales: market figures are trends.
- It does not send anything for you or contact anyone.
- It does not book transport and does not issue a transport document or a certificate. The booking, CMR,
  bill-of-lading and origin sheets are data for the forwarder, the carrier or the issuing body.
- It does not choose a supplier or a forwarder for you. It shows a recommendation; you choose.
- It does not import your accounting ledger (you enter purchases and payments), and it prints documents only in
  English, Turkish and Russian.
- It does not pay, collect or file anything: a refund, a commitment closure, a bank presentation. It does not
  say a letter of credit is compliant, that goods are originating or not controlled, or which law a contract
  should use.
- It does not help lower a declared value, split a shipment to avoid duty, or pick a code by its duty.

## Quality

- 1922 tests of the engine, the packs and the repo tools, standard library only, offline. Run them from the
  repo root: `python -m unittest discover -s tests -t . -v`.
- Golden tests pin the demo company's documents to totals worked out by hand before the engine existed, to the
  cent, in English, Turkish and Russian. Every document is read back by the engine and compared with its input
  before it is handed over.
- `python tools/check_release.py` checks that the code parses as Python 3.9, that the plugin holds no stray
  binaries, and that every image these READMEs name exists.
- Tested on Windows 11, Python 3.13. Caravan is written for Python 3.9 or newer, but Linux, macOS and Python
  3.9 are untested until the CI workflow in `.github/workflows/tests.yml` has run in public. Cowork is
  untested.
- Not yet tried by exporters other than the author.

## Licence

[MIT](LICENSE). Caravan is an independent project and is not affiliated with Anthropic. Claude is a product of
Anthropic.

Changes: [CHANGELOG.md](CHANGELOG.md). Security problems: [SECURITY.md](SECURITY.md).

---

Author: Mehmet Beyazit Mete · GitHub: [Baselaisez](https://github.com/Baselaisez)
