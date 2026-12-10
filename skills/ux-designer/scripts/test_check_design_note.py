#!/usr/bin/env python3
"""Tests for check_design_note.py.

The pass case runs on the worked example in references/design-note-template.md; each
failure case edits that example in one place, so a test names exactly one defect.

Run:  python test_check_design_note.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "check_design_note.py")
TEMPLATE = os.path.join(os.path.dirname(HERE), "references", "design-note-template.md")
sys.path.insert(0, HERE)

import check_design_note as cdn  # noqa: E402

REFS = cdn.load_references(cdn.GENERIC, cdn.MATERIAL3, cdn.COPY_SCAN)


def example() -> str:
    with open(TEMPLATE, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"````markdown\n(.*?)\n````", text, re.S)
    assert m, "the template lost its worked example"
    return m.group(1) + "\n"


EXAMPLE = example()

SEAM = """# Design

## Identity

- Scopes: `album`, `library`, `machine`
{form_factors}- Design system: {design_system}

## Paths

- Screen maps: `docs/design/screen-maps/`
"""


def errors(text: str, seam: cdn.Seam | None = None) -> list[str]:
    return [f.message for f in cdn.check_note(text, "note.md", REFS, seam)
            if f.level == "error"]


def edit(old: str, new: str, text: str = EXAMPLE) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def make_seam(design_system: str = "Material 3, through the component layer",
              form_factors: str = "") -> cdn.Seam:
    seam = cdn.parse_seam(SEAM.format(design_system=design_system,
                                      form_factors=form_factors), "design.md")
    seam.root = ""  # an in-memory seam has no repository to look in
    return seam


class ReferenceData(unittest.TestCase):
    def test_reads_the_guideline_files(self):
        self.assertIn("UX-11", REFS.rule_ids)
        self.assertIn("M3-6", REFS.rule_ids)
        self.assertEqual(REFS.form_factors, ["phone", "tablet", "laptop", "desktop", "wide"])
        self.assertEqual(REFS.budgets["page base"], (24, 40, 150))
        self.assertIn("dialogTitle", REFS.kinds)


class WorkedExample(unittest.TestCase):
    def test_passes_without_a_seam(self):
        self.assertEqual(errors(EXAMPLE), [])

    def test_passes_with_a_material3_seam(self):
        self.assertEqual(errors(EXAMPLE, make_seam()), [])


class Head(unittest.TestCase):
    def test_title(self):
        self.assertTrue(any("first line" in e for e in
                            errors(edit("# Design note: export queue", "# Export queue"))))

    def test_status_line(self):
        text = edit("Epic: #41 · Requirements: `docs/product/41-export-queue.md`",
                    "Epic: #41")
        self.assertTrue(any("Requirements" in e for e in errors(text)))

    def test_opening_paragraph(self):
        start = EXAMPLE.index("This note designs")
        end = EXAMPLE.index("## Structure pass")
        text = EXAMPLE[:start] + EXAMPLE[end:]
        self.assertTrue(any("opening paragraph" in e for e in errors(text)))

    def test_requirements_path_must_exist_under_the_seam_root(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, ".claude"))
            seam_path = os.path.join(root, ".claude", "design.md")
            with open(seam_path, "w", encoding="utf-8") as f:
                f.write(SEAM.format(design_system="Material 3", form_factors=""))
            seam = cdn.parse_seam(open(seam_path, encoding="utf-8").read(), seam_path)
            self.assertTrue(any("does not exist" in e for e in errors(EXAMPLE, seam)))
            os.makedirs(os.path.join(root, "docs", "product"))
            with open(os.path.join(root, "docs", "product", "41-export-queue.md"), "w",
                      encoding="utf-8") as f:
                f.write("# Requirements\n")
            self.assertEqual(errors(EXAMPLE, seam), [])


class Sections(unittest.TestCase):
    def test_missing_section(self):
        start = EXAMPLE.index("## Interactions")
        end = EXAMPLE.index("## Components")
        self.assertIn("missing section '## Interactions'",
                      errors(EXAMPLE[:start] + EXAMPLE[end:]))

    def test_states_before_structure_pass(self):
        s = EXAMPLE.index("## Structure pass")
        t = EXAMPLE.index("## Screens and states")
        u = EXAMPLE.index("## Interactions")
        text = EXAMPLE[:s] + EXAMPLE[t:u] + EXAMPLE[s:t] + EXAMPLE[u:]
        self.assertTrue(any("out of order" in e for e in errors(text)))

    def test_none_only_where_allowed(self):
        start = EXAMPLE.index("Each control in the states above")
        end = EXAMPLE.index("## Components")
        text = EXAMPLE[:start] + "None.\n\n" + EXAMPLE[end:]
        self.assertIn("section 'Interactions' needs content, not 'None.'", errors(text))

    def test_open_questions_may_be_none(self):
        self.assertIn("## Open questions\n\nNone.", EXAMPLE)


class StructurePass(unittest.TestCase):
    def test_needs_the_table(self):
        start = EXAMPLE.index("| Region | Scope |")
        end = EXAMPLE.index("After the move")
        text = EXAMPLE[:start] + EXAMPLE[end:]
        self.assertTrue(any("structure pass needs a table" in e for e in errors(text)))

    def test_change_vocabulary(self):
        text = edit("| machine | moves to `storage` |", "| machine | relocated |")
        self.assertTrue(any("change 'relocated'" in e for e in errors(text)))

    def test_scope_from_the_seam(self):
        text = edit("| `storage` | machine | stays |", "| `storage` | device | stays |")
        self.assertEqual(errors(text), [])
        self.assertTrue(any("scope 'device'" in e for e in errors(text, make_seam())))


class States(unittest.TestCase):
    def test_form_factor_outside_the_guideline_set(self):
        text = edit("| base | laptop, desktop, wide |", "| base | laptop, kiosk |")
        self.assertTrue(any("form factor 'kiosk'" in e for e in errors(text)))

    def test_seam_form_factors_replace_the_guideline_set(self):
        seam = make_seam(form_factors="- Form factors: `laptop`, `desktop`, `popup`\n")
        text = edit("| base | laptop, desktop, wide |", "| base | laptop, popup |")
        self.assertEqual(errors(text, seam), [])
        self.assertTrue(any("form factor 'wide'" in e for e in errors(EXAMPLE, seam)))

    def test_state_kind(self):
        text = edit("| `export-cancel-confirm` | dialog |", "| `export-cancel-confirm` | modal |")
        self.assertTrue(any("kind 'modal'" in e for e in errors(text)))

    def test_duplicate_state(self):
        text = edit("| `album-populated` | base |", "| `export-queue-empty` | base |")
        self.assertTrue(any("appears twice" in e for e in errors(text)))

    def test_needs_a_screen_heading(self):
        text = edit("### settings\n\n", "")
        text = edit("### album-view\n\n", "", text)
        self.assertTrue(any("one '### <region-id>' heading" in e for e in errors(text)))


class Components(unittest.TestCase):
    def test_status(self):
        text = edit("| the cancel confirmation | exists |", "| the cancel confirmation | new |")
        self.assertTrue(any("status 'new'" in e for e in errors(text)))


class Placeholders(unittest.TestCase):
    def test_three_segments(self):
        text = edit("`settings.exports.queue.heading` | heading",
                    "`settings.queue.heading` | heading")
        self.assertTrue(any("at least four" in e for e in errors(text)))

    def test_unknown_kind(self):
        text = edit("`settings.exports.queue.heading` | heading",
                    "`settings.exports.queue.title` | title")
        self.assertTrue(any("not a kind in copy-scan.json" in e for e in errors(text)))

    def test_kind_cell_repeats_the_last_segment(self):
        text = edit("`settings.exports.queue.heading` | heading",
                    "`settings.exports.queue.heading` | label")
        self.assertTrue(any("must repeat the id's last segment" in e for e in errors(text)))

    def test_id_shape(self):
        text = edit("`settings.exports.queue.heading` | heading",
                    "`Settings Exports Queue heading` | heading")
        self.assertTrue(any("dotted camelCase id" in e for e in errors(text)))


class Inventory(unittest.TestCase):
    def test_every_state_has_a_row(self):
        text = edit("| `album-populated` | page base | 18 | 20 | 50 | - |\n", "")
        self.assertIn("state 'album-populated' has no inventory row", errors(text))

    def test_over_budget_needs_a_resolution(self):
        text = edit("| `album-populated` | page base | 18 | 20 | 50 | - |",
                    "| `album-populated` | page base | 31 | 20 | 50 | - |")
        self.assertTrue(any("over the UX-4 budget" in e for e in errors(text)))
        text = edit("| 31 | 20 | 50 | - |",
                    "| 31 | 20 | 50 | waiver: the owner's note of 2026-12-11 |", text)
        self.assertEqual(errors(text), [])

    def test_budget_row_matches_the_state_kind(self):
        text = edit("| `export-cancel-confirm` | page dialog |",
                    "| `export-cancel-confirm` | page base |")
        self.assertTrue(any("does not match the state's kind" in e for e in errors(text)))

    def test_unknown_budget_row(self):
        text = edit("| `album-populated` | page base |", "| `album-populated` | sheet base |")
        self.assertTrue(any("budget 'sheet base'" in e for e in errors(text)))


class Rules(unittest.TestCase):
    def test_self_check_covers_the_judgment_rules(self):
        text = edit("| UX-12 | Each library's name links to its window. |\n", "")
        self.assertIn("the rule self-check does not cover UX-12", errors(text))

    def test_m3_6_only_for_a_material3_seam(self):
        text = edit("| M3-6 | The queue is a list, because its rows share one structure. |\n",
                    "")
        self.assertEqual(errors(text, make_seam(design_system="Fluent")), [])
        self.assertIn("the rule self-check does not cover M3-6", errors(text, make_seam()))

    def test_unknown_rule_id(self):
        text = edit("(UX-9)", "(UX-99)")
        self.assertIn("UX-99 is not a rule in the guideline files", errors(text))


class Cli(unittest.TestCase):
    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                              text=True, encoding="utf-8")

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good.md")
            bad = os.path.join(tmp, "bad.md")
            with open(good, "w", encoding="utf-8") as f:
                f.write(EXAMPLE)
            with open(bad, "w", encoding="utf-8") as f:
                f.write(edit("(UX-9)", "(UX-99)"))
            ok = self.run_script(good)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("0 error(s), 0 warning(s)", ok.stdout)
            self.assertEqual(self.run_script(bad).returncode, 1)
            self.assertEqual(self.run_script(os.path.join(tmp, "missing.md")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
