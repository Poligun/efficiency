#!/usr/bin/env python3
"""Tests for check_requirements.py. Run: python -m unittest test_check_requirements.py"""

from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

import check_requirements as cr
import design_seam

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
FIXTURE = os.path.join(SKILL, "evals", "fixtures", "tally")
SEAM = os.path.join(FIXTURE, ".claude", "design.md")
MAP = os.path.join(FIXTURE, "docs", "design", "screen-maps", "web.md")
SCOPES = ["account", "household", "instance"]

VALID = """\
# Requirements: statement imports

Epic: #12 · Status: draft

This file covers what statement imports do for a household member. Its readers are the
owner, the UX designer and the agents who cut the tickets; it assumes the epic.

## Problem

Members type every transaction by hand.

## User stories

Each story names one user, one capability and one outcome:

### US-1: Import a statement

As a household member, I want to load my bank's statement file into an account,
so that I stop typing transactions by hand.

States: populated, empty, loading, failure.

### US-2: Find an earlier import

As a household member, I want to see every import of the household,
so that I can find and undo one.

States: populated, empty, no loading (the history is part of the page load), failure.

## Functional goals

The epic is done when the app meets these goals:

- G-1: A CSV or OFX statement commits to the chosen account.

## Screen-map placement

Each feature is placed by the scope it depends on:

### F-1: Statement upload

- Stories: US-1
- Region: `imports` (new)
- Scope: household
- Reason: The upload lists every account of the household.

### F-2: Import history

- Stories: US-2
- Region: `import-history` (new)
- Scope: household
- Requested: `account-panel` (moved: the history reads no account)
- Reason: The history lists the imports of every account,
  newest first.

## Out of scope

Direct bank connections.

## Open questions

None.

## Amendments

None.
"""

NEW_LINES = (
    "imports | web | household | - | The page that imports a statement file.\n"
    "import-history | imports | household | - | Every import of the household.\n"
)


def map_with(extra: str = NEW_LINES) -> str:
    """The fixture map with extra region lines at the end of its text block."""
    return _insert(cr.read(MAP), extra)


def _insert(text: str, extra: str) -> str:
    head, sep, tail = text.rpartition("```")
    return head + extra + sep + tail


def atlas_for(map_text: str, scopes=SCOPES) -> cr.Atlas:
    smap, findings = cr.parse_screen_map(map_text, "web.md", scopes)
    assert not [f for f in findings if f.level == "error"], findings
    return cr.Atlas(scopes, [smap])


def errors(findings):
    return [f.message for f in findings if f.level == "error"]


def warnings(findings):
    return [f.message for f in findings if f.level == "warning"]


def candidates(findings):
    return [f.message for f in findings if f.level == "candidate"]


