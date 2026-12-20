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
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_eval  # noqa: E402
import summary  # noqa: E402
from harness_fixtures import Fixture, write  # noqa: E402


def run_record(run: int, status: str, found, cost: float = 1.0, reasons=(), unscored=None) -> dict:
    return {
        "run": run, "status": status, "reasons": list(reasons), "metrics": {"found": found}, "unscored": unscored,
        "stats": {"total_cost_usd": cost, "num_turns": 4}, "audit": {"tool_calls": 9},
        "diff": {"added": ["a"], "removed": [], "changed": []},
    }


class SummaryTest(unittest.TestCase):
    HEADER = {"eval_id": "7", "name": "synthetic", "skill": "alpha", "model": "model-x", "commit": "abc1234",
              "skills_revision": "commit 1234567", "prompt_source": "harness.prompt", "generated": "2026-12-19"}

    def build(self) -> dict:
        return summary.build_summary(
            self.HEADER,
            {
                "baseline": [
                    run_record(1, "ok", 1), run_record(2, "ok", None, unscored="unscored (scorer exit 2)"),
                    run_record(3, "failed", None, reasons=["the transcript holds no result event"]),
                ],
                "with_skill": [run_record(2, "void", 9, reasons=["denied-command: gh"]), run_record(1, "ok", 4), run_record(3, "ok", 5)],
            },
            ["found"],
        )

    def test_aggregate_leaves_out_void_and_failed_runs(self) -> None:
        s = self.build()
        self.assertEqual(list(s["arms"]), ["with_skill", "baseline"])
        with_skill = s["arms"]["with_skill"]["aggregate"]
        self.assertEqual((with_skill["runs"], with_skill["ok"], with_skill["void"], with_skill["failed"]), (3, 2, 1, 0))
        self.assertEqual(with_skill["metrics"]["found"], {"n": 2, "values": [4, 5], "mean": 4.5, "min": 4, "max": 5})
        self.assertEqual(with_skill["cost_usd"], 3.0)
        baseline = s["arms"]["baseline"]["aggregate"]
        self.assertEqual((baseline["ok"], baseline["unscored"], baseline["metrics"]["found"]["n"]), (2, 1, 1))
        self.assertEqual([r["run"] for r in s["arms"]["with_skill"]["runs"]], [1, 2, 3])

    def test_markdown_marks_void_failed_and_unscored_runs(self) -> None:
        text = summary.render_markdown(self.build())
        self.assertIn("| 2 | VOID | 9 | 1 | 4 | 1 | 9 | denied-command: gh |", text)
        self.assertIn("| 3 | FAILED | 9 | 1 | 4 | 1 | - | the transcript holds no result event |", text)
        self.assertIn("| 2 | ok | 9 | 1 | 4 | 1 | - | unscored (scorer exit 2) |", text)
        self.assertIn("| Mean found | 4.5 (n 2, min 4, max 5) | 1 (n 1, min 1, max 1) |", text)
        self.assertIn("| Unscored runs | 0 | 1 |", text)
        self.assertIn("requested model `model-x`, and their sessions reported no model.", text)
        self.assertIn("not directly comparable with records made before the harness", text)
        plain = summary.render_markdown({**self.build(), "prompt_source": "prompt"})
        self.assertNotIn("not directly comparable", plain)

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

    def run_dir(self, arm: str, run: int = 1) -> str:
        return json.loads(self.read(self.grader(arm, f"run-{run}", "location.json")))["run_dir"]

    def record(self, arm: str, run: int = 1) -> dict:
        return json.loads(self.read(self.grader(arm, f"run-{run}", "run.json")))

    def with_owner(self) -> None:
        self.doc["evals"][0]["owner_answers"] = ".eval/owner.md"
        self.doc["evals"][0]["withhold_files"].append(".eval/")
        del self.doc["evals"][0]["harness"]["scorer"]
        write(self.home, "skills/alpha/evals/evals.json", json.dumps(self.doc))

    def test_dry_run_prepares_and_prints_and_starts_nothing(self) -> None:
        code, out, _ = self.main("--dry-run", "--runs", "1")
        self.assertEqual(code, 0)
        self.assertEqual(out.count('"--disallowedTools"'), 2)
        self.assertIn('"--safe-mode"', out)
        self.assertTrue(os.path.isdir(os.path.join(self.run_dir("with_skill"), "skills", "alpha")))
        self.assertFalse(os.path.exists(os.path.join(self.run_dir("baseline"), "skills")))
        self.assertIn("SKILL.md", self.read(self.grader("with_skill", "run-1", "prompt.md")))
        self.assertFalse(os.path.exists(self.grader("with_skill", "run-1", "transcript.jsonl")))
        self.assertFalse(os.path.exists(self.grader("summary.json")))
        # The real run then starts from the directories the dry run prepared.
        prepared = self.run_dir("with_skill")
        code, _, err = self.main("--runs", "1")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.run_dir("with_skill"), prepared)
        self.assertTrue(os.path.isfile(self.grader("with_skill", "run-1", "transcript.jsonl")))

    def test_run_directories_do_not_name_the_arm(self) -> None:
        self.main("--dry-run", "--runs", "2")
        names = sorted(os.listdir(os.path.join(self.out, "runs", "eval-7")))
        self.assertEqual(len(names), 4)
        for name in names:
            self.assertRegex(name, r"^r-[0-9a-f]{8}$")
        for arm in ("with_skill", "baseline"):
            prompt = self.read(self.grader(arm, "run-1", "prompt.md"))
            command = self.read(self.grader(arm, "run-1", "command.json"))
            for text in (prompt, command):
                self.assertNotIn("baseline", text)
                self.assertNotIn("with_skill", text)

    def test_two_arms_alternate_and_are_scored_and_summarized(self) -> None:
        code, _, err = self.main("--runs", "2")
        self.assertEqual(code, 0, err)
        started = [line.split(":")[0] for line in err.splitlines() if line.endswith("started")]
        self.assertEqual(started, ["with_skill run 1", "baseline run 1", "with_skill run 2", "baseline run 2"])
        s = json.loads(self.read(self.grader("summary.json")))
        self.assertEqual(s["model"], "model-x")
        self.assertEqual(s["commit"], self.commit)
        self.assertEqual(s["session_models"], ["model-x"])
        self.assertEqual(s["prompt_source"], "harness.prompt")
        self.assertEqual(s["arms"]["with_skill"]["aggregate"]["metrics"]["found"]["values"], [2, 2])
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["metrics"]["found"]["values"], [1, 1])
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["metrics"]["unmatched"]["mean"], 2)
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["cost_usd"], 0.02)
        run = s["arms"]["with_skill"]["runs"][0]
        self.assertEqual(run["audit"]["tools"], {"Read": 1, "Bash": 1})
        self.assertEqual(run["diff"], {"added": [], "removed": [], "changed": []})
        self.assertEqual(run["session_turns"], 1)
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
        run = self.record("with_skill")
        self.assertEqual((run["status"], run["reasons"]), ("void", ["denied-command: gh"]))
        self.assertIn("| 1 | VOID |", self.read(self.grader("summary.md")))
        values = json.loads(self.read(self.grader("summary.json")))["arms"]["with_skill"]["aggregate"]["metrics"]["found"]["values"]
        self.assertEqual(values, [])

        os.environ["FAKE_CLAUDE_MODE"] = "noresult"
        self.out = os.path.join(self.tmp, "out2")
        code, _, _ = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 1)
        run = self.record("baseline")
        self.assertEqual((run["status"], run["reasons"]), ("failed", ["the transcript holds no result event"]))

        os.environ["FAKE_CLAUDE_MODE"] = "edit"
        self.out = os.path.join(self.tmp, "out3")
        code, _, _ = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0)
        self.assertEqual(self.record("baseline")["diff"], {"added": ["new.txt"], "removed": [], "changed": ["src/app.txt"]})

    def test_the_session_runs_with_an_empty_home_inside_the_run_directory(self) -> None:
        os.environ["FAKE_CLAUDE_MODE"] = "home"
        with mock.patch.dict(os.environ):
            os.environ.pop("CLAUDE_CONFIG_DIR", None)  # the operator's own setting would be kept
            code, _, err = self.main("--runs", "1")
        self.assertEqual(code, 0, err)
        for arm in ("with_skill", "baseline"):
            home = self.run_dir(arm) + "/home"
            seen_home, config = self.read(self.grader(arm, "run-1", "report.md"))[len("FINDING "):].strip().split("|")
            self.assertEqual(os.path.normcase(os.path.realpath(seen_home)), os.path.normcase(os.path.realpath(home)))
            self.assertEqual(os.listdir(home), [])
            # The sign-in is read from the operator's own Claude directory, which is not copied.
            self.assertEqual(os.path.basename(config), ".claude")
            self.assertNotIn(os.path.normcase(os.path.realpath(self.out)), os.path.normcase(os.path.realpath(config)))
            self.assertTrue(self.record(arm)["home_override"])
            env = json.loads(self.read(self.grader(arm, "run-1", "command.json")))["env"]
            windows = ["USERPROFILE", "HOMEDRIVE", "HOMEPATH"] if os.name == "nt" else []
            self.assertEqual(sorted(env), sorted(["HOME", "CLAUDE_CONFIG_DIR", *windows]))

    def test_a_config_directory_the_operator_set_is_kept(self) -> None:
        os.environ["FAKE_CLAUDE_MODE"] = "home"
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "operator-config")}):
            code, _, err = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0, err)
        config = self.read(self.grader("baseline", "run-1", "report.md")).strip().split("|")[1]
        self.assertEqual(os.path.basename(config), "operator-config")

    def test_no_home_override_leaves_the_environment_alone(self) -> None:
        os.environ["FAKE_CLAUDE_MODE"] = "home"
        code, _, err = self.main("--runs", "1", "--arms", "baseline", "--no-home-override")
        self.assertEqual(code, 0, err)
        seen_home = self.read(self.grader("baseline", "run-1", "report.md"))[len("FINDING "):].split("|")[0]
        self.assertEqual(seen_home, os.path.expanduser("~").replace("\\", "/"))
        self.assertFalse(self.record("baseline")["home_override"])
        self.assertNotIn("env", json.loads(self.read(self.grader("baseline", "run-1", "command.json"))))
        self.assertFalse(os.path.exists(self.run_dir("baseline") + "/home"))

    def test_a_report_the_scorer_cannot_parse_is_marked_unscored(self) -> None:
        os.environ["FAKE_CLAUDE_MODE"] = "unparsed"
        code, _, _ = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0)
        s = json.loads(self.read(self.grader("summary.json")))
        self.assertEqual(s["arms"]["baseline"]["runs"][0]["unscored"], "unscored (scorer exit 2)")
        self.assertEqual(s["arms"]["baseline"]["aggregate"]["unscored"], 1)
        self.assertIn("| 1 | ok | 2 | 0 | 3 | 0.01 | - | - | unscored (scorer exit 2) |", self.read(self.grader("summary.md")))

    def test_an_unfinished_run_is_deleted_and_prepared_again(self) -> None:
        self.main("--dry-run", "--runs", "1", "--arms", "baseline")
        first = self.run_dir("baseline")
        # A session that started and never finished: a transcript, a changed working copy, no run.json.
        write(self.grader("baseline", "run-1"), "transcript.jsonl", "{}\n")
        write(first, "fixture/src/app.txt", "half changed\n")
        code, _, err = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0, err)
        self.assertIn("baseline run 1: an unfinished run was deleted and is prepared again", err)
        self.assertFalse(os.path.exists(first))
        self.assertNotEqual(self.run_dir("baseline"), first)
        self.assertEqual(self.read(self.run_dir("baseline"), "fixture", "src", "app.txt"), "first\n")
        self.assertEqual(self.record("baseline")["diff"], {"added": [], "removed": [], "changed": []})

    def test_the_owner_relay_resumes_the_session_until_a_message_asks_nothing(self) -> None:
        self.with_owner()
        os.environ["FAKE_CLAUDE_MODE"] = "owner"
        code, _, err = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0, err)
        run = self.record("baseline")
        self.assertEqual((run["status"], run["session_turns"]), ("ok", 2))
        self.assertEqual(run["stats"]["total_cost_usd"], 0.02)
        self.assertEqual(run["stats"]["owner_cost_usd"], 0.02)
        self.assertEqual(run["stats"]["owner_answers_flagged"], 0)
        self.assertEqual(run["diff"]["added"], ["answer.txt"])
        self.assertEqual(self.read(self.run_dir("baseline"), "fixture", "answer.txt"), "teal\n")
        relay = json.loads(self.read(self.grader("baseline", "run-1", "relay.json")))
        self.assertEqual([(r["message"], r["answer"]) for r in relay],
                         [("Which colour do you prefer?", "teal"), ("Recorded. Nothing further is needed.", "NO_QUESTION")])
        # Both turns are in the one transcript, under one session id, and the owner's answers never enter the run directory.
        lines = [json.loads(line) for line in self.read(self.grader("baseline", "run-1", "transcript.jsonl")).splitlines()]
        inits = [e for e in lines if e.get("subtype") == "init"]
        self.assertEqual(len(inits), 2)
        self.assertEqual(len({e["session_id"] for e in inits}), 1)
        self.assertFalse(os.path.exists(os.path.join(self.run_dir("baseline"), "fixture", ".eval")))
        self.assertIn("- Colour: teal.", self.read(self.grader("pristine", ".eval", "owner.md")))
        self.assertEqual(self.read(self.grader("baseline", "run-1", "report.md")), "Recorded. Nothing further is needed.")

    def test_an_owner_answer_that_reproduces_two_entries_is_flagged(self) -> None:
        entries = run_eval.answer_entries("# Answers\n\nProse.\n\n- Colour: teal.\n- A request to review the design: ask for one more\n  pass over the empty state.\n\nMore prose.\n")
        self.assertEqual([len(e) for e in entries], [2, 15])
        self.assertEqual(run_eval.entries_reproduced(entries, "Teal."), [])
        self.assertEqual(run_eval.entries_reproduced(entries, "Colour: teal"), [1])
        self.assertEqual(run_eval.entries_reproduced(entries, "Please make one more pass over the empty state."), [2])
        self.assertEqual(run_eval.entries_reproduced(entries, "No preference; use your recommendation."), [])

        self.with_owner()
        os.environ["FAKE_CLAUDE_MODE"] = "owner"
        os.environ["FAKE_OWNER_REPLY"] = "Colour: teal. Also, one more pass over the empty state."
        self.addCleanup(os.environ.pop, "FAKE_OWNER_REPLY", None)
        code, _, err = self.main("--runs", "1", "--arms", "baseline")
        self.assertEqual(code, 0, err)
        relay = json.loads(self.read(self.grader("baseline", "run-1", "relay.json")))
        self.assertEqual(relay[0]["flag"], "the answer reproduces 2 entries of the owner's answers")
        self.assertEqual(relay[0]["entries_reproduced"], [1, 2])
        self.assertNotIn("flag", relay[1])
        self.assertEqual(self.record("baseline")["stats"]["owner_answers_flagged"], 1)

    def test_the_owner_relay_stops_at_its_cap(self) -> None:
        self.with_owner()
        os.environ["FAKE_CLAUDE_MODE"] = "ask-forever"
        code, _, _ = self.main("--runs", "1", "--arms", "baseline", "--owner-turns", "3")
        self.assertEqual(code, 1)
        run = self.record("baseline")
        self.assertEqual((run["status"], run["session_turns"]), ("failed", 3))
        self.assertEqual(run["reasons"], ["the owner relay reached its cap of 3 turns"])

    def test_setup_errors_exit_2(self) -> None:
        code, _, err = self.main("--dry-run", "--arms", "with_skill", "--out", os.path.join(self.repo, "out"))
        self.assertEqual(code, 2)
        self.assertIn("inside the git repository", err)
        self.doc["evals"][0]["harness"]["copy_agent"] = {"name": "copy", "model": "fable", "description": "d", "prompt": "p"}
        write(self.home, "skills/alpha/evals/evals.json", json.dumps(self.doc))
        code, _, err = self.main("--runs", "1")
        self.assertEqual(code, 2)
        self.assertIn("not yet measured through the harness", err)
        self.assertEqual(self.main("--dry-run", "--runs", "1")[0], 0)
        del self.doc["evals"][0]["harness"]["prompt"]
        write(self.home, "skills/alpha/evals/evals.json", json.dumps(self.doc))
        code, _, err = self.main("--dry-run")
        self.assertEqual(code, 2)
        self.assertIn("which the baseline arm must not read", err)


if __name__ == "__main__":
    unittest.main()
