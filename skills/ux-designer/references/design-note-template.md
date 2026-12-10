# Design note template

This reference gives the shape of a design note, `docs/design/<epic>-<slug>/design-note.md`,
and the line and table formats that `scripts/check_design_note.py` parses. Load it before
drafting a design note and when the checker reports a shape error. The note's readers are
the owner, who reviews it beside the mocks, and the agents who cut and build the wiring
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
table and every mock implement its result. Every section carries body text; only
`## Open questions` and `## Owner's notes` may hold the sentence `None.` alone.

## Line and table formats

The checker parses these lines and tables exactly. A table is a run of lines that start
with `|`, with a header row and a separator row; a cell holds no `|`.

- **Title.** `# Design note: <epic title>`.
- **Status line.** The first non-blank line after the title:
  ``Epic: <tracker reference> · Requirements: `<path of the requirements file>` ``. The
  path is relative to the repository root.
- **Opening paragraph.** Text before the first section that states the scope (what the
  note designs, and what it leaves to the copy session and the wiring tasks), the
  audience, the prerequisites, and the date the note describes.
- **Structure-pass table.** Under `## Structure pass`, a table with the header
  `| Region | Scope | Change | Reason |` and one row per region the epic places, moves,
  removes or sits beside:
  - Region: the region's ID from the screen map, in backticks.
  - Scope: the scope the region reads, from the seam's vocabulary, or `none`.
  - Change: `new`, `stays`, `goes`, or ``moves to `<region-id>` ``, naming the new parent.
  - Reason: the data the region reads, and the rule ID behind a move or a removal.
- **States table.** Under `## Screens and states`, one level-3 heading per screen,
  `### <region-id>`, each followed by a table with the header
  `| State | Kind | Form factors | Fixture |`:
  - State: the state's ID in backticks, unique within the note; the mock registers it as
    one row of the surface's state table.
  - Kind: `base`, or `dialog` while a modal dialog is open.
  - Form factors: comma-separated names from the seam's `- Form factors:` line, or from
    the generic guideline file's five form factors when the seam has no such line.
  - Fixture: a summary of the fixture props, naming the synthetic data, the item count of
    every collection (three or more, so UX-3 can count a repeated sentence), and the
    fixed clock where time appears.
- **Components table.** Under `## Components`, a table with the header
  `| Component | Use | Status |`, whose Status is `exists` or begins with `missing`, so
  a missing component becomes a wiring task of its own.
- **Placeholder table.** Under `## Copy placeholders`, a table with the header
  `| Id | Kind | Context |`. The id follows copy.md's convention: at least four
  dot-separated camelCase segments, the last of which is the component kind, a key of
  `kinds` in [copy-scan.json](copy-scan.json). The Kind cell repeats that last segment.
  The Context cell names the screen and the state, what the user did to reach it, and
  each ICU argument with its type and an example value; it holds no proposed wording.
- **Inventory table.** Under `## Inventory estimate`, a table with the header
  `| State | Budget | Interactive elements | Messages | Words | Resolution |` and one row
  per state of the states tables:
  - Budget: the surface and state kind of the budget row in the generic guideline file,
    such as `page base` or `popup dialog`; the state kind matches the state's Kind.
  - The three counts: whole-number estimates at the laptop form factor, counted as UX-4
    counts them, with only the first item of each collection.
  - Resolution: `-` when every count is within the budget. A state over the budget names
    the restructure that brings it back, or the owner's waiver, so the cell starts with
    `restructure:` or `waiver:`.
- **Rule self-check.** Under `## Rule self-check`, one entry per judgment rule that names
  how the design meets it: UX-9, UX-10, UX-11 and UX-12, and M3-6 when the seam's design
  system is Material 3. A check whose seam command is `not yet available` is listed here
  as not run; it never appears as passed.
- **Rule IDs.** Every `UX-<n>` and `M3-<n>` the note cites is a rule heading in one of the
  two guideline files.
