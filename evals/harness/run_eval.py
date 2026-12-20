#!/usr/bin/env python3
"""Run one eval of an evals.json as headless sessions, audit them and write one summary.

  python evals/harness/run_eval.py run --evals <evals.json> --eval <id> \
      --fixture-repo <git repository> [--commit <commit>] --out <directory outside any repository>
      [--arms with_skill,baseline] [--runs 3] [--model <model>] [--dry-run]
  python evals/harness/run_eval.py audit --transcript <file> --run-dir <dir> --cwd <dir>
  python evals/harness/run_eval.py summarize --evals <evals.json> --eval <id> --out <directory>

README.md beside this file describes the directories, the eval fields and the audit.
Exit: 0 done · 1 a run is void or failed, or the audit found a violation · 2 usage or setup error.
Stdlib only.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import audit as audit_mod  # noqa: E402
import launch as launch_mod  # noqa: E402
import prepare  # noqa: E402
import summary as summary_mod  # noqa: E402
from spec import ARMS, DEFAULT_ALLOWED_TOOLS, EvalSpec, SpecError, load_eval  # noqa: E402


class HarnessError(RuntimeError):
    """A setup error the operator can fix; reported without a traceback."""


def write_json(path: str, value) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(value, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def read_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def layout(out: str, spec: EvalSpec, arm: str = "", run: int = 0) -> dict[str, str]:
    """The grader's directories, which name the arm; the run directory's name does not."""
    grader_eval = os.path.join(out, "grader", f"eval-{spec.eval_id}")
    paths = {
        "grader_eval": grader_eval,
        "pristine": os.path.join(grader_eval, "pristine"),
        "runs": os.path.join(out, "runs", f"eval-{spec.eval_id}"),
    }
    if arm:
        paths["grader"] = os.path.join(grader_eval, arm, f"run-{run}")
    return paths


def locate(paths: dict[str, str], spec: EvalSpec) -> dict[str, str]:
    """Add the run directory that the grader's location.json records for this run."""
    location = read_json(os.path.join(paths["grader"], "location.json"))
    return {**paths, "run_dir": location["run_dir"], "working_copy": os.path.join(location["run_dir"], spec.working_copy),
            "session_id": location["session_id"]}


def skills_revision(skills_root: str) -> str:
    """The commit the skills copy comes from, marked when the tree has uncommitted changes."""
    def git(*args: str) -> str:
        proc = subprocess.run(["git", "-C", skills_root, *args], capture_output=True, text=True)
        return proc.stdout.strip() if proc.returncode == 0 else ""
    head = git("rev-parse", "--short", "HEAD")
    if not head:
        return "an unversioned tree"
    return f"commit {head}" + (" with uncommitted changes" if git("status", "--porcelain", "--", ".") else "")


def scorer_command(spec: EvalSpec, paths: dict[str, str], repo: str) -> list[str]:
    values = {
        "pristine": launch_mod.posix(paths["pristine"]),
        "report": launch_mod.posix(os.path.join(paths["grader"], "report.md")),
        "working_copy": launch_mod.posix(paths["working_copy"]),
        "grader": launch_mod.posix(paths["grader"]),
    }
    args = []
    for arg in spec.scorer.args:
        for key, value in values.items():
            arg = arg.replace("{" + key + "}", value)
        args.append(arg)
    return [sys.executable, os.path.join(repo, *spec.scorer.script.split("/")), *args]


SHINGLE = 5  # the run of consecutive words that counts as reproducing an answers entry


def answer_entries(answers: str) -> list[list[str]]:
    """The words of each top-level list item of an owner-answers file, continuation lines included."""
    entries: list[list[str]] = []
    open_entry = False
    for line in answers.splitlines():
        if line.startswith(("- ", "* ")):
            entries.append([])
            open_entry = True
        elif not line.strip() or not line.startswith((" ", "\t")):
            open_entry = False
        if open_entry:
            entries[-1].extend(re.findall(r"[a-z0-9']+", line.lower()))
    return [e for e in entries if e]


def entries_reproduced(entries: list[list[str]], reply: str) -> list[int]:
    """The 1-based numbers of the entries a reply repeats a run of SHINGLE words from.

    An entry shorter than the run counts when the reply holds all of it. The scripted owner
    answers one question from one entry, so a reply that repeats two entries has probably
    volunteered an answer nobody asked for.
    """
    words = re.findall(r"[a-z0-9']+", reply.lower())
    found = []
    for number, entry in enumerate(entries, 1):
        size = min(SHINGLE, len(entry))
        runs = {tuple(entry[i:i + size]) for i in range(len(entry) - size + 1)}
        if any(tuple(words[i:i + size]) in runs for i in range(len(words) - size + 1)):
            found.append(number)
    return found


