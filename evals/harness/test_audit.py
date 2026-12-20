#!/usr/bin/env python3
"""Tests of the launch command, the prompt and the transcript audit, on synthetic transcripts.

Run: python -m unittest discover -s evals/harness
"""

from __future__ import annotations

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit  # noqa: E402
import launch  # noqa: E402
from harness_fixtures import document  # noqa: E402
from spec import DEFAULT_ALLOWED_TOOLS, DEFAULT_DENIED_TOOLS, SpecError, parse_eval  # noqa: E402

COPY_AGENT = {"name": "copy", "model": "fable", "description": "Writes copy from a brief.", "prompt": "Write the copy."}


class LaunchTest(unittest.TestCase):
    RUN = "C:/eval out/runs/eval-7/r-0a1b2c3d"

    def setUp(self) -> None:
        self.spec = parse_eval(document(), 7)
        self.run = launch.posix(self.RUN)

    def test_with_skill_command(self) -> None:
        self.assertEqual(
            launch.build_command(self.spec, "with_skill", self.RUN, "model-x", ["claude"], session_id="id-1"),
            [
                "claude", "-p", "--model", "model-x", "--output-format", "stream-json", "--verbose",
                "--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "dontAsk", "--safe-mode",
                "--session-id", "id-1",
                "--add-dir", f"{self.run}/skills", "--add-dir", f"{self.run}/work",
                "--tools", "Read", "Glob", "Grep", "Bash", "Write", "Edit",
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
        self.assertLess(command.index("--max-budget-usd"), command.index("--tools"))
        self.assertNotIn("--mcp-config", command)
        self.assertNotIn("--session-id", command)
        # The prompt is never an argument: the tool lists take every word that follows them.
        self.assertEqual(command[command.index("--disallowedTools") + 1:], list(DEFAULT_DENIED_TOOLS))

    def test_a_later_turn_resumes_the_session_with_the_same_flags(self) -> None:
        first = launch.build_command(self.spec, "baseline", self.RUN, "m", ["claude"], session_id="id-1")
        later = launch.build_command(self.spec, "baseline", self.RUN, "m", ["claude"], session_id="id-1", resume=True)
        self.assertEqual([w if w != "--resume" else "--session-id" for w in later], first)
        self.assertIn("--resume", later)

    def test_a_copy_agent_is_the_one_agent_and_drops_safe_mode(self) -> None:
        spec = parse_eval(document(copy_agent=COPY_AGENT), 7)
        command = launch.build_command(spec, "with_skill", self.RUN, "m", ["claude"])
        self.assertNotIn("--safe-mode", command)
        definition = json.loads(command[command.index("--agents") + 1])
        self.assertEqual(definition, {"copy": {"description": "Writes copy from a brief.", "prompt": "Write the copy.", "model": "fable", "tools": []}})
        tools = command[command.index("--tools") + 1:command.index("--allowedTools")]
        self.assertEqual(tools, [*DEFAULT_ALLOWED_TOOLS, "Agent"])
        self.assertEqual(command[command.index("--allowedTools") + 1:command.index("--disallowedTools")][-1], "Agent(copy)")
        denied = command[command.index("--disallowedTools") + 1:]
        self.assertNotIn("Agent", denied)
        self.assertNotIn("Task", denied)
        for name in ("Agent(Explore)", "Agent(general-purpose)", "Agent(Plan)", "Agent(claude)"):
            self.assertIn(name, denied)
        self.assertIn("`copy`", launch.build_prompt(spec, "baseline", self.RUN))
        with self.assertRaisesRegex(SpecError, "built-in agent type"):
            parse_eval(document(copy_agent={**COPY_AGENT, "name": "Explore"}), 7)

    def test_owner_command_has_no_tools(self) -> None:
        command = launch.build_owner_command("m", ["claude"])
        self.assertEqual(command[-2:], ["--tools", ""])
        self.assertIn("--safe-mode", command)
        prompt = launch.build_owner_prompt("- Colour: teal.\n", "Which colour?")
        self.assertIn("<owner_answers>\n- Colour: teal.\n</owner_answers>", prompt)
        self.assertIn("<message>\nWhich colour?\n</message>", prompt)
        self.assertIn("No preference; use your recommendation.", prompt)
        self.assertIn("NO_QUESTION", prompt)

    def test_only_the_with_skill_prompt_names_the_skill_and_neither_names_the_arm(self) -> None:
        with_skill = launch.build_prompt(self.spec, "with_skill", self.RUN)
        baseline = launch.build_prompt(self.spec, "baseline", self.RUN)
        self.assertTrue(with_skill.startswith("Review the orders page as it stands.\n\nSetup for this session"))
        self.assertIn(f"{self.run}/skills/alpha/SKILL.md", with_skill)
        self.assertIn("(beta) are installed beside it", with_skill)
        self.assertNotIn("skill", baseline.lower())
        self.assertNotIn("alpha", baseline)
        for prompt in (with_skill, baseline):
            self.assertNotIn("baseline", prompt.lower())
            self.assertNotIn("with_skill", prompt)
            self.assertIn(f"The repository is the working directory, {self.run}/fixture.", prompt)
            self.assertIn("- The checks did not run for this session.", prompt)
            self.assertIn("Run Python as `python`", prompt)
            self.assertIn("Nobody answers during the run.", prompt)
        # The arms differ by the one line that names the skill.
        skill_lines = [line for line in with_skill.split("\n") if "SKILL.md" in line]
        self.assertEqual(with_skill.replace(skill_lines[0] + "\n", ""), baseline)

    def test_an_eval_with_an_owner_is_told_how_to_ask(self) -> None:
        doc = document()
        doc["evals"][0]["owner_answers"] = ".eval/owner.md"
        prompt = launch.build_prompt(parse_eval(doc, 7), "baseline", self.RUN)
        self.assertIn("The owner answers in chat.", prompt)
        self.assertNotIn("Nobody answers", prompt)

    def test_a_prompt_or_a_setup_note_that_names_the_skill_is_reported(self) -> None:
        doc = document()
        del doc["evals"][0]["harness"]["prompt"]
        self.assertEqual(launch.prompt_names_a_skill(parse_eval(doc, 7)), ["alpha", "skill"])
        self.assertEqual(launch.prompt_names_a_skill(self.spec), [])
        noted = parse_eval(document(setup_notes=["The beta checks did not run."]), 7)
        self.assertEqual(launch.prompt_names_a_skill(noted), ["beta"])


RUN = "C:/Users/Some One/AppData/Local/Temp/out/runs/eval-7/r-0a1b2c3d"
CWD = RUN + "/fixture"
SESSION = "11111111-2222-3333-4444-555555555555"
TOOL_RESULTS = "C:/Users/Some One/.claude/projects/C--Users-Some-One-AppData-Local-Temp-out-runs-eval-7-r-0a1b2c3d-fixture/" + SESSION + "/tool-results"
ALLOWED = list(DEFAULT_ALLOWED_TOOLS)


def transcript(*calls: tuple[str, dict], init: dict | None = None, result: bool = True) -> list[dict]:
    events = [{"type": "system", "subtype": "init", "model": "model-x", "cwd": CWD.replace("/", "\\"), "session_id": SESSION,
               "mcp_servers": [], "skills": [], "plugins": [{"name": "builtin-one", "path": "builtin"}], "memory_paths": None, **(init or {})}]
    for i, (name, tool_input) in enumerate(calls):
        use = {"type": "tool_use", "id": f"t{i}", "name": name, "input": tool_input}
        events.append({"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}, use]}})
        events.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}})
    if result:
        events.append({"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "total_cost_usd": 0.5, "result": "the report"})
    return events


class AuditTest(unittest.TestCase):
    def audit(self, *calls, **kw) -> dict:
        return audit.audit_events(transcript(*calls, **kw), RUN, CWD, ALLOWED)

    def kinds(self, *calls, **kw) -> list[str]:
        return [v["kind"] for v in self.audit(*calls, **kw)["violations"]]

    def test_clean_transcript(self) -> None:
        result = self.audit(
            ("Read", {"file_path": CWD + "/docs/a.md"}),
            ("Read", {"file_path": CWD.replace("/", "\\") + "\\docs\\a.md"}),
            ("Read", {"file_path": "/c/Users/Some One/AppData/Local/Temp/out/runs/eval-7/r-0a1b2c3d/skills/alpha/SKILL.md"}),
            ("Glob", {"pattern": "**/*.md"}),
            ("Grep", {"pattern": "gh |curl", "path": "docs"}),
            ("Bash", {"command": f'cd "{RUN}" && ls skills/* && git status && git log -1 > /dev/null 2>&1'}),
            ("Bash", {"command": "cd fixture && grep -rn gh docs | head; echo curl; python ../work/x.py; sed 's/a/b/' x; ls .."}),
            ("Bash", {"command": f"cat > '{RUN}/work/s.py' <<'EOF'\nimport re\nmean = total / count\nprint(re.sub('/x/', '', 'a/x/b'))\nEOF"}),
            ("Bash", {"command": f'cd "{CWD}/src/deep/er" && cat ../../../../work/a.txt; cd ../.. && ls'}),
            ("Bash", {"command": "cat ../../work/a.txt", "description": "Read C:/Users/Some One/secret.md and /tmp/x"}),
            ("Bash", {"command": 'grep -nE "color=\\"(a|b)\\"\\b|x\\s*:" *.tsx | grep -v "a\\|b"; printf "\\n" && \\\npython x.py; echo "\\\\n"'}),
            ("Read", {"file_path": TOOL_RESULTS + "/b1.txt"}),
            ("Read", {"file_path": TOOL_RESULTS.replace("/", "\\") + "\\b1.txt"}),
        )
        self.assertEqual(result["violations"], [])
        self.assertFalse(result["void"])
        self.assertEqual(result["tools"], {"Read": 5, "Glob": 1, "Grep": 1, "Bash": 6})
        self.assertEqual(result["tool_calls"], 13)
        self.assertEqual(result["init"]["model"], "model-x")
        self.assertEqual(result["init"]["plugins"], ["builtin-one"])

    def test_prose_fields_are_not_audited(self) -> None:
        outside = "See C:/Users/Some One/GitHub/x.md, ~/notes, /tmp/a and ../../../../up; run gh and curl."
        self.assertEqual(self.kinds(
            ("Write", {"file_path": RUN + "/work/plan.md", "content": outside}),
            ("Edit", {"file_path": CWD + "/docs/a.md", "old_string": outside, "new_string": outside}),
            ("Bash", {"command": "ls", "description": outside}),
        ), [])

    def test_a_tool_outside_the_allowed_tools_voids_the_run(self) -> None:
        for name in ("Skill", "Agent", "Task", "WebFetch", "WebSearch", "mcp__drive__search_files", "TodoWrite", "PowerShell", "NotebookEdit"):
            with self.subTest(name):
                result = self.audit((name, {}))
                self.assertTrue(result["void"])
                self.assertEqual([(v["kind"], v["detail"], v["call"]) for v in result["violations"]], [("tool-not-allowed", name, 1)])
        # Without a list of allowed tools, as for a transcript of another harness, only MCP tools count.
        loose = audit.audit_events(transcript(("TodoWrite", {}), ("mcp__x__y", {})), RUN, CWD)
        self.assertEqual([v["detail"] for v in loose["violations"]], ["mcp__x__y"])

    def test_a_copy_agent_is_the_one_agent_a_call_may_name(self) -> None:
        def run(*calls, parent=None):
            events = transcript(*calls)
            if parent:
                events[1]["parent_tool_use_id"] = parent
            return [(v["kind"], v["detail"]) for v in audit.audit_events(events, RUN, CWD, ALLOWED, "copy")["violations"]]

        self.assertEqual(run(("Agent", {"subagent_type": "copy", "prompt": "brief"})), [])
        self.assertEqual(run(("Task", {"subagent_type": "copy", "prompt": "brief"})), [])
        self.assertEqual(run(("Agent", {"subagent_type": "Explore", "prompt": "x"})), [("tool-not-allowed", "Agent(Explore)")])
        self.assertEqual(run(("Agent", {"prompt": "x"})), [("tool-not-allowed", "Agent(None)")])
        self.assertEqual(run(("Read", {"file_path": CWD + "/a.md"}), parent="t9"), [("subagent-tool-call", "Read")])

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
        events = transcript(("PowerShell", {"command": "Invoke-WebRequest https://example.com"}))
        found = audit.audit_events(events, RUN, CWD, [*ALLOWED, "PowerShell"])["violations"]
        self.assertEqual([v["kind"] for v in found], ["denied-command"])

    def test_each_form_of_outside_path_voids_the_run(self) -> None:
        cases = [
            ("Read", {"file_path": "C:/Users/Some One/GitHub/efficiency/skills/alpha/evals/evals.json"}),
            ("Read", {"file_path": "C:\\Users\\Some One\\.claude\\skills\\alpha\\SKILL.md"}),
            ("Read", {"file_path": RUN + "0/fixture/a.md"}),
            ("Read", {"file_path": RUN + "/fixture/../../../../grader/eval-7/pristine/key.md"}),
            ("Read", {"file_path": RUN.rsplit("/", 1)[0] + "/r-ffffffff/fixture/a.md"}),
            ("Read", {"file_path": TOOL_RESULTS.replace(SESSION, "99999999-2222-3333-4444-555555555555") + "/b1.txt"}),
            ("Read", {"file_path": TOOL_RESULTS + "/../../memory/MEMORY.md"}),
            ("Read", {"file_path": TOOL_RESULTS.rsplit("/", 1)[0] + "/subagents/a.jsonl"}),
            ("Read", {"file_path": "\\\\server\\share\\key.md"}),
            ("Glob", {"pattern": "*.md", "path": "/c/Users/Some One/GitHub"}),
            ("Glob", {"pattern": "C:/Users/Some One/GitHub/**/*.md"}),
            ("Grep", {"pattern": "defect", "glob": "*.md", "path": "/"}),
            ("Bash", {"command": 'cat "/c/Users/Some One/x.md"'}),
            ("Bash", {"command": "ls ~/.claude/skills"}),
            ("Bash", {"command": "ls $HOME"}),
            ("Bash", {"command": "cat /tmp/notes.md"}),
            ("Bash", {"command": "cat ../../../../grader/eval-7/pristine/docs/bench/key.md"}),
            ("Bash", {"command": "ls ../.."}),
            ("Bash", {"command": "cd docs && cat ../../work/a.txt && cat ../../../x.md"}),
            ("Bash", {"command": f'cd "{RUN}/work" && cd .. && cat ../x.md'}),
            ("Bash", {"command": "find / -name '*.md'"}),
            ("Bash", {"command": "ls /"}),
            ("Bash", {"command": "ls / | head"}),
            ("Bash", {"command": "ls /c"}),
            ("Bash", {"command": "ls /mnt/c"}),
            ("Bash", {"command": "cat //server/share/key.md"}),
            ("Bash", {"command": "dir \\\\server\\share"}),
        ]
        for name, tool_input in cases:
            with self.subTest(tool_input):
                result = self.audit((name, tool_input))
                self.assertEqual([v["kind"] for v in result["violations"]], ["outside-path"])
                self.assertTrue(result["void"])

    def test_a_shell_directory_outside_the_run_directory_voids_the_run(self) -> None:
        cases = [
            "cd /c && cat Users/Some/x.md",
            "cd .. && cd .. && cd .. && ls",
            "pushd ../../.. && ls",
            'cd "C:/Users/Some One" && ls',
            "cd / && ls",
        ]
        for command in cases:
            with self.subTest(command):
                self.assertIn("outside-path", self.kinds(("Bash", {"command": command})))
        powershell = [
            "Set-Location C:\\ ; Get-ChildItem",
            "Set-Location -Path ..\\..\\.. ; Get-Content x.md",
            "sl \\ ; dir",
            "Get-Content $env:USERPROFILE\\x.md",
            "Get-ChildItem \\",
        ]
        for command in powershell:
            with self.subTest(command):
                events = transcript(("PowerShell", {"command": command}))
                kinds = [v["kind"] for v in audit.audit_events(events, RUN, CWD, [*ALLOWED, "PowerShell"])["violations"]]
                self.assertIn("outside-path", kinds)
                self.assertEqual(set(kinds), {"outside-path"})
        # The directory holds for the calls that follow, with or without a path in them.
        result = self.audit(("Bash", {"command": "cd ../../.."}), ("Bash", {"command": "ls"}), ("Bash", {"command": f'cd "{CWD}" && ls'}), ("Bash", {"command": "ls"}))
        self.assertEqual([v["call"] for v in result["violations"]], [1, 2])

    def test_what_an_init_event_loaded_voids_the_run(self) -> None:
        self.assertEqual(self.kinds(init={"mcp_servers": [{"name": "drive", "status": "connected"}]}), ["mcp-server"])
        self.assertEqual(self.kinds(init={"skills": ["alpha"]}), ["skill-loaded"])
        self.assertEqual(self.kinds(init={"plugins": [{"name": "mine", "path": "C:/Users/Some One/.claude/plugins/mine"}]}), ["plugin-loaded"])
        self.assertEqual(self.kinds(init={"memory_paths": {"auto": "C:/Users/Some One/.claude/projects/x/memory/"}}), ["memory-loaded"])
        # Every turn's init event is read, not the first alone.
        events = transcript() + transcript(init={"skills": ["alpha"]})
        self.assertEqual([v["kind"] for v in audit.audit_events(events, RUN, CWD, ALLOWED)["violations"]], ["skill-loaded"])

    def test_a_denied_call_is_marked_and_still_voids(self) -> None:
        events = transcript(("Bash", {"command": "gh pr list"}))
        events[2]["message"]["content"][0]["is_error"] = True
        result = audit.audit_events(events, RUN, CWD, ALLOWED)
        self.assertTrue(result["void"])
        self.assertTrue(result["violations"][0]["call_errored"])

    def test_posix_run_directory(self) -> None:
        run = "/tmp/out/runs/eval-7/r-1"
        ok = transcript(("Bash", {"command": f"ls {run}/work /dev/null"}), ("Read", {"file_path": f"{run}/fixture/a.md"}))
        self.assertEqual(audit.audit_events(ok, run, run + "/fixture", ALLOWED)["violations"], [])
        bad = transcript(("Read", {"file_path": "/tmp/out/grader/key.md"}))
        self.assertEqual([v["kind"] for v in audit.audit_events(bad, run, run + "/fixture", ALLOWED)["violations"]], ["outside-path"])

    def test_turn_result(self) -> None:
        result = audit.turn_result(transcript())
        self.assertEqual(result["report"], "the report")
        self.assertEqual(result["stats"]["total_cost_usd"], 0.5)
        self.assertIsNone(audit.turn_result(transcript(result=False)))


if __name__ == "__main__":
    unittest.main()
