#!/usr/bin/env python3
"""Check a requirements file's shape and its placements against the screen maps.

The product-manager skill runs this as its self-check before the handoff. The formats are
defined in references/requirements-template.md, references/screen-map.md and
references/design-seam.md; this script is their executable form, so a change to any of
them changes this file too. The seam is read through design_seam.py beside this file,
which the ux-designer skill's check_design_note.py shares.

Checks on a requirements file:
  - the title, the status line and the opening paragraph
  - the seven sections, present and in order, none empty
  - at least one user story, each with an "As ..., I want ..., so that ..." sentence and
    a States line that answers empty, loading and failure; a state may carry a clause,
    "<state> (<what the user sees and can do>)"
  - at least one functional goal and at least one placed feature
  - per feature: stories that exist, a region, a scope and a reason
  - every story served by at least one feature
  - dated amendment entries
  - no "PM" abbreviation
With the seam file and the screen maps, also: each map's shape, every scope declared in
the seam (or "none"), every placed region present in a map, and the region's scope equal
to the feature's. Given a requirements file and a seam, the seam must lead to at least
one map. The mechanical UX-10 test (a region wider than its nearest ancestor whose scope
is not "none") stays separate from the errors, because UX-10 is a judgment rule: a hit
on a region the requirements place is a candidate the product manager resolves with the
owner (exit 3), and a hit elsewhere in a map is a warning.

Usage:
  python check_requirements.py docs/product/12-imports.md --seam .claude/design.md
  python check_requirements.py --seam .claude/design.md          (seam and maps only)
  python check_requirements.py REQ --seam SEAM --screen-map MAP  (only the named maps)

Without --screen-map, the maps are every *.md file except README.md in the directory the
seam's "Screen maps" line names.

Exit: 0 clean (warnings may print) · 1 errors found · 2 usage or read error · 3 no
errors, but a UX-10 candidate on a placed region awaits the owner.
Stdlib only.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field

import design_seam

SECTIONS = [
    "Problem",
    "User stories",
    "Functional goals",
    "Screen-map placement",
    "Out of scope",
    "Open questions",
    "Amendments",
]
NONE_ALLOWED = {"Open questions", "Amendments"}
STANDARD_STATES = ("empty", "loading", "failure")
FEATURE_FIELDS = ("Stories", "Region", "Scope", "Requested", "Reason")
REQUIRED_FIELDS = ("Stories", "Region", "Scope", "Reason")
NO_SCOPE = "none"
MISPLACED_RULE = "UX-10"

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)")
HEADING_RE = re.compile(r"^(#{1,6}) +(.*?)\s*$")
STATUS_RE = re.compile(r"^Epic: \S.* · Status: (draft|approved \d{4}-\d{2}-\d{2})$")
STORY_RE = re.compile(r"^US-(\d+): \S")
FEATURE_RE = re.compile(r"^F-(\d+): \S")
GOAL_RE = re.compile(r"^- G-(\d+): \S")
STATES_RE = re.compile(r"^States: (.*\S)\s*$")
STORY_SENTENCE_RE = re.compile(r"\bAs\b.+?\bI want\b.+?\bso that\b", re.S)
FIELD_RE = re.compile(r"^- ([A-Z][a-z]+): ?(.*)$")
REGION_REF_RE = re.compile(r"^`(?:([a-z0-9-]+):)?([a-z0-9-]+)`( \(new\))?$")
REQUESTED_VALUE_RE = re.compile(r"^`[^`]+`")
AMENDMENT_RE = re.compile(r"^- \d{4}-\d{2}-\d{2}: \S")
PM_RE = re.compile(r"(?<!\d)(?<!\d )\bPMs?\b")  # "2 PM" is a time, not a role
NO_STATE_RE = re.compile(r"^[Nn]o ([A-Za-z-]+) \(.*\S.*\)$")
NAMED_STATE_RE = re.compile(r"^([A-Za-z][A-Za-z-]*)(?: \(.*\S.*\))?$")

SCOPE_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
REGION_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# The structural judgment rules a map can show; measurable rules stay with the checks.
MAP_RULES = ("UX-10", "UX-12")
SEAM_FIELDS = ("Scopes", "Screen maps")  # the seam fields this checker reads


@dataclass
class Finding:
    # "error" fails the check; "candidate" is a case the product manager resolves with
    # the owner (the mechanical UX-10 test); "warning" is information.
    level: str
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.level}: {self.message}"


# ------------------------------------------------------------------ markdown


@dataclass
class Fenced:
    info: str
    line: int
    body: list[tuple[int, str]] = field(default_factory=list)


def scan_fences(text: str) -> tuple[list[tuple[int, str]], list[Fenced]]:
    """Split numbered lines into those outside fenced blocks and the blocks."""
    outside: list[tuple[int, str]] = []
    blocks: list[Fenced] = []
    fence: str | None = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if fence is None:
            m = FENCE_OPEN_RE.match(line)
            if m:
                fence = m.group(1)
                blocks.append(Fenced(m.group(2), number))
            else:
                outside.append((number, line))
        elif re.match(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$",
                      line):
            fence = None
        else:
            blocks[-1].body.append((number, line))
    return outside, blocks


@dataclass
class Section:
    name: str
    line: int
    body: list[tuple[int, str]] = field(default_factory=list)


def split_sections(lines: list[tuple[int, str]], level: int):
    """Split lines at headings of the given level: (preamble, [Section])."""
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


# ---------------------------------------------------------------- seam file


@dataclass
class Seam:
    path: str
    scopes: list[str] = field(default_factory=list)  # narrowest first
    maps_dir: str | None = None


def parse_seam(text: str, path: str) -> tuple[Seam, list[Finding]]:
    """Read the Scopes and Screen maps fields through design_seam, so a wrapped field is
    read whole."""
    seam = Seam(path)
    findings: list[Finding] = []
    seam_fields, repeats = design_seam.fields(text)
    for repeat in repeats:
        if repeat.name in SEAM_FIELDS:
            findings.append(Finding("warning", path, repeat.line,
                                    design_seam.repeat_message(seam_fields[repeat.name])))
    scopes = seam_fields.get("Scopes")
    scopes_line = scopes.line if scopes else None
    if scopes:
        for name in design_seam.backticked(scopes.value):
            if name == NO_SCOPE:
                findings.append(Finding("error", path, scopes.line,
                                        "'none' is always allowed; do not list it"))
            elif not SCOPE_NAME_RE.match(name):
                findings.append(Finding("error", path, scopes.line,
                                        f"scope '{name}' must be lowercase words "
                                        "joined by hyphens"))
            elif name in seam.scopes:
                findings.append(Finding("error", path, scopes.line,
                                        f"scope '{name}' is listed twice"))
            else:
                seam.scopes.append(name)
    maps = seam_fields.get("Screen maps")
    maps_line = maps.line if maps else None
    if maps:
        paths = design_seam.backticked(maps.value)
        if paths:
            seam.maps_dir = os.path.join(design_seam.repository_root(path), paths[0])
    if scopes_line is None or not seam.scopes:
        findings.append(Finding("error", path, scopes_line or 1,
                                "the seam needs a '- Scopes: `<narrowest>`, ...' line"))
    if maps_line is None or seam.maps_dir is None:
        findings.append(Finding("warning", path, maps_line or 1,
                                "the seam has no '- Screen maps: `<directory>/`' line"))
    return seam, findings


# --------------------------------------------------------------- screen maps


@dataclass
class Region:
    id: str
    parent: str | None
    scope: str
    source: str
    description: str
    rules: list[str]
    line: int
    path: str


@dataclass
class ScreenMap:
    path: str
    app: str | None = None
    regions: dict[str, Region] = field(default_factory=dict)


def parse_screen_map(text: str, path: str,
                     scopes: list[str] | None) -> tuple[ScreenMap, list[Finding]]:
    smap = ScreenMap(path)
    findings: list[Finding] = []

    def err(line: int, msg: str) -> None:
        findings.append(Finding("error", path, line, msg))

    _, blocks = scan_fences(text)
    text_blocks = [b for b in blocks if b.info == "text"]
    if len(text_blocks) != 1:
        err(text_blocks[1].line if len(text_blocks) > 1 else 1,
            f"a map holds exactly one fenced 'text' block; this file has {len(text_blocks)}")
        if not text_blocks:
            return smap, findings
    for number, line in text_blocks[0].body:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = [f.strip() for f in line.split("|")]
        if len(fields) not in (5, 6):
            err(number, "a region line reads '<region-id> | <parent-id> | <scope> | "
                        f"<source> | <description>[ | <rule IDs>]'; it has {len(fields)} fields")
            continue
        region_id, parent, scope, source, description = fields[:5]
        rules = [r.strip() for r in fields[5].split(",")] if len(fields) == 6 else []
        if not REGION_ID_RE.match(region_id):
            err(number, f"region ID '{region_id}' must be kebab-case")
            continue
        if region_id in smap.regions:
            err(number, f"region '{region_id}' is listed twice "
                        f"(first on line {smap.regions[region_id].line})")
            continue
        if parent == "-":
            if smap.app is not None:
                err(number, f"region '{region_id}' is a second root; only the app's root "
                            "region has the parent '-'")
            elif smap.regions:
                err(number, f"root region '{region_id}' must be the block's first line")
            else:
                smap.app = region_id
            parent_id = None
        elif parent not in smap.regions:
            err(number, f"region '{region_id}' names parent '{parent}', which no earlier "
                        "line defines")
            parent_id = None
        else:
            parent_id = parent
        if scopes is not None and scope != NO_SCOPE and scope not in scopes:
            err(number, f"region '{region_id}' uses scope '{scope}'; the seam declares "
                        f"{', '.join(scopes)}, plus 'none'")
        elif not SCOPE_NAME_RE.match(scope):
            err(number, f"region '{region_id}' has scope '{scope}'; a scope is lowercase "
                        "words joined by hyphens")
        if not source:
            err(number, f"region '{region_id}' has no source; write '-' until a file "
                        "renders it")
        elif source != "-" and (source.startswith("/") or "\\" in source
                                or re.match(r"^[A-Za-z]:", source)):
            err(number, f"region '{region_id}' has source '{source}'; write a "
                        "repository-relative path with forward slashes")
        if not description:
            err(number, f"region '{region_id}' has no description")
        elif not description.endswith("."):
            err(number, f"region '{region_id}': the description is a noun phrase ending "
                        "in a full stop")
        for rule in rules:
            if rule not in MAP_RULES:
                err(number, f"region '{region_id}' lists '{rule}'; the rules field holds "
                            "only the structural judgment rules a map can show: "
                            + ", ".join(MAP_RULES))
        smap.regions[region_id] = Region(region_id, parent_id, scope, source,
                                         description, rules, number, path)
    if smap.app is None and smap.regions:
        err(text_blocks[0].line, "the map has no root region (parent '-')")
    if not smap.regions:
        err(text_blocks[0].line, "the map lists no region")
    return smap, findings


@dataclass
class Atlas:
    """Every screen map of the repository, with the seam's scope order."""
    scopes: list[str] | None
    maps: list[ScreenMap]

    def resolve(self, app: str | None, region_id: str) -> tuple[Region | None, str | None]:
        maps = [m for m in self.maps if app is None or m.app == app]
        if app is not None and not maps:
            return None, f"no screen map has the app '{app}'"
        hits = [m.regions[region_id] for m in maps if region_id in m.regions]
        if len(hits) > 1:
            apps = ", ".join(sorted(m.app or m.path for m in maps if region_id in m.regions))
            return None, (f"region '{region_id}' is in more than one map ({apps}); "
                          "write it as `<app-id>:<region-id>`")
        return (hits[0], None) if hits else (None, None)

    def wider_than_context(self, region: Region) -> Region | None:
        """The nearest ancestor with a scope, when the region is wider than it."""
        if self.scopes is None or region.scope not in self.scopes:
            return None
        smap = next(m for m in self.maps if m.path == region.path)
        parent = region.parent
        while parent is not None and parent in smap.regions:
            ancestor = smap.regions[parent]
            if ancestor.scope != NO_SCOPE:
                if (ancestor.scope in self.scopes
                        and self.scopes.index(region.scope) > self.scopes.index(ancestor.scope)):
                    return ancestor
                return None
            parent = ancestor.parent
        return None


