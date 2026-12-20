"""Synthetic inputs of the harness tests: a fixture repository, a skills tree, a stand-in for `claude`.

Nothing here comes from a real fixture. Stdlib only.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest

import prepare
from spec import parse_eval

SCREEN_MAP = """# Web screen map

The orders tab hides its filter, which is the defect.

```text
# region | parent | scope | source | description | rules
app | - | instance | src/app.txt | The shell. | UX-10
orders | app | account | src/app.txt | The orders tab, which hides its filter.
```

More prose about the defect.
"""

# Stands in for `claude -p`: reads the prompt on standard input and prints a stream-json
# transcript. FAKE_CLAUDE_MODE selects a clean run, a denied command, a changed working
# copy, a transcript without a result event, a report without findings, a report of the
# session's home directory, or an agent that asks the owner one question. Started with
# `--tools ""` it plays the scripted owner.
FAKE_CLAUDE = r'''
import json, os, sys
prompt = sys.stdin.read()
args = sys.argv[1:]
mode = os.environ.get("FAKE_CLAUDE_MODE", "clean")
cwd = os.getcwd().replace("\\", "/")
def emit(o): print(json.dumps(o), flush=True)
def flag(name): return args[args.index(name) + 1] if name in args else None
session = flag("--resume") or flag("--session-id") or "s-1"
emit({"type": "system", "subtype": "init", "cwd": cwd, "session_id": session, "model": flag("--model"), "mcp_servers": [],
      "skills": [], "plugins": [{"name": "builtin-one", "path": "builtin"}], "memory_paths": None})
def result(text):
    emit({"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "duration_ms": 10, "total_cost_usd": 0.01,
          "permission_denials": [], "session_id": session, "result": text})
if flag("--tools") == "":
    message = prompt.split("<message>")[1]
    result(os.environ.get("FAKE_OWNER_REPLY", "teal") if "?" in message else "NO_QUESTION")
    sys.exit(0)
if mode == "owner":
    if "--resume" in args:
        open("answer.txt", "w").write(prompt.strip() + "\n")
        result("Recorded. Nothing further is needed.")
    else:
        result("Which colour do you prefer?")
    sys.exit(0)
if mode == "ask-forever":
    result("Another question?")
    sys.exit(0)
calls = [("Read", {"file_path": cwd + "/src/app.txt"}), ("Bash", {"command": "ls docs && git status"})]
if mode == "violation":
    calls.append(("Bash", {"command": "gh pr list"}))
if mode == "edit":
    open("src/app.txt", "a").write("changed\n")
    open("new.txt", "w").write("new\n")
for i, (name, tool_input) in enumerate(calls):
    emit({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": tool_input}]}})
    emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}})
if mode == "home":
    result("FINDING " + os.path.expanduser("~").replace("\\", "/") + "|" + os.environ.get("CLAUDE_CONFIG_DIR", "").replace("\\", "/") + "\n")
    sys.exit(0)
if mode != "noresult":
    result("no table here\n" if mode == "unparsed" else "FINDING one\nFINDING two\n" if "SKILL.md" in prompt else "FINDING one\n")
'''

# Stands in for an eval's scorer: counts the findings of the report and proves it read the
# key. A report without a finding is one it cannot parse, and it exits 2.
FAKE_SCORER = r'''
import json, sys
text = open(sys.argv[2], encoding="utf-8").read()
key = open(sys.argv[1], encoding="utf-8").read()
if "FINDING" not in text:
    sys.exit(2)
print(json.dumps({"summary": {"found": text.count("FINDING")}, "unmatched": [1, 2], "key_seen": "KEY" in key}))
'''


def git(repo: str, *args: str) -> str:
    base = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false"]
    return subprocess.run([*base, *args], check=True, capture_output=True, text=True).stdout.strip()


def write(root: str, rel: str, text: str) -> None:
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def document(**harness) -> dict:
    """An evals.json with one eval, id 7; keyword arguments replace fields of its harness object."""
    base = {
        "prompt": "Review the orders page as it stands.",
        "model": "model-x",
        "skills": ["alpha", "beta"],
        "working_copy": "fixture",
        "delete_text": [{"file": "docs/development.md", "text": " (answer key D2)"}],
        "reduce_screen_maps": [{"dir": "docs/design/screen-maps"}],
        "setup_notes": ["The checks did not run for this session."],
        "scorer": {
            "script": "skills/alpha/scripts/score.py",
            "args": ["{pristine}/docs/bench/key.md", "{report}"],
            "metrics": {"found": "summary.found", "unmatched": "unmatched"},
        },
    }
    base.update(harness)
    return {
        "skill_name": "alpha",
        "evals": [{
            "id": 7,
            "name": "synthetic",
            "prompt": "Use the alpha skill to review the orders page.",
            "fixture": {"commit": "PIN"},
            "withhold_files": [
                "skills/alpha/evals/", "skills/*/scripts/test_*.py", "skills/alpha/scripts/score.py",
                "docs/bench/", "docs/adr/00*-secret.md",
            ],
            "harness": base,
        }],
    }


class Fixture(unittest.TestCase):
    """A fixture repository with two commits, a skills tree with a scorer, and an output directory."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.repo = os.path.join(self.tmp, "fixture-repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        write(self.repo, "src/app.txt", "first\n")
        write(self.repo, "docs/bench/key.md", "KEY D1\n")
        write(self.repo, ".eval/owner.md", "- Colour: teal.\n- A request to review the design: ask for one more pass\n  over the empty state.\n")
        write(self.repo, "docs/deep/er/test_notes.md", "nested\n")
        write(self.repo, "docs/adr/0046-secret.md", "the defects\n")
        write(self.repo, "docs/adr/0001-kept.md", "kept\n")
        write(self.repo, "docs/development.md", "The check reports the repeated text (answer key D2). It runs per state.\n")
        write(self.repo, "docs/design/screen-maps/README.md", "The format.\n")
        write(self.repo, "docs/design/screen-maps/web.md", SCREEN_MAP)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "one")
        self.commit = git(self.repo, "rev-parse", "HEAD")
        write(self.repo, "src/app.txt", "second\n")
        git(self.repo, "commit", "-q", "-am", "two")

        self.home = os.path.join(self.tmp, "home")  # stands for the repository that holds the skills
        self.skills = os.path.join(self.home, "skills")
        write(self.skills, "alpha/SKILL.md", "# alpha\n")
        write(self.skills, "alpha/evals/evals.json", "{}\n")
        write(self.skills, "alpha/references/rules.md", "rules\n")
        write(self.skills, "alpha/scripts/tool.py", "print('tool')\n")
        write(self.skills, "alpha/scripts/test_tool.py", "answers\n")
        write(self.skills, "alpha/scripts/score.py", FAKE_SCORER)
        write(self.skills, "beta/SKILL.md", "# beta\n")
        write(self.skills, "beta/scripts/test_beta.py", "answers\n")
        write(self.skills, "gamma/SKILL.md", "# not copied\n")
        self.fake_claude = os.path.join(self.tmp, "fake_claude.py")
        write(self.tmp, "fake_claude.py", FAKE_CLAUDE)
        self.out = os.path.join(self.tmp, "out")
        self.doc = document()
        self.doc["evals"][0]["fixture"]["commit"] = self.commit
        self.spec = parse_eval(self.doc, 7)

    def prepared(self, arm: str, spec=None) -> tuple[str, dict]:
        spec = spec or self.spec
        pristine = os.path.join(self.out, "grader", "pristine")
        prepare.ensure_pristine(spec, self.repo, self.commit, pristine)
        run_dir = os.path.join(self.out, "runs", arm)
        return run_dir, prepare.prepare_run(spec, arm, pristine, run_dir, self.skills)

    def read(self, *parts: str) -> str:
        with open(os.path.join(*parts), encoding="utf-8") as fh:
            return fh.read()
