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
columns Rule, Region, State, Form factor, Element and Caught by is read; the Scheme and
Finding columns are read when present, and other columns are ignored. The same findings
as JSON: an object {"findings": [...]} or a bare list, of objects with the keys rule,
region, state, form_factor, element, caught_by and, optionally, scheme and finding; a
value may be a string or a list of strings.

  - Rule: the rule IDs the cell names, such as UX-10. A cell that starts with `none`,
    `n/a`, `no rule` or a dash, or that holds one of them as an item between commas,
    reports an observation that no rule names: it cites no rule, whatever else it
    holds, so it matches a defect through its regions, is never preferred to another
    match by its rule, and is credited only when the grader accepts it. The output lists
    under `no_rule` every finding that cites no rule: such a cell, an empty cell and a
    cell without a rule ID.
  - Region: the screen-map region IDs, in backticks; without backticks, the cell's
    items, separated by commas or by " and ". A finding with no region is unmatchable.
  - State: state names, plain or in backticks, and golden paths, from which the state
    and the form factor are read; "all" or "every" means every state.
  - Form factor: form factor names; "all" or "every" means every form factor.
  - Scheme: colour scheme names, such as light and dark; "all" or "both" means every
    scheme. Golden paths in the State cell add their scheme.
  - Caught by: starts with `check` or `lint` and the check's name, such as check
    `overlap` (a check caught it), or with `review` (only the review caught it); any other
    start is unknown.

Matching:
  1. A finding on a correct extra is set aside as correct, unless another of its regions
     is a defect's; then it is matched on its other regions like any finding. Such a
     finding usually cites the extra's rule, not the defect's, so it lands in `needs
     judgment`, where the grader decides whether it describes the defect or the extra.
  2. A finding matches the defects that share a region with it. With --screen-map, a
     finding's region also matches each of its ancestors in the screen map, so a finding
     on a row matches a defect on the list that holds the row. The finding goes to one of
     the defects it matches: the defect sharing the most regions, exact regions first, so
     the count of exact regions decides before the count that includes ancestors, and a
     finding on a row goes to a defect that names the row over one that names its list;
     then the one whose rule it cites; then the one with the fewest regions. A finding
     tied on all of these goes to each tied defect as `needs judgment`.
  3. The match is credited when the finding cites the defect's rule and its Caught by is
     known; otherwise it needs judgment. States, form factors and schemes are evidence
     only: the output records whether they overlap the defect's.
  The ranking in step 2 refines the key format's "the defect whose regions fit the
  finding's most closely": closeness is the count of shared regions first. Without
  --screen-map, no match goes through an ancestor, and the exact count equals the shared
  count.

Screen maps (--screen-map FILE or DIR, repeatable): the repository's screen maps in the
product-manager skill's format, one region per line inside a fenced `text` block, as
`<region-id> | <parent-id> | <scope> | <source> | <description>[ | <rules>]`, with `-` as
the root's parent. A directory contributes every `.md` file in it except README.md. The
scorer reads only the region and the parent of each line and skips comment lines; a
region that two maps list under different parents takes the ancestors of both.
With --checks NAME,... (the checks the pinned commit has, by the names its seam gives
them), a credited finding whose Caught by claims any other check, or names none, is listed
as a false claim and counts as the review's. --checks-unavailable (the repository's checks
are not built) treats every check claim so. Without either option, every check claim
stands; the grader then verifies each against the check output.

Judgment: the grader settles each `needs judgment` entry against the defect's Finding
sentence. --accept N credits finding N to the one defect it awaits judgment for, and
--accept N:D2 to D2 when it awaits several. An accept closes all of the finding's
entries, so the finding leaves every other defect's judgment list, and a later --reject
of one of them names no open entry and exits 2. --reject N or N:D2 removes the entry.
Once a finding has no entry left in its tier, the scorer offers it to its next-ranked
match, in the order of matching step 2 and without the defects already rejected for it:
that match is credited when it is the only one in its tier and the finding cites its
rule, as in step 3, and otherwise opens new `needs judgment` entries, marked as coming after the
rejection. A finding falls through each rejected match in turn and joins the unmatched
findings only when no match remains. Rejections apply in the order given, while accepts
wait: every --accept applies before any --reject, except one that names an entry a later
rejection opens, which applies once that entry is open. An accept for a finding that is
also rejected must name its defect, as --accept N:D, because a bare N would close the
finding before its rejections apply. An accept cannot name an entry that only --settled
would open, since accepts and rejections all apply before --settled starts. --settled rejects every entry still open, lets
each finding fall to its next match, and repeats until no entry is open, so each defect
reads check, review or missed; it reaches the state that rejecting each open entry by
hand reaches. An index or defect that names no open entry, once every rejection has
applied, is an error; defect IDs compare case-insensitively.