class RequirementsShapeTest(unittest.TestCase):
    def check(self, text, atlas=None):
        return cr.check_requirements(text, "req.md", atlas)

    def test_valid_file_passes(self):
        self.assertEqual(errors(self.check(VALID, atlas_for(map_with()))), [])

    def test_valid_file_passes_without_a_map(self):
        self.assertEqual(errors(self.check(VALID)), [])

    def test_missing_section(self):
        text = VALID.replace("## Out of scope\n\nDirect bank connections.\n\n", "")
        self.assertIn("missing section '## Out of scope'", errors(self.check(text)))

    def test_sections_out_of_order(self):
        text = VALID.replace("## Problem", "## Tmp").replace("## Functional goals",
                                                              "## Problem")
        text = text.replace("## Tmp", "## Functional goals")
        self.assertTrue(any("in this order" in e for e in errors(self.check(text))))

    def test_none_only_where_allowed(self):
        text = VALID.replace("Direct bank connections.", "None.")
        self.assertIn("section '## Out of scope' cannot be 'None.'", errors(self.check(text)))

    def test_status_line_required(self):
        text = VALID.replace("Epic: #12 · Status: draft", "Epic: #12")
        self.assertTrue(any("Status: draft" in e for e in errors(self.check(text))))

    def test_approved_status_with_date(self):
        text = VALID.replace("Status: draft", "Status: approved 2026-12-20")
        self.assertEqual(errors(self.check(text)), [])

    def test_opening_paragraph_required(self):
        text = re.sub(r"This file covers.*?epic\.\n", "", VALID, flags=re.S)
        self.assertTrue(any("opening paragraph" in e for e in errors(self.check(text))))

    def test_story_sentence_required(self):
        text = VALID.replace("so that I stop typing", "and I stop typing")
        self.assertTrue(any("US-1 needs a sentence" in e for e in errors(self.check(text))))

    def test_states_line_required(self):
        text = VALID.replace("States: populated, empty, loading, failure.\n", "")
        self.assertIn("US-1 has no 'States:' line", errors(self.check(text)))

    def test_states_must_answer_failure(self):
        text = VALID.replace("populated, empty, loading, failure.", "populated, empty, loading.")
        self.assertTrue(any("'failure' state" in e for e in errors(self.check(text))))

    def test_state_ruled_out_needs_reason(self):
        text = VALID.replace("no loading (the history is part of the page load)",
                             "no loading")
        self.assertTrue(any("US-2" in e and "'loading'" in e for e in errors(self.check(text))))

    def test_no_stories(self):
        text = re.sub(r"### US-1.*?(?=## Functional goals)", "Nothing yet.\n\n", VALID,
                      flags=re.S)
        found = errors(self.check(text))
        self.assertIn("no user story; add '### US-1: <title>'", found)

    def test_story_served_by_no_feature(self):
        text = VALID.replace("- Stories: US-2", "- Stories: US-1")
        self.assertIn("US-2 is served by no placed feature", errors(self.check(text)))

    def test_feature_names_unknown_story(self):
        text = VALID.replace("- Stories: US-2", "- Stories: US-2, US-7")
        self.assertIn("F-2 names US-7, which is not defined", errors(self.check(text)))

    def test_feature_missing_reason(self):
        text = VALID.replace("- Reason: The upload lists every account of the household.\n", "")
        self.assertIn("F-1 has no 'Reason' field", errors(self.check(text)))

    def test_feature_unknown_field(self):
        text = VALID.replace("- Scope: household\n- Reason: The upload",
                             "- Scope: household\n- Layout: a dialog\n- Reason: The upload")
        self.assertTrue(any("unknown field 'Layout'" in e for e in errors(self.check(text))))

    def test_goal_required(self):
        text = VALID.replace("- G-1: A CSV or OFX statement commits to the chosen account.",
                             "Goals follow.")
        self.assertIn("no functional goal; add '- G-1: <goal>'", errors(self.check(text)))

    def test_amendment_needs_date(self):
        text = VALID.replace("## Amendments\n\nNone.",
                             "## Amendments\n\n- Moved the history to the imports page.")
        self.assertTrue(any("amendment entry" in e for e in errors(self.check(text))))

    def test_dated_amendment_passes(self):
        text = VALID.replace("## Amendments\n\nNone.",
                             "## Amendments\n\n- 2026-12-21: Added undo to US-2.\n"
                             "  The owner asked for it after the mocks.")
        self.assertEqual(errors(self.check(text)), [])

    def test_state_with_clause_names_the_state(self):
        text = VALID.replace(
            "States: populated, empty, loading, failure.\n\n### US-2",
            "States: populated, empty (the member learns there is nothing to import),\n"
            "loading, failure (the member learns which line failed, and nothing commits).\n"
            "\n### US-2")
        self.assertEqual(errors(self.check(text)), [])

    def test_malformed_state_item(self):
        text = VALID.replace("populated, empty, loading, failure.",
                             "populated, empty, loading, failure: none committed.")
        self.assertTrue(any("reads '<state>'" in e for e in errors(self.check(text))))

    def test_time_of_day_is_not_the_abbreviation(self):
        text = VALID.replace("Direct bank connections.",
                             "Direct bank connections, which sync at 2 PM and at 9PM.")
        self.assertEqual(errors(self.check(text)), [])

    def test_pm_abbreviation_rejected(self):
        text = VALID.replace("Direct bank connections.", "Direct bank connections (ask the PM).")
        self.assertTrue(any("'PM' names neither role" in e for e in errors(self.check(text))))

    def test_code_fence_content_ignored(self):
        text = VALID.replace("Direct bank connections.",
                             "Direct bank connections.\n\n```\n## Problem\nPM\n```")
        self.assertEqual(errors(self.check(text)), [])


