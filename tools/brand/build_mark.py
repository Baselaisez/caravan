"""Build Caravan's mark, small-size mark and banner as SVG files with paths only (spec 7.1, Task 13).

Usage: python tools/brand/build_mark.py [--out DIR]   (default DIR: docs/images)

Writes caravan-mark.svg (the pixel camel on the teal tile, 512 px), caravan-mark-small.svg (the same camel in
4-unit cells on a 16 px pixel grid, for the 16 and 32 px views) and caravan-banner.svg (1280 x 640: camel, wordmark
"Caravan", subtitle "the export desk for Claude"), then prints the WCAG contrast of the palette pairs.

No font is used or embedded: the letters are drawn here from rectangles, slanted strokes and elliptical
ring segments (owner decision 4, "drawn letters"). Every shape is a filled path; overlapping shapes join
under the default nonzero fill rule. Output is deterministic (fixed rounding, no dates, no randomness).
Stdlib only.
"""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

TEAL = "#0E4744"
SAND = "#E3A36B"
COPPER = "#A65A26"
PAPER = "#F6F1E7"
INK = "#1C2422"
WHITE = "#FFFFFF"

# (foreground, background, ratio rounded to one decimal) as listed in spec 7.1.
CONTRAST_TABLE = (
    (TEAL, PAPER, 9.3),
    (TEAL, WHITE, 10.5),
    (SAND, TEAL, 4.9),
    (COPPER, PAPER, 4.5),
    (COPPER, WHITE, 5.1),
    (INK, PAPER, 14.1),
)


# ---------------------------------------------------------------- contrast (WCAG 2.x)

def _channel(value):
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_colour):
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(fg, bg):
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- number formatting

def num(value):
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


# ---------------------------------------------------------------- the camel
# A pixel-art Bactrian camel, "a digital view of a traditional caravan". Each '#' is one square cell.

CAMEL_REGULAR = (
    "...........###.",
    "...........####",
    "..##...##..##..",
    ".####.####.##..",
    "#############..",
    ".############..",
    ".############..",
    "..##########...",
    "..#.#....#.#...",
    "..#.#....#.#...",
    "..#.#....#.#...",
    "..#.#....#.#...",
)
CAMEL_SMALL = (
    ".........##.",
    ".........###",
    "..#...#..#..",
    ".###.###.#..",
    "##########..",
    ".#########..",
    ".#.#...#.#..",
    ".#.#...#.#..",
)
# (rows, cell size, origin x, origin y) on the 64-unit tile. The small one has every edge on a 4-unit step,
# which is one pixel at 16 px.
REGULAR = dict(rows=CAMEL_REGULAR, cell=3, x=10, y=14)
SMALL = dict(rows=CAMEL_SMALL, cell=4, x=8, y=16)
BANNER_CELL = 16  # banner camel: 240 x 192 px, a whole number of px per cell


def camel_path(rows, cell, x, y):
    """One rectangle per horizontal run of cells, rows top to bottom, integer coordinates."""
    parts = []
    for r, row in enumerate(rows):
        c = 0
        while c < len(row):
            if row[c] != "#":
                c += 1
                continue
            start = c
            while c < len(row) and row[c] == "#":
                c += 1
            x0, x1 = x + start * cell, x + c * cell
            y0 = y + r * cell
            parts.append(f"M{num(x0)} {num(y0)}H{num(x1)}V{num(y0 + cell)}H{num(x0)}Z")
    return "".join(parts)


def mark_svg(camel, size=512):
    tile = (f'<path fill="{TEAL}" d="M14 0H50A14 14 0 0 1 64 14V50A14 14 0 0 1 50 64H14'
            f'A14 14 0 0 1 0 50V14A14 14 0 0 1 14 0Z"/>')
    path = f'<path fill="{SAND}" d="{camel_path(**camel)}"/>'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 64 64">'
        f"<title>Caravan</title>{tile}{path}</svg>\n"
    )


# ---------------------------------------------------------------- drawn letters
# Glyph space: y up, baseline 0. A glyph is (advance, [contours]); a contour is a list of (x, y) points.
# Positive contours are counter-clockwise (y up); holes are clockwise. All shapes are unioned by nonzero fill.

def _area(points):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1])) / 2


def _positive(points):
    return points if _area(points) > 0 else points[::-1]


def rect(x0, y0, x1, y1):
    return [_positive([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])]


def poly(*points):
    return [_positive(list(points))]


