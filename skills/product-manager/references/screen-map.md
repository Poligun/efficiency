# Screen map format

This reference defines the screen map that the `product-manager` and `ux-designer` skills
both read and write: the file's shape, the rules a program checks, and a worked example.
Load it when a repository's maps are read for the first time in a session, when a region
is added, or when `scripts/check_requirements.py` reports a map error or a UX-10
candidate. A reader needs the design seam file ([design-seam.md](design-seam.md)), which
names the directory that holds the maps and declares the scope vocabulary.

## Purpose

A screen map records an app's navigation tree, each region in it, and the scope each
region depends on. A region is any part of the interface that a person can point at and
that holds a feature: a page, a tab, a panel, a dialog. The scope is the selection or
context the region reads its data from, such as one profile or the whole machine. The map
exists so a misplaced feature shows in a short diff: when the requirements place a
feature, the region line that the same change adds to the map carries the parent and the
scope, and a reviewer reads both on one line.

## Format choice

The format is one region per line inside a fenced `text` block, with fields separated by
` | `. It was settled with the first repository to adopt it, so that its maps conform
without change, and it was chosen over YAML and over a nested markdown list for three
reasons:

- One line holds the region, its parent, its scope and its source, so the line a diff
  shows carries every fact a reviewer needs. A YAML mapping spreads the same facts over
  several lines.
- The checker is stdlib-only Python, and the standard library has no YAML parser. A
  delimited line splits with one call.
- The parent is a field rather than an indentation level, so moving a region under a new
  parent changes one field on one line instead of re-indenting a subtree.

The cost is strictness: a line that does not split into the fields below is an error,
never a guess.

The format extends the first adopter's definition (instaload's
`docs/design/screen-maps/README.md`, as of 2026-12-10) in two places, and both are
proposed for adoption there:

- The source `-` marks a region that no file renders yet, which the product manager adds
  before any code exists.
- Blank lines may appear inside the `text` block, to group regions.

## File shape

Each app has one file, named `<app-id>.md`, in the screen-map directory that the design
seam names; a `README.md` in that directory may document the format and is not a map. A
map file holds short prose, which names the app, the date the map was recorded and the
idea issues that propose moves, and exactly one fenced code block with the info string
`text`. Each line of that block is a comment, a blank line, or a region line, and no field
contains a `|`:

```text
<region-id> | <parent-id> | <scope> | <source> | <description>[ | <rules>]
```

The fields have these meanings:

- `region-id`: the region's ID, in kebab case and unique within the map. The block's
  first region line is the app's root and carries the app's ID.
- `parent-id`: the ID of the region that contains this one in the navigation tree, or `-`
  for the root. A parent's line precedes its children's.
- `scope`: one name from the scope vocabulary in the design seam, or `none` for a region
  that shows or acts on nothing beyond the app's own navigation, such as a title, a tab
  strip or static text. A region's scope is the scope of what it shows or acts on.
- `source`: the repository-relative path of the file that renders the region, or `-` for
  a region that no file renders yet. A region the product manager adds before any code
  exists carries `-` until a mock or a wiring task gives it a file.
- `description`: a noun phrase that names what the region shows or does, ending in a full
  stop, such as `The selected album's photos.`
- `rules` (optional): the structural judgment rules the region breaks as built, separated
  by a comma and a space. A map can show two such rules: `UX-10` (a region inside a scope
  it does not use) and `UX-12` (an entity's name that does not link to the entity).
  Measurable rules stay with the checks. The field is absent when the region breaks
  neither; a map records the app as it stands, so this field marks a known defect without
  moving the region.

A line whose first character is `#` is a comment.

## Rules

The checker (`scripts/check_requirements.py --seam .claude/design.md`) enforces these
rules as errors:

- The file holds exactly one `text` block, and each region line has five or six fields.
- Region IDs are kebab-case and unique; the first region line is the only one with the
  parent `-`.
- Every other parent names a region on an earlier line.
- Every scope is in the seam's vocabulary or is `none`.
- The source is `-` or a relative path with forward slashes.
- The description ends in a full stop; the checker cannot test that it is a noun phrase.
- The `rules` field lists only `UX-10` and `UX-12`.

## The UX-10 test

The seam lists the scope vocabulary from the narrowest to the widest, and `none` sits
outside that order. A region breaks UX-10 when its scope is wider than the scope of its
nearest ancestor whose scope is not `none`: the ancestor then offers a selection the
region never reads, as a machine-wide job list does inside a panel that shows one
profile. A narrower region inside a wider one, such as one profile's row inside the list
of every profile, breaks nothing.

UX-10 stays a judgment rule; the test only raises a case, and the checker reports only
the hits that a region's `rules` field does not already record:

- A hit on a region that a requirements file places a feature in is a UX-10 candidate,
  and the checker exits 3. The product manager resolves it with the owner before the
  handoff: place the feature by scope, or record `UX-10` on the region's line as the
  owner's decision.
- A hit anywhere else in a map is a warning, and the checker exits 0. Whoever maintains
  the map records the break with `UX-10` or judges the region compliant.

## Worked example

The example below is the map of a hypothetical photo-library app whose seam declares the
scopes `album`, `library` and `machine`, from the narrowest to the widest:

````markdown
# Screen map: photo-app

This map records the desktop app's library window and its settings dialog as built on
2026-12-01. One region breaks UX-10 as built, and idea issue 41 proposes its move.

```text
# region-id | parent-id | scope | source | description [| rules]
photo-app | - | none | src/App.tsx | The desktop app's shell, which opens one library at a time.
library-window | photo-app | library | src/LibraryWindow.tsx | The main window for the open library.
album-list | library-window | library | src/AlbumList.tsx | The library's albums, whose selection sets the album view.
album-view | library-window | album | src/AlbumView.tsx | The selected album's photos.
cache-usage | album-view | machine | src/CacheUsage.tsx | The disk use of the thumbnail cache for every library. | UX-10
settings | photo-app | none | src/Settings.tsx | The settings dialog.
storage | settings | machine | src/Storage.tsx | The disk use and the cache location.
```
````

The `cache-usage` line records a misplacement as built: the panel reads the whole
machine, yet it sits inside a region that shows one album. A requirements file that adds
an export queue, which runs across every library on the machine, places it in a new
`machine` region and adds one line:

```diff
 storage | settings | machine | src/Storage.tsx | The disk use and the cache location.
+export-queue | settings | machine | - | The running and finished exports of every library.
```

Had the owner asked for the queue inside `album-view`, the new line would read `machine`
under an `album` parent, and the checker would report a UX-10 candidate and exit 3, a
case for the product manager to raise with the owner: the queue reads no album.

The scope vocabulary is each repository's own. For a browser extension whose seam
declares `profile`, `every-profile` and `machine`, a recorded break reads like this
example line:

```text
pipeline-tab | tab-panel | machine | app/PipelineTab.tsx | The Pipeline tab with the scheduler's state and its controls. | UX-10
```
