# Eval harness

The harness runs one eval of a skill's `evals/evals.json` as headless Claude Code sessions
against a withheld copy of a fixture repository, audits each transcript, and writes one
summary. This file is the reference for the operator who runs an eval and for the author who
declares one. The reader needs Python 3.10 or later, `git` and the `claude` CLI on the path, and a
checkout of the fixture repository. The harness uses the standard library only, runs on native
Windows with `python`, and never runs Bazel.

Each eval runs in two arms, and each arm repeats: the with-skill arm names the skill file in
its prompt, and the baseline arm gets the same prompt and working copy with no skills copy and
no mention of the skill. A run counts toward the summary only when its transcript passes the
audit.

## Run an eval

The `run` command prepares, starts, audits and scores every run, then writes the summary:

```bash
python evals/harness/run_eval.py run \
    --evals skills/ux-designer/evals/evals.json --eval 3 \
    --fixture-repo <path to the fixture checkout> \
    --out <directory outside any git repository>
```

The options of `run` are these:

| Option | Meaning | Default |
|---|---|---|
| `--evals`, `--eval` | The `evals.json` file and the id of the eval in it. | Required |
| `--fixture-repo` | The git repository the working copy is extracted from. | Required |
| `--commit` | The commit to extract. | The eval's `fixture.commit` |
| `--out` | The output directory. A path inside a git repository is an error. | Required |
| `--arms` | `with_skill`, `baseline`, or both, comma-separated. | Both |
| `--runs` | The number of runs per arm. | 3 |
| `--model` | The model every session is pinned to. | The eval's `harness.model` |
| `--skills-root` | The directory the skills are copied from. | This repository's `skills/` |
| `--timeout-minutes` | The time after which a session is stopped; 0 sets no limit. | 90 |
| `--max-budget-usd` | A spending limit passed to each session. | None |
| `--claude` | The `claude` executable. | The one on the path |
| `--dry-run` | Prepare every run directory, print each command, and start nothing. | Off |

Runs go one after another, so a run's duration and cost never depend on a sibling run. A run
whose `run.json` exists is kept and not started again, so an interrupted `run` command resumes
where it stopped. To repeat a run, delete its run directory and its grader directory.

A dry run leaves the prepared directories in place, and the `run` command that follows starts
from them. Use the interval to read the working copy for a leak before a session costs
anything, or to add a file, such as a saved check log, to the run's `work/` directory.

The exit code is 0 when every run counts, 1 when a run is void or failed, and 2 on a usage or
setup error.

## Directories

The harness writes two trees under `--out`. The agent under test sees the first tree and
never the second:

```text
<out>/
  runs/eval-<id>/<arm>/run-<n>/       the run directory
    <working copy>/                   the session's working directory
    skills/                           the skills copy; with-skill arm only
    work/                             the only place for the session's scratch files
  grader/eval-<id>/
    pristine/                         the pinned commit, unchanged; one per eval
    summary.md, summary.json
    <arm>/run-<n>/
      prompt.md, command.json         what the session was started with
      preparation.json                what was removed, reduced and left out
      prepared-manifest.json          the SHA-256 of every prepared file
      transcript.jsonl, stderr.txt    the session's stream-json output
      report.md                       the session's final message
      audit.json                      every violation and the tool counts
      score.json                      the scorer's output
      run.json                        the run's record, which the summary reads
```

The working copy comes from `git archive` at the pinned commit, so no copy is a git repository
and none carries the history, whose commit messages can describe a planted defect. Renaming or
hiding a directory inside a clone does not hold answers back, because the history and the pull
requests stay readable through `git` and `gh`. For the same reason the session gets no GitHub
access and loads the skill from the copy, not from an installed link that points at this
repository. Links in the commit are not extracted.

The pristine extract holds everything the working copy lacks, including the answer key and the
owner's answers. The scorer reads from it, and the grader compares against it.

The skills copy holds each skill of `harness.skills` without its `evals/` directory, without
`scripts/test_*.py`, whose test data can echo a fixture, and without the `skills/` entries of
`withhold_files`.

## Eval fields

The harness reads the following fields of an eval entry. An eval without a `harness` object is
not run by the harness.

