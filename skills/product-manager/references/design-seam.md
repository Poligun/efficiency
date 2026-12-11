# Design seam file template

This reference is the template for a repository's design seam file, `.claude/design.md`.
The file tells the `product-manager` and `ux-designer` skills where a repository keeps
its design artifacts and how to run its design tooling, so neither skill hardcodes a path
or a command. It has the same role for design that `.claude/tracker.md` has for the issue
tracker. Load this reference when a repository has no seam file, when a seam field the
skill needs is missing, or when the owner asks for one.

## Create a seam file

To create the file, copy the template below to `.claude/design.md` and replace every
angle-bracket placeholder. Take each value from the repository where it exists, and ask
the owner only for decisions: the scope vocabulary, the UX-principles document, and the
copy model. A tool the repository does not have yet keeps its field with the value
`not yet available`, plus the issue that will add it, so a skill can tell a missing tool
from a forgotten field. Commit the file in its own change before the first design pass.

## Parsed fields

A field is a top-level list item of this file, `- <Name>: <value>`, outside fenced code
blocks. Both design checkers read the fields through this skill's
`scripts/design_seam.py`, which the `ux-designer` skill's checker imports from the
product-manager skill installed beside it, so the two read every field by one rule. A
field's value runs over the indented lines that follow it and ends at a blank line, an
unindented line or an indented list item, bulleted or ordered. A field may therefore
wrap, and a nested list item never extends it; the nested item and its own continuation
lines belong to no field. When a name appears twice, the first field counts, and a
checker that reads that field warns about the repeat.

`scripts/check_requirements.py` reads two fields of this file, and both keep this form:

- `- Scopes:` followed by backticked scope names, listed from the narrowest to the widest.
  A name is lowercase words joined by hyphens. The scope `none`, for a region that shows
  nothing beyond the app's own navigation, belongs to every vocabulary and is never
  listed.
- `- Screen maps:` followed by one backticked directory path, relative to the repository
  root, that holds one `<app-id>.md` map per app and optionally a `README.md` that is not
  a map.

The `ux-designer` skill's `scripts/check_design_note.py` reads the `- Scopes:` and
`- Screen maps:` fields in the same form, and four more:

- `- Form factors:` followed by backticked form-factor names, such as `laptop` or
  `popup`: the form factors any of the repository's state tables may name. The field is
  optional; without it, the checker takes the five form factors of the `ux-designer`
  skill's generic guideline file. A field that holds no backticked kebab-case name gets
  a warning, and the checker takes the same five.
- `- Design system:` read for the words `Material 3` only. When they appear, a design
  note's rule self-check also covers M3-6.
- `- Checks:`, `- Screenshot suite:` and `- Copy scan:`, read for the words
  `not yet available` only. When a field holds them, every rule that tool enforces needs
  a row in the design note's rule self-check whose result contains `not run`.

A wrapped `not yet available` therefore still counts, while a nested item such as
`  - lint: not yet available` under `- Checks:` does not mark the Checks command
unavailable. In the `- Form factors:` field the checker takes only the backticked
kebab-case names and ignores any other backticked text, such as a path.

Every other line is read by the skills as prose, so its wording may vary.

## Template

The template below is the seam file's starting text:

```markdown
# Design

This file states how this repository runs its design workflow. The `product-manager` and
`ux-designer` skills read it first and take every path and command from it. The screen map
format is defined in the product-manager skill's `references/screen-map.md`.

## Identity

- Apps: `<app-id>`, `<app-id>` (one screen map each)
- Surfaces: <each surface, its app, and the form factors its state table supports>
- Scopes: `<narrowest>`, `<wider>`, `<widest>`
- Form factors: `<form-factor>`, `<form-factor>` (every name a state table may use)
- Scope meanings: <one clause per scope stating the data it selects>
- Design system: <for example Material 3, reached only through the component layer>
- UX principles: `<path to this repository's UX-principles document>`
- Copy model: <the model that writes every user-visible string, in its own sub-session>
- Tracker: `.claude/tracker.md`

