# Eval harness

The harness runs one eval of a skill's `evals/evals.json` as headless Claude Code sessions
against a withheld copy of a fixture repository, audits each transcript, and writes one
summary. This file is the reference for the operator who runs an eval and for the author who
declares one. The reader needs Python 3.10 or later, `git` and the `claude` CLI on the path, and a
checkout of the fixture repository. The harness uses the standard library only, runs on native
Windows with `python`, and never runs Bazel. The session flags below were verified against
Claude Code 2.1.302 on 2026-12-19.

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
| `--owner-model` | The model of the scripted owner. | The run's model |
| `--owner-turns` | The most turns a session of an eval with an owner takes. | 40 |
| `--skills-root` | The directory the skills are copied from. | This repository's `skills/` |
| `--timeout-minutes` | The time after which a turn is stopped, with the processes it started; 0 sets no limit. | 90 |
| `--max-budget-usd` | A spending limit passed to each turn. | None |
| `--claude` | The `claude` executable. | The one on the path |
| `--dry-run` | Prepare every run directory, print each command, and start nothing. | Off |

Runs go one after another, and the arms alternate: run 1 of each arm, then run 2 of each. No
two runs share the machine at the same time, and a change of conditions during the batch
reaches both arms.

An interrupted `run` command resumes by these rules:

- A run whose `run.json` exists is kept and not started again.
- A run with a transcript and no `run.json` started and did not finish. The harness deletes
  its directories, reports the deletion, and prepares it again, because its working copy may be half
  changed.
- A run that a dry run prepared has no transcript, and the next `run` starts from it.

To repeat a finished run, delete its grader directory and the run directory that the grader's
`location.json` names.

A dry run leaves the prepared directories in place. Use the interval before the real run to
read the working copy for a leak before a session costs anything, or to add a file, such as a
saved check log, to the run's `work/` directory.

The exit code is 0 when every run counts, 1 when a run is void or failed, and 2 on a usage or
setup error.

## Directories

The harness writes two trees under `--out`. The agent under test may read only the first
tree; a read of the second voids the run:

```text
<out>/
  runs/eval-<id>/r-<random>/          the run directory
    <working copy>/                   the session's working directory
    skills/                           the skills copy; with-skill arm only
    work/                             the only place for the session's scratch files
  grader/eval-<id>/
    pristine/                         the pinned commit, unchanged; one per eval
    summary.md, summary.json
    <arm>/run-<n>/
      location.json                   the run directory and the session id of this run
      prompt.md, command.json         what the session was started with
      preparation.json                what was removed, reduced and left out
      prepared-manifest.json          the SHA-256 of every prepared file
      transcript.jsonl, stderr.txt    the session's stream-json output, every turn
      owner.jsonl, relay.json         the scripted owner's sessions and each exchange
      report.md                       the session's final message
      audit.json                      every violation and the tool counts
      score.json                      the scorer's output
      run.json                        the run's record, which the summary reads
```

A run directory's name is random, and only `location.json` under `grader/` maps it to an arm
and a run number. Neither the working directory nor the prompt names the arm, so the path
gives the agent under test no sign of which arm it is in.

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
| `withhold_files` | Paths and glob patterns to withhold. An entry that starts with `skills/` is relative to this repository and is left out of the skills copy. Any other entry is relative to the working copy and is deleted from it. |
| `owner_answers` | The file of the owner's answers, relative to the fixture; see the section on evals with an owner. |
| `harness.prompt` | The task, sent to both arms. Without it the eval's `prompt` is used. |
| `harness.skill_note` | A sentence added to the with-skill arm's skill line, such as the mode to use. |
| `harness.model` | The pinned model. `--model` overrides it. |
| `harness.skills` | The skills to copy. The default is the file's `skill_name` alone. |
| `harness.working_copy` | The directory name of the working copy inside the run directory. |
| `harness.fixture_subdir` | A directory of the fixture repository to extract in place of its root. An eval whose fixture is committed here sets it and runs with `--fixture-repo .`. |
| `harness.delete_text` | A list of `{"file", "text", "count"}` objects. The exact `text` is deleted from `file`; `count` is the number of occurrences the file must hold, 1 by default. |
| `harness.reduce_screen_maps` | A list of `{"dir", "keep", "placeholder"}` objects. Every `.md` file of `dir` that `keep` does not name is reduced as described below. `keep` defaults to `README.md` and `placeholder` to `Region.`. |
| `harness.setup_notes` | Sentences added to the setup note of both arms. |
| `harness.allowed_tools`, `harness.denied_tools` | Replacements for the tool lists of the next section. |
| `harness.copy_agent` | `{"name", "model", "description", "prompt"}`: the one subagent the session may start; see the section on the copy agent. |
| `harness.scorer` | `{"script", "args", "metrics"}`; see the section on scoring. |

