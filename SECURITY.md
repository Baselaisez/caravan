# Security

## Reporting a problem privately

If you find a security problem in Caravan, please do not open a public issue. Use GitHub's private reporting
instead: open the repository's **Security** tab and choose **Report a vulnerability**. Only the maintainer sees
the report.

Please include what you found, how to reproduce it, and which version (see `CHANGELOG.md`). Do not include real
company data, prices or other people's personal data; a made-up example is enough.

The maintainer aims to answer within 14 days. A fix, if one is needed, goes into the next release.

## Supported versions

Only the latest release gets fixes.

## What counts

Caravan runs on the user's own computer and has no server. Problems that matter most:

- anything that sends the user's data (prices, products, buyer names, tokens or keys) somewhere the README does
  not say it goes;
- a key or token written to a file, a log or a document;
- a downloaded file (exchange rates, sanctions lists, UN Comtrade or WITS data) that can make the engine run
  code, write outside `caravan-data/` or exhaust the computer's memory;
- text in a user file or a download that can inject markup or script into a generated HTML document or report;
- a check that can be passed while the figures do not add up.

A wrong rate, fee or text in a country pack is not a security problem; please use the "Rate correction" issue
template for it.
