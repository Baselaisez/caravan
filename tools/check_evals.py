"""Parse check for the eval cases (never runs them).

Usage: python tools/check_evals.py [EVALS_DIR]   (default plugins/caravan/evals)
Prints one error per line and exits 1 if there are any, 0 otherwise.
Rules: each case folder has case.yaml with schema_version "1.1" and name equal to the folder name; prompt.md is
not empty; graders/*.md have front matter type llm or tool_used, and a tool_used grader has tool and input_match.
Stdlib only: a small `key: value` line parser, quoted or bare; other keys are ignored.
"""
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "plugins" / "caravan" / "evals"
GRADER_TYPES = ("llm", "tool_used")


def _value(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        return raw[1:-1]
    return raw


def parse_lines(lines):
    """Top-level `key: value` pairs; indented lines and lines without a colon are skipped."""
    out = {}
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#") or line[0] in " \t":
            continue
        key, sep, rest = line.partition(":")
        if sep:
            out[key.strip()] = _value(rest)
    return out


def parse_front(text):
    """Front matter between the first two `---` lines; None if there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return parse_lines(lines[1:i])
    return None


def _read(path):
    return path.read_text(encoding="utf-8")


def check(root):
    """All problems under `root` as strings; an empty list means valid."""
    root = Path(root)
    errors = []
    cases = sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    if not cases:
        return ["%s: no eval cases found" % root]
    for case in cases:
        yaml = case / "case.yaml"
        if not yaml.is_file():
            errors.append("%s: case.yaml is missing" % case.name)
        else:
            meta = parse_lines(_read(yaml).splitlines())
            if meta.get("schema_version") != "1.1":
                errors.append("%s/case.yaml: schema_version must be \"1.1\"" % case.name)
            if meta.get("name") != case.name:
                errors.append("%s/case.yaml: name must be %s" % (case.name, case.name))
        prompt = case / "prompt.md"
        if not prompt.is_file() or not _read(prompt).strip():
            errors.append("%s: prompt.md is missing or empty" % case.name)
        graders = sorted((case / "graders").glob("*.md"))
        if not graders:
            errors.append("%s: no graders/*.md" % case.name)
        for g in graders:
            label = "%s/graders/%s" % (case.name, g.name)
            meta = parse_front(_read(g))
            if meta is None:
                errors.append("%s: front matter is missing" % label)
            elif meta.get("type") not in GRADER_TYPES:
                errors.append("%s: type must be one of %s" % (label, ", ".join(GRADER_TYPES)))
            elif meta["type"] == "tool_used":
                for key in ("tool", "input_match"):
                    if not meta.get(key):
                        errors.append("%s: tool_used needs %s" % (label, key))
    return errors


def main(argv):
    root = Path(argv[1]) if len(argv) > 1 else DEFAULT_ROOT
    errors = check(root)
    for e in errors:
        print(e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
