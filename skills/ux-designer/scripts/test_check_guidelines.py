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

HEADER = "| Surface | State | Interactive elements | Messages | Words |\n|---|---|---|---|---|\n"
ROWS = {
    ("page", "base"): "| page | base | 24 | 40 | 150 |\n",
    ("page", "dialog"): "| page | dialog | 8 | 12 | 60 |\n",
    ("popup", "base"): "| popup | base | 12 | 20 | 60 |\n",
    ("popup", "dialog"): "| popup | dialog | 6 | 8 | 40 |\n",
}


SHARED_MEASUREMENT = ("### Measurement (example-app, as of 2026-12-19, 0a1b2c3)"
                      "\n\nHow the suite counts.\n\n")


def shared(name: str, measurement: str | None = None) -> str:
    """One shared section of the generic file, ending in its measurement."""
    measurement = SHARED_MEASUREMENT if measurement is None else measurement
    return f"## {name}\n\nWhat holds for every app.\n\n{measurement}"


def budget(rows: str | None = None) -> str:
    if rows is None:
        rows = "".join(ROWS.values())
    return ("## Inventory budget\n\nThe budget:\n\n" + HEADER + rows + "\n"
            + SHARED_MEASUREMENT)


NEAR_MISSES = ("A reviewer leaves these near misses alone:\n\n"
               "- A near miss.\n\n")


MEASUREMENT = ("#### Measurement (example-app, as of 2026-12-19, 0a1b2c3)\n\n"
               "What the program inspects.\n\n")


def rule(rule_id: str, enforcement: str | None = None, text: str | None = None,
         near_misses: str = NEAR_MISSES, measurement: str | None = None,
         body: str = "The body of the rule.\n\n") -> str:
    """One rule section; text and enforcement default to the ADR's, and the
    measurement subsection to one for every rule but a judgment rule."""
    adr_text, adr_enforcement = cg.ADR_RULES.get(rule_id, ("A new rule", None))
    text = adr_text if text is None else text
    enforcement = adr_enforcement if enforcement is None else enforcement
    if measurement is None:
        measurement = "" if enforcement == "judgment" else MEASUREMENT
    return (f"### {rule_id}: {text}\n\nEnforced by: {enforcement}.\n\n"
            f"{body}{near_misses}{measurement}")


def files(skip: tuple[str, ...] = (), extra_generic: str = "",
          extra_material3: str = "", budget_text: str | None = None,
          leading: str | None = None) -> tuple[str, str]:
    budget_text = budget() if budget_text is None else budget_text
    if leading is None:
        leading = shared("Rule IDs and enforcement") + shared("Form factors")
    generic = "# Generic\n\n" + leading + budget_text + "## Rules\n\n" + "".join(
        rule(i) for i in cg.ADR_RULES if i.startswith("UX-") and i not in skip)
    material3 = "# Material 3\n\n## Rules\n\n" + "".join(
        rule(i) for i in cg.ADR_RULES if i.startswith("M3-") and i not in skip)
    return generic + extra_generic, material3 + extra_material3


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class TestRealFiles(unittest.TestCase):
    def test_real_files_pass(self):
        report = cg.check(read(cg.GENERIC), read(cg.MATERIAL3))
        self.assertEqual(report.errors, [])
        self.assertEqual(report.notes, [])

    def test_real_budget_has_the_four_rows(self):
        rows, problems = cg.parse_budget(read(cg.GENERIC))
        self.assertEqual(problems, [])
        self.assertEqual({(r["Surface"], r["State"]) for r in rows},
                         cg.BUDGET_KEYS)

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

    def test_leading_zero_rejected(self):
        generic, material3 = files(skip=("UX-1",))
        generic += rule("UX-1").replace("### UX-1:", "### UX-01:")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("malformed ID: UX-01"))

    def test_rule_text_mismatch(self):
        generic, material3 = files(skip=("UX-2",))
        generic += rule("UX-2", text="Elements do not overlap")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("rule text: UX-2"))

    def test_ux9_with_adr_suffix_rejected(self):
        generic, material3 = files(skip=("UX-9",))
        generic += rule("UX-9", text=cg.ADR_RULES["UX-9"][0] + " (ADR 0040)")
        errors = self.errors(generic, material3)
        self.assertTrue(errors[0].startswith("rule text: UX-9"))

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
        generic += (f"### UX-10: {cg.ADR_RULES['UX-10'][0]}\n\nThe body comes "
                    f"first.\n\nEnforced by: judgment.\n\n{NEAR_MISSES}")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertIn("no 'Enforced by:' line", errors[0])

    def test_near_miss_list_missing(self):
        generic, material3 = files(skip=("UX-11",))
        generic += rule("UX-11", near_misses="")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("near misses: UX-11"))

    def test_near_miss_intro_without_list(self):
        generic, material3 = files(skip=("M3-6",))
        material3 += rule("M3-6", near_misses=(
            "A reviewer leaves these near misses alone:\n\nNothing.\n\n"))
        errors = self.errors(generic, material3)
        self.assertTrue(errors[0].startswith("near misses: M3-6"))

    def test_near_miss_list_of_next_rule_does_not_count(self):
        generic, material3 = files(skip=("UX-12", "UX-13"))
        generic += rule("UX-12", near_misses="") + rule("UX-13")
        errors = self.errors(generic, material3)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("near misses: UX-12"))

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
        extra = "### UX-14: A rule\n\nEnforced by:\n\n" + NEAR_MISSES
        errors = self.errors(*files(extra_generic=extra))
        self.assertTrue(any("empty 'Enforced by:'" in e for e in errors))


