# Caravan — design

Date: 2026-12-05 · Status: **approved by the owner 2026-12-05** · Name: `caravan`, subtitle *"the export desk for Claude"*

Author: Mehmet Beyazit Mete. This repo will be public, so this document names no employer, customer, supplier
or price. The methods it describes come from the owner's own export-desk work; no code, data, names or
figures from any company are used (section 11 has the employer-OK step).

## 1. Intent and why

The owner works in export and has built tools that prove certain methods
work: invoice totals that are exact to the cent, HS/GTİP code handling that never treats a missing duty rate as
zero, market screens built from UN Comtrade. He wants to package that know-how as a **public Claude plugin
under his own name**. It has to look and behave like something a real business can trust with documents it
sends to buyers, not like a hobby project. It should help exporters in Türkiye first, then any country, by
adding country packs instead of rewriting the plugin.

**Success, in the owner's terms:** an export desk that is not his own installs Caravan and, on day one,
produces a proforma whose totals are right and a market screen it can act on.

## 2. Who it is for

**Users:** the person running the export desk at a small or medium manufacturer or trading firm (owner's
words: "Turkish SME exporters"). Often one or two people handle everything from finding buyers to chasing
payment. They work in Excel and email, are not developers, and will use Claude's desktop app (Cowork) more
often than the terminal.

- The conversation follows the user's language (Turkish or English first).
- Documents come out in Turkish, English, Russian, or two languages side by side.
- Turkish number formats (1.234,56) are read and written correctly.
- Examples and screenshots use an invented company (section 7.4); nothing limits Caravan to that route.

**Not for:** importers into the US or UK, freight forwarders and customs brokers (freightutils serves them),
large firms that run an ERP.

## 3. Goals (v1: the deal chain)

One flow, from "is this market worth it?" to "here is the proforma". Each step works on its own too.

| # | Skill | The user asks | The user gets |
|---|---|---|---|
| 0 | `setup` | "Set up Caravan for my company" | a company profile (letterhead text, address, tax number, bank details, logo, brand colour, document series) and a product list read from the user's own Excel or CSV |
| 1 | `market-research` | "Is Uzbekistan a good market for HS 6302?" | a market screen: size, growth, who supplies it, the origin country's share, concentration, unit prices, a short forecast, a 0–100 score with a verdict, every figure sourced and dated |
| 2 | `buyer-check` | "Check this buyer before I quote" | a dated profile with confidence tiers, sanctions-list results ("possible match, check this" or "no match found"), LEI if any, red flags, data gaps, and meeting questions tied to decisions |
| 3 | `hs-code` | "What's the GTİP for this product?" | candidate codes with the reasoning, the national 12-digit code where a pack exists, and a reminder to confirm with a customs broker for anything uncertain |
| 4 | `landed-cost` | "What does this cost at the buyer's door in Tashkent?" | per-unit and per-shipment cost from EXW to the buyer's door: freight, insurance, duty, excise, fees, with VAT shown apart; every rate sourced and dated; missing rates listed as missing |
| 5 | `quotation` | "Quote 2,000 sets CIP Tashkent at 18 % margin" | a quotation document (Incoterms 2020 rule + named place, validity, payment terms, lead time, HS codes) and the price workings behind it |
| 6 | `export-documents` | "Make the proforma" / "commercial invoice and packing list" | proforma invoice, commercial invoice and packing list as print-ready HTML (save as PDF) and Excel, checked by the engine before handover |
| 7 | `feasibility` | "Write a short feasibility study for this market" | a report built from steps 1, 3, 4 and 5: verdict first, landed cost per unit, scenarios, price worked back from a buyer's confirmed price, scored criteria, go/no-go gates, a pilot shipment proposal |

Skill instructions are written in English. Each skill's description also carries Turkish trigger phrases
("proforma hazırla", "GTİP bul", "pazar araştırması yap", "alıcıyı kontrol et", "maliyet hesapla",
"teklif hazırla", "fizibilite yaz"), so Turkish users reach it in their own words.

## 4. Non-goals (v1)

