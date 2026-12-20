# UX-4 budget calibration from instaload's inventories

This note proposes, for the owner's decision, whether to keep or change each number of the
inventory budget in
[guidelines-generic.md](../references/guidelines-generic.md#inventory-budget). It is written
for the owner and for the maintainer of the guideline, and the reader needs the budget section's
definitions of a count, a surface and a state kind. The data are the `inventory.json` files
that instaload commits beside its state tables, read at 3534132 on 2026-12-19. The note
changes no number: the budget table stays as it is until the owner decides.

The verdict is to keep the two page rows and the popup dialog row, and to lower the popup
base row's interactive and message maxima, which no measured state comes near.

## Data

The three app surfaces hold 27 states: 8 of the companion page and 7 of the library page,
each at laptop, desktop and wide, and 12 of the popup at its one fixed size. Every state has
the same three counts at each of its form factors, so the tables below count states, and the
form factor does not enter. The gallery of the component layer, a fourth suite with 22
states, shows single components and no screen, so it is left out; its largest counts are 15
interactive elements, 11 messages and 22 words.

| Budget row | States | Count | Budget | Min | Median | 90th percentile | Max | States over |
|---|---|---|---|---|---|---|---|---|
| page, base | 14 | Interactive elements | 24 | 6 | 22 | 43 | 52 | 6 |
| page, base | 14 | Messages | 40 | 12 | 36 | 46 | 56 | 3 |
| page, base | 14 | Words | 150 | 20 | 82.5 | 144 | 227 | 1 |
| page, dialog | 1 | Interactive elements | 8 | 8 | 8 | 8 | 8 | 0 |
| page, dialog | 1 | Messages | 12 | 10 | 10 | 10 | 10 | 0 |
| page, dialog | 1 | Words | 60 | 30 | 30 | 30 | 30 | 0 |
| popup, base | 12 | Interactive elements | 12 | 1 | 3 | 4 | 4 | 0 |
| popup, base | 12 | Messages | 20 | 3 | 6 | 8 | 8 | 0 |
| popup, base | 12 | Words | 60 | 13 | 17 | 24 | 34 | 0 |
| popup, dialog | 0 | All three | 6, 8, 40 | | | | | |

The 90th percentile is the nearest-rank value. The page base row's values, in ascending
order, are these:

- Interactive elements: 6, 13, 14, 17, 19, 21, 22, 22, 31, 31, 33, 38, 43, 52.
- Messages: 12, 24, 24, 24, 32, 33, 34, 38, 38, 38, 40, 46, 46, 56.
- Words: 20, 56, 56, 64, 65, 74, 80, 85, 98, 108, 119, 124, 144, 227.

Nine states exceed a page base maximum, five of the companion page's eight and four of the
library page's seven. On the companion page, three states exceed the interactive maximum,
with 52, 43 and 38 elements, and three exceed the message maximum, with 56, 46 and 46
messages; one state exceeds both. On the library page, three states exceed the interactive
maximum, with 33, 31 and 31 elements, and one exceeds the word maximum, with 227 words. Each
of these ten pairs of a state and a count has a UX-4 row at every form factor in its
surface's known-findings file, 30 rows in all. This note names no state, because the state
names belong to the private repository; the inventory files hold them.

## Proposal

| Budget row | Interactive elements | Messages | Words | Proposal |
|---|---|---|---|---|
| page, base | 24 | 40 | 150 | Keep all three. |
| page, dialog | 8 | 12 | 60 | Keep all three; one state is too few to move a number. |
| popup, base | 12 to 8 | 20 to 12 | 60 | Lower the first two; keep the words. |
| popup, dialog | 6 | 8 | 40 | Keep all three; no state measures the row. |

The reasons follow the rows:

- Page base, interactive elements. The values split into two groups with nothing between
  22 and 31. Any maximum from 22 to 30 sorts the 14 states the same way, and 24 lies in
  that gap, so the data give no reason to move it.
- Page base, messages. Seven of the 14 states lie between 32 and 40, one of them at 40
  exactly, and the three states above the maximum start at 46. The maximum therefore
  sorts the states the same way at any value from 40 to 45. Keeping 40 means that a state
  near it needs a waiver for its next message; raising it to 44 would change no result
  as of 2026-12-19 and would leave that room. The proposal keeps 40, because a median of
  36 shows that the typical state already uses nine tenths of the maximum, which is the
  point where UX-4 is meant to prompt a restructure.
- Page base, words. One state exceeds 150, by 77 words, and the next highest sits at 144.
  The maximum separates one outlier from the rest and stays.
- Page dialog. The one dialog state reaches the interactive maximum exactly and half of
  the word maximum. A second and a third dialog state would show whether 8 is tight.
- Popup base. The largest popup state has 4 interactive elements, 8 messages and 34
  words, so the maxima of 12 and 20 are three times and two and a half times the largest
  measurement. A popup could double its controls and its copy without a finding, which
  defeats the rule's purpose of stopping a surface that absorbs features. A maximum of 8
  interactive elements and 12 messages leaves every measured state within budget, with
  room for four more controls, and equals the page dialog row. The word maximum of 60 is
  less than twice the largest measurement and stays.
- Popup dialog. No popup state opens a dialog, so the row rests on the guideline's
  argument alone.

The proposal has two limits. It rests on one repository, whose two pages and one popup are
the only screens measured. The states of a state table are also chosen to show the screen's
conditions, not sampled, so the percentiles describe this set and no population of screens.
