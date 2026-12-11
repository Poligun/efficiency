#!/usr/bin/env python3
"""Tests for check_design_note.py.

The pass case runs on the worked example in references/design-note-template.md; each
failure case edits that example in one place, so a test names exactly one defect. The
repository cases build a temporary repository with a seam, the worked example's screen
map and a requirements file.

Run:  python test_check_design_note.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import os
import re
import shutil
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

## Commands

{commands}"""

AVAILABLE = ("- Screenshot suite: `npm run shots`\n- Checks: `npm run checks`\n"
             "- Copy scan: `npm run copy-scan`\n")
UNAVAILABLE = ("- Screenshot suite: not yet available (#21)\n"
               "- Checks: not yet available (#22)\n- Copy scan: not yet available (#22)\n")

# The product-manager skill's worked map, with the region the example's requirements add.
MAP = """# Screen map: photo-app

```text
photo-app | - | none | src/App.tsx | The desktop app's shell.
library-window | photo-app | library | src/LibraryWindow.tsx | The main window.
album-list | library-window | library | src/AlbumList.tsx | The library's albums.
album-view | library-window | album | src/AlbumView.tsx | The selected album's photos.
cache-usage | album-view | machine | src/CacheUsage.tsx | The cache's disk use. | UX-10
settings | photo-app | none | src/Settings.tsx | The settings dialog.
storage | settings | machine | src/Storage.tsx | The disk use and the cache location.
export-queue | settings | machine | - | The running and finished exports of every library.
```
"""

REQUIREMENTS = """# Requirements: export queue

Epic: #41 · Status: draft

## User stories

### US-1: Follow the exports

As a member, I want to see every export, so that I know when it ends.

States: populated, empty (the member learns no export runs), failure (the member
can retry).

### US-2: Cancel an export

As a member, I want to cancel an export, so that it stops.

States: populated, no empty (a cancel needs an export), no loading (the queue is loaded).
"""


def errors(text: str, seam: cdn.Seam | None = None,
           requirements: str | None = None) -> list[str]:
    return [f.message for f in cdn.check_note(text, "note.md", REFS, seam, requirements)
            if f.level == "error"]


def edit(old: str, new: str, text: str = EXAMPLE) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def make_seam(design_system: str = "Material 3, through the component layer",
              form_factors: str = "", commands: str = AVAILABLE) -> cdn.Seam:
    seam = cdn.parse_seam(SEAM.format(design_system=design_system,
                                      form_factors=form_factors, commands=commands),
                          "design.md")
    seam.root = ""  # an in-memory seam has no repository to look in
    return seam


class Repository:
    """A temporary repository with a seam, the screen map and the requirements file."""

    def __init__(self, commands: str = AVAILABLE, requirements: str = REQUIREMENTS):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        for rel, text in {
            ".claude/design.md": SEAM.format(design_system="Material 3", form_factors="",
                                             commands=commands),
            "docs/design/screen-maps/photo-app.md": MAP,
            "docs/design/screen-maps/README.md": "# Screen maps\n",
            "docs/product/41-export-queue.md": requirements,
        }.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        self.seam_path = os.path.join(root, ".claude", "design.md")
        self.seam = cdn.parse_seam(cdn.read(self.seam_path), self.seam_path)
        cdn.load_map_regions(self.seam)

    def errors(self, text: str = EXAMPLE) -> list[str]:
        return errors(text, self.seam)

    def close(self) -> None:
        self.tmp.cleanup()