class PlacementTest(unittest.TestCase):
    def check(self, text, map_text):
        return cr.check_requirements(text, "req.md", atlas_for(map_text))

    def test_region_missing_from_map(self):
        found = errors(self.check(VALID, map_with("")))
        self.assertTrue(any("adds region 'imports'" in e for e in found))

    def test_existing_region_not_marked_new(self):
        text = VALID.replace("`imports` (new)", "`settingz`")
        found = errors(self.check(text, map_with()))
        self.assertIn("F-1's region 'settingz' is in no screen map", found)

    def test_scope_not_declared(self):
        text = VALID.replace("- Scope: household\n- Reason: The upload",
                             "- Scope: galaxy\n- Reason: The upload")
        self.assertTrue(any("scope 'galaxy' is not declared" in e
                            for e in errors(self.check(text, map_with()))))

    def test_scope_mismatch_is_raised(self):
        # A feature whose scope differs from the scope of the region it names.
        text = VALID.replace("`import-history` (new)", "`account-panel`")
        found = errors(self.check(text, map_with()))
        self.assertTrue(any("F-2 depends on scope 'household' but region 'account-panel' "
                            "reads 'account'" in e for e in found))

    def test_new_region_wider_than_parent_is_a_ux10_candidate(self):
        lines = NEW_LINES + "history-tab | account-panel | household | - | Every import.\n"
        text = VALID.replace("`import-history` (new)", "`history-tab` (new)")
        findings = self.check(text, map_with(lines))
        self.assertEqual(errors(findings), [])
        self.assertTrue(any("UX-10 candidate" in c and "'account-panel' (account)" in c
                            for c in candidates(findings)))

    def test_owner_override_recorded_as_ux10_is_a_warning(self):
        lines = (NEW_LINES
                 + "history-tab | account-panel | household | - | Every import. | UX-10\n")
        text = VALID.replace("`import-history` (new)", "`history-tab` (new)")
        findings = self.check(text, map_with(lines))
        self.assertEqual(errors(findings), [])
        self.assertEqual(candidates(findings), [])
        self.assertTrue(any("records it as breaking UX-10" in w for w in warnings(findings)))

    def test_new_region_with_a_source_warns(self):
        lines = NEW_LINES.replace("imports | web | household | - |",
                                  "imports | web | household | web/src/Imports.tsx |")
        findings = self.check(VALID, map_with(lines))
        self.assertEqual(errors(findings), [])
        self.assertTrue(any("marks region 'imports' as new" in w for w in warnings(findings)))

    def test_narrower_region_inside_wider_breaks_nothing(self):
        lines = NEW_LINES + "import-row | import-history | account | - | One import.\n"
        text = VALID.replace("`import-history` (new)", "`import-row` (new)").replace(
            "- Scope: household\n- Requested", "- Scope: account\n- Requested")
        findings = self.check(text, map_with(lines))
        self.assertEqual(errors(findings) + candidates(findings), [])

    def test_none_scope_ancestor_is_skipped(self):
        # `settings` under the none-scoped root: an instance region is not wider than it.
        text = VALID.replace("`imports` (new)", "`backups`").replace(
            "- Scope: household\n- Reason: The upload", "- Scope: instance\n- Reason: The upload")
        self.assertEqual(errors(self.check(text, map_with())), [])

    def test_qualified_reference(self):
        text = VALID.replace("`imports` (new)", "`web:imports` (new)")
        self.assertEqual(errors(self.check(text, map_with())), [])

    def test_ambiguous_reference_across_maps(self):
        smap1, _ = cr.parse_screen_map(map_with(), "web.md", SCOPES)
        other = "```text\nmobile | - | none | m/App.tsx | The phone app.\n" \
                "imports | mobile | household | - | Imports on the phone.\n```\n"
        smap2, found = cr.parse_screen_map(other, "mobile.md", SCOPES)
        self.assertEqual(errors(found), [])
        atlas = cr.Atlas(SCOPES, [smap1, smap2])
        found = errors(cr.check_requirements(VALID, "req.md", atlas))
        self.assertTrue(any("more than one map" in e for e in found))