def ux10_message(region: Region, ancestor: Region, kind: str) -> str:
    """kind is "candidate" (a placed region, exit 3) or "hit" (a map warning)."""
    return (f"{MISPLACED_RULE} {kind}: region '{region.id}' ({region.scope}) is wider "
            f"than its nearest scoped ancestor '{ancestor.id}' ({ancestor.scope})")


def map_hits(atlas: Atlas) -> list[Finding]:
    """Regions the mechanical UX-10 test flags and the map does not yet record."""
    out = []
    for smap in atlas.maps:
        for region in smap.regions.values():
            ancestor = atlas.wider_than_context(region)
            if ancestor and MISPLACED_RULE not in region.rules:
                out.append(Finding(
                    "warning", smap.path, region.line,
                    ux10_message(region, ancestor, "hit")
                    + f"; record {MISPLACED_RULE} on its line, or judge it compliant"))
    return out


# -------------------------------------------------------------- requirements


@dataclass
class Feature:
    number: int
    line: int
    fields: dict[str, tuple[int, str]] = field(default_factory=dict)


def parse_features(section: Section, path: str, findings: list[Finding]) -> list[Feature]:
    features: list[Feature] = []
    _, blocks = split_sections(section.body, 3)
    for block in blocks:
        m = FEATURE_RE.match(block.name)
        if not m:
            findings.append(Finding("error", path, block.line,
                                    "a feature heading reads '### F-<n>: <name>'"))
            continue
        feature = Feature(int(m.group(1)), block.line)
        features.append(feature)
        last_field: str | None = None
        for number, line in block.body:
            fm = FIELD_RE.match(line)
            if fm:
                key, value = fm.group(1), fm.group(2).strip()
                if key not in FEATURE_FIELDS:
                    findings.append(Finding(
                        "error", path, number,
                        f"F-{feature.number} has unknown field '{key}'; the fields are "
                        + ", ".join(FEATURE_FIELDS)))
                    last_field = None
                    continue
                if key in feature.fields:
                    findings.append(Finding("error", path, number,
                                            f"F-{feature.number} repeats field '{key}'"))
                feature.fields[key] = (number, value)
                last_field = key
            elif line.startswith((" ", "\t")) and line.strip() and last_field:
                n, value = feature.fields[last_field]
                feature.fields[last_field] = (n, f"{value} {line.strip()}".strip())
            elif not line.strip():
                last_field = None
    return features


