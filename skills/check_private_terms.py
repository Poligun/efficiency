#!/usr/bin/env python3
"""Fail if a public change carries a term harvested from a private source.

This repository is public, and some of its skills are built from private
sibling repositories. A quoted UI string, a copied screen-map line and a
copied element name each reached a public pull request from such a
repository, and a reviewer caught each one by eye. This check does the
comparison mechanically: it harvests terms from the private sources named
by a configuration that lives outside the repository, and reports every
added line of a diff that contains one of them.

What it scans (one of):

- the current branch against `origin/main` (the default);
- `--range A..B`, any range `git diff` accepts;
- `--pr N`, the diff `gh pr diff N` returns;
- `--diff-file FILE`, a unified diff in a file, or `-` for standard input;
- `--tree`, every line of every tracked file, for a whole-repository audit.

Where the terms come from:

- a configuration file: `--config FILE`, else `$PRIVATE_TERMS_CONFIG`, else
  `~/.config/efficiency/private-terms.json`;
- a plain term list, one term per line: `--terms FILE`, else
  `$SCRUB_TERMS_FILE`, else `~/.config/efficiency/scrub-terms.txt` (the list
  `bazel-monorepo/scripts/scrub_check.py` reads).

A file named by a flag or a variable must exist. A configuration or a term
list that lies inside this repository is a usage error, because neither the private paths
nor the harvested terms may be committed. The configuration is JSON:

    {
      "root": "C:/path/to/private-repo",
      "min_length": 8,
      "sources": [
        {"kind": "json-catalog", "path": "web/lang/en.json"},
        {"kind": "json-findings", "path": "**/known-findings.json",
         "fields": ["element"]},
        {"kind": "json-findings", "path": "**/inventory.json",
         "fields": [], "keys_of": ["states"]},
        {"kind": "ts-strings", "path": "web/fixtures/*.ts"},
        {"kind": "markdown-table", "path": "docs/design/screen-maps/*.md"},
        {"kind": "file-names", "path": "web/app/*.tsx"},
        {"kind": "lines", "path": "~/private-terms.txt", "optional": true}
      ]
    }

`path` is a glob (`**` recurses), relative to `root` when `root` is given
and to the configuration file's directory otherwise. A source whose glob
matches no file, or whose files yield nothing, stops the run with exit 3
unless it is marked `optional`.

Harvesters, by `kind`:

- `json-catalog`: every string value of a JSON message catalog. A value
  with ICU placeholders is a term as written and is also split at the
  placeholders.
- `json-findings`: the string values of the named `fields` (default
  `element`, `text`, `name`, `quote`) anywhere in a JSON file, read as
  element names: each name, its selector, the selector's steps and its
  quoted text become terms. `keys_of` adds the keys of the named objects.
- `ts-strings`: string literals, template-literal text and JSX text of a
  TypeScript file. Import specifiers are left out. A literal shaped like an
  element name is also read as one.
- `markdown-table`: the cells of every pipe-delimited row of a Markdown
  file, fenced or not, with the code spans inside them and, for a cell that
  holds a path, its file name. A row that starts with `#` is a comment.
- `file-names`: the base name of every file the glob matches.
- `lines`: one term per line; `#` starts a comment. These terms are taken
  as written, without the filters below.

Terms and lines are compared after the same normalization: Unicode NFKC,
typographic quotes and dashes to ASCII, escaped quotes unescaped, backticks
and the emphasis marks at a word's edge removed, `<br>` read as a space,
case folded, whitespace collapsed. A scanned line also loses its leading
comment, quotation or list marker (`#`, `//`, `>`, `*`) and has its string
escapes read. Consecutive added lines are joined, so a term wrapped across
two lines of prose or of a comment is still found. A harvested term is
dropped when it is shorter than `min_length` (default 8), when it is a
phrase with fewer than two words outside the list of common English and
interface words, or when it is one plain word and not an identifier such as
`orchard-panel` or `OrchardPanel.tsx`. A term matches only at word boundaries. One plain word that
must be caught, such as a codename, belongs in a `lines` source.

Limits. A term matches as a whole, so a long private string quoted with one
word changed is found only through its sub-terms: a sentence of it, a piece
between placeholders, a selector step or a quoted text. Only file content
is scanned. Commit messages, the pull request's title and body, issue text
and review comments are not, so their author keeps them free of private
strings; a pull request records this check's exit code and summary line,
never a finding line, because a finding line carries the term.

The allowlist (`private-terms-allow.json` beside this file, or
`--allowlist FILE`) removes terms the epics agreed are public: rule IDs,
region IDs, state names, check names, generic CSS and DOM words. Each entry
is `{"term": ..., "reason": ...}` or `{"pattern": ..., "reason": ...}`; a
pattern is a regular expression that must match the whole normalized term.
An entry without a reason is a usage error.

Output names the file, the line, the kind of source and the term, and
nothing else from the private source.

Usage:  python check_private_terms.py [--range A..B | --pr N | --tree |
            --diff-file FILE] [--config FILE] [--terms FILE]
            [--allowlist FILE] [--min-length N] [--allow-empty]
Exit:   0 clean · 1 a term was found · 2 usage error · 3 nothing was
        checked: no source is configured, a source yielded nothing, or the
        target has no added line (pass --allow-empty for a change that
        only deletes)
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
DEFAULT_CONFIG = os.path.join("~", ".config", "efficiency", "private-terms.json")
DEFAULT_TERMS = os.path.join("~", ".config", "efficiency", "scrub-terms.txt")
DEFAULT_ALLOWLIST = os.path.join(HERE, "private-terms-allow.json")
DEFAULT_MIN_LENGTH = 8
DEFAULT_FIELDS = ("element", "text", "name", "quote")

EXIT_CLEAN, EXIT_FOUND, EXIT_USAGE, EXIT_NO_SOURCE = 0, 1, 2, 3

# Words that carry no information about where a phrase came from. A phrase
# needs two words outside this list to be kept: "Save changes" and "Shared by"
# are every application's strings.
COMMON_WORDS = frozenset("""
a about above account action actions add added after again all also an and any
are as at back be been before below between both but by can cancel change
changed changes check clear click close closed color colour confirm continue
copy count create current data date day days default delete description
details disable disabled do does done down each edit empty enable enabled end
enter error every file files filter find first for from get go has have help
here hide how if in info into is it item items its last later learn left less
level limit list load loading main make max may menu message min more most
move name need new next no none not now number of off ok on one only open
option options or other out over page pause paused please previous ready
refresh reload remove rename reset result results resume retry right run
running same save saved search see select selected set setting settings show
size so some sort start state status stop stopped submit sure than that the
their then there these this those time title to try type undo up update
updated use used user value view was we were what when where which while who
will with without yes you your
cannot could couldn did didn doesn don failed fetch isn nothing should
always anyway never something they try wasn would yet
button buttons card cards chip chips dialog dialogs field fields icon icons
lists menus switch switches tab tabs
""".split())

IDENTIFIER_SHAPE = re.compile(r"[A-Za-z0-9][-_./#:>][A-Za-z0-9]|[a-z][A-Z]|[A-Za-z]\d|\d[A-Za-z]")
WORD = re.compile(r"[a-z0-9]+")
EDGE_PUNCTUATION = " \t.,;:!?\"'`*()[]{}<>|"
TRANSLATION = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
    "\u2212": "-", "\u00ad": "",
})


class UsageError(Exception):
    """The invocation, the configuration or the allowlist is wrong: exit 2."""


class NoSource(Exception):
    """Nothing was checked: no source, an empty source, or no line: exit 3."""


# --- normalization and filtering -------------------------------------------


LINE_BREAK_TAG = re.compile(r"<br\s*/?>", re.I)
# Emphasis marks at the edge of a word: `**Close**`, `_Close_`, `*Close*`.
EMPHASIS = re.compile(r"(?<![A-Za-z0-9])[*_]+(?=[^\s*_])|(?<=[^\s*_])[*_]+(?![A-Za-z0-9])")
# What opens a comment, a quotation or a list item, before the text itself.
LEADING_MARKER = re.compile(r"^\s*(?:(?:#+|//+|>+|\*+|/\*+)(?:\s+|$))+")


def normalize(text: str) -> str:
    """The form in which terms and scanned lines are compared."""
    text = unicodedata.normalize("NFKC", text).translate(TRANSLATION)
    text = text.replace('\\"', '"').replace("\\'", "'").replace("`", "")
    text = EMPHASIS.sub("", LINE_BREAK_TAG.sub(" ", text))
    return " ".join(text.casefold().split())


def normalize_line(text: str) -> str:
    """A scanned line: its comment, quotation or list marker dropped and its
    escapes read, so that wrapped prose joins into the sentence it holds."""
    return normalize(unescape(LEADING_MARKER.sub("", text)))


def keep(raw: str, min_length: int) -> bool:
    """Whether a harvested term is distinctive enough to indict a line."""
    term = normalize(raw).strip(EDGE_PUNCTUATION)
    if len(term) < min_length:
        return False
    words = WORD.findall(term)
    if not words or not any(any(c.isalpha() for c in w) for w in words):
        return False
    distinctive = sum(1 for word in words if word not in COMMON_WORDS and not word.isdigit())
    if " " in term:
        return distinctive >= 2  # a phrase needs two words that are its own
    return distinctive >= 1 and bool(IDENTIFIER_SHAPE.search(raw.strip(EDGE_PUNCTUATION)))


class Terms:
    """The harvested terms, each with the kind of source it came from."""

    def __init__(self, min_length: int = DEFAULT_MIN_LENGTH):
        self.min_length = min_length
        self.kinds: dict[str, str] = {}
        self.candidates = 0  # every value a harvester offered
        self.dropped = 0  # those the filters refused

    def add(self, raw: str, kind: str, filtered: bool = True) -> None:
        self.candidates += 1
        if filtered and not keep(raw, self.min_length):
            self.dropped += 1
            return
        term = normalize(raw).strip(EDGE_PUNCTUATION)
        if len(term) >= 3:
            self.kinds.setdefault(term, kind)

    def add_phrases(self, raw: str, kind: str) -> None:
        """A value and, when it holds several sentences, each sentence."""
        self.add(raw, kind)
        sentences = re.split(r"(?<=[.!?])\s+", raw.strip())
        if len(sentences) > 1:
            for sentence in sentences:
                self.add(sentence, kind)

    def __len__(self) -> int:
        return len(self.kinds)


# --- harvesters ------------------------------------------------------------

ICU_ARGUMENT = re.compile(r"^\s*\w+\s*(,\s*(plural|select|selectordinal|number|date|time)\b.*)?$", re.S)


ICU_SELECTOR = re.compile(r"^\s*(=\d+|zero|one|two|few|many|other)\s*$")


def icu_text(value: str) -> list[str]:
    """The literal text of a message: the value itself, or, when it holds ICU
    placeholders, the pieces between them, which is what a reader sees."""
    if "{" not in value:
        return [value]
    return [
        piece.replace("#", " ") for piece in re.split(r"[{}]", value)
        if not ICU_ARGUMENT.match(piece) and not ICU_SELECTOR.match(piece)
    ]


def strings_of(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from strings_of(value)
    elif isinstance(node, list):
        for value in node:
            yield from strings_of(value)


def harvest_json_catalog(body: str, terms: Terms, source: dict) -> None:
    for value in strings_of(json.loads(body)):
        pieces = icu_text(value)
        if pieces != [value]:
            terms.add(value, "catalog string")  # the raw message, as a source file quotes it
        for piece in pieces:
            terms.add_phrases(piece, "catalog string")


ELEMENT_SUFFIX = re.compile(r"\s+\(non-text\)$|\s+#\d+$")
QUOTED = re.compile(r'"([^"]+)"')
ELEMENT_NAME = re.compile(r'^[\w.#:\[\]=-]+(?: >> [\w.#:\[\]=-]+)* "[^"]+"')


def harvest_element(name: str, terms: Terms) -> None:
    """An element name as the design checks write it: `selector "text" #n`."""
    for part in name.split(" and "):
        part = part.strip()
        previous = None
        while previous != part:
            previous, part = part, ELEMENT_SUFFIX.sub("", part)
        terms.add(part, "element name")
        selector = QUOTED.sub("", part).strip()
        if selector != part:
            terms.add(selector, "element name")
        steps = [step.strip() for step in selector.split(">>")]
        if len(steps) > 1:
            for step in steps:  # the filter keeps the steps shaped like identifiers
                terms.add(step, "element name")
        for quote in QUOTED.findall(part):
            terms.add_phrases(quote, "quoted text")


def harvest_json_findings(body: str, terms: Terms, source: dict) -> None:
    fields = set(source.get("fields", DEFAULT_FIELDS))
    keys_of = set(source.get("keys_of", ()))

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in fields:
                    for text in strings_of(value):
                        harvest_element(text, terms)
                if key in keys_of and isinstance(value, dict):
                    for name in value:
                        terms.add(name, "inventory key")
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(body))


ESCAPE = re.compile(r"\\(u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", re.S)


def unescape(text: str) -> str:
    def replace(match: re.Match) -> str:
        code = match.group(1)
        if code[0] in "ux" and len(code) > 1:
            try:
                return chr(int(code.strip("ux{}"), 16))
            except (ValueError, OverflowError):
                return " "
        return {"n": " ", "t": " ", "r": " ", "\n": ""}.get(code, code)

    return ESCAPE.sub(replace, text)


def scan_typescript(body: str) -> tuple[list[str], str]:
    """The string literals of a TypeScript source, and the source with its
    strings and comments blanked so that JSX text can be read from it."""
    literals: list[str] = []
    code: list[str] = []
    i, n = 0, len(body)
    while i < n:
        ch = body[i]
        if body.startswith("//", i):
            end = body.find("\n", i)
            i = n if end < 0 else end
        elif body.startswith("/*", i):
            end = body.find("*/", i + 2)
            i = n if end < 0 else end + 2
            code.append(" ")
        elif ch in "'\"":
            j = i + 1
            while j < n and body[j] != ch and body[j] != "\n":
                j += 2 if body[j] == "\\" else 1
            if j >= n or body[j] == "\n":
                code.append(ch)  # an apostrophe in JSX text, not a literal
                i += 1
                continue
            before = "".join(code[-40:]).rstrip()
            if not re.search(r"(\bfrom|\bimport|\bimport\(|\brequire\()$", before):
                literals.append(unescape(body[i + 1:j]))
            code.append('""')
            i = j + 1
        elif ch == "`":
            j, piece = i + 1, []
            while j < n and body[j] != "`":
                if body[j] == "\\":
                    piece.append(body[j:j + 2])
                    j += 2
                elif body.startswith("${", j):
                    literals.append(unescape("".join(piece)))
                    piece, depth, j = [], 1, j + 2
                    while j < n and depth:
                        depth += {"{": 1, "}": -1}.get(body[j], 0)
                        j += 1
                else:
                    piece.append(body[j])
                    j += 1
            literals.append(unescape("".join(piece)))
            code.append('""')
            i = j + 1
        else:
            code.append(ch)
            i += 1
    return literals, "".join(code)


JSX_TEXT = re.compile(r">([^<>{};=()]*[A-Za-z][^<>{};=()]*)(?=</|<[A-Za-z]|\{)")


def harvest_ts_strings(body: str, terms: Terms, source: dict) -> None:
    literals, code = scan_typescript(body)
    for literal in literals:
        for piece in icu_text(literal):
            terms.add_phrases(piece, "string literal")
        if " >> " in literal or ELEMENT_NAME.match(literal):
            harvest_element(literal, terms)
    for text in JSX_TEXT.findall(code):
        terms.add_phrases(text, "JSX text")


MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
CODE_SPAN = re.compile(r"`([^`]+)`")


def harvest_markdown_table(body: str, terms: Terms, source: dict) -> None:
    for line in body.splitlines():
        # A pipe inside a code span is prose about the format, not a delimiter.
        line = CODE_SPAN.sub(lambda span: span.group(0).replace("|", "\0"), line)
        if line.count("|") < 2 or line.lstrip().startswith("#"):
            continue  # prose, or a comment line that names the fields
        for cell in line.strip().strip("|").split("|"):
            cell = MARKDOWN_LINK.sub(r"\1", cell.replace("\0", "|").strip())
            if not cell or re.fullmatch(r":?-{2,}:?", cell):
                continue
            for span in CODE_SPAN.findall(cell):
                terms.add(span, "table cell")
            cell = cell.replace("`", "").replace("**", "")
            terms.add_phrases(cell, "table cell")
            if "/" in cell and " " not in cell:
                terms.add(cell.rsplit("/", 1)[1], "file name")


def harvest_lines(body: str, terms: Terms, source: dict) -> None:
    for line in body.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.add(line, "listed term", filtered=False)


HARVESTERS = {
    "json-catalog": harvest_json_catalog,
    "json-findings": harvest_json_findings,
    "ts-strings": harvest_ts_strings,
    "markdown-table": harvest_markdown_table,
    "lines": harvest_lines,
    "file-names": None,  # reads names, not contents
}


def expand(path: str, base: str) -> list[str]:
    path = os.path.expandvars(os.path.expanduser(path))
    if not os.path.isabs(path):
        path = os.path.join(base, path)
    return sorted(p for p in glob.glob(path, recursive=True) if os.path.isfile(p))


def harvest(sources: list[dict], base: str, terms: Terms) -> None:
    for number, source in enumerate(sources, 1):
        kind, path = source.get("kind"), source.get("path")
        if kind not in HARVESTERS:
            raise UsageError(f"source {number}: unknown kind {kind!r}; known kinds: {', '.join(sorted(HARVESTERS))}")
        if not isinstance(path, str) or not path:
            raise UsageError(f"source {number} ({kind}): no path")
        files = expand(path, base)
        if not files:
            if source.get("optional"):
                continue
            raise NoSource(f"source {number} ({kind}) matches no file: {path}")
        before = terms.candidates
        for name in files:
            if kind == "file-names":
                terms.add(os.path.basename(name), "file name")
                continue
            try:
                with open(name, encoding="utf-8-sig", errors="replace") as handle:
                    HARVESTERS[kind](handle.read(), terms, source)
            except (OSError, json.JSONDecodeError) as error:
                raise UsageError(f"source {number} ({kind}): cannot read {name}: {error}") from error
        if terms.candidates == before and not source.get("optional"):
            raise NoSource(f"source {number} ({kind}) matches {len(files)} file(s) and yields nothing: {path}")


# --- configuration and allowlist -------------------------------------------


def inside_repository(path: str) -> bool:
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(REPO)]) == os.path.realpath(REPO)
    except ValueError:  # another drive
        return False


def locate(explicit: str | None, variable: str, default: str, what: str) -> str | None:
    """A file named by a flag or a variable must exist; the default may not."""
    for candidate in (explicit, os.environ.get(variable)):
        if candidate:
            path = os.path.expanduser(candidate)
            if not os.path.isfile(path):
                raise UsageError(f"{what} not found: {candidate}")
            return path
    path = os.path.expanduser(default)
    return path if os.path.isfile(path) else None


def load_terms(config: str | None, term_list: str | None, min_length: int | None) -> Terms:
    if config is None and term_list is None:
        raise NoSource(
            "no private source is configured. Name a configuration with --config or "
            f"$PRIVATE_TERMS_CONFIG (default {DEFAULT_CONFIG}), or a term list with --terms "
            f"or $SCRUB_TERMS_FILE (default {DEFAULT_TERMS})"
        )
    terms = Terms(min_length or DEFAULT_MIN_LENGTH)
    if config is not None:
        if inside_repository(config):
            raise UsageError(f"the configuration lies inside this repository, where it could be committed: {config}")
        try:
            with open(config, encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as error:
            raise UsageError(f"cannot read the configuration {config}: {error}") from error
        if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
            raise UsageError(f"the configuration {config} has no \"sources\" list")
        if min_length is None and "min_length" in data:
            terms.min_length = int(data["min_length"])
        base = os.path.dirname(os.path.abspath(config))
        if data.get("root"):
            base = os.path.join(base, os.path.expandvars(os.path.expanduser(data["root"])))
        harvest(data["sources"], base, terms)
    if term_list is not None:
        if inside_repository(term_list):
            raise UsageError(f"the term list lies inside this repository, where it could be committed: {term_list}")
        harvest([{"kind": "lines", "path": glob.escape(os.path.abspath(term_list))}], HERE, terms)
    if not terms:
        raise NoSource("the configured sources yielded no term")
    return terms


def apply_allowlist(terms: Terms, path: str | None) -> int:
    """Remove the agreed public terms; return how many were removed."""
    if path is None:
        return 0
    try:
        with open(path, encoding="utf-8-sig") as handle:
            entries = json.load(handle).get("entries", [])
    except (OSError, json.JSONDecodeError, AttributeError) as error:
        raise UsageError(f"cannot read the allowlist {path}: {error}") from error
    literal, patterns = set(), []
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not str(entry.get("reason", "")).strip():
            raise UsageError(f"allowlist entry {number} has no reason")
        if ("term" in entry) == ("pattern" in entry):
            raise UsageError(f"allowlist entry {number} needs exactly one of \"term\" and \"pattern\"")
        if "term" in entry:
            literal.add(normalize(entry["term"]).strip(EDGE_PUNCTUATION))
        else:
            try:
                patterns.append(re.compile(entry["pattern"]))
            except re.error as error:
                raise UsageError(f"allowlist entry {number}: bad pattern: {error}") from error
    allowed = [t for t in terms.kinds if t in literal or any(p.fullmatch(t) for p in patterns)]
    for term in allowed:
        del terms.kinds[term]
    return len(allowed)


# --- the scan --------------------------------------------------------------


class Matcher:
    """Finds terms in normalized text at word boundaries.

    Terms are indexed by their first word, so a line costs one lookup per
    word in it and not one comparison per term.
    """

    def __init__(self, terms: Terms):
        self.kinds = terms.kinds
        self.index: dict[str, list[tuple[str, int]]] = {}
        for term in terms.kinds:
            first = WORD.search(term)
            if first:
                self.index.setdefault(first.group(0), []).append((term, first.start()))

    def find(self, text: str) -> list[tuple[int, str]]:
        found = []
        for word in WORD.finditer(text):
            for term, offset in self.index.get(word.group(0), ()):
                start = word.start() - offset
                end = start + len(term)
                if start < 0 or not text.startswith(term, start):
                    continue
                if term[-1].isalnum() and end < len(text) and text[end].isalnum():
                    continue
                if term[0].isalnum() and start > 0 and text[start - 1].isalnum():
                    continue
                found.append((start, end, term))
        found.sort(key=lambda hit: (hit[0], hit[0] - hit[1]))
        longest, covered = [], -1
        for start, end, term in found:
            if end > covered:
                longest.append((start, term))
                covered = end
        return longest


HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def added_lines(diff: str):
    """Yield (path, line number, text) for every added line of a unified diff.

    A hunk header states how many lines the hunk holds, and that many lines
    are read as its body. A file header is looked for only between hunks, so
    an added line whose text starts with `++ ` is not read as one.
    """
    path, number, old_left, new_left = None, 0, 0, 0
    for line in diff.splitlines():
        if old_left > 0 or new_left > 0:
            if line.startswith("+"):
                if path is not None:
                    yield path, number, line[1:]
                number += 1
                new_left -= 1
            elif line.startswith("-"):
                old_left -= 1
            elif not line.startswith("\\"):  # "\ No newline at end of file"
                number += 1
                old_left -= 1
                new_left -= 1
            continue
        hunk = HUNK.match(line)
        if hunk:
            old_left = int(hunk.group(1)) if hunk.group(1) is not None else 1
            number = int(hunk.group(2))
            new_left = int(hunk.group(3)) if hunk.group(3) is not None else 1
        elif line.startswith("+++ "):
            name = line[4:].split("\t")[0].strip().strip('"')
            path = None if name == "/dev/null" else re.sub(r"^b/", "", name)


def tree_lines(root: str):
    """Yield (path, line number, text) for every line of every tracked file."""
    listing = run(["git", "-c", "core.quotepath=off", "-C", root, "ls-files", "-z"])
    for relative in sorted(name for name in listing.split("\0") if name):
        try:
            with open(os.path.join(root, relative), "rb") as handle:
                data = handle.read()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            yield relative, number, line


def scan(lines, matcher: Matcher) -> list[tuple[str, int, str, str]]:
    """Report (path, line, kind, term) for each term in the given lines.

    Consecutive non-blank lines of one file are joined before matching, so a
    term wrapped across lines is found; it is reported at its first line. A
    line that holds only a comment or quotation marker counts as blank.
    """
    hits: list[tuple[str, int, str, str]] = []
    block: list[tuple[int, str]] = []
    block_path = None

    def flush() -> None:
        if not block:
            return
        starts, parts, offset = [], [], 0
        for number, text in block:
            starts.append((offset, number))
            parts.append(text)
            offset += len(text) + 1
        for start, term in matcher.find(" ".join(parts)):
            number = max(n for o, n in starts if o <= start)
            hits.append((block_path, number, matcher.kinds[term], term))
        block.clear()

    for path, number, text in lines:
        text = normalize_line(text)
        if path != block_path or not text or (block and number != block[-1][0] + 1):
            flush()
            block_path = path
        if text:
            block.append((number, text))
    flush()
    return hits


def run(command: list[str], cwd: str | None = None) -> str:
    try:
        done = subprocess.run(command, capture_output=True, check=False, cwd=cwd)
    except OSError as error:
        raise UsageError(f"cannot run {command[0]}: {error}") from error
    if done.returncode != 0:
        detail = done.stderr.decode("utf-8", errors="replace").strip()
        raise UsageError(f"{' '.join(command[:4])} failed: {detail}")
    return done.stdout.decode("utf-8", errors="replace")


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Report added lines that contain a term from a private source.")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--range", help="a range git diff accepts; default origin/main...HEAD")
    target.add_argument("--pr", type=int, help="a pull request number, read with gh pr diff")
    target.add_argument("--diff-file", help="a unified diff in a file, or - for standard input")
    target.add_argument("--tree", action="store_true", help="every line of every tracked file")
    parser.add_argument("--root", default=REPO, help="the repository to read; default: this one")
    parser.add_argument("--config", help=f"the private configuration; else $PRIVATE_TERMS_CONFIG, else {DEFAULT_CONFIG}")
    parser.add_argument("--terms", help=f"a term list; else $SCRUB_TERMS_FILE, else {DEFAULT_TERMS}")
    parser.add_argument("--allowlist", default=DEFAULT_ALLOWLIST, help="the public allowlist; default: beside this file")
    parser.add_argument("--no-allowlist", action="store_true", help="report allowlisted terms as well")
    parser.add_argument("--allow-empty", action="store_true", help="accept a target with no added line, such as a diff that only deletes")
    parser.add_argument("--min-length", type=int, help=f"shortest harvested term kept; default {DEFAULT_MIN_LENGTH}")
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return EXIT_USAGE if error.code else EXIT_CLEAN

    try:
        config = locate(args.config, "PRIVATE_TERMS_CONFIG", DEFAULT_CONFIG, "configuration")
        term_list = locate(args.terms, "SCRUB_TERMS_FILE", DEFAULT_TERMS, "term list")
        terms = load_terms(config, term_list, args.min_length)
        harvested, dropped = len(terms), terms.dropped
        allowlist = None if args.no_allowlist else args.allowlist
        if allowlist and not os.path.isfile(allowlist):
            if allowlist != DEFAULT_ALLOWLIST:
                raise UsageError(f"allowlist not found: {allowlist}")
            allowlist = None
        allowed = apply_allowlist(terms, allowlist)
        if not terms:
            raise NoSource("every harvested term is allowlisted")

        if args.tree:
            lines, what = tree_lines(args.root), "the tracked tree"
        elif args.diff_file:
            if args.diff_file == "-":
                diff = sys.stdin.buffer.read().decode("utf-8", errors="replace")
            else:
                try:
                    with open(args.diff_file, encoding="utf-8", errors="replace") as handle:
                        diff = handle.read()
                except OSError as error:
                    raise UsageError(f"cannot read the diff {args.diff_file}: {error}") from error
            lines, what = added_lines(diff), f"the diff {args.diff_file}"
        elif args.pr is not None:
            diff = run(["gh", "pr", "diff", str(args.pr)], cwd=args.root)
            lines, what = added_lines(diff), f"pull request {args.pr}"
        else:
            spec = args.range or "origin/main...HEAD"
            diff = run(["git", "-c", "core.quotepath=off", "-C", args.root, "diff", "--no-color", "--no-ext-diff", spec])
            lines, what = added_lines(diff), spec
        lines = list(lines)
        if not lines and not args.allow_empty:
            raise NoSource(
                f"no added line in {what}. Commit the work or name the range that holds it; "
                "pass --allow-empty when the change only deletes"
            )
        hits = scan(lines, Matcher(terms))
    except UsageError as error:
        print(f"private-terms: {error}", file=sys.stderr)
        return EXIT_USAGE
    except NoSource as error:
        print(f"private-terms: NOT CHECKED: {error}", file=sys.stderr)
        return EXIT_NO_SOURCE

    summary = (
        f"{len(lines)} line(s) of {what} against {len(terms)} active term(s) "
        f"({harvested} harvested, {dropped} more dropped by the filters, {allowed} allowlisted)"
    )
    if not hits:
        print(f"CLEAN: {summary}")
        return EXIT_CLEAN
    print(f"PRIVATE TERM: {len(hits)} occurrence(s) in {summary}:\n")
    for path, number, kind, term in hits:
        print(f"  {path}:{number}  [{kind}]  {term}")
    print("\nReplace each with a synthetic example, or allowlist it with a reason if it is agreed public.")
    return EXIT_FOUND


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
