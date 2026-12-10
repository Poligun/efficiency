# Design

This file states how this repository runs its design workflow. The `product-manager` and
`ux-designer` skills read it first and take every path and command from it. The screen
map format is defined in the product-manager skill's `references/screen-map.md`.

## Identity

- Apps: `web` (one screen map)
- Surfaces: the browser app, a page, at the laptop and desktop form factors
- Scopes: `account`, `household`, `instance`
- Form factors: `laptop`, `desktop`
- Scope meanings: `account` selects one bank account's transactions and rules,
  `household` every account and member of one household, and `instance` the whole
  installation across households.
- Design system: Material 3, reached only through the component layer
- UX principles: `docs/design/principles.md`
- Copy model: Fable, in a sub-session that writes every user-visible string
- Tracker: not yet available (epics are files under `docs/epics/`)

## Paths

- Screen maps: `docs/design/screen-maps/`
- Requirements: `docs/product/` (one `<epic>-<slug>.md` per epic)
- Design notes: `docs/design/` (one `<epic>-<slug>/` directory per epic, holding the
  design note, the sketches and the comment file)
- State tables: not yet available (#21)
- Goldens: not yet available (#21)
- Message catalog: `web/lang/en.json`
- Component layer: not yet available (#20)
- Sketches: `docs/design/<epic>-<slug>/*.excalidraw`
- Workbench comments: not yet available (#23)
- Known findings: not yet available (#22)
- Inventory: not yet available (#22)
- Copy-scan allowlist: `web/lang/copy-scan-allow.json`

## Commands

- Screenshot suite: not yet available (#21)
- Update goldens: not yet available (#21)
- Checks: not yet available (#22)
- Workbench: not yet available (#23)
- Extract messages: `npm run messages`
- Copy scan: not yet available (#22)

## When the pass applies

The design pass is required for an epic that adds a screen or restructures one, and
skipped for an epic that touches a single existing control.

## Deviations

None.
