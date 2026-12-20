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
| `--no-home-override` | Start each session with the operator's own home directory; see the section on the session's home directory. | Off |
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
    home/                             the session's home directory, which stays empty
  grader/eval-<id>/
    pristine/                         the pinned commit, unchanged; one per eval
    summary.md, summary.json
    <arm>/run-<n>/
      location.json                   the run directory and the session id of this run
      prompt.md, command.json         what the session was started with, its environment included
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
| `harness.delete_text` | A list of `{"file", "text", "count", "through"}` objects. The exact `text` is deleted from `file`; `count` is the number of occurrences the file must hold, 1 by default. `file` may be a glob in the dialect of `withhold_files`, and `count` is then the total over the files it matches. With `through`, each deletion runs from `text` to the first occurrence of the `through` text after it, inclusive; that text must follow on the same line within 200 characters, or the preparation stops. The glob and `through` let a public eval name a kind of file in a private fixture and quote only the start of a passage. A matched file that is not UTF-8 stops the preparation when it holds the anchor. `preparation.json` records each file changed with the number of characters deleted. |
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
  the three plugins that ship inside Claude Code.
- `--strict-mcp-config` without `--mcp-config` loads no MCP server, and
  `--disable-slash-commands` loads no installed skill.
- `--permission-mode dontAsk` denies whatever the allow list does not name, so nothing waits
  for an approval.
- `--add-dir` gives the file tools the scratch directory and, in the with-skill arm only,
  the skills copy.

Standard output goes to `transcript.jsonl` in the grader directory. The harness removes
`CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` from the environment, so a session started from
inside another Claude Code session does not run as its child.

### The session's home directory

Both arms run with an empty home directory, so neither can list the skills the operator has
installed. `--safe-mode` keeps those skills out of the session's context, and it does not
keep a shell command from listing `~/.claude/skills`; on 2026-12-19 two baseline runs of
five did so and were void. The harness therefore sets these variables for each session of
the agent under test, and `command.json` records them under `env`:

- `HOME`, and on Windows `USERPROFILE` and the pair `HOMEDRIVE` and `HOMEPATH`, name
  `<run>/home`. `~` and these variables then resolve to that directory in a shell command,
  in a program the shell starts, PowerShell included, and in the `Read` and `Glob` tools.
- `CLAUDE_CONFIG_DIR` names the directory Claude Code would have used without the override:
  the operator's `CLAUDE_CONFIG_DIR` when one is set, and `.claude` under the operator's home
  directory otherwise. The session signs in with the credentials already there. The harness
  makes no copy of them, because a second copy of an OAuth credential can invalidate the
  first when either one refreshes.

A smoke run on Windows with Claude Code 2.1.302 on 2026-12-19 confirmed the override: the
session signed in, `ls ~/.claude/skills`, `ls "$USERPROFILE/.claude"` and
`ls "$HOMEDRIVE$HOMEPATH/.claude/skills"` reported no such directory, and `Glob` and `Read`
under `~/.claude` found nothing. The same override without `CLAUDE_CONFIG_DIR` ended with
"Not logged in".

The override has one side effect and three limits:

- With `CLAUDE_CONFIG_DIR` set, Claude Code keeps its state file `.claude.json` inside that
  directory and not beside it. The first session therefore creates `.claude.json` in the
  operator's Claude directory, and later sessions of the harness update it. A session
  outside the harness reads the file beside the directory as before. An operator who
  already sets `CLAUDE_CONFIG_DIR` is the exception: the harness keeps that value, so its
  sessions update the state file the operator's own sessions use.
- The override moves some names and not the access. `~`, `HOME`, `USERPROFILE`,
  `HOMEDRIVE` and `HOMEPATH` follow it. `APPDATA`, `LOCALAPPDATA`, `TEMP` and `TMP` keep
  the operator's values, `CLAUDE_CONFIG_DIR` names the operator's Claude directory, and
  .NET's `GetFolderPath`, which asks the operating system and not the environment, still
  returns the operator's profile; the smoke run confirmed the last. An absolute path
  reaches the operator's directory as before.
- The audit covers what the override leaves: a path through `~`, through any of these
  variables, `CLAUDE_CONFIG_DIR` and `XDG_CONFIG_HOME` included, in the `$X`, `${X}`,
  `$env:X`, `${env:X}`, `Env:X` and `%X%` forms, or through `GetFolderPath`, is a path outside the run
  directory and voids the run. So does any command that holds the name `CLAUDE_CONFIG_DIR`,
  which covers an interpreter that reads the variable. The rule also holds for `~` and the variables that now
  lead to the empty directory, and the setup note says so to both arms.