- **Owner's notes.** One item per note:
  `- <id> · <state> · <form factor> · <element>: <the owner's text>`, followed by one
  indented item per reply, `- addressed <YYYY-MM-DD>: <one line naming the change>`. With
  a workbench, the ids and fields copy the comment file; without one, the designer logs
  the owner's chat comments here with ids `c1`, `c2` and so on, and the element as the
  owner named it.

## Writing rules

The note is human-facing and follows the house voice of the `tech-writing` skill. These
rules apply on top of it:

- The note holds no copy. A string appears only as its placeholder id; the copy
  sub-session writes the text into the catalog.
- A reason names the data a region reads, because the data determines its scope, and a
  move or a removal cites the rule behind it.
- A requirement whose presentation breaks a rule, such as a sentence repeated on every
  item, is designed to the rule. The note cites the rule ID in the structure pass and
  lists the difference under `## Open questions` as an amendment for the product manager.
- The note never edits the requirements. The one line the UX designer changes in the
  requirements file is its status, on the owner's approval.

## Worked example

The example below designs an export queue for a hypothetical photo-library app, whose
seam declares the scopes `album`, `library` and `machine` and the design system Material 3.
The app's screen map is the worked example of the `product-manager` skill's
`references/screen-map.md`:

````markdown
# Design note: export queue

Epic: #41 · Requirements: `docs/product/41-export-queue.md`

This note designs the export queue that the requirements place in the settings dialog,
as of 2026-12-11. It covers the structure pass, the states of the queue and of the album
view it changes, and the placeholders for the copy; the copy and the wiring are left to
the copy session and the wiring tasks. The readers are the owner, who reviews the mocks,
and the agents who cut and build the wiring tasks. Its prerequisites are the requirements file, the
app's screen map and the `ux-designer` skill's guideline files.

## Structure pass

The pass covers every region the epic places and every region beside them:

| Region | Scope | Change | Reason |
|---|---|---|---|
| `export-queue` | machine | new | The queue lists the exports of every library on the machine, so it sits in the settings dialog. |
| `cache-usage` | machine | moves to `storage` | The panel reads the thumbnail cache of every library, yet it sits in the album view, which shows one album (UX-10). |
| `storage` | machine | stays | The section reads the machine's disk use, and the moved cache panel joins it. |
| `album-view` | album | stays | The view keeps the selected album's photos and loses the cache panel. |

After the move, every region reads the scope it sits in (UX-10). The queue names each
export's library, and each name links to that library's window (UX-12). No state carries
text beyond labels, headings and status, except the cancel confirmation's body, which
warns that cancelling deletes the partial file (UX-9). The inventory estimate keeps every
state inside the page budget (UX-4).

## Screens and states

The settings dialog gains four states, and the album view changes one:

### settings

| State | Kind | Form factors | Fixture |
|---|---|---|---|
| `export-queue-populated` | base | laptop, desktop | Three exports of two synthetic libraries, one running at 40% and two queued; clock fixed at 2026-12-01T09:00Z. |
| `export-queue-empty` | base | laptop, desktop | No export on the machine. |
| `export-queue-failed` | base | laptop, desktop | Three exports, the running one failed on a full disk. |
| `export-cancel-confirm` | dialog | laptop | The populated fixture with the cancel confirmation open on the running export. |

### album-view

| State | Kind | Form factors | Fixture |
|---|---|---|---|
| `album-populated` | base | laptop, desktop, wide | One synthetic album of twelve photos, without the cache panel. |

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
| `SectionHeader` | the queue's heading inside the storage section | missing: a wiring task builds it over the tokens |

## Copy placeholders

Each placeholder names its component kind in its last segment:

| Id | Kind | Context |
|---|---|---|
| `settings.exports.queue.heading` | heading | The queue's heading in the storage section, every state. |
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
| UX-1 to UX-8, UX-13, M3-1 to M3-5 | Not run: the seam's checks command is not yet available. |

## Open questions

None.

## Owner's notes

- c1 · `export-queue-populated` · laptop · the cancel action: Cancel should sit at the end of the row.
  - addressed 2026-12-11: moved Cancel to the row's trailing slot.
````
