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
computed `padding`, `margin`, `gap`, `row-gap` and `column-gap` of every visible element the
app renders, and reports a nonzero value that is not a multiple of 4 CSS pixels. Each finding
cites M3-1 with the element, the property and the value. Spacing utilities on the app's token
scale produce multiples of 4 by construction, so a finding usually traces to an arbitrary
value (M3-4) or a hand-written style.

A reviewer leaves these near misses alone:

- Border widths and outline offsets, such as a 1px divider, which are neither gaps nor
  padding.
- Positions that result from centring or from line height, such as a 20px label centred in a
  48px row; the check reads declared spacing, not measured offsets.
- Spacing inside a control library's shadow DOM, which the app does not set and the check
  does not reach.

### M3-2: An interactive target is at least 48×48 CSS pixels

Enforced by: check `target-size`.

Material 3's
[accessibility guidance](https://m3.material.io/foundations/accessible-design/accessibility-basics)
sets 48×48dp as the minimum target for any interactive element, whatever the size of its
visible part. The check finds the interactive elements by role in the accessibility tree, as
UX-4 counts them. Listener inspection through the Chrome DevTools Protocol's
`DOMDebugger.getEventListeners` does not serve here, because React attaches its event
listeners to the root container rather than to each element.

The check skips three kinds of element before it hit-tests:

- An inert element, and an element behind an open modal, which is one in the browser's top
  layer or marked `aria-modal="true"`.
- A disabled control: one with `disabled`, with `aria-disabled="true"` or with
  `pointer-events: none`, as UX-5 exempts it.
- An element with no visible rectangle, as defined below.

The check then hit-tests each remaining element at nine sample points around the centre of
its border box, each point inset by 1 CSS pixel:

- the centre
- the four edge midpoints of the 48×48 CSS-pixel square centred there
- four points at 45° on the circle inscribed in that square, 23 CSS pixels from the centre,
  in place of the square's corners, so a round control's `border-radius` does not cost it a
  sample

The element's visible rectangle bounds the samples. It is the element's box clipped by every
scroll ancestor and by the viewport, minus any sticky or fixed overlay that the component
layer marks with `data-overlay`, such as a top app bar. A sample point outside the visible
rectangle is skipped, not failed. At each remaining point, `document.elementsFromPoint` lists
the elements under the pointer, and the topmost must be the element, one of its descendants,
or its shadow host. The test reads the hit area the browser actually uses, so it needs no
knowledge of how a control library draws its touch target and holds across library
versions. The check reports an element that loses any sample point, citing M3-2 with the
element and the element that received the hit. A 24px icon inside a 48px icon button passes,
because the button receives every hit.

A reviewer leaves these near misses alone:

- A link inside a run of text, whose target is the line it sits on; WCAG 2.2 success
  criterion 2.5.8 exempts inline targets as well.
- A control whose visible part is small but whose hit area reaches 48 CSS pixels in each
  direction. The check passes it, and a reviewer does not ask for a larger visual.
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
utility classes that compile to them, outside the primitive's own source. The check finds, in
each rendered state, every element whose content exceeds its box on a scrolling axis and that
shows a scroll bar, measured as a nonzero difference between its offset size and its client
size. Findings from both cite M3-3. The check also catches the document's own scroll bar,
which no source line declares.

A reviewer leaves these near misses alone:

- `overflow: hidden` and `overflow: clip`, which clip without scrolling, as at a card's
  rounded corners.
- A multi-line text field, whose scrolling belongs to the native control. The component layer
  styles that scroll bar, and the check skips form controls.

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
