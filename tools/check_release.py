"""Release check: what must be true before a Caravan release is tagged or the repo is pushed.

Usage: python tools/check_release.py [--root DIR]   (default: the repo this file is in)
Prints one problem per line and exits 1 if there are any, 0 otherwise. Stdlib only. Checks:
- every .py file under plugins/ and tools/ parses as Python 3.9 (ast.parse with feature_version=(3, 9));
- plugins/caravan holds at most 512 files, and no binary file other than .claude-plugin/icon.png
  (binary = a NUL byte in the first 8 KB);
- the plugin README has at least 40 words;
- every image a README*.md names (Markdown ![..](..) or <img src="..">) exists; web addresses and fenced code
  blocks are skipped;
- every text file it reads is UTF-8 (a file that cannot be read is named as a problem).
Python caches (__pycache__, *.pyc) and the ignored folders below are skipped, as git skips them.
"""
import argparse
import ast
import os
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
MAX_FILES = 512
MIN_README_WORDS = 40
ALLOWED_BINARY = ".claude-plugin/icon.png"
SKIP_DIRS = {".git", ".worktrees", ".superpowers", "__pycache__", "caravan-data", "node_modules"}
# ![alt](target), ![alt](<target>), with an optional title in "double", 'single' quotes or (parentheses).
MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)")
# <img ... src="target">; data-src and other *-src attributes are not the image.
HTML_IMAGE = re.compile(r"<img\b[^>]*?(?<![\w-])src\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _files(top):
    """Every file under `top`, skipping the ignored folders and .pyc files, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if not name.endswith(".pyc"):
                out.append(Path(dirpath) / name)
    return out


def _rel(path, root):
    return path.relative_to(root).as_posix()


def _read_text(path, root, problems):
    """The file's text; None, with the problem named, when it is not UTF-8 or cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except UnicodeDecodeError as exc:
        problems.append("%s: cannot be read as UTF-8 (byte %d)" % (_rel(path, root), exc.start))
    except OSError as exc:
        problems.append("%s: cannot be read (%s)" % (_rel(path, root), exc.strerror or exc))
    return None


def _without_fences(text):
    """The text with fenced code blocks (``` or ~~~, closed by the same mark at least as long) left out."""
    out, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
            else:
                out.append(line)
        elif (m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
              and not line[m.end():].strip()):
            fence = None
    return "\n".join(out)


def check_syntax(root):
    problems = []
    for top in ("plugins", "tools"):
        base = root / top
        if not base.is_dir():
            continue
        for path in _files(base):
            if path.suffix != ".py":
                continue
            source = _read_text(path, root, problems)
            if source is None:
                continue
            try:
                ast.parse(source, filename=str(path), feature_version=(3, 9))
            except SyntaxError as exc:
                problems.append("%s: does not parse as Python 3.9 (line %s: %s)"
                                % (_rel(path, root), exc.lineno, exc.msg))
    return problems


def _is_binary(path):
    with open(path, "rb") as fh:
        return b"\x00" in fh.read(8192)


def check_plugin_files(root):
    plugin = root / "plugins" / "caravan"
    if not plugin.is_dir():
        return ["plugins/caravan: folder not found"]
    files = _files(plugin)
    problems = []
    if len(files) > MAX_FILES:
        problems.append("plugins/caravan: %d files, more than %d" % (len(files), MAX_FILES))
    for path in files:
        if _rel(path, plugin) == ALLOWED_BINARY:
            continue
        try:
            binary = _is_binary(path)
        except OSError as exc:
            problems.append("%s: cannot be read (%s)" % (_rel(path, root), exc.strerror or exc))
            continue
        if binary:
            problems.append("%s: binary file in the plugin (only %s may be binary)"
                            % (_rel(path, root), ALLOWED_BINARY))
    return problems


def check_plugin_readme(root):
    readme = root / "plugins" / "caravan" / "README.md"
    if not readme.is_file():
        return ["plugins/caravan/README.md: missing"]
    problems = []
    text = _read_text(readme, root, problems)
    if text is None:
        return problems
    words = len(text.split())
    if words < MIN_README_WORDS:
        return ["plugins/caravan/README.md: %d words, fewer than %d" % (words, MIN_README_WORDS)]
    return []


def _local(target):
    """The file part of a local image reference, or None for a web address or a data URI."""
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("//"):
        return None
    target = target.split("#", 1)[0].split("?", 1)[0]
    return target or None


def check_readme_images(root):
    problems = []
    for path in _files(root):
        if not (path.name.startswith("README") and path.suffix == ".md"):
            continue
        text = _read_text(path, root, problems)
        if text is None:
            continue
        text = _without_fences(text)
        targets = MD_IMAGE.findall(text) + HTML_IMAGE.findall(text)
        seen = set()
        for target in targets:
            local = _local(target)
            if local is None or local in seen:
                continue
            seen.add(local)
            base = root if local.startswith("/") else path.parent
            if not (base / local.lstrip("/")).is_file():
                problems.append("%s: names an image that does not exist: %s" % (_rel(path, root), local))
    return problems


def check(root):
    root = Path(root)
    return (check_syntax(root) + check_plugin_files(root) + check_plugin_readme(root)
            + check_readme_images(root))


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Caravan release check")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="the repo root (default: this repo)")
    args = parser.parse_args(argv)
    problems = check(Path(args.root))
    for problem in problems:
        print(problem)
    if not problems:
        print("release check: no problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
