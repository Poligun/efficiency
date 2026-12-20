#!/usr/bin/env python3
"""Tests for check_private_terms.py.

Every source and diff here is synthetic and written to a temporary directory
outside the repository. No test reads a configured private source, and the
defaults under the home directory are patched out, so the suite gives the
same result on a machine with a configuration and on one without.

Run:  python test_check_private_terms.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_private_terms as cpt  # noqa: E402


def harvested(kind: str, body: str, **options) -> dict[str, str]:
    terms = cpt.Terms()
    cpt.HARVESTERS[kind](body, terms, dict(options))
    return terms.kinds


def diff_of(path: str, *lines: str, start: int = 1) -> str:
    head = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +{start},{len(lines)} @@\n"
    return head + "".join(f"+{line}\n" for line in lines)


class Normalization(unittest.TestCase):
    def test_case_quotes_dashes_and_whitespace_fold(self):
        self.assertEqual(cpt.normalize("  \u201cSorts\u00a0the  Queue\u201d \u2014 it\u2019s\tdone "), '"sorts the queue" - it\'s done')

    def test_escaped_quotes_read_as_quotes(self):
        self.assertEqual(cpt.normalize('li.row \\"Quince\\"'), 'li.row "quince"')

    def test_compatibility_forms_fold(self):
        self.assertEqual(cpt.normalize("ﬁle\u2026"), "file...")


class Filtering(unittest.TestCase):
    def test_short_terms_are_dropped(self):
        self.assertFalse(cpt.keep("fig-tab", 8))
        self.assertFalse(cpt.keep("Fig tart", 9))

    def test_a_phrase_of_common_words_is_dropped(self):
        self.assertFalse(cpt.keep("Save your changes", 8))
        self.assertFalse(cpt.keep("Shared by", 8))

    def test_generic_interface_nouns_are_common_words(self):
        for phrase in ("Close the dialog", "Icon button", "Medlar tab", "Switch the quince card"):
            with self.subTest(phrase):
                self.assertFalse(cpt.keep(phrase, 8))
        self.assertTrue(cpt.keep("medlar-tab", 8))

    def test_a_phrase_needs_two_distinctive_words(self):
        self.assertFalse(cpt.keep("Open the orchard", 8))
        self.assertTrue(cpt.keep("Prune the orchard", 8))

    def test_one_plain_word_is_dropped_and_an_identifier_kept(self):
        self.assertFalse(cpt.keep("Persimmon", 8))
        self.assertTrue(cpt.keep("orchard-panel", 8))
        self.assertTrue(cpt.keep("OrchardPanel.tsx", 8))
        self.assertTrue(cpt.keep("div.QuinceBox-root", 8))

    def test_numbers_alone_are_dropped(self):
        self.assertFalse(cpt.keep("2026-12-19", 8))

    def test_min_length_is_configurable(self):
        self.assertFalse(cpt.keep("fig-tab", 8))
        self.assertTrue(cpt.keep("fig-tab", 6))


class Harvesters(unittest.TestCase):
    def test_json_catalog_takes_values_and_not_keys(self):
        found = harvested("json-catalog", json.dumps({
            "orchard.prune.button": "Prune the quince trees",
            "nested": {"orchard.empty": "No medlars were picked. Plant a medlar sapling first."},
        }))
        self.assertEqual(found.get("prune the quince trees"), "catalog string")
        self.assertIn("plant a medlar sapling first", found)  # each sentence of a value
        self.assertNotIn("orchard.prune.button", found)

    def test_json_catalog_splits_at_icu_placeholders(self):
        found = harvested("json-catalog", json.dumps({
            "a": "Grafted {count, plural, one {# quince scion} other {# quince scions}} onto {name}",
        }))
        self.assertIn("quince scion", found)
        self.assertIn("quince scions", found)
        raw = "grafted {count, plural, one {# quince scion} other {# quince scions}} onto {name"
        self.assertEqual([term for term in found if "{" in term], [raw])  # the raw message is a term too

    def test_json_catalog_keeps_a_raw_message_whose_pieces_all_fail_the_filter(self):
        found = harvested("json-catalog", json.dumps({"a": "{medlars} of {quinces} left"}))
        self.assertEqual(list(found), ["medlars} of {quinces} left"])  # edge braces are trimmed

    def test_json_findings_reads_element_names(self):
        found = harvested("json-findings", json.dumps({"findings": [
            {"rule": "UX-2", "element": 'q-shelf >> li.medlar-row "Ripen the medlars" #3 (non-text)', "state": "harvest-moon"},
            {"rule": "UX-3", "element": 'span.fig-chip "Figs" and div.QuinceBox-root #41'},
        ]}))
        self.assertEqual(found.get('q-shelf >> li.medlar-row "ripen the medlars'), "element name")
        self.assertEqual(found.get("q-shelf >> li.medlar-row"), "element name")
        self.assertEqual(found.get("li.medlar-row"), "element name")
        self.assertNotIn("q-shelf", found)  # a step too short to keep
        self.assertEqual(found.get("ripen the medlars"), "quoted text")
        self.assertEqual(found.get("div.quincebox-root"), "element name")
        self.assertEqual(found.get("span.fig-chip"), "element name")
        self.assertNotIn("harvest-moon", found)  # a field that was not named
        self.assertFalse(any("#3" in term or "non-text" in term for term in found))

    def test_json_findings_takes_every_selector_step_shaped_like_an_identifier(self):
        found = harvested("json-findings", json.dumps({"element": 'grove-shell >> medlar-shelf >> button "Ripen"'}))
        self.assertEqual(found.get("grove-shell"), "element name")
        self.assertEqual(found.get("medlar-shelf"), "element name")
        self.assertNotIn("button", found)

    def test_json_findings_named_fields_and_inventory_keys(self):
        body = json.dumps({"states": {"harvest-moon": {"laptop": {"words": 20}}, "frost-warning": {}}, "note": "medlar-ledger"})
        self.assertEqual(harvested("json-findings", body, fields=[], keys_of=["states"]),
                         {"harvest-moon": "inventory key", "frost-warning": "inventory key"})
        self.assertIn("medlar-ledger", harvested("json-findings", body, fields=["note"]))

    def test_ts_strings_takes_literals_templates_and_jsx_text(self):
        found = harvested("ts-strings", """
            import { Orchard } from '@grove-kit/orchard-widgets';
            // The gardener's "Compost the windfalls" is a comment, not a literal.
            const TITLE = 'Graft the quince scions';
            const NOTE = "It\\'s a medlar\\u0021 ledger";
            const PATH = `grove/${id}/medlar-ledger.csv`;
            export const Row = () => (
              <li className="medlar-row">
                Don't prune the damson hedge
                <b>Espalier the pear cordon</b> {count}
              </li>
            );
        """)
        self.assertEqual(found.get("graft the quince scions"), "string literal")
        self.assertIn("it's a medlar! ledger", found)
        self.assertIn("/medlar-ledger.csv", found)
        self.assertIn("medlar-row", found)
        self.assertEqual(found.get("espalier the pear cordon"), "JSX text")
        self.assertIn("don't prune the damson hedge", found)
        self.assertNotIn("@grove-kit/orchard-widgets", found)
        self.assertFalse(any("compost" in term for term in found))

    def test_ts_strings_reads_an_element_name_literal(self):
        found = harvested("ts-strings", """expect(nameOf(el)).toBe('q-shelf >> button "Ripen"');""")
        self.assertEqual(found.get("q-shelf >> button"), "element name")

    def test_ts_strings_splits_message_placeholders(self):
        found = harvested("ts-strings", "const m = { defaultMessage: 'Grafted onto {name} beside the orchard wall' };")
        self.assertIn("beside the orchard wall", found)
        self.assertFalse(any("{" in term for term in found))

    def test_markdown_table_takes_cells_paths_and_code_spans(self):
        found = harvested("markdown-table", "\n".join([
            "The format separates fields with ` | `, and no field holds a `|` of its own.",
            "",
            "| Region | Meaning |",
            "| --- | :-: |",
            "| `medlar-shelf` | The shelf where [medlars ripen](shelf.md). |",
            "```text",
            "# region-id | parent-id | scope | source | description",
            "quince-press | orchard-page | grove | web/app/QuincePress.tsx | The press with the cider's vintage.",
            "```",
        ]))
        self.assertEqual(found.get("medlar-shelf"), "table cell")
        self.assertIn("the shelf where medlars ripen", found)
        self.assertIn("quince-press", found)
        self.assertIn("web/app/quincepress.tsx", found)
        self.assertEqual(found.get("quincepress.tsx"), "file name")
        self.assertIn("the press with the cider's vintage", found)
        self.assertNotIn("parent-id", found)  # a comment row names the fields
        self.assertFalse(any("separates fields" in term or "no field holds" in term for term in found))

    def test_lines_are_taken_as_written(self):
        found = harvested("lines", "# a comment\n\nGrove\n  Medlar Ledger  \n")
        self.assertEqual(found, {"grove": "listed term", "medlar ledger": "listed term"})


class Matching(unittest.TestCase):
    def matcher(self, *raw: str) -> cpt.Matcher:
        terms = cpt.Terms()
        for term in raw:
            terms.add(term, "listed term", filtered=False)
        return cpt.Matcher(terms)

    def scan(self, matcher, *lines, path="doc.md", start=1):
        return cpt.scan(cpt.added_lines(diff_of(path, *lines, start=start)), matcher)

    def test_a_term_matches_through_case_and_typographic_quotes(self):
        hits = self.scan(self.matcher('li.row "Ripen the medlars"'), "It shows `li.row \u201cRIPEN the  medlars\u201d` twice.", start=7)
        self.assertEqual(hits, [("doc.md", 7, "listed term", 'li.row "ripen the medlars')])

    def test_a_term_matches_only_at_word_boundaries(self):
        matcher = self.matcher("quince-press")
        self.assertEqual(self.scan(matcher, "the quince-pressing shed", "a quince-presses list"), [])
        self.assertEqual(len(self.scan(matcher, "see `quince-press`.", "(quince-press)")), 2)

    def test_a_term_wrapped_across_added_lines_is_found_at_its_first_line(self):
        hits = self.scan(self.matcher("Prune the quince trees"), "A defect: the page says \"Prune the", "  quince trees\" on every row.", start=40)
        self.assertEqual([(hit[1], hit[3]) for hit in hits], [(40, "prune the quince trees")])

    def test_emphasis_marks_and_backticks_do_not_hide_a_term(self):
        matcher = self.matcher("Prune the quince trees", "li.row >> quince-press")
        for line in ("It says **Prune** the _quince_ trees.", "It says *Prune the quince trees*.",
                     "It says `Prune` the `quince trees`.", "As in li.row >> `quince-press`."):
            with self.subTest(line):
                self.assertEqual(len(self.scan(matcher, line)), 1)

    def test_snake_case_is_not_read_as_emphasis(self):
        matcher = self.matcher("quince_press_count", "__medlar__.py")
        self.assertEqual(len(self.scan(matcher, "x = quince_press_count + 1", "see __medlar__.py")), 2)
        self.assertEqual(self.scan(self.matcher("quince press"), "the quince_press value"), [])

    def test_a_term_wrapped_inside_comments_or_a_quotation_is_found(self):
        matcher = self.matcher("Prune the quince trees")
        cases = (
            ("# The page says Prune the", "# quince trees on every row."),
            ("    // The page says Prune the", "    // quince trees on every row."),
            ("> The page says Prune the", "> quince trees on every row."),
            (" * The page says Prune the", " * quince trees on every row."),
            ("- The page says Prune the", "  quince trees on every row."),
        )
        for lines in cases:
            with self.subTest(lines[0]):
                self.assertEqual([hit[1] for hit in self.scan(matcher, *lines, start=3)], [3])

    def test_a_marker_needs_a_space_to_be_dropped(self):
        self.assertEqual(len(self.scan(self.matcher("#quince-press"), "#quince-press { color: red }")), 1)

    def test_string_escapes_in_a_scanned_line_are_read(self):
        matcher = self.matcher('li.row "Ripen the medlars"', "Prune the quince trees")
        self.assertEqual(len(self.scan(matcher, '"note": "As in li.row \\u201cRipen the medlars\\u201d."')), 1)
        self.assertEqual(len(self.scan(matcher, '"text": "Prune the\\nquince\\ttrees"')), 1)

    def test_a_line_break_tag_is_a_space(self):
        matcher = self.matcher("Prune the quince trees")
        self.assertEqual(len(self.scan(matcher, "| Prune the<br>quince<BR/>trees | 3 |")), 1)

    def test_an_added_line_that_starts_with_two_plus_signs_is_not_a_file_header(self):
        diff = "\n".join([
            "diff --git a/a.md b/a.md", "--- a/a.md", "+++ b/a.md", "@@ -4,2 +4,4 @@",
            " context", "+++ b/other.md", "+quince-press", "--- not a header", " context",
            "\\ No newline at end of file",
        ])
        lines = list(cpt.added_lines(diff))
        self.assertEqual(lines, [("a.md", 5, "++ b/other.md"), ("a.md", 6, "quince-press")])

    def test_a_hunk_header_without_counts_holds_one_line(self):
        diff = "\n".join(["--- a/a.md", "+++ b/a.md", "@@ -3 +3 @@", "-old", "+quince-press", "--- a/b.md", "+++ b/b.md", "@@ -0,0 +1 @@", "+x"])
        self.assertEqual(list(cpt.added_lines(diff)), [("a.md", 3, "quince-press"), ("b.md", 1, "x")])

    def test_a_blank_line_ends_the_joined_block(self):
        self.assertEqual(self.scan(self.matcher("Prune the quince trees"), "Prune the", "", "quince trees"), [])

    def test_the_longest_term_at_a_position_is_reported_once(self):
        hits = self.scan(self.matcher("quince-press", "quince-press | orchard-page"), "quince-press | orchard-page | grove")
        self.assertEqual([hit[3] for hit in hits], ["quince-press | orchard-page"])

    def test_only_added_lines_are_scanned_and_numbered_by_the_new_file(self):
        diff = "\n".join([
            "diff --git a/a.md b/a.md", "--- a/a.md", "+++ b/a.md",
            "@@ -10,2 +10,2 @@ heading",
            " context with quince-press", "-removed quince-press", "+added quince-press",
            "@@ -30 +31,2 @@", "+nothing", "+quince-press again",
            "diff --git a/gone.md b/gone.md", "--- a/gone.md", "+++ /dev/null",
            "@@ -1 +0,0 @@", "-quince-press",
        ])
        hits = cpt.scan(cpt.added_lines(diff), self.matcher("quince-press"))
        self.assertEqual([(hit[0], hit[1]) for hit in hits], [("a.md", 11), ("a.md", 32)])


class CommandLine(unittest.TestCase):
    """main() end to end, on a temporary private source and a diff file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        absent = os.path.join(self.dir, "absent")
        for patch in (
            mock.patch.object(cpt, "DEFAULT_CONFIG", absent + ".json"),
            mock.patch.object(cpt, "DEFAULT_TERMS", absent + ".txt"),
            mock.patch.dict(os.environ),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("PRIVATE_TERMS_CONFIG", None)
        os.environ.pop("SCRUB_TERMS_FILE", None)
        self.write("private/web/lang/en.json", json.dumps({"a": "Prune the quince trees", "b": "Ripen the medlars"}))
        self.write("private/web/known-findings.json", json.dumps({"findings": [{"element": 'div.QuinceBox-root "Figs" #4'}]}))
        self.config = self.write("config.json", json.dumps({"root": "private", "sources": [
            {"kind": "json-catalog", "path": "web/lang/*.json"},
            {"kind": "json-findings", "path": "**/known-findings.json"},
        ]}))
        self.allow = self.write("allow.json", json.dumps({"entries": []}))
        self.leak = self.write("leak.diff", diff_of("skills/x/ref.md", "Fine.", "As in `div.QuinceBox-root #4`, and \u201cripen the medlars\u201d.", start=5))
        self.clean = self.write("clean.diff", diff_of("skills/x/ref.md", "Sorts the queue by file size."))

    def write(self, relative: str, body: str) -> str:
        path = os.path.join(self.dir, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)
        return path

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cpt.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def check(self, diff: str, *extra: str) -> tuple[int, str, str]:
        arguments = ["--diff-file", diff, *extra]
        if "--allowlist" not in extra:
            arguments += ["--allowlist", self.allow]
        if "--config" not in extra and "--terms" not in extra:
            arguments += ["--config", self.config]
        return self.run_main(*arguments)

    def test_a_leak_exits_1_and_names_file_line_kind_and_term_only(self):
        code, out, _ = self.check(self.leak)
        self.assertEqual(code, 1)
        self.assertIn("skills/x/ref.md:6  [element name]  div.quincebox-root", out)
        self.assertIn("skills/x/ref.md:6  [catalog string]  ripen the medlars", out)
        self.assertNotIn("prune the quince trees", out.lower())  # a term that did not match stays private
        self.assertNotIn("As in", out)  # the line itself is not echoed
        self.assertNotIn("private", out.lower().replace("private term", ""))  # nor any source path

    def test_a_clean_diff_exits_0(self):
        code, out, _ = self.check(self.clean)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("CLEAN: 1 line(s)"))
        self.assertIn("against 4 active term(s) (4 harvested, 1 more dropped by the filters, 0 allowlisted)", out)

    def test_a_target_with_no_added_line_exits_3_unless_allowed(self):
        deletion = self.write("deletion.diff", "diff --git a/a.md b/a.md\n--- a/a.md\n+++ b/a.md\n@@ -1,2 +1 @@\n context\n-gone\n")
        for diff in (deletion, self.write("empty.diff", "")):
            with self.subTest(diff=os.path.basename(diff)):
                code, out, err = self.check(diff)
                self.assertEqual(code, 3)
                self.assertEqual(out, "")
                self.assertIn("NOT CHECKED: no added line", err)
                code, out, _ = self.check(diff, "--allow-empty")
                self.assertEqual(code, 0)
                self.assertTrue(out.startswith("CLEAN: 0 line(s)"))

    def test_empty_standard_input_exits_3(self):
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(b""))):
            self.assertEqual(self.check("-")[0], 3)

    def test_a_source_whose_files_yield_nothing_exits_3_unless_optional(self):
        self.write("private/empty-terms.txt", "# only a comment\n\n")
        self.write("private/web/empty.json", "{}")
        for kind, path in (("lines", "empty-terms.txt"), ("json-catalog", "web/empty.json"), ("json-findings", "web/lang/en.json")):
            with self.subTest(kind):
                sources = [{"kind": "json-catalog", "path": "web/lang/*.json"}, {"kind": kind, "path": path}]
                config = self.write("hollow.json", json.dumps({"root": "private", "sources": sources}))
                code, _, err = self.check(self.clean, "--config", config)
                self.assertEqual(code, 3)
                self.assertIn(f"source 2 ({kind}) matches 1 file(s) and yields nothing", err)
                sources[1]["optional"] = True
                config = self.write("hollow.json", json.dumps({"root": "private", "sources": sources}))
                self.assertEqual(self.check(self.clean, "--config", config)[0], 0)

    def test_a_source_whose_values_are_all_dropped_still_counts_as_read(self):
        self.write("private/web/short.json", json.dumps({"a": "Save", "b": "Cancel"}))
        sources = [{"kind": "json-catalog", "path": "web/lang/*.json"}, {"kind": "json-catalog", "path": "web/short.json"}]
        config = self.write("short.json", json.dumps({"root": "private", "sources": sources}))
        self.assertEqual(self.check(self.clean, "--config", config)[0], 0)

    def test_a_term_list_inside_the_repository_is_refused(self):
        listed = self.write("inside/terms.txt", "medlars\n")
        with mock.patch.object(cpt, "REPO", os.path.join(self.dir, "inside")):
            code, _, err = self.check(self.leak, "--terms", listed)
        self.assertEqual(code, 2)
        self.assertIn("term list lies inside this repository", err)

    def test_no_configured_source_exits_3_and_says_nothing_was_checked(self):
        code, out, err = self.run_main("--diff-file", self.clean)
        self.assertEqual(code, 3)
        self.assertEqual(out, "")
        self.assertIn("NOT CHECKED", err)
        self.assertIn("PRIVATE_TERMS_CONFIG", err)

    def test_the_environment_names_the_configuration(self):
        os.environ["PRIVATE_TERMS_CONFIG"] = self.config
        code, _, _ = self.run_main("--diff-file", self.leak, "--allowlist", self.allow)
        self.assertEqual(code, 1)

    def test_a_term_list_alone_is_a_source_by_flag_or_environment(self):
        listed = self.write("terms.txt", "# private\nmedlars\n")
        self.assertEqual(self.check(self.leak, "--terms", listed)[0], 1)
        os.environ["SCRUB_TERMS_FILE"] = listed
        code, out, _ = self.run_main("--diff-file", self.leak, "--allowlist", self.allow)
        self.assertEqual(code, 1)
        self.assertIn("[listed term]  medlars", out)

    def test_a_source_that_matches_no_file_exits_3_unless_optional(self):
        sources = [{"kind": "json-catalog", "path": "web/lang/*.json"}, {"kind": "lines", "path": "moved/terms.txt"}]
        config = self.write("stale.json", json.dumps({"root": "private", "sources": sources}))
        code, _, err = self.check(self.clean, "--config", config)
        self.assertEqual(code, 3)
        self.assertIn("source 2 (lines) matches no file", err)
        sources[1]["optional"] = True
        config = self.write("stale.json", json.dumps({"root": "private", "sources": sources}))
        self.assertEqual(self.check(self.clean, "--config", config)[0], 0)

    def test_sources_that_yield_no_term_exit_3(self):
        self.write("private/web/lang/en.json", json.dumps({"a": "Save", "b": "Cancel"}))
        config = self.write("thin.json", json.dumps({"root": "private", "sources": [{"kind": "json-catalog", "path": "web/lang/en.json"}]}))
        code, _, err = self.check(self.clean, "--config", config)
        self.assertEqual(code, 3)
        self.assertIn("yielded no term", err)

    def test_usage_errors_exit_2(self):
        cases = {
            "a named configuration that is missing": ["--config", os.path.join(self.dir, "none.json")],
            "a named term list that is missing": ["--terms", os.path.join(self.dir, "none.txt")],
            "a named allowlist that is missing": ["--allowlist", os.path.join(self.dir, "none.json")],
            "an unknown flag": ["--frobnicate"],
            "two targets": ["--tree"],
            "an unknown kind": ["--config", self.write("k.json", json.dumps({"sources": [{"kind": "yaml", "path": "x"}]}))],
            "no sources list": ["--config", self.write("s.json", json.dumps({"paths": []}))],
            "a configuration that is not JSON": ["--config", self.write("j.json", "{")],
            "a source that is not JSON": ["--config", self.write("b.json", json.dumps({"sources": [{"kind": "json-catalog", "path": "leak.diff"}]}))],
            "a diff that is missing": ["--diff-file", os.path.join(self.dir, "none.diff")],
        }
        for name, extra in cases.items():
            with self.subTest(name):
                code, out, err = self.check(self.clean, *extra)
                self.assertEqual(code, 2, err)
                self.assertNotIn("CLEAN", out)

    def test_a_configuration_inside_the_repository_is_refused(self):
        with mock.patch.object(cpt, "REPO", self.dir):
            code, _, err = self.check(self.clean)
        self.assertEqual(code, 2)
        self.assertIn("inside this repository", err)

    def test_the_allowlist_removes_a_term_and_a_pattern(self):
        allow = self.write("allow.json", json.dumps({"entries": [
            {"term": "Ripen the Medlars", "reason": "Agreed public for this test."},
            {"pattern": "div\\.[a-z]+box-root", "reason": "Generic component-library class."},
        ]}))
        code, out, _ = self.check(self.leak, "--allowlist", allow)
        self.assertEqual(code, 0, out)
        self.assertIn("2 allowlisted", out)
        code, out, _ = self.check(self.leak, "--allowlist", allow, "--no-allowlist")
        self.assertEqual(code, 1)

    def test_an_allowlist_pattern_must_match_the_whole_term(self):
        allow = self.write("allow.json", json.dumps({"entries": [{"pattern": "medlars", "reason": "Too narrow to match."}]}))
        self.assertEqual(self.check(self.leak, "--allowlist", allow)[0], 1)

    def test_an_allowlist_entry_needs_a_reason_and_one_matcher(self):
        for entries in ([{"term": "ripen the medlars"}], [{"term": "x", "reason": " "}],
                        [{"reason": "No matcher."}], [{"term": "x", "pattern": "x", "reason": "Both."}],
                        [{"pattern": "(", "reason": "Bad pattern."}]):
            with self.subTest(entries=entries):
                allow = self.write("allow.json", json.dumps({"entries": entries}))
                code, _, err = self.check(self.leak, "--allowlist", allow)
                self.assertEqual(code, 2)
                self.assertIn("allowlist", err)

    def test_min_length_flag_overrides_the_configuration(self):
        self.write("private/web/lang/en.json", json.dumps({"a": "fig-tab"}))
        diff = self.write("fig.diff", diff_of("a.md", "The `fig-tab` region."))
        self.assertEqual(self.check(diff)[0], 0)
        self.assertEqual(self.check(diff, "--min-length", "6")[0], 1)

    def test_file_names_source(self):
        self.write("private/web/app/QuincePress.tsx", "export {};")
        config = self.write("names.json", json.dumps({"root": "private", "sources": [{"kind": "file-names", "path": "web/app/*.tsx"}]}))
        diff = self.write("names.diff", diff_of("a.md", "quince-press | page | grove | app/QuincePress.tsx | The press."))
        code, out, _ = self.check(diff, "--config", config)
        self.assertEqual(code, 1)
        self.assertIn("a.md:1  [file name]  quincepress.tsx", out)