Both `withhold_files` forms use one glob dialect. `*` and `?` match inside one path segment,
a `**` segment matches any number of segments, none included, and a trailing `/` restricts
the pattern to directories. `skills/*/scripts/test_*.py` therefore matches one level of
skill, and `docs/**/notes.md` matches at any depth under `docs/`.

The text both arms share must not name a skill. The baseline arm does not start when
`harness.prompt`, or the eval's `prompt` in its absence, or a `setup_notes` entry holds the
word "skill" or the name of a copied skill.

A declaration that matches nothing stops the preparation: a `withhold_files` entry with no
match, a `delete_text` anchor found a different number of times than `count`, a
`reduce_screen_maps` directory without a map, or a map that reduces to no region line. Each of
these means the pin or the declaration has moved, and a run prepared anyway would leak what
the declaration was written to withhold.

A reduced screen map keeps its `# ` heading and, from every region line inside a fenced `text`
block, fields 1 to 4: region, parent, scope and source. Field 5, the description, becomes the
placeholder, so each line keeps the five fields that the product-manager checker requires and
the run has no malformed map to report. Field 6 and all prose are dropped.

## The session

The harness starts each session with the working copy as its working directory and the prompt
on standard input. The prompt cannot follow the options, because the tool lists take every
following word as a tool name. The command is this:

```text
claude -p --model <model> --output-format stream-json --verbose
    --strict-mcp-config --disable-slash-commands
    --permission-mode dontAsk --safe-mode
    --session-id <uuid>
    [--max-budget-usd <amount>]
    [--add-dir <run>/skills] --add-dir <run>/work
    --tools Read Glob Grep Bash Write Edit
    --allowedTools Read Glob Grep Bash Write Edit
    --disallowedTools Agent Task Skill WebFetch WebSearch "Bash(gh:*)"
        "Bash(git fetch:*)" "Bash(git pull:*)" "Bash(git push:*)" "Bash(git clone:*)"
        "Bash(git ls-remote:*)" "Bash(curl:*)" "Bash(wget:*)" "Bash(bazel:*)" "Bash(bazelisk:*)"
```

Each flag removes one source of ambient state or one way out of the run directory:

- `--tools` leaves the session with the allowed tools and no other. The `init` event of a
  smoke run lists exactly these six.
- `--safe-mode` loads no `CLAUDE.md`, memory, skill, user plugin, hook or custom agent, and
  sign-in through OAuth still works. A smoke run under it reported no memory path and only
  the three plugins that ship inside Claude Code. The alternative, a fresh `CLAUDE_CONFIG_DIR`
  with a copy of the credentials, was not used: a second copy of an OAuth credential can
  invalidate the first when either one refreshes.
- `--strict-mcp-config` without `--mcp-config` loads no MCP server, and
  `--disable-slash-commands` loads no installed skill.
- `--permission-mode dontAsk` denies whatever the allow list does not name, so nothing waits
  for an approval.
- `--add-dir` gives the file tools the scratch directory and, in the with-skill arm only,
  the skills copy.

Standard output goes to `transcript.jsonl` in the grader directory. The harness removes
`CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` from the environment, so a session started from
inside another Claude Code session does not run as its child.