class TestMeasurement(unittest.TestCase):
    """The split of a rule into its rule part and one measurement subsection."""

    def errors(self, generic, material3):
        report = cg.check(generic, material3)
        self.assertFalse(report.ok)
        return report.errors

    def replaced(self, rule_id, **changes):
        generic, material3 = files(skip=(rule_id,))
        section = rule(rule_id, **changes)
        if rule_id.startswith("UX-"):
            return generic + section, material3
        return generic, material3 + section

    def test_real_files_carry_one_measurement_per_enforced_rule(self):
        rules = (cg.parse_rules(read(cg.GENERIC), "generic")
                 + cg.parse_rules(read(cg.MATERIAL3), "material3"))
        for parsed in rules:
            expected = 0 if parsed.enforcement == "judgment" else 1
            self.assertEqual(len(parsed.measurements), expected, parsed.rule_id)

    def test_check_rule_without_measurement(self):
        errors = self.errors(*self.replaced("UX-1", measurement=""))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: UX-1"))
        self.assertIn("has 0 measurement subsections", errors[0])

    def test_lint_rule_without_measurement(self):
        errors = self.errors(*self.replaced("M3-4", measurement=""))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: M3-4"))

    def test_two_measurement_subsections(self):
        errors = self.errors(*self.replaced(
            "UX-2", measurement=MEASUREMENT + MEASUREMENT))
        self.assertEqual(len(errors), 1)
        self.assertIn("has 2 measurement subsections", errors[0])

    def test_judgment_rule_with_measurement(self):
        errors = self.errors(*self.replaced("UX-9", measurement=MEASUREMENT))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: UX-9"))
        self.assertIn("judgment rule", errors[0])

    def test_judgment_rule_keeps_its_other_subsections(self):
        generic, material3 = self.replaced(
            "M3-6", measurement="#### Containment\n\nGuidance.\n\n")
        self.assertTrue(cg.check(generic, material3).ok)

    def test_heading_without_date_and_commit(self):
        errors = self.errors(*self.replaced(
            "UX-5", measurement="#### Measurement\n\nDetail.\n\n"))
        self.assertEqual(len(errors), 1)
        self.assertIn("is not of the form", errors[0])

    def test_heading_without_commit(self):
        heading = "#### Measurement (example-app, as of 2026-12-19)\n\nDetail.\n\n"
        errors = self.errors(*self.replaced("UX-5", measurement=heading))
        self.assertEqual(len(errors), 1)
        self.assertIn("is not of the form", errors[0])

    def test_heading_with_an_impossible_date(self):
        heading = ("#### Measurement (example-app, as of 2026-13-40, 0a1b2c3)"
                   "\n\nDetail.\n\n")
        errors = self.errors(*self.replaced("M3-1", measurement=heading))
        self.assertEqual(len(errors), 1)
        self.assertIn("'2026-13-40' is not a date", errors[0])

    def test_heading_with_a_commit_that_is_no_hash(self):
        heading = ("#### Measurement (example-app, as of 2026-12-19, main)"
                   "\n\nDetail.\n\n")
        errors = self.errors(*self.replaced("M3-1", measurement=heading))
        self.assertEqual(len(errors), 1)
        self.assertIn("is not of the form", errors[0])

    def test_empty_measurement_subsection(self):
        heading = "#### Measurement (example-app, as of 2026-12-19, 0a1b2c3)\n\n"
        errors = self.errors(*self.replaced("M3-2", measurement=heading))
        self.assertEqual(len(errors), 1)
        self.assertIn("empty measurement subsection", errors[0])

    def test_measurement_at_the_wrong_level_does_not_count(self):
        heading = ("##### Measurement (example-app, as of 2026-12-19, 0a1b2c3)"
                   "\n\nDetail.\n\n")
        errors = self.errors(*self.replaced("UX-3", measurement=heading))
        self.assertEqual(len(errors), 1)
        self.assertIn("has 0 measurement subsections", errors[0])

    def test_near_misses_after_the_measurement_heading(self):
        errors = self.errors(*self.replaced(
            "UX-4", near_misses=MEASUREMENT, measurement=NEAR_MISSES))
        self.assertEqual(len(errors), 1)
        self.assertIn("after its measurement heading", errors[0])

    def test_rule_part_without_text(self):
        errors = self.errors(*self.replaced("UX-12", body=""))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: UX-12"))
        self.assertIn("no rule text", errors[0])

    def test_rule_text_only_in_the_measurement_does_not_count(self):
        errors = self.errors(*self.replaced("UX-6", body=""))
        self.assertEqual(len(errors), 1)
        self.assertIn("no rule text", errors[0])

    def test_shared_section_measurement_is_held_to_the_form(self):
        leading = (shared("Rule IDs and enforcement")
                   + shared("Form factors",
                            "### Measurement (example-app)\n\nDetail.\n\n"))
        errors = self.errors(*files(leading=leading))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: generic line"))
        self.assertIn("is not of the form", errors[0])

    def test_shared_section_without_measurement(self):
        leading = (shared("Rule IDs and enforcement")
                   + shared("Form factors", ""))
        errors = self.errors(*files(leading=leading))
        self.assertEqual(len(errors), 1)
        self.assertIn("'Form factors' does not end in", errors[0])

    def test_shared_section_missing(self):
        errors = self.errors(*files(leading=shared("Form factors")))
        self.assertEqual(len(errors), 1)
        self.assertIn("no '## Rule IDs and enforcement' section", errors[0])

    def test_shared_section_with_a_subsection_after_its_measurement(self):
        leading = (shared("Rule IDs and enforcement")
                   + shared("Form factors")
                   + "### Locales\n\nMore that holds for every app.\n\n")
        errors = self.errors(*files(leading=leading))
        self.assertEqual(len(errors), 1)
        self.assertIn("'Form factors' does not end in", errors[0])

    def test_budget_section_without_measurement(self):
        text = budget().replace(SHARED_MEASUREMENT, "")
        errors = self.errors(*files(budget_text=text))
        self.assertEqual(len(errors), 1)
        self.assertIn("'Inventory budget' does not end in", errors[0])

    def test_material3_file_needs_no_shared_measurement(self):
        extra = "## Rule IDs and enforcement\n\nAs in the generic file.\n"
        self.assertTrue(cg.check(*files(extra_material3=extra)).ok)

    def test_one_file_names_one_pin(self):
        other = ("#### Measurement (example-app, as of 2026-12-20, 0a1b2c3)"
                 "\n\nDetail.\n\n")
        errors = self.errors(*self.replaced("UX-5", measurement=other))
        self.assertEqual(len(errors), 1)
        self.assertIn("generic: the measurement headings name 2", errors[0])

    def test_one_file_names_one_implementation(self):
        other = ("#### Measurement (other-app, as of 2026-12-19, 0a1b2c3)"
                 "\n\nDetail.\n\n")
        errors = self.errors(*self.replaced("M3-2", measurement=other))
        self.assertEqual(len(errors), 1)
        self.assertIn("material3: the measurement headings name 2", errors[0])

    def test_the_two_files_may_name_different_pins(self):
        generic, material3 = files()
        material3 = material3.replace("0a1b2c3", "4d5e6f7")
        self.assertTrue(cg.check(generic, material3).ok)

    def test_subsection_after_the_measurement(self):
        errors = self.errors(*self.replaced(
            "UX-1", measurement=MEASUREMENT + "#### Notes\n\nMore.\n\n"))
        self.assertEqual(len(errors), 1)
        self.assertIn("another level-4 subsection", errors[0])

    def test_subsection_before_the_measurement_passes(self):
        generic, material3 = self.replaced(
            "UX-1", measurement="#### Examples\n\nSome.\n\n" + MEASUREMENT)
        self.assertTrue(cg.check(generic, material3).ok)

    def test_measurement_heading_in_a_fence_ignored(self):
        fence = "```markdown\n#### Measurement\n```\n"
        self.assertTrue(cg.check(*files(extra_material3=fence)).ok)

    def test_new_check_rule_needs_a_measurement(self):
        extra = rule("UX-14", "check `focus-order`", measurement="")
        errors = self.errors(*files(extra_generic=extra))
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("measurement: UX-14"))


