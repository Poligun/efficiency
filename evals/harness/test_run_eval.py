#!/usr/bin/env python3
"""Tests of the summary and of the `run` command end to end, against a stand-in for `claude`.

No test starts a session. Run: python -m unittest discover -s evals/harness
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_eval  # noqa: E402
import summary  # noqa: E402
from harness_fixtures import Fixture, write  # noqa: E402


def run_record(run: int, status: str, found, cost: float = 1.0, reasons=()) -> dict:
    return {
        "run": run, "status": status, "reasons": list(reasons), "metrics": {"found": found},
        "stats": {"total_cost_usd": cost, "num_turns": 4}, "audit": {"tool_calls": 9},
        "diff": {"added": ["a"], "removed": [], "changed": []},
    }


class SummaryTest(unittest.TestCase):
    HEADER = {"eval_id": "7", "name": "synthetic", "skill": "alpha", "model": "model-x", "commit": "abc1234",
              "skills_revision": "commit 1234567", "generated": "2026-12-19"}

    def build(self) -> dict:
        return summary.build_summary(
            self.HEADER,
            {
                "baseline": [run_record(1, "ok", 1), run_record(2, "ok", 2), run_record(3, "failed", None, reasons=["the transcript holds no result event"])],
                "with_skill": [run_record(2, "void", 9, reasons=["denied-command: gh"]), run_record(1, "ok", 4), run_record(3, "ok", 5)],
            },
            ["found"],
        )

    def test_aggregate_leaves_out_void_and_failed_runs(self) -> None:
        s = self.build()
        self.assertEqual(list(s["arms"]), ["with_skill", "baseline"])
        with_skill = s["arms"]["with_skill"]["aggregate"]
        self.assertEqual((with_skill["runs"], with_skill["ok"], with_skill["void"], with_skill["failed"]), (3, 2, 1, 0))
        self.assertEqual(with_skill["metrics"]["found"], {"values": [4, 5], "mean": 4.5, "min": 4, "max": 5})
        self.assertEqual(with_skill["cost_usd"], 3.0)
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["metrics"]["found"]["mean"], 1.5)
        self.assertEqual([r["run"] for r in s["arms"]["with_skill"]["runs"]], [1, 2, 3])

    def test_markdown_marks_void_runs(self) -> None:
        text = summary.render_markdown(self.build())
        self.assertIn("| 2 | VOID | 9 | 1 | 4 | 1 | 9 | denied-command: gh |", text)
        self.assertIn("| 3 | FAILED | 9 | 1 | 4 | 1 | - | the transcript holds no result event |", text)
        self.assertIn("| Mean found | 4.5 (min 4, max 5) | 1.5 (min 1, max 2) |", text)
        self.assertIn("requested model `model-x`, and their sessions reported no model.", text)

    def test_metric_paths(self) -> None:
        doc = {"summary": {"needs judgment": 2, "flag": True}, "unmatched": [1, 2, 3]}
        self.assertEqual(summary.metric_value(doc, "summary.needs judgment"), 2)
        self.assertEqual(summary.metric_value(doc, "unmatched"), 3)
        self.assertIsNone(summary.metric_value(doc, "summary.flag"))
        self.assertIsNone(summary.metric_value(doc, "summary.absent.deeper"))


class EndToEndTest(Fixture):
    """The `run` command against the stand-in for `claude`."""

    def setUp(self) -> None:
        super().setUp()
        self.evals = os.path.join(self.home, "skills", "alpha", "evals", "evals.json")
        write(self.home, "skills/alpha/evals/evals.json", json.dumps(self.doc))
        os.environ.pop("FAKE_CLAUDE_MODE", None)
        self.addCleanup(os.environ.pop, "FAKE_CLAUDE_MODE", None)

    def main(self, *extra: str) -> tuple[int, str, str]:
        argv = ["run", "--evals", self.evals, "--eval", "7", "--fixture-repo", self.repo, "--out", self.out,
                "--skills-root", self.skills, "--repo", self.home, *extra, "--claude", sys.executable, self.fake_claude]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_eval.main(argv)
        return code, out.getvalue(), err.getvalue()

    def grader(self, *parts: str) -> str:
        return os.path.join(self.out, "grader", "eval-7", *parts)

    def test_dry_run_prepares_and_prints_and_starts_nothing(self) -> None:
        code, out, _ = self.main("--dry-run", "--runs", "1")
        self.assertEqual(code, 0)
        self.assertEqual(out.count('"--disallowedTools"'), 2)
        self.assertIn('"--strict-mcp-config"', out)
        self.assertTrue(os.path.isdir(os.path.join(self.out, "runs", "eval-7", "with_skill", "run-1", "skills", "alpha")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "runs", "eval-7", "baseline", "run-1", "skills")))
        self.assertIn("SKILL.md", self.read(self.grader("with_skill", "run-1", "prompt.md")))
        self.assertFalse(os.path.exists(self.grader("with_skill", "run-1", "transcript.jsonl")))
        self.assertFalse(os.path.exists(self.grader("summary.json")))
        # The real run then starts from the directories the dry run prepared.
        code, _, err = self.main("--runs", "1")
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isfile(self.grader("with_skill", "run-1", "transcript.jsonl")))

    def test_two_arms_repeated_scored_and_summarized(self) -> None:
        code, _, err = self.main("--runs", "2")
        self.assertEqual(code, 0, err)
        s = json.loads(self.read(self.grader("summary.json")))
        self.assertEqual(s["model"], "model-x")
        self.assertEqual(s["commit"], self.commit)
        self.assertEqual(s["session_models"], ["model-x"])
        self.assertEqual(s["arms"]["with_skill"]["aggregate"]["metrics"]["found"]["values"], [2, 2])
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["metrics"]["found"]["values"], [1, 1])
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["metrics"]["unmatched"]["mean"], 2)
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["cost_usd"], 0.02)
        run = s["arms"]["with_skill"]["runs"][0]
        self.assertEqual(run["audit"]["tools"], {"Read": 1, "Bash": 1})
        self.assertEqual(run["diff"], {"added": [], "removed": [], "changed": []})
        self.assertEqual(self.read(self.grader("with_skill", "run-2", "report.md")), "FINDING one\nFINDING two\n")
        self.assertTrue(json.loads(self.read(self.grader("baseline", "run-1", "score.json")))["key_seen"])
        self.assertIn("## Baseline, without the skill", self.read(self.grader("summary.md")))
        # Finished runs are kept, and a rewritten score.json reaches the next summary.
        with open(self.grader("baseline", "run-1", "score.json"), "w", encoding="utf-8") as fh:
            json.dump({"summary": {"found": 7}, "unmatched": []}, fh)
        code, _, err = self.main("--runs", "2")
        self.assertEqual(err.count("kept"), 4)
        values = json.loads(self.read(self.grader("summary.json")))["arms"]["baseline"]["aggregate"]["metrics"]["found"]["values"]
        self.assertEqual(values, [7, 1])

    def test_void_failed_and_changed_runs(self) -> None:
        os.environ["FAKE_CLAUDE_MODE"] = "violation"
        code, _, _ = self.main("--runs", "1", "--arms", "with_skill")
        self.assertEqual(code, 1)
        run = json.loads(self.read(self.grader("with_skill", "run-1", "run.json")))
        self.assertEqual((run["status"], run["reasons"]), ("void", ["denied-command: gh"]))
        self.assertIn("| 1 | VOID |", self.read(self.grader("summary.md")))
        values = json.loads(self.read(self.grader("summary.json")))["arms"]["with_skill"]["aggregate"]["metrics"]["found"]["values"]
        self.assertEqual(values, [])

        os.environ["FAKE_CLAUDE_MODE"] = "noresult"
        self.out = os.path.join(self.tmp, "out2")
        code, _, _ = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 1)
        run = json.loads(self.read(self.grader("baseline", "run-1", "run.json")))
        self.assertEqual((run["status"], run["reasons"]), ("failed", ["the transcript holds no result event"]))

        os.environ["FAKE_CLAUDE_MODE"] = "edit"
        self.out = os.path.join(self.tmp, "out3")
        code, _, _ = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0)
        run = json.loads(self.read(self.grader("baseline", "run-1", "run.json")))
        self.assertEqual(run["diff"], {"added": ["new.txt"], "removed": [], "changed": ["src/app.txt"]})

    def test_setup_errors_exit_2(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        del doc["evals"][0]["harness"]["prompt"]
        write(self.home, "skills/alpha/evals/evals.json", json.dumps(doc))
        code, _, err = self.main("--dry-run")
        self.assertEqual(code, 2)
        self.assertIn("which the baseline arm must not see", err)
        code, _, err = self.main("--dry-run", "--arms", "with_skill", "--out", os.path.join(self.repo, "out"))
        self.assertEqual(code, 2)
        self.assertIn("inside the git repository", err)


if __name__ == "__main__":
    unittest.main()
