# Generic UX guidelines

This file holds the generic rules of the `ux-designer` skill, UX-1 to UX-13: the rules every
app on the design workflow follows, whatever its component library. The Material 3 rules,
M3-1 to M3-6, live in [guidelines-material3.md](guidelines-material3.md), and the copy rules
behind UX-13 live in [copy.md](copy.md). This file also fixes the form factors the checks run
at and the inventory budget behind UX-4.

The readers are the UX designer who writes the design note and the mocks, the reviewer of a
design PR, and the engineer who implements a check. The file's prerequisite is the workflow
of instaload's
[ADR 0046](https://github.com/Poligun/instaload/blob/main/docs/adr/0046-design-workflow.md):
a mock is production presentational code rendered as one row of a surface's state table,
every string comes from a message catalog, and each app keeps a screen map of its regions and
the scope each region depends on.

Both guideline files keep two kinds of text apart. The rule part of a rule comes first: what
the rule demands, why, how a designer applies it in review, and the near misses a reviewer
leaves alone. It holds for any app, whatever program enforces the rule. Where a check or a
lint enforces the rule, one subsection follows under the heading
`Measurement (<implementation>, as of <date>, <commit>)`. It records how one implementation
measures the rule: what the program inspects, its thresholds, the exemptions it reads from
the DOM or the source, the value of a finding and the name of a finding. The shared sections
on enforcement, form factors and the inventory budget split the same way. A designer reviews
a screen from the rule parts alone. An engineer who writes a second implementation reads the
measurement parts as well, and finds every measured fact there.

As of 2026-12-19 the one implementation is instaload's, read at commit `3534132` of its main
branch. The measurement subsections stay in these files until the checks land in the
`bazel-monorepo` skill. They then move beside the checks, and these files keep the rule
parts and a link to each check.

## Rule IDs and enforcement

Every rule carries an ID from one of two families: UX for the generic rules and M3 for the
Material 3 rules. The families are shared with the checks of every app on this workflow. A
check's failure message cites the ID of the rule it enforces, and the rule table of ADR 0046
is the interface between this skill and those checks. IDs follow three conventions:

- An ID is never renumbered or reused, so a failure message stays traceable to its rule
  after the files change.
- A new rule takes the next number in its family, and each app on the workflow adds it to
  its copy of the rule table.
- An app's own guidelines, such as instaload's ADR 0040, form a layer on top of these files:
  they refine a rule for that app and never redefine its ID.

Each rule's `Enforced by:` line names what enforces it. A check is a program that runs inside
the screenshot suite on every state at every supported form factor and locale. A lint reads
the source and runs where no browser is needed. A rule marked judgment has no program behind
it: the designer applies it in the structure pass and in review, and a defect that review
finds becomes a check once it is measurable. Each rule part ends with the near misses a
reviewer leaves alone, and a rule that a check or a lint enforces then carries its one
measurement subsection; a judgment rule carries none.
[check_guidelines.py](../scripts/check_guidelines.py) verifies that both guideline files
agree with the rule table of ADR 0046, that every rule carries its near misses, and that the
measurement subsections follow this structure.

### Findings and their names

A check reports findings. A finding cites its rule and names the state, the form factor, the
colour scheme and the locale it occurred in, what it is about, and a measured value, a whole
number in a unit its rule defines. Most findings are about an element, and every check and
the workbench that pins an owner's note to an element name it by one rule. The name
therefore stays stable from run to run, a known-findings row keeps matching its finding, and
a note and a row that read alike name the same element.

A name reads `path "text" #n`. The path is the element's tag with its stable id and class,
prefixed by the components that hold it. The quote is the element's label or the text it
shows. The ordinal marks the second and later elements of one description in a state. A
finding about a pair of elements names both, and a few findings name a text, a message or a
count in place of an element, each as its rule defines.

### Known findings and waivers

A finding fails its suite until a change removes it or a known-findings row waives it. A
waiver is a row in the surface's committed known-findings file, whose path the repository's
design seam file, `.claude/design.md`, names. The row holds these fields:

- the rule ID
- the state
- the form factor, or the name of a popup's fixed size
- the locale
- optionally, the colour scheme
- what the finding names: for a check that reports elements, the element's name, or the
  pair's names; for UX-3, the text, the message or the collection's parent as the finding
  names it; for UX-4, the count, as UX-4 defines
- the waived value, in the unit of the rule's measured value
- a link to the design note that records the reason
- the date of the owner's approval, or `pending` until the owner approves the row

The file answers to five rules:

- A finding passes while its measured value stays at or below the row's waived value, so a
  further rise fails again.
- A row whose finding no longer occurs fails as well, so a change that removes a finding
  deletes its row in the same change, and the file only shrinks.
- A row without a scheme holds in both colour schemes, so its finding must show in each. A
  finding that shows in one scheme only needs a row that names the scheme.
- A baseline row records a finding the screens show as they stand, and `pending` marks a
  row the owner has not yet approved. The suite accepts a `pending` row exactly as it
  accepts a dated one, and the owner's approval replaces `pending` with the date.
- A new row is a new waiver: it needs a design note and the owner's approval. The one
  exception is the rename-only row, by the owner's decision of 2026-12-12. A change can
  give an element a new name while its finding stays, as a move to another control library
  changes tags and classes. Such a change replaces the old row with one that keeps the old
  row's rule, state, form factor, locale and scheme, names the element anew, and waives a
  value equal to or lower than the old one. That row needs no new waiver. A row at a
  higher value, or one for a finding the file did not hold, is a new waiver.

In review, the designer reads a waived finding as known up to its waived value, and reads a
`pending` row as a finding that no owner has accepted yet.

### Measurement (instaload, as of 2026-12-19, 3534132)

The checks run on a settled state inside the page, read the DOM and computed styles
directly, and walk every open shadow tree. A failure message cites the rule ID with a link
to the rule's heading in these files, so a heading's text is part of the interface.

The name of an element has the form `path "text" #n`, and a part with nothing to show is
left out:

- The path is the element's selector, `tag#id.class`: its local name, its id unless the id
  is generated, and its first class that is not generated. An element inside a shadow tree
  is prefixed by the selectors of its shadow hosts, outermost first, joined with ` >> `, as
  in `app-sidebar >> button`.
- An id or class is generated when a framework or a styling library derives it from the tree
  or the styles, so it changes when the code around it changes. An app's checks use these
  defaults: an id is generated when it contains a digit, `:`, `«` or `»`, or starts with
  `_r_`, as the ids of React's `useId` do; a class is generated when it starts with `css-`,
  as Emotion's class names do.
- `"text"` quotes the element's own description: its `aria-label`, or else its rendered text
  (`innerText`, which follows CSS `text-transform` and leaves out hidden text), or else the
  text the element shows that its rendered text lacks. That last text is a text field's
  value, or its placeholder while the value is empty, the value of an `input` of type
  `submit`, `reset` or `button`, or the text at the top level of a host's own open shadow
  root. The quote strips the catalog's markers and collapses white space. Its length counts
  Unicode code points, so a character outside the Basic Multilingual Plane is never split:
  text over 40 code points keeps its first 39 and ends with `…`.
- A finding about text names the element that holds the text, by that element's own
  description, and each rule defines which element holds its text. The text nodes of one
  element therefore share one name and make one finding.
- `#n` is the ordinal of an element whose path and quote, its description, repeat within
  the state, such as `span.tag-label "Draft" #2`; the first keeps the bare description. The
  ordinal counts every element of that description in the state, in document order through
  open shadow trees, a host before its shadow content, whichever elements a check visits.
  An ordinal therefore stays put when another finding goes away, and it is the same under
  every rule and in a workbench note.
- A finding about a pair names both elements as `A and B`, in tree order.

Three findings depart from the rule, each as its rule defines:

- UX-3's finding on a short collection names the element that holds the items by its path
  alone, with the ordinal of that path among the state's elements, as in
  `ul.result-list #2`, because the holder's text is the items' data and changes from
  fixture to fixture.
- UX-5's finding on a control appends ` (non-text)` to the control's name.
- M3-3's finding on the document's own scroll bar names `html`.

UX-3's findings on repeated text and UX-4's findings name a text, a message or a count
rather than an element.

Findings are keyed by rule and name. Findings that share a key merge into one finding that
carries the largest measured value among them. The ordinal keeps names unique within a
state, so only the parts of one element merge, such as the lines of one text, the text
nodes of one element or the fragments of a link that wraps. A button that renders with the
same name in every row of a list, and overflows in each, yields one UX-1 finding per row,
the second named with `#2`. Two findings on different elements under one key are a fault
in the naming, and the check fails rather than merge them.

The known-findings file is a JSON object whose `findings` array holds the rows, and a row's
fields are `rule`, `state`, `formFactor`, `locale`, the optional `scheme`, `element`,
`value`, `designNote` and `approved`. A row matches a finding by rule, state, form factor,
locale and element. Before any test runs, the suite rejects a file that holds a row for a
rule no check enforces, for a state, a form factor, a locale or a scheme the state table
does not run, with a value that is not a whole number of zero or more, without an element or
a design note, or with an approval that is neither a date nor `pending`. It also rejects
two rows with one key whose schemes meet: the same scheme, or a row without a scheme beside
any other. The failure for a finding without a row prints the row a waiver would add.

The suite does not tell a rename-only row from a new one. After a rename the old row fails
because its finding no longer occurs, and the finding under its new name fails for lack of
a row. The owner's rule lets the change that renames an element write the replacement row
without a new approval.

## Form factors

A design holds at the five form factors of ADR 0046. Each form factor is one viewport, and
each falls in a Material 3
[window size class](https://developer.android.com/develop/ui/compose/layouts/adaptive/use-window-size-classes):

| Form factor | Viewport | Width class | Class range (dp) |
|---|---|---|---|
| phone | 412×915 | compact | below 600 |
| tablet | 820×1180 | medium | 600 to 839 |
| laptop | 1512×982 | large | 1200 to 1599 |
| desktop | 1920×1080 | extra-large | 1600 and wider |
| wide | 2560×1440 | extra-large | 1600 and wider |

The set has no viewport in the expanded class (840 to 1199 dp, a tablet in landscape), and
it puts two viewports in the extra-large class. A layout that changes at 840 dp is therefore
measured on one side of that breakpoint only; an app that supports the expanded class adds a
viewport there through its own ADR. A page's state table names the form factors the page
supports. A popup is a different surface: it has a fixed size, such as an extension popup's,
and the suite measures it at that size alone.

Every rule holds in every locale the app ships, and in a generated pseudo-locale that
lengthens every string by about 40%. The pseudo-locale shows each layout under longer
translations before any translation exists, so the designer reads its states first when
looking for text that no longer fits. UX-3 and UX-4 are the two exceptions: they count the
words and repetitions of the source text, so they hold in the source locale alone.

### Measurement (instaload, as of 2026-12-19, 3534132)

Each viewport is in CSS pixels at device scale factor 1. Window size classes are defined in
dp, and the suite treats one CSS pixel as one dp. A popup's fixed size carries a name of its
own, which fills the form factor field of its known-findings rows and of its golden paths.

Every check runs in every locale the state table names, the pseudo-locale included. The
pseudo-locale has no goldens. UX-3 and UX-4 run in the source locale, `en`, only. They run
at every form factor in one colour scheme, because a scheme changes no count, so a UX-3 or
UX-4 waiver row names the locale `en` and no scheme, and the suite rejects any other.

## Inventory budget

UX-4 holds each state to a budget of three counts: its interactive elements, its messages
and its words. The counts cover the whole state, scrolled out of view or not, with three
exceptions:

- Content that is hidden from every user does not count.
- A collection, such as a list or a grid, counts its first item only, so the number of rows
  a fixture supplies does not move the counts.
- While a modal dialog is open, the dialog is counted alone, together with any menu or
  other popover open over it, because the content behind its scrim is out of reach. A menu
  or popover open over the page counts together with the page.

A message is one entry of the message catalog, counted once however often it renders, and
its words are the words of its text with its arguments filled in. Server-supplied copy,
which UX-3 defines, counts like a catalog message. User data, such as a file name, counts
as neither.

The budget depends on the surface and on the state kind, not on the form factor. A page is a
surface that fills the browser window, and its budget applies at every form factor the page
supports. A popup is a surface with a fixed size, such as an extension popup, and it takes
its own budget. A base state has no modal dialog open, and a dialog state does. The table
below is the budget, one row per surface and state kind; a program reads it by its header
row, and every maximum is inclusive:

| Surface | State | Interactive elements | Messages | Words |
|---|---|---|---|---|
| page | base | 24 | 40 | 150 |
| page | dialog | 8 | 12 | 60 |
| popup | base | 12 | 20 | 60 |
| popup | dialog | 6 | 8 | 40 |

These defaults were proposed on 2026-12-10 from the recorded defects, not from a
measurement, and they hold until the owner changes them here. A page with a navigation
component of up to seven destinations, a top app bar with two or three actions, a filter or
sort row and the controls of one collection item reaches about 20 interactive elements; 24
leaves room for one more region and flags a page that has absorbed features from elsewhere.
Because the counts cover the whole state rather than the visible part, a narrower viewport
changes them little, and laptop is the reference size when a design note argues a count.
Most catalog messages label controls, so the message budget is the interactive budget plus
about one heading or status line per region. At two words per label, 40 messages account
for about 80 words, and the remaining 70 permit two or three helper lines under UX-9 but no
block of prose. A browser caps an extension popup at 800×600 CSS pixels, and a popup shows
the state of one context with a primary action, a few secondary actions and a way to the
full page. That job fits in 12 interactive elements and leaves 60 words for labels and one
helper line. The dialog rows allow a short form with a title, a two-sentence body and its
actions.

Each screenshot suite commits one inventory file beside its state table. For each state at
each form factor, the file records the budget row the state takes, `base` or `dialog`, and
its three counts. A test fails while its entry differs from what it counts, so the file
never goes stale, and a change that adds controls or copy shows in the PR's diff. Before a
mock exists, the designer estimates the three counts in the design note and argues any count
near its maximum.

### Measurement (instaload, as of 2026-12-19, 3534132)

Instaload names the inventory file `inventory.json`. The suite fails on an entry for a
state or a form factor it does not run, and the suite's update target rewrites the file.

The suite takes the counts from an inventory run, which renders each state once more at
each form factor, in `en` and in the state table's first colour scheme, with an instrumented
catalog provider, and captures no screenshot. The provider marks from the first render. A
message that the state formats into its own state before it settles, such as a stored
error, therefore carries its markers too, and nothing re-renders after the state settles.
Marking that starts only once the state has settled leaves such stored copy unmarked, and a
provider that changes identity re-runs the effects keyed to it in the middle of the count.
The state's settle and act steps read the page with the markers ignored, so a step written
against the plain text works unchanged; a pattern a step passes itself, such as a regular
expression, is matched as given. The provider wraps every string it formats in two
invisible markers, so the check can locate each message in the DOM, in text or in an
attribute:

- The start marker is U+E0001 LANGUAGE TAG, then the message ID spelled in the tag
  characters U+E0020 to U+E007E, one per ASCII character, then U+E007F CANCEL TAG.
- The end marker is a lone U+E007F CANCEL TAG.

These code points are default-ignorable, so the browser draws nothing for them, and the scheme
requires message IDs in printable ASCII. A rich-text message that the renderer splits across
several text nodes keeps its start marker in the first node and its end marker in the last.
The check reads the state's text in the order of the flattened tree, with shadow roots and
slots resolved, and pairs each end marker with the nearest open start marker, so a split or
nested message resolves to its own ID. A message in an attribute carries both markers in one
value. UX-3, UX-4 and every other comparison of text strip the markers before reading the
text. The counts are defined as follows:

- Interactive elements: nodes of the accessibility tree, read through the Chrome DevTools
  Protocol's `Accessibility.getFullAXTree`, whose role is interactive, such as `button`,
  `link`, `checkbox`, `switch`, `tab`, `menuitem`, `textbox`, `combobox` or `slider`. Chrome
  names three interactive roles of its own, which count as well: `ToggleButton`,
  `PopUpButton` for a native `select` and `DisclosureTriangle` for a `summary`. A control
  drawn in shadow DOM appears once in that tree, so it counts once.
- Messages: distinct message IDs whose markers the check finds in the counted DOM, after the
  exclusions below, and each distinct string of server-supplied copy (UX-3) that a stretch
  of counted text outside every message equals.
- Words: word segments of each counted message's text, with its arguments filled in, taken
  from its first occurrence and counted with `Intl.Segmenter` at word granularity in `en`,
  keeping the segments whose `isWordLike` is true. The text of a message nested in another
  counts toward the nested message alone. A string of server-supplied copy counts its words
  the same way.

Three exclusions apply to every count. First, a subtree hidden by `display: none`, the
`hidden` attribute, `inert` or `aria-hidden="true"` does not count, and the messages and
words leave out what `visibility: hidden` hides, as the accessibility tree does. Second, the
component layer marks the root of each item in a collection, such as a list row, a grid cell
or a table row, with `data-collection-item` set to the item's zero-based index. Of the items
under one parent, the check counts only the one with the lowest index, the first item the
collection draws, so a virtual list scrolled past its first rows counts the first row it
draws. An item's parent is its parent in the flattened tree, with one exception: an item
slotted into a component belongs to the component's host, whose child it is in the page's
own tree, rather than to the slot that draws it. Among a host's children, only those a slot
draws are compared, so a child no slot takes never counts as an earlier item. A virtual
collection, which draws only some of its items, may also declare on that parent the number
of items its data holds with `data-collection-size`, which UX-3 reads. Third, while a modal
dialog is open, the dialog is counted alone, together with any popover open over it,
because the content behind its scrim is inert. A modal dialog is a `<dialog>` opened
modally, or an element whose role is `dialog` or `alertdialog` with `aria-modal="true"`;
where several are open, the last in drawing order counts. It counts wherever it sits, inside
a later collection item too, and its own attributes, such as its label, count with it. The
counts cover everything else the state renders, scrolled out of view or not. For the
interactive count, the check makes each later collection item, and everything beside an open
modal dialog, inert for the length of the accessibility read, so the tree leaves them out as
it leaves out every hidden subtree. The read leaves the focus and every attribute as it
found them.

A popover that is not a dialog takes one more rule. A menu, a select's listbox or another
popover can hide the rest of the page from assistive technology by setting `aria-hidden` on
the body's other children, as MUI's modal manager does, while the state still shows the
page. The check treats a child of the body as such a popover when it holds no modal dialog
and has the role `menu`, `listbox` or `presentation`, or holds an element with the role
`menu` or `listbox`. While one is open, the counts ignore the `aria-hidden` on the body's
other children. The page and the popover then count together against the `base` row, and a
menu open over a modal dialog, a popover among the body's children after the dialog's own,
counts with that dialog against the `dialog` row. The check lifts that `aria-hidden` for the
accessibility read only, and puts it back afterwards.

The surface's kind is `popup` for a state table with a fixed size and `page` otherwise.

## Rules

The thirteen generic rules follow in ID order.

### UX-1: No text is clipped or overflows its box, in any locale including the pseudo-locale

Enforced by: check `overflow`.

Every text element shows its whole content inside its own box at every form factor and in
every locale. Text that runs past its box collides with its neighbours or leaves its
container, and text that a container cuts off withholds part of the message. Both defects
appear first under longer translations, which is why the rule names the pseudo-locale.

In review, the designer reads each state at each form factor, the pseudo-locale states
first, for three things: a line that runs past the edge of its button, chip or cell, a line
whose top or bottom a container slices, and a label that ends where its box ends rather
than where its sentence ends. The rule measures text only, so a picture or a badge that
passes its box is no UX-1 finding. Truncation is a design decision: the design note lists
each element that truncates, and the whole text stays available through the element's
label or tooltip.

A reviewer leaves these near misses alone:

- A truncation the component declares, when the whole text appears in the `aria-label` or
  `title` of the element or an ancestor. An ellipsis (`text-overflow: ellipsis`) exempts the
  inline axis only, and a line clamp (`-webkit-line-clamp`) the block axis only, so clamped
  text that also runs past its box on the other axis still fails. The design note lists each
  truncating element.
- Text inside a scroll container, or past its own box on an axis the box scrolls, which
  exceeds the container and stays reachable by scrolling; M3-3 governs that container.
- An image, a positioned badge or another non-text child that passes the box, which UX-1
  does not measure.
- Text hidden on purpose, such as a visually hidden label for a screen reader.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check measures text only. It reads the text nodes in the order of the flattened tree and
assigns each to its box, the nearest ancestor whose `display` is neither `inline` nor
`contents`, so the text of inline runs counts against the box that holds them. An image, a
positioned badge or a child with a negative margin that passes the box adds nothing. The
check tests each axis on its own terms, with a tolerance of 1 CSS pixel for subpixel
rounding:

- Inline axis: a rectangle from `Range.getClientRects()` over the text passes the inline
  start or end of the box's content box.
- Block axis: the line box of such a rectangle passes the top or bottom of the content box.
  A line box is the computed `line-height` of the text's parent in the flattened tree,
  centred on the rectangle; a slotted text's parent is its slot. Under `line-height: normal`
  the line box is the rectangle itself. The block axis does not compare the rectangles,
  because they measure the glyphs' content area, which exceeds the line box under a tight
  line height, such as CJK text in the title-large type role.

On either axis, text also fails when clipping cuts part of a line box away, though the line
fits its own box. The walk for clipping starts at the text's parent, whose own `overflow`
cuts first, and climbs the chain of containing blocks:

- Content in flow is cut by every ancestor. An absolutely positioned element is cut only by
  its containing block, the nearest ancestor that is positioned or holds fixed descendants,
  and by that block's own chain. A fixed element is cut only by an ancestor that holds fixed
  descendants and by that ancestor's chain; without one, the viewport holds it. An ancestor
  holds fixed descendants when it has a transform, an individual `scale`, `rotate` or
  `translate`, a filter, a backdrop filter, a perspective, paint or layout containment,
  `content-visibility: auto` (which contains its layout), `transform-style: preserve-3d`, or
  a `will-change` that names one of these. A container query container and an `offset-path`
  hold none in Chromium, so the walk passes over them.
- An ancestor with `display: contents` draws no box, so the walk passes over it. The
  `overflow` of an inline element does not apply, and the root and the body pass theirs to
  the viewport, at which the check does not cut.
- An element whose `overflow` on an axis is other than `visible` cuts at its padding box on
  that axis. An axis of an element scrolls when its `overflow` is `auto` or `scroll`,
  whether or not its content overflows. The padding box is the border box less its borders
  and less the gutter of each scroll bar: at the inline end when the vertical axis scrolls,
  which is the left in a right-to-left horizontal layout, where Chromium draws the vertical
  bar, and the right otherwise; and at the bottom when the horizontal axis scrolls. An axis
  that does not scroll takes no gutter.
- An axis whose `overflow` is `auto` or `scroll` cuts nothing for UX-1, and the check skips
  that axis of the text's own box, because text there stays reachable by scrolling.

Borders, padding, gutters and line heights scale with a transform, `scale` or `rotate` on
the element or an ancestor, as a floating label shrinks. Where none applies the scale is
exactly 1, so whole-pixel rounding of a laid-out size invents no excess. The implementation
supports horizontal writing modes only and takes the inline axis as the horizontal one; an
app with vertical text extends it.

The check skips text hidden on purpose. Such text has an invisible parent, has zero opacity
on its parent or an ancestor, or sits inside a box of at most 1 CSS pixel on each axis that
clips its content, the visually hidden pattern for screen-reader text. A box clips when its
horizontal `overflow` is not `visible` or it carries a `clip` or a `clip-path`. The check
also skips text in SVG, which belongs to its drawing.

A declared truncation exempts an axis as the first near miss states: the check reads
`text-overflow: ellipsis` and `-webkit-line-clamp` from the box, and looks for the whole
text in the `aria-label` or `title` of the element or an ancestor.

Each finding names the text's box, in the form
[Rule IDs and enforcement](#rule-ids-and-enforcement) defines, and cites UX-1. On each axis,
the excess is how far a line passes the content box or how much clipping cuts from it,
whichever is larger; the finding reports the axis as clipped when the cut exceeds the
tolerance and as overflowing otherwise. Its measured value is the largest excess on an axis
that exceeds the tolerance, rounded up to whole CSS pixels. A UX-1 waiver row names the
element, and its waived value is an excess in CSS pixels. Most findings come from the
pseudo-locale run, because English copy written for its box rarely fails.

### UX-2: No two text or interactive elements overlap

Enforced by: check `overlap`.

No text is drawn over other text, and no text or control is drawn over a control. Text
under text cannot be read, and a control under another element loses part of the area that
takes the pointer, or hands its clicks to the element above. A badge drawn across the switch
beside it is the defect that produced this rule.

In review, the designer looks where independent elements meet: a badge or a chip beside a
control, the trailing control of a list row, a label beside its neighbour at the narrowest
form factor, and each of these again in the pseudo-locale. Three kinds of overlap are
intended and pass: a floating surface over the content beneath it, a label over the field
it labels, and a decoration on the element it is anchored to. An element that sits inside
another's box without being part of it still fails, as a badge placed inside a switch's box
does.

A reviewer leaves these near misses alone:

- A floating surface over the content beneath it, such as a menu, a dialog, a snackbar or a
  tooltip, when the surface sits in the top layer, carries `aria-modal` or is portalled to
  the `body` as an overlay.
- A floating label over the field it labels through `for`, a wrapping `label` or
  `aria-labelledby`.
- A badge anchored to its icon through `data-anchor`, as Material 3 places a badge on a
  navigation icon. A badge placed over any other element still fails.
- An element with zero size, `visibility: hidden` or zero opacity, other than the
  transparent native control the measurement describes.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check collects the boxes of every visible text run and every interactive element in a
state:

- A text run is one line of a text node. Its box takes its inline extent from
  `Range.getClientRects()` and its block extent from the line box UX-1 defines, for the
  reason UX-1 gives. A text run belongs to the element that holds its text node, or to the
  host for text at the top level of a shadow root.
- An interactive element takes one box per fragment, so a link that wraps onto a second
  line takes one rectangle per line rather than the box around both.

An interactive element is one whose role takes input. For an element with an explicit
`role` attribute, the attribute's first token is the role, and the element counts when that
token is `button`, `checkbox`, `combobox`, `link`, `menuitem`, `menuitemcheckbox`,
`menuitemradio`, `option`, `radio`, `searchbox`, `slider`, `spinbutton`, `switch`, `tab`,
`textbox` or `treeitem`. An element
without an explicit role counts by its tag: an `a` or `area` with an `href`, a `button`,
`select`, `summary` or `textarea`, an `input` whose type is not `hidden`, or an element
that `contenteditable` makes editable. The set contains every interactive role the
inventory of UX-4 names, but the two read different sources. The inventory reads the roles
the browser computes in the accessibility tree, while UX-2 reads the DOM, so an explicit
role outside the set makes an element non-interactive for UX-2 even when its tag is a
control.

Every box is cut by the clipping along its chain of containing blocks, as UX-1 defines the
walk, padding box and scaling. A text run's walk starts at the text's parent, whose own
`overflow` cuts first; an element's own `overflow` does not cut its own box. Unlike UX-1,
UX-2 lets a scroll container cut, so only the part the container shows takes part. A box
with nothing left takes no part. The check intersects each pair and reports a pair whose
intersection exceeds the tolerance of 1 CSS pixel on both axes, so edges that touch after
subpixel rounding do not count.

The check does not compare these pairs:

- Two items of one element, such as a button and the text it holds directly.
- One element and its ancestor, in the DOM across shadow roots to their hosts, or in the
  flattened tree through slot assignment, such as a button and its label, or a label slotted
  into a component and the shadow control that draws it.
- A control and an element that is, or sits inside, one of the control's labels: a `label`
  that names it through `for` or wraps it, which the control's `labels` lists, or an element
  its `aria-labelledby` names. A floating label sits over its own field this way.
- A decoration and its anchored element, through `data-anchor`, as described below.
- Two elements in different layers, as described below.

Geometric containment earns no exemption, so a badge drawn inside the box of a switch it is
not part of still fails.

Each finding cites UX-2 and names both elements, each in the form
[Rule IDs and enforcement](#rule-ids-and-enforcement) defines. Its measured value is the
overlap area, rounded up to whole square CSS pixels. A UX-2 waiver row names the pair, and
its waived value is an area in square CSS pixels.

An element that is not drawn, because it has zero size or `visibility: hidden`, or because it
or an ancestor has zero opacity, takes no part in the comparison, and neither does an element
hidden on purpose in the visually hidden pattern UX-1 describes. Undrawn elements have one
exception. A native `input`, `select` or `textarea` that is itself fully transparent, takes
pointer events and has no undrawn ancestor counts, with its box cut by the ancestors that
clip it. Control libraries such as MUI draw a switch from non-interactive elements and lay a
transparent native input on top to take the pointer, so the input's box is where the switch
takes input. Without the exception, a badge drawn over such a switch overlaps no interactive
element and goes unreported. The exception also makes a list row whose button runs under the
row's own trailing control, such as a switch, a UX-2 finding. That finding stands, because
the row lays one interactive element over another.

The check reads two kinds of declared marker:

- Layers: an element in the browser's top layer, such as a modal `<dialog>` or a popover,
  an element marked `aria-modal="true"` and a portalled overlay each form a layer above the
  page. A portalled overlay is a child of the `body` in the DOM that carries the role
  `menu`, `listbox`, `tooltip`, `dialog`, `alert` or `status`, or that is positioned
  `fixed` or `absolute` with a computed `z-index` above 0; libraries such as MUI portal
  menus, popovers and tooltips this way without entering the top layer. An element belongs
  to the nearest layer among itself and its ancestors in the flattened tree, or to the page
  when it has none. The check compares pairs within one layer only, so it skips a pair that
  spans a layer and the page beneath it, or two layers.
- Anchoring: the component layer marks a decoration that sits on another element, such as a
  badge on an icon, with `data-anchor` set to the ID of the element it decorates. The check
  skips every pair of the decoration or one of its descendants with the anchored element or
  one of its descendants, so a badge anchored to a switch is not reported against the
  switch's transparent input.

### UX-3: The same sentence-length static text appears at most twice in a state

Enforced by: check `repetition`.

A sentence repeated down a screen adds reading time without adding information. The sentence
belongs once, at the level of the region it describes. The rule counts static text: the
copy the product's authors write, in the message catalog or on a server. It does not count
user data, such as a file name or a caption, which repeats freely. A text is
sentence-length from six words of its own, and the words an argument fills in are data, so
"Uploaded by {name}" holds two words however long the names are.

Server-supplied copy is text that a server writes for the product and the screen renders as
data, unformatted and without markers, such as a job's description or a status line the
server writes. The product's authors
write it, as they write the catalog, so it is counted copy. A surface's state table declares
it as a list of the strings the server writes, as the table's fixtures supply them. The
copy scan reads the catalog only, so it never reaches this copy. The server's owner applies
the copy rules to it, as [copy.md](copy.md) requires for a server-written reason.

A state that shows a collection supplies at least three items in its fixture, so a sentence
repeated per item shows up in the count. The recorded case is a six-word helper sentence
printed under every running job: it belongs once, beside the heading of the job list, or
nowhere (UX-9). The sentence is server-supplied copy, so it counts once the state table
declares it.

In review, the designer reads down each collection and each group of like panels for a line
that every item repeats, whether the line is identical or differs only in a name or a
number. The designer moves such a line to the heading of the region, or cuts it. The
designer also confirms that each collection's fixture holds three items or more, and that
the state table declares every string a server writes.

A reviewer leaves these near misses alone:

- Short repeated labels, such as a Delete button on each row, which fall under the six-word
  threshold.
- User data that repeats, such as two files with the same name; data does not resolve from
  the catalog.
- A message whose own words fall under six, such as "Uploaded by {name}", however long its
  arguments make the rendered text; the arguments are data.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check runs in `en` on the inventory run of UX-4, reads the text the state draws, and
applies these definitions:

- A run of static text is the text between one pair of markers, with the message's
  arguments filled in and the markers stripped, or a stretch of server-supplied copy,
  defined below. A message in an attribute forms no run, and neither does a message none of
  whose text nodes is drawn.
- A run is sentence-length when its message's own words number six or more. The own words
  are the `en` source template with every argument removed, rich-text tags dropped but their
  content kept, and only the `other` branch of a plural or select kept, counted as
  `Intl.Segmenter` word segments whose `isWordLike` is true. Server-supplied copy has no
  arguments, so all its words are its own.
- Two runs are the same text when they are equal after trimming, collapsing each run of
  whitespace to one space and folding case. Punctuation and digits stay, so "Keeps the newest
  version of each draft." and "Keeps the newest version of each draft" differ.

Instaload's state tables name the list of server-supplied copy `serverCopy`. A stretch of
drawn text outside every message, within one text node, that equals a declared string under
the comparison above is a run. UX-4 counts the declared strings as messages.

The check reports three kinds of finding, each citing UX-3:

- The same sentence-length run appears three or more times in one state. The finding names
  the text as `text "<text>"`, quoted as element names quote text, and its value is the
  number of times the text shows. Two such texts whose quotes match, because both pass 40
  code points with the same start, take ordinals as element names do, the second named
  with `#2`.
- One sentence-length message ID renders three or more times in one state, even when its
  arguments differ per item, so a per-item argument does not hide the repetition. The
  finding names the message as `message <id>`, and its value is the number of renders. The
  check skips this finding when every render is one text that the first kind already
  reports.
- A collection supplies fewer than three items. The component layer marks the items with
  `data-collection-item`, and the drawn items under one parent form one collection; the
  parent is the one the [Inventory budget](#inventory-budget) measurement defines, so items
  slotted into a component belong to the component's host. The collection supplies the
  number its parent declares in `data-collection-size`, when that attribute holds a whole
  number, or the number of items it draws, whichever is larger, so a virtual collection that
  draws two rows of a long list passes. The finding names the parent by its path and the
  ordinal of that path in the state, as
  [Rule IDs and enforcement](#rule-ids-and-enforcement) describes, and its value is the
  number of items the collection lacks.

The check fails outright when the state shows a message that the surface's catalog lacks. A
UX-3 waiver row names the text, the message or the collection's parent as the finding names
it, in the locale `en` and without a scheme.

### UX-4: A state stays within the inventory budget of interactive elements, messages and words

Enforced by: check `inventory`.

A state's three counts stay at or under the maximums in
[Inventory budget](#inventory-budget) for its surface and state kind. A screen that gains
one feature at a time passes every other rule while it fills with controls and copy, and
the budget is the point at which the designer stops adding and restructures. The counts are
committed per state and form factor, so a change that adds controls or copy shows in the
PR's diff. Server-supplied copy, which UX-3 defines, counts toward the messages and the
words like a catalog message.

A state over budget fails until the design note proposes a restructure or the owner waives
the excess with a known-findings row in the form
[Rule IDs and enforcement](#rule-ids-and-enforcement) defines. A waiver sets a new maximum
for one count of one state, so a state over budget on two counts takes two rows.

In review, the designer reads the inventory file's diff before the screens. A count that
rose is a question about placement under UX-10, and a count near its maximum is a reason to
propose a split or a sequence of steps before the next feature arrives. In design mode the
designer estimates the counts in the design note before any mock exists.

A reviewer leaves these near misses alone:

- Items of a collection after the first it draws, which the counts skip, so a long fixture
  list does not fail.
- A count that rises and stays within budget. The diff is a prompt for the reviewer to
  confirm the addition belongs on this screen (UX-10), not a failure.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check runs in `en` on the inventory run and takes the three counts as the
[Inventory budget](#inventory-budget) measurement defines them. It reports a state over
budget, citing UX-4 with the state, the form factor, the count and the maximum; the
finding's measured value is the count. A UX-4 row names the count it waives in place of an
element, as `interactive elements`, `messages` or `words`, and its waived value is that
count's new maximum. The row names the locale `en` and no scheme.

### UX-5: Text and controls meet WCAG AA contrast in both colour schemes

Enforced by: check `contrast`.

Every text and every control meets WCAG 2.2 level AA contrast in the light and the dark
colour scheme, so a user with low vision, or any user in bright light, can read the text
and find the control. The rule has two parts:

- Text needs 4.5:1 against its background, and large text needs 3:1; large means at least
  24 CSS pixels, or at least 18.66 CSS pixels in bold. The text a field shows, its value or
  its placeholder, takes the same thresholds.
- Success criterion 1.4.11 requires 3:1 against the adjacent colour for the visual
  information needed to identify a control or its state. A control whose label identifies
  it, such as a text button, needs no boundary contrast, because its label is text and takes
  the text thresholds. A control that a visual identifies needs 3:1 for that visual: the
  outline of a field, the track of a switch, the box of a checkbox, the glyph of an icon
  button.

In review, the designer reads each state in both schemes and looks first where a scheme
changes more than a colour's lightness: text on a tonal or tinted container, a placeholder,
an outlined field on a surface of nearly its own colour, an icon button on a toolbar, and
text over a picture. Text or a control over a picture or a gradient has no single
background colour, so its contrast is undefined and the designer judges it, at the
picture's lightest and darkest parts. The design note records the judgment.

A reviewer leaves these near misses alone:

- A disabled control and its label, which WCAG exempts and the check skips.
- A logo or a brand mark, which WCAG exempts. One drawn as text, or as SVG inside a
  control, still yields a finding, which a waiver row records with the exemption.
- A decorative graphic that carries no information. The check measures graphics only as a
  control's identifying visuals, so a graphic outside every control yields no finding.
- A control that a picture identifies, such as a thumbnail button, which the check does not
  measure.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The check measures the scheme a state renders in, and the suite runs every state in both.
It measures two kinds of foreground:

- Text: every drawn text node, and the text a field shows, which is a text field's value, or
  its placeholder while the value is empty, or the value of an `input` of type `submit`,
  `reset` or `button`. A text field is a `textarea` or an `input` of type `email`, `number`,
  `password`, `search`, `tel`, `text` or `url`, the type read as the browser reads it, so a
  missing or unknown type is a text field. Large means a computed font size of at least 24
  CSS pixels, or at least 18.66 CSS pixels at a weight of 700 or more. The text's colour is
  its `-webkit-text-fill-color` where one is set, and its `color` otherwise. A placeholder
  takes the colour of its `::placeholder` pseudo-element, with the colour's alpha multiplied
  by the pseudo-element's opacity, as a control library fades a placeholder or hides it
  under a floating label. Text whose colour is fully transparent draws nothing and is not
  measured.
- Controls: every interactive element, as UX-2 defines the set, that its label does not
  identify: a control whose role is `checkbox`, `combobox`, `radio`, `searchbox`, `slider`,
  `spinbutton`, `switch` or `textbox`, explicit or native; and any other control that shows
  no text of its own, such as an icon button. Text counts as shown when it is drawn and not
  visually hidden, so an icon button whose only text is a visually hidden label is measured
  as a control.

The check resolves each colour as the browser paints the pixel: from the canvas up through
the backgrounds of the element's drawn ancestors and its own, with each ancestor's opacity
applied to the group it draws, so an ancestor's opacity fades its background, its
descendants and every layer painted inside it alike. The canvas is Chromium's dark canvas,
`#121212`, where the root's `color-scheme` includes `dark` and either leaves `light` out or
the page prefers dark, and white otherwise. A colour in any notation is read as sRGB. A
background image whose every layer is a gradient of one colour, such as a dark-scheme
elevation overlay, counts as those colours, top layer over the layers beneath. Any other
background image, a true gradient or a gradient with a stop the check cannot read has no
single colour, and it
marks the pixel as a picture until an opaque background covers it.

A text run's backdrop is more than its ancestors' backgrounds where a control library draws
a container beside the text rather than around it. The check therefore adds the layers
under the run's centre, the centre of the text node's first rectangle or of a field's box:

- A hit test at that point lists the elements there, topmost first, through open shadow
  trees, a host's shadow content above the host. While the text is measured, one stylesheet
  adopted by the document and by every open shadow root sets `pointer-events` to `auto` on
  every element and host, so the hit test also meets an element that takes no pointer, as a
  container laid beneath a label does. The stylesheet is removed when the measurement ends.
- The check finds the topmost listed element that holds the run, the holder itself or one of
  its ancestors, and reads that element and everything listed beneath it. Elements listed
  above it are drawn over the text and are no backdrop.
- A listed element that is none of the run's ancestors is a layer when it is a picture
  element, when it paints a background, a colour with alpha or an image at an opacity above
  zero, or when it has a covering pseudo-element, defined below. Its covering
  pseudo-elements paint over its background, and the whole is a group at the element's own
  opacity.
- A listed ancestor contributes each covering `::before` and `::after` that paints beneath
  the run. A pseudo-element covers its element when it is drawn, as defined for controls
  below, paints a background, and has a resolved width and height of at least the element's
  box inside its borders, less 1 CSS pixel. A smaller one, such as a dot before a label, is
  left out, and so is one whose size the browser does not resolve.
- A covering pseudo-element paints beneath the run by CSS's painting order. One that is not
  positioned, or has a negative `z-index`, paints beneath. A positioned one paints beneath
  only where the outermost positioned element between its element and the run, the holder
  included, paints above it: at a higher `z-index`, with `auto` read as 0, or at the same
  one when the pseudo-element is the `::before`. A flex or grid item with a `z-index` counts
  as positioned here.
- Each layer paints over the background of one of the run's ancestors, inside that
  ancestor's opacity group: the deeper of the ancestor the hit test lists just beneath the
  layer and the layer's own nearest ancestor among the run's. A layer therefore never
  paints above the ancestor that holds it, and the ancestors' opacities fade the layers and
  the text alike.

The layers are unknown in three cases, and the outcome depends on whether a control library
draws the run, which holds when the holder or one of its drawn ancestors is an `md-*`
element:

- The run's centre lies outside the viewport.
- The hit test at the centre meets neither the holder nor one of its ancestors.
- A covering pseudo-element of an ancestor paints over the run rather than beneath it.

In each case a run that a control library draws is unmeasured, because its container may be
such a layer. Any other run is painted through its ancestors alone in the first two cases,
and in the third the pseudo-element is left out and the other layers stay.

Text over a picture drawn beside it has no single colour either. A picture is an `img`, a
`video`, a `canvas`, an `iframe`, an `embed`, an `object`, an SVG `image`, or an element
whose background is an image or a true gradient. Text is over one when the picture is none
of the text's ancestors and its box meets one of the text's rectangles by more than 1 CSS
pixel on each axis, unless the text's own element, or an element between it and the nearest
ancestor the two share, paints an opaque background at full opacity. The check reports such
text, and such a control, as unmeasured, and the designer judges it.

A control's identifying visuals are the borders and backgrounds of the HTML elements, and
the fills and strokes of the SVG shapes, drawn in its scope, together with the background
and borders of each `::before` and `::after` box that is drawn:

- The scope is the control and each drawn ancestor below the body that holds nothing else,
  no other control and no shown text, with everything those elements draw through shadow
  trees and slots.
- For a control inside a shadow tree, the scope also takes the host and everything the host
  draws, where the host holds no other drawn control. A control library draws the visual
  that identifies a control beside it in the host's tree, as a field's outline runs around
  its label and its input, so a switch's track, a slider's handle and a field's outline
  count.
- A visual counts only within the control's box grown by 24 CSS pixels on each side, half
  the target of M3-2, so the outline a library draws beside its native input counts and the
  border of a card that holds the control alone does not.
- An element contributes its background where the colour has alpha, and each border side
  with a width, a line style other than `none` or `hidden`, and a colour with alpha. An SVG
  `circle`, `ellipse`, `line`, `path`, `polygon`, `polyline`, `rect`, `text` or `use`
  contributes its fill and its stroke, each with its own opacity, unless the paint is `none`
  or a `url()` reference.
- A `::before` or `::after` box is not drawn when it has no content, is not displayed, is
  not visible, has zero opacity, or has a transform or `scale` that takes an axis to zero,
  as a focus underline waits at `scaleX(0)`. A drawn one contributes its background and
  borders, faded by its opacity.

Each visual's colour is composited as above against what lies behind it, and the best of
them needs 3:1. A control with no visual the check can measure, or with visuals only over a
picture, is unmeasured. A control that a picture identifies, such as a thumbnail button, has
nothing the check measures and takes no finding: the picture is one of the visuals and lies
inside the control or within its box. A transparent native input over the control a library
draws, as UX-2 describes, is measured as that control. A native control hidden in the
visually hidden pattern UX-1 describes, as a slider hides its range input inside its thumb,
is measured through its nearest drawn ancestor, the element that takes its pointer, and
skipped where that ancestor is a control measured in its own right.

The check skips text and controls that no user can see or reach as the state stands:

- text in SVG, text that is not drawn, and text hidden in the visually hidden pattern
- a disabled control and its label, which WCAG exempts: an element with `disabled` or
  `aria-disabled="true"`, on itself or an ancestor, the content of a disabled fieldset
  outside its first legend, and a label whose control is disabled
- a disabled custom element and what it draws. A custom element's host counts as disabled
  when it carries the `disabled` attribute or its `disabled` property is true, though the
  `:disabled` selector matches form controls only. The host disables itself, everything in
  its own shadow tree, and the content slotted into it that is no control of its own, such
  as its label. A control slotted into a disabled host keeps its own state, with all inside
  it.
- whatever an open modal covers. The open modals are the drawn elements in the browser's
  top layer as a modal and those marked `aria-modal="true"`. Only the topmost, the last in
  tree order, covers: an element inside it, or in an overlay portalled to the body after
  it, such as a menu the dialog opens, is measured, and the content of a lower modal is
  covered.

Each finding cites UX-5 and names the element that holds the text, or the field, in the
form [Rule IDs and enforcement](#rule-ids-and-enforcement) defines. A finding on a control
ends its name with ` (non-text)`, after success criterion 1.4.11, Non-text Contrast, so it
stays apart from a finding on the text the same element shows, as in
`button.zoom-in "Zoom in" (non-text)`. The finding states both colours, the ratio and the
threshold. Its measured value is the ratio's shortfall below its threshold in hundredths,
rounded up, so a ratio of 4.12:1 against 4.5:1 gives 38; an unmeasured finding has the
value 0, and its waiver row records the designer's judgment. A UX-5 waiver row names the
element, and a scheme when the finding shows in one scheme only.

### UX-6: Layout uses logical properties, never left and right

Enforced by: lint `logical-properties`.

Layout names the inline start and end, so a right-to-left locale mirrors the layout without
a second stylesheet. A margin, an inset, a border, a corner, an alignment or a float that
names left or right stays on its side when the reading direction turns, and the screen then
reads against its own layout.

In review, the designer asks of each horizontal offset which edge it belongs to, the start
or the end of the line, and names it that way. Whether an icon that shows a direction, such
as a back arrow, mirrors in a right-to-left locale is a review item that no lint reads.

The rule rejects the physical horizontal forms in this table, each in favour of its logical
replacement:

| Rejected | Logical replacement |
|---|---|
| `margin-left`, `margin-right`, `padding-left`, `padding-right` | `margin-inline-start`, `margin-inline-end`, `padding-inline-start`, `padding-inline-end` |
| `left`, `right` | `inset-inline-start`, `inset-inline-end` |
| `border-left`, `border-right` and their longhands | `border-inline-start`, `border-inline-end` |
| `border-top-left-radius` and the other physical corners | `border-start-start-radius` and the other logical corners |
| `text-align: left` and `right` | `text-align: start` and `end` |
| `float: left` and `right` | `float: inline-start` and `inline-end` |
| `clear: left` and `right` | `clear: inline-start` and `inline-end` |
| a four-value `margin`, `padding` or `inset` whose second and fourth values differ | `margin-block` with `margin-inline: <start> <end>`, and the same for `padding` and `inset` |
| Tailwind `ml-*`, `mr-*`, `pl-*`, `pr-*` | `ms-*`, `me-*`, `ps-*`, `pe-*` |
| Tailwind `left-*`, `right-*` | `start-*`, `end-*` |
| Tailwind `text-left`, `text-right`, `float-left`, `float-right` | `text-start`, `text-end`, `float-start`, `float-end` |
| Tailwind `rounded-l-*`, `rounded-r-*`, `rounded-tl-*` and the other physical corners, `border-l-*`, `border-r-*` | `rounded-s-*`, `rounded-e-*`, `rounded-ss-*` and the other logical corners, `border-s-*`, `border-e-*` |
| Tailwind `space-x-*` | `gap-x-*` on the flex or grid container |

A reviewer leaves these near misses alone:

- Block-axis properties such as `margin-top` and `bottom`; the rule names left and right
  only.
- Symmetric forms, such as two- and three-value `margin` and `padding` shorthands and
  Tailwind's `mx-*` and `px-*`, which have the same effect in either direction.
- Transforms, SVG coordinates and the direction of an icon. The lint does not read them, and
  whether an arrow mirrors in a right-to-left locale is a review item.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The lint reads style objects, CSS text in tagged templates and class names in UI source,
rejects the physical horizontal forms of the rule's table, and cites UX-6 with the logical
replacement for each. It reads no `.css` file. A Tailwind pattern matches Tailwind's own
scales only, so an app's class that merely starts with `left-` passes.

### UX-7: Presentational code is side-effect free

Enforced by: lint `pure-presentation`, Bazel visibility.

A presentational package receives every datum as a prop, including the clock and any
randomness, so a state renders the same pixels on every run and its golden stays stable. A
component that reads the time, the network, storage or a platform API on its own renders
differently from run to run, and its mock cannot stand for the shipped screen. The
workbench and the suite supply a fixed clock and seeded fixtures. Fixtures use synthetic
profiles, so no real account name enters a golden.

In review, the designer confirms that everything a state shows arrives through its
fixture: the date a row prints, the order of a shuffled set, the result of a request. A
value the fixture does not hold is a side effect to move out of the package.

A reviewer leaves these near misses alone:

- The `Date` type in a prop signature, and a method called on a `Date` received as a prop;
  the lint bans the ambient source, not the type.
- A callback prop such as `onSave`. Calling it is the parent's side effect, wired outside the
  package.
- Local interface state, such as whether a menu is open.

#### Measurement (instaload, as of 2026-12-19, 3534132)

Bazel visibility keeps a presentational target from depending on platform or service
packages, so the build fails before any lint runs. The lint rejects runtime use of `Date`
(the constructor and `Date.now`), `Math.random`, `fetch` and the browser extension API
(`chrome.*`) inside a presentational package, and each finding cites UX-7. Storage, other
network APIs and other sources of time or randomness break the rule in the same way, and an
app adds them to its lint when its code first uses them. One declaration names the
presentational packages and the files inside them that are not presentational, and every
design lint reads its scope from it.

### UX-8: Every user-visible string comes from the catalog

Enforced by: lint `catalog-only`.

Every string a user can see or hear is declared in the message catalog, and the extracted
catalog file is committed and tested against the sources. With every string in the catalog,
the copy scan (UX-13) reads all copy in one place, the copy session writes it in one place,
and a second locale arrives without a code change.

In review, the designer checks the strings a screen reader announces as well as the ones on
screen: the label of an icon button, the alternative text of a picture, a tooltip, a
placeholder. Each is a catalog message.

A reviewer leaves these near misses alone:

- Strings no user perceives: class names, test IDs, keys, icon names, URLs and CSS values.
- Whitespace, and a lone glyph without letters, such as a separator dot.
- Fixture data in a mock, which arrives as props and stands for user data.

#### Measurement (instaload, as of 2026-12-19, 3534132)

Messages are declared with react-intl's `defineMessages`. The lint rejects, in a
presentational package, a string literal that renders as user-visible text. That covers a
JSX text child and the value of an attribute a user perceives, such as `aria-label`,
`title`, `placeholder`, `alt` or a component's `label` prop. Each finding cites UX-8.

### UX-9: UI text appears only for a consequence or a surprise

Enforced by: judgment.

Labels, headings, status and data make up the interface. Every other line of UI text is
explanation, and explanation appears only for one of two reasons. The first is a
consequence the user should know before acting, such as a deletion that cannot be undone.
The second is a surprise: behaviour that departs from what the user has learned in other
interfaces. Everything else the user learns by using the interface, so a confirmation can be
a title and its buttons. Instaload's ADR 0040 records this principle for that app, together
with the dialog and snackbar policies built on it.

The designer applies the rule by reading each state's static text and naming, for every line
that is not a label, a heading or a status, the consequence or the surprise it addresses. A
line with neither is cut. A helper sentence that restates an item's name fails, and so does
a dialog body that describes what its buttons do.

A reviewer leaves these near misses alone:

- Status text that reports the state: an error with its reason, progress, a count, or an
  empty state that names what fills the region.
- The accessible name of an icon-only control, which a screen reader announces in place of a
  visible label.

### UX-10: A region sits inside the scope it depends on, as the screen map records

Enforced by: judgment.

Each app keeps a committed screen map: its navigation tree, each region, and the scope each
region depends on, such as one entity, a collection, the whole app or the machine. A region
belongs inside the narrowest scope whose data it reads. Placed inside a scope it does not
read, a region suggests to the user that the surrounding selection applies to it. The
recorded case is a pipeline tab beside a profile selector whose selection the tab never
reads.

The designer applies the rule in the structure pass. The requirements place every new
feature in the map before a mock exists. The designer then compares each region's scope with
the scope of the region that contains it, and moves the region when the two differ. The map
diff in the design PR makes each move visible to the reviewer.

The identity of the selected scope, such as the selected profile's name and avatar, appears
once, in the scope's own control, such as the profile selector. A region that restates it,
such as a panel header that repeats the selected profile above the panel's content, is a
UX-10 finding. The recorded case is a profile shown twice at the top of its panel.

A reviewer leaves these near misses alone:

- App-wide chrome, such as the navigation and the account menu, which the map records at the
  app scope and which appears on every screen.
- A view of a broader collection filtered by the surrounding selection. The filter means the
  region reads that scope, so it belongs where it is.
- An entity's name inside a list of entities of that scope, such as the selected profile's
  row in a list of all profiles; the row is data, not a restatement of the selection.

### UX-11: A structure pass precedes any mock and states what moves or goes

Enforced by: judgment.

Before the first mock, the design note records a structure pass over the screen map: for each
region the epic touches, whether it stays, moves or goes, and why. Features added one at a
time to the screen that already exists accumulate into a layout that nobody chose, and the
pass is where the designer proposes the restructure the owner would otherwise request after
implementation. A reviewer confirms that the design note opens with the pass, that the map
diff matches it, and that every mock implements its result.

A reviewer leaves these near misses alone:

- An epic that touches a single existing control, which skips the design pass entirely under
  ADR 0046.
- A pass that concludes nothing moves, when the note records that conclusion and its
  reason.

### UX-12: The name of an entity links to that entity

Enforced by: judgment.

Wherever the interface renders the name of an entity, the name links to the entity's view.
An entity with no view of its own links to the view of the entity that owns it, so a file
links to its item or its profile. The recorded case is a list of file names that carried no
link to the profile or the item each file belongs to. The designer applies the rule by
listing the entity names in each state and finding, in the screen map, the view each one
opens.

A reviewer leaves these near misses alone:

- The name in the header of the entity's own view.
- A name inside a larger control that already opens the entity, such as a list row that
  links as a whole. A second link inside it nests one interactive element in another, which
  HTML forbids.
- A name in an editable field, such as a rename field.

### UX-13: Copy passes the copy scan: banned phrases, length limits per component, punctuation

Enforced by: check `copy-scan`.

Every string in the catalog passes the copy scan before the catalog merges. The copy rules
live in [copy.md](copy.md): the banned phrases, the length limit per component and the
punctuation rules. A separate copy session (a Fable sub-session in ADR 0046) writes each
string from the requirements, the app's own guidelines and the copy rules, and the designer
writes placeholders only. The near misses for each copy rule are listed with it in copy.md.

In review, the designer reads the scan's findings by message and sends each back to the
copy session with the rule it broke. The designer does not rewrite the string, and an
exception enters the scan's allowlist with its reason.

A reviewer leaves these near misses alone:

- A message's description for translators, which no user reads; the scan reads message
  text only.
- A string outside the catalog, such as fixture data; UX-8 governs where strings live.

#### Measurement (instaload, as of 2026-12-19, 3534132)

The specification of the scan, its data file and its allowlist format live in
[copy.md](copy.md) and are not restated here. Instaload runs the scan over each committed
catalog as a test without a browser, from a vendored copy of the data file at one schema
version, and the scan rejects a file of another version. A failure prints one line per
finding, which cites UX-13 with the category of the copy rule, the message ID and the
detail. The scan also reports an allowlist entry that no longer excuses anything, so the
allowlist only shrinks.