class TestBudget(unittest.TestCase):
    def budget_errors(self, rows):
        report = cg.check(*files(budget_text=budget(rows)))
        self.assertFalse(report.ok)
        self.assertTrue(all(e.startswith("budget:") for e in report.errors),
                        report.errors)
        return report.errors

    def test_budget_table_missing(self):
        report = cg.check(*files(budget_text=""))
        self.assertEqual(sorted(e.split(":")[0] for e in report.errors),
                         ["budget", "measurement"])
        self.assertIn("no '## Inventory budget' section", report.errors[-1])

    def test_row_missing(self):
        rows = "".join(v for k, v in ROWS.items() if k != ("popup", "dialog"))
        errors = self.budget_errors(rows)
        self.assertEqual(errors, ["budget: row popup/dialog is missing"])

    def test_row_repeated(self):
        rows = "".join(ROWS.values()) + ROWS[("page", "base")]
        errors = self.budget_errors(rows)
        self.assertEqual(errors, ["budget: row page/base appears 2 times"])

    def test_unknown_row(self):
        rows = "".join(ROWS.values()) + "| page | screen | 1 | 1 | 1 |\n"
        errors = self.budget_errors(rows)
        self.assertEqual(errors, ["budget: row page/screen is not a known "
                                  "surface and state"])

    def test_zero_rejected(self):
        rows = "".join(ROWS.values()).replace("| 6 | 8 | 40 |", "| 0 | 8 | 40 |")
        errors = self.budget_errors(rows)
        self.assertIn("not a positive integer", errors[0])

    def test_non_ascii_digits_rejected(self):
        # "١٢" (Arabic-Indic twelve) and "²" pass str.isdigit(); the budget
        # accepts ASCII digits only.
        for cell in ("١٢", "²", "~150", "-3", "1.5"):
            rows = "".join(ROWS.values()).replace("| 150 |", f"| {cell} |")
            errors = self.budget_errors(rows)
            self.assertIn("not a positive integer", errors[0], cell)

    def test_rows_parse_as_integers(self):
        rows, problems = cg.parse_budget(budget())
        self.assertEqual(problems, [])
        self.assertEqual(rows[0], {"Surface": "page", "State": "base",
                                   "Interactive elements": 24,
                                   "Messages": 40, "Words": 150})


