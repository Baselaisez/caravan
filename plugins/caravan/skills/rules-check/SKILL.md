---
name: rules-check
description: Checks what the rules say before goods ship, on the data the user gives. Three checks (the rule of origin an agreement of the destination pack records, the product requirements the destination pack records, such as certificates, label language and marking, and a first-pass screen against dual-use control lists the user imported) with what each did not check. Use when the user says "menşe kuralı", "etikette ne yazmalı", "ihracat kontrolü", "does this meet the origin rule?", "what must the label say?", "is this dual-use?", "какие требования к маркировке?", or "экспортный контроль".
---

# Rules check

Three read-only checks over records the user holds. Each writes a result file in the shipment folder, and the deal page
shows it (`deal page`). None of them decides anything: Caravan reports what the pack or the imported list records, on the
data the user gave, and the user (or a specialist) decides.

Conversation follows the user's language; these instructions are English. Find Python as in the `setup` skill, then
`<python> "<plugin>/scripts/caravan_cli.py" <command> --data caravan-data`. It prints one JSON object and exits 0, 2
(blocked, nothing written) or 1 (crash). Details and fields: `references/rules.md`.

## Rules

- **Use only these words.** The strongest results are "meets the rule on the data given", "no discrepancy found in the
  checks Caravan ran" and "no hit in the lists you imported on <date>". Each comes with what was not checked: say it, in
  the same breath. Never say "originating", "compliant", "not controlled", "cleared", "no licence needed" or "nothing
  required".
- **Silence is not "none".** No requirement row, no agreement rule, no imported list: say "nothing recorded in the <CC>
  pack; check your rules" or "not screened". Never turn it into "none required".
- **A mark `[TO CONFIRM]` stays.** If the pack marks a fact to confirm (an authority, a catch-all wording), show it with
  the mark. Never fill it in from memory.
- **Every date is "as of" a day.** Pass `--as-of YYYY-MM-DD` (today when the user does not say).
- **The pack and the list are the user's sources.** Caravan ships no control list. Do not type list entries from memory
  and do not paraphrase a published list; the user imports their own file.
- **Caravan files nothing.** It never applies for a certificate, a licence or a ruling. Next steps are the user's.

## 1. Origin

Needs a bill of materials (BOM) for the product and an agreement in the destination pack.

1. **Fill the BOM with the user, one material at a time:** the material's HS code, its value as a plain decimal
   in text (`"2.10"`), its currency, and where it comes from (a country, or `unknown`). Read the BOM back; **the user confirms it
   before you save it** (`origin bom --sku <sku> --file <bom.json>`). An unknown origin stays `unknown`; do not guess.
2. `origin check --shipment <id> --line <n> --agreement <id> --basis exw|fob --price <unit price> --as-of <day>`.
3. Report the verdict field as written: `met` ("meets the rule on the data given"), `not_met` or `cannot_tell`, with the
   materials that decided it and the list of what was not checked. If the pack records a duty for the line, give the duty
   saved as a figure of the run, not a promise of a refund.

## 2. Product requirements

`requirements show --shipment <id> --as-of <day> [--lang en]`. Give each line's rows exactly as the pack records them
(kind, requirement, language, source, the day it was checked). A row marked stale (checked over 12 months before the
day) or to confirm is said so. A line with no row: "nothing recorded in the <CC> pack; check your rules".

For "what must the label say?": read the `label_language` and `marking` rows aloud and name their source. If there is no
such row, say so and send the user to the destination's own authority.

## 3. Export control (dual-use), first pass

1. **List.** Ask whether the user has imported a list. If not, ask them for their own CSV file (columns
   `entry,hs_codes,keywords,note`, codes and keywords separated by `;`), its name, where it was published, and its
   publication date. Then `controls import <file> --list "<name>" --source <url> --published <day>`.
2. `controls status --as-of <day>` shows each list's age. A list published more than 90 days before the day gives
   `W_CONTROL_LIST_OLD`: tell the user, and suggest they look for a newer list.
3. `controls screen --shipment <id> --as-of <day>` gives, per line, a hit from an HS-code prefix match, a whole-word
   keyword in the description, or the CHPL flag. Report:
   - **possible hit:** the list, the entry, and the authority named in the origin pack (or "your export-control
     authority" when there is no origin pack). Say it is a possible hit to check, not a finding.
   - **no hit in <lists> imported on <dates>**, followed by what was not checked (the words come with the result).
   - **partly screened:** a line with no HS code, a malformed one or no description cannot be screened; it is named
     with its cause and the result is never "no hit" while such a line is open. Ask the user for the missing data.
   - **not screened:** no list is imported.
4. The result is a first pass. It is not a statement that goods are free of control, and it does not look at end use or
   end user.

## Next steps

Offer `deal page --shipment <id>` to see the three results with the other checks. For a possible hit or a `cannot_tell`,
the next step is the user's: the authority, a specialist, or more data (a BOM line, an HS code).