- **The books** (v2): collections and receivables ageing, stock and product cards, the executive briefing.
  They need a reliable way to read any company's ledgers first.
- Issuing the **legal export invoice**. In Türkiye that is issued through the user's e-invoice system
  (GİB e-Fatura / e-Arşiv; exact current rule to confirm, section 14). Caravan does not replace it and says
  so. How Caravan's invoice documents relate to it is set in section 6.2 ("one invoice per shipment").
- Classifying goods under export-control (dual-use) lists. Caravan flags high-risk codes (section 6.2,
  "re-export risk") and says when a specialist must check; it does not classify.
- Customs declarations, freight booking, payments, letters of credit.
- Sending anything: Caravan never emails a buyer or posts anything. The user sends.
- Import-side compliance for the US or UK; dangerous goods (freightutils covers ADR).

## 5. Anti-goals (a failure even if it "works")

- **A wrong total on a document the user sends.** Every total, tax line, conversion and amount in words
  comes from the engine and is checked again on the finished file (section 6.5). Without Python the
  document is stamped "not machine-checked".
- **Silently fixing data.** Quantity ≠ boxes × pieces per box, net weight above gross, a freight line on an
  EXW invoice: Caravan warns and asks; it never quietly changes the user's numbers.
- **A rule stated as settled fact.** Duty rates, export rules and incentives always carry their source and a
  "checked on" date, and anything uncertain says to confirm with a customs broker. Caravan is not legal or
  tax advice and says so in the README and in the feasibility report.
- **A missing rate counted as zero.** Missing means missing, shown as such, and the total that depends on
  it is marked incomplete.
- **A lever to lower the declared value.** Caravan never suggests under-invoicing, splitting to dodge duty or
  mis-classifying to a cheaper code.
- **Leaking data.** No real company data anywhere in the repo, fixtures included. A
  user's prices, products and bank details are never sent anywhere. Sanctions lists are downloaded whole and
  searched on the user's computer, so a buyer's name does not go to the list owners; web searches about a
  buyer use only the buyer's public name and country.
- **Somebody else's brand on the user's documents**, including Caravan's and the owner's.
- **A hidden cost.** No paid API, no paid database, no account needed to start.
- **A hobby look:** broken badges, untested claims, sample documents with obviously fake data, a README
  that oversells.

## 6. How it works (approach B, chosen by the owner)

### 6.1 Parts

- **Skills** (`skills/<name>/SKILL.md` with `references/`): the method for each step, in plain instructions.
  Long reference material (pack data, rule summaries, report skeletons) lives in `references/` and is read
  only when needed.
- **Calculation engine** (`scripts/`, Python 3, standard library only, nothing downloaded): every number
  and every document. The skills call it through `${CLAUDE_PLUGIN_ROOT}`. It has two halves that never mix:
  - *calculate and render* — pure functions, no network, fully tested;
  - *fetch* — small modules that download from the public sources in section 6.4, save the raw file with
    its retrieval date, and hand the file to the calculating half. Tests never touch the network.
- **Country packs** (`packs/<country>/`): data and rule files with a fixed layout (section 6.3).
- **No server, no MCP server in v1, no telemetry.**

**Without Python:** Claude does the maths itself following the same rules, says so, and every document is
stamped "not machine-checked — verify totals before sending". `setup` checks for Python and explains how to
install it.

### 6.2 Rules the engine enforces

Money and documents:
- Amounts are integers in the smallest currency unit (cents, kuruş, tiyin); no floating-point money.
- Freight and insurance appear on a document only when the Incoterms rule includes them; an EXW invoice
  with a freight line is a blocking error.
- Splitting a total over lines or packages uses largest-remainder rounding, so the parts always add up to
  the total exactly.
