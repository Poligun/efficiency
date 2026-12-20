"""Prepare the directories of one run: a pristine extract, a working copy and a skills copy.

Everything the agent under test may read sits in the run directory. The pristine extract
and the manifest of the prepared working copy sit in the grader's directory. Stdlib only.
"""

from __future__ import annotations

import fnmatch
import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile

from spec import EvalSpec

WORK_DIR = "work"
SKILLS_DIR = "skills"


class PrepareError(RuntimeError):
    """The run directory cannot be prepared as the eval declares."""


def enclosing_git_repository(path: str) -> str | None:
    """The nearest ancestor of path, or path itself, that holds a `.git` entry."""
    current = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def extract_commit(repository: str, commit: str, subdir: str, destination: str) -> list[str]:
    """Extract `git archive <commit>[:<subdir>]` into destination; return the links it skipped."""
    treeish = f"{commit}:{subdir}" if subdir else commit
    proc = subprocess.run(["git", "-C", repository, "archive", "--format=tar", treeish], capture_output=True)
    if proc.returncode != 0:
        raise PrepareError(f"git archive {treeish} failed in {repository}: {proc.stderr.decode('utf-8', 'replace').strip()}")
    os.makedirs(destination)
    skipped = []
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
        for member in tar:
            if member.issym() or member.islnk():
                # A link needs a privilege on Windows and could point outside the copy.
                skipped.append(member.name)
                continue
            try:
                tar.extract(member, destination, filter="data")
            except TypeError:  # Python older than 3.12 has no extraction filters.
                tar.extract(member, destination)
    return skipped


def pattern_regex(pattern: str) -> re.Pattern:
    """One glob dialect for the working copy and the skills copy.

    `*` and `?` stay inside one path segment, and a `**` segment stands for any number of
    segments, none included. A trailing `/` is dropped here; the caller reads it as
    "directories only".
    """
    out = []
    for segment in pattern.rstrip("/").split("/"):
        if segment == "**":
            out.append("(?:[^/]+/)*")
            continue
        piece = "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in segment)
        out.append(piece + "/")
    return re.compile("".join(out).rstrip("/") + r"\Z")


def _remove(root: str, pattern: str) -> list[str]:
    regex, only_dirs = pattern_regex(pattern), pattern.endswith("/")
    matches = []
    for directory, dirs, files in os.walk(root):
        below = os.path.relpath(directory, root).replace(os.sep, "/")
        for name in sorted(dirs + ([] if only_dirs else files)):
            rel = name if below == "." else f"{below}/{name}"
            if regex.match(rel):
                matches.append(rel)
        dirs[:] = [d for d in dirs if (d if below == "." else f"{below}/{d}") not in matches]
    if not matches:
        raise PrepareError(f"withhold_files: {pattern} matches nothing in the working copy; the pin or the list has moved")
    for rel in matches:
        path = os.path.join(root, *rel.split("/"))
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    return sorted(matches)


THROUGH_LIMIT = 200  # the most characters a `through` deletion takes after its anchor


def _passages(rel: str, text: str, item: dict) -> list[tuple[int, int]]:
    """The spans a declaration deletes from one file's text.

    With `through`, a span runs from the anchor to the first occurrence of that text on the
    anchor's last line, within THROUGH_LIMIT characters. An anchor without it there stops
    the preparation, so a declaration never deletes more than the end of one line.
    """
    spans, at = [], text.find(item["text"])
    while at >= 0:
        end = at + len(item["text"])
        if item.get("through"):
            line_end = text.find("\n", end)
            window = text[end:min(len(text) if line_end < 0 else line_end, end + THROUGH_LIMIT)]
            stop = window.find(item["through"])
            if stop < 0:
                raise PrepareError(
                    f"delete_text: {rel}: the `through` text does not follow the anchor on its line within {THROUGH_LIMIT} characters; "
                    "the pin or the declaration has moved"
                )
            end += stop + len(item["through"])
        spans.append((at, end))
        at = text.find(item["text"], end)
    return spans