class ReferenceData(unittest.TestCase):
    def test_reads_the_guideline_files(self):
        self.assertIn("UX-11", REFS.rule_ids)
        self.assertIn("M3-6", REFS.rule_ids)
        self.assertEqual(REFS.form_factors, ["phone", "tablet", "laptop", "desktop", "wide"])
        self.assertEqual(REFS.budgets["page base"], (24, 40, 150))
        self.assertIn("dialogTitle", REFS.kinds)

    def test_tool_rules_follow_the_enforced_by_lines(self):
        self.assertEqual(REFS.tool_rules("Copy scan"), {"UX-13"})
        suite = REFS.tool_rules("Screenshot suite")
        self.assertTrue({"UX-1", "UX-4", "M3-2"} <= suite)
        self.assertFalse({"UX-6", "UX-9", "UX-13"} & suite)
        checks = REFS.tool_rules("Checks")
        self.assertTrue({"UX-6", "UX-7", "M3-4", "M3-5", "UX-1"} <= checks)
        self.assertFalse({"UX-9", "UX-13", "M3-6"} & checks)


class WorkedExample(unittest.TestCase):
    def test_passes_without_a_seam(self):
        self.assertEqual(errors(EXAMPLE), [])

    def test_passes_with_a_material3_seam(self):
        self.assertEqual(errors(EXAMPLE, make_seam()), [])

    def test_passes_in_a_repository(self):
        repo = Repository()
        try:
            self.assertEqual(repo.errors(), [])
        finally:
            repo.close()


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
        repo = Repository()
        try:
            os.remove(os.path.join(repo.tmp.name, "docs", "product", "41-export-queue.md"))
            self.assertTrue(any("does not exist" in e for e in repo.errors()))
        finally:
            repo.close()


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
    def test_needs_the_task_flow(self):
        start = EXAMPLE.index("### Task flow")
        end = EXAMPLE.index("The table gives each region's change:")
        text = EXAMPLE[:start] + EXAMPLE[end:]
        self.assertTrue(any("'### Task flow'" in e for e in errors(text)))

    def test_task_flow_needs_prose(self):
        start = EXAMPLE.index("A member starts an export")
        end = EXAMPLE.index("The table gives each region's change:")
        text = EXAMPLE[:start] + "### Regions\n\n" + EXAMPLE[end:]
        self.assertIn("the task flow subsection needs prose", errors(text))

    def test_needs_the_table(self):
        start = EXAMPLE.index("| Region | Scope |")
        end = EXAMPLE.index("After the move")
        text = EXAMPLE[:start] + EXAMPLE[end:]
        self.assertTrue(any("structure pass needs a table" in e for e in errors(text)))

    def test_change_vocabulary(self):
        text = edit("| machine | moves to `storage` |", "| machine | relocated |")
        self.assertTrue(any("change 'relocated'" in e for e in errors(text)))

    def test_split_needs_new_rows(self):
        text = edit("| `album-view` | album | stays |",
                    "| `album-view` | album | splits into `album-grid`, `album-info` |")
        self.assertTrue(any("split target 'album-grid'" in e for e in errors(text)))
        rows = ("| `album-grid` | album | new | The photos. |\n"
                "| `album-info` | album | new | The album's details. |\n")
        text = edit("| `export-queue` |", rows + "| `export-queue` |", text)
        self.assertEqual(errors(text), [])

    def test_merge_target(self):
        text = edit("| `storage` | machine | stays |",
                    "| `storage` | machine | merges into `settings` |")
        self.assertEqual(errors(text), [])

    def test_scope_from_the_seam(self):
        text = edit("| `storage` | machine | stays |", "| `storage` | device | stays |")
        self.assertEqual(errors(text), [])
        self.assertTrue(any("scope 'device'" in e for e in errors(text, make_seam())))


class ScreenMap(unittest.TestCase):
    def setUp(self):
        self.repo = Repository()

    def tearDown(self):
        self.repo.close()

    def test_existing_region_must_be_in_a_map(self):
        text = edit("| `storage` | machine | stays |", "| `vault` | machine | stays |")
        self.assertTrue(any("region 'vault' is not in a screen map" in e
                            for e in self.repo.errors(text)))

    def test_move_target_must_exist(self):
        text = edit("moves to `storage`", "moves to `vault`")
        self.assertTrue(any("target 'vault'" in e for e in self.repo.errors(text)))

    def test_screen_heading_must_exist(self):
        text = edit("### album-view", "### album-page")
        self.assertTrue(any("screen 'album-page'" in e for e in self.repo.errors(text)))

    def test_new_region_may_be_absent_from_the_map(self):
        text = edit("| `storage` | machine | stays |", "| `vault` | machine | new |")
        self.assertEqual(self.repo.errors(text), [])


