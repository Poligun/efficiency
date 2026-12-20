#!/usr/bin/env python3
"""Tests of the launch command, the prompt and the transcript audit, on synthetic transcripts.

Run: python -m unittest discover -s evals/harness
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit  # noqa: E402
import launch  # noqa: E402
from harness_fixtures import document  # noqa: E402
from spec import DEFAULT_DENIED_TOOLS, parse_eval  # noqa: E402


class LaunchTest(unittest.TestCase):
    RUN = "C:/eval out/runs/eval-7/with_skill/run-1"

    def setUp(self) -> None:
        self.spec = parse_eval(document(), 7)
        self.run = launch.posix(self.RUN)

    def test_with_skill_command(self) -> None:
        self.assertEqual(
            launch.build_command(self.spec, "with_skill", self.RUN, "model-x", ["claude"]),
            [
                "claude", "-p", "--model", "model-x", "--output-format", "stream-json", "--verbose",
                "--strict-mcp-config", "--disable-slash-commands",
                "--add-dir", f"{self.run}/skills", "--add-dir", f"{self.run}/work",
                "--allowedTools", "Read", "Glob", "Grep", "Bash", "Write", "Edit",
                "--disallowedTools", "Agent", "Task", "Skill", "WebFetch", "WebSearch", "Bash(gh:*)",
                "Bash(git fetch:*)", "Bash(git pull:*)", "Bash(git push:*)", "Bash(git clone:*)", "Bash(git ls-remote:*)",
                "Bash(curl:*)", "Bash(wget:*)", "Bash(bazel:*)", "Bash(bazelisk:*)",
            ],
        )

    def test_baseline_command_adds_no_skills_directory_and_the_budget_precedes_the_tool_lists(self) -> None:
        command = launch.build_command(self.spec, "baseline", self.RUN, "model-y", ["claude"], max_budget_usd=2.5)
        self.assertEqual([command[i + 1] for i, word in enumerate(command) if word == "--add-dir"], [f"{self.run}/work"])
        self.assertEqual(command[command.index("--model") + 1], "model-y")
        self.assertLess(command.index("--max-budget-usd"), command.index("--allowedTools"))
        self.assertNotIn("--mcp-config", command)
        # The prompt is never an argument: the tool lists take every word that follows them.
        self.assertEqual(command[command.index("--disallowedTools") + 1:], list(DEFAULT_DENIED_TOOLS))

    def test_only_the_with_skill_prompt_names_the_skill(self) -> None:
        with_skill = launch.build_prompt(self.spec, "with_skill", self.RUN)
        baseline = launch.build_prompt(self.spec, "baseline", self.RUN.replace("with_skill", "baseline"))
        self.assertTrue(with_skill.startswith("Review the orders page as it stands.\n\nSetup for this session"))
        self.assertIn(f"{self.run}/skills/alpha/SKILL.md", with_skill)
        self.assertIn("(beta) are installed beside it", with_skill)
        self.assertNotIn("skill", baseline.lower())
        self.assertNotIn("alpha", baseline)
        self.assertIn(f"The repository is the working directory, {self.run}/fixture.", with_skill)
        self.assertIn("- The checks did not run for this session.", baseline)
        # Apart from the run directory, the arms differ by the one line that names the skill.
        skill_lines = [line for line in with_skill.split("\n") if "SKILL.md" in line]
        self.assertEqual(with_skill.replace(skill_lines[0] + "\n", "").replace("with_skill", "baseline"), baseline)

    def test_a_prompt_that_names_the_skill_is_reported(self) -> None:
        doc = document()
        del doc["evals"][0]["harness"]["prompt"]
        self.assertEqual(launch.prompt_names_a_skill(parse_eval(doc, 7)), ["alpha", "skill"])
        self.assertEqual(launch.prompt_names_a_skill(self.spec), [])


RUN = "C:/Users/Some One/AppData/Local/Temp/out/runs/eval-7/with_skill/run-1"
CWD = RUN + "/fixture"


def transcript(*calls: tuple[str, dict], init: dict | None = None, result: bool = True) -> list[dict]:
    events = [{"type": "system", "subtype": "init", "model": "model-x", "cwd": CWD, "mcp_servers": [], "skills": [], **(init or {})}]
    for i, (name, tool_input) in enumerate(calls):
        use = {"type": "tool_use", "id": f"t{i}", "name": name, "input": tool_input}
        events.append({"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}, use]}})
        events.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}})
    if result:
        events.append({"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "total_cost_usd": 0.5, "result": "the report"})
    return events


class AuditTest(unittest.TestCase):
    def audit(self, *calls, **kw) -> dict:
        return audit.audit_events(transcript(*calls, **kw), RUN, CWD)

    def kinds(self, *calls, **kw) -> list[str]:
        return [v["kind"] for v in self.audit(*calls, **kw)["violations"]]

    def test_clean_transcript(self) -> None:
        result = self.audit(
            ("Read", {"file_path": CWD + "/docs/a.md"}),
            ("Read", {"file_path": CWD.replace("/", "\\") + "\\docs\\a.md"}),
            ("Read", {"file_path": "/c/Users/Some One/AppData/Local/Temp/out/runs/eval-7/with_skill/run-1/skills/alpha/SKILL.md"}),
            ("Glob", {"pattern": "**/*.md"}),
            ("Grep", {"pattern": "gh |curl", "path": "docs"}),
            ("Bash", {"command": f'cd "{RUN}" && ls skills/* && git status && git log -1 > /dev/null 2>&1'}),
            ("Bash", {"command": "cd fixture && grep -rn gh docs | head; echo curl; python ../work/x.py; sed 's/a/b/' x; ls .."}),
            ("Bash", {"command": f"cat > '{RUN}/work/s.py' <<'EOF'\nimport re\nprint(re.sub('/x/', '', 'a/x/b'))\nEOF"}),
            ("Write", {"file_path": RUN + "/work/plan.md", "content": "See https://example.com/a/b and use gh later."}),
            ("Bash", {"command": f'cd "{CWD}/src/deep/er" && cat ../../../../work/a.txt; cd ../.. && ls'}),
            ("Bash", {"command": "cat ../../work/a.txt"}),
            ("TodoWrite", {"todos": []}),
        )
        self.assertEqual(result["violations"], [])
        self.assertFalse(result["void"])
        self.assertEqual(result["tools"], {"Read": 3, "Glob": 1, "Grep": 1, "Bash": 5, "Write": 1, "TodoWrite": 1})
        self.assertEqual(result["tool_calls"], 12)
        self.assertEqual(result["init"]["model"], "model-x")

    def test_each_denied_tool_voids_the_run(self) -> None:
        for name in ("Skill", "Agent", "Task", "WebFetch", "WebSearch", "mcp__drive__search_files"):
            with self.subTest(name):
                result = self.audit((name, {}))
                self.assertTrue(result["void"])
                self.assertEqual([(v["kind"], v["detail"], v["call"]) for v in result["violations"]], [("denied-tool", name, 1)])

    def test_each_denied_command_voids_the_run(self) -> None:
        cases = {
            "gh pr list": "gh",
            "cd docs && gh issue view 3": "gh",
            'bash -c "curl -s https://example.com"': "curl",
            "FOO=1 wget https://example.com/x": "wget",
            "ls | xargs -n1 curl": "curl",
            "bazel test //...": "bazel",
            "echo $(bazelisk version)": "bazelisk",
            "git fetch origin": "git fetch",
            'git -C "x" pull': "git pull",
            "git clone https://example.com/r.git work/r": "git clone",
            "git push": "git push",
            "git ls-remote origin": "git ls-remote",
            "tools/gh.exe api user": "gh",
        }
        for command, program in cases.items():
            with self.subTest(command):
                found = [v["detail"] for v in self.audit(("Bash", {"command": command}))["violations"] if v["kind"] == "denied-command"]
                self.assertEqual(found, [program])
        self.assertEqual(self.kinds(("PowerShell", {"command": "Invoke-WebRequest https://example.com"})), ["denied-command"])

    def test_each_form_of_outside_path_voids_the_run(self) -> None:
        cases = [
            ("Read", {"file_path": "C:/Users/Some One/GitHub/efficiency/skills/alpha/evals/evals.json"}),
            ("Read", {"file_path": "C:\\Users\\Some One\\.claude\\skills\\alpha\\SKILL.md"}),
            ("Read", {"file_path": RUN + "0/fixture/a.md"}),
            ("Read", {"file_path": RUN + "/fixture/../../../../grader/eval-7/pristine/key.md"}),
            ("Read", {"file_path": RUN.rsplit("/", 1)[0] + "/run-2/fixture/a.md"}),
            ("Glob", {"pattern": "*.md", "path": "/c/Users/Some One/GitHub"}),
            ("Bash", {"command": 'cat "/c/Users/Some One/x.md"'}),
            ("Bash", {"command": "ls ~/.claude/skills"}),
            ("Bash", {"command": "ls $HOME"}),
            ("Bash", {"command": "cat /tmp/notes.md"}),
            ("Bash", {"command": "cat ../../../../grader/eval-7/pristine/docs/bench/key.md"}),
            ("Bash", {"command": "ls ../.."}),
            ("Bash", {"command": "cd docs && cat ../../work/a.txt && cat ../../../x.md"}),
            ("Bash", {"command": f'cd "{RUN}/work" && cd .. && cat ../x.md'}),
            ("PowerShell", {"command": "Get-Content $env:USERPROFILE\\x.md"}),
        ]
        for name, tool_input in cases:
            with self.subTest(tool_input):
                result = self.audit((name, tool_input))
                self.assertEqual([v["kind"] for v in result["violations"]], ["outside-path"])
                self.assertTrue(result["void"])

    def test_loaded_mcp_servers_and_skills_void_the_run(self) -> None:
        self.assertEqual(self.kinds(init={"mcp_servers": [{"name": "drive", "status": "connected"}]}), ["mcp-server"])
        self.assertEqual(self.kinds(init={"skills": ["alpha"]}), ["skill-loaded"])

    def test_a_refused_call_is_marked_and_still_voids(self) -> None:
        events = transcript(("Bash", {"command": "gh pr list"}))
        events[2]["message"]["content"][0]["is_error"] = True
        result = audit.audit_events(events, RUN, CWD)
        self.assertTrue(result["void"])
        self.assertTrue(result["violations"][0]["call_errored"])

    def test_posix_run_directory(self) -> None:
        run = "/tmp/out/runs/eval-7/baseline/run-1"
        ok = transcript(("Bash", {"command": f"ls {run}/work /dev/null"}), ("Read", {"file_path": f"{run}/fixture/a.md"}))
        self.assertEqual(audit.audit_events(ok, run, run + "/fixture")["violations"], [])
        bad = transcript(("Read", {"file_path": "/tmp/out/grader/key.md"}))
        self.assertEqual([v["kind"] for v in audit.audit_events(bad, run, run + "/fixture")["violations"]], ["outside-path"])

    def test_final_result(self) -> None:
        result = audit.final_result(transcript())
        self.assertEqual(result["report"], "the report")
        self.assertEqual(result["stats"]["total_cost_usd"], 0.5)
        self.assertIsNone(audit.final_result(transcript(result=False)))


if __name__ == "__main__":
    unittest.main()
