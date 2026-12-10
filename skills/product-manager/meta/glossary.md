# Glossary

The terms below belong to the design workflow that the `product-manager` and `ux-designer`
skills run. Instaload's ADR 0046 (the design workflow) is the source of the workflow; the
tracker vocabulary is in [pm-setup/meta/glossary.md](../../pm-setup/meta/glossary.md).

- **Product manager**: the design role that grills the owner on a front-end epic and
  writes its requirements with user stories, before any mock exists. The
  `product-manager` skill plays it. No document or chat message abbreviates the name.
- **Project manager**: the tracker role that audits the issue invariants and reports the
  work frontier. The `project-manager` skill plays it; it has no part in the design
  workflow. No document or chat message abbreviates the name.
- **UX designer**: the design role that starts from the requirements file alone, in a
  fresh session, and produces the design note and the mocks. The `ux-designer` skill
  plays it.
- **Requirements**: an epic's product document, `docs/product/<epic>-<slug>.md`, holding
  the problem, the user stories with their states, the functional goals and the
  placement of each feature in the screen map. It is editable while its status reads
  `draft` and changes only by dated amendment entries once the owner approves the mocks.
  The requirements file is the only handoff from the product manager to the UX designer.
- **Screen map**: an app's committed navigation tree, one line per region, giving each
  region's parent, scope, source file and description. The format is
  [references/screen-map.md](../references/screen-map.md).
- **Region**: a part of an app's interface that a person can point at and that holds a
  feature, such as a page, a tab, a panel or a dialog. Each region has one line in the
  screen map.
- **Scope**: the selection or context a region shows or acts on, such as one profile,
  every profile, or the machine. Each repository declares its scope vocabulary in the
  design seam, from the narrowest to the widest; the scope `none` belongs to every
  vocabulary and marks a region that shows nothing beyond the app's own navigation. A
  feature sits in a region whose scope equals the scope the feature depends on.
- **UX-10 hit**: a region whose scope is wider than that of its nearest ancestor whose
  scope is not `none`, as the checker's mechanical test finds it. UX-10 (a region sits
  inside a scope it does not use) stays a judgment rule, so a hit is not an error. A hit
  that the region's map line does not record is reported as a map warning, and the
  screen map records a break as built by listing `UX-10` on the region's line.
- **UX-10 candidate**: a UX-10 hit on a region that a requirements file places a feature
  in, which the map does not record. The checker exits 3 on a candidate, and the product
  manager resolves it with the owner before the handoff.
- **Design seam**: the file `.claude/design.md`, which names a repository's apps, scope
  vocabulary, design paths and design commands, so the design skills read it instead of
  hardcoding either. The template is
  [references/design-seam.md](../references/design-seam.md); the tracker counterpart is
  the seam file `.claude/tracker.md`.
- **Design pass**: the run of both design roles over one epic, from requirements to the
  owner's approval of the mocks. It is required for an epic that adds or restructures a
  screen and skipped for one that touches a single existing control.