def run_session(spec: EvalSpec, arm: str, paths: dict[str, str], args, model: str, claude: list[str], prompt: str) -> dict:
    """Start the session and, for an eval with an owner, relay each turn to the scripted owner.

    Every turn of the agent under test appends to one transcript. The owner is a separate
    session without tools that holds the eval's owner answers and one message of the agent
    at a time; its reply resumes the agent's session until the owner reports that a message
    asks nothing, or the turn cap is reached.
    """
    grader = paths["grader"]
    transcript, stderr = os.path.join(grader, "transcript.jsonl"), os.path.join(grader, "stderr.txt")
    timeout = args.timeout_minutes * 60 if args.timeout_minutes else None
    answers, entries = "", []
    if spec.owner_answers:
        with open(os.path.join(paths["pristine"], *spec.owner_answers.split("/")), encoding="utf-8") as fh:
            answers = fh.read()
        entries = answer_entries(answers)
        owner_cwd = os.path.join(grader, "owner")
        os.makedirs(owner_cwd, exist_ok=True)
    env = None
    if not args.no_home_override:
        env = launch_mod.session_env(paths["run_dir"])
        os.makedirs(env["HOME"], exist_ok=True)
    record = {"exit_code": None, "timed_out": False, "session_turns": 0, "failures": [], "report": None, "relay": [],
              "home_override": env is not None,
              "stats": {"num_turns": 0, "duration_ms": 0, "total_cost_usd": 0.0, "owner_cost_usd": 0.0, "owner_answers_flagged": 0}}
    message = prompt
    for turn in range(1, args.owner_turns + 1):
        command = launch_mod.build_command(
            spec, arm, paths["run_dir"], model, claude, args.max_budget_usd, paths["session_id"], resume=turn > 1
        )
        started = launch_mod.launch(command, message, paths["working_copy"], transcript, stderr, timeout, env)
        record["session_turns"] = turn
        record["exit_code"], record["timed_out"] = started["exit_code"], started["timed_out"]
        result = audit_mod.turn_result(audit_mod.parse_events(started["output"]))
        if started["timed_out"]:
            record["failures"].append("the session ran past the timeout")
        if result is None:
            record["failures"].append("the transcript holds no result event" + (f" for turn {turn}" if turn > 1 else ""))
            break
        for key in ("num_turns", "duration_ms", "total_cost_usd"):
            record["stats"][key] += result["stats"].get(key) or 0
        for key in ("subtype", "is_error", "terminal_reason"):
            record["stats"][key] = result["stats"].get(key)
        record["report"] = result["report"]
        if result["stats"].get("is_error"):
            record["failures"].append(f"the session ended in an error ({result['stats'].get('subtype')})")
        if record["failures"] or not spec.owner_answers:
            break
        owner = launch_mod.launch(
            launch_mod.build_owner_command(args.owner_model or model, claude),
            launch_mod.build_owner_prompt(answers, result["report"]),
            owner_cwd, os.path.join(grader, "owner.jsonl"), os.path.join(grader, "owner-stderr.txt"), timeout,
        )
        reply = audit_mod.turn_result(audit_mod.parse_events(owner["output"]))
        if reply is None or reply["stats"].get("is_error") or not reply["report"].strip():
            record["failures"].append(f"the owner session gave no answer after turn {turn}")
            break
        record["stats"]["owner_cost_usd"] += reply["stats"].get("total_cost_usd") or 0
        answer = reply["report"].strip()
        exchange = {"turn": turn, "message": result["report"], "answer": answer}
        repeated = entries_reproduced(entries, answer)
        if len(repeated) > 1:
            exchange["flag"] = f"the answer reproduces {len(repeated)} entries of the owner's answers"
            exchange["entries_reproduced"] = repeated
            record["stats"]["owner_answers_flagged"] += 1
        record["relay"].append(exchange)
        if answer.strip("`*. ") == launch_mod.NO_QUESTION:
            break
        if turn == args.owner_turns:
            record["failures"].append(f"the owner relay reached its cap of {args.owner_turns} turns")
        message = answer
    for key in ("total_cost_usd", "owner_cost_usd"):
        record["stats"][key] = round(record["stats"][key], 6)
    return record


