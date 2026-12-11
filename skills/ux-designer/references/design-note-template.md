# Design note template

This reference gives the shape of a design note, `docs/design/<epic>-<slug>/design-note.md`,
and the formats that `scripts/check_design_note.py` parses. Load it before drafting a
design note and when the checker reports a shape error. The note's readers are the owner,
who reviews it beside the mocks, and the agents who cut and build the mock and wiring
tasks. A reader of this reference needs the requirements template and the screen map
format of the `product-manager` skill, and the rule IDs of
[guidelines-generic.md](guidelines-generic.md) and
[guidelines-material3.md](guidelines-material3.md).

## Shape

The note has a title, a status line, an opening paragraph and nine sections, in the
order below. The sections are level-2 headings with exactly these names:

1. `## Structure pass`
2. `## Screens and states`
3. `## Interactions`
4. `## Components`
5. `## Copy placeholders`
6. `## Inventory estimate`
7. `## Rule self-check`
8. `## Open questions`
9. `## Owner's notes`

The structure pass comes first because UX-11 requires it to precede any mock: the states
tables and every mock implement its result. Every section carries body text; only
`## Open questions` and `## Owner's notes` may hold the sentence `None.` alone.

## Parsed formats

The checker reads the formats below and fails the note on any departure. A table is a
run of lines that start with `|` whose second line is a separator row of `|`, `-` and
`:`; the checker finds a table by its exact header row and splits every row at each `|`,
so a cell must not contain one.

- **Title.** `# Design note: <epic title>`.
- **Status line.** The first non-blank line after the title:
  ``Epic: <tracker reference> · Requirements: `<path of the requirements file>` ``. The
  path is relative to the repository root. With `--seam`, the file must exist, and the
  checker reads its stories' States lines.
- **Opening paragraph.** At least one line of text between the status line and the first
  section.
- **Task flow.** The structure pass opens with a level-3 heading `### Task flow` followed
  by prose.
- **Structure-pass table.** Under `## Structure pass`, a table with the header
  `| Region | Scope | Change | Reason |` and one row per region the epic places, moves,
  splits, merges, removes or sits beside:
  - Region: the region's ID in backticks. With `--seam`, a region whose change is not
    `new` must be in a screen map.
  - Scope: the scope the region reads, from the seam's vocabulary, or `none`.
  - Change: one of `new`, `stays`, `goes`, ``moves to `<region-id>` ``,
    ``splits into `<region-id>`, `<region-id>` `` or ``merges into `<region-id>` ``. A
    move or merge target is in a screen map or in the table, and each split target has
    its own row with the change `new`.
  - Reason: not empty.
- **States tables.** Under `## Screens and states`, one level-3 heading per screen,
  `### <region-id>`, each followed by a table with the header
  `| State | Story | Kind | Form factors | Fixture |`. With `--seam`, the heading's region
  is in a screen map or in the structure-pass table.
  - State: a kebab-case ID in backticks, unique within the note.
  - Story: the story states the row serves, comma-separated, each `US-<n> <state>` as
    the requirements' States line names the state, such as `US-3 empty`; or `-` for a
    state no story lists, such as a confirmation dialog. Every state a story's States
    line lists has a row; an entry `no <state> (<reason>)` needs none.
  - Kind: `base`, or `dialog` while a modal dialog is open.
  - Form factors: comma-separated names from the seam's `- Form factors:` line, or from
    the generic guideline file's five form factors when the seam has no such line. From
    that line, with its indented continuation lines, the checker takes only the
    backticked kebab-case names and ignores any other backticked text, such as a path.
    A line that yields no name gets a warning, and the five form factors apply.
  - Fixture: not empty.
- **Components table.** Under `## Components`, a table with the header
  `| Component | Use | Status |`, whose Status is `exists` or begins with `missing`.
- **Placeholder table.** Under `## Copy placeholders`, a table with the header
  `| Id | Kind | Context |`. The id has at least four dot-separated camelCase segments,
  the last of which is a key of `kinds` in [copy-scan.json](copy-scan.json), and the Kind
  cell repeats that last segment. The Context cell is not empty.
- **Inventory table.** Under `## Inventory estimate`, a table with the header
  `| State | Budget | Interactive elements | Messages | Words | Resolution |` and exactly
  one row per state of the states tables:
  - Budget: the surface and state kind of a budget row in the generic guideline file,
    such as `page base` or `popup dialog`, whose state kind matches the state's Kind.
  - The three counts: whole numbers in ASCII digits.
  - Resolution: `-` when every count is within the budget; otherwise a cell that starts
    with `restructure:` or `waiver:`.
