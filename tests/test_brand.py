"""Brand files (Task 13): clean SVGs, right PNG sizes, a deterministic build, the palette contrast table.

Stdlib only. Never calls Edge: the PNGs are checked as committed files.
"""
import re
import struct
import subprocess
import sys
import unittest

from tests.helpers import ROOT, temp_dir

IMAGES = ROOT / "docs" / "images"
BUILD = ROOT / "tools" / "brand" / "build_mark.py"
SVG_NAMES = ("caravan-mark.svg", "caravan-mark-small.svg", "caravan-banner.svg")
FORBIDDEN = ("<text", "font", "href", "<script")


def png_size(path):
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise AssertionError(f"{path.name} is not a PNG with an IHDR header")
    return struct.unpack(">II", data[16:24])


def build(out_dir):
    return subprocess.run([sys.executable, str(BUILD), "--out", str(out_dir)],
                          capture_output=True, text=True, encoding="utf-8")


class SvgCleanTests(unittest.TestCase):
    def test_listed_svgs_exist(self):
        for name in SVG_NAMES:
            self.assertTrue((IMAGES / name).is_file(), name)

    def test_svgs_have_paths_only(self):
        svgs = sorted(IMAGES.glob("*.svg"))
        self.assertTrue(svgs)
        for path in svgs:
            text = path.read_text(encoding="utf-8").lower()
            for word in FORBIDDEN:
                self.assertNotIn(word, text, f"{path.name} contains {word!r}")
            self.assertIn("<path", text, path.name)
            tags = set(re.findall(r"<([a-z]+)", text))
            self.assertLessEqual(tags, {"svg", "title", "path"}, path.name)


# The owner's pixel camel, copied from the spec (.superpowers/brand/camel-spec.md), not from the builder.
SPEC_REGULAR = (
    "...........###.", "...........####", "..##...##..##..", ".####.####.##..",
    "#############..", ".############..", ".############..", "..##########...",
    "..#.#....#.#...", "..#.#....#.#...", "..#.#....#.#...", "..#.#....#.#...",
)
SPEC_SMALL = (
    ".........##.", ".........###", "..#...#..#..", ".###.###.#..",
    "##########..", ".#########..", ".#.#...#.#..", ".#.#...#.#..",
)
SAND_PATH = re.compile(r'<path fill="#E3A36B" d="([^"]*)"/>')
RECT = re.compile(r"M(\d+) (\d+)H(\d+)V(\d+)H(\d+)Z")


def sand_cells(svg_text, cell, ox, oy, cols, rows):
    """Read the sand path back into a grid of '#' and '.', insisting on whole cells."""
    d = SAND_PATH.search(svg_text).group(1)
    rects = RECT.findall(d)
    assert "".join("M%s %sH%sV%sH%sZ" % r for r in rects) == d, "sand path is not plain rectangles"
    grid = [["."] * cols for _ in range(rows)]
    for x0, y0, x1, y1, x0b in map(lambda r: tuple(map(int, r)), rects):
        assert x0 == x0b and y1 - y0 == cell
        assert (x0 - ox) % cell == 0 and (x1 - ox) % cell == 0 and (y0 - oy) % cell == 0
        for c in range((x0 - ox) // cell, (x1 - ox) // cell):
            grid[(y0 - oy) // cell][c] = "#"
    return tuple("".join(row) for row in grid)


class CamelTests(unittest.TestCase):
    def test_regular_mark_is_the_spec_camel(self):
        text = (IMAGES / "caravan-mark.svg").read_text(encoding="utf-8")
        self.assertEqual(sand_cells(text, 3, 10, 14, 15, 12), SPEC_REGULAR)

    def test_small_mark_is_the_spec_camel(self):
        text = (IMAGES / "caravan-mark-small.svg").read_text(encoding="utf-8")
        self.assertEqual(sand_cells(text, 4, 8, 16, 12, 8), SPEC_SMALL)

    def test_small_mark_sits_on_the_16px_grid(self):
        text = (IMAGES / "caravan-mark-small.svg").read_text(encoding="utf-8")
        d = SAND_PATH.search(text).group(1)
        numbers = [int(n) for n in re.findall(r"\d+", d)]
        self.assertTrue(numbers)
        for n in numbers:
            self.assertEqual(n % 4, 0, n)


class PngSizeTests(unittest.TestCase):
    def test_icon_is_512(self):
        self.assertEqual(png_size(ROOT / "plugins" / "caravan" / ".claude-plugin" / "icon.png"), (512, 512))

    def test_social_preview_is_1280_by_640(self):
        self.assertEqual(png_size(IMAGES / "social-preview.png"), (1280, 640))

    def test_check_views(self):
        for px in (16, 32, 64):
            self.assertEqual(png_size(IMAGES / "check" / f"mark-{px}.png"), (px, px))


class BuildTests(unittest.TestCase):
    def test_build_is_deterministic_and_matches_committed(self):
        with temp_dir() as one, temp_dir() as two:
            for out in (one, two):
                result = build(out)
                self.assertEqual(result.returncode, 0, result.stderr)
            for name in SVG_NAMES:
                first = (one / name).read_bytes()
                self.assertEqual(first, (two / name).read_bytes(), name)
                self.assertEqual(first, (IMAGES / name).read_bytes(), f"{name} differs from the build")

    def test_banner_wordmark_is_caravan_and_fits(self):
        # Since the rename to Caravan (2026-12-18) the drawn serif needs a C, and the longer word must still fit.
        from tools.brand.build_mark import PAPER, banner_svg, serif_glyphs
        self.assertLessEqual(set("Caravan"), set(serif_glyphs()))
        svg = banner_svg()
        self.assertIn("<title>Caravan, the export desk for Claude</title>", svg)
        word = re.search(r'<path fill="%s" d="([^"]*)"/>' % PAPER, svg).group(1)
        xs = [float(x) for x in re.findall(r"[ML](-?[\d.]+) ", word)]
        self.assertGreaterEqual(min(xs), 64)
        self.assertLessEqual(max(xs), 1280 - 64)

    def test_contrast_matches_spec_table(self):
        from tools.brand.build_mark import CONTRAST_TABLE, contrast
        for fg, bg, expected in CONTRAST_TABLE:
            self.assertEqual(round(contrast(fg, bg), 1), expected, (fg, bg))


if __name__ == "__main__":
    unittest.main()
