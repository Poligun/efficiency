#!/usr/bin/env python3
"""Fail if a skill's instructions leak identifiers from its eval fixtures.

Why this exists: iteration 1 shipped skill files containing examples lifted
straight from the eval target — including a finding keyed to an uncommitted
change and a *fabricated* user quote. An agent could have reproduced several
must-find assertions without reading any code, which quietly invalidates the
benchmark. A hand-run grep caught most of it; a second pass with a wider
pattern list caught seven more. That is exactly the kind of check that should
not depend on remembering the right pattern list.

Terms are derived automatically from the fixtures and ground-truth files, so
adding a new eval target extends the check for free. The review skills'
terms come from the code fixtures of deep-code-review-workspace. The design
skills (product-manager, ux-designer) carry their fixtures under
evals/fixtures, and their terms are those fixtures' catalog strings and
screen-map cells, read with the harvesters of check_private_terms.py. That
script covers the other direction: content of a private sibling repository
in a public change.

Usage:  python check_contamination.py [--verbose]
Exit:   0 clean · 1 contamination found
"""

from __future__ import annotations

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_private_terms  # noqa: E402

SKILLS = ("deep-code-review", "business-logic-review", "repo-index", "product-manager", "ux-designer")
# Skills whose eval fixtures are documents and catalogs under evals/fixtures.
DESIGN_SKILLS = ("product-manager", "ux-designer")

# Files that legitimately name the eval targets: design source and test definitions.
# Everything else is loaded by an agent mid-task and must stay generic.
EXEMPT_DIR_PARTS = ("/meta/", "/evals/", "-workspace/")
# A design skill's script tests are test definitions too: they run the
# checkers on the fixture, so they name its regions on purpose. An evaluation
# that hands an agent the skill directory must withhold them. No other test
# file is exempt.
EXEMPT_TEST = re.compile(r"(product-manager|ux-designer)/scripts/test_[^/]+\.py")

# Seed terms that no amount of derivation would produce, plus obvious repo names.
SEED_TERMS = {
    "ninniku", "poligun", "cel-alert", "billing-service", "AAPL",
    "rust_rules", "renko",
}

IDENT_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+){1,}\b")
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")


def derive_design_terms() -> set[str]:
    """Catalog strings and screen-map cells of the design skills' fixtures.

    The terms come back normalized (case folded), so scan() compares them with
    normalized lines.
    """
    terms = check_private_terms.Terms()
    for skill in DESIGN_SKILLS:
        fixtures = os.path.join(HERE, skill, "evals", "fixtures")
        if not os.path.isdir(fixtures):
            continue
        check_private_terms.harvest(
            [
                {"kind": "json-catalog", "path": "**/lang/*.json", "optional": True},
                {"kind": "markdown-table", "path": "**/screen-maps/*.md", "optional": True},
            ],
            fixtures,
            terms,
        )
    return set(terms.kinds)


def derive_terms(verbose: bool = False) -> set[str]:
    """Pull distinctive identifiers out of fixture source and ground-truth docs."""
    terms = set(SEED_TERMS)

    fixtures = os.path.join(HERE, "deep-code-review-workspace", "fixtures")
    for root, dirs, files in os.walk(fixtures):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for fn in files:
            if not fn.endswith((".py", ".rs", ".go", ".ts", ".proto")):
                continue
            try:
                body = open(os.path.join(root, fn), encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            # Multi-word snake_case identifiers are distinctive enough to matter and
            # rare enough not to false-positive on ordinary prose.
            terms.update(m for m in IDENT_RE.findall(body) if len(m) > 8)

    gt = os.path.join(HERE, "deep-code-review", "meta", "ground-truth")
    if os.path.isdir(gt):
        for fn in os.listdir(gt):
            body = open(os.path.join(gt, fn), encoding="utf-8", errors="replace").read()
            for m in re.findall(r"`([^`\s]+\.(?:rs|py|proto|yaml|ts|go))`", body):
                terms.add(os.path.basename(m))
            terms.update(SHA_RE.findall(body))

    # Generic across the whole ecosystem, or belonging to this skill rather than a
    # fixture. A term only indicts if seeing it in an instruction file would let an
    # agent guess a finding — `mod.rs` and `build.rs` exist in every Rust repo, and
    # `scope_detect.py` is our own script.
    terms -= {
        "repository", "conventions", "occurred_at", "account_id", "amount_cents",
        "requires_python", "application", "description", "properties", "operation_id",
        "scope_detect.py", "check_report.py", "build_benchmark.py",
        "mod.rs", "build.rs", "index.ts", "__init__.py", "main.rs", "lib.rs",
        "openapi.yaml", "pyproject.toml", "conftest.py",
    }
    if verbose:
        print(f"derived {len(terms)} terms", file=sys.stderr)
    return terms


def scan(terms: set[str], design_terms: set[str] = frozenset()) -> list[tuple[str, int, str, str]]:
    hits = []
    pattern = re.compile("|".join(sorted((re.escape(t) for t in terms), key=len, reverse=True)))
    matcher = None
    if design_terms:
        harvested = check_private_terms.Terms()
        harvested.kinds = {term: "fixture" for term in design_terms}
        matcher = check_private_terms.Matcher(harvested)
    for skill in SKILLS:
        base = os.path.join(HERE, skill)
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
            # Compare with forward slashes, or no directory is exempt on Windows.
            rel_root = os.path.relpath(root, HERE).replace(os.sep, "/")
            if any(part in f"/{rel_root}/" for part in EXEMPT_DIR_PARTS):
                continue
            for fn in sorted(files):
                path = os.path.join(root, fn)
                relative = os.path.relpath(path, HERE).replace(os.sep, "/")
                if not fn.endswith((".md", ".py")) or EXEMPT_TEST.fullmatch(relative):
                    continue
                with open(path, encoding="utf-8", errors="replace") as handle:
                    lines = handle.readlines()
                for i, line in enumerate(lines, 1):
                    m = pattern.search(line)
                    if m:
                        hits.append((relative, i, m.group(0), line.strip()[:110]))
                    elif matcher and skill in DESIGN_SKILLS:
                        found = matcher.find(check_private_terms.normalize(line))
                        if found:
                            hits.append((relative, i, found[0][1], line.strip()[:110]))
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # a cp1252 console cannot print every hit
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")

    design_terms = derive_design_terms()
    if args.verbose:
        print(f"derived {len(design_terms)} design-fixture terms", file=sys.stderr)
    hits = scan(derive_terms(args.verbose), design_terms)
    if not hits:
        print("CLEAN — no eval-fixture identifiers in skill instruction files")
        return 0

    print(f"CONTAMINATED — {len(hits)} occurrence(s):\n")
    for path, line, term, text in hits:
        print(f"  {path}:{line}  [{term}]")
        print(f"      {text}")
    print("\nSkill instructions must not name the repos they are evaluated against.")
    print("An agent can reproduce a leaked example without reading code, which makes")
    print("the benchmark measure recall of the instructions rather than of the diff.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