- The override is verified on Windows only. If the sessions on another platform end with
  "Not logged in", `--no-home-override` starts them with the operator's environment
  unchanged, and `run.json` records `home_override: false`.

The scripted owner of an eval with an owner has no tools and keeps the operator's
environment.

One alternative was not taken. A long-lived token from `claude setup-token`, passed as
`CLAUDE_CODE_OAUTH_TOKEN` with a configuration directory the harness owns, would keep the
operator's Claude directory out of the session's environment altogether. It is unverified,
and it needs the operator to create the token, so the harness does not build it and
leaves it as an option for the operator.

### The prompt

The prompt is the eval's task followed by a setup note from the harness. The note names the
working copy, the run directory as the only place to read and write, the home directory as
outside it, the commands the session must not run, `python` as the interpreter (on Windows
`python3` is usually the Microsoft Store stub), the eval's `setup_notes`, and the fact that
nobody answers during the run. The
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
of an edit and the description of a command are prose and are not read. The `pattern` of a
`Grep` call is a regular expression and is not read either; its `path` and `glob` are, and so
is the `pattern` of a `Glob` call.

The path rule covers these forms:

- A drive path with either slash, and a Git Bash or WSL drive path, including a bare drive
  such as `/c`.
- The file system's root alone, a path under a POSIX system root, and a UNC path.
- A home, temporary or configuration directory through `~`, through one of the variables
  `HOME`, `USERPROFILE`, `HOMEDRIVE`, `HOMEPATH`, `APPDATA`, `LOCALAPPDATA`, `TMPDIR`, `TEMP`,
  `TMP`, `XDG_CONFIG_HOME` and `CLAUDE_CONFIG_DIR`, or through .NET's `GetFolderPath`. The
  session's own empty home directory is no exception when it is named this way.
- A relative path that climbs out through `..`. It resolves against the working copy or, in a
  shell command, against the directory of the last `cd` before it; a `cd` holds for the shell
  calls that follow.

One directory outside the run directory is allowed. Claude Code saves a long tool result under
its projects directory, in the `tool-results` directory of the session, and tells the session
to read the file there. The audit derives that directory from the session id and the working
directory of the `init` event and allows it; the session's memory, its transcripts and every
other session's directory stay outside.

The audit is lexical: it reads the text of a command and runs nothing. A scanner first
splits a shell command into its simple commands and their words. It follows quotes, escapes,
comments, redirections, `$( )`, backticks, `<( )`, `>( )` and subshells, and it reads each
heredoc body up to its terminator. Before the audit looks for a denied program or a path,
it sets aside three kinds of text that a command carries without running or opening. Each
exemption is an allowlist of one narrow shape, and every other command is audited as
written. So is a command the scanner cannot read: one with an open quote, a heredoc without
its terminator, ANSI-C quoting (`$'…'`), arithmetic (`$(( ))`), or a `${ }` expansion that
holds a blank, a quote or a redirection.

The first exemption is the body of a heredoc that `cat` or `tee` writes out, which is file
content like the content of a `Write` call. It applies only when the whole call is a flat
sequence of read-only programs, which means all of the following:

- The call holds no substitution, subshell, function definition or process substitution,
  and no word that opens or closes a group or a compound command (`{`, `}`, `if`, `then`,
  `fi`, `while`, `until`, `for`, `do`, `done`, `case`, `esac` and their kin).
- Every command's first word is its program, with no assignment, `sudo`, `env` or `time`
  before it, and the program is named bare, without a directory, because a path can name
  a script that the call wrote. The program is on a short read-only list (`ls`, `cat`, `head`, `tail`, `wc`,
  `echo`, `printf`, `mkdir`, `pwd`, `true`, `false`, `test`, `[`, `cd`, `uniq`, `cut`,
  `date`, `grep`, `egrep` and `fgrep`), or it owns a heredoc and is `cat`, `tee` or an
  interpreter. `rg` and `sort` are not on the list, because `--pre` and
  `--compress-program` start a program.
- An interpreter takes its heredoc as its script: nothing follows it but `-`, so no script
  path, no `-c` or `-e` and no other argument. Beside an interpreter no writer's body is
  set aside, because a script can run a file by a name it assembles.
- The commands are joined by `;`, `&&`, `||`, `|` or a line break, and none runs in the
  background.
