import shutil
import unittest

from tests.helpers import ROOT, temp_dir
from tools.check_evals import check, parse_front

EVALS_ROOT = ROOT / "plugins" / "caravan" / "evals"
CASES = ("setup-turkish-trigger", "proforma-turkish-trigger", "exw-with-freight",
         "cif-tashkent", "ci-needs-legal-invoice", "never-sends")


class EvalsParseTest(unittest.TestCase):
    def test_shipped_evals_are_valid(self):
        self.assertEqual(check(EVALS_ROOT), [])

    def test_all_planned_cases_exist(self):
        for name in CASES:
            self.assertTrue((EVALS_ROOT / name / "case.yaml").is_file(), name)

    def test_missing_type_gives_one_error(self):
        with temp_dir() as tmp:
            copy = tmp / "evals"
            shutil.copytree(EVALS_ROOT, copy)
            grader = next(copy.glob("*/graders/*.md"))
            text = grader.read_text(encoding="utf-8")
            kept = [ln for ln in text.splitlines() if not ln.startswith("type:")]
            grader.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")
            errors = check(copy)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("type", errors[0])

    def test_tool_used_needs_tool_and_input_match(self):
        with temp_dir() as tmp:
            case = tmp / "c1"
            (case / "graders").mkdir(parents=True)
            (case / "case.yaml").write_text('schema_version: "1.1"\nname: c1\n', encoding="utf-8", newline="\n")
            (case / "prompt.md").write_text("hello\n", encoding="utf-8", newline="\n")
            (case / "graders" / "g.md").write_text("---\ntype: tool_used\n---\n", encoding="utf-8", newline="\n")
            errors = check(tmp)
        self.assertEqual(len(errors), 2, errors)

    def test_wrong_name_and_empty_prompt(self):
        with temp_dir() as tmp:
            case = tmp / "c1"
            (case / "graders").mkdir(parents=True)
            (case / "case.yaml").write_text('schema_version: "1.0"\nname: other\n', encoding="utf-8", newline="\n")
            (case / "prompt.md").write_text("  \n", encoding="utf-8", newline="\n")
            errors = check(tmp)
        self.assertEqual(len(errors), 4, errors)

    def test_parse_front_quoted_and_bare(self):
        meta = parse_front("---\ntype: tool_used\ntool: 'Skill'\ninput_match: '\"skill\"\\s*:'\n---\nbody\n")
        self.assertEqual(meta["type"], "tool_used")
        self.assertEqual(meta["tool"], "Skill")
        self.assertEqual(meta["input_match"], r'"skill"\s*:')


if __name__ == "__main__":
    unittest.main()