class Repository(unittest.TestCase):
    """--tree and --range against a temporary git repository."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.root)
        self.terms = os.path.join(self.tmp.name, "terms.txt")
        with open(self.terms, "w", encoding="utf-8") as handle:
            handle.write("quince-press\n")
        self.allow = os.path.join(self.tmp.name, "allow.json")
        with open(self.allow, "w", encoding="utf-8") as handle:
            handle.write('{"entries": []}')
        self.git("init", "-q", "-b", "main")
        self.commit("a.md", "A clean line.\n", "first")
        self.commit("b.md", "Intro.\nThe `quince-press` region.\n", "second")
        with open(os.path.join(self.root, "untracked.md"), "w", encoding="utf-8") as handle:
            handle.write("quince-press\n")

    def git(self, *arguments: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", self.root, *identity, *arguments], check=True, capture_output=True)

    def commit(self, name: str, body: str, message: str) -> None:
        with open(os.path.join(self.root, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        self.git("add", name)
        self.git("commit", "-q", "-m", message)

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cpt.main(["--root", self.root, "--terms", self.terms, "--allowlist", self.allow, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_tree_scans_tracked_files_only(self):
        code, out, _ = self.run_main("--tree")
        self.assertEqual(code, 1)
        self.assertIn("b.md:2  [listed term]  quince-press", out)
        self.assertNotIn("untracked.md", out)

    def test_range_scans_the_lines_a_range_adds(self):
        self.assertEqual(self.run_main("--range", "HEAD~1..HEAD")[0], 1)
        self.commit("c.md", "Another clean line.\n", "third")
        code, out, _ = self.run_main("--range", "HEAD~1..HEAD")
        self.assertEqual(code, 0, out)

    def test_a_bad_range_is_a_usage_error(self):
        code, _, err = self.run_main("--range", "no-such-ref..HEAD")
        self.assertEqual(code, 2)
        self.assertIn("failed", err)


class ShippedAllowlist(unittest.TestCase):
    def test_every_entry_has_a_reason_and_one_matcher(self):
        terms = cpt.Terms()
        terms.add("placeholder-term", "listed term", filtered=False)
        self.assertEqual(cpt.apply_allowlist(terms, cpt.DEFAULT_ALLOWLIST), 0)

    def test_the_agreed_public_identifiers_are_allowed(self):
        terms = cpt.Terms()
        for term in ("UX-10, UX-12", "M3-2", "aria-hidden", "overflow: auto", "spacing-grid", "@media", "@font-face"):
            terms.add(term, "listed term", filtered=False)
        terms.add("orchard-panel", "listed term", filtered=False)
        cpt.apply_allowlist(terms, cpt.DEFAULT_ALLOWLIST)
        self.assertEqual(list(terms.kinds), ["orchard-panel"])


if __name__ == "__main__":
    unittest.main()
