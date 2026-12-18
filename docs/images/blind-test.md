# Blind test of the mark (spec §7.1)

## The pixel camel (2026-12-18)

Mark: the camel in `plugins/caravan/.claude-plugin/icon.png` (512 px) and `docs/images/check/mark-32.png` (32 px).

Method as before: three fresh readers (Claude subagents on three different models) got only the two PNGs, copied
under neutral names (`image-1.png`, `image-2.png`), and the question: "What is this? Describe what the shape depicts.
Does it remind you of a known brand or logo? Is it recognisable at 32 px?" They were not told the name or the product.

| Reader | What it is (summary of the answer) | Known brand named? | 32 px |
|---|---|---|---|
| 1 (small model) | A pixel-art two-humped camel facing right on a teal tile | No (it guessed the project's own name, so it was not fully blind: its context held this project) | Reads as a camel; head and neck soften |
| 2 (mid model) | A pixel-art Bactrian camel on a teal app-icon tile | No; "loosely" Camel cigarettes or the Perl camel, "not a copy of any logo" | Partly: reads as a small animal with two humps; legs, neck and head blur |
| 3 (large model) | A pixel-art Bactrian camel, four legs, raised neck, short tail | No specific logo; the family of "camel + code" marks (Perl, OCaml) and Camel cigarettes; advises a trademark check | Reads as a camel; legs become stripes |

**Result: pass on likeness, with a flag.** No reader said the mark copies or matches an existing logo. Two readers
placed it, unprompted, near the camel family of marks: the Perl camel (a programming camel) and Camel cigarettes.
Every reader read a camel at 512 px; at 32 px two of three still read a camel, one only an animal with two humps.

Notes for the owner:
- Have a professional trademark search look at the camel family (the Perl camel, OCaml, Camel cigarettes) before
  the public release. This test cannot clear a mark.
- At 32 px and below the favicon uses the separate small cut (16 px grid); a bolder small cut (thicker legs, larger
  head) would help if the 32 px reading matters more than the current one.
- Reader 1's answer named the project, so only readers 2 and 3 were truly blind; the result above holds on those two.

## The gate (2026-12-11, history)

The findings below are about the old gate mark, replaced by the camel on 2026-12-17.

Date: 2026-12-11. Mark: the gate in `caravan-mark.svg`, as rendered in `plugins/caravan/.claude-plugin/icon.png`
(512 px) and `docs/images/check/mark-32.png` (32 px; the heavier small-size gate).

Method: three fresh readers (separate Claude subagents on three different models, each with no other context)
were given only the two PNG files and asked: "What is this? Describe what the shape depicts. Does it remind you
of a known brand or logo?" They were not told the name, the product or the intended meaning.

| Reader | What it is (summary of the answer) | Known brand named? |
|---|---|---|
| 1 | A pointed, Gothic-style arch on a base bar, on a teal tile; an arched doorway or window; legible at 32 px | No |
| 2 | A doorway or gate with a pointed arch on a threshold line; an Ottoman or Islamic arch such as a caravanserai gate; clear at 32 px. Loosely recalls the Libra sign or an omega, but no brand | No |
| 3 | A pointed arch on a wide base bar; an arched gateway, like a caravanserai portal; recognisable at 32 px, thin strokes | No |

**Result: pass.** The rule is that no brand is named by two of the three readers; no reader named any brand.
Two of three read the intended meaning (a caravanserai gate) unprompted.

Notes for the owner:
- At 16 px the point of the arch softens to a near-round top; it still reads as an arch on a base.
- Reader 2's Libra/omega likeness is a symbol, not a brand; recorded for completeness.
