# Glossary

The terms below belong to the `ux-designer` skill. Instaload's ADR 0046 (the design
workflow) is their source. The terms this skill shares with the `product-manager` skill,
such as requirements, screen map, scope, design seam and design pass, are defined once in
[product-manager/meta/glossary.md](../../product-manager/meta/glossary.md).

- **Design note**: an epic's design document,
  `docs/design/<epic>-<slug>/design-note.md`, holding the structure pass, the states of
  each screen, the interactions, the components, the copy placeholders, the inventory
  estimate, the rule self-check and the owner's notes. Its shape is
  [references/design-note-template.md](../references/design-note-template.md).
- **Structure pass**: the step that precedes any mock (rule UX-11). It derives the task
  flow from the stories and names the screens, steps, dialogs and pages the flow
  needs. It then records, for every region the epic places or sits beside, whether the
  region is new, stays, moves, splits, merges or goes, and checks each region against the
  scope it reads (UX-10), entity links (UX-12), text beyond labels and status (UX-9) and
  the inventory budget (UX-4).
- **Mock**: one state of a screen built from the component layer with fixture props and
  no side effects, registered as a row of a state table. The approved mock is production
  presentational code that the wiring tasks build on.
- **State table**: a surface's declarative list of the states the screenshot suite
  captures, each with its mounted component, fixtures, the steps before the capture and
  the supported form factors.
- **Golden**: the committed screenshot of one state at one form factor, colour scheme and
  locale, on one platform, stored at
  `__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png`, so every
  combination of a state has the same file name.
- **Server-supplied copy**: text a server writes for the product that the screen renders
  as data, outside the catalog, such as a job's description. The state table declares it
  (instaload's field is `serverCopy`), and UX-3 and UX-4 count it as copy, never as user
  data.
- **Placeholder**: a catalog message whose id the designer declares, following copy.md's
  `screen.part.name.kind` convention, and whose text the copy sub-session writes.
- **Workbench comment**: a note the owner attaches to one element of one state at one
  form factor in the workbench, and, when the note records them, on one surface and in
  one locale. The comment file in the design directory stores it with its thread of
  replies. The designer marks an open note addressed with a one-line reply, and only the
  owner closes a note or reopens it. The note names its element as the checks do, so a
  note and a known-findings row that read alike name the same element. The format is in
  the product-manager skill's
  [references/design-seam.md](../../product-manager/references/design-seam.md).
- **Known-findings file**: a surface's committed list of check findings that the owner
  has waived, such as a UX-4 excess, each row with its rule ID, state, form factor,
  locale, element name for a check that reports elements, waived value, design-note link
  and approval date. A check accepts a waived finding up to the waived value; review mode
  reports it as known, not new.
- **Review mode**: the skill's second mode, which reads a shipped surface's state table,
  goldens, inventory, check results and known findings, reports each finding by rule ID
  with what caught it, and proposes `type/bug` issues for defects and `type/idea` issues
  for restructures. A second pass walks each state as its user and reports what blocks
  or degrades the task although no rule names it, each as a row whose Rule cell reads
  `none` and as a `type/idea` issue for a candidate rule. It edits nothing.