def check_requirements(text: str, path: str, atlas: Atlas | None) -> list[Finding]:
    findings: list[Finding] = []

    def err(line: int, msg: str) -> None:
        findings.append(Finding("error", path, line, msg))

    def warn(line: int, msg: str) -> None:
        findings.append(Finding("warning", path, line, msg))

    def candidate(line: int, msg: str) -> None:
        findings.append(Finding("candidate", path, line, msg))

    lines, _ = scan_fences(text)
    for number, line in lines:
        if PM_RE.search(line):
            err(number, "write 'product manager' or 'project manager' in full; "
                        "'PM' names neither role")

    _, h1s = split_sections(lines, 1)
    if not h1s or not h1s[0].name.startswith("Requirements: "):
        err(h1s[0].line if h1s else 1,
            "the file must open with '# Requirements: <epic title>'")
        return findings
    title = h1s[0]
    opening, sections = split_sections(title.body, 2)
    opening = nonblank(opening)
    if not opening or not STATUS_RE.match(opening[0][1]):
        err(opening[0][0] if opening else title.line,
            "the first line after the title reads "
            "'Epic: <reference> · Status: draft' or '... · Status: approved <YYYY-MM-DD>'")
    if len(opening) < 2:
        err(title.line, "an opening paragraph (scope, audience, prerequisites) must "
                        "precede the first section")

    by_name: dict[str, Section] = {}
    for section in sections:
        if section.name not in SECTIONS:
            warn(section.line, f"section '## {section.name}' is not in the template")
        elif section.name in by_name:
            err(section.line, f"section '## {section.name}' appears twice")
        else:
            by_name[section.name] = section
    for name in SECTIONS:
        if name not in by_name:
            err(title.line, f"missing section '## {name}'")
    present = [s for s in SECTIONS if s in by_name]
    order = [by_name[s].line for s in present]
    if order != sorted(order):
        err(by_name[present[0]].line,
            "sections must appear in this order: " + ", ".join(SECTIONS))
    for name, section in by_name.items():
        body = nonblank(section.body)
        if not body:
            err(section.line, f"section '## {name}' is empty")
        elif (name not in NONE_ALLOWED and len(body) == 1
              and body[0][1].strip() == "None."):
            err(section.line, f"section '## {name}' cannot be 'None.'")

    stories = check_stories(by_name.get("User stories"), err)
    check_goals(by_name.get("Functional goals"), err)
    check_amendments(by_name.get("Amendments"), err)

    placement = by_name.get("Screen-map placement")
    if placement is not None:
        features = parse_features(placement, path, findings)
        if not features:
            err(placement.line, "no feature is placed; add '### F-1: <name>' with its fields")
        numbers = [f.number for f in features]
        if numbers != list(range(1, len(numbers) + 1)):
            err(placement.line, "features are numbered F-1, F-2, ... in order")
        served: set[int] = set()
        for feature in features:
            served |= check_feature(feature, stories, atlas, err, warn, candidate)
        for number, line in stories.items():
            if number not in served:
                err(line, f"US-{number} is served by no placed feature")
    return findings


