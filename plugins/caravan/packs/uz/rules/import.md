# Uzbekistan: import duty, excise, VAT and fees

Caravan's own summary for textiles of heading 6302. Facts checked on 2026-12-06 against official texts; origin,
excise and the clearance fee re-checked on 2026-12-12. Items marked [TO CONFIRM] are readings or gaps the owner
still has to settle.

- **Duty.** One rate for heading 6302: 20% of the customs value, but not less than USD 2.00 per kg; the duty is
  the higher of the two (Customs Code Art. 293, https://lex.uz/docs/2876354). Rate table: Annex 1 to ПП-3818 in
  the edition of ПП-58 of 11.02.2026, https://lex.uz/ru/docs/3802366. The weight for the per-kg floor (net or
  gross) was not found [TO CONFIRM]; until then the engine uses gross kg and warns.
- **Origin.** Türkiye is on Uzbekistan's list of states with most-favoured-nation treatment (joint resolution
  registered 30.06.2020 No. 3267, Annex 1 No. 37, https://lex.uz/docs/4911947), so Turkish goods pay the table
  rate. Goods of an origin without most-favoured-nation treatment, or without proof of origin, may pay the extra
  duty under Customs Code Art. 300-1 (https://lex.uz/docs/2876354); from 28.02.2026 this covers goods without a
  certificate of origin, so keep the certificate of origin with the goods. Caravan does not model the extra duty,
  and warns (`W_ORIGIN_TREATMENT`) when the origin is not Türkiye.
- **Excise.** Not levied on chapter 63: the excisable goods are those with rates in Tax Code Arts. 289-1 to
  289-3 (tobacco, alcohol, petroleum products, polyethylene granules, natural gas, sweetened and energy drinks,
  chips), and none is in chapter 63 (Arts. 284 and 289 to 289-3, https://lex.uz/ru/docs/4674893; edition
  checked 12.12.2026).
- **VAT.** 12% (Tax Code Art. 258). The import base is customs value + duty + excise (Art. 254); customs fees
  are not in it. https://lex.uz/ru/docs/4674893
- **Clearance fee.** One fee per declaration, paid in UZS, set by the customs value in USD as a multiple of the
  base calculation amount (BRV): up to 10,000 = 1; to 20,000 = 1.5; to 40,000 = 2.5; to 60,000 = 4; to 100,000 =
  7; to 200,000 = 10; to 500,000 = 15; to 1,000,000 = 20; 1,000,000 and more = 25. Source: Cabinet of
  Ministers Resolution No. 55 of 31.01.2025, Annex 1, https://lex.uz/ru/docs/7358261. The top band reads
  "1,000,000 and more", so a value of exactly USD 1,000,000 is in the top band (25). The edge values are
  checked, but whether each other edge belongs to the lower or the upper band is not settled [TO CONFIRM];
  Caravan flags a value on one of those edges. BRV is 440,000 UZS from 01.09.2026 (Presidential Decree ПФ-115 of
  23.06.2026, point 3(б)(ii), https://lex.uz/docs/8283656).
  Not modelled: the 20% reduction for a preliminary declaration, and the fees charged only on request or in
  special cases (out-of-hours clearance, inspection, storage, escort, advance ruling, amending a declaration).
- **Preferential rate.** The Türkiye-Uzbekistan preferential trade agreement (in force 01.07.2023) does not
  cover chapter 63, so the pack has no preferential rows. https://lex.uz/en/docs/6489973
- **Certificate of origin on import** (checked 2026-12-13; [TO CONFIRM] against lex.uz). At the standard rate a
  certificate of origin is not a standing requirement to lodge: it is supplied where the importer wishes or an
  international treaty requires it (US trade.gov commercial guide, https://www.trade.gov/country-commercial-guides/uzbekistan-import-requirements-and-documentation).
  For a treaty preference (for example the CIS free trade rules, https://gov.uz/en/miit/sections/view/12775) the
  certificate is the proof. Its absence can still bring the extra duty of Customs Code Art. 300-1
  (https://lex.uz/docs/2876354; from 28.02.2026 goods without a certificate of origin, law ZRU-1097), so keep the
  certificate with the goods. A news item (Daryo, 2026-09-03, official text not checked) says a certificate filed
  later may restore the treatment, within one year of acceptance and payment for free-trade or most-favoured-nation
  treatment and three years for preferences: [TO CONFIRM]. The exact Art. 300-1 wording and the late-filing rule
  are not checked against lex.uz: [TO CONFIRM]. No preferential proof for Türkiye-Uzbekistan goods of chapter 63 is
  known [TO CONFIRM], so Caravan offers only the general certificate of origin for this lane.
- **Customs value.** A border value: transport, loading, handling and insurance are added up to where the goods
  enter Uzbekistan's customs territory (Customs Code Arts. 301 and 304). If part of the freight you enter is for
  the leg inside Uzbekistan, Caravan's customs value is slightly high.

Not legal or tax advice; confirm with your customs broker.