- **Rule self-check table.** Under `## Rule self-check`, a table with the header
  `| Rule | Result |`. The Rule cells together name UX-9, UX-10, UX-11 and UX-12, and
  M3-6 when the seam's design system is Material 3; a cell may name a range such as
  `UX-1 to UX-8`. With `--seam`, when the seam's `Checks`, `Screenshot suite` or
  `Copy scan` line reads `not yet available`, every rule that tool enforces, by its
  `Enforced by:` line in the guideline files, appears in a row whose Result contains
  `not run`, and in no other row.
- **Rule IDs.** Every `UX-<n>` and `M3-<n>` the note cites is a rule heading in one of the
  two guideline files.

## Conventions a reviewer checks

The checker cannot judge the content below; the owner and the reviewer of the design PR
do:

- The opening paragraph states the scope (what the note designs, and what it leaves to
  the copy session and the later tasks), the audience, the prerequisites, and the date
  the note describes.
- The task flow derives the user's path through the stories: which screens, steps,
  dialogs or pages the flow needs, and what the design moves, splits, merges or removes
  at the level of screens before it turns to regions.
- A screen-level change to a screen the requirements place, such as a page that becomes
  steps, a split, a merge or a dialog, has its own structure-pass row on that screen's
  region (`splits into`, `merges into`, or `stays` with the change in the reason), and an
  amendment for the product manager under open questions that names the screen-map lines
  it needs. Its reason cites UX-11, and UX-4 when the budget drives it.
- A structure-pass reason names the data the region reads, because the data determines
  its scope, and a move, split, merge or removal cites the rule behind it.
- A fixture summary names the synthetic data, the item count of every collection (three
  or more, so UX-3 can count a repeated sentence), and the fixed clock where time
  appears.
- A missing component becomes a task of its own.
- A placeholder's context names the screen and the state, what the user did to reach
  it, and each ICU argument with its type and an example value; it holds no proposed
  wording.
- The inventory counts are estimates at the laptop form factor, counted as UX-4 counts
  them, with only the first item of each collection.
- The owner's notes hold one item per note,
  `- <id> · <surface> · <state> · <form factor> · <locale> · <element>: <the owner's text>`,
  where the surface and the locale appear only when the note records them. One indented
  item per reply follows, oldest first, in one of these forms:
  - `- addressed <YYYY-MM-DD>: <one line naming the change>` for the designer's reply
    that set the note addressed
  - `- designer <YYYY-MM-DD>: <the rule ID and the alternative>` for a designer's reply
    that leaves the note open, such as the answer to a request that would break a rule
  - `- reopened <YYYY-MM-DD>: <the owner's reply>` for the owner's reply that set the
    note back to open
  - `- owner <YYYY-MM-DD>: <the owner's reply>` for any other reply of the owner's,
    including one that came with closing the note

  A note the owner closed ends with the item `- closed`. With a workbench, the ids and
  fields copy the comment file; without one, the designer logs the owner's chat comments
  here with ids `c1`, `c2` and so on, and the element as the owner named it.

## Writing rules

The note is human-facing and follows the house voice of the `tech-writing` skill. These
rules apply on top of it:

- The note holds no copy. A string appears only as its placeholder id; the copy
  sub-session writes the text.
- A requirement whose presentation breaks a rule, such as a sentence repeated on every
  item, is designed to the rule. The note cites the rule ID in the structure pass and
  lists the difference under `## Open questions` as an amendment for the product manager.
- The note never edits the requirements. The one line the UX designer changes in the
  requirements file is its status, on the owner's approval.

## Worked example

The example below designs an export queue for a hypothetical photo-library app, whose
seam declares the scopes `album`, `library` and `machine` and the design system Material 3.
The app's screen map is the worked example of the `product-manager` skill's
`references/screen-map.md`, in which the requirements add `export-queue` under
`settings`. The requirements hold two stories: US-1, following the machine's exports,
lists the states populated, empty and failure; US-2, cancelling an export, lists
populated and rules out empty and loading.

````markdown
# Design note: export queue

Epic: #41 · Requirements: `docs/product/41-export-queue.md`

This note designs the export queue that the requirements place in the settings dialog,
as of 2026-12-11. It covers the structure pass, the states of the queue and of the album
view it changes, and the placeholders for the copy; the copy and the wiring are left to
the copy session and the later tasks. The readers are the owner, who reviews the mocks,
and the agents who cut and build the wiring tasks. Its prerequisites are the requirements
file, the app's screen map and the `ux-designer` skill's guideline files.

## Structure pass

The pass first derives the flow from the stories, then gives each region's change.

### Task flow

A member starts an export from an album, as the app already allows, and later follows or
cancels it. Following is one look at a list of every export on the machine, so it needs
no screen of its own: the settings dialog, which already holds the machine's storage,
holds the queue as one more section. Cancelling deletes the partial file, so it takes one
confirmation dialog. At the level of screens, nothing moves or goes; at the level of
regions, the cache panel leaves the album view.

