#!/usr/bin/env python3
"""Verify the ux-designer guideline files against the rule table of ADR 0046 (issue #44).

Instaload's ADR 0046 (docs/adr/0046-design-workflow.md) holds the table of rule
IDs that is the interface between this skill and each app's checks. ADR_RULES
below copies that table: rule ID to the rule text and the enforcement the ADR
names. The script reads the two guideline files and reports these failures:

- missing: an ADR ID with no rule heading in either file
- duplicate: an ID with more than one rule heading across the two files
- malformed ID: an ID number with a leading zero
- wrong file: a UX ID outside the generic file, or an M3 ID outside the
  Material 3 file
- rule text: a heading whose rule text differs from the ADR's
- enforcement: a rule whose first line after its heading is not an
  "Enforced by:" line, or whose line differs from the ADR's enforcement
- near misses: a rule section with no near-miss list
- unknown ID: an ID in an unknown family, or a new ID that does not continue its
  family's numbering without a gap
- budget: an inventory budget table that is missing, lacks or repeats one of
  the four (surface, state) rows, or holds a maximum that is not a positive
  integer
- measurement: a rule that a check or a lint enforces without exactly one
  measurement subsection, a judgment rule with one, a measurement heading
  that does not name an implementation, a date and a commit, an empty
  measurement subsection, a near-miss list that sits after the measurement
  heading, a level-4 heading of another kind after the measurement heading,
  a rule part with no text of its own, a shared section of the generic file
  (Rule IDs and enforcement, Form factors, Inventory budget) that does not
  end in a level-3 measurement subsection, or measurement headings of one
  file that name different implementations, dates or commits

Each rule holds two kinds of text (issue #76). The rule part comes first:
the Enforced by line, the rule's own text and its near misses. A rule that a
check or a lint enforces then carries one level-4 subsection headed
"#### Measurement (<implementation>, as of <YYYY-MM-DD>, <commit>)", which
holds one implementation's measurement detail. A judgment rule carries none.
A shared section uses the same heading one level up, and every heading that
starts with "Measurement" is held to that form.

A new rule that continues its family is allowed and is listed as a note, so the
session that owns the ADR can add it to the table.

A rule heading is a level-3 heading of the form "### UX-1: <rule>". Its section
runs to the next heading of level 1 to 3, so it includes the rule's level-4
subsections. Headings inside fenced code blocks,
opened by ``` or ~~~, are ignored.

Usage:
  check_guidelines.py [--generic PATH] [--material3 PATH]
                      exit 0 on pass; exit 1 with a report on failure
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), "references")
GENERIC = os.path.join(REFERENCES, "guidelines-generic.md")
MATERIAL3 = os.path.join(REFERENCES, "guidelines-material3.md")

# The rule table of ADR 0046, as of 2026-12-10: ID -> (rule text, enforcement).
# IDs are never renumbered; a new rule enters here once the ADR's table carries
# it. UX-9's text drops the ADR's "(ADR 0040)" suffix, the accepted generic form.
ADR_RULES = {
    "UX-1": ("No text is clipped or overflows its box, in any locale including "
             "the pseudo-locale", "check `overflow`"),
    "UX-2": ("No two text or interactive elements overlap", "check `overlap`"),
    "UX-3": ("The same sentence-length static text appears at most twice in a "
             "state", "check `repetition`"),
    "UX-4": ("A state stays within the inventory budget of interactive "
             "elements, messages and words", "check `inventory`"),
    "UX-5": ("Text and controls meet WCAG AA contrast in both colour schemes",
             "check `contrast`"),
    "UX-6": ("Layout uses logical properties, never left and right",
             "lint `logical-properties`"),
    "UX-7": ("Presentational code is side-effect free",
             "lint `pure-presentation`, Bazel visibility"),
    "UX-8": ("Every user-visible string comes from the catalog",
             "lint `catalog-only`"),
    "UX-9": ("UI text appears only for a consequence or a surprise", "judgment"),
    "UX-10": ("A region sits inside the scope it depends on, as the screen map "
              "records", "judgment"),
    "UX-11": ("A structure pass precedes any mock and states what moves or "
              "goes", "judgment"),
    "UX-12": ("The name of an entity links to that entity", "judgment"),
    "UX-13": ("Copy passes the copy scan: banned phrases, length limits per "
              "component, punctuation", "check `copy-scan`"),
    "M3-1": ("Gaps and padding sit on the 4dp grid", "check `spacing-grid`"),
    "M3-2": ("An interactive target is at least 48×48 CSS pixels",
             "check `target-size`"),
    "M3-3": ("Scrolling goes through the `Scrollable` primitive; no native "
             "scroll bar shows",
             "check `native-scrollbar`, lint `overflow-primitive`"),
    "M3-4": ("Colour, shape, spacing and type come from the system tokens",
             "lint `tokens-only`"),
    "M3-5": ("A screen imports the app's component layer only",
             "lint `component-layer-only`"),
    "M3-6": ("Component choice and containment follow the Material 3 "
             "specification", "judgment"),
}

# Each family lives in one file: "generic" or "material3".
FAMILY_FILE = {"UX": "generic", "M3": "material3"}

RULE_HEADING = re.compile(r"^###\s+([A-Z][A-Z0-9]*)-(\d+)\s*:\s*(\S.*?)\s*$")
SECTION_END = re.compile(r"^#{1,3}\s")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
ENFORCED_BY = re.compile(r"^Enforced by:\s*(.*?)\s*$")
NEAR_MISS_INTRO = "A reviewer leaves these near misses alone:"
LIST_ITEM = re.compile(r"^\s*[-*]\s+\S")

# A heading whose text starts with "Measurement", at any level, and the one
# form such a heading may take: the implementation, the date it was read and
# the commit it was read at.
HEADING = re.compile(r"^(#{1,6})\s+(\S.*?)\s*$")
MEASUREMENT_START = re.compile(r"^Measurement\b")
MEASUREMENT = re.compile(r"^Measurement \(([^,()]*[^,()\s]), as of "
                         r"(\d{4}-\d{2}-\d{2}), ([0-9a-f]{7,40})\)$")
MEASUREMENT_FORM = ("'Measurement (<implementation>, as of <YYYY-MM-DD>, "
                    "<commit>)'")
RULE_MEASUREMENT_LEVEL = 4
SHARED_MEASUREMENT_LEVEL = 3
# The shared sections of the generic file, each of which ends in a level-3
# measurement subsection.
SHARED_SECTIONS = ("Rule IDs and enforcement", "Form factors",
                   "Inventory budget")
JUDGMENT = "judgment"

BUDGET_SECTION = "## Inventory budget"
BUDGET_HEADER = ["Surface", "State", "Interactive elements", "Messages", "Words"]
BUDGET_KEYS = {("page", "base"), ("page", "dialog"),
               ("popup", "base"), ("popup", "dialog")}


@dataclass
class Rule:
    rule_id: str
    family: str
    number: int
    digits: str
    text: str
    file: str
    line: int
    enforcement: str | None
    near_misses: bool
    # Line numbers, 1-based: the near-miss intro, and each level-4
    # measurement heading of the section with whether text follows it.
    near_miss_line: int | None = None
    measurements: list[tuple[int, bool]] = field(default_factory=list)
    # The first level-4 heading of another kind after a measurement heading.
    trailing_subsection: int | None = None
    # Whether the rule part holds text besides the Enforced by line and the
    # near-miss list.
    rule_text: bool = True


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def normalize(text: str) -> str:
    """Collapse whitespace and drop one trailing period."""
    text = " ".join(text.split())
    return text[:-1] if text.endswith(".") else text


def unfenced(lines: list[str]) -> list[bool]:
    """For each line, whether it sits outside a fenced code block. A fence
    closes only on the character that opened it, at least as many times."""
    outside = []
    opener: str | None = None
    for line in lines:
        match = FENCE.match(line)
        if opener is None:
            if match:
                opener = match.group(1)
                outside.append(False)
            else:
                outside.append(True)
            continue
        outside.append(False)
        if (match and match.group(1)[0] == opener[0]
                and len(match.group(1)) >= len(opener)
                and not line.strip()[len(match.group(1)):].strip()):
            opener = None
    return outside


def parse_rules(text: str, file: str) -> list[Rule]:
    """Rule headings in one guideline file, with each rule's Enforced by line
    and whether its section holds a near-miss list."""
    lines = text.splitlines()
    outside = unfenced(lines)
    headings = [i for i, line in enumerate(lines)
                if outside[i] and SECTION_END.match(line)]
    rules = []
    for index in headings:
        match = RULE_HEADING.match(lines[index])
        if not match:
            continue
        end = next((h for h in headings if h > index), len(lines))
        section = [(i, lines[i]) for i in range(index + 1, end) if outside[i]]

        enforcement = None
        for _, following in section:
            if not following.strip():
                continue
            found = ENFORCED_BY.match(following)
            if found:
                enforcement = normalize(found.group(1))
            break

        near_misses = False
        near_miss_line = None
        for position, (number, line) in enumerate(section):
            if line.strip() != NEAR_MISS_INTRO:
                continue
            rest = [l for _, l in section[position + 1:] if l.strip()]
            near_misses = bool(rest) and bool(LIST_ITEM.match(rest[0]))
            near_miss_line = number + 1
            break

        # The level-4 headings split the section: the rule part runs to the
        # first of them, and each measurement subsection to the next.
        subheadings = [(i, HEADING.match(line)) for i, line in section
                       if HEADING.match(line)]
        measurements = []
        trailing = None
        for position, (number, heading) in enumerate(subheadings):
            if not (len(heading.group(1)) == RULE_MEASUREMENT_LEVEL
                    and MEASUREMENT_START.match(heading.group(2))):
                if (measurements and trailing is None
                        and len(heading.group(1)) == RULE_MEASUREMENT_LEVEL):
                    trailing = number + 1
                continue
            stop = (subheadings[position + 1][0]
                    if position + 1 < len(subheadings) else end)
            body = any(line.strip() for i, line in section
                       if number < i < stop)
            measurements.append((number + 1, body))

        part_end = subheadings[0][0] if subheadings else end
        stop = part_end if near_miss_line is None else min(
            part_end, near_miss_line - 1)
        rule_text = any(
            line.strip() and not ENFORCED_BY.match(line)
            for i, line in section if i < stop)

        family, digits = match.group(1), match.group(2)
        rules.append(Rule(f"{family}-{int(digits)}", family, int(digits),
                          digits, match.group(3), file, index + 1,
                          enforcement, near_misses, near_miss_line,
                          measurements, trailing, rule_text))
    return rules


def measurement_headings(text: str, file: str) -> list[str]:
    """Problems with the form of the headings that start with "Measurement",
    at any level: each names an implementation, a real date and a commit."""
    lines = text.splitlines()
    outside = unfenced(lines)
    problems = []
    pins: dict[tuple[str, ...], int] = {}
    for index, line in enumerate(lines):
        heading = HEADING.match(line) if outside[index] else None
        if not heading or not MEASUREMENT_START.match(heading.group(2)):
            continue
        where = f"{file} line {index + 1}"
        found = MEASUREMENT.match(heading.group(2))
        if not found:
            problems.append(f"{where}: '{heading.group(2)}' is not of the "
                            f"form {MEASUREMENT_FORM}")
            continue
        try:
            datetime.date.fromisoformat(found.group(2))
        except ValueError:
            problems.append(f"{where}: '{found.group(2)}' is not a date")
            continue
        pins.setdefault(found.groups(), index + 1)
    if len(pins) > 1:
        named = "; ".join(f"'{', as of '.join(pin[:2])}, {pin[2]}' (line {line})"
                          for pin, line in pins.items())
        problems.append(f"{file}: the measurement headings name "
                        f"{len(pins)} implementations, dates or commits, and "
                        f"one file names one: {named}")
    return problems


def shared_sections(text: str) -> list[str]:
    """Problems with the generic file's shared sections: each is present and
    its last level-3 subsection is a measurement subsection."""
    lines = text.splitlines()
    outside = unfenced(lines)
    headings = [(i, HEADING.match(line)) for i, line in enumerate(lines)
                if outside[i] and HEADING.match(line)]
    problems = []
    for name in SHARED_SECTIONS:
        start = next((position for position, (_, heading) in enumerate(headings)
                      if len(heading.group(1)) == 2
                      and heading.group(2) == name), None)
        if start is None:
            problems.append(f"generic: no '## {name}' section")
            continue
        last = None
        for _, heading in headings[start + 1:]:
            if len(heading.group(1)) <= 2:
                break
            if len(heading.group(1)) == SHARED_MEASUREMENT_LEVEL:
                last = heading.group(2)
        if last is None or not MEASUREMENT_START.match(last):
            problems.append(f"generic: the section '{name}' does not end in a "
                            f"'### ' + {MEASUREMENT_FORM} subsection")
    return problems


def check_structure(rule: Rule, where: str, enforcement: str | None
                    ) -> list[str]:
    """Problems with one rule's split into a rule part and a measurement
    subsection. `enforcement` is what enforces the rule: its own Enforced by
    line, so a line that differs from the ADR's is reported once, as an
    enforcement problem, or the ADR's where the line is missing."""
    problems = []
    if not rule.rule_text:
        problems.append(f"{where} has no rule text between its 'Enforced "
                        "by:' line and its near misses")
    if enforcement is None:
        return problems
    count = len(rule.measurements)
    if normalize(enforcement).lower() == JUDGMENT:
        if count:
            problems.append(f"{where} is a judgment rule and has a "
                            "measurement subsection (line "
                            f"{rule.measurements[0][0]}); no program "
                            "measures it")
        return problems
    if count != 1:
        problems.append(f"{where} is enforced by {normalize(enforcement)} "
                        f"and has {count} measurement subsections; it needs "
                        f"exactly one, headed '#### ' + {MEASUREMENT_FORM}")
        return problems
    line, body = rule.measurements[0]
    if not body:
        problems.append(f"{where} has an empty measurement subsection "
                        f"(line {line})")
    if rule.trailing_subsection is not None:
        problems.append(f"{where} has another level-4 subsection (line "
                        f"{rule.trailing_subsection}) after its measurement "
                        f"heading (line {line}); the measurement subsection "
                        "comes last")
    if rule.near_miss_line is not None and rule.near_miss_line > line:
        problems.append(f"{where} lists its near misses (line "
                        f"{rule.near_miss_line}) after its measurement "
                        f"heading (line {line}); they belong to the rule "
                        "part")
    return problems


