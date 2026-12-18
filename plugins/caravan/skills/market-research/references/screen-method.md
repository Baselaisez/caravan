# How the market screen works

The numbers come from UN Comtrade yearly import totals saved by `market fetch` (or `market import`). The scoring
rules are in one data file of the engine and are printed in every report; this page only explains them.

## Figures

- **Market size:** the latest year's imports of the product, in USD (the World total; if the World row is
  missing for a year, the sum of the partner rows is used and a warning says so).
- **Growth:** the compound annual growth between the first and last year with a value above zero.
- **Partner shares and concentration:** each supplier's share of the latest year; the concentration is the
  Herfindahl-Hirschman index (HHI): below 1500 low, 1500 to 2500 moderate, above 2500 high. The band and the
  fragmentation points use the unrounded HHI; the report shows it rounded to a whole number, so an HHI of
  1499.7 shows as 1500 but is low.
- **Origin position:** the exporter's country share of the destination's imports, and its unit price against
  the market's (USD per kg).
- **Mirror check:** the importer's reported imports from the origin against the origin's reported exports to it;
  a gap above 10 percent is flagged. Customs value, timing and reporting differ between countries, so a gap is a
  question, not an error.
- **Forecast:** a plain trend line over the saved years, shown as trend figures only. It needs three years above
  zero; otherwise there is none and a gap says so.

## Score

Five factors, each 0 to 100 points, then weighted: market size 25 percent, growth 30, the origin's position 20,
fragmentation 15, price fit 10. A factor whose figure is missing scores the neutral 50 and is named in the gaps.
70 or more is a strong opportunity, 50 to 69 conditional (enter selectively), below 50 weak (be careful). The
user's own price is compared with the market unit price but is never scored.

## What the score cannot tell

Comtrade has gaps and reporting delays; the latest year is often incomplete; the product code may cover goods
of very different value; trade data says nothing about the user's buyers, margins or the market's non-tariff
rules. Say this in one sentence with the result.