def check_stories(section: Section | None, err) -> dict[int, int]:
    """Returns {story number: heading line}."""
    stories: dict[int, int] = {}
    if section is None:
        return stories
    _, blocks = split_sections(section.body, 3)
    for block in blocks:
        m = STORY_RE.match(block.name)
        if not m:
            err(block.line, "a story heading reads '### US-<n>: <title>'")
            continue
        number = int(m.group(1))
        if number in stories:
            err(block.line, f"US-{number} is defined twice")
        stories[number] = block.line
        prose = " ".join(line.strip() for _, line in block.body if line.strip())
        if not STORY_SENTENCE_RE.search(prose):
            err(block.line, f"US-{number} needs a sentence 'As <user>, I want "
                            "<capability>, so that <outcome>.'")
        # A States line may wrap: it runs until the next blank line.
        states = []
        for i, (n, line) in enumerate(block.body):
            if line.startswith("States:"):
                parts = [line]
                for _, more in block.body[i + 1:]:
                    if not more.strip():
                        break
                    parts.append(more.strip())
                states.append((n, STATES_RE.match(" ".join(parts))))
        if not states:
            err(block.line, f"US-{number} has no 'States:' line")
            continue
        if len(states) > 1:
            err(states[1][0], f"US-{number} has more than one 'States:' line")
        n, m_states = states[0]
        if not m_states:
            err(n, f"US-{number}'s 'States:' line lists no state")
            continue
        named, ruled_out = set(), set()
        for item in split_top_level_commas(m_states.group(1)):
            no = NO_STATE_RE.match(item)
            state = NAMED_STATE_RE.match(item)
            if no:
                ruled_out.add(no.group(1).lower())
            elif state:
                named.add(state.group(1).lower())
            else:
                err(n, f"US-{number}'s state '{item}' reads '<state>' or "
                       "'<state> (<what the user sees and can do>)'")
        for state in STANDARD_STATES:
            if state not in named and state not in ruled_out:
                err(n, f"US-{number} must name the '{state}' state or rule it out "
                       f"as 'no {state} (<reason>)'")
    if not stories:
        err(section.line, "no user story; add '### US-1: <title>'")
    elif sorted(stories) != list(range(1, len(stories) + 1)):
        err(section.line, "stories are numbered US-1, US-2, ... without gaps")
    return stories


