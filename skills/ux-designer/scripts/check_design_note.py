#!/usr/bin/env python3
"""Check a design note's shape against references/design-note-template.md.

The ux-designer skill runs this before it asks the owner to review a design. The formats
are defined in references/design-note-template.md; this script is their executable form,
so a change to either changes the other.

Checks on a design note:
  - the title, the status line with the requirements path, and the opening paragraph
  - the nine sections, present and in order, none empty; only "Open questions" and
    "Owner's notes" may hold "None." alone
  - the structure pass precedes the states, opens with a "### Task flow" subsection, and
    holds a table of regions, each with a scope and a change: new, stays, goes,
    moves to `<region>`, splits into `<region>`, `<region>`, or merges into `<region>`
  - per screen, a states table whose states are unique, name the story states they
    serve, are of kind base or dialog, use form factors from the seam's "Form factors"
    line or the generic guideline file's set, and summarize their fixture
  - a components table whose status is "exists" or starts with "missing"
  - placeholder ids of at least four camelCase segments whose last segment, the component
    kind, is a key of "kinds" in copy-scan.json and equals the Kind cell
  - one inventory row per state, against the budget row of the generic guideline file;
    a count over the budget needs a resolution starting "restructure:" or "waiver:"
  - a rule self-check table that covers UX-9, UX-10, UX-11 and UX-12, and M3-6 when the
    seam's design system is Material 3
  - every UX-<n> and M3-<n> cited is a rule heading in a guideline file
  - no "### <region-id>" screen heading names a region the structure pass marks "goes"
With --seam, also (the seam is read through the product-manager skill's design_seam.py,
so a field's indented continuation lines belong to it up to a nested list item, and a
repeated field is a warning; the "Form factors" field contributes only its backticked
kebab-case names, so a backticked path on that line is ignored, and a Form factors field
with no such name is a warning):
  - every structure-pass scope is in the seam's vocabulary or "none"
  - the requirements path exists under the repository root (the seam directory's parent)
  - every structure-pass region other than a new one, every move or merge target and
    every "### <region-id>" screen heading is a region of a screen map, or a row of the
    structure pass; every split target is a new row of the structure pass
  - when the seam's "Checks", "Screenshot suite" or "Copy scan" line reads "not yet
    available", every rule that tool enforces has a self-check row that says "not run"
With the requirements (from the status line under --seam, or from --requirements):
  - every state a story's States line lists has a states row that names it in its Story
    cell; a "no <state> (<reason>)" entry needs none

Usage:
  python check_design_note.py docs/design/41-export-queue/design-note.md --seam .claude/design.md
  python check_design_note.py NOTE [--requirements REQ]   (no seam: guideline form factors)

Exit: 0 clean (warnings may print) · 1 errors found · 2 usage or read error, or --seam
given without the product-manager skill installed beside this one.
Stdlib only.
"""

from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import re
import sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))


class SeamReaderMissing(Exception):
    """The product-manager skill's design_seam.py is not beside this skill."""


def seam_reader_paths() -> list[str]:
    """Where design_seam.py may be: in the product-manager skill beside this skill as
    installed, or beside it in the repository a link points into."""
    paths: list[str] = []
    for here in (HERE, os.path.dirname(os.path.realpath(__file__))):
        path = os.path.join(os.path.dirname(os.path.dirname(here)), "product-manager",
                            "scripts", "design_seam.py")
        if path not in paths:
            paths.append(path)
    return paths


_SEAM_READER = None


