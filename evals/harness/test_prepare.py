#!/usr/bin/env python3
"""Tests of the eval spec and of the run directory's preparation, on a synthetic git repository.

Run: python -m unittest discover -s evals/harness
"""

from __future__ import annotations

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import launch  # noqa: E402
import prepare  # noqa: E402
from harness_fixtures import Fixture, document, git, write  # noqa: E402
from spec import DEFAULT_ALLOWED_TOOLS, DEFAULT_DENIED_TOOLS, SpecError, parse_eval  # noqa: E402


class SpecTest(unittest.TestCase):
    def test_withhold_files_split_by_the_skills_prefix(self) -> None:
        spec = parse_eval(document(), 7)
        self.assertEqual(spec.skill_withholds, ["skills/alpha/evals/", "skills/*/scripts/test_*.py", "skills/alpha/scripts/score.py"])
        self.assertEqual(spec.removals, ["docs/bench/", "docs/adr/00*-secret.md"])
        self.assertEqual(spec.allowed_tools, list(DEFAULT_ALLOWED_TOOLS))
        self.assertEqual(spec.denied_tools, list(DEFAULT_DENIED_TOOLS))
        self.assertEqual(spec.reduce_screen_maps[0], {"dir": "docs/design/screen-maps", "keep": ["README.md"], "placeholder": "Region."})

    def test_errors(self) -> None:
        cases = {
            "unknown harness field": document(remove=["x"]),
            "must be a relative path": document(working_copy="../x"),
            "leaves out the skill under test": document(skills=["beta"]),
            "`text` must be": document(delete_text=[{"file": "a", "text": ""}]),
            "`through` must be": document(delete_text=[{"file": "a", "text": "x", "through": ""}]),
        }
        for message, doc in cases.items():
            with self.subTest(message), self.assertRaisesRegex(SpecError, message):
                parse_eval(doc, 7)
        doc = document()
        del doc["evals"][0]["harness"]
        with self.assertRaisesRegex(SpecError, "no `harness` object"):
            parse_eval(doc, 7)
        with self.assertRaisesRegex(SpecError, "0 entries"):
            parse_eval(document(), 8)

    def test_the_committed_evals_parse(self) -> None:
        repo = os.path.dirname(os.path.dirname(HERE))
        for skill, ids in (("ux-designer", (1, 3)), ("product-manager", (1, 2, 4))):
            with open(os.path.join(repo, "skills", skill, "evals", "evals.json"), encoding="utf-8") as fh:
                doc = json.load(fh)
            for eval_id in ids:
                with self.subTest(skill=skill, eval=eval_id):
                    spec = parse_eval(doc, eval_id)
                    self.assertEqual(launch.prompt_names_a_skill(spec), [])
                    self.assertIn(f"skills/{skill}/evals/", spec.skill_withholds)