def slant(top_x, top_y, bottom_x, bottom_y, width_top, width_bottom=None):
    """A straight stroke between two centre points, measured horizontally."""
    wb = width_top if width_bottom is None else width_bottom
    return poly((bottom_x - wb / 2, bottom_y), (bottom_x + wb / 2, bottom_y),
                (top_x + width_top / 2, top_y), (top_x - width_top / 2, top_y))


def _ellipse(cx, cy, rx, ry, a0, a1, steps):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps))) for i in range(steps + 1)]


def ring(cx, cy, rxo, ryo, rxi, ryi, a0=0.0, a1=360.0):
    """An elliptical band between an outer and an inner ellipse, from angle a0 to a1 (degrees, counter-clockwise).

    Different horizontal and vertical band widths give the thick-and-thin stress of a serif.
    """
    steps = max(8, int(abs(a1 - a0) / 5))
    if abs(a1 - a0) >= 360:
        outer = _ellipse(cx, cy, rxo, ryo, 0, 360, 72)[:-1]
        inner = _ellipse(cx, cy, rxi, ryi, 0, 360, 72)[:-1]
        return [_positive(outer), _positive(inner)[::-1]]
    outer = _ellipse(cx, cy, rxo, ryo, a0, a1, steps)
    inner = _ellipse(cx, cy, rxi, ryi, a0, a1, steps)[::-1]
    return [_positive(outer + inner)]


def disc(cx, cy, r):
    return [_positive(_ellipse(cx, cy, r, r, 0, 360, 36)[:-1])]


# Serif wordmark metrics (units): x-height 500, cap height 700, thick stem 84, hairline 30, serif 28 high.
XH, CAP, STEM, SERIF = 500, 700, 84, 28


def serif_glyphs():
    g = {}
    # C: stressed open bowl (thick sides, hairline top and bottom), a vertical beak serif at the top terminal.
    c = ring(340, 350, 300, 362, 212, 332, 40, 320)
    top = lambda x: 350 + 362 * math.sqrt(1 - ((x - 340) / 300) ** 2)  # noqa: E731  (outer edge of the bowl)
    c += poly((534, 470), (570, 470), *[(x, top(x)) for x in (570, 561, 552, 543, 534)])
    g["C"] = (600, c)
    # r: stem, top-left and foot serifs, shoulder with a ball terminal.
    r = rect(40, 0, 124, XH) + rect(-4, XH - SERIF, 124, XH) + rect(-4, 0, 196, SERIF)
    r += ring(250, 350, 140, 160, 90, 128, 40, 168)
    r += disc(338, 432, 40)
    g["r"] = (380, r)
    # v: thick left stroke, hairline right stroke, top serifs.
    v = slant(90, XH, 222, 0, 86, 56) + slant(372, XH, 238, 0, 32)
    v += rect(10, XH - SERIF, 176, XH) + rect(318, XH - SERIF, 430, XH)
    g["v"] = (440, v)
    # a: double-storey; stem, hook with a ball terminal, stressed lower bowl, foot spur.
    a = rect(296, 0, 376, 330)
    a += ring(225, 330, 151, 180, 71, 148, 0, 152)
    a += disc(112, 400, 44)
    a += ring(206, 138, 146, 148, 70, 118)
    a += rect(296, 0, 420, SERIF)
    g["a"] = (450, a)
    # n: stem, shoulder, second stem, serifs.
    n = rect(40, 0, 124, XH) + rect(-4, XH - SERIF, 124, XH) + rect(-4, 0, 168, SERIF)
    n += ring(212, 310, 172, 200, 88, 166, 0, 150)
    n += rect(300, 0, 384, 310) + rect(256, 0, 428, SERIF)
    g["n"] = (430, n)
    return g


# Sans subtitle metrics (units): x-height 500, ascender 720, one stroke width 70.
SANS = 70