The table gives each region's change:

| Region | Scope | Change | Reason |
|---|---|---|---|
| `export-queue` | machine | new | The queue lists the exports of every library on the machine, so it sits in the settings dialog. |
| `cache-usage` | machine | moves to `storage` | The panel reads the thumbnail cache of every library, yet it sits in the album view, which shows one album (UX-10). |
| `storage` | machine | stays | The section reads the machine's disk use, and the moved cache panel joins it. |
| `settings` | none | stays | The dialog gains the queue's section. |
| `album-view` | album | stays | The view keeps the selected album's photos and loses the cache panel. |

After the move, every region reads the scope it sits in (UX-10). The queue names each
export's library, and each name links to that library's window (UX-12). No state carries
text beyond labels, headings and status, except the cancel confirmation's body, which
warns that cancelling deletes the partial file (UX-9). The inventory estimate keeps every
state inside the page budget (UX-4).

## Screens and states

The settings dialog gains four states, and the album view changes one:

### settings

| State | Story | Kind | Form factors | Fixture |
|---|---|---|---|---|
| `export-queue-populated` | US-1 populated, US-2 populated | base | laptop, desktop | Three exports of two synthetic libraries, one running at 40% and two queued; clock fixed at 2026-12-01T09:00Z. |
| `export-queue-empty` | US-1 empty | base | laptop, desktop | No export on the machine. |
| `export-queue-failed` | US-1 failure | base | laptop, desktop | Three exports, the running one failed on a full disk. |
| `export-cancel-confirm` | - | dialog | laptop | The populated fixture with the cancel confirmation open on the running export. |

### album-view

| State | Story | Kind | Form factors | Fixture |
|---|---|---|---|---|
| `album-populated` | - | base | laptop, desktop, wide | One synthetic album of twelve photos, without the cache panel. |

## Interactions

Each control in the states above does one thing:

- Cancel on a running export opens the confirmation, whose confirming action deletes the
  partial file and removes the row.
- A library's name in a row opens that library's window.
- Retry on a failed export queues it again at the end of the queue.

## Components

The states use these components of the component layer:

| Component | Use | Status |
|---|---|---|
| `List`, `ListItem` | the queue's rows | exists |
| `LinearProgress` | a running export's progress | exists |
| `Dialog` | the cancel confirmation | exists |
| `SectionHeader` | the queue's heading in the settings dialog | missing: a task builds it over the tokens |

## Copy placeholders

Each placeholder names its component kind in its last segment:

| Id | Kind | Context |
|---|---|---|
| `settings.exports.queue.heading` | heading | The queue's heading in the settings dialog, every state. |
| `settings.exports.row.status` | status | A row's state, queued, running or failed; argument `progress` is a number, for example 40. |
| `settings.exports.cancel.button` | button | Cancels a running export from its row. |
| `settings.exports.cancelConfirm.dialogTitle` | dialogTitle | The confirmation after Cancel; argument `libraryName` is a string, for example Holidays. |
| `settings.exports.cancelConfirm.dialogBody` | dialogBody | The consequence of cancelling: the partial file is deleted. |
| `settings.exports.empty.emptyTitle` | emptyTitle | The empty queue. |
| `settings.exports.failed.error` | error | A failed export; argument `reason` is server-written, for example a full disk. |

## Inventory estimate

The estimate counts the first item of each collection, as the inventory does:

| State | Budget | Interactive elements | Messages | Words | Resolution |
|---|---|---|---|---|---|
| `export-queue-populated` | page base | 14 | 22 | 60 | - |
| `export-queue-empty` | page base | 11 | 18 | 45 | - |
| `export-queue-failed` | page base | 15 | 23 | 72 | - |
| `export-cancel-confirm` | page dialog | 2 | 4 | 30 | - |
| `album-populated` | page base | 18 | 20 | 50 | - |

## Rule self-check

Each judgment rule is met as follows; the checks wait for the screenshot suite:

| Rule | Result |
|---|---|
| UX-9 | The one body line warns of the deleted partial file. |
| UX-10 | The cache panel moves to the storage section; the queue sits in a machine region. |
| UX-11 | The structure pass precedes the states and records one move. |
| UX-12 | Each library's name links to its window. |
| M3-6 | The queue is a list, because its rows share one structure. |
| UX-1 to UX-8, UX-13, M3-1 to M3-5 | Not run: the seam's suite, checks and copy scan are not yet available. |

## Open questions

None.

## Owner's notes

- c1 · `export-queue-populated` · laptop · the cancel action: Cancel should sit at the end of the row.
  - addressed 2026-12-11: moved Cancel to the row's trailing slot.
````