def seam_reader():
    """The product-manager skill's design_seam module, loaded from its file on first use,
    so a run without --seam does not need that skill."""
    global _SEAM_READER
    if _SEAM_READER is None:
        paths = seam_reader_paths()
        path = next((p for p in paths if os.path.isfile(p)), None)
        if path is None:
            raise SeamReaderMissing(
                "the product-manager skill's scripts/design_seam.py is not at "
                + " or ".join(paths) + "; install the product-manager skill beside the "
                "ux-designer skill")
        spec = importlib.util.spec_from_file_location("design_seam", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # dataclasses look the module up while it loads
        spec.loader.exec_module(module)
        _SEAM_READER = module
    return _SEAM_READER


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
NOT_AVAILABLE = "not yet available"
NOT_RUN = "not run"
# The seam's command lines and the enforcement kinds each one runs (see tool_rules).
TOOLS = {
    "Checks": ("check", "lint"),
    "Screenshot suite": ("check",),
    "Copy scan": ("copy-scan",),
}
# The seam fields this checker reads.
SEAM_FIELDS = ("Scopes", "Form factors", "Design system", "Screen maps", *TOOLS)

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)")
HEADING_RE = re.compile(r"^(#{1,6}) +(.*?)\s*$")
TITLE_RE = re.compile(r"^# Design note: \S")
STATUS_RE = re.compile(r"^Epic: \S.* · Requirements: `([^`]+)`$")
RULE_ID_RE = re.compile(r"\b((?:UX|M3)-\d+)\b")
RULE_RANGE_RE = re.compile(r"\b(UX|M3)-(\d+) to (?:UX|M3)-(\d+)\b")
RULE_HEADING_RE = re.compile(r"^### ((?:UX|M3)-\d+):")
ENFORCED_RE = re.compile(r"^Enforced by: (.*)$")
ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
REGION_RE = re.compile(rf"^`({ID})`$")
MOVE_RE = re.compile(rf"^moves to `({ID})`$")
MERGE_RE = re.compile(rf"^merges into `({ID})`$")
SPLIT_RE = re.compile(rf"^splits into `{ID}`(?:(?:, | and |, and )`{ID}`)+$")
STATE_ID_RE = re.compile(rf"^`({ID})`$")
STORY_STATE_RE = re.compile(r"^US-(\d+) ([a-z][a-z-]*)$")
PLACEHOLDER_RE = re.compile(r"^`([a-z][A-Za-z0-9]*(?:\.[a-z][A-Za-z0-9]*)+)`$")
COUNT_RE = re.compile(r"^[0-9]+$")
FORM_FACTOR_NAME_RE = re.compile(rf"^{ID}$")
REQ_STORY_RE = re.compile(r"^### US-(\d+):")
REQ_STATES_RE = re.compile(r"^States: (.*)$")
REQ_NO_STATE_RE = re.compile(r"^[Nn]o ([A-Za-z-]+) \(")
REQ_STATE_RE = re.compile(r"^([A-Za-z][A-Za-z-]*)")

STRUCTURE_HEADER = ["Region", "Scope", "Change", "Reason"]
STATES_HEADER = ["State", "Story", "Kind", "Form factors", "Fixture"]
COMPONENTS_HEADER = ["Component", "Use", "Status"]
PLACEHOLDER_HEADER = ["Id", "Kind", "Context"]
INVENTORY_HEADER = ["State", "Budget", "Interactive elements", "Messages", "Words",
                    "Resolution"]
SELF_CHECK_HEADER = ["Rule", "Result"]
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
    return fenced_split(text)[0]


def fenced_split(text: str) -> tuple[list[tuple[int, str]], list[tuple[str, list[str]]]]:
    """Lines outside fenced blocks, and each block's info string and lines."""
    out: list[tuple[int, str]] = []
    blocks: list[tuple[str, list[str]]] = []
    fence: str | None = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if fence is None:
            m = FENCE_OPEN_RE.match(line)
            if m:
                fence = m.group(1)
                blocks.append((m.group(2), []))
            else:
                out.append((number, line))
        elif re.match(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$",
                      line):
            fence = None
        else:
            blocks[-1][1].append(line)
    return out, blocks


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


def split_top_level_commas(text: str) -> list[str]:
    items, depth, current = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            items.append("".join(current))
            current = []
        else:
            current.append(ch)
    items.append("".join(current))
    return [item.strip().rstrip(".").strip() for item in items if item.strip()]