Usage:
  python score_review.py KEY FINDINGS [--format table|json]
                         [--checks NAME,... | --checks-unavailable]
                         [--accept N[:DEFECT],...] [--reject N[:DEFECT],...] [--settled]
                         [--screen-map FILE_OR_DIR ...]

Exit: 0 scored · 2 usage or read error, an input without defects or a findings table,
or an --accept or --reject that names no open entry.
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field

FINDING_COLUMNS = ["rule", "region", "state", "form factor", "element", "caught by"]
REQUIRED_FIELDS = ("rule", "regions", "finding")
RULE_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
NO_RULE_RE = re.compile(r"^[\s`*_]*(?:none\b|n/a\b|no rule\b|[-\u2013\u2014](?=$|[\s`*_(]))", re.I)
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
CHECK_NAME_RE = re.compile(r"^(?:check|lint)s?\b[\s:`'\"*_]*([a-z0-9][a-z0-9_-]*)")
PNG_RE = re.compile(r"[^\s`|,;()]+\.png", re.I)
SCHEME_LOCALE_RE = re.compile(r"-(?:light|dark)(?:-[a-z]{2,3}(?:-[a-z0-9]{2,8})*)?$")
WILDCARDS = {"all", "every"}
SCHEME_WILDCARDS = {"all", "every", "both"}
SCHEMES = {"light", "dark"}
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
    schemes: set[str]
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
    scheme: str = ""
    rules: set[str] = field(default_factory=set)
    regions: set[str] = field(default_factory=set)
    states: set[str] = field(default_factory=set)
    form_factors: set[str] = field(default_factory=set)
    states_all: bool = False
    form_factors_all: bool = False
    schemes: set[str] = field(default_factory=set)
    schemes_all: bool = False
    kind: str = "unknown"
    check: str = ""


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
                schemes=id_list(fields.get("schemes", "")),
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
    items = re.split(r",| and ", cell)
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


def check_name(cell: str) -> str:
    """The check a Caught by cell that starts with `check` or `lint` names, or ''."""
    m = CHECK_NAME_RE.match(re.sub(r"^[\s`*_]+", "", cell).lower())
    return m.group(1) if m else ""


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
        cells.get("scheme", ""),
    )
    no_rule = any(NO_RULE_RE.match(item) for item in f.rule.split(","))
    f.rules = set() if no_rule else set(RULE_RE.findall(f.rule))
    f.regions = region_ids(f.region)
    golden_states, golden_dirs = golden_parts(f.state)
    state_tokens = tokens(PNG_RE.sub(" ", f.state))
    f.states = state_tokens | golden_states
    f.states_all = bool(state_tokens & WILDCARDS)
    ff_tokens = tokens(f.form_factor)
    f.form_factors = ff_tokens | golden_dirs
    f.form_factors_all = bool(ff_tokens & WILDCARDS)
    scheme_tokens = tokens(f.scheme)
    golden_schemes = set(re.findall(r"-(light|dark)(?=-|\.png)", f.state.lower()))
    f.schemes = (scheme_tokens | state_tokens | golden_dirs | golden_schemes) & SCHEMES
    f.schemes_all = bool(scheme_tokens & SCHEME_WILDCARDS)
    f.kind = caught_kind(f.caught_by)
    f.check = check_name(f.caught_by) if f.kind == "check" else ""
    return f