class ScreenMapTest(unittest.TestCase):
    def parse(self, body, scopes=SCOPES):
        return cr.parse_screen_map("Prose.\n\n```text\n" + body + "```\n", "m.md", scopes)

    def test_fixture_map_is_clean(self):
        smap, found = cr.parse_screen_map(cr.read(MAP), MAP, SCOPES)
        self.assertEqual(found, [])
        self.assertEqual(smap.app, "web")
        self.assertEqual(cr.map_hits(cr.Atlas(SCOPES, [smap])), [])

    def test_reference_example_parses(self):
        # The worked example in references/screen-map.md must satisfy this checker.
        ref = cr.read(os.path.join(SKILL, "references", "screen-map.md"))
        example = ref.split("````markdown\n", 1)[1].split("\n````", 1)[0]
        smap, found = cr.parse_screen_map(example, "example.md", ["album", "library", "machine"])
        self.assertEqual(found, [])
        atlas = cr.Atlas(["album", "library", "machine"], [smap])
        self.assertEqual(cr.map_hits(atlas), [])
        self.assertEqual(atlas.wider_than_context(smap.regions["cache-usage"]).id, "album-view")

    def test_reference_example_line_parses(self):
        ref = cr.read(os.path.join(SKILL, "references", "screen-map.md"))
        line = next(x for x in ref.splitlines() if x.startswith("pipeline-tab | "))
        body = ("ext | - | none | - | The extension.\n"
                "tab-panel | ext | profile | - | The selected profile's tabs.\n" + line + "\n")
        smap, found = self.parse(body, ["profile", "every-profile", "machine"])
        self.assertEqual(found, [])
        self.assertEqual(smap.regions["pipeline-tab"].rules, ["UX-10"])

    def test_root_must_be_first(self):
        _, found = self.parse("tab | app | none | - | A tab.\napp | - | none | - | The app.\n")
        self.assertTrue(any("first line" in e for e in errors(found)))

    def test_description_ends_in_full_stop(self):
        _, found = self.parse("app | - | none | - | The app\n")
        self.assertTrue(any("full stop" in e for e in errors(found)))

    def test_hyphenated_scope_names(self):
        _, found = self.parse("app | - | none | - | The app.\n"
                              "list | app | every-profile | - | Every profile.\n",
                              ["profile", "every-profile", "machine"])
        self.assertEqual(found, [])

    def test_comments_and_blank_lines(self):
        _, found = self.parse("# comment\n\napp | - | none | - | The app.\n")
        self.assertEqual(found, [])

    def test_field_count(self):
        _, found = self.parse("app | - | none | The app.\n")
        self.assertTrue(any("4 fields" in e for e in errors(found)))

    def test_parent_must_precede(self):
        _, found = self.parse("app | - | none | - | The app.\n"
                              "tab | panel | account | - | A tab.\n"
                              "panel | app | account | - | A panel.\n")
        self.assertTrue(any("parent 'panel', which no earlier line" in e for e in errors(found)))

    def test_one_root(self):
        _, found = self.parse("app | - | none | - | The app.\nother | - | none | - | Other.\n")
        self.assertTrue(any("second root" in e for e in errors(found)))

    def test_kebab_case_ids(self):
        _, found = self.parse("App_Main | - | none | - | The app.\n")
        self.assertTrue(any("kebab-case" in e for e in errors(found)))

    def test_undeclared_scope(self):
        _, found = self.parse("app | - | galaxy | - | The app.\n")
        self.assertTrue(any("scope 'galaxy'" in e for e in errors(found)))

    def test_absolute_source_rejected(self):
        _, found = self.parse("app | - | none | C:\\src\\App.tsx | The app.\n")
        self.assertTrue(any("repository-relative" in e for e in errors(found)))

    def test_rules_field_holds_structural_rules_only(self):
        _, found = self.parse("app | - | none | - | The app. | UX-10, UX-12\n")
        self.assertEqual(found, [])
        for rule in ("M3-6", "UX-1", "misplaced"):
            _, found = self.parse(f"app | - | none | - | The app. | {rule}\n")
            self.assertTrue(any("structural judgment rules" in e for e in errors(found)), rule)

    def test_exactly_one_text_block(self):
        _, found = cr.parse_screen_map("No block here.\n", "m.md", SCOPES)
        self.assertTrue(any("exactly one fenced 'text' block" in e for e in errors(found)))

    def test_misplaced_region_is_a_candidate_unless_recorded(self):
        body = ("app | - | none | - | The app.\n"
                "panel | app | account | - | One account.\n"
                "strip | panel | none | - | A tab strip.\n"
                "jobs | strip | instance | - | Jobs across the installation.\n")
        smap, _ = self.parse(body)
        found = cr.map_hits(cr.Atlas(SCOPES, [smap]))
        # The none-scoped strip is skipped; the nearest scoped ancestor is the panel. A hit
        # on a region no requirements file places is a warning, never a failure.
        self.assertEqual([f.level for f in found], ["warning"])
        self.assertIn("UX-10 hit:", found[0].message)
        self.assertIn("'panel' (account)", found[0].message)
        smap, _ = self.parse(body.replace("installation.\n", "installation. | UX-10\n"))
        self.assertEqual(cr.map_hits(cr.Atlas(SCOPES, [smap])), [])


