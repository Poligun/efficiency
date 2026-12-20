"""Read one eval entry of an evals.json into the settings the harness runs it with.

The entry's `withhold_files` list and its `harness` object are the data the harness
reads; README.md beside this file describes every field. Stdlib only.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

ARMS = ("with_skill", "baseline")

DEFAULT_ALLOWED_TOOLS = ("Read", "Glob", "Grep", "Bash", "Write", "Edit")
DEFAULT_DENIED_TOOLS = (
    "Agent", "Task", "Skill", "WebFetch", "WebSearch",
    "Bash(gh:*)",
    "Bash(git fetch:*)", "Bash(git pull:*)", "Bash(git push:*)", "Bash(git clone:*)", "Bash(git ls-remote:*)",
    "Bash(curl:*)", "Bash(wget:*)",
    "Bash(bazel:*)", "Bash(bazelisk:*)",
)

HARNESS_KEYS = {
    "prompt", "skill_note", "model", "skills", "working_copy", "fixture_subdir", "delete_text", "reduce_screen_maps",
    "setup_notes", "allowed_tools", "denied_tools", "scorer", "copy_agent",
}

# The agent types Claude Code ships; an eval that declares a copy agent denies each by name.
BUILTIN_AGENTS = ("claude", "Explore", "general-purpose", "Plan", "web-fetch", "statusline-setup")


class SpecError(ValueError):
    """The eval entry cannot drive a run as written."""


@dataclass
class Scorer:
    script: str
    args: list[str]
    metrics: dict[str, str] = field(default_factory=dict)


@dataclass
class EvalSpec:
    eval_id: str
    name: str
    skill: str
    prompt: str
    skill_note: str
    skills: list[str]
    working_copy: str
    model: str | None
    commit: str | None
    fixture_subdir: str
    skill_withholds: list[str]
    removals: list[str]
    delete_text: list[dict]
    reduce_screen_maps: list[dict]
    setup_notes: list[str]
    allowed_tools: list[str]
    denied_tools: list[str]
    scorer: Scorer | None
    owner_answers: str | None
    copy_agent: dict | None = None
    prompt_from_harness: bool = False

    @property
    def tool_names(self) -> list[str]:
        """The bare names of the allowed tools, plus Agent when the eval declares a copy agent."""
        names = [t.split("(", 1)[0] for t in self.allowed_tools]
        if self.copy_agent and "Agent" not in names:
            names.append("Agent")
        return list(dict.fromkeys(names))


def _strings(value, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise SpecError(f"{where}: expected a list of non-empty strings")
    return list(value)


def _relative(path: str, where: str) -> str:
    norm = path.replace("\\", "/")
    if norm.startswith("/") or ":" in norm or ".." in norm.split("/"):
        raise SpecError(f"{where}: {path!r} must be a relative path without `..`")
    return norm


def parse_eval(document: dict, eval_id: str | int) -> EvalSpec:
    """Build the spec of the eval whose `id` equals eval_id, as text."""
    entries = [e for e in document.get("evals", []) if str(e.get("id")) == str(eval_id)]
    if len(entries) != 1:
        raise SpecError(f"eval {eval_id}: {len(entries)} entries carry that id")
    entry = entries[0]
    where = f"eval {eval_id}"
    harness = entry.get("harness")
    if not isinstance(harness, dict):
        raise SpecError(f"{where}: no `harness` object, so the harness cannot run it")
    unknown = sorted(set(harness) - HARNESS_KEYS)
    if unknown:
        raise SpecError(f"{where}: unknown harness field(s) {', '.join(unknown)}")
    skill = document.get("skill_name")
    if not isinstance(skill, str) or not skill:
        raise SpecError("the file names no `skill_name`")
    skills = _strings(harness.get("skills", [skill]), f"{where}: harness.skills")
    if skill not in skills:
        raise SpecError(f"{where}: harness.skills leaves out the skill under test, {skill}")
    prompt = harness.get("prompt", entry.get("prompt"))
    if not isinstance(prompt, str) or not prompt.strip():
        raise SpecError(f"{where}: no prompt")

    skill_withholds, removals = [], []
    for item in _strings(entry.get("withhold_files", []), f"{where}: withhold_files"):
        item = _relative(item, f"{where}: withhold_files")
        (skill_withholds if item.startswith("skills/") else removals).append(item)

    delete_text = []
    for i, d in enumerate(harness.get("delete_text", [])):
        at = f"{where}: harness.delete_text[{i}]"
        if not isinstance(d, dict) or set(d) - {"file", "text", "count", "through"}:
            raise SpecError(f"{at}: expected an object with file, text and, optionally, count and through")
        if "through" in d and (not isinstance(d["through"], str) or not d["through"]):
            raise SpecError(f"{at}: `through` must be a non-empty string")
        if not isinstance(d.get("text"), str) or not d["text"]:
            raise SpecError(f"{at}: `text` must be a non-empty string")
        count = d.get("count", 1)
        if not isinstance(count, int) or count < 1:
            raise SpecError(f"{at}: `count` must be a positive integer")
        delete_text.append({"file": _relative(str(d.get("file", "")), at), "text": d["text"], "count": count, "through": d.get("through", "")})

    reductions = []
    for i, r in enumerate(harness.get("reduce_screen_maps", [])):
        at = f"{where}: harness.reduce_screen_maps[{i}]"
        if not isinstance(r, dict) or set(r) - {"dir", "keep", "placeholder"}:
            raise SpecError(f"{at}: expected an object with dir and, optionally, keep and placeholder")
        reductions.append({
            "dir": _relative(str(r.get("dir", "")), at),
            "keep": _strings(r.get("keep", ["README.md"]), f"{at}.keep"),
            "placeholder": str(r.get("placeholder", "Region.")),
        })

    scorer = None
    if "scorer" in harness:
        s = harness["scorer"]
        at = f"{where}: harness.scorer"
        if not isinstance(s, dict) or set(s) - {"script", "args", "metrics"}:
            raise SpecError(f"{at}: expected an object with script, args and, optionally, metrics")
        metrics = s.get("metrics", {})
        if not isinstance(metrics, dict) or not all(isinstance(v, str) for v in metrics.values()):
            raise SpecError(f"{at}.metrics: expected an object of name to dotted path")
        scorer = Scorer(_relative(str(s.get("script", "")), at), _strings(s.get("args", []), f"{at}.args"), dict(metrics))

    copy_agent = None
    if "copy_agent" in harness:
        c = harness["copy_agent"]
        at = f"{where}: harness.copy_agent"
        if not isinstance(c, dict) or set(c) != {"name", "model", "description", "prompt"} or not all(isinstance(v, str) and v for v in c.values()):
            raise SpecError(f"{at}: expected an object with the non-empty strings name, model, description and prompt")
        if c["name"] in BUILTIN_AGENTS:
            raise SpecError(f"{at}: {c['name']} is a built-in agent type")
        copy_agent = dict(c)

    fixture = entry.get("fixture") if isinstance(entry.get("fixture"), dict) else {}
    subdir = harness.get("fixture_subdir", "")
    return EvalSpec(
        eval_id=str(entry["id"]),
        name=str(entry.get("name", "")),
        skill=skill,
        prompt=prompt.strip(),
        skill_note=str(harness.get("skill_note", "")).strip(),
        skills=skills,
        working_copy=_relative(str(harness.get("working_copy", "repo")), f"{where}: harness.working_copy"),
        model=harness.get("model"),
        commit=fixture.get("commit"),
        fixture_subdir=_relative(subdir, f"{where}: harness.fixture_subdir").strip("/") if subdir else "",
        skill_withholds=skill_withholds,
        removals=removals,
        delete_text=delete_text,
        reduce_screen_maps=reductions,
        setup_notes=_strings(harness.get("setup_notes", []), f"{where}: harness.setup_notes"),
        allowed_tools=_strings(harness.get("allowed_tools", list(DEFAULT_ALLOWED_TOOLS)), f"{where}: harness.allowed_tools"),
        denied_tools=_strings(harness.get("denied_tools", list(DEFAULT_DENIED_TOOLS)), f"{where}: harness.denied_tools"),
        scorer=scorer,
        owner_answers=_relative(entry["owner_answers"], f"{where}: owner_answers") if entry.get("owner_answers") else None,
        copy_agent=copy_agent,
        prompt_from_harness="prompt" in harness,
    )


def load_eval(evals_json: str, eval_id: str | int) -> EvalSpec:
    with open(evals_json, encoding="utf-8-sig") as fh:
        try:
            document = json.load(fh)
        except ValueError as e:
            raise SpecError(f"{evals_json}: not JSON ({e})") from e
    try:
        return parse_eval(document, eval_id)
    except SpecError as e:
        raise SpecError(f"{os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(evals_json))))}: {e}") from e