class States(unittest.TestCase):
    def test_form_factor_outside_the_guideline_set(self):
        text = edit("| base | laptop, desktop, wide |", "| base | laptop, kiosk |")
        self.assertTrue(any("form factor 'kiosk'" in e for e in errors(text)))

    def test_seam_form_factors_replace_the_guideline_set(self):
        seam = make_seam(form_factors="- Form factors: `laptop`, `desktop`, `popup`\n")
        text = edit("| base | laptop, desktop, wide |", "| base | laptop, popup |")
        self.assertEqual(errors(text, seam), [])
        self.assertTrue(any("form factor 'wide'" in e for e in errors(EXAMPLE, seam)))

    def test_form_factor_line_ignores_paths_and_wraps(self):
        seam = make_seam(form_factors="- Form factors: `laptop`, `desktop` (the set in\n"
                                      "  `web/src/forms.ts`), and `popup`\n")
        self.assertEqual(seam.form_factors, ["laptop", "desktop", "popup"])

    def test_form_factor_line_without_a_name_warns(self):
        seam = make_seam(form_factors="- Form factors: laptop and desktop, as in\n"
                                      "  `web/src/forms.ts`\n")
        self.assertEqual(seam.form_factors, [])
        self.assertEqual([(f.level, f.line) for f in seam.findings], [("warning", 6)])
        self.assertIn("names no backticked kebab-case form factor",
                      seam.findings[0].message)
        self.assertEqual(errors(EXAMPLE, seam), [])  # the guideline set applies
        self.assertEqual(make_seam().findings, [])

    def test_removed_screen_has_no_states(self):
        text = edit("| `album-view` | album | stays |", "| `album-view` | album | goes |")
        self.assertIn("screen 'album-view' has states, yet the structure pass removes it "
                      "('goes')", errors(text))

    def test_state_kind(self):
        text = edit("| `export-cancel-confirm` | - | dialog |",
                    "| `export-cancel-confirm` | - | modal |")
        self.assertTrue(any("kind 'modal'" in e for e in errors(text)))

    def test_duplicate_state(self):
        text = edit("| `album-populated` | - | base |", "| `export-queue-empty` | - | base |")
        self.assertTrue(any("appears twice" in e for e in errors(text)))

    def test_needs_a_screen_heading(self):
        text = edit("### settings\n\n", "")
        text = edit("### album-view\n\n", "", text)
        self.assertTrue(any("one '### <region-id>' heading" in e for e in errors(text)))

    def test_story_cell_format(self):
        text = edit("| US-1 empty |", "| empty state |")
        self.assertTrue(any("'US-<n> <state>'" in e for e in errors(text)))


class StoryStates(unittest.TestCase):
    def test_every_story_state_has_a_row(self):
        self.assertEqual(errors(EXAMPLE, requirements=REQUIREMENTS), [])
        text = edit("| US-1 empty |", "| - |")
        self.assertIn("US-1 lists the state 'empty', and no states row names it in its "
                      "Story cell", errors(text, requirements=REQUIREMENTS))

    def test_ruled_out_states_need_no_row(self):
        parsed, stories = cdn.story_states(REQUIREMENTS)
        self.assertEqual(stories, {1, 2})
        self.assertEqual(sorted(parsed), [(1, "empty"), (1, "failure"), (1, "populated"),
                                          (2, "populated")])

    def test_unknown_story(self):
        text = edit("| US-1 empty |", "| US-1 empty, US-9 empty |")
        self.assertIn("US-9 is not a story of the requirements",
                      errors(text, requirements=REQUIREMENTS))

    def test_requirements_read_through_the_seam(self):
        extra = REQUIREMENTS + ("\n### US-3: Retry an export\n\nAs a member, I want to "
                                "retry, so that it ends.\n\nStates: offline (the member "
                                "waits).\n")
        repo = Repository(requirements=extra)
        try:
            self.assertIn("US-3 lists the state 'offline', and no states row names it in "
                          "its Story cell", repo.errors())
        finally:
            repo.close()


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

    def test_non_ascii_digits_fail_without_a_crash(self):
        text = edit("| `album-populated` | page base | 18 |",
                    "| `album-populated` | page base | ² |")
        self.assertTrue(any("must be a whole number" in e for e in errors(text)))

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