def _delete_text(root: str, item: dict) -> list[dict]:
    """Delete the anchor text from the file, or from the files a glob names; return each file changed with the characters deleted.

    With a glob the count is the total over the files it matches, so an eval can name a
    kind of file without naming the file that holds the text. With `through`, each
    deletion runs from the anchor to the first occurrence of that text after it on the
    same line, inclusive, so an eval can quote the start of a passage and not the passage.
    """
    is_glob = any(c in item["file"] for c in "*?")
    if is_glob:
        regex, files = pattern_regex(item["file"]), []
        for directory, _dirs, names in os.walk(root):
            below = os.path.relpath(directory, root).replace(os.sep, "/")
            files += [rel for rel in ((n if below == "." else f"{below}/{n}") for n in sorted(names)) if regex.match(rel)]
    else:
        files = [item["file"]]
    texts, spans = {}, {}
    for rel in files:
        try:
            with open(os.path.join(root, *rel.split("/")), "rb") as fh:
                data = fh.read()
        except OSError as e:
            raise PrepareError(f"delete_text: {rel}: {e.strerror}") from e
        if item["text"].encode("utf-8") not in data:
            continue
        try:
            texts[rel] = data.decode("utf-8")
        except UnicodeDecodeError:
            # A file that is not UTF-8 cannot be rewritten safely; it is passed over only while it holds no anchor.
            raise PrepareError(f"delete_text: {rel} holds the anchor text and is not UTF-8, so the text cannot be deleted from it") from None
        spans[rel] = _passages(rel, texts[rel], item)
    found = sum(len(v) for v in spans.values())
    if found != item["count"]:
        where = f"{item['file']} ({len(files)} file(s))" if is_glob else item["file"]
        raise PrepareError(f"delete_text: {where} holds the anchor text {found} time(s), not {item['count']}; the pin or the anchor has moved")
    changed = []
    for rel in sorted(spans):
        text, kept, last = texts[rel], [], 0
        for start, end in spans[rel]:
            kept.append(text[last:start])
            last = end
        with open(os.path.join(root, *rel.split("/")), "w", encoding="utf-8", newline="") as fh:
            fh.write("".join(kept) + text[last:])
        changed.append({"file": rel, "characters": sum(end - start for start, end in spans[rel])})
    return changed


def reduce_screen_map(text: str, placeholder: str) -> tuple[str, int]:
    """Keep a screen map's heading and fields 1 to 4 of each region line; return it with the line count.

    Field 5, the description, becomes the placeholder, so each line keeps the five fields
    the product-manager checker requires. Field 6 and all prose are dropped.
    """
    text = text.replace("\r\n", "\n")
    heading = next((line for line in text.split("\n") if line.startswith("# ")), None)
    if heading is None:
        raise PrepareError("reduce_screen_maps: a map has no `# ` heading")
    rows = []
    for block in re.findall(r"```text\n(.*?)```", text, flags=re.S):
        for line in block.split("\n"):
            if line.startswith("#"):
                continue
            parts = line.split(" | ")
            if len(parts) >= 4:
                rows.append(" | ".join(parts[:4] + [placeholder]))
    return heading + "\n\n```text\n" + "\n".join(rows) + "\n```\n", len(rows)


def _reduce_maps(root: str, item: dict) -> dict[str, int]:
    directory = os.path.join(root, *item["dir"].split("/"))
    if not os.path.isdir(directory):
        raise PrepareError(f"reduce_screen_maps: {item['dir']} is not a directory of the working copy")
    done = {}
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md") or name in item["keep"]:
            continue
        path = os.path.join(directory, name)
        with open(path, encoding="utf-8", newline="") as fh:
            reduced, rows = reduce_screen_map(fh.read(), item["placeholder"])
        if rows == 0:
            raise PrepareError(f"reduce_screen_maps: {item['dir']}/{name} reduces to no region line; the map's format has moved")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(reduced)
        done[f"{item['dir']}/{name}"] = rows
    if not done:
        raise PrepareError(f"reduce_screen_maps: {item['dir']} holds no map to reduce")
    return done


def apply_withholding(spec: EvalSpec, working_copy: str) -> dict:
    """Apply the eval's removals, clause deletions and map reductions to the working copy."""
    removed = []
    for pattern in spec.removals:
        removed += _remove(working_copy, pattern)
    text_deleted_in: list[dict] = []
    for item in spec.delete_text:
        text_deleted_in += _delete_text(working_copy, item)
    reduced = {}
    for item in spec.reduce_screen_maps:
        reduced.update(_reduce_maps(working_copy, item))
    return {
        "removed": removed,
        "text_deleted_in": text_deleted_in,
        "screen_maps_reduced": reduced,
    }