- **Errors block, warnings inform.** Errors (missing buyer, totals that don't add up, impossible weights)
  stop the document. Warnings (quantity ≠ boxes × pieces, net > gross, missing HS code on a line) are shown
  and the user decides.
- **One invoice per shipment.** Two invoices with different numbers or values for one shipment look like
  double invoicing and can be challenged at destination customs, so:
  - The **proforma** has its own series (it is an offer, not a tax document).
  - Before the legal invoice exists, Caravan can produce an **invoice data sheet** (lines, totals, amount in
    words) for the user to key into their e-invoice system, marked "DRAFT — NOT AN INVOICE" and carrying no
    number.
  - The **commercial invoice** (English, Russian or bilingual, for the buyer and destination customs) takes
    the legal invoice's number, date and totals as input. It has no series of its own, and any line or total
    that differs from the legal invoice data is a blocking error.
  - The **packing list** refers to the invoice number; before the invoice exists it refers to the proforma
    and is marked preliminary.
- **Document numbers** (`PI-2026-0001`) run per series and per year in the user's data folder. A number is
  taken only when the user marks a document final; drafts carry a DRAFT mark and no number, and a render
  blocked by an error takes none. A revised proforma keeps its number with a revision mark (`PI-2026-0007
  Rev. 1`), so the buyer can match it to the one they have; earlier revisions are kept. A cancelled number
  is recorded as cancelled, never reused.
- Amount in words in Turkish, English and Russian, with the currency's own unit names.
- Labels in TR / EN / RU; bilingual layouts place two languages side by side.
- The generated packing list is read back and matched against the invoice (lines, quantities, packages,
  weights) before handover.
- Exchange rates come with their source and date printed on the document whenever a conversion is shown.

Reading the user's files:
- A number written as text is read by measuring the column (TR `1.234,56` vs US `1,234.56`), never by
  guessing per cell; an ambiguous column is a question to the user, because a 1000× error is the classic
  failure.

HS / GTİP:
- Codes are strings, never numbers (leading zeros survive).
- A national code (Türkiye: 12 digits) maps to HS-6 by its first six digits.
- Tariff lookup takes the longest matching code prefix that is valid on the shipment date.
- Duty = the higher of the ad valorem rate × customs value and the minimum amount per kg, when a pack sets
  both.
- **Standard or preferential rate.** A pack's rate rows carry a regime (standard/MFN, or a named trade
  agreement) and the proof of origin that regime needs. Landed cost uses the standard rate by default and
  shows the preferential one beside it with the proof needed; the user switches to it once they confirm
  they can prove origin. The demo uses whichever regime applies to Türkiye → Uzbekistan when the pack is
  built, labelled, with its source (status of the agreement: section 14).
- **Re-export risk.** Each HS code is checked against the Common High Priority List (the HS codes the EU,
  US, UK and Japan name as most at risk of reaching Russia; public; shipped as a dated code list with its
  source). A listed code triggers a warning in `hs-code`, `buyer-check`, `quotation` and
  `export-documents`, with an optional end-use and no-re-export clause for the quotation and proforma
  terms, and a note that the exporter and its bank can face sanctions risk; a specialist should check. Not
  legal advice, and Caravan says so.
- VAT is shown apart from landed cost (a VAT-registered buyer recovers it).
- A missing rate is `null`, never 0.
- Code suggestion weights the user's own past classifications (recent ones more) above general text
  matching, and always shows its reasoning.

Landed cost and price:
- Shared costs (freight, insurance, fees) are split over lines by weight, value or boxes, as chosen, exact
  to the cent.
- The cost chain runs EXW → FCA/FOB → CFR/CIF/CPT/CIP → DAP/DPU/DDP; each Incoterms 2020 rule decides which
  costs are in the price. Caravan stores only which costs each rule includes, never ICC's text.
- A sea-only rule (FAS, FOB, CFR, CIF) used for a road, rail or air shipment, or with an inland named place
  such as Tashkent, is a warning that suggests FCA, CPT or CIP instead. (Found while drawing the sample: a
  "CIF Tashkent" proforma is the kind of slip a professional buyer notices at once.)
- Price = cost ÷ (1 − margin). No cost or no price means no margin is shown, not a guess.

Market maths (from UN Comtrade rows fetched by the user):
- Market size = the importer's World row; if it is missing, the sum of partner rows (and say so).
- **Fetch partner rows, not only World** (needed for supplier shares and concentration).
- Growth as CAGR over the years fetched; concentration as HHI with bands below 1,500 / 1,500–2,500 / above
  2,500; unit price per kg against the market's.