def load_findings(path: str) -> list[Finding]:
    text = read(path)
    findings: list[Finding] = []
    if path.lower().endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise InputError(f"{path}: not JSON: {e}") from e
        items = data.get("findings") if isinstance(data, dict) else data
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise InputError(f'{path}: JSON findings must be {{"findings": [objects]}} or a list of objects')
        for item in items:
            cells = {}
            for k, v in item.items():
                if isinstance(v, list):
                    v = ", ".join(f"`{x}`" if k == "region" else str(x) for x in v)
                cells[k.replace("_", " ")] = str(v)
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


# ---------------------------------------------------------------- screen maps

FENCE_RE = re.compile(r"^\s*(```+|~~~+)\s*(\S*)")


def parse_screen_map(text: str) -> dict[str, set[str]]:
    """Each region of the map's fenced `text` block, mapped to its parents (none for the root)."""
    parents: dict[str, set[str]] = {}
    fence, info = None, ""
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m and fence is None:
            fence, info = m.group(1), m.group(2).lower()
            continue
        if m and fence is not None and m.group(1).startswith(fence[0]) and len(m.group(1)) >= len(fence) and not m.group(2):
            fence = None
            continue
        if fence is None or info != "text" or not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = [f.strip().strip("`").lower() for f in line.split("|")]
        if len(fields) < 2 or not TOKEN_RE.fullmatch(fields[0]):
            continue
        parent = fields[1]
        parents.setdefault(fields[0], set())
        if parent != "-" and TOKEN_RE.fullmatch(parent):
            parents[fields[0]].add(parent)
    return parents


def load_screen_maps(paths: list[str]) -> dict[str, set[str]]:
    """The parents of every region in the maps at `paths`, each a map file or a directory of them."""
    parents: dict[str, set[str]] = {}
    for path in paths:
        if os.path.isdir(path):
            files = sorted(
                os.path.join(path, name)
                for name in os.listdir(path)
                if name.lower().endswith(".md") and name.lower() != "readme.md"
            )
            if not files:
                raise InputError(f"{path}: no screen map (.md) in the directory")
        else:
            files = [path]
        for name in files:
            regions = parse_screen_map(read(name))
            if not regions:
                raise InputError(f"{name}: no region line in a fenced 'text' block")
            for region, up in regions.items():
                parents.setdefault(region, set()).update(up)
    return parents


def ancestors_of(regions: set[str], parents: dict[str, set[str]]) -> set[str]:
    """Every ancestor of the regions in the map, the regions themselves left out unless one is another's ancestor."""
    found: set[str] = set()
    todo = [p for r in regions for p in parents.get(r, ())]
    while todo:
        region = todo.pop()
        if region in found:
            continue
        found.add(region)
        todo.extend(parents.get(region, ()))
    return found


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
        "scheme": f.scheme,
        "element": f.element,
        "caught_by": f.caught_by,
    }


def parse_decisions(values: list[str], option: str) -> list[tuple[int, str | None]]:
    decisions = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue
            m = re.fullmatch(r"(\d+)(?::(\S+))?", part)
            if not m:
                raise InputError(f"{option}: '{part}' is not N or N:DEFECT")
            decisions.append((int(m.group(1)), m.group(2)))
    return decisions


