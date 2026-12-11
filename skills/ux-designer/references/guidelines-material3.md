# Material 3 guidelines

This file holds the Material 3 rules of the `ux-designer` skill, M3-1 to M3-6: the rules for
an app whose design system is [Material 3](https://m3.material.io), whatever control library
renders it. The generic rules, the conventions for rule IDs, the form factors and the
inventory budget live in [guidelines-generic.md](guidelines-generic.md).

The readers are the UX designer, the reviewer of a design PR, and the engineer who
implements a check, as in the generic file. This file applies to an app with two properties.
The app styles every surface through the Material 3 system tokens, the `--md-sys-*` custom
properties. It also keeps a component layer: one package of components that screens import,
which wraps the control library in one place and builds the components the library lacks
over the tokens (instaload's ADR 0045 records that layer for one app).

## Rule IDs and enforcement

The M3 family follows the conventions in the generic file's
[Rule IDs and enforcement](guidelines-generic.md#rule-ids-and-enforcement): an ID is never
renumbered or reused, a new rule takes the next number in its family, and the rule table of
instaload's ADR 0046 is the interface between these rules and the checks that cite them. An
M3 ID appears in this file only, and a UX ID in the generic file only.

## Rules

The six Material 3 rules follow in ID order.

### M3-1: Gaps and padding sit on the 4dp grid

Enforced by: check `spacing-grid`.

Material 3 aligns
[spacing](https://m3.material.io/foundations/layout/understanding-layout/spacing) to a grid
of 4dp increments, and the suite treats one CSS pixel as one dp. The check reads the
declared spacing of every drawn element the app renders, in the document and in every open
shadow tree a control library does not own: the padding and margin of each side, the row
gap and the column gap. It reads each as CSS Typed OM's computed value
(`computedStyleMap()`), a length in CSS pixels whatever unit declared it. A keyword such as
`auto` or `normal`, a percentage and a `calc()` that mixes them are no declared length, so
the check never reads the offsets that centring and line height produce. Only spacing that
lays something out counts: an inline box's top and bottom margins do not, a row gap counts
on a flex or grid container only, and a column gap on a flex, grid or multi-column
container only.

The check reports each nonzero length that sits off the grid, more than 0.01 CSS pixels
from a multiple of 4, which forgives the rounding of a length declared in `rem` or `em`. A
negative margin is measured by its size. Each finding cites M3-1 with the element and each
property off the grid with its length. Its measured value is the largest such length,
rounded up to whole CSS pixels, so `padding-top: 6px` gives 6. An M3-1 waiver row names the
element, and its waived value is a length in CSS pixels. Spacing utilities on the app's
token scale produce multiples of 4 by construction, so a finding usually traces to an
arbitrary value (M3-4), a hand-written style or a control library's own metrics.

A reviewer leaves these near misses alone:

- Border widths and outline offsets, such as a 1px divider, which are neither gaps nor
  padding and which the check does not read.
- Positions that result from centring or from line height, such as a 20px label centred in a
  48px row; the check reads declared lengths, not measured offsets.
- Spacing inside the shadow trees of a control library's own elements, which the app does
  not set. As of 2026-12-10 instaload's check skips the shadow trees of Material Web's
  `md-*` elements; an app on another library names that library's elements.

### M3-2: An interactive target is at least 48×48 CSS pixels

Enforced by: check `target-size`.

Material 3's
[accessibility guidance](https://m3.material.io/foundations/accessible-design/accessibility-basics)
sets 48×48dp as the minimum target for any interactive element, whatever the size of its
visible part. The check finds the interactive elements by role, as UX-2 defines the set in
the generic file. Listener inspection through the Chrome DevTools Protocol's
`DOMDebugger.getEventListeners` does not serve here, because React attaches its event
listeners to the root container rather than to each element.

The check skips four kinds of element before it hit-tests:

- An element the user cannot reach: one that is inert or under `aria-hidden="true"`, on
  itself or an ancestor, and one an open modal covers, as UX-5 defines the topmost open
  modal.
- A disabled control: one that UX-5 treats as disabled, or that has `pointer-events: none`.
- A link inside a run of text: an inline element whose nearest block holds drawn text
  outside it. Its target is the line it sits on, and WCAG 2.2 success criterion 2.5.8
  exempts inline targets as well.
- An element with no drawn box, other than the transparent native input that a library lays
  over the control it draws, which UX-2 counts as that control.

A native control hidden in the visually hidden pattern, as a slider hides its range input
inside its thumb, is measured through its nearest drawn ancestor, the element that takes
its pointer, and the finding names that element. The check skips such a control when that
ancestor is itself a control, which the check measures in its own right, as UX-5 states. A
target that the viewport or its scroll
containers hide entirely is unmeasured: the check scrolls nothing, because scrolling would
change the state it measures, and it reports the target with the value 0.

The check then hit-tests nine sample points around the centre of the element's border box,
each inset by 1 CSS pixel from the edge of the 48×48 CSS-pixel square centred there:

- the centre
- the four edge midpoints of the square
- four points at 45° on the circle inscribed in the square, 23 CSS pixels from the centre,
  in place of the square's corners, so a round control's `border-radius` does not cost it a
  sample

The visible rectangle bounds the samples. It is the square cut by the element's scroll
containers and by the viewport. A sample point outside the visible rectangle is skipped, not
failed, and so is a point under a sticky or fixed overlay that the component layer marks
with `data-overlay`, such as a top app bar, unless the overlay holds the element. At each
remaining point, `elementsFromPoint` on the element's own document or shadow root lists the
elements under the pointer, and the topmost must be one of these:

- the element or one of its descendants, in the DOM or in the flattened tree
- the element's shadow host, where the host delegates focus into its shadow tree or the
  element is the only control in that tree
- one of the element's labels, or an element inside one, since a click on a label activates
  its control and so extends the target

The test reads the hit area the browser actually uses, so it needs no knowledge of how a
control library draws its touch target and holds across library versions. The check reports
an element that loses any sample point, citing M3-2 with the element and the elements that
took the lost points. A 24px icon inside a 48px icon button passes, because the button
receives every hit. The measured value is the number of sample points lost, from 1 to 9, or
0 for an unmeasured target. An M3-2 waiver row names the element, and its waived value is a
number of sample points.

A reviewer leaves these near misses alone:

- A link inside a run of text, whose target is the line it sits on, which the check skips.
- A control whose visible part is small but whose hit area reaches 48 CSS pixels in each
  direction, through its own box, a pseudo-element or a label. The check passes it, and a
  reviewer does not ask for a larger visual.
- An element that takes focus only from a script, with `tabindex="-1"` and no interactive
  role, such as a heading that receives focus after navigation.
- A disabled control, which the check skips.
- A control partly scrolled out of view or partly under a marked overlay, whose hidden
  samples the check skips.

### M3-3: Scrolling goes through the `Scrollable` primitive; no native scroll bar shows

Enforced by: check `native-scrollbar`, lint `overflow-primitive`.

A scrolling region uses the component layer's `Scrollable` primitive, which hides the
browser's scroll bar and draws the app's scroll indicator from the system tokens. The rule is
an addition to the Material 3 specification: the browser's scroll bar differs by browser and
platform and takes no colour from the tokens, so it breaks the surface in one scheme or the
other. The lint rejects `overflow: auto` and `overflow: scroll` on either axis, and the
utility classes that compile to them, outside the primitive's own source.

A shown bar is a nonzero difference between an element's offset size and its client size,
less its borders. A headless browser can hide scroll bars, which leaves that difference at
zero, so the check reports every drawn element that scrolls outside the primitive: one whose
`overflow` on an axis is `auto` or `scroll` and whose content exceeds its client size on
that axis by more than 1 CSS pixel, or that shows a gutter of more than 1 CSS pixel for a
bar. The primitive marks its scrolling element, and the check reports that element only
where a gutter still shows; as of 2026-12-10 instaload's primitive marks it with
`data-scrollable`. The check skips form controls, `input`, `select` and `textarea`, and an
element whose `display` is `inline`, `contents` or `none`, which forms no scroll container.

The check also catches the document's own scroll bar, which no source line declares. The
document scrolls on an axis unless the element that holds the viewport's overflow hides or
clips it on that axis: the body, while the root's `overflow` is `visible`, and the root
otherwise. Its finding names `html`, and the body is then not reported as an element of its
own. Findings from the check and the lint cite M3-3. The check's measured value is how far
the element scrolls on its longer scrolling axis, in CSS pixels, or 0 for an element that
shows a gutter without scrolling. An M3-3 waiver row names the element, and its waived value
is that distance.

A reviewer leaves these near misses alone:

- `overflow: hidden` and `overflow: clip`, which clip without scrolling, as at a card's
  rounded corners.
- A multi-line text field, whose scrolling belongs to the native control. The component layer
  styles that scroll bar, and the check skips form controls.
- The primitive's own scrolling element, while it shows no native bar.

### M3-4: Colour, shape, spacing and type come from the system tokens

Enforced by: lint `tokens-only`.

Material 3 expresses a design as
[tokens](https://m3.material.io/foundations/design-tokens/overview): colour roles, a shape
scale and a type scale, published as `--md-sys-*` custom properties, together with the
spacing scale of M3-1. The app's token stylesheet writes the values for both colour schemes
and maps them into its utility classes, so a change to one token re-themes every surface.
The lint reads UI source outside that stylesheet and rejects literal values for the four
kinds: a hex, `rgb()`, `hsl()` or named colour, a pixel radius, a font size or family, a
spacing length, and utility classes with arbitrary values such as `bg-[#fff]` or `p-[13px]`.
Each finding cites M3-4 and names the token the value should use.

A reviewer leaves these near misses alone:

- `transparent`, `currentColor`, `inherit` and zero.
- Layout sizes with no token behind them: a column width, a maximum line length, a
  percentage or an aspect ratio.
- The token stylesheet itself, where the literal values live.

### M3-5: A screen imports the app's component layer only

Enforced by: lint `component-layer-only`.

A screen builds its interface from the app's component layer and nothing below it. Because
the layer wraps the control library in one place, a change of library or a fix to one
component lands in one package. The lint reads each screen module and rejects an import from
the control library or from another UI component library, and a custom element of the
library named directly in markup, such as an `md-` element. Each finding cites M3-5.

A reviewer leaves these near misses alone:

- The component layer's own modules, which are the one place the library is imported.
- Libraries that render nothing, such as formatting, the message catalog's runtime or state
  management.
- Plain HTML elements used for layout, such as `div` and `section`; they are not imports.

### M3-6: Component choice and containment follow the Material 3 specification

Enforced by: judgment.

The Material 3 specification describes each component by the job it does. A screen that
departs from Material 3 usually picked a component for its look rather than its job, or put
content in a container that the content did not need. The recorded case is a set of
pipelines shown as cards with no way to collapse them. The designer applies this rule in
the structure pass and again in review, using the guidance below, and cites the component's
page on m3.material.io for any decision the guidance does not settle. Each guidance item
ends in a tag: `[spec]` marks a restatement of the Material 3 specification, and `[house]`
marks this file's guidance where the specification is silent.

A reviewer leaves these near misses alone:

- A component the specification lacks, built by the app over the tokens, such as a dense
  grid of posts. The app sets its density, and the review judges the component against the
  nearest Material 3 component rather than against a missing page.
- A departure that the app's own guidelines record with a reason.

#### Lists, cards and tables

Choose the collection component by what the user does with the items:

- Use a [list](https://m3.material.io/components/lists/guidelines) when the items share one
  structure and the user scans them or picks one: jobs, files, profiles and settings are
  lists. [spec]
- Use [cards](https://m3.material.io/components/cards/guidelines) when each item is one
  subject with its own content and actions, the items differ in kind or carry media, or the
  user acts on each item as a whole by opening, dragging or dismissing it. [spec]
- Use a table when the user compares more than about three attributes across the items, or
  sorts by them. Material 3 has no data table component, so the component layer builds one
  over the tokens. [house]
- Never nest a card inside a card; a group inside a card is a list or a section with a
  heading. [house]

A homogeneous collection drawn as cards repeats a border, an elevation and padding per item
without adding information, and it fits fewer items above the fold than a list of the same
items.

#### Containment

Group content by the lightest means that makes the grouping clear, in this order:

1. Use proximity and the spacing scale to separate groups. [house]
2. Add a heading or a divider when the groups need names or a visible boundary. [house]
3. Add a container, starting with a tonal surface from the surface-container colour roles
   and moving to an outlined or elevated card only when the group needs to stand out.
   [house]

A container is warranted when the group reads as one unit distinct from its neighbours: the
user acts on it as a whole, it scrolls on its own, or it sits at the same level as unrelated
content. A region holds one level of containers at most.

#### Collapsible sections

Make a section collapsible when it repeats a block of detail per item and the user needs that
detail for one item at a time. The section follows this pattern:

- Each item shows a one-line summary: its name, its status and the one count that matters.
  [house]
- The summary row ends in an icon button that expands the detail beneath it and reports its
  state through `aria-expanded`. [house]
- An item that needs attention, such as one with an error or one that is running, starts
  expanded; the rest start collapsed. [house]
- When the summary already carries everything the user acts on, the detail goes and the
  section stays a plain list. [house]

#### Actions and selection

Match each control to the job the specification assigns it:

- Use a filled [button](https://m3.material.io/components/all-buttons) for the primary
  action, tonal or outlined buttons for secondary actions, and text buttons for low-emphasis
  actions and dialog actions. [spec]
- Give a region one filled button at most. [house]
- Use a switch for a setting that applies at once, and a checkbox for selecting items or for
  a setting applied when a form is submitted. [spec]
- Use filter chips to narrow a collection, and
  [segmented buttons](https://m3.material.io/components/segmented-buttons/guidelines) to
  choose among two to five options of one view. [spec]
- Use a [navigation bar](https://m3.material.io/components/navigation-bar/guidelines) of
  three to five destinations at compact width, and a navigation rail at medium width and
  wider, collapsed or expanded. Material 3 Expressive (2025) replaces the navigation drawer
  with the expanded navigation rail. [spec]
- Use tabs for peer views within one screen, not for app destinations. [spec]
- Use a snackbar for brief feedback on an action, with one action at most, and a dialog only
  when the user must decide before continuing. [spec]