def expand_rules(cell: str) -> set[str]:
    """The rule IDs a self-check cell names, with "UX-1 to UX-8" expanded."""
    rules = set(RULE_ID_RE.findall(cell))
    for family, start, end in RULE_RANGE_RE.findall(cell):
        rules.update(f"{family}-{n}" for n in range(int(start), int(end) + 1))
    return rules


# ---------------------------------------------------------- reference data


@dataclass
class References:
    rule_ids: set[str]
    form_factors: list[str]
    budgets: dict[str, tuple[int, int, int]]  # "page base" -> (interactive, messages, words)
    kinds: set[str]
    enforcement: dict[str, str] = field(default_factory=dict)  # rule -> kind

    def tool_rules(self, tool: str) -> set[str]:
        """The rules a seam command enforces, by the guideline files' Enforced by lines."""
        return {rule for rule, kind in self.enforcement.items() if kind in TOOLS[tool]}


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def enforcement_kind(text: str) -> str:
    if "copy-scan" in text:
        return "copy-scan"
    if text.startswith("judgment"):
        return "judgment"
    if "check `" in text:
        return "check"
    return "lint"


def load_references(generic: str, material3: str, copy_scan: str) -> References:
    rule_ids: set[str] = set()
    enforcement: dict[str, str] = {}
    generic_text = read(generic)
    for text in (generic_text, read(material3)):
        current: str | None = None
        for _, line in outside_fences(text):
            m = RULE_HEADING_RE.match(line)
            if m:
                current = m.group(1)
                rule_ids.add(current)
                continue
            m = ENFORCED_RE.match(line)
            if m and current and current not in enforcement:
                enforcement[current] = enforcement_kind(m.group(1))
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
    return References(rule_ids, form_factors, budgets, kinds, enforcement)


@dataclass
class Seam:
    path: str
    scopes: list[str] = field(default_factory=list)
    form_factors: list[str] = field(default_factory=list)
    material3: bool = False
    root: str = ""
    maps_dir: str | None = None
    unavailable: list[str] = field(default_factory=list)  # tools reading "not yet available"
    regions: set[str] | None = None  # every region ID of the screen maps, once loaded
    findings: list[Finding] = field(default_factory=list)  # warnings about the seam itself


def parse_seam(text: str, path: str) -> Seam:
    design_seam = seam_reader()
    seam = Seam(path, root=design_seam.repository_root(path))
    seam_fields, repeats = design_seam.fields(text)
    for repeat in repeats:
        if repeat.name in SEAM_FIELDS:
            message = design_seam.repeat_message(seam_fields[repeat.name])
            seam.findings.append(Finding("warning", path, repeat.line, message))
    if "Scopes" in seam_fields:
        seam.scopes = design_seam.backticked(seam_fields["Scopes"].value)
    form_factors = seam_fields.get("Form factors")
    if form_factors:
        # Only backticked names count; a backticked path or file name is ignored.
        seam.form_factors = [name for name in design_seam.backticked(form_factors.value)
                             if FORM_FACTOR_NAME_RE.match(name)]
        if not seam.form_factors:
            seam.findings.append(Finding(
                "warning", path, form_factors.line,
                "the Form factors field names no backticked kebab-case form factor; the "
                "states are checked against the generic guideline file's form factors"))
    design_system = seam_fields.get("Design system")
    if design_system and "Material 3" in design_system.value:
        seam.material3 = True
    maps = seam_fields.get("Screen maps")
    if maps and design_seam.backticked(maps.value):
        seam.maps_dir = design_seam.backticked(maps.value)[0]
    for name, item in seam_fields.items():
        if name in TOOLS and NOT_AVAILABLE in item.value:
            seam.unavailable.append(name)
    return seam


def map_regions(text: str) -> set[str]:
    """The region IDs of one screen map: the first field of each region line."""
    _, blocks = fenced_split(text)
    regions: set[str] = set()
    for info, lines in blocks:
        if info != "text":
            continue
        for line in lines:
            if line.strip() and not line.startswith("#"):
                regions.add(line.split(" | ")[0].strip())
    return regions


