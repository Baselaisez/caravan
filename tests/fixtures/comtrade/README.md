# Comtrade fixtures

Every number in these files is **synthetic**. They follow the documented layout of a UN Comtrade preview response
(`count`, `data`, `error`, and the row fields such as `refYear`, `partnerCode`, `primaryValue`, `netWgt`) but are not
Comtrade rows: the figures were invented to give round golden results (reporter UZ, origin TR, HS 6302, World
imports from 40 to 60 million USD). No real Comtrade data goes into this repo (licence).

The World row's weight is the sum of the partners' weights. The field names were not read from a live response, so
the parser looks them up without regard to letter case.

The TR exports file (`tr-6302-2025-exports.json`) shows 19,500,000 USD to UZ in 2025, against the 21,000,000 that
UZ reports importing from TR: a mirror gap of 7.69 %.
