# Runtime spike, 2026-12-05

Question: does Python run, is there internet access, and does `${CLAUDE_PLUGIN_ROOT}` resolve, in Claude Code
and in Cowork? Also: may the engine fetch HS-6 descriptions at run time?

Status: local run done. Claude Code plugin path and Cowork are **pending, owner step**. Every decision
below is **provisional until the owner's Cowork run**.

## Results

| Environment | Python command | Version | cwd writable | Plugin root resolved |
|---|---|---|---|---|
| This machine, Claude Code session (direct run) | `python` (a virtual-env Python 3.13.13 on PATH) | 3.13.13 | yes | n/a (script run by path; `plugin_root` derived from `__file__`) |
| Claude Code, installed plugin | pending, owner step | | | pending, owner step |
| Cowork | pending, owner step | | | pending, owner step |

Network, GET with a 10-second timeout (status / bytes):

| URL | This machine | Claude Code plugin | Cowork |
|---|---|---|---|
| Comtrade preview (`.../public/v1/preview/C/A/HS?reporterCode=860&period=2023&cmdCode=6302&flowCode=M`) | 200 / 30355 | pending | pending |
| Comtrade `.../files/v1/app/reference/HS.json` | 200 / 1952940 | pending | pending |
| ECB `eurofxref-daily.xml` | none: SSL certificate verify failed (local issuer certificate missing in this Python) | pending | pending |
| TCMB `kurlar/today.xml` | none: TLS handshake timed out | pending | pending |
| CBU `cbu.uz/ru/arkhiv-kursov-valyut/json/` | 200 / 25466 | pending | pending |

The ECB and TCMB failures are on this machine's Python and network, not shown to be the sites' fault. The
ECB error points at a missing CA bundle in this Python build (the interpreter is a virtual-env Python on PATH, not a system install;
this is a guess, not checked). The TCMB timeout is a single attempt. Neither is retried or fixed here.

## Comtrade terms for reference files (read 2026-12-05)

- Reference list page: https://uncomtrade.org/docs/list-of-references-parameter-codes/ lists `HS.json`
  and its URL. It states no licence or reuse terms for the file.
- Policy: https://uncomtrade.org/docs/policy-on-use-and-re-dissemination/ speaks of "UN Comtrade data"
  (internal use only; re-dissemination needs permission and a subscription). It does not mention reference
  tables or classifications separately, and does not say whether a user's own software may fetch files.
- Licence agreement: https://comtrade.un.org/en/license-agreement, section 5 (Usage): copying, "automated
  browsing or downloading" and redistribution of "any material" are prohibited without prior written
  permission of the United Nations, except where applicable law permits. Reference tables are not named.

Note: these terms were read through a fetch tool's extract of each page, not the raw page text. The full terms
must be read before Plan 3 relies on Comtrade.

Reading: **unclear.** The licence text on its face covers automated downloading of any material, and nothing
carves out the reference files. I did not guess a permission. Asking the Comtrade help desk would settle it.
The repo also stays clear of WCO HS texts (see `CLAUDE.md`).

## Decisions (provisional until the owner's Cowork run)

- **Python command order for the skills:** `python3`, then `python`, then `py -3`. Only `python` is
  confirmed (this machine). Provisional until the owner's Cowork run.
- **Fetch path:** provisional: Claude's web tools download to `caravan-data/fetched/`, the engine reads the
  file, because ECB and TCMB already failed from this machine (Comtrade and CBU were reachable). This flips
  to "engine fetches" if the owner's Cowork run reaches all the URLs. Either way the engine must handle a
  failed fetch (a missing CA bundle is a real case).
- **HS-6 description source:** **packs only.** Both Comtrade URLs were reachable here, but the terms do not
  clearly allow run-time fetching, so the rule's "reachable and allowed" test is not met. Provisional until
  the owner's Cowork run, and until the terms are clarified.
- **Gate:** if Cowork cannot run Python at all, stop and bring it to the owner. Approach B then works in
  Cowork only through the "not machine-checked" fallback, and the owner decides whether that is acceptable.
  Not yet testable.

## Owner steps (pending)

In the commands below, replace `%USERPROFILE%` with your actual user folder path (for example
`C:\Users\<you>`). Claude Code slash commands do not expand environment variables, and `%USERPROFILE%` is
cmd.exe syntax, so type the literal path.

The spike plugin is in `%USERPROFILE%\kervan-spike\` (marketplace at that folder, plugin in `kervan-spike/`
inside it, zip at `%USERPROFILE%\kervan-spike\kervan-spike.zip`). It stays until you have run it.

Claude Code plugin path:

1. In a Claude Code session: `/plugin marketplace add %USERPROFILE%\kervan-spike`
2. `/plugin install kervan-spike@kervan-spike`
3. Ask: "run the kervan spike".
4. Note whether `${CLAUDE_PLUGIN_ROOT}` resolved (the `plugin_root` field should show a real folder), and which
   command worked. Paste the JSON back.
5. Then `/plugin uninstall kervan-spike@kervan-spike` and `/plugin marketplace remove kervan-spike`.

Cowork:

1. Use `%USERPROFILE%\kervan-spike\kervan-spike.zip` (literal path, as above).
2. Add it to Cowork through its plugin settings. Write down the exact menu path you used.
3. Open a Cowork task on an empty scratch folder and ask: "run the kervan spike".
4. Paste the output back.
5. If Cowork cannot load a local plugin: paste `scripts/probe.py` into a Cowork chat, ask Cowork to save and
   run it, and note that the plugin path is untested.