def load_map_regions(seam: Seam) -> None:
    if not seam.root or not seam.maps_dir:
        return
    directory = os.path.join(seam.root, seam.maps_dir)
    if not os.path.isdir(directory):
        return
    seam.regions = set()
    for path in sorted(glob.glob(os.path.join(directory, "*.md"))):
        if os.path.basename(path) != "README.md":
            seam.regions |= map_regions(read(path))


def story_states(text: str) -> tuple[dict[tuple[int, str], int], set[int]]:
    """(story number, state) -> line, for every state a States line lists and does not
    rule out with "no <state> (<reason>)"; and the set of story numbers."""
    found: dict[tuple[int, str], int] = {}
    numbers: set[int] = set()
    story: int | None = None
    collecting: list[str] | None = None
    start = 0
    for number, line in outside_fences(text) + [(0, "")]:
        if collecting is not None:
            if line.strip() and not line.startswith("#"):
                collecting.append(line.strip())
                continue
            for item in split_top_level_commas(" ".join(collecting)):
                if REQ_NO_STATE_RE.match(item):
                    continue
                m = REQ_STATE_RE.match(item)
                if m and story is not None:
                    found.setdefault((story, m.group(1).lower()), start)
            collecting = None
        m = REQ_STORY_RE.match(line)
        if m:
            story = int(m.group(1))
            numbers.add(story)
            continue
        if line.startswith("## "):
            story = None
        m = REQ_STATES_RE.match(line)
        if m and story is not None:
            collecting, start = [m.group(1)], number
    return found, numbers


# ------------------------------------------------------------------- checks


def check_note(text: str, path: str, refs: References, seam: Seam | None,
               requirements: str | None = None) -> list[Finding]:
    """Check one note. requirements is the requirements file's text, when known."""
    findings: list[Finding] = []

    def err(line: int, msg: str) -> None:
        findings.append(Finding("error", path, line, msg))

    def warn(line: int, msg: str) -> None:
        findings.append(Finding("warning", path, line, msg))

    lines = outside_fences(text)
    req_path = check_head(lines, err, seam)
    if requirements is None and seam and seam.root and req_path:
        full = os.path.join(seam.root, req_path)
        if os.path.isfile(full):
            requirements = read(full)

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

    structure_rows: dict[str, str] = {}
    if "Structure pass" in by_name:
        structure_rows = check_structure(by_name["Structure pass"], err, seam)
    states: dict[str, tuple[int, str]] = {}
    if "Screens and states" in by_name:
        states = check_states(by_name["Screens and states"], err, refs, seam,
                              structure_rows,
                              story_states(requirements) if requirements else None)
    if "Components" in by_name:
        check_components(by_name["Components"], err)
    if "Copy placeholders" in by_name:
        check_placeholders(by_name["Copy placeholders"], err, refs)
    if "Inventory estimate" in by_name:
        check_inventory(by_name["Inventory estimate"], err, refs, states)
    if "Rule self-check" in by_name:
        check_self_check(by_name["Rule self-check"], err, refs, seam)

    for number, line in lines:
        for rule_id in RULE_ID_RE.findall(line):
            if rule_id not in refs.rule_ids:
                err(number, f"{rule_id} is not a rule in the guideline files")
    return findings


def check_head(lines, err, seam: Seam | None) -> str | None:
    """Check the title, the status line and the opening; return the requirements path."""
    content = nonblank(lines)
    if not content or not TITLE_RE.match(content[0][1]):
        err(content[0][0] if content else 1,
            "the first line must be '# Design note: <epic title>'")
        return None
    req = None
    if len(content) < 2 or not STATUS_RE.match(content[1][1]):
        err(content[1][0] if len(content) > 1 else content[0][0],
            "the line after the title must be "
            "'Epic: <reference> · Requirements: `<path>`'")
    else:
        req = STATUS_RE.match(content[1][1]).group(1)
        if seam and seam.root and not os.path.isfile(os.path.join(seam.root, req)):
            err(content[1][0], f"the requirements file '{req}' does not exist under "
                               "the repository root")
    first_section = next((n for n, line in content if line.startswith("## ")), None)
    prose = [line for n, line in content[2:]
             if first_section is None or n < first_section]
    if not prose:
        err(content[0][0], "an opening paragraph (scope, audience, prerequisites) must "
                           "precede the first section")
    return req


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


