# Copy rules and the copy-scan specification

This reference has two parts. The first is the brief a copy-writing sub-session receives
when it writes the strings of a message catalog. The second specifies `copy-scan`, the
check that enforces rule UX-13 of instaload's
[ADR 0046](https://github.com/Poligun/instaload/blob/main/docs/adr/0046-design-workflow.md):
copy passes a scan for banned phrases, length limits per component kind, and punctuation.
As of 2026-12-10 no repository implements the scan; instaload's epic #335 implements it
first, from this file and its machine-readable twin, [copy-scan.json](copy-scan.json).

The readers are the `ux-designer` skill, the sub-session it starts, and the engineer who
implements the scan. All three work with FormatJS message catalogs, ICU MessageFormat and
Material 3, and this file does not explain them. The prerequisites are the rule table in
ADR 0046, the generic guideline file [guidelines-generic.md](guidelines-generic.md), which
defines UX-9 and the other UX rules, and the house voice of the `tech-writing` skill
([voice.md](../../tech-writing/references/voice.md) and
[clarity.md](../../tech-writing/references/clarity.md)). UI copy is human-facing prose, so
the house voice applies to it: each copy rule cites the house-voice rule it applies, or is
marked copy-specific where none does.

The tables in this file and the lists in `copy-scan.json` hold the same data, and
[scripts/test_copy_scan_data.py](../scripts/test_copy_scan_data.py) fails when they
differ. A repository's check reads the JSON and restates nothing.

## The brief

The designer writes placeholders, never copy (ADR 0046). Once the mocks hold their
structure, the designer starts a Fable sub-session, hands it the inputs below, and takes
back catalog entries. The sub-session writes from the user's task, not from the code.

### Inputs

The sub-session receives these inputs:

- The requirements file, `docs/product/<epic>-<slug>.md`, whose user stories name the task
  each string serves.
- The app's UX principles layer, such as instaload's
  [ADR 0040](https://github.com/Poligun/instaload/blob/main/docs/adr/0040-ux-principles.md).
  Where the layer is more specific than this file, the layer wins; ADR 0040's rule that an
  error names the action and the reason is an example.
- This file, including the scan's tables.
- The placeholder list, with one entry per message: its id, its component kind (the id's
  last segment, defined in [Component kind](#component-kind-the-ids-last-segment)), and its
  context. The context names the screen and state, what the user did to reach it, the
  strings shown beside it, and each ICU argument with its type and an example value.
- The catalog's existing English entries, so a term already on screen keeps its wording
  (W3).

The sub-session receives no source code. Text written from the code carries the code's
vocabulary, and the implementation-vocabulary rule below exists to keep that out.

### Outputs

The sub-session returns a JSON array with one object per placeholder, in this shape:

```json
[
  {
    "id": "library.star.unstarConfirm.dialog-title",
    "defaultMessage": "Unstar {profileName}?",
    "description": "Title of the dialog that confirms removing a profile from the starred list. profileName is the profile's display name, for example Alex Kim."
  },
  {
    "id": "pipeline.job.purpose.body",
    "omit": "Each job's stage name already describes the job; the sentence warns of no consequence and explains no surprise (UX-9)."
  }
]
```

The field names are those of react-intl's `defineMessages`. An entry with `omit` in place
of `defaultMessage` recommends deleting the placeholder, because under UX-9 the right
string is sometimes none; the designer decides. The `description` is written for the
translator: what the text is and where it appears, what each argument holds with an
example, and any constraint the English cannot show, such as a verb that must match the
button beside it. It never repeats the English text.

The designer runs `copy-scan` over the returned strings before they enter the catalog and
returns each finding line to the sub-session. A string that fails a second time goes to the
owner with its finding.

## Rules for the text

The scan enforces the lexical part of these rules. The rest is judgment, applied by the
sub-session when it writes and by the designer's review afterwards.

### Serve the user's task in plain words

Each string states what happened or what the user can do, in the words the user has for the
task. Scarlet's copy convention states the same rule: copy is written for the person using
the app, in plain words. The audience's jargon (W5) is the domain's, such as a
photographer's *album* or *profile*, never the code's *entity* or *record*. Prefer the plain
word (W7) and literal language over idiom (W6). House voice: D1, W5, W6, W7.

### Write text only for a consequence or a surprise

Rule UX-9 in [guidelines-generic.md](guidelines-generic.md) governs every string that is not
a control's name. A dialog body, a helper line, a hint or an empty-state body exists only
when it warns of a consequence the user should know beforehand, or explains behaviour that
departs from UX the user learned elsewhere. A sentence that restates what a control does,
or describes the screen the user is looking at, is cut, and the `omit` output exists for
it.

Text repeated per item is the second recorded defect. Instaload's companion page showed
"Finds the bodies in analyzed photos" on every running job. A description true of every
item in a list is stated once for the region or not at all, and check `repetition` (UX-3)
fails a state that shows the same sentence-length text more than twice. House voice: D1,
P6.

### Keep the assistant register out

The copy apologizes for nothing, cheers nothing on, and adds no courtesy filler or
difficulty judgment. It addresses the user as *you* and names the app in the third person,
or leaves the actor out: "Profile starred", not "We've starred the profile for you".
First-person plural (*we*, *our*, *let's*) is banned.
[Material's writing guidance](https://m1.material.io/style/writing.html) permits
*my* for content the user owns, and this file keeps that permission. Material also excepts
greetings and congratulations from its advice against exclamation marks; the house does
not, and the exclamation mark is banned everywhere (D3). Emoji are banned. The banned-phrase
tables list the lexical tells. House voice: D3, S3, S4, W1, W2.

### Name no part of the implementation

No string shows a class or field name, a status code, an exception, a command, a file
name, or a hostname, as scarlet's copy convention also requires. A failure is described in
the user's terms: "Couldn’t load the album because the library is offline", not "Request
failed: 503". The app is described by what it does, never as a mind: "This photo matches
one already in the album", not "Instaload thinks this photo is a duplicate" (S2).
The rule is copy-specific and applies S2.

### Use sentence case

Capitalize the first word and proper nouns only, in every kind, buttons, tabs, titles and
menu items included. Material's writing guidance and D7 both require sentence case. The
scan does not check case, because proper nouns make a lexical case check noisy; the
designer's review does. House voice: D7.

### Write each component kind to its job

Each component kind reads as follows, by the kind names the scan uses:

- `button`: a verb or verb phrase naming the action, such as "Unstar" or "Add to album".
  The confirming button of a dialog repeats the dialog's verb, never "Yes", "OK" or
  "Confirm".
- `snackbar-action`: one verb, "Undo" or "Retry" (ADR 0040).
- `tab`, `nav`, `chip`, `menu`: a noun or a short verb phrase. A menu item that opens a
  dialog takes no ellipsis, as Material's writing guidance directs.
- `label`, `list-item`, `heading`, `empty-title`: a noun phrase with no colon and no
  terminal period.
- `dialog-title`: the action as a question or a statement, such as "Unstar Alex Kim?". A
  confirmation can be a title and its buttons alone (ADR 0040).
- `dialog-body`, `body`: the consequence the user must know before acting, in one or two
  sentences.
- `snackbar`: the outcome as a participle phrase, such as "Profile starred". A snackbar
  that reports a failure follows the `error` entry.
- `error`: the action that failed and the reason, plus what the user can do when Retry is
  not the answer: "Couldn’t save the album because the disk is full. Free some space,
  then save again." It carries no apology and no blame, and "something went wrong" names
  neither the action nor the reason.
- `empty-body`: what belongs in the region and how it gets there, stated once, with no
  encouragement.
- `helper`, `list-supporting`: a fact the user needs to fill in or read the field
  correctly, and nothing UX-9 would cut.
- `tooltip`, `a11y`: the control's name, identical to its accessible name; never a
  sentence.
- `status`: a state as a participle or adjective, such as "Queued", "Running" or "Failed".
  An action in progress ends with the ellipsis character: "Analyzing…".
- `badge`: a count or a word of at most four characters.

A noun-phrase label is structure, not a sentence fragment, so S1's fragment ban does not
apply to it (the P10 near miss). House voice: D7, P10; the per-kind forms are
copy-specific.

### Hold terms fixed

One concept takes one term across the whole catalog: a profile starred on one screen is
not "favorited" on another. The existing catalog is an input to the sub-session for this
reason. House voice: W3.

### Write for translation

The pseudo-locale lengthens every string by about 40%, check `overflow` (UX-1) runs under
it, and zh-CN follows as the second locale once the English copy settles (ADR 0046). The
following rules keep the copy translatable:

- One message holds one complete unit. A sentence is never assembled from several messages
  or by concatenation, because word order differs between languages; the whole sentence
  goes in one message with ICU arguments.
- A count uses an ICU plural, `{count, plural, one {# photo} other {# photos}}`, never
  "photo(s)".
- An argument's name describes what it holds, such as `profileName` rather than `arg0`,
  and the description gives an example value.
- Meaning is never carried by punctuation or capitalization alone, because Chinese has no
  capitals and uses its own punctuation.
- Apostrophes and quotation marks are typographic (’ “ ”). The ASCII apostrophe is ICU
  MessageFormat's quoting character, and a stray one beside a brace changes how the
  message parses.
- The length limits below leave the pseudo-locale's 40% of headroom; a string that needs
  more room is a design problem for the designer, not a reason to raise a limit.

These rules are copy-specific.

## The copy scan

`copy-scan` reads the English catalog and `copy-scan.json` and reports each message that
breaks one of ADR 0046's three categories: banned phrases, length limits per component
kind, and punctuation. The scan reads the English source catalog only. Every other
catalog, the pseudo-locale included, is translated or generated from it, and check
`overflow` (UX-1) tests those for fit in the browser.

### Input

The scan takes three inputs:

- The English catalog, `en.json` in FormatJS's `simple` format: an object from message id
  to ICU text.
- `copy-scan.json`, whose `version` the scan supports.
- An optional allowlist, defined in [The allowlist](#the-allowlist).

### Component kind: the id's last segment

A message's component kind is the last dot-separated segment of its id. The id takes the
form `screen.part.name.kind`, which extends scarlet's `screen.part.name` convention by one
segment: `library.star.unstarConfirm.dialog-title`, `library.star.done.snackbar`,
`pipeline.job.state.status`. The kind is one of the keys of `kinds` in `copy-scan.json`,
spelled exactly as the length table below spells it.

The id carries the kind, and the `description` does not, for three reasons:

- FormatJS's `simple` format keeps the id and the text and drops the description at
  extraction. A kind in the id reaches the scan, and every locale file, with no second
  extraction format.
- Code reads the id, and the FormatJS extractor rejects two different messages under one
  id. The description is prose for a translator, and a machine-read prefix inside it
  would serve two readers at once.
- The id appears at every call site, so a button whose id ends in `snackbar` shows up in
  code review.

The cost is that a change of kind changes the id and drops the message's translations. A
change of kind also changes the length budget, so the translation needs redoing anyway.

A message whose id has one segment, or whose last segment is not a key of `kinds`, takes a
`length` finding that names the missing kind. The per-kind punctuation checks skip it; the
banned-phrase checks and the fixed punctuation patterns still run. The scan never applies a
default limit, because a guessed limit passes an overlong button without a finding, and the
allowlist cannot excuse a missing kind: the fix is to rename the id.

### Measuring a message

The scan parses each message as ICU MessageFormat and applies these definitions:

- A rendering resolves every `plural` and `select` to one branch. The scan checks every
  rendering, and a message's length is the length of its longest rendering.
- Length counts the Unicode code points of literal text. Each argument counts as
  `argument` characters and each `#` inside a plural as `plural_number` characters, per the
  table below. A rich-text tag such as `<b>…</b>` counts its content only.
- Every check reads the rendering with each argument and each `#` replaced by one U+FFFC
  (the object replacement character), which no phrase or pattern matches. An argument
  name such as `profileName` therefore never matches the `camel-case` pattern, and
  "Album: {name}" ends in neither a colon nor whitespace.
- The end-of-text checks (terminal period, question mark, ellipsis, trailing colon) read
  the last character of that rendering.
- Before matching phrases, the scan maps the typographic apostrophe (U+2019) to the ASCII
  apostrophe and compares case-insensitively.

The measure table gives the width an argument counts as:

| Element | Counts as |
|---|---|
| `argument` | 10 |
| `plural_number` | 3 |

Ten characters is a short display name or a date; three is a count up to 999.

### Banned phrases

A phrase matches as whole words, case-insensitively: the characters on either side of the
match are not letters, digits or apostrophes, and the words of a multi-word phrase are
separated by one space. `just` matches "Just now" and does not match "adjust". The finding
names the phrase and its group. The phrase groups are these:

| Group | Phrases | House voice |
|---|---|---|
| `assistant` | `oops`, `whoops`, `uh oh`, `uh-oh`, `successfully`, `please note`, `please`, `note that`, `feel free`, `go ahead and`, `don't worry`, `no worries`, `hang tight`, `sit tight`, `it looks like`, `it seems`, `sorry`, `unfortunately`, `something went wrong`, `an error occurred`, `an unexpected error`, `click here`, `let's`, `we`, `we're`, `we've`, `we'll`, `our`, `all set`, `at this time`, `in order to` | D3, S3, S4, S10 |
| `condescension` | `simply`, `simple`, `just`, `easy`, `easily`, `quick`, `quickly`, `obviously`, `of course`, `basically` | D3 |
| `enthusiasm` | `great`, `awesome`, `amazing`, `fantastic`, `wonderful`, `excellent`, `perfect`, `nice`, `yay`, `hooray`, `woohoo`, `congratulations`, `congrats` | D3, W1 |
| `marketing` | `seamless`, `seamlessly`, `effortless`, `effortlessly`, `powerful`, `magic`, `magical`, `unlock`, `unleash`, `empower`, `elevate`, `supercharge`, `streamline`, `harness`, `journey`, `realm`, `robust` | W1 |
| `ai-vocabulary` | `delve`, `delves`, `delved`, `delving`, `tapestry`, `tapestries`, `testament`, `underscore`, `underscores`, `underscored`, `underscoring`, `pivotal`, `landscape`, `landscapes`, `intricate`, `intricately`, `foster`, `fosters`, `fostered`, `fostering`, `boast`, `boasts`, `boasted`, `boasting`, `meticulous`, `meticulously`, `crucial`, `crucially` | W2 |
| `anthropomorphic` | `thinks`, `believes`, `remembers`, `complains`, `refuses`, `wants`, `expects`, `asks`, `knows`, `assumes`, `decides`, `says`, `sees`, `speaks`, `wishes`, `hopes`, `cares`, `forgets`, `realizes`, `feels` | S2 |
| `implementation` | `api`, `backend`, `back end`, `endpoint`, `payload`, `null`, `undefined`, `nan`, `exception`, `stack trace`, `json`, `http`, `https`, `localhost`, `database`, `config`, `cache`, `timeout`, `status code`, `error code`, `request failed`, `invalid input` | copy-specific |

The `ai-vocabulary` group is W2's list as `tech-writing`'s `prose_checks.py` spells it, and
the `anthropomorphic` group holds the third-person forms of that script's S2 verb stems.
Only the third-person forms are banned, because copy addresses the user as *you*, so
"wants" in a string almost always has the app as its subject, while "you want" stays
legal.

The patterns below catch implementation leaks that no phrase list can enumerate. Each is a
regular expression in the subset that ECMAScript (with the `u` flag) and Python's `re`
both accept, and the finding names its key:

| Key | Pattern | Case | Catches |
|---|---|---|---|
| `status-code` | `\b(?:HTTP\|status\|error\|code)\s*[:#]?\s*[1-5][0-9]{2}\b` | ignore | "Error 503", "HTTP 404" |
| `camel-case` | `\b[a-z]+[A-Z][A-Za-z0-9]*\b` | exact | "profileId" |
| `pascal-case` | `\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*\b` | exact | "TypeError", "IndexedDB" |
| `snake-case` | `\b[A-Za-z0-9]+_[A-Za-z0-9_]+\b` | exact | "not_found", "PERMISSION_DENIED" |
| `function-call` | `\b[A-Za-z_][A-Za-z0-9_.]*\(\)` | exact | "fetch()" |
| `url` | `\b[a-z][a-z0-9+.-]*://` | ignore | "https://", "chrome-extension://" |
| `hostname` | `\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com\|net\|org\|io\|dev\|app\|local\|internal)\b` | ignore | "api.example.com" |
| `file-name` | `\b[A-Za-z0-9_-]+\.(?:json\|js\|ts\|tsx\|py\|txt\|log\|db\|sqlite\|yaml\|yml)\b` | ignore | "en.json" |
| `hex-number` | `\b0x[0-9a-f]+\b` | ignore | "0x80070005" |
| `code-span` | `` ` `` | exact | a backtick |

Emoji are banned by code point. A literal character inside one of these ranges takes a
finding with the key `emoji`:

| From | To | Block |
|---|---|---|
| `U+2600` | `U+27BF` | Miscellaneous Symbols and Dingbats |
| `U+2B00` | `U+2BFF` | Miscellaneous Symbols and Arrows |
| `U+FE0F` | `U+FE0F` | the emoji presentation selector |
| `U+1F000` | `U+1FAFF` | the pictograph and emoji blocks |

A banned phrase is sometimes the right word, and the allowlist is the mechanism for it.
"Just now" as a timestamp, the proper noun "GitHub", and "Quick settings" as the name of a
platform feature are the expected exceptions.

### Length limits

The limits are stated in characters of the English source, measured as defined above.
Material 3 rarely gives a limit in characters. Where it does, the table uses that number
(a badge holds at most four characters, "999+" included). Where M3 gives a container width,
the limit is the number of characters that, lengthened by the pseudo-locale's 40%, still
fit one line of that width at about half an em per character of the component's type
style. A menu item is the worked case: M3's 280dp maximum width less 12dp of padding on
each side leaves 256dp, which holds about 36 characters of 14px label text, and 36 divided
by 1.4 gives 25. The dialog title follows the same arithmetic: 560dp less 48dp of padding
holds about 42 characters of 24px headline text, and 42 divided by 1.4 gives 30. Where M3
gives only a line count or the advice to stay short, the limit is a house judgment of what
the kind needs, and the basis column records that.

The limits gate concision, not fit. Check `overflow` (UX-1) measures the rendered text in
every locale and catches a string that does not fit; `copy-scan` catches a string that is
longer than its job needs before any browser runs. The kinds and their limits are these:

| Kind | Limit | Terminal period | Question mark | Ellipsis | Basis |
|---|---|---|---|---|---|
| `button` | 20 | never | no | no | M3: one line, never truncated; about three words |
| `snackbar-action` | 12 | never | no | no | M3 moves a long action to its own line; one verb fits |
| `tab` | 16 | never | no | no | M3: short labels; fixed tabs share one row |
| `nav` | 12 | never | no | no | M3 navigation bar and rail: short labels; house judgment |
| `chip` | 24 | never | no | no | M3: one line |
| `menu` | 25 | never | no | no | derived from M3's 280dp maximum menu width |
| `badge` | 4 | never | no | no | M3: at most four characters |
| `tooltip` | 40 | never | no | no | M3 plain tooltip: a brief label for an icon-only control |
| `label` | 32 | never | no | no | M3 field label: one line; house judgment |
| `helper` | 60 | multi | no | no | M3 supporting text: one line; house judgment |
| `status` | 32 | never | no | yes | copy-specific: a state on one line |
| `heading` | 40 | never | no | no | M3 top app bar headline: one line; house judgment |
| `dialog-title` | 30 | never | yes | no | derived from M3's 560dp maximum dialog width |
| `dialog-body` | 150 | multi | yes | no | copy-specific: two sentences under UX-9 |
| `snackbar` | 60 | multi | no | no | M3: at most two lines; house judgment |
| `error` | 100 | multi | no | no | copy-specific: the action and the reason (ADR 0040) |
| `empty-title` | 40 | never | no | no | copy-specific: one line |
| `empty-body` | 100 | multi | no | no | copy-specific: one or two sentences |
| `list-item` | 40 | never | no | no | M3 list item headline: one line |
| `list-supporting` | 80 | multi | no | no | M3 list supporting text: at most two lines |
| `body` | 160 | multi | yes | no | copy-specific: two sentences under UX-9 |
| `a11y` | 60 | never | no | no | copy-specific: a name read aloud, never shown |

A length finding states the measured length, the limit and the kind.

### Punctuation

Punctuation rules come in two forms. A fixed pattern applies to every message and uses the
same portable regular-expression subset as the banned patterns; a per-kind rule reads the
kind's columns in the length table. The table lists the fixed patterns, then the per-kind
rules:

| Key | Pattern | House voice |
|---|---|---|
| `exclamation` | `!` | D3 |
| `ascii-ellipsis` | `\.\.\.` | copy-specific |
| `straight-double-quote` | `"` | copy-specific |
| `straight-apostrophe` | `'` | copy-specific |
| `en-dash` | `\u2013` | S12 |
| `spaced-em-dash` | `\s\u2014\|\u2014\s` | S12 |
| `double-hyphen` | `--` | S12 |
| `double-space` | ` {2}` | copy-specific |
| `edge-whitespace` | `^\s\|\s$` | copy-specific |
| `space-before-punctuation` | `\s[.,;:?\u2026]` | copy-specific |
| `trailing-colon` | `:$` | copy-specific |
| `terminal-period` | per kind | copy-specific |
| `question-mark` | per kind | copy-specific |
| `ellipsis` | per kind | copy-specific |

The per-kind rules are defined as follows:

- `terminal-period`: under `never`, a rendering does not end with a period. Under `multi`,
  a rendering of one sentence does not end with a period, and a rendering of two or more
  sentences ends every sentence, the last included, with a period or a question mark. This
  is Material's writing guidance: omit the period on fragments and single sentences, and
  use it in a group of two or more sentences. A rendering holds two or more sentences when
  a period or question mark followed by a space occurs before its end.
- `question-mark`: a `?` anywhere in a message whose kind is marked `no`.
- `ellipsis`: the ellipsis character (U+2026) anywhere in a message whose kind is marked
  `no`, or anywhere but the last position in a kind marked `yes`. Material's writing
  guidance uses the ellipsis for an action in progress and omits it from menu items and
  buttons that open a dialog; truncation is the renderer's ellipsis, never the copy's.

### The allowlist

A justified exception is an entry in the repository's allowlist file. The repository's check
names the file's path; the default is `copy-scan-allow.json` beside `en.json`. The file has
this shape:

```json
{
  "version": 1,
  "entries": [
    {
      "id": "feed.item.postedAt.status",
      "category": "banned",
      "key": "just",
      "reason": "\"Just now\" is the platform's standard label for a post under a minute old."
    },
    {
      "id": "settings.sync.disable.dialog-body",
      "category": "length",
      "limit": 180,
      "reason": "The dialog warns of two consequences the owner asked to keep together (2026-12-10)."
    }
  ]
}
```

These rules govern the entries:

- Each entry excuses exactly one finding of one message. `id` is a full message id, with no
  wildcards.
- `category` is `banned`, `length` or `punctuation`. A `banned` entry names the phrase, the
  pattern key or `emoji` as its `key`; a `punctuation` entry names the punctuation key.
- A `length` entry has no `key` and gives a raised `limit`, so the message still fails if
  it grows past the new ceiling. No entry excuses a missing component kind.
- `reason` is a non-empty sentence that states why the exception holds; an entry without one
  is an error.
- An entry that excuses nothing, because the message is gone or the finding no longer
  occurs, is a finding itself in the category `allowlist`, so the file shrinks as the copy
  improves.

### Output and exit status

The scan prints one line per finding to standard output, sorted by message id, then
category, then key. Every line cites the rule and the category in this form:

```text
UX-13 copy-scan/<category>: <message id>: <detail>
```

The detail for each category takes this shape:

```text
UX-13 copy-scan/banned: library.star.done.snackbar: "successfully" (assistant)
UX-13 copy-scan/banned: pipeline.job.failed.error: pattern status-code matches "Error 503"
UX-13 copy-scan/length: library.sync.done.snackbar: 63 characters, limit 60 for snackbar
UX-13 copy-scan/length: library.sync.done: no component kind; end the id with a kind from copy-scan.json
UX-13 copy-scan/punctuation: library.star.add.button: terminal-period: a button takes no terminal period
UX-13 copy-scan/allowlist: feed.item.postedAt.status: entry for banned "just" excuses nothing; remove it
```

The exit status is one of three values:

- 0: no findings. The scan prints nothing.
- 1: one or more findings, each on its own line.
- 2: the scan could not run: a catalog or data file that does not parse, a `version` the
  scan does not support, or a malformed allowlist entry. One line on standard error names
  the cause, in the form `UX-13 copy-scan: error: <cause>`.

## The data file

`copy-scan.json` holds every list and limit above, and a repository's check reads it
instead of restating the tables. Its top-level keys are these:

- `version`: an integer, 1 for this file. It versions the schema: a field added, removed or
  given a different meaning takes the next integer, and a scan exits 2 on a version it does
  not support. An edit to a list or a limit keeps the version, so a repository picks it up
  by copying the file.
- `spec`: the path of this document in the efficiency repository.
- `measure`: an object with the integer widths `argument` and `plural_number`.
- `kinds`: an object from kind name to an object with `limit` (a positive integer),
  `terminal_period` (`never` or `multi`), `question_mark` (a boolean) and `ellipsis` (a
  boolean).
- `banned.phrases`: an object from group name to an array of lowercase phrases.
- `banned.patterns`: an array of objects with `key`, `pattern` and `ignore_case` (a
  boolean).
- `banned.emoji_ranges`: an array of two-element arrays, each the first and last code point
  of a range as hexadecimal strings without the `U+` prefix.
- `punctuation.patterns`: an array of objects with `key` and `pattern`, matched
  case-sensitively.
- `punctuation.per_kind`: the keys of the per-kind rules, whose values live in `kinds`.

The kind names in `kinds` are the strings the length table and the message ids use, with
no aliases.
