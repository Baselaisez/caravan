# Demo sourcing and logistics inputs

Everything here is invented, for the fictional demo company. The suppliers and forwarders do not exist; the
prices are made up; `tcmb_2026-12-12.xml` is a synthetic rate table (USD 40.0000, EUR 45.2500), not a real
TCMB bulletin. Used by `tests/test_golden_sourcing_chain.py`.

- `contacts/`: one file per supplier (`sup-a` to `sup-f`) and forwarder (`fwd-x`, `fwd-y`); add with `contacts add --file`.
- `request-settings.json`: the shipment, dates, which supplier is asked about which lines, the choices.
- `replies/`: each supplier's answer, to be recorded with `rfq record`; `freight/`: the forwarders' answers and one
  amount from another source (`freight other`).
- The request numbers in the reply files (`RFQ-2026-0001` to `-0006`, `FRQ-2026-0001` and `-0002`) are the ones
  the final requests receive when built in the order of `request-settings.json` on a fresh data folder.
