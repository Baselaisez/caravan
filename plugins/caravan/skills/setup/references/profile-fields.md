# Company profile fields

`caravan-data/company.json` is one JSON object. Ask for the fields in this order. A field the user does not give
is `null` (or an empty list); do not fill it in yourself.

| Field | Meaning | Rule |
|---|---|---|
| `name` | Company name as on the letterhead | required, not empty |
| `address_lines` | Address, one line per list item | list of strings |
| `country` | Country code | e.g. `"TR"` |
| `tax_office` | Tax office (vergi dairesi) | text or `null` |
| `tax_id` | Tax number (vergi numarası) | text, keep leading zeros |
| `phone`, `email`, `website` | Contact lines for the letterhead | text or `null` |
| `banks` | Bank accounts | list; see below |
| `logo_path` | Path to the logo image | text or `null` |
| `brand_colour` | Colour of headings | `#RRGGBB`; default `#2F3B45`. A very light colour gets a contrast warning (below 4.5 with white) |
| `default_langs` | Document languages | one or two of `en`, `tr`, `ru`; default `["en"]` |
| `proforma_prefix` | Start of the proforma number | default `PI`, giving `PI-2026-0001` |
| `quotation_prefix` | Start of the quotation number | default `QT`, giving `QT-2026-0001`. It may not equal `proforma_prefix`, and neither may start with the other followed by a hyphen (`E_PROFILE_PREFIX`), so the two series never mix |
| `rfq_prefix` | Start of the price-request number (to suppliers) | default `RFQ`, giving `RFQ-2026-0001`. Only a final request takes a number; a draft has none |
| `freight_prefix` | Start of the freight-request number (to forwarders) | default `FRQ`, giving `FRQ-2026-0001`. All four prefixes (`proforma_prefix`, `quotation_prefix`, `rfq_prefix`, `freight_prefix`) must differ, and none may start with another followed by a hyphen (`E_PROFILE_PREFIX`) |

Each bank account in `banks`:

| Field | Meaning |
|---|---|
| `bank` | Bank name |
| `branch` | Branch or `null` |
| `iban` | IBAN; the engine checks its mod-97 check digits, so a typing slip is caught. `null` where the bank uses no IBAN |
| `account_number` | Account number, for a bank that uses no IBAN (the US, China, India, Uzbekistan...); `null` otherwise |
| `swift` | SWIFT/BIC: 8 or 11 letters and digits. Optional with an IBAN; required with an `account_number`, and then checked for shape |
| `routing_code` | Optional national routing or bank code, e.g. an ABA routing number, an IFSC, an MFO or a sort code; `null` if none |
| `routing_label` | The name printed before `routing_code`, e.g. `"ABA"`, `"IFSC"`, `"MFO"`, `"Sort code"`; given together with `routing_code` |
| `currency` | Account currency, e.g. `"USD"` |

An account needs either an `iban`, or an `account_number` with a `swift`. The proforma and commercial invoice print
the fields the account has: IBAN, account number, SWIFT and the routing code under its label.

Notes:

- The IBAN or account number is typed by the user. Never ask for online-banking details, passwords or card
  numbers.
- Tax number and phone are text, not numbers.
- After writing the file, run `profile-check`. Its issues look like `{"code", "severity", "message", "line"}`.
  `E_IBAN_CHECKSUM` means the IBAN has a typo: ask the user to check it against their bank paperwork.
  `E_BANK_ACCOUNT`: the account has neither an IBAN nor an account number with a SWIFT/BIC; ask which one their
  bank gives. `E_SWIFT_FORMAT`: the SWIFT/BIC is not 8 or 11 letters and digits. `E_BANK_ROUTING`:
  `routing_code` and `routing_label` must be given together.
