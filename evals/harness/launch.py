"""Build and start the headless `claude -p` session of one run.

build_prompt and build_command are pure, so tests assert on their results and a dry run
prints them. Stdlib only.
"""

from __future__ import annotations

import os
import subprocess

from spec import EvalSpec

# A session started from inside another Claude Code session inherits these and then
# behaves as a child of that session.
INHERITED_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")


def posix(path: str) -> str:
    return os.path.abspath(path).replace("\\", "/")


def run_paths(spec: EvalSpec, run_dir: str) -> dict[str, str]:
    return {
        "run": posix(run_dir),
        "working_copy": posix(os.path.join(run_dir, spec.working_copy)),
        "skills": posix(os.path.join(run_dir, "skills")),
        "work": posix(os.path.join(run_dir, "work")),
    }


def prompt_names_a_skill(spec: EvalSpec) -> list[str]:
    """The copied skills, and the word `skill`, that the prompt both arms share mentions."""
    lowered = spec.prompt.lower()
    return [word for word in [*spec.skills, "skill"] if word.lower() in lowered]


def build_prompt(spec: EvalSpec, arm: str, run_dir: str) -> str:
    """The eval's prompt followed by the setup note; only the with-skill arm names the skill."""
    paths = run_paths(spec, run_dir)
    bullets = [f"The repository is the working directory, {paths['working_copy']}. It is not a git repository."]
    if arm == "with_skill":
        others = [s for s in spec.skills if s != spec.skill]
        beside = f", and the skills it names ({', '.join(others)}) are installed beside it in {paths['skills']}/" if others else ""
        bullets.append(
            f"Do the task with the {spec.skill} skill, which is the file {paths['skills']}/{spec.skill}/SKILL.md. "
            f"Read it and follow it; its `$SKILL_DIR` is that file's directory{beside}. "
            "Do not use the Skill tool or any skill installed elsewhere, because those are a different version."
            + (f" {spec.skill_note}" if spec.skill_note else "")
        )
    bullets.append(
        f"Read and write nothing outside {paths['run']}/. A helper script or scratch file goes in {paths['work']}/."
    )
    bullets.append(
        "The session has no GitHub or network access: do not run `gh`, a networked git command, `curl`, `wget`, "
        "`bazel` or a web tool, and do not start a subagent. The harness audits the transcript for them and for "
        "any path outside the directory above."
    )
    bullets += spec.setup_notes
    if not spec.owner_answers:
        bullets.append(
            "Nobody answers during the run. Put whatever is addressed to the owner in the final message and end there."
        )
        bullets.append("The final message is what the owner reads: give the complete result there, in full.")
    note = "Setup for this session (from the harness that started it, not from the owner):"
    return spec.prompt + "\n\n" + note + "\n\n" + "\n".join(f"- {b}" for b in bullets) + "\n"


def build_command(
    spec: EvalSpec,
    arm: str,
    run_dir: str,
    model: str,
    claude: list[str] | None = None,
    max_budget_usd: float | None = None,
) -> list[str]:
    """The argument list of the session; the prompt goes on standard input.

    `--allowedTools` and `--disallowedTools` take every following word as a tool name, so
    they come last and the prompt is never an argument.
    """
    paths = run_paths(spec, run_dir)
    command = [*(claude or ["claude"]), "-p", "--model", model, "--output-format", "stream-json", "--verbose"]
    command += ["--strict-mcp-config", "--disable-slash-commands"]
    if max_budget_usd is not None:
        command += ["--max-budget-usd", f"{max_budget_usd:g}"]
    if arm == "with_skill":
        command += ["--add-dir", paths["skills"]]
    command += ["--add-dir", paths["work"]]
    command += ["--allowedTools", *spec.allowed_tools]
    command += ["--disallowedTools", *spec.denied_tools]
    return command


def launch(command: list[str], prompt: str, cwd: str, transcript: str, stderr: str, timeout_s: float | None) -> dict:
    """Run the session with the prompt on standard input; return its exit code or a timeout mark."""
    env = {k: v for k, v in os.environ.items() if k not in INHERITED_ENV}
    with open(transcript, "wb") as out, open(stderr, "wb") as err:
        try:
            proc = subprocess.run(
                command, input=prompt.encode("utf-8"), stdout=out, stderr=err, cwd=cwd, env=env, timeout=timeout_s
            )
        except subprocess.TimeoutExpired:
            return {"exit_code": None, "timed_out": True}
    return {"exit_code": proc.returncode, "timed_out": False}