- Forecast: log-linear trend with R², shown only as a trend, with its R².
- Years: the last six complete calendar years (with no key, one Comtrade call per year). Growth = CAGR
  from the first to the last year with a value above zero.
- Forecast: three years ahead, only with at least three yearly values; shown with its implied growth rate
  and R².
- Unit price: value ÷ quantity per supplying country in the latest year; the market average is total value
  ÷ total quantity; the origin's position is its unit price ÷ the market average − 1 (negative = cheaper).
- Score 0–100: five factors, each turned into 0–100 points as below (the owner's existing method, written
  down here so the builder needs nothing else), then weighted.

  | Factor | Weight | Points (clamped to 0–100) | Missing data |
  |---|---|---|---|
  | Size | 0.25 | log10(latest import value in USD) ÷ 9 × 100 (about $1 billion = 100) | — |
  | Growth | 0.30 | 50 + CAGR in % × 2.5 (0 % → 50, +20 % → 100, −20 % → 0) | 50 |
  | Origin's position | 0.20 | (1 − the origin's share of the market) × 100: a low share means room to grow | 50 |
  | Fragmentation | 0.15 | 100 − HHI ÷ 100 | 50 |
  | Price fit | 0.10 | 50 − the origin's position × 100 (cheaper than the market scores higher) | 50 |

  Missing data scores a neutral 50 and is listed under data gaps. Price fit uses the origin's Comtrade unit
  price, so markets compare on the same footing; the user's own price, when given, is shown beside it and
  does not change the score. Verdict: ≥ 70 strong opportunity, 50–69 conditional (enter selectively),
  < 50 weak (be careful). Weights, point rules and cut-offs live in one data file and are printed in the
  report with each factor's points, so the score is never a black box.
- Mirror check: the importer's reported imports from the origin vs the origin's reported exports to it;
  a gap above ±10 % is flagged.