def parse_budget(text: str) -> tuple[list[dict[str, object]], list[str]]:
    """Rows of the inventory budget table and the problems found in it.

    Each row maps the header names to strings (surface, state) and integers
    (the three maximums). The table must hold exactly the BUDGET_KEYS rows,
    each once, with positive integer maximums."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip() == BUDGET_SECTION)
    except StopIteration:
        return [], ["no '## Inventory budget' section"]
    rows: list[dict[str, object]] = []
    problems: list[str] = []
    header_seen = False
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if not line.strip().startswith("|"):
            if header_seen:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not header_seen:
            header_seen = cells == BUDGET_HEADER
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        if len(cells) != len(BUDGET_HEADER):
            problems.append(f"row '{line.strip()}' has {len(cells)} cells")
            continue
        row: dict[str, object] = {"Surface": cells[0], "State": cells[1]}
        for name, cell in zip(BUDGET_HEADER[2:], cells[2:]):
            if not re.fullmatch(r"[0-9]+", cell) or int(cell) == 0:
                problems.append(f"{cells[0]}/{cells[1]} {name} '{cell}' is not "
                                "a positive integer")
                continue
            row[name] = int(cell)
        rows.append(row)
    if not header_seen:
        return [], ["no table with the header " + " | ".join(BUDGET_HEADER)]

    keys = [(row["Surface"], row["State"]) for row in rows]
    for key in sorted(set(keys)):
        if keys.count(key) > 1:
            problems.append(f"row {key[0]}/{key[1]} appears {keys.count(key)} "
                            "times")
    for key in sorted(BUDGET_KEYS - set(keys)):
        problems.append(f"row {key[0]}/{key[1]} is missing")
    for key in sorted(set(keys) - BUDGET_KEYS):
        problems.append(f"row {key[0]}/{key[1]} is not a known surface and "
                        "state")
    return rows, problems


def check(generic: str, material3: str,
          adr_rules: dict[str, tuple[str, str]] = ADR_RULES) -> Report:
    """Compare both guideline texts with the ADR's rule table."""
    report = Report()
    rules = parse_rules(generic, "generic") + parse_rules(material3, "material3")

    by_id: dict[str, list[Rule]] = {}
    for rule in rules:
        by_id.setdefault(rule.rule_id, []).append(rule)

    for rule_id in adr_rules:
        if rule_id not in by_id:
            report.errors.append(f"missing: {rule_id} has no rule heading in "
                                 "either guideline file")

    for rule_id, found in by_id.items():
        if len(found) > 1:
            places = ", ".join(f"{r.file} line {r.line}" for r in found)
            report.errors.append(f"duplicate: {rule_id} has {len(found)} rule "
                                 f"headings ({places})")

    for rule in rules:
        where = f"{rule.family}-{rule.digits} ({rule.file} line {rule.line})"
        if rule.digits != str(rule.number):
            report.errors.append(f"malformed ID: {where} has a leading zero; "
                                 f"write {rule.rule_id}")
        home = FAMILY_FILE.get(rule.family)
        if home is None:
            report.errors.append(f"unknown ID: {where} is in no known family "
                                 f"({', '.join(FAMILY_FILE)})")
            continue
        if rule.file != home:
            report.errors.append(f"wrong file: {where} belongs in the {home} "
                                 "file")
        if rule.rule_id in adr_rules:
            text, enforcement = adr_rules[rule.rule_id]
            if normalize(rule.text) != normalize(text):
                report.errors.append(f"rule text: {where} reads "
                                     f"'{rule.text}', the ADR reads '{text}'")
        else:
            enforcement = None
        if rule.enforcement is None:
            report.errors.append(f"enforcement: {where} has no 'Enforced by:' "
                                 "line after its heading")
        elif enforcement is not None:
            if rule.enforcement != normalize(enforcement):
                report.errors.append(
                    f"enforcement: {where} says '{rule.enforcement}', the ADR "
                    f"says '{normalize(enforcement)}'")
        elif not rule.enforcement:
            report.errors.append(f"enforcement: {where} has an empty "
                                 "'Enforced by:' line")
        if not rule.near_misses:
            report.errors.append(f"near misses: {where} has no list after "
                                 f"'{NEAR_MISS_INTRO}'")
        report.errors.extend(
            f"measurement: {problem}" for problem in check_structure(
                rule, where, rule.enforcement or enforcement))

    for text, file in ((generic, "generic"), (material3, "material3")):
        report.errors.extend(f"measurement: {problem}"
                             for problem in measurement_headings(text, file))
    report.errors.extend(f"measurement: {problem}"
                         for problem in shared_sections(generic))

    for family in FAMILY_FILE:
        known = sorted(int(i.split("-")[1]) for i in adr_rules
                       if i.split("-")[0] == family)
        top = known[-1] if known else 0
        new = sorted({r.number for r in rules
                      if r.family == family and r.rule_id not in adr_rules})
        for position, number in enumerate(new):
            rule_id = f"{family}-{number}"
            if number <= top or number != top + 1 + position:
                report.errors.append(
                    f"unknown ID: {rule_id} is not in the ADR and does not "
                    f"continue {family} numbering (next free: "
                    f"{family}-{top + 1 + position})")
                break
            report.notes.append(f"new rule: {rule_id} is not in the ADR's "
                                "table yet; the app sessions add it")

    _, problems = parse_budget(generic)
    report.errors.extend(f"budget: {problem}" for problem in problems)
    return report


def format_report(report: Report,
                  adr_rules: dict[str, tuple[str, str]] = ADR_RULES) -> str:
    lines = []
    if report.ok:
        lines.append(f"ok: all {len(adr_rules)} rule IDs of ADR 0046 appear "
                     "once, in the right file, with the ADR's text and "
                     "enforcement; each rule that a check or a lint enforces "
                     "has one measurement subsection and each judgment rule "
                     "none; the shared sections end in theirs; the budget "
                     "table parses")
    else:
        lines.append(f"FAIL: {len(report.errors)} problem(s)")
        lines.extend(f"  {error}" for error in report.errors)
    lines.extend(f"  note: {note}" for note in report.notes)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--generic", default=GENERIC)
    parser.add_argument("--material3", default=MATERIAL3)
    args = parser.parse_args(argv)
    with open(args.generic, encoding="utf-8") as handle:
        generic = handle.read()
    with open(args.material3, encoding="utf-8") as handle:
        material3 = handle.read()
    report = check(generic, material3)
    print(format_report(report))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