def finish_run(spec: EvalSpec, paths: dict[str, str], record: dict, repo: str) -> dict:
    """Audit the transcript, diff the working copy, save the report and call the scorer."""
    grader = paths["grader"]
    events = audit_mod.read_events(os.path.join(grader, "transcript.jsonl"))
    audit = audit_mod.audit_events(
        events, paths["run_dir"], paths["working_copy"], spec.tool_names, spec.copy_agent["name"] if spec.copy_agent else None
    )
    write_json(os.path.join(grader, "audit.json"), audit)
    record["audit"] = {k: audit[k] for k in ("void", "tools", "tool_calls", "init")}
    record["audit"]["violations"] = len(audit["violations"])
    record["diff"] = prepare.diff_against_manifest(paths["working_copy"], read_json(os.path.join(grader, "prepared-manifest.json")))
    reasons = []
    for kind in sorted({v["kind"] for v in audit["violations"]}):
        details = sorted({v["detail"] for v in audit["violations"] if v["kind"] == kind})
        reasons.append(f"{kind}: {', '.join(details[:3])}" + (f" and {len(details) - 3} more" if len(details) > 3 else ""))
    failures = record.pop("failures")
    report = record.pop("report")
    relay = record.pop("relay")
    if relay:
        write_json(os.path.join(grader, "relay.json"), relay)
    if report is not None:
        with open(os.path.join(grader, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(report)
        if not failures and not report.strip():
            failures.append("the final message is empty")
    record["status"] = "void" if audit["void"] else "failed" if failures else "ok"
    record["reasons"] = reasons + failures
    record["metrics"] = {}
    if spec.scorer and report is not None and report.strip():
        command = scorer_command(spec, paths, repo)
        proc = subprocess.run(command, capture_output=True, cwd=repo)
        with open(os.path.join(grader, "score.json"), "wb") as fh:
            fh.write(proc.stdout)
        record["scorer"] = {"command": command, "exit_code": proc.returncode}
        if proc.returncode != 0:
            record["scorer"]["stderr"] = proc.stderr.decode("utf-8", "replace")[-2000:]
        record["metrics"] = summary_mod.read_metrics(os.path.join(grader, "score.json"), spec.scorer.metrics)
    write_json(os.path.join(grader, "run.json"), record)
    return record


def one_run(spec: EvalSpec, arm: str, run: int, args, model: str, commit: str, claude: list[str]) -> dict | None:
    """Prepare, start and finish one run; a dry run stops after printing the command."""
    paths = layout(args.out, spec, arm, run)
    grader = paths["grader"]
    finished = os.path.join(grader, "run.json")
    if os.path.isfile(finished):
        print(f"{arm} run {run}: kept, {launch_mod.posix(finished)} exists", file=sys.stderr)
        return read_json(finished)
    location = os.path.join(grader, "location.json")
    if os.path.isfile(os.path.join(grader, "transcript.jsonl")):
        # A session started here and did not finish: its working copy may be half changed.
        if os.path.isfile(location):
            shutil.rmtree(read_json(location)["run_dir"], ignore_errors=True)
        shutil.rmtree(grader)
        print(f"{arm} run {run}: an unfinished run was deleted and is prepared again", file=sys.stderr)
    if not os.path.isfile(location):
        run_dir = os.path.join(paths["runs"], f"r-{secrets.token_hex(4)}")
        report = prepare.prepare_run(spec, arm, paths["pristine"], run_dir, args.skills_root)
        os.makedirs(grader, exist_ok=True)
        write_json(os.path.join(grader, "prepared-manifest.json"), report.pop("manifest"))
        write_json(os.path.join(grader, "preparation.json"), report)
        write_json(location, {"run_dir": launch_mod.posix(run_dir), "session_id": str(uuid.uuid4())})
    paths = locate(paths, spec)
    prompt = launch_mod.build_prompt(spec, arm, paths["run_dir"])
    command = launch_mod.build_command(spec, arm, paths["run_dir"], model, claude, args.max_budget_usd, paths["session_id"])
    with open(os.path.join(grader, "prompt.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(prompt)
    described = {"cwd": launch_mod.posix(paths["working_copy"]), "command": command}
    if not args.no_home_override:
        described["env"] = launch_mod.session_env(paths["run_dir"])
    if spec.owner_answers:
        described["owner_command"] = launch_mod.build_owner_command(args.owner_model or model, claude)
    write_json(os.path.join(grader, "command.json"), described)
    if args.dry_run:
        print(json.dumps({"arm": arm, "run": run, **described, "prompt_file": launch_mod.posix(os.path.join(grader, "prompt.md"))}, indent=2))
        return None
    print(f"{arm} run {run}: started", file=sys.stderr)
    session = run_session(spec, arm, paths, args, model, claude, prompt)
    record = {"eval_id": spec.eval_id, "arm": arm, "run": run, "model": model, "commit": commit, **session}
    record = finish_run(spec, paths, record, args.repo)
    print(f"{arm} run {run}: {record['status']}" + (f" ({'; '.join(record['reasons'])})" if record["reasons"] else ""), file=sys.stderr)
    return record


def summarize(spec: EvalSpec, out: str, header: dict) -> tuple[dict, str]:
    """Collect every run.json under the eval's grader directory and write the summary."""
    grader_eval = layout(out, spec)["grader_eval"]
    runs_by_arm: dict[str, list[dict]] = {}
    for arm in ARMS:
        arm_dir = os.path.join(grader_eval, arm)
        for name in sorted(os.listdir(arm_dir)) if os.path.isdir(arm_dir) else []:
            run_file = os.path.join(arm_dir, name, "run.json")
            if not os.path.isfile(run_file):
                continue
            record = read_json(run_file)
            if spec.scorer:
                # The grader may have rewritten score.json after an extraction or a judgment.
                record["metrics"] = summary_mod.read_metrics(os.path.join(arm_dir, name, "score.json"), spec.scorer.metrics)
                record["unscored"] = None
                if record["status"] == "ok" and not any(v is not None for v in record["metrics"].values()):
                    code = (record.get("scorer") or {}).get("exit_code")
                    record["unscored"] = f"unscored (scorer exit {code})" if code else "unscored (score.json holds no metric)"
            runs_by_arm.setdefault(arm, []).append(record)
    if not runs_by_arm:
        raise HarnessError(f"{grader_eval} holds no finished run")
    first = next(iter(runs_by_arm.values()))[0]
    header = {"model": first.get("model"), "commit": first.get("commit"), **header}
    summary = summary_mod.build_summary(header, runs_by_arm, list(spec.scorer.metrics) if spec.scorer else [])
    _json_path, md_path = summary_mod.write_summary(summary, grader_eval)
    return summary, md_path


def header_for(spec: EvalSpec, skills_root: str) -> dict:
    return {
        "eval_id": spec.eval_id,
        "name": spec.name,
        "skill": spec.skill,
        "skills_revision": skills_revision(skills_root),
        "prompt_source": "harness.prompt" if spec.prompt_from_harness else "prompt",
        "generated": datetime.date.today().isoformat(),
    }


def cmd_run(args) -> int:
    spec = load_eval(args.evals, args.eval)
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if not arms or any(a not in ARMS for a in arms):
        raise HarnessError(f"--arms takes {' and '.join(ARMS)}, comma-separated")
    model = args.model or spec.model
    if not model:
        raise HarnessError("no model: pass --model or declare harness.model, so the score names a pinned model")
    commit = args.commit or spec.commit
    if not commit:
        raise HarnessError("no commit: pass --commit or declare fixture.commit")
    if "baseline" in arms and launch_mod.prompt_names_a_skill(spec):
        raise HarnessError(
            f"the prompt or a setup note names {', '.join(launch_mod.prompt_names_a_skill(spec))}, which the baseline arm "
            "must not read; declare a harness.prompt and setup notes that state the task without the skill"
        )
    if spec.copy_agent and not args.dry_run:
        raise HarnessError(
            "the eval declares harness.copy_agent, and `--agents` does not load under `--safe-mode`, so its sessions "
            "would load the user's CLAUDE.md and memory; the eval is not yet measured through the harness (--dry-run "
            "prepares it and prints its command)"
        )
    resolved = subprocess.run(
        ["git", "-C", args.fixture_repo, "rev-parse", "--verify", "--quiet", commit + "^{commit}"], capture_output=True, text=True
    )
    if resolved.returncode != 0:
        raise HarnessError(f"{args.fixture_repo} holds no commit {commit}")
    commit = resolved.stdout.strip()
    claude = args.claude or [shutil.which("claude") or "claude"]
    inside = prepare.enclosing_git_repository(args.out)
    if inside:
        raise HarnessError(f"--out lies inside the git repository {inside}; a run needs a directory outside any repository")
    paths = layout(args.out, spec)
    os.makedirs(paths["grader_eval"], exist_ok=True)
    skipped = prepare.ensure_pristine(spec, args.fixture_repo, commit, paths["pristine"])
    if skipped:
        print(f"warning: {len(skipped)} link(s) of the commit were not extracted: {', '.join(skipped[:5])}", file=sys.stderr)
    records = []
    for run in range(1, args.runs + 1):  # the arms alternate, so neither runs wholly before the other
        for arm in arms:
            records.append(one_run(spec, arm, run, args, model, commit, claude))
    if args.dry_run:
        return 0
    _summary, md_path = summarize(spec, args.out, header_for(spec, args.skills_root))
    print(f"summary: {launch_mod.posix(md_path)}")
    return 0 if all(r["status"] == "ok" for r in records) else 1


def cmd_audit(args) -> int:
    allowed = [t.strip() for t in args.allowed_tools.split(",") if t.strip()]
    events = audit_mod.read_events(args.transcript)
    result = audit_mod.audit_events(events, args.run_dir, args.cwd or args.run_dir, allowed, args.copy_agent)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["void"] else 0


def cmd_summarize(args) -> int:
    spec = load_eval(args.evals, args.eval)
    _summary, md_path = summarize(spec, args.out, header_for(spec, args.skills_root))
    print(f"summary: {launch_mod.posix(md_path)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run one eval as headless sessions, audit them and summarize.")
    sub = ap.add_subparsers(dest="command", required=True)

    def common(p) -> None:
        p.add_argument("--evals", required=True, help="the evals.json that holds the eval")
        p.add_argument("--eval", required=True, help="the eval's id")
        p.add_argument("--out", required=True, help="the output directory, outside any git repository")
        p.add_argument("--skills-root", default=os.path.join(REPO, "skills"), help="the skills to copy (default: this repository's)")

    run = sub.add_parser("run", help="prepare, start, audit and score every run, then summarize")
    common(run)
    run.add_argument("--fixture-repo", required=True, help="the git repository the working copy is extracted from")
    run.add_argument("--commit", help="the commit to extract (default: the eval's fixture.commit)")
    run.add_argument("--arms", default=",".join(ARMS), help="with_skill, baseline or both, comma-separated (default: both)")
    run.add_argument("--runs", type=int, default=3, help="runs per arm (default: 3)")
    run.add_argument("--model", help="the model to pin (default: the eval's harness.model)")
    run.add_argument("--owner-model", help="the model of the scripted owner (default: the run's model)")
    run.add_argument("--owner-turns", type=int, default=40, help="the most turns an eval with an owner takes (default: 40)")
    run.add_argument("--claude", nargs="+", metavar="WORD", help="the claude executable and any leading arguments (default: the one on PATH)")
    run.add_argument("--timeout-minutes", type=float, default=90, help="stop a turn of a session after this long (default: 90; 0 for none)")
    run.add_argument("--max-budget-usd", type=float, help="pass --max-budget-usd to each turn of a session")
    run.add_argument("--no-home-override", action="store_true",
                     help="start each session with the operator's own home directory, not an empty one inside the run directory")
    run.add_argument("--repo", default=REPO, help=argparse.SUPPRESS)
    run.add_argument("--dry-run", action="store_true", help="prepare the directories and print each command; start nothing")
    run.set_defaults(func=cmd_run)

    aud = sub.add_parser("audit", help="audit one stream-json transcript")
    aud.add_argument("--transcript", required=True)
    aud.add_argument("--run-dir", required=True, help="the directory the session was allowed to read and write")
    aud.add_argument("--cwd", help="the session's working directory (default: the run directory)")
    aud.add_argument("--allowed-tools", default=",".join(DEFAULT_ALLOWED_TOOLS), help="the tools the session was allowed, comma-separated")
    aud.add_argument("--copy-agent", help="the one agent type an Agent call may name")
    aud.set_defaults(func=cmd_audit)

    summ = sub.add_parser("summarize", help="rewrite the summary from the finished runs and their score.json files")
    common(summ)
    summ.set_defaults(func=cmd_summarize)

    args = ap.parse_args(argv)
    if getattr(args, "runs", 1) < 1 or getattr(args, "owner_turns", 1) < 1:
        ap.error("--runs and --owner-turns must be at least 1")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return args.func(args)
    except (SpecError, HarnessError, prepare.PrepareError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
