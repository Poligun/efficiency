#!/usr/bin/env python3
"""Read the fields of a design seam file, .claude/design.md.

Both design checkers read the seam through this module: this skill's
check_requirements.py, and the ux-designer skill's check_design_note.py, which imports it
from the product-manager skill installed beside it. references/design-seam.md, section
"Parsed lines", defines the lines the checkers read; this module is the reading rule that
section states, so a change to either changes the other.

A field is a top-level list item, "- <Name>: <value>", outside fenced code blocks. Its
value runs over the indented lines that follow it, joined with single spaces, and ends at
a blank line, an unindented line, or an indented list item; a nested list item and its
own continuation lines belong to no field. When a name appears twice, the first item
counts.

Stdlib only.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ITEM_RE = re.compile(r"^- (.*)$")
NESTED_ITEM_RE = re.compile(r"^\s+[-*+] ")
NAME_RE = re.compile(r"^([^:`]+):(.*)$")
BACKTICKED_RE = re.compile(r"`([^`]+)`")


@dataclass
class Field:
    name: str  # the text before the first colon, such as "Scopes"
    value: str  # the text after it, with the continuation lines joined
    line: int  # the line the item starts on, counted from 1


def outside_fences(text: str) -> list[tuple[int, str]]:
    """Numbered lines outside fenced code blocks, trailing whitespace removed."""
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


def items(text: str) -> list[tuple[int, str]]:
    """Each top-level list item as (first line, text with its continuation lines)."""
    found: list[tuple[int, str]] = []
    start = 0
    current: list[str] | None = None

    def close() -> None:
        if current is not None:
            found.append((start, " ".join(current)))

    for number, line in outside_fences(text):
        m = ITEM_RE.match(line)
        if m:
            close()
            start, current = number, [m.group(1).strip()]
        elif (current is not None and line.strip() and line[:1].isspace()
              and not NESTED_ITEM_RE.match(line)):
            current.append(line.strip())
        else:
            close()
            current = None
    close()
    return found


def fields(text: str) -> dict[str, Field]:
    """The seam's fields by name, in file order; the first item of a name counts."""
    out: dict[str, Field] = {}
    for number, item in items(text):
        m = NAME_RE.match(item)
        if m:
            name = m.group(1).strip()
            out.setdefault(name, Field(name, m.group(2).strip(), number))
    return out


def backticked(value: str) -> list[str]:
    """The backticked spans of a field value, in order."""
    return BACKTICKED_RE.findall(value)


def repository_root(seam_path: str) -> str:
    """The repository root: the parent of the seam's directory when that directory is
    .claude, otherwise the seam's own directory."""
    here = os.path.dirname(os.path.abspath(seam_path))
    return os.path.dirname(here) if os.path.basename(here) == ".claude" else here
