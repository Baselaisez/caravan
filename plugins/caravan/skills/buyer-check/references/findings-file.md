# The findings file

`buyer report` reads one JSON file that the skill writes: what the web search found and what the user decided.
The engine adds the screen, LEI and national-list results itself and checks the whole report. Save it as
`caravan-data/drafts/<buyer>-findings.json`, UTF-8. Every key is optional, but a report with no findings says so.

```
{
  "verdict": "proceed with checks",          // optional: proceed | proceed with checks | stop (a proposal)
  "summary": "text",                          // optional
  "findings": [ {"tier": "...", "text": "...", "source": "...", "date": "YYYY-MM-DD"} ],
  "red_flags": ["text"],
  "questions": [ {"question": "...", "decision": "..."} ],
  "red_lines": [ {"condition": "...", "why": "...", "met": false} ],
  "resolutions": [ {"list": "...", "ref": "...", "resolution": "...", "source": "...", "date": "YYYY-MM-DD"} ],
  "analysis": ["text"],
  "recommendations": ["text"],
  "limits": ["text"]
}
```

| Key | Meaning |
|---|---|
| `verdict` | Your proposal only. The engine caps it: never `proceed` while a list is not checked (a missing national-list record counts) or a hit is unresolved. Leave it out to let the engine choose: with no proposal the engine never gives `proceed`. A red line with `met: true` makes the verdict `stop`. A verdict word other than the three is `E_FINDINGS_INVALID` |
| `findings[].tier` | `VERIFIED`, `MEDIUM`, `LOW` or `DATA GAP` (see `tiers-and-questions.md`); another word is refused (`E_FINDING_TIER`) |
| `findings[].text`, `source`, `date` | what was found; the address or document; the day it was read. A finding that is not a `DATA GAP` needs its source |
| `red_flags` | short texts: things that worry you, each also a finding |
| `questions[]` | a meeting question and the `decision` its answer changes. A bare text is accepted but each question should name its decision |
| `red_lines[]` | `condition` that would stop the deal, `why`, and `met` (`true` only when the facts show it) |
| `resolutions[]` | one per possible match (all five fields needed, or `W_RESOLUTION_INCOMPLETE`): `list` is the list key from the screen or from the report's `unresolved[].list`: `un`, `ofac`, `eu`, `uk` or `national` (an older report may use another key: copy it as the report gives it); `ref` the hit's `ref`, `resolution` what was decided, with its `source` and `date`. For `national` the `ref` is `<list> <date>`: the list and the `checked_on` date of the check that counts (per list, the latest check date; on the same date a possible match counts). Copy both from `unresolved[]` |
| `analysis`, `recommendations`, `limits` | lists of short texts; `limits` says what was not or could not be checked |

A resolution that matches no hit (a wrong list key or ref, or a resolution of a list whose latest check is `none`, since then there is no hit) is ignored with the warning `W_RESOLUTION_UNMATCHED`, which names the list and ref; an incomplete one gives `W_RESOLUTION_INCOMPLETE`. Check the warnings after `buyer report`.

Sanctions-list hits and the CHPL warning are added by the engine; do not write them in `findings`.

## Example (demo company)

```json
{
  "verdict": "proceed with checks",
  "summary": "Xayoliy Savdo MChJ, Tashkent: registered importer; two sources agree on address and activity.",
  "findings": [
    {"tier": "VERIFIED", "text": "Registered as a limited liability company in Tashkent", "source": "national company register entry", "date": "2026-12-11"},
    {"tier": "MEDIUM", "text": "Website and a trade-fair listing give the same address and home-textile imports", "source": "company website; trade-fair exhibitor list", "date": "2026-12-11"},
    {"tier": "LOW", "text": "The company says it has imported for ten years", "source": "company website, own claim", "date": "2026-12-11"},
    {"tier": "DATA GAP", "text": "No court or complaint record could be searched in the national registers", "source": "", "date": ""}
  ],
  "red_flags": ["No named contact person on the website"],
  "questions": [
    {"question": "Who signs the contract and who pays?", "decision": "Whether payment terms need a letter of credit"},
    {"question": "Is the goods' final destination Uzbekistan?", "decision": "Whether the end-use clause is needed"}
  ],
  "red_lines": [
    {"condition": "The payer is a third party in another country", "why": "The origin of funds cannot be checked", "met": false}
  ],
  "resolutions": [
    {"list": "uk", "ref": "EXAMPLE-0001", "resolution": "Different company: other country and tax number", "source": "entry address compared with the buyer's registration", "date": "2026-12-11"}
  ],
  "analysis": ["Registration and website agree; nothing found that points to a sanctioned entity."],
  "recommendations": ["Ask for the registration certificate before the proforma"],
  "limits": ["Web search only; no site visit; a name match on a list is a possible match, not a ruling"]
}
```

The engine can answer `E_NO_SCREEN` (no `buyer screen` yet), `E_BUYER_FILE_INVALID` (a saved screen, LEI or national-list
file is damaged: run that step again) and `E_FINDINGS_INVALID` (the message names the part to fix).
