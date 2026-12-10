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
copy model. A tool the repository does not have yet keeps its line with the value
`not yet available`, plus the issue that will add it, so a skill can tell a missing tool
from a forgotten line. Commit the file in its own change before the first design pass.

## Parsed lines

`scripts/check_requirements.py` reads two lines of this file, and both keep this exact
form:

- `- Scopes:` followed by backticked scope names, listed from the narrowest to the widest.
  A name is lowercase words joined by hyphens. The scope `none`, for a region that shows
  nothing beyond the app's own navigation, belongs to every vocabulary and is never
  listed.
- `- Screen maps:` followed by one backticked directory path, relative to the repository
  root, that holds one `<app-id>.md` map per app and optionally a `README.md` that is not
  a map.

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
- Goldens: `<path pattern of the committed screenshots>`
- Message catalog: `<path of the extracted catalog>`
- Component layer: `<path of the components a screen may import>`

## Commands

- Screenshot suite: `<command that runs the suite and its checks>`
- Update goldens: `<command that rewrites the goldens in the tree>`
- Checks: `<command that runs the lint and check rules alone>`
- Workbench: `<command that opens the board of every state>`
- Extract messages: `<command that regenerates the catalog from the sources>`

## When the pass applies

The design pass is required for an epic that adds a screen or restructures one, and
skipped for an epic that touches a single existing control. <Any repository-specific
refinement.>

## Deviations

None.
```

## Example values

The lines below fill the identity block for a hypothetical browser extension with three
apps; the scopes run from one profile to the whole machine:

```markdown
- Apps: `popup`, `library`, `companion-page`
- Scopes: `profile`, `every-profile`, `machine`
- Scope meanings: `profile` is one profile or one of its posts, `every-profile` every
  profile at once, and `machine` this machine or this browser, such as a setting or the
  companion's own state.
- UX principles: `docs/adr/0040-ux-principles.md`
- Copy model: Fable, in a sub-session that receives the requirements, the UX principles
  and the copy rules
```