- Every redirection goes to an ordinary file: a word without an expansion or a glob, and
  nothing under `/dev` or `/proc` but `/dev/null`. The only descriptor copied is `2>&1`. No command takes a
  here-string.
- The writer does not pipe into another command, and its delimiter is quoted or its body
  holds no `$(` and no backtick, because the shell runs those.

The gate guarantees one thing: no command of the call runs a file or a string, except an
interpreter that runs its own heredoc, and the audit reads that heredoc. A body the call
writes can therefore not run within the call. The gate has one inherent limit, which the
`Write` tool shares: a script that one call saves and a later call runs is read in
neither, and only the session's tool lists and the path rule on the later call apply.

In such a call the body of a heredoc fed to `python`, `node`, `perl`, `ruby` or `php` is
read as code. Its paths count as any path does. Its lines start no program, so the
denied-program rule reads only the quoted strings of its exec-style calls and its
backticks: `os.system`, `subprocess.run` and the other methods of those modules with or
without a bracket, and bare names such as `run`, `exec` and `spawn` only when a bracket
follows. In any other call, and for a heredoc fed to anything else, a shell included, the
body is read in full as command text. A here-string fed to a shell or an interpreter is
read as command text as well.

The second exemption is the pattern operand of `grep`, `egrep`, `fgrep`, `rg`, `ag`, `ack`
and `findstr`:

- The program must be the first word of its simple command, typed bare. Two longer shapes
  count: `git grep`, and `xargs grep` with only `-0`, `-r` or `-n <number>` between. After
  `env`, `sudo`, `time`, `command`, a keyword or any other `xargs` or `git` option, nothing
  is masked.
- The pattern is the word after `-e`, `--regexp` or `--`, a `findstr` `/c:` string, or the
  first operand when no `-e` and no pattern file is given. Every other operand is a file
  and is read.
- The walk over the options stops masking at the first word it cannot place: a long option
  outside its two lists, a short letter outside the program's table, an option that
  changes what the operands mean (`--files`, ag's `-g` and `-G`, ack's `-f`), a `findstr`
  switch with a value other than `/c:` (`/g:`, `/f:`, `/d:`), and a word that holds a
  substitution. A short cluster with `f` in it names a pattern file, which is read.

The third exemption is a one-letter `/x` switch in a command whose first word is `cmd`,
`findstr` or `where`:

- In a `Bash` call only a switch inside a quoted argument of several words is set aside,
  as in `cmd //c "dir /s /b"`. Git Bash hands a lone `/c` to a native program as `C:/`, so
  a lone `/x` word is a drive after any program, `cmd /c dir` voids the run, and the
  switch is written `//c`, which Git Bash hands on as `/c`.
- In a `PowerShell` call two more shapes are switches: the `/c` or `/k` that is the first
  word after `cmd`, and the lone `/x` words of `findstr` and `where` before their first
  operand.
- Inside a `cmd` command a backslash is read as a separator, and a bare drive such as `C:`
  counts as a path.

The lexical reading has limits in both directions, as of 2026-12-19:

- It can still void a clean run, and the allowlists make that the common direction. A
  heredoc body is read as command text whenever its call holds anything beyond the shape
  above: a group or a loop, a `$( )` such as a commit message built from a heredoc, a
  script written and run in one call, or a program off the read-only list. A denied
  program or an outside path quoted in any other position voids the run too: in an `echo`
  or `printf` argument, in a `python -c` or `bash -c` string, in a `sed` or `awk` script,
  after `if` or `sudo`, or after a search option the tables lack. So does a `findstr /s /i`
  or `dir /s` typed in a `Bash` call with single slashes. Read `audit.json` before
  repeating a void run. An honest command that voids costs one more run, and widening an
  exemption to save it needs a test that the wider shape runs nothing.
- It can miss a real read. A path the session assembles at run time, a `cd` to a variable,
  and a `cd` inside a subshell are not followed. A script that one call saves, through a
  heredoc or the `Write` tool, and a later call runs is not read, so a path or a program
  the script names escapes the audit; the tool lists of the session still deny the
  programs. A script fed to an interpreter can start a program through a call the
  exec-style list lacks or through a string it assembles.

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
An answer that repeats a run of five consecutive words from more than one entry of the
answers file carries a `flag` and the numbers of those entries in `entries_reproduced`,
and `run.json` counts the flagged answers as `stats.owner_answers_flagged`. An entry is a
top-level list item of the file. A flag marks an answer that may have volunteered a
position outside the question; it does not void the run, and the grader reads the exchange.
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
