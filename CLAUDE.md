# caravan

Caravan, "the export desk for Claude": a Claude plugin (Cowork and Claude Code) that takes an export desk from
market research to the proforma, with a small Python engine for every number and document, and country packs
for national rules. It will be public, so anything committed here is public. Read `progress.md` first for where
things stand. The approved design is in `docs/superpowers/specs/`, the plans in `docs/superpowers/plans/`.

## Commands (run from the repo root)

| Step | Command |
|---|---|
| Tests | `python -m unittest discover -s tests -t . -v` (one file: `python -m unittest tests.test_clean_scan -v`) |
| Validate | `claude plugin validate --strict --profile directory plugins/caravan` |
| Clean-data scan | `python tools/clean_scan.py` (`--staged` for the commit hook); needs env `CARAVAN_DENYLIST` (the old name `KERVAN_DENYLIST` still works as a fallback) |
| Eval check | `python tools/check_evals.py` (parse check only; exists from Task 11) |
| Enable the hook | `git config core.hooksPath tools/hooks` (once per clone) |

## Done =

engine tests pass + `claude plugin validate --strict` passes + the clean-data scan finds nothing + the
reviewer agent (`.claude/agents/caravan-verifier.md`, never the agent that built the change) says PASS.

## Rules

- No push, no publish, nothing sent to other people without the owner's explicit OK each time.
- Before any push, every commit's author is rewritten to the owner's chosen email. The repo-local email is a
  placeholder (`author-pending@example.invalid`). GitHub handle: `Baselaisez`; commit email: `63426284+Baselaisez@users.noreply.github.com`.
- **No company data**, not even in fixtures or comments: no employer, customer, supplier or person names, no
  real prices, balances or contacts, not the owner's private email. All examples use the fictional demo
  company. The clean-data scan reads a deny-list kept outside the repo.
- No UN Comtrade rows, sanctions-list copies, ICC Incoterms text or WCO HS texts in the repo (licences).
- Budget is $0 (owner, 2026-12-05): no `claude plugin eval`, no paid API calls, no paid data. Eval cases are
  written and checked to parse only.
- Write the success check before the change. Prove a fix with a test that fails before and passes after.
- Update `progress.md` after every task.

## Common mistakes

| Mistake | Do this instead |
|---|---|
| Python printing non-ASCII to a Windows console crashes (`cp1254` on the owner's PC, 2026-12-05) | `sys.stdout.reconfigure(encoding="utf-8")` at entry; open every file with `encoding="utf-8"` |
| `python -I` ignores `PYTHONIOENCODING` | Reconfigure stdout in code |
| Turkish letter case (`I`/`ı`, `İ`/`i`) handled by locale | Fold explicitly with a mapping table; never rely on the system locale |
| Money as floats | Integers in the smallest currency unit |
| HS codes as numbers | Strings, always |
| A sea-only Incoterms rule (FOB, CIF…) for an inland place such as Tashkent | Warn and suggest FCA, CPT or CIP |
| Hard-coded owner paths | Never; derive at run time |
