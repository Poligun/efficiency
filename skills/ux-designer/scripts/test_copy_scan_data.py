#!/usr/bin/env python3
"""Check that copy-scan.json and the tables in copy.md hold the same data (#45).

copy.md specifies the copy scan of rule UX-13 in prose and tables;
copy-scan.json is the machine-readable twin a repository's check reads. These
tests parse the JSON, validate it against the schema copy.md documents, and
compare every list and limit with the markdown tables in both directions.

Usage:  python test_copy_scan_data.py      (stdlib unittest; python3 on POSIX)
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.normpath(os.path.join(HERE, "..", "references"))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
COPY_MD = os.path.join(REFERENCES, "copy.md")
DATA = os.path.join(REFERENCES, "copy-scan.json")
PROSE_CHECKS = os.path.join(
    REPO, "skills", "tech-writing", "scripts", "prose_checks.py")

KIND_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEY_NAME = KIND_NAME
TERMINAL_PERIOD = {"never", "multi"}
PER_KIND = ["terminal-period", "question-mark", "ellipsis"]
# Kinds the instaload check needs by name (coordinator, 2026-12-10).
REQUIRED_KINDS = {"button", "snackbar", "dialog-title", "tooltip",
                  "list-item", "helper"}
# Regex syntax Python accepts and ECMAScript rejects or reads differently.
NON_PORTABLE = ("(?P", "(?i", "(?#", "\\A", "\\Z", "(?<!", "(?<=")

KINDS_HEADER = ["Kind", "Limit", "Terminal period", "Question mark",
                "Ellipsis", "Basis"]
MEASURE_HEADER = ["Element", "Counts as"]
PHRASES_HEADER = ["Group", "Phrases", "House voice"]
PATTERNS_HEADER = ["Key", "Pattern", "Case", "Catches"]
EMOJI_HEADER = ["From", "To", "Block"]
PUNCTUATION_HEADER = ["Key", "Pattern", "House voice"]


def split_row(line: str) -> list[str]:
    """Cells of one markdown table row; an escaped pipe stays in its cell."""
    inner = line.strip()
    inner = inner[1:-1] if inner.startswith("|") and inner.endswith("|") else inner
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def parse_tables(text: str) -> dict[tuple[str, ...], list[list[str]]]:
    """Map each table's header row to its body rows."""
    tables: dict[tuple[str, ...], list[list[str]]] = {}
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if (lines[i].startswith("|") and i + 1 < len(lines)
                and re.match(r"^\|(\s*:?-+:?\s*\|)+\s*$", lines[i + 1])):
            header = tuple(split_row(lines[i]))
            rows = []
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            tables[header] = rows
        else:
            i += 1
    return tables


def code(cell: str) -> str:
    """The content of a cell that is one code span."""
    if cell.startswith("``") and cell.endswith("``"):
        inner = cell[2:-2]
        if inner.startswith(" ") and inner.endswith(" ") and inner.strip():
            inner = inner[1:-1]
        return inner
    if len(cell) >= 2 and cell.startswith("`") and cell.endswith("`"):
        return cell[1:-1]
    raise AssertionError(f"cell is not a code span: {cell!r}")


