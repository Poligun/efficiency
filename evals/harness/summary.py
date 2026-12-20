"""Aggregate the runs of one eval into summary.json and summary.md. Stdlib only."""

from __future__ import annotations

import json
import os

from spec import ARMS

ARM_TITLES = {"with_skill": "With the skill", "baseline": "Baseline, without the skill"}


def metric_value(document, path: str):
    """Follow a dotted path through a scorer's JSON; a list counts as its length."""
    value = document
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    if isinstance(value, list):
        return len(value)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def read_metrics(score_file: str, metrics: dict[str, str]) -> dict[str, float | None]:
    """The declared metrics of a run's score.json; empty when the file is absent or not JSON."""
    try:
        with open(score_file, encoding="utf-8-sig") as fh:
            document = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {name: metric_value(document, path) for name, path in metrics.items()}


def aggregate(runs: list[dict], metric_names: list[str]) -> dict:
    """Counts by status, total cost, and each metric over the runs that count: status `ok`."""
    counted = [r for r in runs if r["status"] == "ok"]
    out = {
        "runs": len(runs),
        "ok": len(counted),
        "void": sum(1 for r in runs if r["status"] == "void"),
        "failed": sum(1 for r in runs if r["status"] == "failed"),
        "unscored": sum(1 for r in counted if r.get("unscored")),
        "cost_usd": round(sum((r.get("stats") or {}).get("total_cost_usd") or 0 for r in runs), 4),
        "metrics": {},
    }
    for name in metric_names:
        values = [r["metrics"][name] for r in counted if r.get("metrics", {}).get(name) is not None]
        out["metrics"][name] = {
            "n": len(values),
            "values": values,
            "mean": round(sum(values) / len(values), 2) if values else None,
            "min": min(values) if values else None,
            "max": max(values) if values else None,
        }
    return out


def build_summary(header: dict, runs_by_arm: dict[str, list[dict]], metric_names: list[str]) -> dict:
    arms = {}
    for arm in ARMS:
        if arm in runs_by_arm:
            runs = sorted(runs_by_arm[arm], key=lambda r: r["run"])
            arms[arm] = {"aggregate": aggregate(runs, metric_names), "runs": runs}
    reported = {((r.get("audit") or {}).get("init") or {}).get("model") for a in arms.values() for r in a["runs"]}
    return {**header, "session_models": sorted(m for m in reported if m), "metrics": metric_names, "arms": arms}


def _cell(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(summary: dict) -> str:
    names = summary["metrics"]
    out = [f"# Eval {summary['eval_id']} of {summary['skill']}: {summary['name']}", ""]
    sessions = ", ".join(f"`{m}`" for m in summary.get("session_models", [])) or "no model"
    out.append(
        f"The runs requested model `{summary['model']}`, and their sessions reported {sessions}. "
        f"The fixture is at commit `{summary['commit']}`, and the skills are those of {summary['skills_revision']}. "
        f"The summary was written on {summary['generated']}."
    )
    out.append("")
    out.append(
        "A void run broke an audit rule and a failed run ended without a usable report; "
        "neither counts toward the aggregate. An unscored run counts, and its report awaits the blinded "
        "extraction that the harness README describes; each mean states the number of runs behind it."
    )
    if summary.get("prompt_source") == "harness.prompt":
        out.append("")
        out.append(
            "Both arms received the task of `harness.prompt`, not the eval's `prompt`, so these scores are not "
            "directly comparable with records made before the harness."
        )
    out += ["", "## Aggregate", ""]
    arms = list(summary["arms"])
    out.append("| Measure | " + " | ".join(ARM_TITLES[a] for a in arms) + " |")
    out.append("|---|" + "---|" * len(arms))
    rows = [("Runs", "runs"), ("Runs that count", "ok"), ("Void runs", "void"), ("Failed runs", "failed"), ("Unscored runs", "unscored"), ("Cost, USD", "cost_usd")]
    for title, key in rows:
        out.append(f"| {title} | " + " | ".join(_cell(summary["arms"][a]["aggregate"][key]) for a in arms) + " |")
    for name in names:
        cells = []
        for a in arms:
            m = summary["arms"][a]["aggregate"]["metrics"][name]
            cells.append("-" if m["mean"] is None else f"{_cell(m['mean'])} (n {m['n']}, min {_cell(m['min'])}, max {_cell(m['max'])})")
        out.append(f"| Mean {name} | " + " | ".join(cells) + " |")
    for arm in arms:
        out += ["", f"## {ARM_TITLES[arm]}", ""]
        out.append("| Run | Status | Tool calls | Files changed | Turns | Cost, USD | " + "".join(f"{n} | " for n in names) + "Reasons |")
        out.append("|---|---|---|---|---|---|" + "---|" * len(names) + "---|")
        for r in summary["arms"][arm]["runs"]:
            stats = r.get("stats") or {}
            diff = r.get("diff") or {}
            changed = sum(len(diff.get(k, [])) for k in ("added", "removed", "changed"))
            status = {"void": "VOID", "failed": "FAILED"}.get(r["status"], r["status"])
            cells = [r["run"], status, (r.get("audit") or {}).get("tool_calls"), changed, stats.get("num_turns"), stats.get("total_cost_usd")]
            cells += [r.get("metrics", {}).get(n) for n in names]
            cells.append("; ".join([*r.get("reasons", []), *([r["unscored"]] if r.get("unscored") else [])]) or "-")
            out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    out.append("")
    return "\n".join(out)


def write_summary(summary: dict, directory: str) -> tuple[str, str]:
    json_path, md_path = os.path.join(directory, "summary.json"), os.path.join(directory, "summary.md")
    with open(json_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(md_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_markdown(summary))
    return json_path, md_path
