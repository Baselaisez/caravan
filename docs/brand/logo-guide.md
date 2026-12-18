# Caravan logo: usage guide

The mark is a **pixel camel**: one Bactrian camel, the two-humped camel of the Silk Road caravans that the name
Caravan recalls (*kervan* in Turkish), drawn on a pixel grid. The owner asked for "a digital view of a traditional caravan" and chose this
direction on 2026-12-17. It replaces the caravanserai gate. The teal tile and the sand colour stay the same.

## The files

| File | Use |
|---|---|
| `docs/images/caravan-mark.svg` | The mark on its teal tile, master (512 px; plugin icon) |
| `docs/images/caravan-mark-small.svg` | The small cut on the 16 px grid, for 16 to 47 px |
| `docs/images/caravan-banner.svg`, `social-preview.png` | Horizontal lockup: mark, wordmark "Caravan", subtitle |
| `kit/caravan-camel.svg`, `kit/caravan-camel-small.svg` | The camel alone, teal on a light background |
| `kit/symbol/caravan-camel-white.svg` / `-black.svg` | One-colour, for dark or for black-only printing |
| `kit/symbol/caravan-camel-mono-0e4744.svg` / `-mono-e3a36b.svg` | One-colour in teal or in sand |
| `kit/symbol/favicon.ico`, `favicon-16/32/48.png`, `favicon.svg` | Browser tab, from the small cut |
| `kit/symbol/apple-touch-icon.png`, `icon-192/512.png`, `maskable-512.png`, `site.webmanifest`, `head-snippet.html` | Web and app icons |
| `kit/board/slide-03.png`, `slide-04.png` | The idea, and the mark in use (README, app icon, website, terminal, sticker, social) |

The marks and the banner are built by `tools/brand/build_mark.py`, which is deterministic. `tests/test_brand.py`
checks that the committed SVGs equal a fresh build and that the camel's cells equal the agreed rows.

## Colour

| Name | HEX | RGB | Use |
|---|---|---|---|
| Teal | `#0E4744` | 14 71 68 | the tile; the camel on light backgrounds |
| Sand | `#E3A36B` | 227 163 107 | the camel on teal; the subtitle |
| Paper | `#F6F1E7` | 246 241 231 | the wordmark on teal; light backgrounds |

Sand on teal has a contrast of 4.85 and paper on teal of 9.3, as `build_mark.py` prints. Print values (CMYK,
Pantone) are not chosen yet; ask for a proof before printing.

## Rules

- **Clear space:** keep at least three camel cells clear on every side: a quarter of the camel's height. On the tile,
  the tile is the clear space.
- **Sizes:** use `caravan-mark.svg` from 48 px up and `caravan-mark-small.svg` from 16 to 47 px. Below 16 px, use
  nothing. Scale the mark only by whole multiples of its grid where you can (64, 128, 256, 512 px for the mark;
  16, 32 px for the small cut), so the pixel edges stay sharp.
- **Backgrounds:** sand on the teal tile (first choice); teal camel on paper or white; white camel on teal or a dark
  photo area; black where only one ink is possible.
- **The camel faces right**, the way the reader reads: do not mirror it for a right-to-left page.

## Do not

- smooth the pixels, round the humps or add an outline, a shadow or a gradient;
- rotate, stretch or recolour it outside the colours above;
- set the wordmark in another typeface or move it closer to the camel than the banner shows;
- scale it to an off-grid size where a crisp edge matters (the favicon, the plugin icon).

## Open

- Blind test (2026-12-18, `docs/images/blind-test.md`): read as a camel, no logo copied; two readers placed it near
  the Perl camel and Camel cigarettes, so a trademark search before release is advised.
- No trademark search has been made for the mark (see `docs/publishing.md`).
