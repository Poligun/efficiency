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

Each rule keeps two kinds of text apart, as the generic file's opening describes. The rule
part comes first and holds for any Material 3 app: what the rule demands, why, how a
designer applies it in review, and its near misses. One subsection headed
`Measurement (<implementation>, as of <date>, <commit>)` follows where a check or a lint
enforces the rule, and records how that implementation measures it. As of 2026-12-19 the one
implementation is instaload's, read at commit `3534132` of its main branch, where the
control library is Material Web. The measurement subsections move beside the checks when the
checks land in the `bazel-monorepo` skill, and this file then keeps the rule parts and a
link to each check.

## Rule IDs and enforcement

The M3 family follows the conventions in the generic file's
[Rule IDs and enforcement](guidelines-generic.md#rule-ids-and-enforcement): an ID is never
renumbered or reused, a new rule takes the next number in its family, and the rule table of
instaload's ADR 0046 is the interface between these rules and the checks that cite them. An
M3 ID appears in this file only, and a UX ID in the generic file only. Element names,
known-findings rows and waivers work as that section defines them.

## Rules

The six Material 3 rules follow in ID order.

### M3-1: Gaps and padding sit on the 4dp grid

Enforced by: check `spacing-grid`.

Material 3 aligns
[spacing](https://m3.material.io/foundations/layout/understanding-layout/spacing) to a grid
of 4dp increments. Every gap between elements and every padding inside one is a multiple of
4dp, so edges that should align do align, and the rhythm of a screen survives a change to
any one component. The rule covers the spacing the app sets. The metrics inside a control
library's own components are the library's.

In review, the designer looks for the odd value: a 6 or 10 between a label and its field, a
padding of 14 on one card among cards of 16, a row that sits two pixels off its neighbours.
Such a value usually traces to an arbitrary value in a style (M3-4) or to a hand-written
style where a step of the spacing scale belongs. The fix is the nearest step that keeps the
layout, not a waiver.

A reviewer leaves these near misses alone:

- Border widths and outline offsets, such as a 1px divider, which are neither gaps nor
  padding and which the check does not read.
- Positions that result from centring or from line height, such as a 20px label centred in a
  48px row; the check reads declared lengths, not measured offsets.
- Spacing a control library sets for its own elements, which the app does not set: the
  spacing inside their shadow trees, and the padding and margins a library element's own
  stylesheet gives its host. Spacing the page declares for such a host still counts.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The suite treats one CSS pixel as one dp. The check reads the declared spacing of every
drawn element the app renders, in the document and in every open shadow tree a control
library does not own: the padding and margin of each side, the row gap and the column gap.
It reads each as CSS Typed OM's computed value (`computedStyleMap()`), a length in CSS
pixels whatever unit declared it. A keyword such as `auto` or `normal`, a percentage and a
`calc()` that mixes them are no declared length, so the check never reads the offsets that
centring and line height produce. Only spacing that lays something out counts: an inline
box's top and bottom margins do not, a row gap counts on a flex or grid container only, and
a column gap on a flex, grid or multi-column container only. An element that draws no box,
under `display: contents`, is skipped.

The check reports each nonzero length that sits off the grid, more than 0.01 CSS pixels
from a multiple of 4, which forgives the rounding of a length declared in `rem` or `em`. A
negative margin is measured by its size.

The control library's elements are those whose tag starts with `md-`, Material Web's; an app
on another library names that library's elements. The check treats them in two ways:

- It does not enter the shadow tree of an `md-*` element, so the spacing the library sets
  inside its components is never read. Content the app slots into such an element sits in
  the app's own tree and is read.
- On an `md-*` host itself, a length off the grid counts only where the page declares that
  property for the host. The host's own stylesheet sets the rest, as a button's block
  padding, and that spacing is the library's.

The page declares a property for a host in the host's inline style, or in a rule of the
stylesheets of the host's own tree whose selector matches the host. The tree is the
document, or the shadow root the host sits in, with its adopted stylesheets; a tree's rules
reach the elements of that tree only. The reading follows these rules:

- A declaration counts when its value is a length of the page's own: not empty, not one of
  the CSS-wide keywords `inherit`, `initial`, `unset`, `revert` and `revert-layer`, and not
  zero.
- A side can arrive under the physical longhand, such as `padding-top`, under the logical
  longhand that maps to it, under the logical shorthand of its axis, such as
  `padding-block`, or under the `padding` or `margin` shorthand. A gap can arrive as
  `row-gap`, `column-gap` or `gap`. A shorthand that holds a `var()` leaves its longhands
  empty in the declaration block, as each of Tailwind's spacing utilities does, so the
  check reads the shorthand as well.
- A logical side maps to a physical one in the host's own writing mode and direction. In a
  horizontal mode the block axis runs down and the inline axis runs with the direction. In
  a vertical mode the block axis runs from the right in `vertical-rl` and `sideways-rl` and
  from the left otherwise, and the inline axis runs down, or up in `sideways-lr`, and `rtl`
  reverses it.
- The check reads style rules through `@import`, through `@layer` blocks, through `@media`
  and `@supports` blocks whose condition holds, and into rules nested in a style rule, as
  Tailwind's variants nest theirs. A nested selector is read as CSS nesting reads it, with
  `&` standing for the parent's selector.
- The check skips the rules of `@container`, `@scope` and `@starting-style` blocks, whose
  conditions it does not evaluate, so spacing a page sets only there counts as the host's
  own. A stylesheet from another origin exposes no rules and declares nothing the check
  can read.
- The check does not resolve the cascade. One matching rule that sets the side is enough
  for the computed length to count, whichever declaration wins.

Each finding cites M3-1 with the element and each property off the grid with its length. Its
measured value is the largest such length, rounded up to whole CSS pixels, so
`padding-top: 6px` gives 6. An M3-1 waiver row names the element, and its waived value is a
length in CSS pixels. Spacing utilities on the app's token scale produce multiples of 4 by
construction, so a finding usually traces to an arbitrary value (M3-4), a hand-written
style or a control library's own metrics.

### M3-2: An interactive target is at least 48×48 CSS pixels

Enforced by: check `target-size`.

Material 3's
[accessibility guidance](https://m3.material.io/foundations/accessible-design/accessibility-basics)
sets 48×48dp as the minimum target for any interactive element, whatever the size of its
visible part. A smaller target is missed by a thumb, by a user with a tremor and by anyone
on a moving train. The target is the area that takes the press and activates the control,
not the area the control paints: a 24px icon inside a 48px icon button passes.

Two controls cannot share one area. Where two targets would overlap, each counts only the
part that activates it, so two small controls side by side do not make up for each other,
and neither do a list row and the icon button at its end.

In review, the designer looks for small controls placed close together: icon buttons in a
dense toolbar, a chip's remove button, the trailing controls of a list row, checkboxes in a
compact table. For each, the designer asks whether a press 24 pixels from the control's
centre, in any direction, still activates that control. A control the state cannot press,
because it is disabled or covered, is not measured.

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
- A control under its own open popup, such as a menu's button while the menu is open over
  it. The part the popup covers returns when the popup closes, and the check skips it.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check finds the interactive elements by role, as UX-2 defines the set in the generic
file. Listener inspection through the Chrome DevTools Protocol's
`DOMDebugger.getEventListeners` does not serve here, because React attaches its event
listeners to the root container rather than to each element.

The check skips four kinds of element before it hit-tests:

- An element the user cannot reach: one that is inert or under `aria-hidden="true"`, on
  itself or an ancestor, and one an open modal covers, as UX-5 defines the topmost open
  modal.
- A disabled control: one that UX-5 treats as disabled, a disabled custom element's host
  and what it draws included, or one that has `pointer-events: none`.
- A link inside a run of text: an element whose `display` is `inline` or `contents` and
  whose nearest block holds drawn text outside it. Its target is the line it sits on, and
  WCAG 2.2 success criterion 2.5.8 exempts inline targets as well.
- An element with no drawn box, other than the transparent native input that a library lays
  over the control it draws, which UX-2 counts as that control.

A native control hidden in the visually hidden pattern, as a slider hides its range input
inside its thumb, is measured through its nearest drawn ancestor, the element that takes
its pointer, and the finding names that element. The check skips such a control when that
ancestor is itself a control, which the check measures in its own right, as UX-5 states. A
target that the viewport or its scroll containers hide entirely is unmeasured: the check
scrolls nothing, because scrolling would change the state it measures, and it reports the
target with the value 0.

The check then hit-tests nine sample points around the centre of the element's border box,
each inset by 1 CSS pixel from the edge of the 48×48 CSS-pixel square centred there:

- the centre
- the four edge midpoints of the square
- four points at 45° on the circle inscribed in the square, 23 CSS pixels from the centre,
  in place of the square's corners, so a round control's `border-radius` does not cost it a
  sample

The visible rectangle bounds the samples. It is the square cut by the element's scroll
containers and by the viewport; an ancestor that hides its overflow without scrolling does
not cut it. A sample point outside the visible rectangle is skipped, not failed, and so is
a point under a sticky or fixed overlay that the component layer marks with `data-overlay`,
such as a top app bar, unless the overlay holds the element. At each remaining point,
`elementsFromPoint` on the element's own document or shadow root lists the elements under
the pointer, and the topmost must land on the element. It lands in these cases:

- It is the element.
- It is one of the element's descendants, in the DOM or in the flattened tree, and no other
  control lies on the path from it up to the element.
- The element sits in a shadow tree, and the topmost is a part its host draws, in the
  host's shadow tree or slotted into it, with no other control on the path from it up to
  the host. A control library draws one control as several parts of its host's tree, as a
  text field takes the pointer for its input in the wrapper around it. Whether the host
  delegates focus makes no difference to this case.
- The element sits in a shadow tree, and the topmost is the host itself, where the host
  delegates focus into its shadow tree or draws no interactive element besides the element,
  those that hold it and those it holds.
- It is one of the element's labels, or an element inside one, since a click on a label
  activates its control and so extends the target.

A hit on or inside another control is that control's, wherever it lies, and the element
loses the point. Another control is an interactive element, or a host whose drawn tree
holds one, that neither is the element nor holds it; an icon button slotted into a list row
is one. The path from the hit runs through its ancestors as drawn and through its DOM
ancestors, each chain that reaches the element or the host. Two controls in one host
therefore do not credit each other's hits, and a row does not take the points that fall on
the button at its end.

A sample point that an open popup of the element covers is skipped as well: the topmost
element there lies in the popup. The open popups are read in two ways:

- An element whose `aria-expanded` is `true` opens each element its `aria-controls` names,
  the id resolved in the element's own tree and then in the document.
- An open `md-menu`, by its `open` property or attribute, is the popup of its anchor: its
  `anchorElement`, or the element its `anchor` id names.

A popup counts for the element when its anchor is the element or holds it. A popup of
another control earns no exemption, so a control that someone else's open menu covers still
loses the points the menu takes.

The test reads the hit area the browser actually uses, so it needs no knowledge of how a
control library draws its touch target and holds across library versions. The check reports
an element that loses any sample point, citing M3-2 with the element and the elements that
took the lost points. The measured value is the number of sample points lost, from 1 to 9,
or 0 for an unmeasured target. An M3-2 waiver row names the element, and its waived value is
a number of sample points.

### M3-3: Scrolling goes through the `Scrollable` primitive; no native scroll bar shows

Enforced by: check `native-scrollbar`, lint `overflow-primitive`.

A scrolling region uses the component layer's `Scrollable` primitive, which hides the
browser's scroll bar and draws the app's scroll indicator from the system tokens. The rule is
an addition to the Material 3 specification: the browser's scroll bar differs by browser and
platform and takes no colour from the tokens, so it breaks the surface in one scheme or the
other.

In review, the designer finds every region that scrolls, in each state and at the smallest
form factor first, and confirms that each is a deliberate scroll region built on the
primitive. A page that scrolls as a whole is such a region too. A region that scrolls only
because its content outgrew its box in one state is a layout defect before it is a scroll
bar defect.

A reviewer leaves these near misses alone:

- `overflow: hidden` and `overflow: clip`, which clip without scrolling, as at a card's
  rounded corners.
- A multi-line text field, whose scrolling belongs to the native control. The component layer
  styles that scroll bar, and the check skips form controls.
- The primitive's own scrolling element, while it shows no native bar.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The lint rejects `overflow: auto` and `overflow: scroll` on either axis, and the utility
classes that compile to them, outside the primitive's own source.

A shown bar is a nonzero difference between an element's offset size and its client size,
less its borders. A headless browser can hide scroll bars, which leaves that difference at
zero, so the check reports every drawn element that scrolls outside the primitive: one whose
`overflow` on an axis is `auto` or `scroll` and whose content exceeds its client size on
that axis by more than 1 CSS pixel, or that shows a gutter of more than 1 CSS pixel for a
bar. The primitive marks its scrolling element with `data-scrollable`, and the check reports
that element only where a gutter still shows. The check skips form controls, `input`,
`select` and `textarea`, and an element whose `display` is `inline`, `contents` or `none`,
which forms no scroll container.

The check also catches the document's own scroll bar, which no source line declares. The
document scrolls on an axis unless the element that holds the viewport's overflow hides or
clips it on that axis: the body, while the root's `overflow` is `visible`, and the root
otherwise. Its finding names `html`, and the body is then not reported as an element of its
own. Findings from the check and the lint cite M3-3. The check's measured value is how far
the element scrolls on its longer scrolling axis, in CSS pixels, or 0 for an element that
shows a gutter without scrolling. An M3-3 waiver row names the element, and its waived value
is that distance.

### M3-4: Colour, shape, spacing and type come from the system tokens

Enforced by: lint `tokens-only`.

Material 3 expresses a design as
[tokens](https://m3.material.io/foundations/design-tokens/overview): colour roles, a shape
scale and a type scale, published as `--md-sys-*` custom properties, together with the
spacing scale of M3-1. The app's token stylesheet writes the values for both colour schemes
and maps them into its utility classes, so a change to one token re-themes every surface. A
literal value outside that stylesheet stays behind when the theme changes, and a literal
colour is usually right in one scheme only.

In review, the designer names the role of each value rather than the value: the colour role
a surface or a text takes, the step of the shape scale a corner takes, the type role a line
of text takes. A value with no role behind it is either a missing token, which the designer
proposes, or a departure to remove.

A reviewer leaves these near misses alone:

- `transparent`, `currentColor`, `inherit` and zero.
- Layout sizes with no token behind them: a column width, a maximum line length, a
  percentage or an aspect ratio.
- The token stylesheet itself, where the literal values live.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The lint reads UI source outside the token sources and rejects literal values for the four
kinds: a hex, `rgb()`, `hsl()` or named colour, a pixel radius, a font size or family, a
spacing length, and utility classes with arbitrary values such as `bg-[#fff]` or `p-[13px]`.
A value that reads a custom property through `var()` passes. Each finding cites M3-4 and
names the token the value should use.

### M3-5: A screen imports the app's component layer only

Enforced by: lint `component-layer-only`.

A screen builds its interface from the app's component layer and nothing below it. Because
the layer wraps the control library in one place, a change of library or a fix to one
component lands in one package, and every screen draws a control the same way.

In review, the designer checks that each control in a mock is a component of the layer. A
control the layer lacks is a proposal to add a component to the layer, not a reason to reach
past it from one screen.

A reviewer leaves these near misses alone:

- The component layer's own modules, which are the one place the library is imported.
- Libraries that render nothing, such as formatting, the message catalog's runtime or state
  management.
- Plain HTML elements used for layout, such as `div` and `section`; they are not imports.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The lint reads each presentational module outside the component layer and rejects an import
or a re-export from the control library or from another UI component library, type-only
imports included, and a custom element of the library named directly in markup, such as an
`md-` element. Each finding cites M3-5.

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
