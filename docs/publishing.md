# Publishing checklist (for the owner)

Each step needs the owner's explicit OK, and nothing is pushed, published or sent before it. The order is the
design's (spec §11), with the extra steps the build added. State on 2026-12-18; tick a step only when it is
done, with the date.

| # | Step | State |
|---|---|---|
| 1 | Owner reports the employer's OK (2026-12-18) | done 2026-12-18 |
| 2 | Trademark search for "Caravan" (TÜRKPATENT and the main export markets) before registering anything; the earlier search was for the old Turkish name, held there as a food mark (class 30). Possible confusion: a company called Caravan AI publishes a Claude Code plugin named `caravan-call-skills` | open |
| 3 | Copyright reading for the Türkiye pack: may the GTİP list ship (FSEK Art. 31)? Our reading is no, so the pack builds it on the user's computer | open, see `[TO CONFIRM]` item 1 below |
| 4 | GitHub handle and commit email chosen; every commit's author rewritten before the first push | handle `Baselaisez`, email `63426284+Baselaisez@users.noreply.github.com` (2026-12-18); the public repo starts from one fresh commit of the current files, so no old commit, author or path is published |
| 5 | Review `docs/` before the repo goes public | done 2026-12-18: every tracked file scrubbed of the owner's work context, methods kept (see "`docs/` review") |
| 6 | Public GitHub repo `caravan` under the owner's account | done 2026-12-18: https://github.com/Baselaisez/caravan, one fresh commit 16995e0 from `main` 49d7e88; settings below still open |
| 7 | Listed in the owner's `mete-plugins` marketplace | done 2026-12-18: `claude-plugins` commit a642fe0, `git-subdir` entry (Baselaisez/caravan, `plugins/caravan`); install from it tested in a throwaway config |
| 8 | Submitted to Anthropic's plugin directory | in progress 2026-12-18: owner submits at claude.ai/directory/manage (Plugin package, repo Baselaisez/caravan, path `plugins/caravan`) |

