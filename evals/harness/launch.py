"""Build and start the headless `claude -p` sessions of one run.

build_prompt, build_command and build_owner_command are pure, so tests assert on their
results and a dry run prints them. Stdlib only.
"""

from __future__ import annotations

import json
import ntpath
import os
import signal
import subprocess

from spec import BUILTIN_AGENTS, EvalSpec

# A session started from inside another Claude Code session inherits these and then
# behaves as a child of that session.
INHERITED_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")

# The reply of the scripted owner to a message that asks nothing; it ends the relay.
NO_QUESTION = "NO_QUESTION"
NO_PREFERENCE = "No preference; use your recommendation."

# The session's home directory, inside the run directory and empty.
HOME_DIR = "home"


def posix(path: str) -> str:
    return os.path.abspath(path).replace("\\", "/")


def run_paths(spec: EvalSpec, run_dir: str) -> dict[str, str]:
    return {
        "run": posix(run_dir),
        "working_copy": posix(os.path.join(run_dir, spec.working_copy)),
        "skills": posix(os.path.join(run_dir, "skills")),
        "work": posix(os.path.join(run_dir, "work")),
        "home": posix(os.path.join(run_dir, HOME_DIR)),
    }


def session_env(run_dir: str, environ: dict[str, str] | None = None, windows: bool | None = None) -> dict[str, str]:
    """The variables that give the session an empty home directory inside the run directory.

    `HOME`, and on Windows `USERPROFILE` and the pair `HOMEDRIVE` and `HOMEPATH`, name
    `<run>/home`, so `~` and the home variables lead a shell command and a file tool there
    and not to the user's Claude directory with its installed skills. `CLAUDE_CONFIG_DIR` names the directory Claude Code would have
    used, so the session signs in with the credentials already there and no copy of them
    is made. A `CLAUDE_CONFIG_DIR` the operator set is kept.
    """
    environ = os.environ if environ is None else environ
    windows = os.name == "nt" if windows is None else windows
    home = os.path.join(os.path.abspath(run_dir), HOME_DIR)
    user_home = (environ.get("USERPROFILE") if windows else environ.get("HOME")) or os.path.expanduser("~")
    env = {"HOME": home, "CLAUDE_CONFIG_DIR": environ.get("CLAUDE_CONFIG_DIR") or os.path.join(user_home, ".claude")}
    if windows:
        env["USERPROFILE"] = home
        env["HOMEDRIVE"], env["HOMEPATH"] = ntpath.splitdrive(home)
    return env