## Paths

- Screen maps: `<directory>/`
- Requirements: `docs/product/` (one `<epic>-<slug>.md` per epic)
- Design notes: `docs/design/` (one `<epic>-<slug>/` directory per epic, holding the
  design note, the sketches and the comment file)
- State tables: `<path or glob of each surface's state table>`
- Goldens: `<path pattern of the committed screenshots, such as
  src/**/__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png>`
- Message catalog: `<path of the extracted catalog>`
- Component layer: `<path of the components a screen may import>`
- Sketches: `docs/design/<epic>-<slug>/*.excalidraw`
- Workbench comments: `docs/design/<epic>-<slug>/comments.json` (the format below)
- Known findings: `<path pattern of each surface's committed known-findings file>`
- Inventory: `<path pattern of each surface's committed inventory output>`
- Copy-scan allowlist: `<path of the allowlist; by default copy-scan-allow.json beside
  the catalog>`

## Commands

- Screenshot suite: `<command that runs the suite and its checks>`
- Update goldens: `<command that rewrites the goldens in the tree>`
- Checks: `<command that runs the lint and check rules alone>`
- Workbench: `<command that opens the board of every state>`
- Extract messages: `<command that regenerates the catalog from the sources>`
- Copy scan: `<command that runs the copy scan over the catalog>`

## When the pass applies

The design pass is required for an epic that adds a screen or restructures one, and
skipped for an epic that touches a single existing control. <Any repository-specific
refinement.>

## Deviations

None.
```

## The golden layout

A golden's path carries everything that tells one capture from another except the
state, so every combination of a state has the same file name:

```text
__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png
```

The scheme is `light` or `dark`, and the locale is a locale tag such as `en` or
`zh-CN`, or the name of the pseudo-locale. This layout departs from instaload's
ADR 0046 as of 2026-12-10, whose text puts the scheme and the locale in the file name.

## The design directory

Each epic's design directory, `docs/design/<epic>-<slug>/`, holds three kinds of file.
The `ux-designer` skill writes the design note, reads the sketches, and reads the
comment file and writes its replies and status changes:

- `design-note.md`: the design note, in the shape of the `ux-designer` skill's
  `references/design-note-template.md`.
- Sketches: Excalidraw files (`*.excalidraw`) that the owner draws, optionally over a
  pasted golden, when words are inefficient. A sketch is an input to the designer and
  never the source of truth; the design note and the mocks are.
- `comments.json`: the workbench comment file, in the format below.

### The comment file

The workbench's overlay writes one note each time the owner clicks an element and writes
a comment, and it records each reply and each change of status on that note. The file is
one JSON object in the shape below, which instaload's overlay writes as of 2026-12-10:

```json
{
  "version": 1,
  "notes": [
    {
      "id": "n1",
      "state": "album-populated",
      "formFactor": "laptop",
      "element": "button.album-share \"Share\"",
      "text": "The share action belongs beside the album title.",
      "created": "2026-12-11",
      "status": "addressed",
      "replies": [
        {"author": "designer", "date": "2026-12-11", "text": "Moved the share action into the top app bar."}
      ],
      "surface": "album",
      "scheme": "dark",
      "locale": "en"
    }
  ]
}
```

Every note carries the first eight fields, and the last three are optional:

- `id`: a string unique within the file. The workbench assigns `n1`, `n2` and so on, one
  past the highest number in the file.
- `state`: the state table row the owner commented on, by its state ID.
- `formFactor`: one of the form factors the seam's `- Form factors:` line names, or the
  name of a popup's fixed size.
- `element`: the clicked element's name, in the form the checks give an element in a
  finding (the `ux-designer` skill's `references/guidelines-generic.md`), such as
  `button.album-share "Share"` or `input.search-field #2`. Its quote and its ordinal can
  differ from a check's name for the same element, as the next subsection describes.