def sans_glyphs():
    g = {}
    w = SANS
    g[" "] = (220, [])
    g["l"] = (150, rect(40, 0, 40 + w, 720))
    g["t"] = (290, rect(100, 0, 100 + w, 640) + rect(30, XH - w, 270, XH))
    g["f"] = (300, rect(100, 0, 100 + w, 590) + ring(270, 590, 170, 140, 100, 70, 50, 180)
              + rect(30, XH - w, 290, XH))
    g["h"] = (490, rect(40, 0, 40 + w, 720) + ring(245, 280, 205, 230, 135, 160, 0, 180)
              + rect(380, 0, 380 + w, 280))
    g["u"] = (490, rect(40, 220, 40 + w, XH) + ring(245, 220, 205, 230, 135, 160, 180, 360)
              + rect(380, 0, 380 + w, XH))
    g["e"] = (520, ring(250, 250, 230, 260, 160, 190, 0, 320) + rect(25, 215, 480, 285))
    g["o"] = (520, ring(250, 250, 230, 260, 160, 190))
    g["a"] = (520, ring(245, 250, 225, 260, 155, 190) + rect(400, 0, 400 + w, XH))
    g["d"] = (520, ring(250, 250, 225, 260, 155, 190) + rect(405, 0, 405 + w, 720))
    g["p"] = (530, rect(40, -200, 40 + w, XH) + ring(265, 250, 225, 260, 155, 190))
    g["r"] = (350, rect(40, 0, 40 + w, XH) + ring(245, 280, 205, 230, 135, 160, 55, 180))
    g["x"] = (480, slant(440, XH, 40, 0, 90) + slant(40, XH, 440, 0, 90))
    g["k"] = (470, rect(40, 0, 40 + w, 720) + slant(430, XH, 80, 170, 102)
              + poly((200, 290), (250, 340), (470, 0), (370, 0)))
    g["s"] = (470, ring(235, 362.5, 195, 147.5, 125, 77.5, 25, 270)
              + ring(235, 137.5, 195, 147.5, 125, 77.5, -155, 90))
    g["C"] = (680, ring(345, 350, 310, 360, 240, 290, 45, 315))
    return g


def text_path(text, glyphs, x, baseline, scale, tracking=0.0):
    """Lay out `text` from (x, baseline) in SVG pixels; returns (path data, width in pixels)."""
    parts = []
    pen = 0.0
    for ch in text:
        advance, contours = glyphs[ch]
        for contour in contours:
            pts = [(x + (pen + px) * scale, baseline - py * scale) for px, py in contour]
            parts.append("M" + "L".join(f"{num(px)} {num(py)}" for px, py in pts) + "Z")
        pen += advance + tracking
    return "".join(parts), (pen - tracking) * scale


def banner_svg():
    width, height = 1280, 640
    word_scale = 0.2       # x-height 100 px, cap height 140 px
    sub_scale = 0.052      # x-height 26 px
    sub_drop = 74          # subtitle baseline below the wordmark baseline
    serif, sans = serif_glyphs(), sans_glyphs()
    _, word_w = text_path("Caravan", serif, 0, 0, word_scale, tracking=10)
    _, sub_w = text_path("the export desk for Claude", sans, 0, 0, sub_scale, tracking=40)
    # The camel sits where the old mark stood: that slot ran from the top of the capital to the subtitle's baseline
    # and was 1.0349 times as wide as tall. The camel block is centred on the slot's centre.
    block_h = CAP * word_scale + sub_drop
    slot_w = 1.034871937 * block_h
    gap = 56
    text_w = max(word_w, sub_w)
    left = (width - (slot_w + gap + text_w)) / 2
    top = (height - block_h) / 2
    text_x = left + slot_w + gap
    baseline = top + CAP * word_scale
    word_d, _ = text_path("Caravan", serif, text_x, baseline, word_scale, tracking=10)
    sub_d, _ = text_path("the export desk for Claude", sans, text_x + 4, baseline + sub_drop, sub_scale, tracking=40)
    cell = BANNER_CELL
    rows = REGULAR["rows"]
    camel_d = camel_path(rows, cell, round(left + slot_w / 2 - len(rows[0]) * cell / 2),
                         round(top + block_h / 2 - len(rows) * cell / 2))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"><title>Caravan, the export desk for Claude</title>'
        f'<path fill="{TEAL}" d="M0 0H{width}V{height}H0Z"/>'
        f'<path fill="{SAND}" d="{camel_d}"/>'
        f'<path fill="{PAPER}" d="{word_d}"/>'
        f'<path fill="{SAND}" d="{sub_d}"/></svg>\n'
    )


def build(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "caravan-mark.svg": mark_svg(REGULAR),
        "caravan-mark-small.svg": mark_svg(SMALL, size=32),
        "caravan-banner.svg": banner_svg(),
    }
    for name, svg in files.items():
        (out_dir / name).write_bytes(svg.encode("utf-8"))
    return sorted(files)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "docs" / "images"))
    args = parser.parse_args(argv)
    for name in build(args.out):
        print(f"wrote {Path(args.out) / name}")
    print("WCAG contrast (spec 7.1 table):")
    ok = True
    for fg, bg, expected in CONTRAST_TABLE:
        ratio = contrast(fg, bg)
        match = round(ratio, 1) == expected
        ok = ok and match
        print(f"  {fg} on {bg}: {ratio:.3f} -> {round(ratio, 1)} (spec {expected}) {'ok' if match else 'MISMATCH'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
