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
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import audit as audit_mod  # noqa: E402
import launch as launch_mod  # noqa: E402
import prepare  # noqa: E402
import summary as summary_mod  # noqa: E402
from spec import ARMS, EvalSpec, SpecError, load_eval  # noqa: E402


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
    """Run directories sit under <out>/runs and everything the grader keeps under <out>/grader."""
    grader_eval = os.path.join(out, "grader", f"eval-{spec.eval_id}")
    paths = {"grader_eval": grader_eval, "pristine": os.path.join(grader_eval, "pristine")}
    if arm:
        paths["run_dir"] = os.path.join(out, "runs", f"eval-{spec.eval_id}", arm, f"run-{run}")
        paths["grader"] = os.path.join(grader_eval, arm, f"run-{run}")
        paths["working_copy"] = os.path.join(paths["run_dir"], spec.working_copy)
    return paths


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


def finish_run(spec: EvalSpec, paths: dict[str, str], record: dict, repo: str) -> dict:
    """Audit the transcript, diff the working copy, save the report and call the scorer."""
    grader = paths["grader"]
    events = audit_mod.read_events(os.path.join(grader, "transcript.jsonl"))
    audit = audit_mod.audit_events(events, paths["run_dir"], paths["working_copy"])
    write_json(os.path.join(grader, "audit.json"), audit)
    record["audit"] = {k: audit[k] for k in ("void", "tools", "tool_calls", "init")}
    record["audit"]["violations"] = len(audit["violations"])
    record["diff"] = prepare.diff_against_manifest(paths["working_copy"], read_json(os.path.join(grader, "prepared-manifest.json")))
    reasons = []
    for kind in sorted({v["kind"] for v in audit["violations"]}):
        details = sorted({v["detail"] for v in audit["violations"] if v["kind"] == kind})
        reasons.append(f"{kind}: {', '.join(details[:3])}" + (f" and {len(details) - 3} more" if len(details) > 3 else ""))
    failures = []
    result = audit_mod.final_result(events)
    if record.get("timed_out"):
        failures.append("the session ran past the timeout")
    if result is None:
        failures.append("the transcript holds no result event")
    else:
        record["stats"] = result["stats"]
        with open(os.path.join(grader, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(result["report"])
        if result["stats"].get("is_error"):
            failures.append(f"the session ended in an error ({result['stats'].get('subtype')})")
        elif not result["report"].strip():
            failures.append("the final message is empty")
    record["status"] = "void" if audit["void"] else "failed" if failures else "ok"
    record["reasons"] = reasons + failures
    record["metrics"] = {}
    if spec.scorer and result is not None and result["report"].strip():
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
        print(f"{arm} run {run}: kept, {finished} exists", file=sys.stderr)
        return read_json(finished)
    manifest_file = os.path.join(grader, "prepared-manifest.json")
    if not os.path.isfile(manifest_file):
        report = prepare.prepare_run(spec, arm, paths["pristine"], paths["run_dir"], args.skills_root)
        os.makedirs(grader, exist_ok=True)
        write_json(manifest_file, report.pop("manifest"))
        write_json(os.path.join(grader, "preparation.json"), report)
    prompt = launch_mod.build_prompt(spec, arm, paths["run_dir"])
    command = launch_mod.build_command(spec, arm, paths["run_dir"], model, claude, args.max_budget_usd)
    with open(os.path.join(grader, "prompt.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(prompt)
    write_json(os.path.join(grader, "command.json"), {"cwd": launch_mod.posix(paths["working_copy"]), "command": command})
    if args.dry_run:
        print(json.dumps({"arm": arm, "run": run, "cwd": launch_mod.posix(paths["working_copy"]), "command": command,
                          "prompt_file": launch_mod.posix(os.path.join(grader, "prompt.md"))}, indent=2))
        return None
    print(f"{arm} run {run}: started", file=sys.stderr)
    started = launch_mod.launch(
        command, prompt, paths["working_copy"], os.path.join(grader, "transcript.jsonl"),
        os.path.join(grader, "stderr.txt"), args.timeout_minutes * 60 if args.timeout_minutes else None,
    )
    record = {"eval_id": spec.eval_id, "arm": arm, "run": run, "model": model, "commit": commit, **started}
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
                # The grader may have rewritten score.json after settling the judgments.
                record["metrics"] = summary_mod.read_metrics(os.path.join(arm_dir, name, "score.json"), spec.scorer.metrics)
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
            f"the prompt names {', '.join(launch_mod.prompt_names_a_skill(spec))}, which the baseline arm must not see; "
            "declare a harness.prompt that states the task without the skill"
        )
    if spec.owner_answers and not args.dry_run:
        raise HarnessError(
            "the eval declares owner_answers, and a session the harness starts runs one turn with no owner; "
            "prepare the runs with --dry-run and relay the owner's answers as the README describes"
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
    for arm in arms:
        for run in range(1, args.runs + 1):
            records.append(one_run(spec, arm, run, args, model, commit, claude))
    if args.dry_run:
        return 0
    summary, md_path = summarize(spec, args.out, header_for(spec, args.skills_root))
    print(f"summary: {launch_mod.posix(md_path)}")
    return 0 if all(r["status"] == "ok" for r in records) else 1


def cmd_audit(args) -> int:
    result = audit_mod.audit_events(audit_mod.read_events(args.transcript), args.run_dir, args.cwd or args.run_dir)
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
    run.add_argument("--claude", nargs="+", metavar="WORD", help="the claude executable and any leading arguments (default: the one on PATH)")
    run.add_argument("--timeout-minutes", type=float, default=90, help="stop a session after this long (default: 90; 0 for none)")
    run.add_argument("--max-budget-usd", type=float, help="pass --max-budget-usd to each session")
    run.add_argument("--repo", default=REPO, help=argparse.SUPPRESS)
    run.add_argument("--dry-run", action="store_true", help="prepare the directories and print each command; start nothing")
    run.set_defaults(func=cmd_run)

    aud = sub.add_parser("audit", help="audit one stream-json transcript")
    aud.add_argument("--transcript", required=True)
    aud.add_argument("--run-dir", required=True, help="the directory the session was allowed to read and write")
    aud.add_argument("--cwd", help="the session's working directory (default: the run directory)")
    aud.set_defaults(func=cmd_audit)

    summ = sub.add_parser("summarize", help="rewrite the summary from the finished runs and their score.json files")
    common(summ)
    summ.set_defaults(func=cmd_summarize)

    args = ap.parse_args(argv)
    if getattr(args, "runs", 1) < 1:
        ap.error("--runs must be at least 1")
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