def check_goals(section: Section | None, err) -> None:
    if section is not None and not any(GOAL_RE.match(line) for _, line in section.body):
        err(section.line, "no functional goal; add '- G-1: <goal>'")


def check_amendments(section: Section | None, err) -> None:
    if section is None:
        return
    body = nonblank(section.body)
    if len(body) == 1 and body[0][1].strip() == "None.":
        return
    for number, line in body:
        if line.startswith((" ", "\t")):
            continue  # continuation of the previous entry
        if not AMENDMENT_RE.match(line):
            err(number, "an amendment entry reads '- <YYYY-MM-DD>: <what changed and why>'")


def check_feature(feature: Feature, stories: dict[int, int], atlas: Atlas | None,
                  err, warn, candidate) -> set[int]:
    label = f"F-{feature.number}"
    for key in REQUIRED_FIELDS:
        if key not in feature.fields or not feature.fields[key][1]:
            err(feature.line, f"{label} has no '{key}' field")
    served: set[int] = set()
    if "Stories" in feature.fields:
        n, value = feature.fields["Stories"]
        refs = [int(x) for x in re.findall(r"\bUS-(\d+)\b", value)]
        if value and not refs:
            err(n, f"{label} lists no story as 'US-<n>'")
        for ref in refs:
            if ref not in stories:
                err(n, f"{label} names US-{ref}, which is not defined")
            served.add(ref)

    ref = None
    region_line = feature.line
    if feature.fields.get("Region", (0, ""))[1]:
        region_line, value = feature.fields["Region"]
        ref = REGION_REF_RE.match(value)
        if not ref:
            err(region_line, f"{label}'s region reads '`<region-id>`', "
                             "'`<app-id>:<region-id>`', either followed by ' (new)'")
    scope = None
    if feature.fields.get("Scope", (0, ""))[1]:
        scope_line, scope = feature.fields["Scope"]
        scopes = atlas.scopes if atlas else None
        if scopes is not None and scope != NO_SCOPE and scope not in scopes:
            err(scope_line, f"{label}'s scope '{scope}' is not declared in the seam "
                            f"({', '.join(scopes)}, plus 'none')")
            scope = None
        elif not SCOPE_NAME_RE.match(scope):
            err(scope_line, f"{label}'s scope '{scope}' must be lowercase words joined by "
                            "hyphens")
            scope = None
    if "Requested" in feature.fields:
        n, value = feature.fields["Requested"]
        if not REQUESTED_VALUE_RE.match(value):
            err(n, f"{label}'s request reads '`<region-id>` (<what happened>)'")

    if atlas is None or not atlas.maps or ref is None:
        return served
    app, region_id, is_new = ref.group(1), ref.group(2), bool(ref.group(3))
    region, problem = atlas.resolve(app, region_id)
    if problem:
        err(region_line, f"{label}: {problem}")
        return served
    if region is None:
        if is_new:
            err(region_line, f"{label} adds region '{region_id}'; add its line to the "
                             "app's screen map in the same change")
        else:
            err(region_line, f"{label}'s region '{region_id}' is in no screen map")
        return served
    if is_new and region.source != "-":
        warn(region_line, f"{label} marks region '{region_id}' as new, but its map line "
                          f"names the source '{region.source}'; a new region carries '-' "
                          "until a file renders it")
    if scope is not None and region.scope != scope:
        err(region_line, f"{label} depends on scope '{scope}' but region '{region_id}' "
                         f"reads '{region.scope}'; place the feature by the scope it "
                         "depends on")
    ancestor = atlas.wider_than_context(region)
    if ancestor is not None:
        if MISPLACED_RULE in region.rules:
            warn(region_line, f"{label}: " + ux10_message(region, ancestor, "hit")
                 + f"; the map records it as breaking {MISPLACED_RULE}")
        else:
            msg = f"{label}: " + ux10_message(region, ancestor, "candidate")
            candidate(region_line, msg + "; resolve it with the owner: place the feature "
                                         f"by scope, or record {MISPLACED_RULE} on the "
                                         "region's map line")
    return served