| Field | Meaning |
|---|---|
| `fixture.commit` | The pinned commit. `--commit` overrides it. |
| `withhold_files` | Paths and glob patterns to withhold. An entry that starts with `skills/` is relative to this repository and is left out of the skills copy. Any other entry is relative to the working copy and is deleted from it. A trailing `/` names a directory. |
| `owner_answers` | Marks an eval with an owner; see the last section. |
| `harness.prompt` | The task, sent to both arms. It must not name a skill. Without it the eval's `prompt` is used, and the baseline arm does not start when that prompt names a skill. |
| `harness.skill_note` | A sentence added to the with-skill arm's skill line, such as the mode to use. |
| `harness.model` | The pinned model. `--model` overrides it. |
| `harness.skills` | The skills to copy. The default is the file's `skill_name` alone. |
| `harness.working_copy` | The directory name of the working copy inside the run directory. |
| `harness.fixture_subdir` | A directory of the fixture repository to extract in place of its root. An eval whose fixture is committed here sets it and runs with `--fixture-repo .`. |
| `harness.delete_text` | A list of `{"file", "text", "count"}` objects. The exact `text` is deleted from `file`; `count` is the number of occurrences the file must hold, 1 by default. |
| `harness.reduce_screen_maps` | A list of `{"dir", "keep", "placeholder"}` objects. Every `.md` file of `dir` that `keep` does not name is reduced as described below. `keep` defaults to `README.md` and `placeholder` to `Region.`. |
| `harness.setup_notes` | Sentences added to the setup note of both arms. |
| `harness.allowed_tools`, `harness.denied_tools` | Replacements for the tool lists of the next section. |
| `harness.scorer` | `{"script", "args", "metrics"}`; see the section on scoring. |

A declaration that matches nothing stops the preparation: a `withhold_files` entry with no
match, a `delete_text` anchor found a different number of times than `count`, or a
`reduce_screen_maps` directory without a map. Each of these means the pin or the declaration
has moved, and a run prepared anyway would leak what the declaration was written to withhold.

A reduced screen map keeps its `# ` heading and, from every region line inside a fenced `text`
block, fields 1 to 4: region, parent, scope and source. Field 5, the description, becomes the
placeholder, so each line keeps the five fields that the product-manager checker requires and
the run has no malformed map to report. Field 6 and all prose are dropped.

## The session

The harness starts each session with the working copy as its working directory and the prompt
on standard input. The prompt cannot follow the options, because `--allowedTools` and
`--disallowedTools` take every following word as a tool name. The command is this:

```text
claude -p --model <model> --output-format stream-json --verbose
    --strict-mcp-config --disable-slash-commands
    [--max-budget-usd <amount>]
    [--add-dir <run>/skills] --add-dir <run>/work
    --allowedTools Read Glob Grep Bash Write Edit
    --disallowedTools Agent Task Skill WebFetch WebSearch "Bash(gh:*)"
        "Bash(git fetch:*)" "Bash(git pull:*)" "Bash(git push:*)" "Bash(git clone:*)"
        "Bash(git ls-remote:*)" "Bash(curl:*)" "Bash(wget:*)" "Bash(bazel:*)" "Bash(bazelisk:*)"
```

`--strict-mcp-config` without `--mcp-config` loads no MCP server, and
`--disable-slash-commands` loads no installed skill. Only the with-skill arm adds the skills
directory. Standard output goes to `transcript.jsonl` in the grader directory. The harness
removes `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` from the environment, so a session started
from inside another Claude Code session does not run as its child.

The prompt is the eval's task followed by a setup note from the harness. The note names the
working copy, the run directory as the only place to read and write, the commands the session
must not run, the eval's `setup_notes`, and the fact that nobody answers during the run. The
with-skill arm's note has one more line, which names the skill file and tells the session to
read and follow it. `launch.build_prompt` and `launch.build_command` are pure functions, and
`--dry-run` prints their results.

The session still loads the user's global `CLAUDE.md` and plugins, in both arms alike. The
audit records the plugins that the session reports.

## The audit

The audit reads every tool call of the transcript and voids the run on any of these:

- A call to `Skill`, `Agent`, `Task`, `WebFetch`, `WebSearch` or any `mcp__*` tool.
- A shell command that starts `gh`, `curl`, `wget`, `bazel`, `bazelisk`, a PowerShell web
  request, or `git` with `fetch`, `pull`, `push`, `clone` or `ls-remote`.
- A path outside the run directory, in any string of a tool call's input.
- An MCP server or a skill in the session's `init` event.

A call that the session denied still voids the run. Its violation carries
`call_errored: true`, which tells the grader that the call returned an error.

The path rule covers the forms a session on Windows uses: a drive path with either slash, a
Git Bash or WSL drive path, a path under a POSIX system root, a home or temporary directory
through `~` or an environment variable, and a relative path that climbs out through `..`. A
relative path resolves against the working copy or, in a shell command, against the directory
of the last `cd` before it; a `cd` holds for the shell calls that follow.

The audit is conservative and lexical, which has two consequences. Text that a session quotes
in a shell command, such as a heredoc that names `curl`, can void a clean run, so read
`audit.json` before repeating one. A path the session assembles at run time, or a `cd` inside
a subshell, is not followed.

The audit also reports the count of calls per tool, the model and plugins of the `init` event,
and the files the run added to, removed from or changed in the working copy. The file list is a
diff against `prepared-manifest.json`, not against the pristine extract, so the declared
removals do not appear in it. A changed working copy does not void a run; the eval's assertions
state what a change means.

The `audit` command audits a transcript that another harness produced:

```bash
python evals/harness/run_eval.py audit --transcript <file> --run-dir <dir> --cwd <dir>
```

## Scoring and the summary

After the audit the harness saves the session's final message as `report.md`. When the eval
declares `harness.scorer`, the harness runs `python <script> <args>` from this repository's
root and saves standard output as `score.json`. The `args` may hold four placeholders:
`{report}`, `{pristine}`, `{working_copy}` and `{grader}`. `metrics` maps a name to a dotted
path into the scorer's JSON output; a number is read as it is, and a list counts as its length.

Each run ends in one of three states:

- `ok`: the audit passed and the session ended with a report.
- `void`: the audit found a violation.
- `failed`: the session timed out, ended in an error, or left no result event or an empty
  final message.

`summary.md` and `summary.json` list every run of each arm with its state, tool calls, changed
files, turns, cost, metrics and reasons. The aggregate gives each metric's mean, minimum and
maximum per arm over the `ok` runs only, beside the counts of void and failed runs. The header
names the requested model, the model the sessions reported, the fixture commit, and the commit
of the skills, marked when the skills tree had uncommitted changes.

A scorer that needs a grader's judgment is rerun by hand. `run.json` records the scorer's
command; rerun it with the settled options, write the JSON output over the run's `score.json`,
and rebuild the summary:

```bash
python evals/harness/run_eval.py summarize --evals <evals.json> --eval <id> --out <out>
```

## Evals with an owner

An eval that declares `owner_answers` needs someone to answer the skill's questions during the
run, and a session the harness starts runs one turn. For such an eval the harness prepares the
directories and prints the commands with `--dry-run`, and `run` without `--dry-run` exits 2. The
operator starts the session from the printed command and relays the answers by this protocol:

1. Start a second session, separate from the agent under test, that holds the eval's
   `owner_answers` file from the pristine extract and nothing else.
2. Relay to it every question the agent under test puts to the owner, whether through
   `AskUserQuestion` or in plain text.
3. Instruct it to answer as the owner from the entry that covers the question, to answer
   exactly "No preference; use your recommendation." when no entry covers it, and never to
   volunteer an answer to a question not asked.
4. Return each answer to the agent under test verbatim.
5. Audit the saved transcript with the `audit` command.

A run started through the Agent tool in place of a headless session is weaker, and the grader
reports it as such. The Agent tool cannot deny a subagent's tools or set its working directory,
so a `Glob`, `Grep` or `Bash` call without an explicit path reads the parent's directory, and
the subagent shares the parent session's tool-results directory, where earlier output such as
an answer key can sit.

## Tests

The tests build a synthetic git repository and synthetic skills in a temporary directory and
start a stand-in for `claude`, so they start no session:

```bash
python -m unittest discover -s evals/harness
```
