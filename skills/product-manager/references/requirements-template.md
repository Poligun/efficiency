# Requirements template

This reference gives the shape of a requirements file, `docs/product/<epic>-<slug>.md`,
and the line formats that `scripts/check_requirements.py` parses. Load it before drafting
a requirements file and when the checker reports a shape error. The placement rules
use the screen map format in [screen-map.md](screen-map.md).

## Shape

The file has a title, a status line, an opening paragraph and seven sections, in the order
below. The sections are level-2 headings with exactly these names:

1. `## Problem`
2. `## User stories`
3. `## Functional goals`
4. `## Screen-map placement`
5. `## Out of scope`
6. `## Open questions`
7. `## Amendments`

The states each story needs are a line inside the story, not a section of their own, so
a reader sees a story and its states together. Every section carries body text; a section
without content holds the sentence `None.`, and only `## Open questions` and
`## Amendments` may do so.

## Line formats

The checker parses these lines exactly:

- **Status line.** The first non-blank line after the title:
  `Epic: <tracker reference> · Status: draft`, or `Status: approved <YYYY-MM-DD>` once
  the owner approves the mocks; the UX designer's session sets the approved status.
- **Story heading.** `### US-<n>: <title>` under `## User stories`, numbered from 1.
- **States line.** One per story, running until the next blank line:
  `States: <state>, <state>, ...`. Each item is a state name, or a name followed by one
  clause, `<state> (<what the user sees and can do>)`. Give the clause for every state
  whose content is not obvious from the story. The list names `empty`, `loading` and
  `failure`, or rules each one out as `no <state> (<reason>)`, so every story answers all
  three on purpose.
- **Goal item.** `- G-<n>: <goal>` under `## Functional goals`.
- **Feature heading.** `### F-<n>: <name>` under `## Screen-map placement`, followed by
  this field list:
  - `- Stories: US-<n>, US-<n>`: the stories the feature serves; every story belongs to
    at least one feature.
  - ``- Region: `<region-id>` `` or ``- Region: `<region-id>` (new)``: the region that
    holds the feature. A new region is added to the app's screen map in the same change,
    with its source written `-` until a file renders it. When two apps' maps share a
    region ID, qualify it as `` `<app-id>:<region-id>` ``.
  - `- Scope: <scope>`: the scope the feature depends on, from the seam file's
    vocabulary, or `none`. It equals the region's scope.
  - ``- Requested: `<region-id>` (<what happened>)``: present only when the owner asked
    for a different place; it records the requested parent region and the outcome.
  - `- Reason: <sentence>`: why the feature sits in that region, in terms of the data it
    reads.
- **Amendment item.** `- <YYYY-MM-DD>: <what changed and why>` under `## Amendments`.

## Template

The template below is the starting file; replace every angle-bracket placeholder:

```markdown
# Requirements: <epic title>

Epic: <tracker reference> · Status: draft

<Opening paragraph. State the scope: what the epic changes for the user, and what this
file leaves to the design note (layout, components, copy). Name the audience: the owner,
the UX designer who starts from this file in a fresh session, and the agents who cut the
tickets. Name the prerequisites: the epic, the research it links, and the app's screen
map.>

## Problem

<What the user cannot do today, or does at a cost, and the evidence for it. One or two
paragraphs, grounded in the epic and its research.>

## User stories

Each story names one user, one capability and the outcome it serves:

### US-1: <short title>

As <a user the app has>, I want <a capability>, so that <an outcome>.

<Optional paragraph: the conditions under which the story counts as met, stated as
behavior, not as interface.>

States: populated, empty (<what the user sees and can do>), loading,
failure (<what the user sees and can do>).

## Functional goals

The epic is done when the app meets these goals:

- G-1: <a behavior a reviewer can verify>

## Screen-map placement

Each feature is placed by the scope it depends on:

### F-1: <feature name>

- Stories: US-1
- Region: `<region-id>` (new)
- Scope: <scope>
- Reason: <The feature reads ..., so it sits in a <scope> region.>

## Out of scope

<What the epic leaves out on purpose, and where it goes instead.>

## Open questions

None.

## Amendments

None.
```

## Writing rules

The file is human-facing and follows the house voice. These rules apply on top of it:

- A story names behavior and outcome. It names no component, no layout and no label; the
  UX designer chooses the first two, and the copy sub-session writes the third.
- A states line names states in the user's terms (`populated`, `empty`, `loading`,
  `failure`, `offline`, `partial`), never in component terms. A state's clause states what
  the user sees and can do in that state, as behavior, not as a message's wording.
- A reason names the data a feature reads, because the data determines the scope.
- Once the status reads `approved`, the body above `## Amendments` is frozen. A change
  becomes a dated amendment entry that names the stories, goals or features it alters;
  a placement change also updates the screen map in the same commit. An amendment that
  changes a placement or a story goes back to the UX designer before tickets are cut,
  unless it records a difference that the approved design note already lists; that
  amendment follows the design and goes back to nobody.