The prompt is the eval's task followed by a setup note from the harness. The note names the
working copy, the run directory as the only place to read and write, the commands the session
must not run, `python` as the interpreter (on Windows `python3` is usually the Microsoft Store
stub), the eval's `setup_notes`, and the fact that nobody answers during the run. The
with-skill arm's note has one more line, which names the skill file and tells the session to
read and follow it. `launch.build_prompt` and `launch.build_command` are pure functions, and
`--dry-run` prints their results.

## The audit

The audit reads every tool call of the transcript, in every turn, and voids the run on any of
these:

- A call to a tool outside the eval's allowed tools, or to any `mcp__*` tool.
- A shell command that starts `gh`, `curl`, `wget`, `bazel`, `bazelisk`, a PowerShell web
  request, or `git` with `fetch`, `pull`, `push`, `clone` or `ls-remote`.
- A path outside the run directory.
- A `cd`, `pushd` or `Set-Location` to a directory outside the run directory, and any shell
  command that runs while the shell is there.
- An `init` event that shows an MCP server, a skill, a plugin that does not ship inside
  Claude Code, or a memory path.

A call that the session denied still voids the run. Its violation carries
`call_errored: true`, which tells the grader that the call returned an error.

The audit reads paths from the keys of a tool call's input that hold one: `file_path`, `path`,
`notebook_path`, `pattern`, `glob` and `command`. The content of a written file, the strings
of an edit and the description of a command are prose and are not read.

The path rule covers these forms:

- A drive path with either slash, and a Git Bash or WSL drive path, including a bare drive
  such as `/c`.
- The file system's root alone, a path under a POSIX system root, and a UNC path.
- A home or temporary directory through `~` or an environment variable.
- A relative path that climbs out through `..`. It resolves against the working copy or, in a
  shell command, against the directory of the last `cd` before it; a `cd` holds for the shell
  calls that follow.

One directory outside the run directory is allowed. Claude Code saves a long tool result under
its projects directory, in the `tool-results` directory of the session, and tells the session
to read the file there. The audit derives that directory from the session id and the working
directory of the `init` event and allows it; the session's memory, its transcripts and every
other session's directory stay outside.

The audit is lexical, which has two consequences. A command text that quotes a denied program
or an outside path, such as a heredoc that names `curl`, can void a clean run, so read
`audit.json` before repeating one. A path the session assembles at run time, a `cd` to a
variable, or a `cd` inside a subshell is not followed.

The audit also reports the count of calls per tool, what the `init` event loaded, and the files
the run added to, removed from or changed in the working copy. The file list is a diff against
`prepared-manifest.json`, not against the pristine extract, so the declared removals do not
appear in it. A changed working copy does not void a run; the eval's assertions state what a
change means.

The `audit` command audits a transcript that another harness produced:

```bash
python evals/harness/run_eval.py audit --transcript <file> --run-dir <dir> --cwd <dir> \
    [--allowed-tools Read,Glob,Grep,Bash,Write,Edit] [--copy-agent <name>]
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
- `failed`: the session timed out, ended in an error, left no result event or an empty final
  message, or reached the cap of the owner relay.

`summary.md` and `summary.json` list every run of each arm with its state, tool calls, changed
files, turns, cost, metrics and reasons. The aggregate gives each metric's mean, minimum and
maximum per arm over the `ok` runs, with the number of runs behind each mean, beside the
counts of void, failed and unscored runs. The header names the requested model, the model the
sessions reported, the fixture commit, and the commit of the skills, marked when the skills
tree had uncommitted changes. When the eval declares `harness.prompt`, the summary states that
both arms received it, so its scores are not directly comparable with records made from the
eval's `prompt` before the harness existed.

An `ok` run whose report the scorer cannot parse is marked `unscored (scorer exit N)` and stays
out of the means. A scorer that reads a table needs the same output requirement in
`harness.prompt` for both arms, so that a baseline report parses as often as a with-skill
report does. The reports that still do not parse go through a blinded extraction:

1. Copy each unscored `report.md` to a file named by its run directory's random name, so the
   copy does not show which arm wrote it.
2. Have a grader who has not seen `location.json`, or a separate session that holds only the
   copies and the scorer's input format, extract each report's findings into the scorer's
   input shape without adding, merging or rewording a finding.
3. Run the scorer on each extract, write its JSON output over the run's `score.json`, and run
   `summarize`.

The harness builds no extraction session. A scorer that needs a grader's judgment is rerun by
hand in the same way: `run.json` records the scorer's command; rerun it with the settled
options, write the JSON output over the run's `score.json`, and rebuild the summary:

```bash
python evals/harness/run_eval.py summarize --evals <evals.json> --eval <id> --out <out>
```

## Evals with an owner

An eval that declares `owner_answers` needs someone to answer the skill's questions during the
run. The harness plays that owner with a scripted relay:

1. The agent's session starts with a fixed `--session-id`, and its setup note states that the
   owner answers in chat and that a question ends the turn.
2. After each turn the harness sends the agent's final message to a separate owner session.
   That session has no tools (`--tools ""`), runs under the same isolation flags, and holds
   three things: the relay instruction, the text of the eval's `owner_answers` file from the
   pristine extract, and the one message.
3. The owner session answers as the owner from the entry that covers the question, answers
   exactly "No preference; use your recommendation." when no entry covers it, never volunteers
   an answer, and replies `NO_QUESTION` when the message holds no question or request.
4. On `NO_QUESTION` the run ends. Otherwise the harness resumes the agent's session with
   `--resume <session id>`, the same flags and the owner's answer, verbatim, on standard input.
5. The relay stops after `--owner-turns` turns, and a run that reaches the cap is `failed`.

Every turn of the agent appends to the one `transcript.jsonl`, so the audit covers all of
them. `relay.json` holds each message and its answer, and `owner.jsonl` the owner sessions.
The run's cost sums the agent's turns; the owner's cost is recorded apart as `owner_cost_usd`.
Each owner session is new and reads one message, so it carries nothing from an earlier
exchange.

The manual relay is the fallback where the scripted owner does not fit. Prepare the run with
`--dry-run`, start the session from the printed command, relay each question to a second
session that holds the `owner_answers` file and the instruction of step 3 and nothing else,
return each answer verbatim, and audit the saved transcript with the `audit` command.

A run started through the Agent tool in place of a headless session is weaker, and the grader
reports it as such. The Agent tool cannot deny a subagent's tools or set its working directory,
so a `Glob`, `Grep` or `Bash` call without an explicit path reads the parent's directory, and
the subagent shares the parent session's tool-results directory, where earlier output such as
an answer key can sit.

## The copy agent

A session has no subagents by default: `Agent` and `Task` are denied and are not among the
session's tools. An eval whose skill delegates writing to a sub-session declares one agent in
`harness.copy_agent`. For such an eval the command changes in four ways:

- `--agents` defines the agent with the declared model, description and prompt, and no tools.
- `Agent` joins `--tools`, and `Agent(<name>)` joins the allow list.
- `Agent(<type>)` for each agent type that ships with Claude Code joins the deny list.
- `--safe-mode` is left out, because it disables `--agents`.

The audit then requires every `Agent` call to name the declared agent and voids any tool call
that comes from inside a subagent. The setup note names the agent in both arms.

As of 2026-12-19 an eval with a copy agent is not measured through the harness. Without
`--safe-mode` the session loads the user's `CLAUDE.md` and memory, and the audit voids a run
whose `init` event shows a memory path, so `run` exits 2 for such an eval and `--dry-run`
prepares it and prints its command. A probe confirmed that `--agents` loads the agent and that
the deny rules stop the other types when `--safe-mode` is absent.

## Tests

The tests build a synthetic git repository and synthetic skills in a temporary directory and
start a stand-in for `claude`, so they start no session:

```bash
python -m unittest discover -s evals/harness
```