def check_structure(section: Section, err, seam: Seam | None) -> dict[str, str]:
    """Check the structure pass; return its rows as region -> change."""
    _, subsections = split_sections(section.body, 3)
    flow = next((s for s in subsections if s.name == "Task flow"), None)
    if flow is None:
        err(section.line, "the structure pass must open with a '### Task flow' subsection "
                          "that derives the screens from the stories")
    elif not [line for _, line in nonblank(flow.body) if not line.lstrip().startswith("|")]:
        err(flow.line, "the task flow subsection needs prose")
    table = check_table(section, STRUCTURE_HEADER, err, "the structure pass")
    if table is None:
        return {}
    rows: dict[str, str] = {}
    for number, row in table.rows:
        if len(row) == len(STRUCTURE_HEADER):
            m = REGION_RE.match(row[0])
            if m:
                rows[m.group(1)] = row[2]
    known = seam.regions if seam and seam.regions is not None else None
    for number, row in table.rows:
        if len(row) != len(STRUCTURE_HEADER):
            continue
        region, scope, change, reason = row
        m = REGION_RE.match(region)
        if not m:
            err(number, f"region '{region}' must be a kebab-case region ID in backticks")
        if seam and seam.scopes and scope != NO_SCOPE and scope not in seam.scopes:
            err(number, f"scope '{scope}' is not in the seam's vocabulary or 'none'")
        elif not seam and not re.fullmatch(r"[a-z][a-z0-9-]*", scope):
            err(number, f"scope '{scope}' must be a scope name")
        target = MOVE_RE.match(change) or MERGE_RE.match(change)
        split = SPLIT_RE.match(change)
        if change not in ("new", "stays", "goes") and not target and not split:
            err(number, f"change '{change}' must be new, stays, goes, 'moves to `<id>`', "
                        "'splits into `<id>`, `<id>`' or 'merges into `<id>`'")
        if not reason:
            err(number, "the row needs a reason")
        if known is not None and m and change != "new" and m.group(1) not in known:
            err(number, f"region '{m.group(1)}' is not in a screen map; a region the "
                        "design adds takes the change 'new'")
        if known is not None and target and target.group(1) not in known | set(rows):
            err(number, f"target '{target.group(1)}' is neither in a screen map nor a row "
                        "of the structure pass")
        if split:
            for part in re.findall(rf"`({ID})`", change):
                if rows.get(part) != "new":
                    err(number, f"split target '{part}' needs its own row with the "
                                "change 'new'")
    return rows


def check_states(section: Section, err, refs: References, seam: Seam | None,
                 structure_rows: dict[str, str],
                 required: tuple[dict[tuple[int, str], int], set[int]] | None
                 ) -> dict[str, tuple[int, str]]:
    allowed = (seam.form_factors if seam and seam.form_factors else refs.form_factors)
    known = seam.regions if seam and seam.regions is not None else None
    states: dict[str, tuple[int, str]] = {}
    served: set[tuple[int, str]] = set()
    _, screens = split_sections(section.body, 3)
    if not screens:
        err(section.line, "the states need one '### <region-id>' heading per screen")
    for screen in screens:
        if structure_rows.get(screen.name) == "goes":
            err(screen.line, f"screen '{screen.name}' has states, yet the structure pass "
                             "removes it ('goes')")
        if known is not None and screen.name not in known | set(structure_rows):
            err(screen.line, f"screen '{screen.name}' is neither in a screen map nor a "
                             "row of the structure pass")
        table = check_table(screen, STATES_HEADER, err, f"screen '{screen.name}'")
        if table is None:
            continue
        for number, row in table.rows:
            if len(row) != len(STATES_HEADER):
                continue
            state, story, kind, form_factors, fixture = row
            m = STATE_ID_RE.match(state)
            if not m:
                err(number, f"state '{state}' must be a kebab-case ID in backticks")
                continue
            if m.group(1) in states:
                err(number, f"state '{m.group(1)}' appears twice")
            if story != "-":
                for item in [part.strip() for part in story.split(",")]:
                    sm = STORY_STATE_RE.match(item)
                    if not sm:
                        err(number, f"story cell item '{item}' must read 'US-<n> <state>', "
                                    "or the cell '-'")
                    else:
                        served.add((int(sm.group(1)), sm.group(2)))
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
    if required is not None:
        needed, stories = required
        for n in sorted({n for n, _ in served}):
            if n not in stories:
                err(section.line, f"US-{n} is not a story of the requirements")
        for (n, state), _ in sorted(needed.items()):
            if (n, state) not in served:
                err(section.line, f"US-{n} lists the state '{state}', and no states row "
                                  "names it in its Story cell")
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
            if not COUNT_RE.match(value):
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