class SeamTest(unittest.TestCase):
    def test_fixture_seam(self):
        seam, found = cr.parse_seam(cr.read(SEAM), SEAM)
        self.assertEqual(found, [])
        self.assertEqual(seam.scopes, SCOPES)
        self.assertEqual(os.path.normpath(seam.maps_dir),
                         os.path.normpath(os.path.join(FIXTURE, "docs", "design",
                                                       "screen-maps")))

    def test_none_is_not_listed(self):
        _, found = cr.parse_seam("- Scopes: `none`, `profile`\n", "design.md")
        self.assertTrue(any("always allowed" in e for e in errors(found)))

    def test_scopes_line_required(self):
        _, found = cr.parse_seam("# Design\n", "design.md")
        self.assertTrue(any("Scopes" in e for e in errors(found)))


class DesignSeamTest(unittest.TestCase):
    """The seam reader both design checkers share."""

    def test_wrapped_scopes_and_screen_maps_are_read_whole(self):
        text = ("- Scopes: `account`, `household`,\n  `instance`\n"
                "- Screen maps: the maps live in\n  `docs/design/screen-maps/`\n")
        seam, found = cr.parse_seam(text, os.path.join("repo", ".claude", "design.md"))
        self.assertEqual(found, [])
        self.assertEqual(seam.scopes, SCOPES)
        self.assertEqual(os.path.normpath(seam.maps_dir),
                         os.path.normpath(os.path.abspath(
                             os.path.join("repo", "docs", "design", "screen-maps"))))

    def test_findings_name_the_line_the_field_starts_on(self):
        _, found = cr.parse_seam("# Design\n\n- Scopes: `account`,\n  `Household`\n",
                                 "design.md")
        self.assertEqual([(f.line, f.message) for f in found if f.level == "error"],
                         [(3, "scope 'Household' must be lowercase words joined by "
                              "hyphens")])

    def test_continuation_stops_at_a_nested_item(self):
        text = ("- Checks: `npm run checks`\n  - lint: not yet available\n"
                "    (#22)\n- Copy scan: `npm run copy-scan`\n")
        found, _ = design_seam.fields(text)
        self.assertEqual(found["Checks"].value, "`npm run checks`")
        self.assertEqual(found["Copy scan"].value, "`npm run copy-scan`")
        self.assertNotIn("lint", found)

    def test_continuation_stops_at_an_ordered_or_tabbed_nested_item(self):
        for nested in ("  1. lint: not yet available", "  2) lint: not yet available",
                       "  -\tlint: not yet available", "  *\tlint: not yet available"):
            with self.subTest(nested=nested):
                found, _ = design_seam.fields(f"- Checks: `npm run checks`\n{nested}\n")
                self.assertEqual(found["Checks"].value, "`npm run checks`")

    def test_a_wrapped_value_may_start_with_a_number(self):
        found, _ = design_seam.fields("- Scopes: `a`, the narrowest of\n  3 scopes\n")
        self.assertEqual(found["Scopes"].value, "`a`, the narrowest of 3 scopes")

    def test_blank_and_unindented_lines_end_a_field(self):
        text = "- Scopes: `a`\n\n  `b`\n- Apps: `x`\nprose `y`\n"
        found, _ = design_seam.fields(text)
        self.assertEqual(found["Scopes"].value, "`a`")
        self.assertEqual(found["Apps"].value, "`x`")

    def test_fences_are_skipped_and_the_first_item_counts(self):
        text = ("```markdown\n- Scopes: `fenced`\n```\n"
                "- Scopes: `first`\n- Scopes: `second`\n")
        found, repeats = design_seam.fields(text)
        self.assertEqual(design_seam.backticked(found["Scopes"].value), ["first"])
        self.assertEqual(found["Scopes"].line, 4)
        self.assertEqual([(r.name, r.line) for r in repeats], [("Scopes", 5)])

    def test_a_repeated_field_is_a_warning(self):
        text = ("- Scopes: `account`\n- Screen maps: `maps/`\n- Scopes: `household`\n"
                "- Apps: `web`\n- Apps: `mobile`\n")
        seam, found = cr.parse_seam(text, "design.md")
        self.assertEqual(seam.scopes, ["account"])
        self.assertEqual([(f.level, f.line, f.message) for f in found],
                         [("warning", 3, "field 'Scopes' repeats line 1; the first counts")])

    def test_repository_root(self):
        self.assertEqual(design_seam.repository_root(os.path.join("r", ".claude", "d.md")),
                         os.path.abspath("r"))
        self.assertEqual(design_seam.repository_root(os.path.join("r", "d.md")),
                         os.path.abspath("r"))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmp, "tally")
        shutil.copytree(FIXTURE, self.repo)
        self.seam = os.path.join(self.repo, ".claude", "design.md")
        self.req = os.path.join(self.repo, "docs", "product", "12-statement-imports.md")
        os.makedirs(os.path.dirname(self.req), exist_ok=True)
        with open(self.req, "w", encoding="utf-8") as handle:
            handle.write(VALID)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cr.main(list(args))
        return code, out.getvalue()

    def test_seam_finds_maps_and_new_regions_are_required(self):
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 1, out)
        self.assertIn("adds region 'imports'", out)

    def add_map_lines(self, lines):
        map_path = os.path.join(self.repo, "docs", "design", "screen-maps", "web.md")
        text = cr.read(map_path)
        with open(map_path, "w", encoding="utf-8") as handle:
            handle.write(_insert(text, lines))

    def write(self, path, text):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def test_passes_once_map_lines_are_added(self):
        self.add_map_lines(NEW_LINES)
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 0, out)
        self.assertIn("0 error(s), 0 UX-10 candidate(s), 0 warning(s)", out)

    def test_candidate_on_a_placed_region_exits_3(self):
        self.add_map_lines(NEW_LINES + "history-tab | account-panel | household | - | "
                                       "Every import.\n")
        self.write(self.req, VALID.replace("`import-history` (new)", "`history-tab` (new)"))
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 3, out)
        self.assertIn("0 error(s), 1 UX-10 candidate(s)", out)

    def test_candidate_elsewhere_in_a_map_exits_0(self):
        self.add_map_lines(NEW_LINES + "history-tab | account-panel | household | - | "
                                       "Every import.\n")
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 0, out)
        self.assertIn("0 UX-10 candidate(s), 1 warning(s)", out)

    def test_seam_without_screen_maps_line_is_an_error_with_requirements(self):
        text = cr.read(self.seam).replace("- Screen maps: `docs/design/screen-maps/`\n", "")
        self.write(self.seam, text)
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 1, out)
        self.assertIn("no screen map was loaded", out)
        code, out = self.run_cli("--seam", self.seam)  # seam alone: a warning only
        self.assertEqual(code, 0, out)

    def test_empty_map_directory_is_an_error_with_requirements(self):
        os.remove(os.path.join(self.repo, "docs", "design", "screen-maps", "web.md"))
        code, out = self.run_cli(self.req, "--seam", self.seam)
        self.assertEqual(code, 1, out)
        self.assertIn("no screen map was loaded", out)

    def test_readme_in_map_directory_is_skipped(self):
        readme = os.path.join(self.repo, "docs", "design", "screen-maps", "README.md")
        with open(readme, "w", encoding="utf-8") as handle:
            handle.write("# Screen maps\n\n```text\n<region> | <parent> | <scope> | "
                         "<source> | <description> [| <rules>]\n```\n")
        code, out = self.run_cli("--seam", self.seam)
        self.assertEqual(code, 0, out)

    def test_wrapped_states_line(self):
        text = VALID.replace("States: populated, empty, loading, failure.\n\n### US-2",
                             "States: populated, empty,\nloading, failure.\n\n### US-2")
        self.assertEqual(errors(cr.check_requirements(text, "req.md", None)), [])

    def test_seam_only(self):
        code, out = self.run_cli("--seam", self.seam)
        self.assertEqual(code, 0, out)

    def test_missing_file_is_a_usage_error(self):
        import contextlib
        with contextlib.redirect_stderr(io.StringIO()):
            code, _ = self.run_cli(os.path.join(self.tmp, "absent.md"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