# ----------------------------------------------------------------------- cli


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def load_atlas(seam_path: str | None, map_paths: list[str],
               findings: list[Finding]) -> Atlas | None:
    scopes = None
    if seam_path:
        seam, seam_findings = parse_seam(read(seam_path), seam_path)
        findings += seam_findings
        scopes = seam.scopes or None
        if not map_paths and seam.maps_dir:
            if not os.path.isdir(seam.maps_dir):
                findings.append(Finding("error", seam_path, 1,
                                        f"the screen-map directory {seam.maps_dir} "
                                        "does not exist"))
            else:
                map_paths = sorted(os.path.join(seam.maps_dir, name)
                                   for name in os.listdir(seam.maps_dir)
                                   if name.endswith(".md") and name.lower() != "readme.md")
                if not map_paths:
                    findings.append(Finding("warning", seam_path, 1,
                                            f"the screen-map directory {seam.maps_dir} "
                                            "holds no map"))
    if not seam_path and not map_paths:
        return None
    maps, broken = [], False
    for map_path in map_paths:
        smap, map_findings = parse_screen_map(read(map_path), map_path, scopes)
        findings += map_findings
        broken |= any(f.level == "error" for f in map_findings)
        maps.append(smap)
    apps = [m.app for m in maps if m.app]
    for app in {a for a in apps if apps.count(a) > 1}:
        findings.append(Finding("error", seam_path or map_paths[0], 1,
                                f"two screen maps have the root '{app}'"))
        broken = True
    atlas = Atlas(scopes, maps)
    findings += map_hits(atlas)
    # Placements checked against a broken map would mislead; report the map instead.
    return None if broken else atlas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a requirements file and its screen-map placements.")
    parser.add_argument("requirements", nargs="?", help="docs/product/<epic>-<slug>.md")
    parser.add_argument("--seam", help="the design seam file, .claude/design.md")
    parser.add_argument("--screen-map", action="append", default=[],
                        help="a screen map; repeatable; default: every map the seam names")
    args = parser.parse_args(argv)
    if not (args.requirements or args.seam or args.screen_map):
        parser.error("give a requirements file, --seam, --screen-map, or a combination")

    findings: list[Finding] = []
    try:
        atlas = load_atlas(args.seam, args.screen_map, findings)
        if args.requirements and (args.seam or args.screen_map):
            no_maps = not any(f.level == "error" for f in findings) and (
                atlas is None or not atlas.maps)
            if no_maps:
                findings.append(Finding(
                    "error", args.seam or args.screen_map[0], 1,
                    "no screen map was loaded, so the placements cannot be checked; give the "
                    "seam a '- Screen maps: `<directory>/`' line whose directory holds the "
                    "maps"))
        if args.requirements:
            findings += check_requirements(read(args.requirements), args.requirements, atlas)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    for finding in findings:
        print(finding)
    counts = {level: sum(f.level == level for f in findings)
              for level in ("error", "candidate", "warning")}
    notes = []
    if args.requirements and not args.seam:
        notes.append("scopes not checked against a vocabulary (no --seam)")
    if args.requirements and (atlas is None or not atlas.maps):
        notes.append("placements not checked against a map")
    print(f"{counts['error']} error(s), {counts['candidate']} UX-10 candidate(s), "
          f"{counts['warning']} warning(s)" + (f"; {'; '.join(notes)}" if notes else ""))
    if counts["error"]:
        return 1
    return 3 if counts["candidate"] else 0


if __name__ == "__main__":
    sys.exit(main())
