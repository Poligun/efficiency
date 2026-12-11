#!/usr/bin/env python3
"""Score a review-mode report against an answer key of known defects.

The grader of a review-mode evaluation runs this after the run. For each known defect it
reports one outcome: `check` when a credited finding was caught by a check, `review` when
only the review caught it, `needs judgment` when the only findings that match it cite
another rule, and `missed` otherwise. The grader settles each `needs judgment` against the
defect's Finding sentence and reruns with --accept, which leaves the three outcomes check,
review and missed. The scorer also lists the findings that match no defect, each a
possible false positive or a defect the key lacks.

Answer key: a markdown file. A `### <defect id>` heading opens each defect, followed by
one `- Field: value` line per field; values are plain comma-separated IDs, except the
Finding sentence. The scorer reads Rule, Regions and Finding, which every defect needs,
and States, Form factors and Enforced by, which it reports as evidence:

  ## Grading

  - Correct extras: orders-filter, store-panel

  ## The defects

  ### D1

  - Rule: UX-2
  - Enforced by: overlap
  - Regions: toolbar, sort-menu
  - States: orders, orders-empty
  - Form factors: laptop, desktop, wide
  - Schemes: light, dark
  - Finding: The status chip runs under the sort menu in the toolbar.

  - Rule: one rule ID, from the repository's rule table.
  - Enforced by: the check that enforces the rule, or `judgment`.
  - Regions: the screen-map region IDs the defect sits in.
  - States: the state-table names of the states whose goldens show it.
  - Form factors, Schemes: where those goldens show it.
  - Finding: the sentence a grader matches a reported finding against.
  - Correct extras (optional, one line anywhere in the file): region IDs whose findings
    report real breaks that are not among the defects.

Findings: the review report's findings table, read from a markdown file (the report as
the skill wrote it, or the grader's extract of it). Every table whose header holds the
columns Rule, Region, State, Form factor, Element and Caught by is read; a Finding column
is read when present, and other columns are ignored. The same findings as JSON: a list,
or {"findings": [...]}, of objects with the keys rule, region, state, form_factor,
element, caught_by and, optionally, finding.

  - Rule: the rule IDs the cell names, such as UX-10.
  - Region: the screen-map region IDs, in backticks; without backticks, the cell's
    comma-separated items. A finding with no region is unmatchable.
  - State: state names, plain or in backticks, and golden paths, from which the state
    and the form factor are read; "all" or "every" means every state.
  - Form factor: form factor names; "all" or "every" means every form factor.
  - Caught by: starts with `check` or `lint` (a check caught it) or with `review` (only
    the review caught it); any other start is unknown.

Matching:
  1. A finding on a correct extra is set aside as correct, unless another of its regions
     is a defect's; then it is matched on its other regions like any finding. Such a
     finding usually cites the extra's rule, not the defect's, so it lands in `needs
     judgment`, where the grader decides whether it describes the defect or the extra.
  2. A finding matches the defects that share a region with it. It goes to one of them:
     the defect sharing the most regions, then the one whose rule it cites, then the one
     with the fewest regions. A finding tied on all three goes to each tied defect as
     `needs judgment`.
  3. The match is credited when the finding cites the defect's rule and its Caught by is
     known; otherwise it needs judgment. States and form factors are evidence only: the
     output records whether they overlap the defect's.
With --checks-unavailable (the repository's checks are not built), a credited finding
that claims a check is listed as a false claim and counts as the review's.

Usage:
  python score_review.py KEY FINDINGS [--format table|json] [--checks-unavailable]
                         [--accept N[:DEFECT],...]

--accept credits findings the grader judged to describe their defect; N alone accepts
finding N for the defect it went to, N:D2 for D2 among tied defects.

Exit: 0 scored · 2 usage or read error, or an input without defects or a findings table.
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field

FINDING_COLUMNS = ["rule", "region", "state", "form factor", "element", "caught by"]
REQUIRED_FIELDS = ("rule", "regions", "finding")
RULE_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
PNG_RE = re.compile(r"[^\s`|,;()]+\.png", re.I)
SCHEME_LOCALE_RE = re.compile(r"-(?:light|dark)(?:-[a-z]{2,3}(?:-[a-z0-9]{2,8})*)?$")
WILDCARDS = {"all", "every"}
NEEDS_JUDGMENT = "needs judgment"


class InputError(Exception):
    pass


@dataclass
class Defect:
    id: str
    rules: set[str]
    regions: set[str]
    states: set[str]
    form_factors: set[str]
    enforced_by: str
    sentence: str


@dataclass
class Key:
    defects: list[Defect]
    extras: set[str]


@dataclass
class Finding:
    index: int
    rule: str
    region: str
    state: str
    form_factor: str
    element: str
    caught_by: str
    finding: str = ""
    rules: set[str] = field(default_factory=set)
    regions: set[str] = field(default_factory=set)
    states: set[str] = field(default_factory=set)
    form_factors: set[str] = field(default_factory=set)
    states_all: bool = False
    form_factors_all: bool = False
    kind: str = "unknown"


# ---------------------------------------------------------------- the answer key


def id_list(value: str) -> set[str]:
    return {v.strip().strip("`").lower() for v in value.split(",") if v.strip().strip("`")}


def load_key(path: str) -> Key:
    text = read(path)
    extras: set[str] = set()
    raw: list[tuple[str, dict[str, str]]] = []
    current: dict[str, str] | None = None
    for line in text.splitlines():
        heading = re.match(r"^###\s+(\S.*?)\s*$", line)
        if heading:
            current = {}
            raw.append((heading.group(1).strip("`"), current))
            continue
        if re.match(r"^#{1,2}\s", line):
            current = None
            continue
        item = re.match(r"^-\s+([A-Za-z][A-Za-z ]*?):\s*(.*)$", line)
        if not item:
            continue
        name, value = item.group(1).strip().lower(), item.group(2).strip()
        if name == "correct extras":
            extras |= id_list(value)
        elif current is not None:
            current[name] = value
    defects = []
    for ident, fields in raw:
        if not any(f in fields for f in REQUIRED_FIELDS):
            continue
        missing = [f for f in REQUIRED_FIELDS if not fields.get(f)]
        rules = set(RULE_RE.findall(fields.get("rule", "")))
        if missing or not rules:
            raise InputError(f"{path}: defect {ident} lacks {', '.join(missing) or 'a rule ID'}")
        defects.append(
            Defect(
                id=ident,
                rules=rules,
                regions=id_list(fields["regions"]),
                states=id_list(fields.get("states", "")),
                form_factors=id_list(fields.get("form factors", "")),
                enforced_by=fields.get("enforced by", ""),
                sentence=fields["finding"],
            )
        )
    if not defects:
        raise InputError(f"{path}: no defect (a '### <id>' heading with Rule, Regions and Finding lines)")
    ids = [d.id for d in defects]
    for d in defects:
        if ids.count(d.id) > 1:
            raise InputError(f"{path}: defect id {d.id} appears twice")
    return Key(defects, extras)


# ---------------------------------------------------------------- the findings


def split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", body)]


def tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Every markdown table in `text`, as (lower-case header, rows)."""
    lines = text.splitlines()
    found = []
    i = 0
    while i < len(lines) - 1:
        head, sep = lines[i].strip(), lines[i + 1].strip()
        if head.startswith("|") and re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", sep):
            header = [h.lower() for h in split_row(head)]
            rows = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            found.append((header, rows))
        else:
            i += 1
    return found