class UnavailableTools(unittest.TestCase):
    ROW = ("| UX-1 to UX-8, UX-13, M3-1 to M3-5 | Not run: the seam's suite, checks and "
           "copy scan are not yet available. |")

    def test_seam_lines_are_parsed(self):
        seam = make_seam(commands=UNAVAILABLE)
        self.assertEqual(sorted(seam.unavailable), ["Checks", "Copy scan", "Screenshot suite"])
        self.assertEqual(make_seam().unavailable, [])

    def test_not_run_rows_pass(self):
        self.assertEqual(errors(EXAMPLE, make_seam(commands=UNAVAILABLE)), [])

    def test_all_pass_fails(self):
        text = edit(self.ROW, "| UX-1 to UX-8, UX-13, M3-1 to M3-5 | All pass. |")
        found = errors(text, make_seam(commands=UNAVAILABLE))
        self.assertTrue(any("UX-1's row must say 'not run'" in e for e in found))
        self.assertTrue(any("UX-13's row must say 'not run'" in e for e in found))
        self.assertEqual(errors(text, make_seam()), [])

    def test_missing_rows_fail(self):
        text = edit(self.ROW + "\n", "")
        found = errors(text, make_seam(commands=UNAVAILABLE))
        self.assertTrue(any("M3-5 needs a self-check row that says 'not run'" in e
                            for e in found))

    def test_wrapped_line_is_read(self):
        commands = AVAILABLE.replace("- Checks: `npm run checks`\n",
                                     "- Checks: the lint and check rules alone,\n"
                                     "  not yet available (#22)\n")
        self.assertEqual(make_seam(commands=commands).unavailable, ["Checks"])
        text = edit(self.ROW, "| UX-1 to UX-8, UX-13, M3-1 to M3-5 | All pass. |")
        self.assertTrue(any("UX-6's row must say 'not run'" in e
                            for e in errors(text, make_seam(commands=commands))))

    def test_continuation_stops_at_the_next_item(self):
        commands = ("- Checks: `npm run checks`\n"
                    "- Copy scan: `npm run copy-scan`\n  not yet available (#22)\n")
        self.assertEqual(make_seam(commands=commands).unavailable, ["Copy scan"])

    def test_continuation_stops_at_a_nested_item(self):
        commands = AVAILABLE.replace("- Checks: `npm run checks`\n",
                                     "- Checks: `npm run checks`\n"
                                     "  - lint: not yet available (#22)\n")
        self.assertEqual(make_seam(commands=commands).unavailable, [])
        text = edit(self.ROW, "| UX-1 to UX-8, UX-13, M3-1 to M3-5 | All pass. |")
        self.assertEqual(errors(text, make_seam(commands=commands)), [])

    def test_continuation_stops_at_an_ordered_or_tabbed_nested_item(self):
        for nested in ("  1. lint: not yet available (#22)\n",
                       "  -\tlint: not yet available (#22)\n"):
            with self.subTest(nested=nested):
                commands = AVAILABLE.replace("- Checks: `npm run checks`\n",
                                             "- Checks: `npm run checks`\n" + nested)
                self.assertEqual(make_seam(commands=commands).unavailable, [])

    def test_a_repeated_field_is_a_warning(self):
        commands = AVAILABLE + "- Checks: not yet available (#22)\n"
        seam = make_seam(commands=commands)
        self.assertEqual(seam.unavailable, [])
        self.assertEqual([(f.level, f.line, f.message) for f in seam.findings],
                         [("warning", 17, "field 'Checks' repeats line 15; the first counts")])

    def test_copy_scan_alone(self):
        commands = AVAILABLE.replace("`npm run copy-scan`", "not yet available (#22)")
        text = edit(self.ROW, "| UX-1 to UX-8, M3-1 to M3-5 | All pass. |\n"
                              "| UX-13 | Scanned clean. |")
        found = errors(text, make_seam(commands=commands))
        self.assertEqual(found, ["UX-13's row must say 'not run': the seam's Copy scan "
                                 "command is not yet available"])


