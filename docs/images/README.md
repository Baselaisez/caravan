# Caravan's images

The mark, the banner and the PNGs made from them. Brand rules: spec §7.1
(`docs/superpowers/specs/2026-12-05-caravan-design.md`); the first sketch is in `docs/brand/caravan-brand-preview.html`.

| File | What it is | Size |
|---|---|---|
| `caravan-mark.svg` | The mark: a pixel-art Bactrian camel (15 × 12 cells of 3 units, "a digital view of a traditional caravan"), sand on the teal tile | 512 px, viewBox 64 |
| `caravan-mark-small.svg` | The same camel in 12 × 8 cells of 4 units, every edge on the 16 px pixel grid, for the 16 and 32 px views | 32 px, viewBox 64 |
| `caravan-banner.svg` | Banner: camel (16 px cells), wordmark "Caravan", subtitle "the export desk for Claude", on teal | 1280 × 640 |
| `social-preview.png` | The banner as a PNG, for the GitHub social preview | 1280 × 640 |
| `../../plugins/caravan/.claude-plugin/icon.png` | The plugin icon, from `caravan-mark.svg` (no wordmark, so it reads at small sizes) | 512 × 512 |
| `check/mark-64.png` | Check view, from `caravan-mark.svg` | 64 × 64 |
| `check/mark-32.png`, `check/mark-16.png` | Check views, from `caravan-mark-small.svg` | 32 × 32, 16 × 16 |
| `sample-proforma.png` | The README's sample: `docs/samples/proforma.html` on an A4 sheet | 794 × 1123 |

## How they are made

```
python tools/brand/build_mark.py     # writes the three SVGs, prints the contrast table
python tools/brand/render_png.py     # renders the PNGs with headless Microsoft Edge
python tools/brand/render_png.py --sample   # only sample-proforma.png, from docs/samples/proforma.html
```

`build_mark.py` is stdlib Python and deterministic: the same input gives the same bytes
(`tests/test_brand.py` checks that the committed SVGs match a fresh build, that each mark's sand path reads back into the camel's cell rows, and that the small mark's coordinates are all multiples of 4). The SVGs hold only `<svg>`,
`<title>` and `<path>` elements: no live text, no fonts, no links, no scripts. `render_png.py` finds Edge at
run time, uses a fresh temporary browser profile for each render and reads every PNG's size back from its
header.

## The letters: drawn, not set in a font

Spec §7.1 asks for the wordmark in an open-licence (OFL) serif, outlined to paths. The owner chose instead
"drawn letters" (decision 4, 2026-12-11): no font is downloaded, used or embedded. `build_mark.py` draws
every letter from rectangles, slanted strokes and elliptical ring segments:

- **Wordmark "Caravan"**: a simple serif grid (x-height 500, cap height 700 units) with thick stems, hairline
  joins and thin slab serifs, so it reads as a serif. Capital K because Caravan is a name.
- **Subtitle**: a simple geometric sans with one stroke width.

This is a deviation from spec §7.1, made by the owner's decision above.

## Colours (spec §7.1)

| Role | Hex | WCAG contrast (computed by `build_mark.py`) |
|---|---|---|
| Teal | `#0E4744` | 9.3 on paper, 10.5 on white |
| Sand | `#E3A36B` | 4.9 on teal (4.85) |
| Copper | `#A65A26` | 4.5 on paper, 5.1 on white |
| Paper | `#F6F1E7` | — |
| Ink | `#1C2422` | 14.1 on paper |

In the banner the wordmark is paper on teal (9.3) and the camel and subtitle are sand on teal (4.85).

## Checks

- 16 px view: the camel is still nameable as a camel, two humps and four legs (see `check/`). Edges fall on whole pixels at 16 px.
- Paths only: `grep -c "<text" docs/images/*.svg` gives 0 for every file.
- Blind readers (spec §7.1): the record is [blind-test.md](blind-test.md). It covers the camel (2026-12-18) and, as history, the old gate.