def score(
    key: Key,
    findings: list[Finding],
    checks_unavailable: bool = False,
    accept: list[tuple[int, str | None]] | None = None,
    reject: list[tuple[int, str | None]] | None = None,
    settled: bool = False,
    checks: set[str] | None = None,
    parents: dict[str, set[str]] | None = None,
) -> dict:
    by_index = {f.index: f for f in findings}
    defects = {d.id: d for d in key.defects}
    credited: dict[str, list[Finding]] = {d.id: [] for d in key.defects}
    open_entries: dict[int, dict[str, dict]] = {}  # finding -> defect id -> evidence
    accepted_for: dict[int, str] = {}
    rejected: dict[str, list[int]] = {d.id: [] for d in key.defects}
    extras, unmatched, unmatchable, false_checks = [], [], [], []

    def false_claim(f: Finding) -> bool:
        if f.kind != "check":
            return False
        return checks_unavailable or (checks is not None and f.check not in checks)

    def credit(d: Defect, f: Finding) -> None:
        credited[d.id].append(f)
        if false_claim(f):
            false_checks.append(f.index)

    ranking: dict[int, list[tuple[tuple, Defect]]] = {}  # finding -> its matches, best first
    through: dict[int, dict[str, list[str]]] = {}  # finding -> defect matched only through ancestors -> them
    excluded: dict[int, set[str]] = {}  # finding -> defects the grader rejected it for

    def place(f: Finding) -> None:
        """Credit the finding to its best remaining match, or open judgment entries for its best tier, or leave it unmatched."""
        remaining = [(rank, d) for rank, d in ranking[f.index] if d.id not in excluded[f.index]]
        if not remaining:
            unmatched.append(summary_of(f))
            return
        best = remaining[0][0]
        tied = [d for rank, d in remaining if rank == best]
        if len(tied) == 1 and tied[0].rules & f.rules and f.kind != "unknown":
            credit(tied[0], f)
            return
        entries = {}
        for d in tied:
            reasons = []
            if excluded[f.index]:
                reasons.append("after rejection for " + ", ".join(sorted(excluded[f.index])))
            if d.id in through[f.index]:
                reasons.append("through ancestor " + ", ".join(through[f.index][d.id]))
            if len(tied) > 1:
                reasons.append("tied with " + ", ".join(t.id for t in tied if t is not d))
            if not f.rules & d.rules:
                reasons.append("cites " + (", ".join(sorted(f.rules)) or "no rule"))
            if f.kind == "unknown":
                reasons.append("caught by unknown")
            entries[d.id] = {
                "finding": f.index,
                "why": "; ".join(reasons),
                "state": overlaps(f.states, f.states_all, d.states),
                "form_factor": overlaps(f.form_factors, f.form_factors_all, d.form_factors),
                "scheme": overlaps(f.schemes, f.schemes_all, d.schemes) if d.schemes else None,
                "rule": f.rule,
                "element": f.element,
            }
        open_entries[f.index] = entries

    for f in findings:
        if not f.regions:
            unmatchable.append(summary_of(f))
            continue
        regions = f.regions - key.extras
        above = ancestors_of(regions, parents or {}) - regions
        ranked, via = [], {}
        for d in key.defects:
            exact = len(regions & d.regions)
            shared = exact + len(above & d.regions)
            if shared:
                ranked.append(((exact, shared, bool(f.rules & d.rules), -len(d.regions)), d))
                if not exact:
                    via[d.id] = sorted(above & d.regions)
        if not ranked:
            (extras if f.regions & key.extras else unmatched).append(summary_of(f))
            continue
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        ranking[f.index], through[f.index], excluded[f.index] = ranked, via, set()
        place(f)

    defect_ids = {d.id.lower(): d.id for d in key.defects}

    def resolve(index: int, defect: str | None, option: str) -> str:
        entries = open_entries.get(index)
        if not entries:
            raise InputError(f"{option} {index}: finding {index} awaits no judgment")
        if defect is None:
            if len(entries) != 1:
                raise InputError(f"{option} {index}: the finding awaits judgment for {', '.join(entries)}; name one")
            return next(iter(entries))
        ident = defect_ids.get(defect.lower())
        if ident not in entries:
            raise InputError(f"{option} {index}:{defect}: the finding awaits no judgment for that defect")
        return ident

    def reject_entry(index: int, ident: str) -> None:
        """Reject the finding for one defect; once its tier is empty, offer it to its next-ranked match."""
        rejected[ident].append(index)
        excluded[index].add(ident)
        del open_entries[index][ident]
        if not open_entries[index]:
            del open_entries[index]
            place(by_index[index])

    def apply_accepts(pending: list[tuple[int, str | None]], final: bool) -> list[tuple[int, str | None]]:
        """Apply each accept whose entry is open; return the rest, or fail on them once no rejection can open them."""
        waiting = []
        for index, defect in pending:
            entries = open_entries.get(index)
            known = defect is None or defect_ids.get(defect.lower()) in (entries or {})
            if not final and not known:
                waiting.append((index, defect))
                continue
            ident = resolve(index, defect, "--accept")
            credit(defects[ident], by_index[index])
            accepted_for[index] = ident
            del open_entries[index]
        return waiting

    rejected_findings = {index for index, _ in reject or []}
    for index, defect in accept or []:
        if defect is None and index in rejected_findings:
            raise InputError(f"--accept {index}: finding {index} is also rejected; name the defect, as {index}:D")
    # Accepts apply first; an accept that names an entry a rejection opens later applies once it is open.
    pending = apply_accepts(list(accept or []), final=False)
    for index, defect in reject or []:
        reject_entry(index, resolve(index, defect, "--reject"))
        pending = apply_accepts(pending, final=False)
    apply_accepts(pending, final=True)
    while settled and open_entries:
        # Each round rejects every open entry; a finding falls to its next match, which is
        # credited or opens new entries, until no entry is open.
        for index in sorted(open_entries):
            for ident in list(open_entries.get(index, {})):
                if index in open_entries:
                    reject_entry(index, ident)
    unmatched.sort(key=lambda u: u["finding"])

    results = []
    for d in key.defects:
        kinds = {"review" if false_claim(f) else f.kind for f in credited[d.id]}
        judgment = [entries[d.id] for _, entries in sorted(open_entries.items()) if d.id in entries]
        if "check" in kinds:
            outcome = "check"
        elif kinds:
            outcome = "review"
        elif judgment:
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
                "credited": sorted(f.index for f in credited[d.id]),
                "accepted": sorted(i for i, ident in accepted_for.items() if ident == d.id),
                "rejected": sorted(rejected[d.id]),
                "needs_judgment": judgment,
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
        "false_check_claims": sorted(false_checks),
        "no_rule": sorted(f.index for f in findings if not f.rules),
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
    if result["no_rule"]:
        out.append("Findings that cite no rule: " + ", ".join(f"#{i}" for i in result["no_rule"]) + ".")
    if result["false_check_claims"]:
        claims = ", ".join(f"#{i}" for i in result["false_check_claims"])
        out.append(f"Credited findings that claim a check the repository does not have, counted as review: {claims}.")
    out += finding_rows("Correct extras, set aside before matching:", result["correct_extras"])
    out += finding_rows("Unmatched findings, each a possible false positive or a defect the key lacks:", result["unmatched"])
    out += finding_rows("Findings without a region, which cannot match:", result["unmatchable"])
    return "\n".join(out)


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return fh.read()
    except OSError as e:
        raise InputError(f"{path}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise InputError(f"{path}: not UTF-8 text ({e.reason} at byte {e.start}); save it as UTF-8") from e


def check_names(value: str | None) -> set[str] | None:
    if value is None:
        return None
    return {name.strip().strip("`").lower() for name in value.split(",") if name.strip().strip("`")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score a review-mode report against an answer key.")
    ap.add_argument("key", help="the answer key, markdown")
    ap.add_argument("findings", help="the review report or the extracted findings, markdown or .json")
    ap.add_argument("--format", choices=("table", "json"), default="table")
    checks = ap.add_mutually_exclusive_group()
    checks.add_argument(
        "--checks",
        metavar="NAME,...",
        help="the checks the repository has: a credited finding that claims another check, or names none, counts as review",
    )
    checks.add_argument(
        "--checks-unavailable",
        action="store_true",
        help="the repository's checks are not built: a finding credited to a check counts as review",
    )
    ap.add_argument("--accept", action="append", default=[], help="credit judged findings: N or N:DEFECT, comma-separated")
    ap.add_argument("--reject", action="append", default=[], help="reject judged findings: N or N:DEFECT, comma-separated")
    ap.add_argument("--settled", action="store_true", help="reject every judgment entry still open")
    ap.add_argument(
        "--screen-map",
        action="append",
        default=[],
        metavar="FILE_OR_DIR",
        help="the repository's screen maps: a finding's region also matches each of its ancestors",
    )
    args = ap.parse_args(argv)
    # A redirected stdout on Windows defaults to the locale's code page, which cannot hold
    # every character a report quotes, such as a pseudo-locale's; the output is UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        result = score(
            load_key(args.key),
            load_findings(args.findings),
            args.checks_unavailable,
            parse_decisions(args.accept, "--accept"),
            parse_decisions(args.reject, "--reject"),
            args.settled,
            check_names(args.checks),
            load_screen_maps(args.screen_map) if args.screen_map else None,
        )
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.format == "json" else render_table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
