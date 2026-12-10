#!/usr/bin/env python3
"""Verify the ux-designer guideline files against the rule table of ADR 0046 (issue #44).

Instaload's ADR 0046 (docs/adr/0046-design-workflow.md) holds the table of rule
IDs that is the interface between this skill and each app's checks. ADR_RULES
below copies that table: rule ID to the enforcement the ADR names. The script
reads the two guideline files and reports these failures:

- missing: an ADR ID with no rule heading in either file
- duplicate: an ID with more than one rule heading across the two files
- wrong file: a UX ID outside the generic file, or an M3 ID outside the
  Material 3 file
- enforcement: a rule whose first line after its heading is not an
  "Enforced by:" line, or whose line differs from the ADR's enforcement
- unknown ID: an ID in an unknown family, or a new ID that does not continue its
  family's numbering without a gap

A new rule that continues its family is allowed and is listed as a note, so the
session that owns the ADR can add it to the table. The script also confirms that
the generic file's inventory budget table parses, with an integer in every cell.

A rule heading is a level-3 heading of the form "### UX-1: <rule>". Headings
inside fenced code blocks are ignored.

Usage:
  check_guidelines.py [--generic PATH] [--material3 PATH]
                      exit 0 on pass; exit 1 with a report on failure
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), "references")
GENERIC = os.path.join(REFERENCES, "guidelines-generic.md")
MATERIAL3 = os.path.join(REFERENCES, "guidelines-material3.md")

# The rule table of ADR 0046, as of 2026-12-10. IDs are never renumbered; a new
# rule enters here once the ADR's table carries it.
ADR_RULES = {
    "UX-1": "check `overflow`",
    "UX-2": "check `overlap`",
    "UX-3": "check `repetition`",
    "UX-4": "check `inventory`",
    "UX-5": "check `contrast`",
    "UX-6": "lint `logical-properties`",
    "UX-7": "lint `pure-presentation`, Bazel visibility",
    "UX-8": "lint `catalog-only`",
    "UX-9": "judgment",
    "UX-10": "judgment",
    "UX-11": "judgment",
    "UX-12": "judgment",
    "UX-13": "check `copy-scan`",
    "M3-1": "check `spacing-grid`",
    "M3-2": "check `target-size`",
    "M3-3": "check `native-scrollbar`, lint `overflow-primitive`",
    "M3-4": "lint `tokens-only`",
    "M3-5": "lint `component-layer-only`",
    "M3-6": "judgment",
}

# Each family lives in one file: "generic" or "material3".
FAMILY_FILE = {"UX": "generic", "M3": "material3"}

RULE_HEADING = re.compile(r"^###\s+([A-Z][A-Z0-9]*)-(\d+)\s*:\s*\S")
FENCE = re.compile(r"^\s*(```|~~~)")
ENFORCED_BY = re.compile(r"^Enforced by:\s*(.*?)\s*$")

BUDGET_SECTION = "## Inventory budget"
BUDGET_HEADER = ["Surface", "State", "Interactive elements", "Messages", "Words"]


@dataclass
class Rule:
    rule_id: str
    family: str
    number: int
    file: str
    line: int
    enforcement: str | None


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def normalize(enforcement: str) -> str:
    """Collapse whitespace and drop one trailing period."""
    text = " ".join(enforcement.split())
    return text[:-1] if text.endswith(".") else text


def parse_rules(text: str, file: str) -> list[Rule]:
    """Rule headings in one guideline file, each with its Enforced by line."""
    lines = text.splitlines()
    rules = []
    in_fence = False
    for index, line in enumerate(lines):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = RULE_HEADING.match(line)
        if not match:
            continue
        enforcement = None
        for following in lines[index + 1:]:
            if not following.strip():
                continue
            found = ENFORCED_BY.match(following)
            if found:
                enforcement = normalize(found.group(1))
            break
        family, number = match.group(1), int(match.group(2))
        rules.append(Rule(f"{family}-{number}", family, number, file,
                          index + 1, enforcement))
    return rules


def parse_budget(text: str) -> list[dict[str, object]] | None:
    """Rows of the inventory budget table, or None when the table is absent
    or malformed. Each row maps the header names to strings (surface, state)
    and integers (the three maximums)."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip() == BUDGET_SECTION)
    except StopIteration:
        return None
    rows: list[dict[str, object]] = []
    header_seen = False
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if not line.strip().startswith("|"):
            if header_seen and rows:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not header_seen:
            if cells != BUDGET_HEADER:
                continue
            header_seen = True
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        if len(cells) != len(BUDGET_HEADER):
            return None
        row: dict[str, object] = {"Surface": cells[0], "State": cells[1]}
        for name, cell in zip(BUDGET_HEADER[2:], cells[2:]):
            if not cell.isdigit():
                return None
            row[name] = int(cell)
        rows.append(row)
    return rows or None


def check(generic: str, material3: str,
          adr_rules: dict[str, str] = ADR_RULES) -> Report:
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
        where = f"{rule.rule_id} ({rule.file} line {rule.line})"
        home = FAMILY_FILE.get(rule.family)
        if home is None:
            report.errors.append(f"unknown ID: {where} is in no known family "
                                 f"({', '.join(FAMILY_FILE)})")
            continue
        if rule.file != home:
            report.errors.append(f"wrong file: {where} belongs in the {home} "
                                 "file")
        if rule.enforcement is None:
            report.errors.append(f"enforcement: {where} has no 'Enforced by:' "
                                 "line after its heading")
        elif rule.rule_id in adr_rules:
            expected = normalize(adr_rules[rule.rule_id])
            if rule.enforcement != expected:
                report.errors.append(
                    f"enforcement: {where} says '{rule.enforcement}', the ADR "
                    f"says '{expected}'")
        elif not rule.enforcement:
            report.errors.append(f"enforcement: {where} has an empty "
                                 "'Enforced by:' line")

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

    if parse_budget(generic) is None:
        report.errors.append(
            "budget: the generic file's inventory budget table is missing or "
            f"malformed (header {' | '.join(BUDGET_HEADER)}, integer maximums)")

    return report


def format_report(report: Report, adr_rules: dict[str, str] = ADR_RULES) -> str:
    lines = []
    if report.ok:
        lines.append(f"ok: all {len(adr_rules)} rule IDs of ADR 0046 appear "
                     "once, in the right file, with the ADR's enforcement")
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
