#!/usr/bin/env python3
"""Tests for check_guidelines.py, the ADR 0046 invariant of issue #44.

The pass case runs on the real guideline files; each failure kind runs on
synthetic files built from the ADR table, so a test names exactly one defect.

Run:  python test_check_guidelines.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "check_guidelines.py")
sys.path.insert(0, HERE)

import check_guidelines as cg  # noqa: E402

BUDGET = """## Inventory budget

| Surface | State | Interactive elements | Messages | Words |
|---|---|---|---|---|
| page | screen | 24 | 40 | 150 |
| popup | screen | 12 | 20 | 60 |
"""


def rule(rule_id: str, enforcement: str | None = None) -> str:
    """One rule section; enforcement defaults to the ADR's."""
    if enforcement is None:
        enforcement = cg.ADR_RULES[rule_id]
    return (f"### {rule_id}: A rule\n\nEnforced by: {enforcement}.\n\n"
            "The body of the rule.\n\n")


def files(skip: tuple[str, ...] = (), extra_generic: str = "",
          extra_material3: str = "", budget: str = BUDGET) -> tuple[str, str]:
    generic = "# Generic\n\n" + budget + "\n## Rules\n\n" + "".join(
        rule(i) for i in cg.ADR_RULES if i.startswith("UX-") and i not in skip)
    material3 = "# Material 3\n\n" + "".join(
        rule(i) for i in cg.ADR_RULES if i.startswith("M3-") and i not in skip)
    return generic + extra_generic, material3 + extra_material3


class TestRealFiles(unittest.TestCase):
    def test_real_files_pass(self):
        with open(cg.GENERIC, encoding="utf-8") as handle:
            generic = handle.read()
        with open(cg.MATERIAL3, encoding="utf-8") as handle:
            material3 = handle.read()
        report = cg.check(generic, material3)
        self.assertEqual(report.errors, [])

    def test_real_budget_has_page_and_popup_rows(self):
        with open(cg.GENERIC, encoding="utf-8") as handle:
            rows = cg.parse_budget(handle.read())
        surfaces = {(row["Surface"], row["State"]) for row in rows}
        self.assertIn(("page", "screen"), surfaces)
        self.assertIn(("popup", "screen"), surfaces)

    def test_cli_exit_zero_on_real_files(self):
        result = subprocess.run([sys.executable, SCRIPT],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(result.stdout.startswith("ok:"))


class TestSyntheticPass(unittest.TestCase):
    def test_synthetic_files_pass(self):
        report = cg.check(*files())
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.notes, [])

    def test_trailing_period_and_spacing_ignored(self):
        generic, material3 = files(skip=("UX-7",))
        generic += rule("UX-7", "lint  `pure-presentation`,  Bazel visibility")
        self.assertTrue(cg.check(generic, material3).ok)


class TestFailures(unittest.TestCase):
    def errors(self, generic, material3):
        report = cg.check(generic, material3)
        self.assertFalse(report.ok)
        return report.errors

    def test_missing_id(self):
        errors = self.errors(*files(skip=("UX-4",)))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("missing: UX-4"))

    def test_duplicate_within_one_file(self):
        errors = self.errors(*files(extra_generic=rule("UX-2")))
        self.assertTrue(any(e.startswith("duplicate: UX-2") for e in errors))

    def test_duplicate_across_files(self):
        errors = self.errors(*files(extra_material3=rule("UX-9")))
        self.assertTrue(any(e.startswith("duplicate: UX-9") for e in errors))
        self.assertTrue(any(e.startswith("wrong file: UX-9") for e in errors))

    def test_ux_id_in_material3_file(self):
        errors = self.errors(*files(skip=("UX-5",), extra_material3=rule("UX-5")))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("wrong file: UX-5"))

    def test_m3_id_in_generic_file(self):
        errors = self.errors(*files(skip=("M3-2",), extra_generic=rule("M3-2")))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("wrong file: M3-2"))

    def test_enforcement_mismatch(self):
        generic, material3 = files(skip=("UX-3",))
        generic += rule("UX-3", "judgment")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertIn("enforcement: UX-3", errors[0])
        self.assertIn("check `repetition`", errors[0])

    def test_enforcement_partial_mismatch(self):
        generic, material3 = files(skip=("M3-3",))
        material3 += rule("M3-3", "check `native-scrollbar`")
        errors = self.errors(generic, material3)
        self.assertTrue(errors[0].startswith("enforcement: M3-3"))

    def test_enforcement_line_missing(self):
        generic, material3 = files(skip=("UX-10",))
        generic += "### UX-10: A rule\n\nThe body comes first.\n\nEnforced by: judgment.\n"
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertIn("no 'Enforced by:' line", errors[0])

    def test_unknown_family(self):
        errors = self.errors(*files(extra_generic=rule("XY-1", "judgment")))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("unknown ID: XY-1"))

    def test_new_id_with_a_gap(self):
        errors = self.errors(*files(extra_generic=rule("UX-15", "judgment")))
        self.assertEqual(len(errors), 1)
        self.assertIn("UX-15", errors[0])
        self.assertIn("next free: UX-14", errors[0])

    def test_second_new_id_with_a_gap(self):
        extra = rule("M3-7", "judgment") + rule("M3-9", "judgment")
        errors = self.errors(*files(extra_material3=extra))
        self.assertEqual(len(errors), 1)
        self.assertIn("M3-9", errors[0])

    def test_new_id_with_empty_enforcement(self):
        errors = self.errors(*files(extra_generic="### UX-14: A rule\n\nEnforced by:\n"))
        self.assertTrue(any("empty 'Enforced by:'" in e for e in errors))

    def test_budget_table_missing(self):
        errors = self.errors(*files(budget=""))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("budget:"))

    def test_budget_cell_not_an_integer(self):
        errors = self.errors(*files(budget=BUDGET.replace("| 150 |", "| ~150 |")))
        self.assertTrue(errors[0].startswith("budget:"))


class TestNewRules(unittest.TestCase):
    def test_new_rules_continuing_the_family_pass_with_a_note(self):
        extra = rule("UX-14", "check `focus-order`") + rule("UX-15", "judgment")
        report = cg.check(*files(extra_generic=extra))
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.notes), 2)
        self.assertIn("UX-14", report.notes[0])


class TestParsing(unittest.TestCase):
    def test_heading_in_code_fence_ignored(self):
        fence = "```markdown\n### UX-99: An example\n\nEnforced by: judgment.\n```\n"
        self.assertTrue(cg.check(*files(extra_generic=fence)).ok)

    def test_other_heading_levels_ignored(self):
        extra = "## UX-1: Not a rule heading\n\n#### UX-2: Nor this\n"
        self.assertTrue(cg.check(*files(extra_generic=extra)).ok)

    def test_budget_rows_parse_as_integers(self):
        rows = cg.parse_budget(BUDGET)
        self.assertEqual(rows[0], {"Surface": "page", "State": "screen",
                                   "Interactive elements": 24,
                                   "Messages": 40, "Words": 150})


class TestCli(unittest.TestCase):
    def test_cli_exit_one_with_report(self):
        generic, material3 = files(skip=("UX-1",))
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, text in (("g.md", generic), ("m.md", material3)):
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)
                paths.append(path)
            result = subprocess.run(
                [sys.executable, SCRIPT, "--generic", paths[0],
                 "--material3", paths[1]],
                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL: 1 problem(s)", result.stdout)
        self.assertIn("missing: UX-1", result.stdout)


if __name__ == "__main__":
    unittest.main()