class Cli(unittest.TestCase):
    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                              text=True, encoding="utf-8")

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good.md")
            bad = os.path.join(tmp, "bad.md")
            req = os.path.join(tmp, "req.md")
            with open(good, "w", encoding="utf-8") as f:
                f.write(EXAMPLE)
            with open(bad, "w", encoding="utf-8") as f:
                f.write(edit("(UX-9)", "(UX-99)"))
            with open(req, "w", encoding="utf-8") as f:
                f.write(REQUIREMENTS + "\n### US-3: More\n\nStates: offline.\n")
            ok = self.run_script(good)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("0 error(s), 0 warning(s)", ok.stdout)
            self.assertEqual(self.run_script(bad).returncode, 1)
            self.assertEqual(self.run_script(good, "--requirements", req).returncode, 1)
            self.assertEqual(self.run_script(os.path.join(tmp, "missing.md")).returncode, 2)

    def test_seam_warning_is_printed(self):
        repo = Repository()
        try:
            seam = cdn.read(repo.seam_path).replace(
                "- Design system:", "- Form factors: laptop and desktop\n- Design system:")
            with open(repo.seam_path, "w", encoding="utf-8") as f:
                f.write(seam)
            note = os.path.join(repo.tmp.name, "note.md")
            with open(note, "w", encoding="utf-8") as f:
                f.write(EXAMPLE)
            ok = self.run_script(note, "--seam", repo.seam_path)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("design.md:6: warning: the Form factors field names no", ok.stdout)
            self.assertIn("0 error(s), 1 warning(s)", ok.stdout)
        finally:
            repo.close()

    def test_missing_seam_reader_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = os.path.join(tmp, "skills", "ux-designer")
            shutil.copytree(os.path.join(os.path.dirname(HERE), "references"),
                            os.path.join(skill, "references"))
            scripts = os.path.join(skill, "scripts")
            os.makedirs(scripts)
            script = os.path.join(scripts, "check_design_note.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write(cdn.read(SCRIPT))
            usage = subprocess.run([sys.executable, script, "--help"], capture_output=True,
                                   text=True, encoding="utf-8")
            self.assertEqual(usage.returncode, 0, usage.stdout + usage.stderr)
            seam = os.path.join(tmp, "design.md")
            with open(seam, "w", encoding="utf-8") as f:
                f.write("- Scopes: `album`\n")
            run = subprocess.run([sys.executable, script, "note.md", "--seam", seam],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertIn("install the product-manager skill beside the ux-designer skill",
                          run.stderr)
            self.assertIn(os.path.join(tmp, "skills", "product-manager", "scripts",
                                       "design_seam.py"), run.stderr)

    def test_repository_run(self):
        repo = Repository(commands=UNAVAILABLE)
        try:
            note = os.path.join(repo.tmp.name, "note.md")
            with open(note, "w", encoding="utf-8") as f:
                f.write(EXAMPLE)
            ok = self.run_script(note, "--seam", repo.seam_path)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        finally:
            repo.close()


if __name__ == "__main__":
    unittest.main()