class TestNewRules(unittest.TestCase):
    def test_new_rules_continuing_the_family_pass_with_a_note(self):
        extra = rule("UX-14", "check `focus-order`") + rule("UX-15", "judgment")
        report = cg.check(*files(extra_generic=extra))
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.notes), 2)
        self.assertIn("UX-14", report.notes[0])


class TestFences(unittest.TestCase):
    def test_backtick_fence_ignored(self):
        fence = "```markdown\n### UX-99: An example\n\nEnforced by: judgment.\n```\n"
        self.assertTrue(cg.check(*files(extra_generic=fence)).ok)

    def test_tilde_fence_ignored(self):
        fence = "~~~\n### UX-99: An example\n~~~\n"
        self.assertTrue(cg.check(*files(extra_generic=fence)).ok)

    def test_backticks_inside_tilde_fence_do_not_close_it(self):
        fence = "~~~\n```\n### UX-99: An example\n```\n### UX-98: Another\n~~~\n"
        self.assertTrue(cg.check(*files(extra_generic=fence)).ok)

    def test_shorter_fence_does_not_close_a_longer_one(self):
        fence = "````\n```\n### UX-99: An example\n````\n"
        self.assertTrue(cg.check(*files(extra_generic=fence)).ok)

    def test_heading_after_closed_fence_counts(self):
        extra = "~~~\nexample\n~~~\n\n" + rule("UX-15", "judgment")
        report = cg.check(*files(extra_generic=extra))
        self.assertTrue(any("UX-15" in e for e in report.errors))

    def test_other_heading_levels_ignored(self):
        extra = "## UX-1: Not a rule heading\n\n#### UX-2: Nor this\n"
        self.assertTrue(cg.check(*files(extra_material3=extra)).ok)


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
