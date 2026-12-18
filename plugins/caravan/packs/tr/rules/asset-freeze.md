# Türkiye: asset-freeze lists and the MASAK check

Türkiye's own asset-freeze decisions are made under Law No. 6415 (financing of terrorism) and Law No. 7262
(proliferation of weapons of mass destruction). The decisions, with their lists, are published in the Resmî Gazete
(the official gazette): https://www.resmigazete.gov.tr/

MASAK, the Financial Crimes Investigation Board, has a website at https://masak.hmb.gov.tr/. A news report dated
2026-10-17 says MASAK has begun to announce the UN Security Council freeze decisions on its own site. This is a
secondary source and it could not be confirmed; the site shows only a title to a plain fetch, so no deep link to a
list page is given here.

## What Caravan does and does not do

- No machine-readable MASAK or Resmî Gazete freeze list was found, so Caravan does not search them. It has not read
  them and it does not check a buyer against them.
- You check the lists by hand, on the two links above, for the buyer and its owners. Caravan only records that you
  did, and when: `buyer masak "<name>" --checked-on YYYY-MM-DD --result none|possible`.
- "none" means you found nothing; "possible" means you found a name that may be the buyer. With "possible", do not
  go ahead until it is resolved.
- The `buyer screen` result for the UN, OFAC, EU and UK lists is separate and does not replace this check.

This is not legal advice; ask your lawyer or customs broker when a name looks like a match.
