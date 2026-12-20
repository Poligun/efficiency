#!/usr/bin/env python3
"""Tests for check_contamination.py.

The fixture cases build a temporary skills directory, so they do not depend on
this repository's fixtures; the last case runs the check on the repository.

Run:  python test_check_contamination.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_contamination as cc  # noqa: E402


class DesignSkills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.object(cc, "HERE", self.tmp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.write("ux-designer/evals/fixtures/grove/web/lang/en.json", '{"a": "Prune the quince trees"}')
        self.write("ux-designer/evals/fixtures/grove/docs/design/screen-maps/web.md",
                   "# region-id | parent-id | scope | source | description\n"
                   "quince-press | web | grove | - | The press with the cider's vintage.\n")

    def write(self, relative: str, body: str) -> None:
        path = os.path.join(self.tmp.name, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)

    def scan(self):
        return cc.scan({"seed-term-that-matches-nothing"}, cc.derive_design_terms())

    def test_fixture_catalog_strings_and_regions_become_terms(self):
        terms = cc.derive_design_terms()
        self.assertIn("prune the quince trees", terms)
        self.assertIn("quince-press", terms)
        self.assertNotIn("parent-id", terms)

    def test_a_fixture_term_in_an_instruction_file_is_reported(self):
        self.write("ux-designer/SKILL.md", "Intro.\nAs in \u201cPrune the Quince trees\u201d.\n")
        self.write("product-manager/references/screen-map.md", "The `quince-press` region.\n")
        self.assertEqual([(hit[0], hit[1], hit[2]) for hit in self.scan()], [
            ("product-manager/references/screen-map.md", 1, "quince-press"),
            ("ux-designer/SKILL.md", 2, "prune the quince trees"),
        ])

    def test_meta_evals_and_script_tests_are_exempt(self):
        self.write("ux-designer/meta/glossary.md", "quince-press\n")
        self.write("ux-designer/evals/evals.json.md", "quince-press\n")
        self.write("ux-designer/scripts/test_check.py", "REGION = 'quince-press'\n")
        self.assertEqual(self.scan(), [])

    def test_a_test_file_outside_scripts_is_not_exempt(self):
        self.write("ux-designer/references/test_notes.py", "REGION = 'quince-press'\n")
        self.write("ux-designer/scripts/helpers/test_deep.py", "REGION = 'quince-press'\n")
        self.assertEqual([hit[0] for hit in self.scan()], [
            "ux-designer/references/test_notes.py", "ux-designer/scripts/helpers/test_deep.py"])

    def test_a_review_skill_test_file_is_scanned(self):
        self.write("deep-code-review/scripts/test_scope.py", "x = 'seed-term-that-matches-nothing'\n")
        self.assertEqual([hit[0] for hit in self.scan()], ["deep-code-review/scripts/test_scope.py"])

    def test_a_design_fixture_term_does_not_indict_a_review_skill(self):
        self.write("deep-code-review/SKILL.md", "The quince-press example.\n")
        self.assertEqual(self.scan(), [])


class Repository(unittest.TestCase):
    def test_the_repository_is_clean_and_the_design_fixtures_yield_terms(self):
        self.assertTrue(cc.derive_design_terms())
        self.assertEqual(cc.scan(cc.derive_terms(), cc.derive_design_terms()), [])


if __name__ == "__main__":
    unittest.main()