def code_items(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def yes_no(cell: str) -> bool:
    if cell not in ("yes", "no"):
        raise AssertionError(f"expected yes or no, got {cell!r}")
    return cell == "yes"


def load_prose_checks():
    spec = importlib.util.spec_from_file_location("prose_checks", PROSE_CHECKS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


with open(DATA, encoding="utf-8") as f:
    DATA_TEXT = f.read()
with open(COPY_MD, encoding="utf-8") as f:
    MD_TEXT = f.read()
TABLES = parse_tables(MD_TEXT)


def table(header: list[str]) -> list[list[str]]:
    rows = TABLES.get(tuple(header))
    if rows is None:
        raise AssertionError(f"copy.md has no table with header {header}")
    return rows


class SchemaTest(unittest.TestCase):
    """copy-scan.json parses and matches the schema copy.md documents."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA_TEXT)

    def test_top_level_keys(self):
        self.assertEqual(set(self.data),
                         {"version", "spec", "measure", "kinds", "banned",
                          "punctuation"})
        self.assertEqual(set(self.data["banned"]),
                         {"phrases", "patterns", "emoji_ranges"})
        self.assertEqual(set(self.data["punctuation"]), {"patterns", "per_kind"})

    def test_version_and_spec(self):
        self.assertIs(type(self.data["version"]), int)
        self.assertEqual(self.data["version"], 1)
        spec = os.path.join(REPO, *self.data["spec"].split("/"))
        self.assertEqual(os.path.normpath(spec), COPY_MD)

    def test_measure(self):
        measure = self.data["measure"]
        self.assertEqual(set(measure), {"argument", "plural_number"})
        for name, width in measure.items():
            self.assertIs(type(width), int, name)
            self.assertGreater(width, 0, name)

    def test_kinds(self):
        kinds = self.data["kinds"]
        self.assertTrue(kinds)
        for name, kind in kinds.items():
            with self.subTest(kind=name):
                self.assertRegex(name, KIND_NAME)
                self.assertEqual(set(kind), {"limit", "terminal_period",
                                             "question_mark", "ellipsis"})
                self.assertIs(type(kind["limit"]), int)
                self.assertGreater(kind["limit"], 0)
                self.assertIn(kind["terminal_period"], TERMINAL_PERIOD)
                self.assertIs(type(kind["question_mark"]), bool)
                self.assertIs(type(kind["ellipsis"]), bool)

    def test_required_kinds_present(self):
        self.assertLessEqual(REQUIRED_KINDS, set(self.data["kinds"]))

    def test_phrases(self):
        seen: dict[str, str] = {}
        for group, phrases in self.data["banned"]["phrases"].items():
            self.assertRegex(group, KEY_NAME)
            self.assertTrue(phrases, group)
            for phrase in phrases:
                with self.subTest(group=group, phrase=phrase):
                    self.assertIsInstance(phrase, str)
                    self.assertEqual(phrase, phrase.lower())
                    self.assertEqual(phrase, " ".join(phrase.split()))
                    self.assertNotIn("’", phrase)
                    self.assertNotIn(phrase, seen,
                                     f"also in group {seen.get(phrase)}")
                    seen[phrase] = group

    def _check_patterns(self, patterns, fields):
        keys = []
        for entry in patterns:
            with self.subTest(pattern=entry.get("key")):
                self.assertEqual(set(entry), fields)
                self.assertRegex(entry["key"], KEY_NAME)
                for token in NON_PORTABLE:
                    self.assertNotIn(token, entry["pattern"])
                flags = re.IGNORECASE if entry.get("ignore_case") else 0
                re.compile(entry["pattern"], flags)
                if "ignore_case" in fields:
                    self.assertIs(type(entry["ignore_case"]), bool)
                keys.append(entry["key"])
        self.assertEqual(len(keys), len(set(keys)))
        return keys

    def test_banned_patterns(self):
        self._check_patterns(self.data["banned"]["patterns"],
                             {"key", "pattern", "ignore_case"})

    def test_emoji_ranges(self):
        for pair in self.data["banned"]["emoji_ranges"]:
            with self.subTest(range=pair):
                self.assertEqual(len(pair), 2)
                for bound in pair:
                    self.assertRegex(bound, r"^[0-9A-F]{4,6}$")
                low, high = (int(b, 16) for b in pair)
                self.assertLessEqual(low, high)
                self.assertLessEqual(high, 0x10FFFF)

    def test_punctuation(self):
        keys = self._check_patterns(self.data["punctuation"]["patterns"],
                                    {"key", "pattern"})
        self.assertEqual(self.data["punctuation"]["per_kind"], PER_KIND)
        self.assertFalse(set(keys) & set(PER_KIND))

    def test_punctuation_patterns_match_their_character(self):
        patterns = {p["key"]: re.compile(p["pattern"])
                    for p in self.data["punctuation"]["patterns"]}
        samples = {
            "exclamation": "Saved!",
            "ascii-ellipsis": "Loading...",
            "straight-double-quote": 'Remove "Trips"',
            "straight-apostrophe": "Can't save",
            "en-dash": "Pages 1–5",
            "spaced-em-dash": "Saved — for now",
            "double-hyphen": "Saved -- for now",
            "double-space": "Profile  starred",
            "edge-whitespace": "Profile starred ",
            "space-before-punctuation": "Analyzing …",
            "trailing-colon": "Album:",
        }
        self.assertEqual(set(samples), set(patterns))
        for key, sample in samples.items():
            with self.subTest(key=key):
                self.assertTrue(patterns[key].search(sample))
                self.assertFalse(patterns[key].search("Profile starred"))

    def test_tech_writing_lists_carried_over(self):
        prose_checks = load_prose_checks()
        phrases = self.data["banned"]["phrases"]
        self.assertEqual(sorted(phrases["ai-vocabulary"]),
                         sorted(prose_checks.AI_VOCABULARY))
        third_person = set(phrases["anthropomorphic"])
        for stem in prose_checks.ANTHROPOMORPHIC_STEMS:
            with self.subTest(stem=stem):
                self.assertTrue({stem + "s", stem + "es"} & third_person)
        self.assertEqual(len(third_person),
                         len(prose_checks.ANTHROPOMORPHIC_STEMS))


class TablesMatchDataTest(unittest.TestCase):
    """Every list and limit in copy.md's tables is in the JSON, and back."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA_TEXT)

    def test_kinds_table(self):
        rows = table(KINDS_HEADER)
        from_md = {}
        for row in rows:
            name = code(row[0])
            self.assertNotIn(name, from_md, f"kind {name} listed twice")
            from_md[name] = {
                "limit": int(row[1]),
                "terminal_period": row[2],
                "question_mark": yes_no(row[3]),
                "ellipsis": yes_no(row[4]),
            }
        self.assertEqual(from_md, self.data["kinds"])

    def test_kinds_keep_json_order(self):
        names = [code(row[0]) for row in table(KINDS_HEADER)]
        self.assertEqual(names, list(self.data["kinds"]))

    def test_measure_table(self):
        from_md = {code(row[0]): int(row[1]) for row in table(MEASURE_HEADER)}
        self.assertEqual(from_md, self.data["measure"])

    def test_phrase_tables(self):
        from_md = {}
        for row in table(PHRASES_HEADER):
            from_md[code(row[0])] = code_items(row[1])
        self.assertEqual(from_md, self.data["banned"]["phrases"])

    def test_banned_pattern_table(self):
        from_md = []
        for row in table(PATTERNS_HEADER):
            self.assertIn(row[2], ("ignore", "exact"))
            from_md.append({"key": code(row[0]), "pattern": code(row[1]),
                            "ignore_case": row[2] == "ignore"})
        self.assertEqual(from_md, self.data["banned"]["patterns"])

    def test_banned_patterns_catch_their_examples(self):
        for row in table(PATTERNS_HEADER):
            flags = re.IGNORECASE if row[2] == "ignore" else 0
            pattern = re.compile(code(row[1]), flags)
            for example in re.findall(r'"([^"]+)"', row[3]):
                with self.subTest(key=code(row[0]), example=example):
                    self.assertTrue(pattern.search(example))

    def test_emoji_table(self):
        from_md = []
        for row in table(EMOJI_HEADER):
            bounds = [code(row[0]), code(row[1])]
            for bound in bounds:
                self.assertTrue(bound.startswith("U+"), bound)
            from_md.append([b[2:] for b in bounds])
        self.assertEqual(from_md, self.data["banned"]["emoji_ranges"])

    def test_punctuation_table(self):
        patterns, per_kind = [], []
        for row in table(PUNCTUATION_HEADER):
            key = code(row[0])
            if row[1] == "per kind":
                per_kind.append(key)
            else:
                patterns.append({"key": key, "pattern": code(row[1])})
        self.assertEqual(patterns, self.data["punctuation"]["patterns"])
        self.assertEqual(per_kind, self.data["punctuation"]["per_kind"])

    def test_component_kind_list_names_every_kind(self):
        section = MD_TEXT.split("### Write each component kind to its job", 1)[1]
        section = section.split("\n### ", 1)[0]
        named = []
        for line in section.split("\n"):
            if line.startswith("- "):
                lead = line[2:].split(":", 1)[0]
                named.extend(code_items(lead))
        self.assertEqual(sorted(named), sorted(self.data["kinds"]))


if __name__ == "__main__":
    unittest.main()