def copy_skills(spec: EvalSpec, skills_root: str, destination: str) -> list[str]:
    """Copy the eval's skills without evals/, scripts/test_*.py and the declared withholds.

    Returns the paths left out, relative to the skills root's parent.
    """
    left_out: list[str] = []
    unmatched = set(spec.skill_withholds)
    patterns = [(p, pattern_regex(p)) for p in spec.skill_withholds]

    def withheld(rel: str, is_dir: bool) -> bool:
        parts = rel.split("/")  # skills/<skill>/...
        inside = parts[2:]
        builtin = (
            (is_dir and inside == ["evals"])
            or (is_dir and inside[-1:] == ["__pycache__"])
            or (not is_dir and len(inside) == 2 and inside[0] == "scripts" and fnmatch.fnmatchcase(inside[1], "test_*.py"))
        )
        declared = False
        for pattern, regex in patterns:
            if pattern.endswith("/") and not is_dir:
                continue
            if regex.match(rel):
                declared = True
                unmatched.discard(pattern)
        return builtin or declared

    for skill in spec.skills:
        source = os.path.join(skills_root, skill)
        if not os.path.isfile(os.path.join(source, "SKILL.md")):
            raise PrepareError(f"{source} holds no SKILL.md")

        def ignore(directory: str, names: list[str], _source=source, _skill=skill) -> set[str]:
            out = set()
            below = os.path.relpath(directory, _source).replace(os.sep, "/")
            for name in names:
                rel = "/".join(p for p in ("skills", _skill, "" if below == "." else below, name) if p)
                if withheld(rel, os.path.isdir(os.path.join(directory, name))):
                    out.add(name)
                    if name != "__pycache__":
                        left_out.append(rel)
            return out

        shutil.copytree(source, os.path.join(destination, skill), ignore=ignore)
    if unmatched:
        raise PrepareError(f"withhold_files: {', '.join(sorted(unmatched))} matches nothing in the copied skills")
    return sorted(left_out)


def manifest(root: str) -> dict[str, str]:
    """The SHA-256 of every file under root, by its path relative to root."""
    out = {}
    for directory, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(directory, name)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, root).replace(os.sep, "/")] = hashlib.sha256(fh.read()).hexdigest()
    return out


def ensure_pristine(spec: EvalSpec, repository: str, commit: str, pristine: str) -> list[str]:
    """Extract the pinned commit once per eval; later runs reuse the extract."""
    marker = pristine + ".commit"
    if os.path.isdir(pristine):
        recorded = ""
        if os.path.isfile(marker):
            with open(marker, encoding="utf-8") as fh:
                recorded = fh.read().strip()
        if recorded != commit:
            raise PrepareError(f"{pristine} holds commit {recorded or 'unknown'}, not {commit}; use another --out or delete it")
        return []
    skipped = extract_commit(repository, commit, spec.fixture_subdir, pristine)
    with open(marker, "w", encoding="utf-8") as fh:
        fh.write(commit + "\n")
    return skipped


def prepare_run(spec: EvalSpec, arm: str, pristine: str, run_dir: str, skills_root: str) -> dict:
    """Build run_dir: the working copy, work/ and, for the with-skill arm, skills/."""
    for path in (run_dir, pristine):
        inside = enclosing_git_repository(path)
        if inside:
            raise PrepareError(f"{path} lies inside the git repository {inside}; a run needs a directory outside any repository")
    if os.path.exists(run_dir):
        raise PrepareError(f"{run_dir} exists; delete it, and its grader directory, to run it again")
    if spec.working_copy in (WORK_DIR, SKILLS_DIR) or "/" in spec.working_copy:
        raise PrepareError(f"harness.working_copy: {spec.working_copy!r} must be one directory name other than {WORK_DIR} and {SKILLS_DIR}")
    working_copy = os.path.join(run_dir, spec.working_copy)
    os.makedirs(run_dir)
    shutil.copytree(pristine, working_copy)
    report = apply_withholding(spec, working_copy)
    os.makedirs(os.path.join(run_dir, WORK_DIR))
    report["skills_left_out"] = []
    if arm == "with_skill":
        report["skills_left_out"] = copy_skills(spec, skills_root, os.path.join(run_dir, SKILLS_DIR))
    report["manifest"] = manifest(working_copy)
    return report


def diff_against_manifest(working_copy: str, before: dict[str, str]) -> dict[str, list[str]]:
    """The files a run added to, removed from or changed in the prepared working copy."""
    after = manifest(working_copy)
    return {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": sorted(p for p in set(after) & set(before) if after[p] != before[p]),
    }
