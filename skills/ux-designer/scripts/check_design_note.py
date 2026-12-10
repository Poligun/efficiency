#!/usr/bin/env python3
"""Check a design note's shape against references/design-note-template.md.

The ux-designer skill runs this before it asks the owner to review a design. The formats
are defined in references/design-note-template.md; this script is their executable form,
so a change to either changes the other.

Checks on a design note:
  - the title, the status line with the requirements path, and the opening paragraph
  - the nine sections, present and in order, none empty; only "Open questions" and
    "Owner's notes" may hold "None." alone
  - the structure pass precedes the states table and holds a table of regions, each with
    a scope and a change: new, stays, goes, or moves to `<region>`
  - per screen, a states table whose states are unique, of kind base or dialog, with form
    factors from the seam's "Form factors" line or the generic guideline file's set, and
    a fixture summary
  - a components table whose status is "exists" or starts with "missing"
  - placeholder ids of at least four camelCase segments whose last segment, the component
    kind, is a key of "kinds" in copy-scan.json and equals the Kind cell
  - one inventory row per state, against the budget row of the generic guideline file;
    a count over the budget needs a resolution starting "restructure:" or "waiver:"
  - a rule self-check that names UX-9, UX-10, UX-11 and UX-12, and M3-6 when the seam's
    design system is Material 3
  - every UX-<n> and M3-<n> cited is a rule heading in a guideline file
With --seam, also: every structure-pass scope is in the seam's vocabulary or "none", and
the requirements path exists under the repository root (the seam's directory's parent).

Usage:
  python check_design_note.py docs/design/41-export-queue/design-note.md --seam .claude/design.md
  python check_design_note.py NOTE                  (no seam: guideline form factors)

Exit: 0 clean (warnings may print) · 1 errors found · 2 usage or read error.
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), "references")
GENERIC = os.path.join(REFERENCES, "guidelines-generic.md")
MATERIAL3 = os.path.join(REFERENCES, "guidelines-material3.md")
COPY_SCAN = os.path.join(REFERENCES, "copy-scan.json")

SECTIONS = [
    "Structure pass",
    "Screens and states",
    "Interactions",
    "Components",
    "Copy placeholders",
    "Inventory estimate",
    "Rule self-check",
    "Open questions",
    "Owner's notes",
]
NONE_ALLOWED = {"Open questions", "Owner's notes"}
JUDGMENT_RULES = ("UX-9", "UX-10", "UX-11", "UX-12")
STATE_KINDS = ("base", "dialog")
NO_SCOPE = "none"

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)")
HEADING_RE = re.compile(r"^(#{1,6}) +(.*?)\s*$")
TITLE_RE = re.compile(r"^# Design note: \S")
STATUS_RE = re.compile(r"^Epic: \S.* · Requirements: `([^`]+)`$")
RULE_ID_RE = re.compile(r"\b((?:UX|M3)-\d+)\b")
RULE_HEADING_RE = re.compile(r"^### ((?:UX|M3)-\d+):")
REGION_RE = re.compile(r"^`([a-z0-9]+(?:-[a-z0-9]+)*)`$")
MOVE_RE = re.compile(r"^moves to `([a-z0-9]+(?:-[a-z0-9]+)*)`$")
STATE_ID_RE = re.compile(r"^`([a-z0-9]+(?:-[a-z0-9]+)*)`$")
PLACEHOLDER_RE = re.compile(r"^`([a-z][A-Za-z0-9]*(?:\.[a-z][A-Za-z0-9]*)+)`$")
SEAM_SCOPES_RE = re.compile(r"^- Scopes:(.*)$")
SEAM_FORM_FACTORS_RE = re.compile(r"^- Form factors:(.*)$")
SEAM_DESIGN_SYSTEM_RE = re.compile(r"^- Design system:(.*)$")

STRUCTURE_HEADER = ["Region", "Scope", "Change", "Reason"]
STATES_HEADER = ["State", "Kind", "Form factors", "Fixture"]
COMPONENTS_HEADER = ["Component", "Use", "Status"]
PLACEHOLDER_HEADER = ["Id", "Kind", "Context"]
INVENTORY_HEADER = ["State", "Budget", "Interactive elements", "Messages", "Words",
                    "Resolution"]
COUNT_COLUMNS = ("Interactive elements", "Messages", "Words")


@dataclass
class Finding:
    level: str  # "error" fails the check; "warning" is information
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.level}: {self.message}"


# ------------------------------------------------------------------ markdown


def outside_fences(text: str) -> list[tuple[int, str]]:
    """Numbered lines outside fenced code blocks."""
    out: list[tuple[int, str]] = []
    fence: str | None = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if fence is None:
            m = FENCE_OPEN_RE.match(line)
            if m:
                fence = m.group(1)
            else:
                out.append((number, line))
        elif re.match(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$",
                      line):
            fence = None
    return out


@dataclass
class Section:
    name: str
    line: int
    body: list[tuple[int, str]] = field(default_factory=list)


def split_sections(lines: list[tuple[int, str]], level: int):
    preamble: list[tuple[int, str]] = []
    sections: list[Section] = []
    for number, line in lines:
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == level:
            sections.append(Section(m.group(2), number))
        elif sections:
            sections[-1].body.append((number, line))
        else:
            preamble.append((number, line))
    return preamble, sections


def nonblank(body: list[tuple[int, str]]) -> list[tuple[int, str]]:
    return [(n, line) for n, line in body if line.strip()]


@dataclass
class Table:
    line: int
    header: list[str]
    rows: list[tuple[int, list[str]]]


def split_row(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def tables(body: list[tuple[int, str]]) -> list[Table]:
    found: list[Table] = []
    run: list[tuple[int, str]] = []
    for number, line in body + [(0, "")]:
        if line.lstrip().startswith("|"):
            run.append((number, line))
            continue
        if len(run) >= 2 and re.fullmatch(r"[\s|:-]+", run[1][1]):
            found.append(Table(run[0][0], split_row(run[0][1]),
                               [(n, split_row(text)) for n, text in run[2:]]))
        run = []
    return found


def find_table(body, header: list[str]) -> Table | None:
    for table in tables(body):
        if table.header == header:
            return table
    return None


# ---------------------------------------------------------- reference data


@dataclass
class References:
    rule_ids: set[str]
    form_factors: list[str]
    budgets: dict[str, tuple[int, int, int]]  # "page base" -> (interactive, messages, words)
    kinds: set[str]


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_references(generic: str, material3: str, copy_scan: str) -> References:
    rule_ids: set[str] = set()
    generic_text = read(generic)
    for text in (generic_text, read(material3)):
        for _, line in outside_fences(text):
            m = RULE_HEADING_RE.match(line)
            if m:
                rule_ids.add(m.group(1))
    lines = outside_fences(generic_text)
    _, sections = split_sections(lines, 2)
    form_factors: list[str] = []
    budgets: dict[str, tuple[int, int, int]] = {}
    for section in sections:
        if section.name == "Form factors":
            table = find_table(section.body, ["Form factor", "Viewport", "Width class",
                                              "Class range (dp)"])
            if table:
                form_factors = [row[0] for _, row in table.rows if row]
        if section.name == "Inventory budget":
            table = find_table(section.body, ["Surface", "State", "Interactive elements",
                                              "Messages", "Words"])
            if table:
                for _, row in table.rows:
                    budgets[f"{row[0]} {row[1]}"] = (int(row[2]), int(row[3]), int(row[4]))
    kinds = set(json.loads(read(copy_scan))["kinds"])
    return References(rule_ids, form_factors, budgets, kinds)


@dataclass
class Seam:
    path: str
    scopes: list[str] = field(default_factory=list)
    form_factors: list[str] = field(default_factory=list)
    material3: bool = False
    root: str = ""


def parse_seam(text: str, path: str) -> Seam:
    here = os.path.dirname(os.path.abspath(path))
    root = os.path.dirname(here) if os.path.basename(here) == ".claude" else here
    seam = Seam(path, root=root)
    for _, line in outside_fences(text):
        m = SEAM_SCOPES_RE.match(line)
        if m and not seam.scopes:
            seam.scopes = re.findall(r"`([^`]+)`", m.group(1))
        m = SEAM_FORM_FACTORS_RE.match(line)
        if m and not seam.form_factors:
            seam.form_factors = re.findall(r"`([^`]+)`", m.group(1))
        m = SEAM_DESIGN_SYSTEM_RE.match(line)
        if m and "Material 3" in m.group(1):
            seam.material3 = True
    return seam


# ------------------------------------------------------------------- checks


def check_note(text: str, path: str, refs: References, seam: Seam | None) -> list[Finding]:
    findings: list[Finding] = []

    def err(line: int, msg: str) -> None:
        findings.append(Finding("error", path, line, msg))

    def warn(line: int, msg: str) -> None:
        findings.append(Finding("warning", path, line, msg))

    lines = outside_fences(text)
    check_head(lines, err, seam)

    _, sections = split_sections(lines, 2)
    by_name: dict[str, Section] = {}
    for section in sections:
        if section.name not in SECTIONS:
            warn(section.line, f"section '{section.name}' is not in the template")
        elif section.name in by_name:
            err(section.line, f"section '{section.name}' appears twice")
        else:
            by_name[section.name] = section
    present = [s.name for s in sections if s.name in SECTIONS]
    for name in SECTIONS:
        if name not in by_name:
            err(1, f"missing section '## {name}'")
    expected = [name for name in SECTIONS if name in present]
    if present != expected and len(present) == len(set(present)):
        err(by_name[present[0]].line if present else 1,
            "sections are out of order; expected: " + ", ".join(SECTIONS))
    for name, section in by_name.items():
        body = nonblank(section.body)
        if not body:
            err(section.line, f"section '{name}' is empty")
        elif (len(body) == 1 and body[0][1].strip() == "None."
              and name not in NONE_ALLOWED):
            err(section.line, f"section '{name}' needs content, not 'None.'")

    if "Structure pass" in by_name:
        check_structure(by_name["Structure pass"], err, seam)
    states: dict[str, tuple[int, str]] = {}
    if "Screens and states" in by_name:
        states = check_states(by_name["Screens and states"], err, refs, seam)
    if "Components" in by_name:
        check_components(by_name["Components"], err)
    if "Copy placeholders" in by_name:
        check_placeholders(by_name["Copy placeholders"], err, refs)
    if "Inventory estimate" in by_name:
        check_inventory(by_name["Inventory estimate"], err, refs, states)
    if "Rule self-check" in by_name:
        section = by_name["Rule self-check"]
        cited = set(RULE_ID_RE.findall("\n".join(line for _, line in section.body)))
        required = list(JUDGMENT_RULES) + (["M3-6"] if seam and seam.material3 else [])
        for rule_id in required:
            if rule_id not in cited:
                err(section.line, f"the rule self-check does not cover {rule_id}")

    for number, line in lines:
        for rule_id in RULE_ID_RE.findall(line):
            if rule_id not in refs.rule_ids:
                err(number, f"{rule_id} is not a rule in the guideline files")
    return findings


def check_head(lines, err, seam: Seam | None) -> None:
    content = nonblank(lines)
    if not content or not TITLE_RE.match(content[0][1]):
        err(content[0][0] if content else 1,
            "the first line must be '# Design note: <epic title>'")
        return
    if len(content) < 2 or not STATUS_RE.match(content[1][1]):
        err(content[1][0] if len(content) > 1 else content[0][0],
            "the line after the title must be "
            "'Epic: <reference> · Requirements: `<path>`'")
    else:
        req = STATUS_RE.match(content[1][1]).group(1)
        if seam and seam.root and not os.path.isfile(os.path.join(seam.root, req)):
            err(content[1][0], f"the requirements file '{req}' does not exist under "
                               "the repository root")
    opening = [(n, line) for n, line in content[2:]]
    first_section = next((n for n, line in opening if line.startswith("## ")), None)
    prose = [line for n, line in opening
             if (first_section is None or n < first_section)]
    if not prose:
        err(content[0][0], "an opening paragraph (scope, audience, prerequisites) must "
                           "precede the first section")


def check_table(section: Section, header: list[str], err, what: str) -> Table | None:
    table = find_table(section.body, header)
    if table is None:
        err(section.line, f"{what} needs a table with the header | "
                          + " | ".join(header) + " |")
        return None
    if not table.rows:
        err(table.line, f"{what} table has no rows")
    for number, row in table.rows:
        if len(row) != len(header):
            err(number, f"the row has {len(row)} cells; the {what} table has "
                        f"{len(header)} columns")
    return table


def check_structure(section: Section, err, seam: Seam | None) -> None:
    table = check_table(section, STRUCTURE_HEADER, err, "the structure pass")
    if table is None:
        return
    for number, row in table.rows:
        if len(row) != len(STRUCTURE_HEADER):
            continue
        region, scope, change, reason = row
        if not REGION_RE.match(region):
            err(number, f"region '{region}' must be a kebab-case region ID in backticks")
        if seam and seam.scopes and scope != NO_SCOPE and scope not in seam.scopes:
            err(number, f"scope '{scope}' is not in the seam's vocabulary or 'none'")
        elif not seam and not re.fullmatch(r"[a-z][a-z0-9-]*", scope):
            err(number, f"scope '{scope}' must be a scope name")
        if change not in ("new", "stays", "goes") and not MOVE_RE.match(change):
            err(number, f"change '{change}' must be new, stays, goes or "
                        "'moves to `<region-id>`'")
        if not reason:
            err(number, "the row needs a reason")


def check_states(section: Section, err, refs: References,
                 seam: Seam | None) -> dict[str, tuple[int, str]]:
    allowed = (seam.form_factors if seam and seam.form_factors else refs.form_factors)
    states: dict[str, tuple[int, str]] = {}
    _, screens = split_sections(section.body, 3)
    if not screens:
        err(section.line, "the states need one '### <region-id>' heading per screen")
    for screen in screens:
        table = check_table(screen, STATES_HEADER, err, f"screen '{screen.name}'")
        if table is None:
            continue
        for number, row in table.rows:
            if len(row) != len(STATES_HEADER):
                continue
            state, kind, form_factors, fixture = row
            m = STATE_ID_RE.match(state)
            if not m:
                err(number, f"state '{state}' must be a kebab-case ID in backticks")
                continue
            if m.group(1) in states:
                err(number, f"state '{m.group(1)}' appears twice")
            if kind not in STATE_KINDS:
                err(number, f"kind '{kind}' must be base or dialog")
            names = [name.strip().strip("`") for name in form_factors.split(",")]
            if not any(names):
                err(number, "the state names no form factor")
            for name in names:
                if name and name not in allowed:
                    err(number, f"form factor '{name}' is not one of: "
                                + ", ".join(allowed))
            if not fixture:
                err(number, "the state needs a fixture summary")
            states[m.group(1)] = (number, kind)
    return states


def check_components(section: Section, err) -> None:
    table = check_table(section, COMPONENTS_HEADER, err, "the components")
    if table is None:
        return
    for number, row in table.rows:
        if len(row) == len(COMPONENTS_HEADER):
            status = row[2]
            if status != "exists" and not status.startswith("missing"):
                err(number, f"status '{status}' must be 'exists' or start with 'missing'")


def check_placeholders(section: Section, err, refs: References) -> None:
    table = check_table(section, PLACEHOLDER_HEADER, err, "the copy placeholders")
    if table is None:
        return
    seen: set[str] = set()
    for number, row in table.rows:
        if len(row) != len(PLACEHOLDER_HEADER):
            continue
        cell, kind, context = row
        m = PLACEHOLDER_RE.match(cell)
        if not m:
            err(number, f"placeholder '{cell}' must be a dotted camelCase id in backticks")
            continue
        pid = m.group(1)
        segments = pid.split(".")
        if pid in seen:
            err(number, f"placeholder '{pid}' appears twice")
        seen.add(pid)
        if len(segments) < 4:
            err(number, f"placeholder '{pid}' has {len(segments)} segments; copy.md's "
                        "convention needs at least four, the last naming the kind")
        elif segments[-1] not in refs.kinds:
            err(number, f"placeholder '{pid}' ends in '{segments[-1]}', which is not a "
                        "kind in copy-scan.json")
        if kind.strip("`") != segments[-1]:
            err(number, f"the Kind cell '{kind}' must repeat the id's last segment "
                        f"'{segments[-1]}'")
        if not context:
            err(number, f"placeholder '{pid}' needs a context")


def check_inventory(section: Section, err, refs: References,
                    states: dict[str, tuple[int, str]]) -> None:
    table = check_table(section, INVENTORY_HEADER, err, "the inventory estimate")
    if table is None:
        return
    covered: set[str] = set()
    for number, row in table.rows:
        if len(row) != len(INVENTORY_HEADER):
            continue
        state_cell, budget, *counts, resolution = row
        m = STATE_ID_RE.match(state_cell)
        state = m.group(1) if m else state_cell
        if state not in states:
            err(number, f"state '{state}' is not in the states tables")
        elif state in covered:
            err(number, f"state '{state}' has two inventory rows")
        covered.add(state)
        if budget not in refs.budgets:
            err(number, f"budget '{budget}' is not a row of the generic guideline "
                        "file's budget: " + ", ".join(sorted(refs.budgets)))
            continue
        if state in states and budget.split()[-1] != states[state][1]:
            err(number, f"budget '{budget}' does not match the state's kind "
                        f"'{states[state][1]}'")
        over = []
        for column, value, limit in zip(COUNT_COLUMNS, counts, refs.budgets[budget]):
            if not value.isdigit():
                err(number, f"{column.lower()} '{value}' must be a whole number")
            elif int(value) > limit:
                over.append(f"{column.lower()} {value} > {limit}")
        if over and not re.match(r"^(restructure|waiver):\s*\S", resolution):
            err(number, f"state '{state}' is over the UX-4 budget ({'; '.join(over)}); "
                        "the resolution must start 'restructure:' or 'waiver:'")
        elif not over and resolution not in ("-", "") and not re.match(
                r"^(restructure|waiver):", resolution):
            err(number, "a state within the budget takes '-' as its resolution")
    for state, (number, _) in states.items():
        if state not in covered:
            err(number, f"state '{state}' has no inventory row")


# --------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("note", help="the design note")
    ap.add_argument("--seam", help="the design seam file, .claude/design.md")
    ap.add_argument("--generic", default=GENERIC)
    ap.add_argument("--material3", default=MATERIAL3)
    ap.add_argument("--copy-scan", default=COPY_SCAN)
    args = ap.parse_args(argv)
    try:
        refs = load_references(args.generic, args.material3, args.copy_scan)
        seam = parse_seam(read(args.seam), args.seam) if args.seam else None
        text = read(args.note)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print(f"check_design_note: error: {exc}", file=sys.stderr)
        return 2
    if not refs.form_factors or not refs.budgets:
        print("check_design_note: error: the generic guideline file has no form-factor "
              "or budget table", file=sys.stderr)
        return 2
    findings = check_note(text, args.note, refs, seam)
    for finding in findings:
        print(finding)
    errors = sum(1 for f in findings if f.level == "error")
    warnings = len(findings) - errors
    print(f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
