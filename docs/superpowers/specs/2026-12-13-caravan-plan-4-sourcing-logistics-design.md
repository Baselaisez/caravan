# Caravan — design addendum for Plan 4: sourcing and logistics

Date: 2026-12-13 · Status: **draft for the owner's review** · Adds to `2026-12-05-caravan-design.md` (called "the
design" below). Where this addendum and the design disagree, this addendum wins for the parts it covers.

## 1. Intent and why

The owner wants Caravan used by export traders and export specialists in any country, across the whole export
process: price requests to manufacturers, market analysis, proforma, quotation, offers and logistics
(2026-12-12). Caravan already covers market research to the proforma. Two parts are missing, both listed under
"Not built yet" in the READMEs:

1. **Buying before selling.** An export trader buys from manufacturers and suppliers before it sells abroad. It
   sends price requests (RFQs), gets answers on different terms, compares them and picks a supplier per product.
   The chosen price is the trader's cost, so it must feed the landed cost and the quotation that already exist.
2. **Shipping after selling.** Freight quote requests to forwarders and their comparison, the booking data, a
   status log of the shipment, and the data for the transport document (CMR for road, bill of lading for sea)
   and for the certificate of origin application.

So one deal can run end to end in Caravan: buy, price, sell, ship. Caravan prepares data and drafts. **It never
sends anything, never books, and never issues a legal or transport document or a certificate.**

## 2. Who it is for

As in the design §2, plus the **export trader** who does not make the goods: it buys from one or more
manufacturers (often in its own country) and resells abroad. Users work in any country; the demo stays the
invented Turkish home-textile desk shipping to Tashkent (design §7.4), now buying from invented manufacturers.

The design §2 line "Not for: freight forwarders" still holds: the user is the exporter who asks forwarders for
quotes, not the forwarder.

## 3. Goals

Two new skills, numbered after the design's eight:

| # | Skill | The user asks | The user gets |
|---|---|---|---|
| 8 | `sourcing` | "Ask three mills for prices on these lines" / "Compare the answers" | a price request per supplier (EN, TR or RU); each reply recorded and confirmed; a comparison table per line on one basis, with a recommendation and knock-outs; the user's choice per line, written into the landed-cost input as the EXW price |
| 9 | `logistics` | "Get freight quotes for this shipment" / "Book it" / "Where is it?" / "CMR data" / "Origin certificate data" | a freight quote request per forwarder; each reply recorded; a comparison on Caravan's cost items with a recommendation; the choice written into the landed-cost input; a booking data sheet; a status log; CMR or bill-of-lading data; certificate-of-origin application data |

Trigger phrases in Turkish as for the other skills, for example "fiyat iste", "tedarikçi teklifi karşılaştır",
"navlun teklifi al", "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi",
"konşimento bilgisi", "menşe şahadetnamesi başvurusu".

## 4. Changes to the design's non-goals (§4)

- "Customs declarations, freight booking, payments, letters of credit" becomes: **customs declarations,
  freight booking, payments and letters of credit stay out; Caravan prepares booking data for the user to send,
  and never books.**
- New, explicit: Caravan does not issue a CMR, a bill of lading or a certificate of origin. Carriers, forwarders
  and chambers issue them. Caravan's sheets are data for them, marked so (§6.10).
- New, explicit: Caravan does not fetch carrier or forwarder tracking. The status log is what the user records.
- Still out: sending anything (design §4). Every request is a file the user sends.

## 5. Anti-goals added to the design's §5

- **A "cheapest" that is not like for like.** A price is ranked only once it is on the common basis (§6.4). A
  price that cannot be brought to that basis is shown as "not comparable yet", never ranked.
- **A recommendation dressed up as a decision.** The table recommends; the user chooses, and the choice is
  recorded with its date. Caravan never awards on its own.
- **Leaking the trader's position.** A price request never carries the buyer's name or the sale price. A
  comparison table, a supplier's prices and a forwarder's prices never appear on any document for the buyer;
  they live in `workings/`, like the quotation workings (design §6.6, Plan 2). A freight request carries the
  destination city and country but not the buyer's name.
