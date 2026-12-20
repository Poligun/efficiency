# Issues and PRs

Read [docs/issues.md](docs/issues.md) before filing, labeling or closing an
issue, and before opening a PR. It is the working reference for
[ADR 1](docs/decisions/0001-issue-management.md); the ADR wins if they
disagree. The tracker operations themselves (commands, linking, queries) are in
[.claude/tracker.md](.claude/tracker.md). The short version — a summary only;
where it and the doc disagree, the doc wins:

- Five slash-named label families: `type/` (epic, task, bug, idea), bare
  `P0`–`P3` (default `P2`), `area/`, `status/`, `resolution/`.
- Open issue: exactly one type, one status, one priority (ideas carry
  none). Closed issue: exactly one `resolution/*` saying why; the native
  close reason is derived from it (`done` → completed, rest → not planned).
- Titles start with the type in brackets: `[Task] component: ...`.
- Status names the next deliberate action (`backlog`, `needs-spec`,
  `needs-tickets`, `in-flight`, `ready`). In progress, in review, blocked
  and done are never labels — assignee, PR, dependency edges and closing
  carry them.
- Tasks are native sub-issues of their epic. Ideas graduate by rewriting
  the same issue into the epic.
- PR titles: `[#N] component: summary`. PR body first line: `Closes #N` or
  `Part of #N`. Trivial fixes exempt. The PR template carries the shape.
- Issues are thin pointers: research, decisions, plans and vocabulary live
  in the repo; link them, do not restate them.

# Private sources

This repository is public, and some skills are built from private sibling
repositories. The author of a PR built from a private source runs
`python skills/check_private_terms.py` on its diff before review and records
the exit code and the summary line in the Testing section, never a finding
line; exit 3 means that nothing was checked. The check scans file content
only. Commit messages, the PR title and body, and issue text are not scanned,
so the author keeps them free of private strings. The author gives reviewers,
human or agent, the same constraint: a review quotes no string from the
private source and names a finding by file and line. The script's docstring
describes the configuration, which stays outside the repository.