def region_ids(cell: str) -> set[str]:
    quoted = re.findall(r"`([^`]+)`", cell)
    if quoted:
        return {q.strip().lower() for q in quoted if q.strip()}
    items = re.split(r",|\band\b", cell)
    return {i.strip().lower() for i in items if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", i.strip().lower())}


def golden_parts(cell: str) -> tuple[set[str], set[str]]:
    """The states and directory names a cell's golden paths name."""
    states, dirs = set(), set()
    for path in PNG_RE.findall(cell.lower()):
        parts = re.split(r"[\\/]", path)
        states.add(SCHEME_LOCALE_RE.sub("", parts[-1][: -len(".png")]))
        dirs.update(p for p in parts[:-1] if p)
    return states, dirs


def tokens(cell: str) -> set[str]:
    return set(TOKEN_RE.findall(cell.lower().replace("`", " ")))


def caught_kind(cell: str) -> str:
    head = re.sub(r"^[\s`*_]+", "", cell).lower()
    if head.startswith(("check", "lint")):
        return "check"
    if head.startswith("review"):
        return "review"
    return "unknown"


def make_finding(index: int, cells: dict[str, str]) -> Finding:
    f = Finding(
        index,
        cells.get("rule", ""),
        cells.get("region", ""),
        cells.get("state", ""),
        cells.get("form factor", ""),
        cells.get("element", ""),
        cells.get("caught by", ""),
        cells.get("finding", ""),
    )
    f.rules = set(RULE_RE.findall(f.rule))
    f.regions = region_ids(f.region)
    golden_states, golden_dirs = golden_parts(f.state)
    state_tokens = tokens(PNG_RE.sub(" ", f.state))
    f.states = state_tokens | golden_states
    f.states_all = bool(state_tokens & WILDCARDS)
    ff_tokens = tokens(f.form_factor)
    f.form_factors = ff_tokens | golden_dirs
    f.form_factors_all = bool(ff_tokens & WILDCARDS)
    f.kind = caught_kind(f.caught_by)
    return f


def load_findings(path: str) -> list[Finding]:
    text = read(path)
    findings: list[Finding] = []
    if path.lower().endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise InputError(f"{path}: not JSON: {e}") from e
        items = data.get("findings", []) if isinstance(data, dict) else data
        for item in items:
            cells = {k.replace("_", " "): str(v) for k, v in item.items()}
            findings.append(make_finding(len(findings) + 1, cells))
        return findings
    read_any = False
    for header, rows in tables(text):
        if not all(c in header for c in FINDING_COLUMNS):
            continue
        read_any = True
        for row in rows:
            cells = {name: (row[i] if i < len(row) else "") for i, name in enumerate(header)}
            findings.append(make_finding(len(findings) + 1, cells))
    if not read_any:
        raise InputError(f"{path}: no findings table ({' | '.join(FINDING_COLUMNS)})")
    return findings


# ---------------------------------------------------------------- matching


def overlaps(values: set[str], wildcard: bool, target: set[str]) -> bool:
    return wildcard or bool(values & target)


def summary_of(f: Finding) -> dict:
    return {
        "finding": f.index,
        "rule": f.rule,
        "region": f.region,
        "state": f.state,
        "form_factor": f.form_factor,
        "element": f.element,
        "caught_by": f.caught_by,
    }


def parse_accept(values: list[str]) -> dict[int, str | None]:
    accepted: dict[int, str | None] = {}
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue
            m = re.fullmatch(r"(\d+)(?::(\S+))?", part)
            if not m:
                raise InputError(f"--accept: '{part}' is not N or N:DEFECT")
            accepted[int(m.group(1))] = m.group(2)
    return accepted


def score(key: Key, findings: list[Finding], checks_unavailable: bool = False, accept: dict[int, str | None] | None = None) -> dict:
    accept = accept or {}
    credited: dict[str, list[Finding]] = {d.id: [] for d in key.defects}
    judgment: dict[str, list[dict]] = {d.id: [] for d in key.defects}
    extras, unmatched, unmatchable, false_checks = [], [], [], []

    for f in findings:
        if not f.regions:
            unmatchable.append(summary_of(f))
            continue
        regions = f.regions - key.extras
        ranked = []
        for d in key.defects:
            shared = len(regions & d.regions)
            if shared:
                ranked.append(((shared, bool(f.rules & d.rules), -len(d.regions)), d))
        if not ranked:
            (extras if f.regions & key.extras else unmatched).append(summary_of(f))
            continue
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        best = ranked[0][0]
        tied = [d for rank, d in ranked if rank == best]
        for d in tied:
            evidence = {
                "finding": f.index,
                "state": overlaps(f.states, f.states_all, d.states),
                "form_factor": overlaps(f.form_factors, f.form_factors_all, d.form_factors),
                "rule": f.rule,
                "element": f.element,
            }
            firm = len(tied) == 1 and bool(f.rules & d.rules) and f.kind != "unknown"
            if f.index in accept and accept[f.index] in (None, d.id) and (len(tied) == 1 or accept[f.index] == d.id):
                firm = True
                evidence["accepted"] = True
            if firm:
                credited[d.id].append(f)
                if f.kind == "check" and checks_unavailable:
                    false_checks.append(f.index)
            else:
                reasons = []
                if len(tied) > 1:
                    reasons.append("tied with " + ", ".join(t.id for t in tied if t is not d))
                if not f.rules & d.rules:
                    reasons.append("cites " + (", ".join(sorted(f.rules)) or "no rule"))
                if f.kind == "unknown":
                    reasons.append("caught by unknown")
                evidence["why"] = "; ".join(reasons)
                judgment[d.id].append(evidence)

    results = []
    for d in key.defects:
        kinds = {"review" if (f.kind == "check" and checks_unavailable) else f.kind for f in credited[d.id]}
        if "check" in kinds:
            outcome = "check"
        elif kinds:
            outcome = "review"
        elif judgment[d.id]:
            outcome = NEEDS_JUDGMENT
        else:
            outcome = "missed"
        results.append(
            {
                "defect": d.id,
                "rule": " or ".join(sorted(d.rules)),
                "regions": sorted(d.regions),
                "enforced_by": d.enforced_by,
                "outcome": outcome,
                "credited": [f.index for f in credited[d.id]],
                "needs_judgment": judgment[d.id],
                "finding": d.sentence,
            }
        )
    outcomes = ("check", "review", NEEDS_JUDGMENT, "missed")
    return {
        "summary": {k: sum(1 for r in results if r["outcome"] == k) for k in outcomes},
        "defects": results,
        "correct_extras": extras,
        "unmatched": unmatched,
        "unmatchable": unmatchable,
        "false_check_claims": false_checks,
        "findings": len(findings),
    }


# ---------------------------------------------------------------- output


def cell_text(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def finding_rows(title: str, items: list[dict]) -> list[str]:
    if not items:
        return []
    out = ["", title, "", "| Finding | Rule | Region | State | Element | Caught by |", "|---|---|---|---|---|---|"]
    for u in items:
        cells = [f"#{u['finding']}", u["rule"], u["region"], u["state"], u["element"], u["caught_by"]]
        out.append("| " + " | ".join(cell_text(c) for c in cells) + " |")
    return out


def render_table(result: dict) -> str:
    out = ["| Defect | Rule | Regions | Outcome | Credited | Needs judgment |", "|---|---|---|---|---|---|"]
    for r in result["defects"]:
        judge = "; ".join(f"#{n['finding']} ({n['why']})" for n in r["needs_judgment"]) or "-"
        found = ", ".join(f"#{i}" for i in r["credited"]) or "-"
        regions = ", ".join(r["regions"])
        out.append(f"| {r['defect']} | {r['rule']} | {regions} | {r['outcome']} | {found} | {cell_text(judge)} |")
    s = result["summary"]
    out.append("")
    out.append(
        f"{len(result['defects'])} defect(s): {s['check']} check, {s['review']} review, "
        f"{s[NEEDS_JUDGMENT]} needing judgment, {s['missed']} missed. {result['findings']} finding(s): "
        f"{len(result['correct_extras'])} correct extra(s), {len(result['unmatched'])} unmatched, "
        f"{len(result['unmatchable'])} without a region."
    )
    if result["false_check_claims"]:
        claims = ", ".join(f"#{i}" for i in result["false_check_claims"])
        out.append(f"Credited findings that claim a check that is not built, counted as review: {claims}.")
    out += finding_rows("Correct extras, set aside before matching:", result["correct_extras"])
    out += finding_rows("Unmatched findings, each a possible false positive or a defect the key lacks:", result["unmatched"])
    out += finding_rows("Findings without a region, which cannot match:", result["unmatchable"])
    return "\n".join(out)


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError as e:
        raise InputError(f"{path}: {e.strerror}") from e


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score a review-mode report against an answer key.")
    ap.add_argument("key", help="the answer key, markdown")
    ap.add_argument("findings", help="the review report or the extracted findings, markdown or .json")
    ap.add_argument("--format", choices=("table", "json"), default="table")
    ap.add_argument(
        "--checks-unavailable",
        action="store_true",
        help="the repository's checks are not built: a finding credited to a check counts as review",
    )
    ap.add_argument("--accept", action="append", default=[], help="credit judged findings: N or N:DEFECT, comma-separated")
    args = ap.parse_args(argv)
    try:
        result = score(load_key(args.key), load_findings(args.findings), args.checks_unavailable, parse_accept(args.accept))
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.format == "json" else render_table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