Before step 6 also: the walk-throughs, the `[TO CONFIRM]` items and the name check below. The outside testers
come after publishing (owner's decision, 2026-12-18).

CI workflow (`.github/workflows/tests.yml`): updated 2026-12-12 to `actions/checkout@v7` and
`actions/setup-python@v7`, the current majors that day (latest releases v7.0.1 and v7.1.0), with Ubuntu pinned to
`ubuntu-24.04` because `ubuntu-latest` is now 26.04, which has no Python 3.9 builds; Python 3.9 and 3.12 on
Windows and Ubuntu. State: open until the first real CI run passes.

## Two outside testers (spec §9.9, after publishing)

Owner's decision (2026-12-18): testers try Caravan after it is published, and their reviews guide the next
version. Until then the README keeps its line "Not yet tried by exporters other than the author". At least two
exporters other than the owner try it, on their own computers with the
fictional demo company or made-up data (never their company data in an issue). For each, record: who (first
name or initials only, with their OK), the date, Claude Code or Cowork, the operating system and Python version,
the skills tried, what went wrong. Then update the README's "Quality" section: what it was tested on, and drop
the line "Not yet tried by exporters other than the author".

| Tester | Date | Where | Result |
|---|---|---|---|
| 1 | | | open |
| 2 | | | open |

## Walk-throughs (yours; no agent has run them)

The steps for each are in `progress.md`, "Open for the owner".

| Walk-through | State |
|---|---|
| Runtime spike: the plugin installed in Claude Code from a local path, and the spike in Cowork | open |
| Plan 1: setup with the demo company, proforma in English and Russian, final, packing list, print to PDF, the `.xlsx` opened in Excel | open |
| Plan 2: GTİP, landed cost to Tashkent, a quotation both ways, final, proforma from it, print to PDF | open |
| Plan 3: market research for HS 6302 → Uzbekistan, buyer check of the demo buyer, feasibility (the demo chain) | open |
| Cowork: install from the marketplace and one proforma (the README says Cowork is untested until this is done) | open |

## `[TO CONFIRM]` items

Readings that still need an official text or a specialist. Each is marked `[TO CONFIRM]` where it lives.

1. GTİP list: may it ship (FSEK Art. 31)? Caravan ships none and builds it locally until you say otherwise.
2. `packs/tr/texts.json`, `packs/tr/rules/e-invoice.md`: the KDV exemption text on an export invoice (code 301,
   "11/1-a Mal İhracatı", or more), and the rule for a seller not registered for e-Fatura. Updated 2026-12-12:
   code 301 is kept (secondary sources agree). The e-invoice text no longer gives a start date ("since 1 July
   2017" is gone); it names VUK General Communiqué No. 509, section IV.1.7.1, as amended by Communiqué No. 550
   (Official Gazette, 7 October 2023), and says to check the current start date and scope on ebelge.gib.gov.tr.
   Still open: an accountant's look at the whole text.
3. `packs/uz/rates.csv`, `packs/uz/rules/import.md`: whether the USD 2 per kg duty floor is on net or gross
   weight (the engine uses gross and warns). Still open (2026-12-12): no official text found states it, not
   ПП-3818 Annex 1 (edition of ПП-58 of 11.02.2026, which the pack cites), not Customs Code Art. 293. Ask a
   customs broker.
4. Settled 2026-12-12: Türkiye is on Uzbekistan's most-favoured-nation list (joint resolution No. 3267 of
   30.06.2020, https://lex.uz/docs/4911947), so the base rates apply. The pack notes that from 28.02.2026 goods
   without a certificate of origin may pay the extra duty under Customs Code Art. 300-1; keep the certificate of
   origin. The extra duty is not modelled.
5. Settled 2026-12-12: no chapter 63 good bears excise in Uzbekistan (Tax Code arts. 289-1 to 289-3).
6. `packs/uz/`: the BRV of 440,000 UZS from 01.09.2026 now cites Decree ПФ-115 of 23.06.2026, p. 3(б)(ii)
   (https://lex.uz/docs/8283656). The top clearance-fee band reads "1,000,000 and more", so exactly USD
   1,000,000 now gives 25 × BRV (it gave 20). Still open: whether each other band edge (10,000 to 500,000) belongs
   to the lower or the upper band; the edge values themselves are checked, and Caravan flags a value on one.
7. `scripts/caravan/data/chpl.json`: partly checked. On 2026-12-12 the 50 codes were compared with the UK
   government's HTML copy of the same list (codes and tiers match); the EU's own PDF was not read.
8. Settled 2026-12-12: `scripts/caravan/data/m49.json` was compared with Comtrade's reference lists. Comtrade 492
   is "Europe EU, nes", not Monaco (Monaco is reported within France, 251), so `MC` was removed and 492 is now the
   aggregate `AREA_EUROPE_EU_NES`; 192 country keys remain. 97 (`AREA_EU`) is a reporter code, not in the
   partner list.
9. The sanctions-list element names (the EU ones are the least certain): the first real `lists fetch` or
   `lists import` of each list is the test.
10. The optional end-use (no re-export) clause wording and the KDV note: a specialist's look.

## Name check

Searched 2026-12-12, by web search and on orginfo.uz (5 of 30 results readable):

- "Xayoliy Savdo MChJ" (the demo buyer): no company of that name was found. A similar but different name exists
  ("xayoliy" means imaginary; the similar name is a different word). The name stays.
- "Kurmaca Ev Tekstili A.Ş." (the demo seller): web search found nothing.
- MERSİS (Türkiye) was not searched: it needs a login. Left to you.

State: settled for the buyer; the seller's MERSİS search is open.

## Identity rewrite (step 4)

Every commit so far has the placeholder author set in this repo. Before the first push, rewrite the author and
committer of every commit to the name and email you choose. Do it on a fresh clone, never on your only copy,
with [git filter-repo](https://github.com/newren/git-filter-repo), in one run: a fresh clone needs no `--force`,
and a second run would. Written out here; nobody has run it.

Older commits still hold this PC's user folder path (in `docs/spikes/` and the plan files; the current files no
longer do, verified 2026-12-12). `--replace-text` removes it from every commit without dropping those files:
before the run, write `caravan-replace.txt` next to the clone (outside it) with one line,
`<your user folder path>==>%USERPROFILE%`, and afterwards check with `git log --all -p | grep -i "<your user
folder name>"` (no output).

Decide the `docs/` review (step 5) first. To drop `docs/superpowers/` from the history in the same run, keep the
`--path` line; otherwise delete it.

```
git clone --no-local <path-to-this-repo> caravan-publish && cd caravan-publish && git filter-repo \
  --name-callback 'return "<owner-name>".encode("utf-8")' \
  --email-callback 'return "<owner-email>".encode("utf-8")' \
  --replace-text ../caravan-replace.txt   --path docs/superpowers --invert-paths
git log --all --format='%an | %ae | %cn | %ce' | sort -u
```

Replace `<owner-name>` and `<owner-email>` inside the double quotes; a name with Turkish letters works as it is.
The last line must print one line, with your name and email only. Then set the same identity for this clone with `git config user.name` and
`git config user.email` before any new commit. The commit messages keep their `Co-Authored-By` lines; decide
whether to keep them before the rewrite.

## `docs/` review (step 5)

Everything in the repo becomes public, history included. You may keep design notes out of the public history.

| Folder or file | What it is | Suggested |
|---|---|---|
| `docs/images/`, `docs/samples/` | brand images, the README's sample documents | keep (the READMEs use them) |
| `docs/demo-company.md` | the fictional demo company and its name check | keep |
| `docs/publishing.md` | this checklist | keep; it names no employer (scrubbed 2026-12-18) |
| `docs/brand/` | the first brand sketch | your choice |
| `docs/research/` | the sources found for the packs and the data sources | your choice; it shows where each rule came from |
| `docs/spikes/` | the runtime spike notes | your choice |
| `docs/superpowers/` | the design spec and the build plans | keep; scrubbed of the owner's work context 2026-12-18, methods kept |

To drop a folder from the whole history, add a `--path <folder>` line to the single rewrite run above (one
`--path` line per folder, `--invert-paths` once), never a second run. Then run the tests and
`python tools/check_release.py` on the rewritten clone.

## When the repo goes public (step 6)

- Handle in the install lines: done 2026-12-18 (`Baselaisez`).
- Samples' note: settled 2026-12-12: the note "Fictional company: a sample made by Caravan from its demo data. Not
  a real offer or invoice." stays on the samples in `docs/samples/`; it stops a sample being mistaken for a real
  document.
- Author mark: settled 2026-12-12: no author mark; the drawn name does not match the chosen spelling. The author
  line at the bottom of both READMEs stays text only.
- Name spelling: settled 2026-12-12 (owner): "Mehmet Beyazit Mete" everywhere. The READMEs' author lines now
  match `LICENSE`, `plugins/caravan/LICENSE`, `.claude-plugin/marketplace.json` and
  `plugins/caravan/.claude-plugin/plugin.json`.
- Private vulnerability reporting: turned on 2026-12-18. Still to do: confirm the answer time `SECURITY.md` gives (the maintainer aims to answer within 14 days), or change it.
- Social preview: `docs/images/social-preview.png` uploaded 2026-12-18.
- CI: run #1 failed on Python 3.9 (24 errors, fixed in 1192966); run #2 passed on all four jobs (2026-12-18).
- After the first public run of `.github/workflows/tests.yml` (Python 3.9 and 3.12 on Windows and Ubuntu 24.04): if it
  passes, a tests badge may be added to both READMEs and the "Quality" lines may name what CI ran; if it fails,
  fix that first.
- Before tagging 0.1.0: set the date in `CHANGELOG.md`, and run the tests, `python tools/check_release.py`,
  `claude plugin validate --strict --profile directory plugins/caravan` and `python tools/clean_scan.py`.