class PrepareTest(Fixture):
    def test_working_copy_is_the_pinned_commit_without_git(self) -> None:
        run_dir, _ = self.prepared("with_skill")
        self.assertEqual(self.read(run_dir, "fixture", "src", "app.txt"), "first\n")
        self.assertFalse(os.path.exists(os.path.join(run_dir, "fixture", ".git")))
        self.assertIsNone(prepare.enclosing_git_repository(run_dir))
        self.assertTrue(os.path.isdir(os.path.join(run_dir, "work")))

    def test_declared_removals_and_reductions(self) -> None:
        run_dir, report = self.prepared("with_skill")
        wc = os.path.join(run_dir, "fixture")
        self.assertFalse(os.path.exists(os.path.join(wc, "docs", "bench")))
        self.assertFalse(os.path.exists(os.path.join(wc, "docs", "adr", "0046-secret.md")))
        self.assertTrue(os.path.exists(os.path.join(wc, "docs", "adr", "0001-kept.md")))
        self.assertEqual(self.read(wc, "docs", "development.md"), "The check reports the repeated text. It runs per state.\n")
        self.assertEqual(
            self.read(wc, "docs", "design", "screen-maps", "web.md"),
            "# Web screen map\n\n```text\napp | - | instance | src/app.txt | Region.\norders | app | account | src/app.txt | Region.\n```\n",
        )
        self.assertEqual(self.read(wc, "docs", "design", "screen-maps", "README.md"), "The format.\n")
        self.assertEqual(report["removed"], ["docs/bench", "docs/adr/0046-secret.md"])
        self.assertEqual(report["screen_maps_reduced"], {"docs/design/screen-maps/web.md": 2})

    def test_pristine_copy_keeps_everything(self) -> None:
        self.prepared("with_skill")
        pristine = os.path.join(self.out, "grader", "pristine")
        self.assertEqual(self.read(pristine, "docs", "bench", "key.md"), "KEY D1\n")
        self.assertIn("hides its filter", self.read(pristine, "docs", "design", "screen-maps", "web.md"))
        self.assertIn("(answer key D2)", self.read(pristine, "docs", "development.md"))

    def test_skills_copy_leaves_out_evals_tests_and_scorers(self) -> None:
        run_dir, report = self.prepared("with_skill")
        skills = os.path.join(run_dir, "skills")
        self.assertEqual(sorted(os.listdir(skills)), ["alpha", "beta"])
        self.assertEqual(sorted(os.listdir(os.path.join(skills, "alpha"))), ["SKILL.md", "references", "scripts"])
        self.assertEqual(os.listdir(os.path.join(skills, "alpha", "scripts")), ["tool.py"])
        self.assertEqual(os.listdir(os.path.join(skills, "beta", "scripts")), [])
        self.assertEqual(
            report["skills_left_out"],
            ["skills/alpha/evals", "skills/alpha/scripts/score.py", "skills/alpha/scripts/test_tool.py", "skills/beta/scripts/test_beta.py"],
        )

    def test_baseline_arm_has_no_skills_copy(self) -> None:
        run_dir, report = self.prepared("baseline")
        self.assertEqual(sorted(os.listdir(run_dir)), ["fixture", "work"])
        self.assertEqual(report["skills_left_out"], [])

    def test_delete_text_takes_a_glob_and_counts_over_its_files(self) -> None:
        doc = document(delete_text=[{"file": "docs/*.md", "text": " (answer key D2)"}])
        run_dir, report = self.prepared("baseline", parse_eval(doc, 7))
        self.assertEqual(report["text_deleted_in"], [{"file": "docs/development.md", "characters": 16}])
        with open(os.path.join(run_dir, "fixture", "docs", "development.md"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "The check reports the repeated text. It runs per state.\n")

    def test_delete_text_counts_a_glob_over_several_files_and_guards_a_file_that_is_not_utf8(self) -> None:
        root = os.path.join(self.tmp, "tree")
        write(root, "app/a.tsx", "one (key D3). two (key D3).\n")
        write(root, "app/b.tsx", "three (key D3).\n")
        write(root, "app/c.tsx", "nothing here\n")
        with open(os.path.join(root, "app", "d.tsx"), "wb") as fh:
            fh.write(b"\xff\xfe binary without the anchor")
        item = {"file": "app/*.tsx", "text": " (key D3)", "count": 3}
        self.assertEqual(prepare._delete_text(root, item), [{"file": "app/a.tsx", "characters": 18}, {"file": "app/b.tsx", "characters": 9}])
        self.assertEqual(self.read(root, "app", "a.tsx"), "one. two.\n")
        self.assertEqual(self.read(root, "app", "b.tsx"), "three.\n")
        with open(os.path.join(root, "app", "d.tsx"), "rb") as fh:
            self.assertEqual(fh.read(), b"\xff\xfe binary without the anchor")
        # `through` deletes from the anchor to the first occurrence of its text on the same line, and the count is of passages.
        write(root, "app/c.tsx", "kept\n * (key: a passage). kept (key: b). end\n")
        self.assertEqual(
            prepare._delete_text(root, {"file": "**/c.tsx", "text": " (key", "through": ")", "count": 2}), [{"file": "app/c.tsx", "characters": 26}]
        )
        self.assertEqual(self.read(root, "app", "c.tsx"), "kept\n *. kept. end\n")
        # A passage that would run past its line, or past the limit, stops the preparation and changes nothing.
        for runaway in ("kept (key: no bracket on this line\nnext line) end\n", "kept (key: " + "x" * 200 + ") end\n"):
            write(root, "app/c.tsx", runaway)
            with self.assertRaisesRegex(prepare.PrepareError, "does not follow the anchor on its line within 200 characters"):
                prepare._delete_text(root, {"file": "app/c.tsx", "text": " (key", "through": ")", "count": 1})
            self.assertEqual(self.read(root, "app", "c.tsx"), runaway)
        write(root, "app/c.tsx", "nothing here\n")
        # A total that differs from the count stops the preparation, and so does an anchor in a file that cannot be rewritten.
        write(root, "app/a.tsx", "one (key D3).\n")
        with self.assertRaisesRegex(prepare.PrepareError, r"\(4 file\(s\)\) holds the anchor text 1 time\(s\), not 3"):
            prepare._delete_text(root, item)
        with open(os.path.join(root, "app", "d.tsx"), "wb") as fh:
            fh.write(b"\xff\xfe binary (key D3)")
        with self.assertRaisesRegex(prepare.PrepareError, "app/d.tsx holds the anchor text and is not UTF-8"):
            prepare._delete_text(root, {**item, "count": 1})

    def test_a_declaration_that_matches_nothing_stops_the_preparation(self) -> None:
        cases = (
            ({"withhold": "docs/gone.md"}, "matches nothing in the working copy"),
            ({"withhold": "skills/alpha/scripts/gone.py"}, "matches nothing in the copied skills"),
            ({"delete_text": [{"file": "docs/development.md", "text": "absent"}]}, "0 time"),
            ({"delete_text": [{"file": "docs/*.md", "text": "absent"}]}, r"docs/\*\.md \(\d+ file\(s\)\) holds the anchor text 0 time"),
            ({"reduce_screen_maps": [{"dir": "docs/none"}]}, "not a directory"),
            ({"withhold": "docs/*/test_notes.md"}, "matches nothing in the working copy"),
        )
        for i, (change, message) in enumerate(cases):
            with self.subTest(message):
                doc = document(**{k: v for k, v in change.items() if k != "withhold"})
                if "withhold" in change:
                    doc["evals"][0]["withhold_files"].append(change["withhold"])
                self.out = os.path.join(self.tmp, f"out-{i}")
                with self.assertRaisesRegex(prepare.PrepareError, message):
                    self.prepared("with_skill", parse_eval(doc, 7))

    def test_a_map_that_reduces_to_no_region_line_stops_the_preparation(self) -> None:
        write(self.repo, "docs/maps/empty.md", "# Map\n\nProse only, and a table in another format.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "three")
        self.commit = git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(prepare.PrepareError, "reduces to no region line"):
            self.prepared("baseline", parse_eval(document(reduce_screen_maps=[{"dir": "docs/maps"}]), 7))

    def test_one_glob_dialect_for_the_working_copy_and_the_skills_copy(self) -> None:
        cases = {
            "docs/*.md": ["docs/development.md"],
            "docs/**/test_*.md": ["docs/deep/er/test_notes.md"],
            "**/README.md": ["docs/design/screen-maps/README.md"],
            "docs/adr/000?-kept.md": ["docs/adr/0001-kept.md"],
            "**/er/": ["docs/deep/er"],
        }
        for pattern, expected in cases.items():
            with self.subTest(pattern):
                self.out = os.path.join(self.tmp, "out-" + str(list(cases).index(pattern)))
                doc = document(delete_text=[], reduce_screen_maps=[])
                doc["evals"][0]["withhold_files"] = ["skills/**/test_*.py", pattern]
                run_dir, report = self.prepared("with_skill", parse_eval(doc, 7))
                self.assertEqual(report["removed"], expected)
                self.assertEqual(report["skills_left_out"][-2:], ["skills/alpha/scripts/test_tool.py", "skills/beta/scripts/test_beta.py"])
        self.assertIsNone(prepare.pattern_regex("skills/*/test_*.py").match("skills/alpha/scripts/test_tool.py"))

    def test_a_run_directory_inside_a_git_repository_is_refused(self) -> None:
        pristine = os.path.join(self.out, "pristine")
        prepare.ensure_pristine(self.spec, self.repo, self.commit, pristine)
        with self.assertRaisesRegex(prepare.PrepareError, "inside the git repository"):
            prepare.prepare_run(self.spec, "baseline", pristine, os.path.join(self.repo, "runs", "x"), self.skills)

    def test_fixture_subdir_and_a_pristine_extract_of_another_commit(self) -> None:
        spec = parse_eval(document(fixture_subdir="docs/design"), 7)
        pristine = os.path.join(self.out, "p")
        prepare.ensure_pristine(spec, self.repo, self.commit, pristine)
        self.assertEqual(os.listdir(pristine), ["screen-maps"])
        with self.assertRaisesRegex(prepare.PrepareError, "holds commit"):
            prepare.ensure_pristine(spec, self.repo, "HEAD", pristine)

    def test_diff_reports_what_the_run_changed(self) -> None:
        run_dir, report = self.prepared("baseline")
        wc = os.path.join(run_dir, "fixture")
        self.assertEqual(prepare.diff_against_manifest(wc, report["manifest"]), {"added": [], "removed": [], "changed": []})
        write(wc, "src/app.txt", "edited\n")
        write(wc, "notes/new.md", "new\n")
        os.remove(os.path.join(wc, "docs", "adr", "0001-kept.md"))
        self.assertEqual(
            prepare.diff_against_manifest(wc, report["manifest"]),
            {"added": ["notes/new.md"], "removed": ["docs/adr/0001-kept.md"], "changed": ["src/app.txt"]},
        )


if __name__ == "__main__":
    unittest.main()