def check_self_check(section: Section, err, refs: References, seam: Seam | None) -> None:
    table = check_table(section, SELF_CHECK_HEADER, err, "the rule self-check")
    if table is None:
        return
    rows = [(number, expand_rules(row[0]), row[1].lower())
            for number, row in table.rows if len(row) == len(SELF_CHECK_HEADER)]
    covered = set().union(*(rules for _, rules, _ in rows)) if rows else set()
    required = list(JUDGMENT_RULES) + (["M3-6"] if seam and seam.material3 else [])
    for rule_id in required:
        if rule_id not in covered:
            err(section.line, f"the rule self-check does not cover {rule_id}")
    if not seam:
        return
    for tool in seam.unavailable:
        for rule_id in sorted(refs.tool_rules(tool), key=rule_order):
            holding = [(n, result) for n, rules, result in rows if rule_id in rules]
            if not holding:
                err(section.line, f"{rule_id} needs a self-check row that says 'not run': "
                                  f"the seam's {tool} command is not yet available")
            for number, result in holding:
                if NOT_RUN not in result:
                    err(number, f"{rule_id}'s row must say 'not run': the seam's {tool} "
                                "command is not yet available")


def rule_order(rule_id: str) -> tuple[str, int]:
    family, number = rule_id.split("-")
    return family, int(number)


# --------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("note", help="the design note")
    ap.add_argument("--seam", help="the design seam file, .claude/design.md")
    ap.add_argument("--requirements",
                    help="the requirements file; by default the status line's path, "
                         "under the seam's repository root")
    ap.add_argument("--generic", default=GENERIC)
    ap.add_argument("--material3", default=MATERIAL3)
    ap.add_argument("--copy-scan", default=COPY_SCAN)
    args = ap.parse_args(argv)
    try:
        refs = load_references(args.generic, args.material3, args.copy_scan)
        seam = parse_seam(read(args.seam), args.seam) if args.seam else None
        if seam:
            load_map_regions(seam)
        requirements = read(args.requirements) if args.requirements else None
        text = read(args.note)
    except (OSError, ValueError, KeyError, IndexError, SeamReaderMissing) as exc:
        print(f"check_design_note: error: {exc}", file=sys.stderr)
        return 2
    if not refs.form_factors or not refs.budgets:
        print("check_design_note: error: the generic guideline file has no form-factor "
              "or budget table", file=sys.stderr)
        return 2
    findings = (seam.findings if seam else []) + check_note(text, args.note, refs, seam,
                                                             requirements)
    if seam and seam.maps_dir and seam.regions is None:
        findings.append(Finding("warning", args.seam, 1,
                                f"the screen-map directory '{seam.maps_dir}' does not "
                                "exist; regions were not checked against the maps"))
    for finding in findings:
        print(finding)
    errors = sum(1 for f in findings if f.level == "error")
    warnings = len(findings) - errors
    print(f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