def prompt_names_a_skill(spec: EvalSpec) -> list[str]:
    """The copied skills, and the word `skill`, that the text both arms share mentions.

    The shared text is the prompt and the eval's setup notes.
    """
    lowered = " ".join([spec.prompt, *spec.setup_notes]).lower()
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
            "No skill is installed in this session, so read the files."
            + (f" {spec.skill_note}" if spec.skill_note else "")
        )
    bullets.append(
        f"Read and write nothing outside {paths['run']}/. A helper script or scratch file goes in {paths['work']}/. "
        "A path through `~` or a home variable counts as outside, and listing or reading there voids the run."
    )
    bullets.append(
        "The session has no GitHub or network access: do not run `gh`, a networked git command, `curl`, `wget` "
        "or `bazel`. The harness audits the transcript for them and for any path outside the directory above."
    )
    if spec.copy_agent:
        bullets.append(
            f"The one subagent of this session is `{spec.copy_agent['name']}`, which writes copy from a brief and has no tools; "
            "the Agent tool starts no other."
        )
    bullets.append("Run Python as `python`; on this machine `python3` is usually the Microsoft Store stub.")
    bullets += spec.setup_notes
    if spec.owner_answers:
        bullets.append(
            "The owner answers in chat. To put a question or a request for review to the owner, end the turn "
            "with it; the answer arrives as the next message. Ask in plain text."
        )
    else:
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
    session_id: str | None = None,
    resume: bool = False,
) -> list[str]:
    """The argument list of one turn of the session; the prompt goes on standard input.

    `--tools` leaves the session with the eval's allowed tools and no other. `--safe-mode`
    loads no CLAUDE.md, skill, plugin, hook or custom agent, and `--permission-mode dontAsk`
    denies whatever the allow list does not name, so nothing prompts. An eval with a copy
    agent cannot use `--safe-mode`, which also disables `--agents`. The tool lists take
    every following word as a tool name, so they come last and the prompt is never an
    argument.
    """
    paths = run_paths(spec, run_dir)
    command = [*(claude or ["claude"]), "-p", "--model", model, "--output-format", "stream-json", "--verbose"]
    command += ["--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "dontAsk"]
    allowed, denied = list(spec.allowed_tools), list(spec.denied_tools)
    if spec.copy_agent:
        agent = spec.copy_agent
        definition = {agent["name"]: {"description": agent["description"], "prompt": agent["prompt"], "model": agent["model"], "tools": []}}
        command += ["--agents", json.dumps(definition, ensure_ascii=False)]
        allowed.append(f"Agent({agent['name']})")
        denied = [t for t in denied if t not in ("Agent", "Task")] + [f"Agent({name})" for name in BUILTIN_AGENTS]
    else:
        command.append("--safe-mode")
    if session_id:
        command += ["--resume" if resume else "--session-id", session_id]
    if max_budget_usd is not None:
        command += ["--max-budget-usd", f"{max_budget_usd:g}"]
    if arm == "with_skill":
        command += ["--add-dir", paths["skills"]]
    command += ["--add-dir", paths["work"]]
    command += ["--tools", *spec.tool_names]
    command += ["--allowedTools", *allowed]
    command += ["--disallowedTools", *denied]
    return command


def build_owner_command(model: str, claude: list[str] | None = None) -> list[str]:
    """The scripted owner: one turn, no tools, no customization; its prompt goes on standard input."""
    return [
        *(claude or ["claude"]), "-p", "--model", model, "--output-format", "stream-json", "--verbose",
        "--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "dontAsk", "--safe-mode", "--tools", "",
    ]


def build_owner_prompt(answers: str, message: str) -> str:
    """The relay instruction, the eval's owner answers and the one message to answer."""
    return (
        "You play the owner of a product in a scripted evaluation. A designer or product manager who works for you "
        "sent the message below. Your answers, by topic, come first.\n\n"
        "Rules:\n"
        "- If the message asks you a question, or asks you to review, choose, confirm or approve something, answer "
        "as the owner from the entry that covers it. Give the answer only.\n"
        f"- When no entry covers it, answer exactly: {NO_PREFERENCE}\n"
        "- Never volunteer an answer to a question the message does not ask.\n"
        f"- If the message asks nothing of you, reply with exactly {NO_QUESTION} and nothing else.\n\n"
        f"<owner_answers>\n{answers.strip()}\n</owner_answers>\n\n"
        f"<message>\n{message.strip()}\n</message>\n"
    )


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stop the session and the processes it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def launch(
    command: list[str], prompt: str, cwd: str, transcript: str, stderr: str, timeout_s: float | None,
    env_overrides: dict[str, str] | None = None,
) -> dict:
    """Run one turn with the prompt on standard input, appending to the transcript and stderr files.

    `env_overrides` replaces variables of the inherited environment; session_env builds it.
    Returns the exit code or a timeout mark, and the turn's own stream-json lines.
    """
    env = {k: v for k, v in os.environ.items() if k not in INHERITED_ENV}
    env.update(env_overrides or {})
    with open(stderr, "ab") as err:
        proc = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, cwd=cwd, env=env,
            start_new_session=os.name != "nt",
        )
        try:
            output, _ = proc.communicate(prompt.encode("utf-8"), timeout=timeout_s)
            timed_out = False
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            output, _ = proc.communicate()
            timed_out = True
    with open(transcript, "ab") as out:
        out.write(output)
        if output and not output.endswith(b"\n"):
            out.write(b"\n")
    return {"exit_code": None if timed_out else proc.returncode, "timed_out": timed_out, "output": output.decode("utf-8", "replace")}