Reports (market screen, buyer check, feasibility):
- Skeleton: summary with the verdict → findings → analysis → recommendations → limits and data gaps.
- Every number is sourced (source, retrieval date) or tagged `[TO CONFIRM]` (`[TEYİT]` in Turkish).
- Buyer check confidence tiers: VERIFIED (official registry or list), MEDIUM (two independent sources),
  LOW (the company's own claim), DATA GAPS, and a namesake warning when several firms share the name.
- Meeting questions: each one names the decision its answer changes; a red-lines table lists what would
  stop the deal.

### 6.3 Country packs

- A pack is a folder with a fixed layout, a `pack.json` (country, role: origin and/or destination,
  version, "checked on" date per file), data files (CSV/JSON) and short rule summaries in Markdown. The
  engine reads them; adding a country needs no code.
- Every rate and rule carries its source (official document or URL) and a "checked on" date. Caravan warns
  when anything it uses is older than 12 months.
- Each pack has its own tests (layout valid, every rate sourced and dated, sample lookups).
- **Generic mode** works with no pack: HS-6, Incoterms 2020, ECB rates, English.
- **v1 packs:**
  - **Türkiye (origin):** the 12-digit GTİP list with descriptions from the yearly Turkish Customs Tariff
    Schedule (not Türkiye's import duty rates, which exporters don't need); TCMB rates; the KDV exemption
    wording for export invoices; the deadline for bringing export proceeds home (180 days as commonly
    applied; current text to confirm); a dated, sourced summary of export supports. Turkish document
    labels and amount in words.
  - **Uzbekistan (destination):** import duty, VAT, excise and fees for the demo product's chapters and the
    codes the samples use, each with source and date; Central Bank of Uzbekistan rates; Russian document
    labels.
- `CONTRIBUTING.md` explains how to add a pack, and an issue template asks for a source with every
  correction.

### 6.4 Data sources, keys, limits (agreed with the owner 2026-12-05)

One rule: **Caravan has no server of its own.** Each lookup goes from the user's computer to the public
source; the company's own prices and products never leave that computer. Works with no keys; a free
Comtrade key is optional and makes market research better.

| Used by | Source | Key | Limit / terms that matter |
|---|---|---|---|
| market-research | UN Comtrade | none; free key optional | no key: 500 records per call, one period per call; free key: 500 calls a day. Raw rows may not be redistributed: none ship in the repo, fixtures included; reports show the user's fetched figures and derived ones with "UN Comtrade, retrieved <date>" |
| market-research, landed-cost | WITS (World Bank) tariffs | none | at most two dimensions set to "All" per query |
| buyer-check | UN, OFAC (US), EU and UK sanctions lists | none (EU uses its public token) | downloaded whole, searched locally, kept 24 h; UK list under OGL v3, credited |
| buyer-check | GLEIF (LEI register) | none | CC0 |
| buyer-check (Türkiye pack) | Türkiye's asset-freeze lists (MASAK, under Laws 6415 and 7262) | none | format to confirm (section 14); if they can't be read by machine, Caravan links the list and records the user's manual check with its date |
| hs-code, buyer-check, quotation, export-documents | Common High Priority List (EU, US, UK, Japan) | none | shipped as a dated HS code list with its source; compared with the latest public version at each release |
| buyer-check | the buyer's website and registry pages, via Claude's own web search | — | findings tiered as in 6.2 |
| hs-code | Türkiye pack (GTİP list) | none | updated by hand once a year |
| landed-cost | Uzbekistan pack; WITS for other countries | none | rates dated |
| all | TCMB (TRY, `today.xml`, no UZS), Central Bank of Uzbekistan (JSON, includes TRY and USD), ECB (EUR, daily XML, credited) | none | rate date printed |
| export-documents, landed-cost | freightutils if installed; otherwise Caravan's own CBM and weight maths | none | freightutils allows 25 calls a day in Claude Code |

Name matching for sanctions and buyer checks folds Cyrillic and Latin spellings and Turkish letters
(Ş/S, İ/I, ı/i, Ğ/G, Ç/C, Ö/O, Ü/U) and Uzbek Latin (oʻ, gʻ, sh, ch) before comparing. A hit is "possible
match, check this", never a verdict.

**Left out on purpose:** OpenCorporates and OpenSanctions (free only for non-commercial or open-data use),
ITC Trade Map (no API), WTO Timeseries (non-commercial terms), paid databases (Volza, Tendata, ZoomInfo and
the like).

### 6.5 Documents

- **The user's brand only:** their logo, company block and one brand colour from `setup`; a neutral,
  sober default when none is set. No Caravan or owner name or mark anywhere on a document.
- A4 portrait, print-ready HTML (the user saves it as PDF from the browser) plus an Excel workbook with the
  same lines and totals. Excel files are written by the standard library (no add-on package).
- **Check before handover:** after rendering, the engine reads its own output back (HTML and Excel) and
  compares lines, totals, words and packing-list figures with the input. Errors stop the handover;
  warnings are listed in the chat for the user to accept or fix.
- Sample documents for the README come from the same engine and the demo company, so what people see is
  what they get.

### 6.6 Where the user's data lives

- In a `caravan-data/` folder inside the user's own working folder: company profile, product list, document
  counters, saved fetches with their dates. The user can see it, back it up and delete it.
- Nothing is stored inside the plugin folder (plugin updates replace it).
- Bank details and prices stay in that folder; they are written only into the documents the user asks
  for.

## 7. Brand and README (Claude's calls, made at the owner's request; see the preview)

Preview: `docs/brand/caravan-brand-preview.html` (draft mark, palette, README first screen, a sample
document header in a user's brand).

### 7.1 Identity

- **Name:** Caravan — the Silk Road caravans; it reads almost the same in Turkish (*kervan*), Russian
  (караван) and Uzbek (karvon). The plugin was first named with the Turkish word and renamed on 2026-12-18.
  **Subtitle:** *the export desk for Claude* (describes what it works with; the README says it is not
  affiliated with Anthropic).
- **Mark (draft):** a caravanserai gate, a pointed arch standing on a road line, in sand on deep teal. It
  says "gateway and route" without camels or globes.
- **Palette:** its own, kept apart from the owner's personal kit and from the corporate navy-and-gold
  common in trade, so Caravan reads as a product, not a company's house style.

  | Role | Hex | Contrast checked |
  |---|---|---|
  | Teal (ground, headings) | `#0E4744` | 9.3 on paper, 10.5 on white |
  | Sand (mark on teal) | `#E3A36B` | 4.9 on teal |
  | Copper (accents, links in images) | `#A65A26` | 4.5 on paper, 5.1 on white |
  | Paper (light ground) | `#F6F1E7` | — |
  | Ink (text) | `#1C2422` | 14.1 on paper |

- **Type:** wordmark in an open-licence serif (OFL), outlined to paths in the SVG files so no font is
  needed to view them; README text is GitHub's own.
- **Final mark** is built and checked before publishing, the same way as the owner's personal kit:
  readable at 16 px; three blind readers say what it is and whether it reminds them of a known brand (no
  brand named by two of three); SVG clean (paths only, no live text); PNG sizes for the plugin icon and a
  1280 × 640 social preview.

### 7.2 README

- `README.md` in English and `README.tr.md` in Turkish, each linking to the other on its first line.
- **First screen:** the banner (mark, name, subtitle); one line on what it does ("From market research to
  the proforma, with numbers that add up."); three short lines: who it is for, that it runs on your computer
  with no account, what it never does (legal invoice, legal advice, sending). Then a real sample proforma
  image from the demo company, linking to the full samples in `examples/`.
- **Then:** the eight skills in a table (what you ask, what you get, data used); install for Cowork and
  for Claude Code; "Your data stays on your computer" (section 6.6, in plain words); data sources, keys and
  limits (section 6.4) with credits and licences; country packs and how to add one; "What Caravan does not
  do"; quality (how many engine tests, how to run them, what it was tested on); licence; author.
- **Badges:** only ones that are true and checkable (licence, version; tests only once a public CI runs).
- **Author line** at the very bottom with the owner's small horizontal mark from his kit
  (`mbm-horizontal-en-navy.svg`), his name, and `<your-github-handle>` until he has one.
- **Repo extras for credibility:** `CHANGELOG.md`, `SECURITY.md` (how to report a problem privately),
  `CONTRIBUTING.md` (packs and corrections), issue templates, `LICENSE` (MIT), the social preview image.

### 7.3 Language and tone

Plain and exact, like a good export manager's email: short sentences, no hype words, every claim either
shown (a sample, a test count) or sourced.

### 7.4 Demo company

An invented Turkish home-textile maker (HS 6302, bed and table linen) shipping Istanbul → Tashkent to an
invented Uzbek wholesaler. The sector was chosen for the demo only, so the samples describe no real
business. Names must be clearly fictional, checked by web search against the Turkish and Uzbek
company registries before use, and every sample says "fictional company". Prices are invented but
realistic, and the sample must pass every engine check.

## 8. Constraints

- **Python 3.9 or newer, standard library only.** No `pip install`, no compiled parts.
- **Windows first** (the owner's PC; most users): file reads and writes are UTF-8 explicitly; console output
  is forced to UTF-8 (on the owner's PC Python printed to a `cp1254` console and crashed on "→", found
  2026-12-05); Turkish letter case is handled explicitly, never by locale.
- Runs in Cowork and in Claude Code. Whether Cowork's sandbox has Python and internet access is confirmed in
  the first build step (section 14); if its internet is closed, Claude's own web tools download the file and
  the engine reads it from disk.
- **$0 budget** (owner, 2026-12-05): no `claude plugin eval`, no paid API calls, no paid data. Engine tests
  run free on any PC.
- Plugin-directory rules (as checked for the owner's other plugin, 2026-11-30): `.claude-plugin/plugin.json`
  with name, description, author, version; an icon (validate warns `ICON_MISSING` without one); `LICENSE`;
  a README of 40+ words describing everything the plugin runs, reads or sends; readable source; no
  credentials; at most 512 files; no binaries inside the plugin. Images for the README live outside the
  plugin folder.
- **Licences of content:** no UN Comtrade rows, no sanctions-list copies, no ICC Incoterms text, no WCO HS
  description texts in the repo. The core fetches HS-6 descriptions at run time (source to confirm in the
  spike) or takes them from a pack; the Türkiye pack ships the national tariff texts (section 14).
- **Clean data:** the repo holds no real company names, customers, suppliers, prices or contacts, and not the
  owner's private email. Checked by a scan (section 9).
- Never hard-code the owner's paths.

## 9. How success is checked (written before building)

1. **Engine tests first.** Each rule in 6.2 gets tests written before its code, failing first, passing
   after (the owner's rule). Cases include the known traps: 1000× number reading, net > gross, quantity ≠
   boxes × pieces, EXW with freight, missing duty rate, minimum-per-kg duty winning over ad valorem,
   rounding that must still add up, Cyrillic/Latin name variants. All data synthetic. They run with
   `python -m unittest` on Windows and Linux, offline.
2. **Golden documents.** The demo company's proforma, commercial invoice and packing list match totals
   worked out by hand (written into the test before the engine exists), to the cent, in TR, EN and RU; the
   read-back check passes; a planted error (one wrong line total) is caught. A commercial invoice whose
   total differs by one cent from the legal invoice data is blocked; a revised proforma keeps its number
   with "Rev. 1"; a draft takes no number; a code on the Common High Priority List raises the warning.
3. **Pack tests.** Every pack file valid, every rate sourced and dated; the staleness warning fires on a
   file dated 13 months back.
4. **Clean-data scan.** A script checks every tracked file against a private deny-list kept outside the repo
   (path in an environment variable; the list holds the real company, customer, supplier and person names that
   must never appear, and the owner's private email) and for credential-shaped strings. Zero hits before any commit is pushed. A
   planted name proves the scan works.
5. **`claude plugin validate --strict`** passes (local, free).
6. **Skill behaviour cases** are written as eval cases (prompt + graders) and checked to parse, but not run
   while the budget is $0. If the owner later says yes, they run with a cost ceiling he sets.
7. **Day-one walk-through** by the owner inside his existing Claude plan (no extra spend): a fresh
   `caravan-data/` from the demo company's Excel; proforma and market screen for HS 6302 → Uzbekistan come
   out right, sourced and dated. Done in Claude Code; in Cowork too if the spike shows it works there.
8. **Independent review:** a reviewer agent that did not build the change (`.claude/agents/caravan-verifier.md`)
   checks each task against this design before it is called done.
9. **After publishing** (changed by the owner 2026-12-18; first planned before): at least two exporters other
   than the owner try it; the README says what it was tested on.

## 10. Approaches considered

1. **Written instructions only.** Works anywhere, nothing to install; but every total on a buyer document
   depends on Claude adding up correctly every time, the strongest know-how becomes advice instead of
   checks, and quality can only be checked with paid evals. Rejected.
2. **Instructions plus a small Python engine inside the plugin. Chosen by the owner** ("Yes, option B").
   Exact, repeatable numbers; tested free on any PC; packs are data the engine reads. Costs: needs Python,
   with the "not machine-checked" fallback.
3. **The same engine as a local MCP server.** Would also work in plain desktop chat, but adds install steps,
   and local servers failing to start on Windows is the very problem the owner's other plugin fixes. Kept as
   a possible later add-on.
- A hosted web service was dropped: it costs money and would send companies' prices to someone else's
  server.

## 11. Publishing (each step needs the owner's explicit OK)

1. **The employer's OK** for publishing tools whose methods come from the owner's work. Under Turkish law the
   economic rights in work made on the job usually sit with the employer (not legal advice). Caravan is a
   clean-room rewrite with invented data, which helps, but the OK comes first. Done: the owner reports the
   employer's OK (2026-12-18).
2. A **TÜRKPATENT** search before registering anything: the old Turkish name was held as a food trademark
   (class 30) by other firms; software is a different class. The name Caravan (2026-12-18) needs its own search;
   a company called Caravan AI publishes a Claude Code plugin named `caravan-call-skills` (possible confusion).
3. Confirm the copyright reading for the Türkiye pack (section 14).
4. The owner chooses his GitHub handle and commit email; every commit's author is rewritten before the
   first push (the repo-local email is a placeholder).
5. Review `docs/` before the repo goes public; the owner may keep design notes out of the public history.
   Done 2026-12-18: every tracked file scrubbed of the owner's work context, methods kept.
6. Public GitHub repo `caravan` under the owner's account.
7. Listed in the owner's `mete-plugins` marketplace (an entry pointing at this repo, added when that repo's
   current work is finished).
8. Submission to Anthropic's plugin directory.

## 12. Left to the builder

File layout inside the plugin, module structure of the engine, the exact skill wording, the HTML and Excel
templates within section 6.5, how tests and fixtures are organised, the exact README text within section
7.2, the serif typeface within 7.1, whether the repo root is the plugin itself or holds it in a folder (it
must install from its own repo in one command and be listable in `mete-plugins`).

## 13. Calls Claude made (for the owner to check)

Already put to the owner: the demo company (in the data plan he answered "Looks right", 2026-12-05) and
the own repo (proposed with the v1 scope; he did not object). The rest are new.

- Own repo `caravan`, also listed in `mete-plugins`.
- Demo company: invented home-textile maker, HS 6302, Istanbul → Tashkent.
- One invoice per shipment: proforma has its own series; the commercial invoice copies the legal e-invoice's
  number, date and totals and is checked against them; before that, only an unnumbered "DRAFT — NOT AN
  INVOICE" data sheet.
- A number is taken only when a document is marked final; revisions keep it with "Rev. n".
- Re-export risk check against the Common High Priority List in v1, with an optional no-re-export clause;
  Türkiye's asset-freeze lists in the Türkiye pack.
- Standard duty rate by default; a preferential rate shown beside it with the proof of origin it needs.
- Market score: the owner's existing point rules, written into section 6.2; the builder works from this
  document only and does not open the owner's earlier tools.
- Skills in English with Turkish trigger phrases; conversation follows the user's language.
- Brand: its own teal, sand and copper palette (not the owner's navy and gold, not trade's usual navy and gold); a
  caravanserai-gate mark; serif wordmark; final mark tested like the owner's kit.
- README: English plus a Turkish twin; a real sample proforma on the first screen; only true badges; owner's
  mark only in the author line.
- User data in a visible `caravan-data/` folder in the user's working folder.
- Python 3.9+, standard library only, UTF-8 forced on Windows consoles.
- Rates older than 12 months trigger a warning.
- Market score weights and cut-offs carried over from the owner's method, kept in one editable data file.
- Before-handover check by the engine reading its own output, not by a separate agent (Cowork rarely runs
  agents).
- The core ships no HS description texts; the Türkiye pack ships the national tariff texts.
- Clean-data scan with a deny-list kept outside the repo.

## 14. To confirm in the first build step

1. Python and internet access inside Cowork's sandbox; Python on the owner's Windows Claude Code (3.13
   present, 2026-12-05).
2. Whether `${CLAUDE_PLUGIN_ROOT}` scripts run the same way in Cowork as in Claude Code.
3. A public source for HS-6 description texts that may be fetched at run time (UN Comtrade's classification
   reference files are the candidate).
4. FSEK Article 31 (official texts may be freely reproduced) covers shipping the GTİP descriptions; if not,
   the Türkiye pack ships a script that builds the list from the official file on the user's computer.
5. The current rules behind the Türkiye pack: e-invoice requirement for export invoices, the export-proceeds
   deadline, the KDV exemption wording. Each goes in with its source and date.
6. Whether a Türkiye–Uzbekistan preferential trade agreement is in force, for which goods, and what proof
   of origin it needs.
7. The current Common High Priority List and its terms of reuse; whether Türkiye's asset-freeze lists can be
   downloaded in a machine-readable form.

Settled from the builder check (2026-12-05): six questions. The market-score point rules came from the
owner's existing method; the other five (invoice numbering, which calls the owner had seen, re-export risk,
preferential rates, when a number is used up) are Claude's calls, listed in section 13.