- **A data sheet that disagrees with the invoice or packing list.** Packages, weights, HS codes and
  descriptions on a CMR, bill-of-lading or origin data sheet come from the same records and are checked against
  them before handover; a figure that differs blocks the sheet.
- **An origin claimed without grounds.** A line whose country of origin the supplier did not state is
  `[TO CONFIRM]`, and the origin data sheet is blocked until the user states it (a trader's goods are not of the
  trader's country just because the trader is there).
- **A missing charge counted as zero**, as in the design: a cost item a forwarder did not quote stays blank.

## 6. How it works

### 6.1 Parts

As in the design §6.1: skills for the method, the Python engine (standard library only) for every number and
every sheet, packs for national rules. New engine parts (names are the builder's call): sourcing records and
comparison, freight records and comparison, the shipment file and status log, and a **sheet renderer**.

**The sheet renderer** (owner's choice of approach, 2026-12-13) writes print-ready A4 HTML plus an Excel
workbook for non-invoice sheets: a heading block, labelled fields, one or more line tables, notes. Like the
documents (design §6.5), each sheet is read back from both files and compared with its input before handover;
a mismatch blocks it. It carries the user's brand only (design §6.5). Price requests, freight requests,
comparison tables, the booking sheet and the CMR, bill-of-lading and origin data sheets all use it. The
existing invoice document model is not changed to carry them (approach 3 in §8 was rejected for that reason).

### 6.2 The shipment file

One folder per deal: `caravan-data/shipments/<shipment_id>/`. It holds the shipment record (the lines, links to
the proforma or quotation and, once it exists, the legal invoice data; the loading point per line; the promised
delivery date), the price requests and supplier replies, the award, the freight requests and replies, the
freight award, the booking data, the status log and the data sheets. Every later step reads from it, so nothing
is typed twice. Suppliers and forwarders (name, address, country, contact, tax number) are kept in
`caravan-data/` as the user's own data, like the product list; never in the repo.

A shipment can start from a proforma, a quotation, or a bare list of lines (product, HS code, quantity, unit)
when the trader is still asking for prices before quoting.

### 6.3 Price request (RFQ)

- **One request per supplier**, listing the lines the user wants that supplier to quote (a supplier may get
  some lines, not all). Languages: EN, TR, RU, or two side by side (design §6.2 labels).
- Content: the user's company block; the lines (description, HS code, quantity, unit, any specification text
  the user gives); the basis the user would like the price on (an Incoterms 2020 rule and place, default EXW at
  the supplier's works); the currency wanted; the date the goods are needed; the reply-by date.
- It asks the supplier for, per line: unit price **without VAT and the VAT rate apart**; the Incoterms rule and
  place of the price; minimum order quantity; lead time in days from order; payment terms; how long the price
  is valid; country of origin of the goods; packing (pieces per box, box size, net and gross weight per box).
- It never names the buyer or the sale price (§5). The destination country is printed by default (labelling
  and certificates depend on it); the user can leave it out.
- **Numbering:** its own series `RFQ-YYYY-NNNN` (profile prefix, default `RFQ`), taken when the user marks the
  request final, as for proformas (design §6.2); a draft carries no number. Replies are filed under the request
  number, so each answer matches the request it answers.

### 6.4 Supplier replies and the comparison

- **Recording a reply.** The user pastes or attaches the supplier's answer. Claude fills a structured reply
  record per line: unit price as written (decimal string) and its currency; whether it includes VAT and at what
  rate; Incoterms rule and place; minimum order (quantity and unit); lead time (days); payment terms (advance
  percent, credit days, and the text as written); valid-until date; country of origin; packing; and where the
  reply came from (date, "email" / "PDF" / "phone note"). The engine validates it and Claude shows it to the
  user before it is used. Anything the supplier did not state is `null`, never 0.
- **The common basis** (the "converted price"): the **quotation currency, without VAT, at the line's loading
  point**.
  - Currency: converted with a saved exchange-rate table (design §6.4 sources); the rate, source and date are
    printed on the comparison. No table, no conversion: the line is "not comparable yet".
  - VAT: a price that includes VAT is brought to the net price with the stated rate; VAT is shown apart (as in
    landed cost, design §6.2). A price whose VAT status is unknown is "not comparable yet".
  - Place: each line has a loading point, either "at the supplier" (the forwarder picks up there) or a place the
    user names (for example the trader's warehouse). If the supplier's price is for a different place than the
    loading point, the haulage between them is an amount the user enters, with its source; until it is entered
    the line is "not comparable yet".
  - Haulage is entered as **one amount per supplier pickup** (as it is charged), and split over that reply's
    lines on the shipment's allocation basis (weight, value or boxes, as the landed cost already does, with
    largest-remainder rounding). *Claude's call.*
- **Knock-outs** (shown, and excluded from the recommendation):
  - minimum order above the quantity asked;
  - lead time that, counted from the order date (today unless the user sets one), misses the date needed;
  - price validity expired on the comparison date.
- **Recommendation** (owner's choice, 2026-12-13): per line, the lowest converted price among the comparable
  replies that are not knocked out. Tie: shorter lead time, then the earlier reply. Payment terms are shown,
  never scored, and Caravan does not put a cost on them.
- **The comparison sheet** goes to `workings/` (internal, §5): per line, every reply with its converted price,
  each adjustment (currency, VAT, haulage) on its own, the knock-out reasons, the recommendation, and the data
  gaps.
- **Award** (owner's choice, 2026-12-13): the user chooses a supplier per line; the engine records the choice,
  its date, and whether it followed the recommendation. Different lines may go to different suppliers.

### 6.5 From the award to the landed cost and the quotation

- The award writes each line's EXW unit price into the landed-cost input (Plan 2's `landed-input.json`
  format) in the landed-cost currency, with the supplier reply and the rate it came from recorded beside it.
- **Equality rule:** a line's goods value in the landed cost (quantity × EXW unit price) equals that line's
  converted total on the **award sheet** (a short sheet in `workings/` listing each awarded line), to the minor
  unit. How the engine guarantees it (enough decimals in the unit price, or a line-total field in the landed
  input) is the builder's call; a test pins it.
- Haulage to the loading point, when entered, is part of the line's cost on the same basis, so it is in the
  EXW price written to the landed input. When a supplier wins only some of the lines it quoted, its haulage is
  split again over the lines it won; the award sheet shows the new figure, and if that change would have made
  another supplier cheapest for a line, the award warns (the user's choice stands). *Claude's call.*
- **Origin:** the award writes each line's country of origin from the chosen reply into the shipment. It warns
  when that differs from the origin on the proforma or invoice line, and when the awarded lines do not share
  one origin (the landed input holds one origin per shipment and keeps the user's value; the warning says the
  duty treatment was worked on that one origin). *Claude's call.*
- **Documents already issued:** the award never changes a proforma or quotation. If the shipment links one
  that was priced before the award, the award lists it with a warning so the user can revise it with the
  existing `doc revise`. *Claude's call.*
- A changed award rewrites the landed input only with `--force` (as `cost quote` does for a filled file,
  Plan 3 Task 2). The quotation and feasibility steps need no change: they start from the landed input.
- Packing data from the chosen supplier (pieces per box, weights, box size) fills the shipment's cargo figures
  where the user has none; the user confirms them.
- Not modelled: the trader's own handling costs before loading, and the cost of money in payment terms. Both are
  listed as limits on the comparison sheet.

### 6.6 Freight quote request

- **One request per forwarder**, built from the shipment file. Mode: **road or sea** (owner's choice,
  2026-12-13). Content: pickup points (from the loading points: the awarded suppliers' addresses or the
  user's place) with ready dates (order date + the awarded lead time, or a date the user sets); the place of
  delivery from the Incoterms rule and named place; the cargo (packages and their kind, gross and net kg, CBM
  and chargeable weight from Caravan's own maths, design §6.4); equipment wanted (road: full or part truck;
  sea: 20' or 40' container, or less than container load); whether insurance is asked for; the cost items to
  quote: all five of Caravan's items, those the seller pays under the rule (from Caravan's Incoterms record)
  marked as required, the others marked "for our cost estimate at destination" (the landed cost to the buyer's
  door needs them; *Claude's call*); dangerous goods: "none
  declared" unless the user says otherwise; reply-by date. Languages EN, TR, RU.
- It carries the destination city and country, not the buyer's name (§5). Its own series `FRQ-YYYY-NNNN`,
  taken when marked final.

### 6.7 Forwarder replies and the comparison

- **Recording a reply**: currency; an amount for each Caravan cost item quoted (export clearance, main carriage,
  insurance, unloading at destination, import clearance), `null` where not quoted; any other charge by its
  name and amount; transit time in days; valid-until; free time (days); conditions text; source.
- **Other charges** (origin terminal handling, border fees and the like) must each be placed by the user on
  one of the five cost items or marked "outside the price"; an unplaced charge blocks the award. Caravan does not
  add a cost item in Plan 4 (the landed cost's five items stay as they are).
- **Amounts from other sources** (*Claude's call*): insurance often comes from an insurer and clearance from
  the trader's own customs broker. The user can enter, once per shipment, an amount for any cost item with its
  source (for example "insurer's offer, 12 Dec"). It counts for every forwarder reply that does not quote that
  item.
- **Comparable** = every cost item the seller pays under the shipment's Incoterms rule is quoted by the
  forwarder or covered by an amount from another source, converted to the quotation currency with a dated rate.
  Knock-outs: transit time that, from the latest ready date, misses the promised delivery date; validity
  expired. Recommendation: lowest converted total of the seller's cost items. The buyer-paid items are shown
  but do not rank. Sheet in `workings/`.
- **Award**: the user chooses a forwarder. All five cost items of the landed-cost input are written: from the
  forwarder where it quoted the item, otherwise from the other-source amount (the user may tell the award to
  prefer the other source for an item). An item with neither is written as missing (`null`), so the landed cost
  marks what depends on it incomplete, and the award warns. Same `--force` rule as §6.5.

### 6.8 Booking data sheet

For the chosen forwarder: shipper (the user's company), consignee (the buyer, from the proforma or invoice),
notify party (optional), pickups with addresses, contacts and ready dates, cargo lines (description, HS code,
packages and kind, net and gross kg, CBM), marks and numbers, Incoterms rule and place, freight payable
(prepaid or collect, from the rule), and references (proforma or invoice number, the forwarder's quote
reference). Marked "BOOKING DATA — NOT A BOOKING". Unnumbered.

### 6.9 Status log

- The user records events, each with a date, a place, a note and any reference (CMR number, container and seal
  number, bill-of-lading number): booked, picked up (per pickup), export cleared, departed, border crossed,
  arrived, import cleared, delivered, or "other".
- Caravan shows the latest status, the days since it, and the promised delivery date. Warnings: past the
  promised date and not delivered; events out of order (delivered before picked up); a date in the future.
- The log is append-only; a wrong entry is corrected by a new entry that cancels it. No fetching from carriers.

### 6.10 Transport and origin data sheets

All three are taken from the shipment's commercial invoice data (the legal invoice's figures, design §6.2) and
packing list, and checked against both before handover. Packages, gross and net kg, HS codes, the consignee
and (on the origin sheet) each line's country of origin must match; a differing figure or origin blocks the
sheet, other differing text warns. Before the legal invoice exists they
refer to the proforma and are marked preliminary, as the packing list is (design §6.2). Each is unnumbered and
marked as data for its issuer, not the document itself.

- **CMR data (road):** sender, consignee, place and date of taking over, place of delivery, documents
  attached, marks and numbers, number and kind of packages, nature of the goods, HS codes, gross kg, volume,
  sender's instructions (for example customs), and who pays the carriage under the rule. Fields are named, not
  numbered: whether to add the customary CMR box numbers is `[TO CONFIRM]` (§10).
- **Bill-of-lading data (sea), as shipping instructions:** shipper, consignee (named, "to order" or "to order
  of shipper"), notify party, place of receipt, port of loading, port of discharge, place of delivery, vessel
  and voyage (filled after booking), container and seal numbers, marks, packages, description, HS codes, gross
  kg, CBM, freight prepaid or collect, number of originals.
- **Certificate-of-origin application data:** exporter, consignee, transport details, marks, packages,
  description, HS code, the country of origin per line (from the supplier reply, §5), gross weight or other
  quantity, invoice number and date. Which certificate applies and who issues it comes from the origin pack
  (§6.11); with no pack, the sheet says "a general certificate of origin, issued by a chamber of commerce in
  your country; check with your chamber". Preferential-origin proofs (EUR.1, A.TR and the like) are named only
  when a pack says they apply; Caravan does not decide origin.

### 6.11 Packs

- `packs/FORMAT.md` gains an optional **origin documents** entry for an origin pack: the certificate(s), the
  issuing body, how to apply (text with source and checked-on date). The Türkiye pack fills it for a general
  certificate of origin (issued through the chambers; current procedure `[TO CONFIRM]`, §10).
- A destination pack may say whether a certificate of origin is required or only needed for a preferential
  rate; for Uzbekistan this is `[TO CONFIRM]`.

### 6.12 Languages and labels

New labels for every request and sheet in EN, TR and RU, in `data/labels.json`, with the same rules as today
(design §6.2). The RU labels need a native speaker's check before publishing, like the existing ones.

## 7. How success is checked (written before building)

1. **The full chain reproduces the existing golden figure.** The demo gets invented suppliers (two or three
   per line, mixed currency, VAT in or out, different bases) and two invented forwarders. Their figures are
   chosen and worked by hand so that the recommended and chosen replies convert to exactly the demo's EXW prices
   (11.90, 8.70, 9.05 USD) and costs (export clearance 150.00, main carriage 1,050.00, insurance 120.00,
   unloading 60.00, import clearance 200.00 USD). The chain RFQ → replies → award → freight → award → landed
   cost must give the existing demo CIP total, **27,990.00 USD**, with no change to the landed-cost engine's
   figures. Offline, no network.
2. **Trap cases**, each a test written before its code: a TRY price with VAT included; a price with unknown VAT
   status (not comparable); EXW at the mill with no haulage entered (not comparable); a minimum order above the
   quantity (knocked out); lead time missing the date (knocked out); an expired price (knocked out); a tie; a
   forwarder quote missing import clearance under DDP (not comparable); an unplaced "other" charge (award
   blocked); no rate table (not comparable); a changed award without `--force` (refused).
3. **Confidentiality**: no buyer name or sale price on any price request or freight request; no supplier or
   forwarder name, reply reference, or price as the supplier or forwarder wrote it (its own currency and
   figure) in any file under `documents/`; a test scans the demo outputs for all of these. Converted figures are
   not scanned: the demo sells at cost and a CIP invoice rightly carries the freight, so a converted figure can
   legitimately equal a supplier's or forwarder's.
4. **Data sheets**: CMR data built from the demo commercial invoice and packing list (road); bill-of-lading
   data built from a synthetic sea fixture (an invented port, as the `zz` pack does for rates), since the demo
   is road to an inland place and gets no second sea shipment. A planted difference (one package fewer) is
   blocked; an origin line with no stated origin, or one differing from the invoice, is blocked; a sheet before
   the legal invoice is marked preliminary. Sea is listed as "tested on a fixture only".
5. **Status log**: late, out-of-order and future-date warnings; append-only with cancelling entries.
6. **Read-back**: every sheet read back from HTML and Excel and compared; a planted error is caught.
7. Gates as in the repo's `CLAUDE.md`: tests, `claude plugin validate --strict`, clean-data scan, eval cases
   parse-checked only ($0 budget), and the `caravan-verifier` reviewer, which did not build the change.
8. Demo suppliers and forwarders are invented, checked by web search against the Turkish registries like the
   demo company (design §7.4).

## 8. Approaches considered

1. **The engine produces every request and sheet, through a new sheet renderer with read-back. Chosen by the
   owner (2026-12-13).** Every quantity, weight and HS code on anything the user sends is the engine's and is
   checked, which is Caravan's founding rule. Cost: the biggest plan so far (about Plan 3's size).
2. **Claude drafts the requests and sheets from templates; the engine only converts, ranks and cross-checks.**
   Smaller, but the Excel copies and the read-back check are weaker and the wording drifts between runs.
   Rejected.
3. **Fit the new sheets into the invoice document model** as new document kinds. That model is built around
   prices and totals; a CMR or booking sheet has neither, so every invoice check would need an exception.
   Rejected.

## 9. Decided by the owner (2026-12-13)

- Supplier choice is per product line; different lines may go to different suppliers.
- The comparison recommends: lowest converted price with knock-outs (minimum order, lead time, validity);
  payment terms shown, not scored; the user chooses.
- Transport document data for road (CMR) and sea (bill of lading) in Plan 4; air and rail later.
- Approach 1: engine and new sheets.

## 10. Calls Claude made (for the owner to check)

- One shipment file per deal, in `caravan-data/shipments/`; suppliers and forwarders kept as the user's data.
- Price requests never name the buyer or the sale price; the destination country is shown by default and can
  be removed; freight requests show the destination city, not the buyer.
- Comparison tables and all supplier and forwarder prices stay in `workings/`.
- The common basis: quotation currency, without VAT, at the loading point; haulage to the loading point entered
  by the user; anything that cannot be brought to the basis is "not comparable yet".
- Request series `RFQ-` and `FRQ-`, numbered when final; data sheets unnumbered.
- Other forwarder charges are placed by the user on the five existing cost items or marked outside the price;
  no new cost item in Plan 4.
- Country of origin is per line from the supplier; unknown origin blocks the origin data sheet.
- Status events from a fixed list plus "other"; append-only.
- Demo: invented suppliers and forwarders whose figures reproduce the existing golden landed cost.
- Haulage is one amount per supplier pickup, split on the shipment's allocation basis, and split again after the
  award over the lines won (with a warning if that changes which supplier is cheapest).
- Freight requests ask for all five cost items; only the seller-paid ones decide "comparable" and rank.
- Amounts from other sources (insurer, own broker) per cost item; the award fills all five items, a missing one
  stays `null`.
- Origin per line from the chosen supplier; the award warns on a difference from the invoice line or on mixed
  origins; the origin sheet blocks on either.
- An award never changes an issued proforma or quotation; it lists them with a warning.
- Confidentiality is tested on names, reply references and as-written prices, not on converted figures.
- Bill-of-lading data is tested on a synthetic sea fixture; no second demo shipment.

## 11. Left to the builder

Command names and module layout; the sheet renderer's templates within §6.1; how the equality rule in §6.5 is
met; file names inside the shipment folder; the exact skill wording; how the demo suppliers' figures are chosen,
within §7.1.

## 12. To confirm (research tasks in the plan, each with source and date)

1. The CMR fields a carrier needs, and whether the customary box numbers may be printed (the CMR Convention
   text is public; box layouts vary by printer).
2. The shipping-instruction fields carriers ask for a bill of lading.
3. Türkiye: how a general certificate of origin is applied for today (chambers, the electronic system, what
   the application needs), for the TR pack.
4. Uzbekistan: whether a certificate of origin is required for imports at the standard rate, or only for a
   preferential one.
5. The RU labels, by a native speaker (before publishing, with the existing ones).