- `text`: the owner's note.
- `created`: the note's date, as `YYYY-MM-DD`.
- `status`: `open`, `addressed` or `closed`, under the status rules below.
- `replies`: the thread, oldest first. Each reply carries `author` (`owner` or
  `designer`), `date` as `YYYY-MM-DD`, and `text`.
- `surface`: the surface whose state the note is on, which tells apart two surfaces with
  a state of the same name. A note without a surface applies to the state of that name on
  every surface.
- `scheme`: the colour scheme the frame showed. The scheme records the frame and
  restricts nothing: the note applies in both schemes, because the element is the same
  one and only its colours differ.
- `locale`: the locale the frame showed. A note that records a locale applies only to
  frames of that locale, because the element's name quotes its text.

The overlay records `surface`, `scheme` and `locale` on every note it writes, and a note
written by hand may leave them out. A note's fields and a reply's text are never blank.

The workbench creates a note `open`. After that, a status changes only by the moves in
this table, and each move belongs to one role:

| New status | From | Set by | Reply with the move |
|---|---|---|---|
| `addressed` | `open` | the designer | required, one line naming the change |
| `closed` | `open` or `addressed` | the owner | optional |
| `open` | `addressed` or `closed` | the owner | required |

A reply that comes with a move is recorded under the role the table names. Either role
may also add a reply without a move, to a note in any status. The workbench rejects every
other move, such as addressing a note that is already addressed, and rejects an
addressing reply that spans two lines. The workbench records nobody's identity with a
change, so the roles hold by agreement: the designer never closes or reopens a note.

#### Element names

A note's element name and a check's name for the same element can differ in two parts as
of 2026-12-10, until instaload aligns them:

- The quotes come from different text. The overlay quotes the clicked element as a check
  quotes a finding about an element: its `aria-label`, or else its rendered text
  (`innerText`), which follows CSS `text-transform` and leaves out hidden text. A
  finding about text, such as the `overflow` check's or a text run of the `overlap`
  check, quotes the raw `textContent` of the measured text instead. The quotes differ
  when the element has an `aria-label`, transforms its text through CSS or holds hidden
  text: a button whose label CSS uppercases is `button.album-share "SHARE"` in a note
  and `button.album-share "Share"` in an `overflow` finding.
- The ordinals count different sets. A name that repeats within a state takes an
  ordinal, `#2` for the second element. The overlay counts every element of that
  description in the state, in document order through open shadow trees. A check counts
  only its candidates, the elements it names in tree order. A note's
  `input.search-field #2` and a known-findings row's `input.search-field #2` can
  therefore name different elements.

Match a note to a finding on the selector path, the part of the name before the quote,
then compare the quote and the ordinal, and confirm the element in the frame.

#### Keeping the file

A note is never deleted, so the file keeps the history of the review. The workbench
writes the file as JSON indented by two spaces with a final line break, and keeps any
field outside the format. The workbench rejects every change to a file that breaks the
format, such as one with a missing field, an unknown status or two notes with one ID, so
a hand edit that breaks the file stops the overlay until someone repairs it.

`version` versions the schema, and stays 1 as of 2026-12-10: the optional `surface`,
`scheme` and `locale` arrived without a new version, because a reader that ignores them
still reads every note, and at worst applies a note to more frames than it names. A
field removed, a required field added or a field given a different meaning takes the
next integer.

## Example values

The lines below fill the identity block for a hypothetical browser extension with three
apps; the scopes run from one profile to the whole machine:

```markdown
- Apps: `popup`, `library`, `companion-page`
- Scopes: `profile`, `every-profile`, `machine`
- Form factors: `laptop`, `desktop`, `wide`, `popup`
- Scope meanings: `profile` is one profile or one of its posts, `every-profile` every
  profile at once, and `machine` this machine or this browser, such as a setting or the
  companion's own state.
- UX principles: `docs/adr/0040-ux-principles.md`
- Copy model: Fable, in a sub-session that receives the requirements, the UX principles
  and the copy rules
```
