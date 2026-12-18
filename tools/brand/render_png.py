"""Render Caravan's SVGs to PNG with headless Microsoft Edge (Task 13).

Usage: python tools/brand/render_png.py            the brand PNGs below
       python tools/brand/render_png.py --sample   only the README's sample proforma (Task 14)

Writes:
  plugins/caravan/.claude-plugin/icon.png   512 x 512   from docs/images/caravan-mark.svg
  docs/images/social-preview.png           1280 x 640  from docs/images/caravan-banner.svg
  docs/images/check/mark-64.png            64 x 64     from docs/images/caravan-mark.svg
  docs/images/check/mark-32.png            32 x 32     from docs/images/caravan-mark-small.svg
  docs/images/check/mark-16.png            16 x 16     from docs/images/caravan-mark-small.svg
With --sample:
  docs/images/sample-proforma.png          794 x 1123  from docs/samples/proforma.html (A4 at 96 dpi, white,
                                                       with the 12 mm print margin added around the page)

Edge is found at run time (PATH, then the standard install folders under %PROGRAMFILES(X86)%,
%PROGRAMFILES% and %LOCALAPPDATA%). Each render uses a fresh temporary --user-data-dir, deleted afterwards,
so an open Edge window cannot take the job. Every PNG's width and height are read back from its IHDR header;
a mismatch is an error. Stdlib only. Exit codes: 0 done, 1 a render failed or has the wrong size, 2 no Edge.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "docs" / "images"

JOBS = (
    (IMAGES / "caravan-mark.svg", ROOT / "plugins" / "caravan" / ".claude-plugin" / "icon.png", 512, 512),
    (IMAGES / "caravan-banner.svg", IMAGES / "social-preview.png", 1280, 640),
    (IMAGES / "caravan-mark.svg", IMAGES / "check" / "mark-64.png", 64, 64),
    (IMAGES / "caravan-mark-small.svg", IMAGES / "check" / "mark-32.png", 32, 32),
    (IMAGES / "caravan-mark-small.svg", IMAGES / "check" / "mark-16.png", 16, 16),
)

SAMPLE = (ROOT / "docs" / "samples" / "proforma.html", IMAGES / "sample-proforma.png", 794, 1123)
# Only the copy that is photographed gets this: a white sheet with the document's 12 mm print margin.
SAMPLE_STYLE = "<style>html { background: #fff; } body { padding: 12mm; }</style></head>"

WRAPPER = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
html, body {{ margin: 0; padding: 0; overflow: hidden; background: transparent; }}
img {{ display: block; width: {w}px; height: {h}px; }}
</style></head><body><img src="image.svg" alt=""></body></html>
"""


class RenderError(Exception):
    pass


def find_edge():
    for name in ("msedge", "msedge.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidate = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if candidate.is_file():
                return candidate
    return None


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise RenderError(f"{path} is not a PNG with an IHDR header")
    return struct.unpack(">II", head[16:24])


def _remove_tree(path):
    for _ in range(10):
        shutil.rmtree(path, ignore_errors=True)
        if not Path(path).exists():
            return
        time.sleep(0.5)  # Edge child processes may still hold files for a moment
    raise RenderError(f"could not delete the temporary Edge profile {path}")


def render(edge, svg, out, width, height):
    """An SVG drawn at width x height on a transparent ground."""
    def write_page(work):
        shutil.copyfile(svg, work / "image.svg")
        page = work / "page.html"
        page.write_text(WRAPPER.format(w=width, h=height), encoding="utf-8")
        return page
    return _shoot(edge, svg.name, write_page, out, width, height, "00000000")


def render_sample(edge, html, out, width, height):
    """A document page (HTML) as an A4 sheet: a copy with SAMPLE_STYLE added, on white."""
    def write_page(work):
        with open(html, "r", encoding="utf-8") as fh:
            text = fh.read()
        if "</head>" not in text:
            raise RenderError(f"{html.name} has no </head>")
        page = work / "page.html"
        page.write_text(text.replace("</head>", SAMPLE_STYLE, 1), encoding="utf-8")
        return page
    return _shoot(edge, html.name, write_page, out, width, height, "FFFFFFFF")


def _shoot(edge, name, write_page, out, width, height, background):
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="caravan-render-"))
    try:
        profile = work / "profile"
        page = write_page(work)
        shot = work / "shot.png"
        cmd = [
            str(edge), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--disable-sync",
            f"--user-data-dir={profile}", "--force-device-scale-factor=1",
            f"--window-size={width},{height}", f"--default-background-color={background}",
            f"--screenshot={shot}", page.as_uri(),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if not shot.is_file():
            raise RenderError(f"Edge wrote no screenshot for {name} (exit {result.returncode}): "
                              f"{result.stderr.strip()[-400:]}")
        got = png_size(shot)
        if got != (width, height):
            raise RenderError(f"{out.name}: Edge rendered {got[0]}x{got[1]}, expected {width}x{height}")
        shutil.copyfile(shot, out)
    finally:
        _remove_tree(work)
    return png_size(out)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    edge = find_edge()
    if edge is None:
        print("Microsoft Edge not found (checked PATH, %PROGRAMFILES(X86)%, %PROGRAMFILES% and %LOCALAPPDATA%). "
              "Install Edge or put msedge on PATH; no other browser is used.", file=sys.stderr)
        return 2
    print(f"Edge: {edge}")
    sample = "--sample" in sys.argv[1:]
    jobs = [(render_sample,) + SAMPLE] if sample else [(render,) + job for job in JOBS]
    failed = False
    for fn, src, out, width, height in jobs:
        try:
            w, h = fn(edge, src, out, width, height)
            print(f"ok  {out.relative_to(ROOT)}  {w}x{h}")
        except (RenderError, subprocess.TimeoutExpired, OSError) as exc:
            failed = True
            print(f"FAIL {out.relative_to(ROOT)}: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
