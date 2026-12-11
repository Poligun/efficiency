# Copy rules and the copy-scan specification

This reference has two parts. The first is the brief a copy-writing sub-session receives
when it writes the strings of a message catalog. The second specifies `copy-scan`, the
check that enforces rule UX-13 of instaload's
[ADR 0046](https://github.com/Poligun/instaload/blob/main/docs/adr/0046-design-workflow.md):
copy passes a scan for banned phrases, length limits per component kind, and punctuation.
As of 2026-12-10 instaload implements the scan (instaload #380, merged at dd50883), from
this file and its machine-readable twin, [copy-scan.json](copy-scan.json).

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
- The catalog's existing English entries. They fix terms, not style: a term already on
  screen keeps its wording (W3), and an existing string that breaks these rules is no
  model to copy.

The sub-session receives no source code. Text written from the code carries the code's
vocabulary, and the implementation-vocabulary rule below exists to keep that out.

### Server-written reasons

Some messages interpolate text the app does not write, such as a `{reason}` a server
returns with a refusal. The scan reads the catalog only, so it never checks that text; the
server's owner applies these rules to it there. The surrounding message names the user's
action itself and stays correct when the reason is long, short or technical: "Couldn’t
star the profile: {reason}", with the reason after a colon as a whole clause, never spliced
into the middle of a sentence whose grammar depends on it. The description states that the
argument is server-written and in which language it arrives.

### Outputs

The sub-session returns a JSON array with one object per placeholder, in this shape:

```json
[
  {
    "id": "library.star.unstarConfirm.dialogTitle",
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

### Examples of the register

The word lists catch the tells; the register is what replaces them. Each pair below shows
a string in the assistant register and its rewrite:

| Kind | Instead of | Write | Rule |
|---|---|---|---|
| `snackbar` | "Successfully saved your changes!" | "Changes saved" | D3, S4 |
| `error` | "Oops! Something went wrong. Please try again." | "Couldn’t star Alex Kim because the library is offline" | ADR 0040, D3 |
| `error` | "Error 503: request failed" | "Couldn’t load the album. Try again in a few minutes." | implementation |
| `status` | "We're fetching your photos, hang tight..." | "Loading photos…" | S3, D3 |
| `emptyBody` | "Nothing here yet! Start your journey by starring a profile." | "Profiles you star appear here" | W1, UX-9 |
| `button` | "Yes" in a dialog titled "Delete 3 photos?" | "Delete" | per-kind forms |
| `tooltip` | "Click this button to refresh the feed" | "Refresh" | UX-9 |
| `link` | "Click here to learn more about profiles" | "About profiles" | D3, per-kind forms |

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

Another recorded defect is text repeated on every item: one app printed the same
sentence describing the job's purpose on every running job. A description true of every
item in a list is stated once for the region or not at all, and check `repetition` (UX-3)
fails a state that shows the same sentence-length text more than twice. House voice: D1,
P6.

### Keep the assistant register out

The copy apologizes for nothing, cheers nothing on, and adds no courtesy filler or
difficulty judgment. It addresses the user as *you* and names the app in the third person,
or leaves the actor out: "Profile starred", not "We've starred the profile for you".
Copy never uses the first person: *we*, *us*, *our*, *let's*, *I’m* and *I’ve* are
banned. Material's earlier writing guidance ([m1.material.io](https://m1.material.io/style/writing.html)) permits *my* for
content the user owns, and this file keeps that permission. The same guidance excepts
greetings and congratulations from its advice against exclamation marks; the house does
not, and the exclamation mark is banned everywhere (D3). *Please* is banned too, which is
stricter than D3: a UI string makes no genuine request of the user, so the word is always
filler. Emoji are banned. The banned-phrase tables list the lexical tells. House voice: D3,
S3, S4, W1, W2; the ban on *please* is copy-specific.

### Name no part of the implementation

No string shows a class or field name, a status code, an exception, a command, a file
name, or a hostname, as scarlet's copy convention also requires. A failure is described in
the user's terms: "Couldn’t load the album because the library is offline", not "Request
failed: 503". The app is described by what it does, never as a mind: "This photo matches
one already in the album", not "Instaload thinks this photo is a duplicate" (S2).
The rule is copy-specific and applies S2.

### Use sentence case

Capitalize the first word and proper nouns only, in every kind, buttons, tabs, titles and
menu items included. D7 requires sentence case, and Material's writing guidance agrees. The
scan does not check case, because proper nouns make a lexical case check noisy; the
designer's review does. House voice: D7.

### Write each component kind to its job

Each component kind reads as follows, by the kind names the scan uses:

- `button`: a verb or verb phrase naming the action, such as "Unstar" or "Add to album".
  The confirming button of a dialog repeats the dialog's verb, never "Yes", "OK" or
  "Confirm".
- `snackbarAction`: one verb, "Undo" or "Retry" (ADR 0040).
- `tab`, `nav`, `chip`, `menu`: a noun or a short verb phrase. A menu item that opens a
  dialog takes no ellipsis.
- `label`, `listItem`, `heading`, `emptyTitle`: a noun phrase with no colon and no
  terminal period.
- `placeholder`: an example of the expected input, such as "alex.kim", never the field's
  label or an instruction; the field keeps its `label`.
- `link`: the name of the destination, such as "About profiles", never "click here" or a
  URL.
- `dialogTitle`: the action as a question or a statement, such as "Unstar Alex Kim?". A
  confirmation can be a title and its buttons alone (ADR 0040).
- `dialogBody`, `body`: the consequence the user must know before acting, in one or two
  sentences.
- `snackbar`: the outcome as a participle phrase, such as "Profile starred". A snackbar
  that reports a failure follows the `error` entry.
- `error`: the action that failed and the reason, plus what the user can do when Retry is
  not the answer: "Couldn’t save the album because the disk is full. Free some space,
  then save again." It carries no apology and no blame, and "something went wrong" names
  neither the action nor the reason.
- `emptyBody`: what belongs in the region and how it gets there, stated once, with no
  encouragement.
- `helper`, `listSupporting`: a fact the user needs to fill in or read the field
  correctly, and nothing UX-9 would cut.
- `tooltip`, `a11y`: the control's name, identical to its accessible name; never a
  sentence.
- `status`: a state as a participle or adjective, such as "Queued", "Running" or "Failed".
  An action in progress ends with the ellipsis character: "Analyzing…".
- `badge`: a count or a word of at most four characters.
- `fragment`: a piece of text that another message receives as an argument, such as the
  duration `{minutes, plural, one {# minute} other {# minutes}}` inside "Runs every
  {interval}". It is never a sentence and never a fragment of one whose grammar the host
  message completes; the host message holds the sentence.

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
  goes in one message with ICU arguments, and a `fragment` is only ever a whole argument.
- A count uses an ICU plural, `{count, plural, one {# photo} other {# photos}}`, never
  "photo(s)".
- An argument's name describes what it holds, such as `profileName` rather than `arg0`,
  and the description gives an example value.
- Meaning is never carried by punctuation or capitalization alone, because Chinese has no
  capitals and uses its own punctuation.
- Apostrophes and quotation marks are typographic (’ “ ”). The ASCII apostrophe is ICU
  MessageFormat's quoting character: `Delete '{name}'?` renders the literal text
  "{name}", and the scan reads the raw source for this reason.
- The length limits below leave the pseudo-locale's 40% of headroom; a string that needs
  more room is a design problem for the designer, not a reason to raise a limit.

These rules are copy-specific.

## The copy scan

`copy-scan` reads the English catalog and `copy-scan.json` and reports each message that
breaks one of ADR 0046's three categories: banned phrases, length limits per component
kind, and punctuation. It also reports a message that does not parse, and an allowlist
entry that excuses nothing. The scan reads the English source catalog only. Every other
catalog, the pseudo-locale included, is translated or generated from it, and check
`overflow` (UX-1) tests those for fit in the browser.

### Input

The scan takes three inputs:

- The English catalog, `en.json` in FormatJS's `simple` format: an object from message id
  to ICU source text.
- `copy-scan.json`, whose `version` the scan supports, in the repository's vendored copy
  that [The data file](#the-data-file) describes.
- An optional allowlist, defined in [The allowlist](#the-allowlist).

### Component kind: the id's last segment

A message's component kind is the last dot-separated segment of an id with at least four
segments. The id takes the form `screen.part.name.kind`, which extends scarlet's
`screen.part.name` convention by one segment: `library.star.unstarConfirm.dialogTitle`,
`library.star.done.snackbar`, `pipeline.job.state.status`. An id with fewer than four
segments has no kind, so scarlet's `app.nav.label` is never misread as the kind `label`.
Kind names are camelCase, like the other segments of scarlet's ids, and each is a key of
`kinds` in `copy-scan.json`, spelled exactly as the length table below spells it.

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

A message with no kind, or whose last segment is not a key of `kinds`, takes a `length`
finding that names the missing kind. The per-kind punctuation checks skip it; the
banned-phrase checks and the fixed punctuation patterns still run. The scan never applies a
default limit, because a guessed limit passes an overlong button without a finding, and the
allowlist cannot excuse a missing kind: the fix is to rename the id.

### Migration of existing catalogs

A catalog written before this specification fails the scan until it is converted. As of
2026-12-10, scarlet's catalog has three-segment ids, which carry no kind, and 14 messages
with an ASCII apostrophe. Converting a catalog means renaming each id to end in its kind and
replacing each ASCII apostrophe and straight quote with its typographic form; a repository
adopts the scan in the same change as the conversion.

### Measuring a message

The scan parses each message as ICU MessageFormat and checks every rendering of it. A
rendering is defined as follows:

- Each `plural`, `selectordinal` and `select` resolves to one of its branches, exact
  branches such as `=0` and the `other` branch included, and nested choices multiply. The
  `offset:` of a plural changes the number only and does not affect the text.
- Each argument, whatever its format (`{name}`, `{n, number}`, `{d, date}`, `{t, time}`,
  or a skeleton such as `{n, number, ::percent}`), becomes one U+FFFC, the object
  replacement character. Each `#` inside a plural or selectordinal becomes one U+FFFC as
  well.
- A rich-text tag such as `<b>…</b>` is dropped and its content kept. Text quoted with
  ICU's apostrophe renders as its literal characters.

The checks read renderings with these rules:

- A message's length is the length of its longest rendering, in Unicode code points. Each
  U+FFFC from an argument counts as `argument` characters and each U+FFFC from a `#` as
  `plural_number` characters, per the table below.
- No phrase or pattern matches U+FFFC, so an argument name such as `profileName` never
  matches the `camel-case` pattern, and "Album: {name}" ends in neither a colon nor
  whitespace.
- The end-of-text checks (terminal period, question mark, ellipsis, trailing colon) read
  the last character of a rendering.
- The punctuation patterns marked `source` in the punctuation table read the raw ICU
  source instead of the renderings, because the parser consumes the quoting apostrophes
  they look for.
- Before matching phrases, the scan maps the typographic apostrophe (U+2019) to the ASCII
  apostrophe and compares case-insensitively.

The measure table gives the width an argument counts as:

| Element | Counts as |
|---|---|
| `argument` | 10 |
| `plural_number` | 3 |

Ten characters is a short display name or a short date; three is a count up to 999. A
`fragment` passed as an argument counts as `argument` characters in its host message and
is measured against its own limit as a message of its own.

### Regular expressions

Every pattern in this file and in `copy-scan.json` is an ECMAScript regular expression,
compiled with the `u` flag, plus the `i` flag where `ignore_case` is true. That dialect is
normative. The test in this skill compiles each pattern with Python's `re` to catch syntax
errors and rejects syntax that ECMAScript lacks; it does not prove that the two engines
match the same strings. The known differences are these:

- `\b`: ECMAScript counts only `[A-Za-z0-9_]` as word characters, while Python counts every
  Unicode letter and digit, so a boundary next to "é" differs.
- `$`: Python also matches before a final newline, while ECMAScript without the `m` flag
  matches only at the end of the text.
- `\s`: ECMAScript includes U+FEFF, the byte order mark, and Python does not.

The en dash, em dash and ellipsis are written as `\u2013`, `\u2014` and `\u2026`
escapes, which both engines accept.

### Banned phrases

A phrase matches as whole words, case-insensitively: the characters on either side of the
match are not letters, digits or apostrophes, and the words of a multi-word phrase are
separated by one space. `just need to` matches "You just need to sign in" and not "Just
now". Every phrase is case-insensitive; a word banned in one case only, such as *us*
beside the abbreviation "US", is a pattern with `ignore_case` set to false instead. The
finding names the phrase and its group. The phrase groups are these:

| Group | Phrases | House voice |
|---|---|---|
| `assistant` | `oops`, `whoops`, `uh oh`, `uh-oh`, `hmm`, `successfully`, `please note`, `note that`, `heads up`, `heads-up`, `pro tip`, `go ahead and`, `don't worry`, `no worries`, `hang tight`, `sit tight`, `it looks like`, `looks like you`, `looks like there`, `it seems`, `seems like`, `sorry`, `unfortunately`, `something went wrong`, `an error occurred`, `an error has occurred`, `unexpected error`, `click here`, `tap here`, `tell us`, `almost there`, `hold on`, `a sec`, `no problem`, `hey there`, `let's`, `we`, `we're`, `we've`, `we'll`, `we'd`, `our`, `ours`, `i couldn't`, `i'm`, `i've`, `all set`, `at this time`, `in order to` | D3, S3, S4, S10 |
| `courtesy` | `please`, `thanks`, `thank you`, `thanks for your patience`, `we'd love`, `enjoy`, `ready when you are`, `feel free` | copy-specific |
| `condescension` | `simply`, `just need to`, `just click`, `just tap`, `just select`, `just enter`, `just a moment`, `easy`, `easily`, `quick and easy`, `obviously`, `of course`, `basically` | D3 |
| `enthusiasm` | `great`, `awesome`, `amazing`, `fantastic`, `wonderful`, `excellent`, `perfect`, `nice`, `yay`, `hooray`, `woohoo`, `congratulations`, `congrats` | D3, W1 |
| `marketing` | `seamless`, `seamlessly`, `effortless`, `effortlessly`, `powerful`, `magic`, `magical`, `unleash`, `empower`, `elevate`, `supercharge`, `streamline`, `harness`, `journey`, `realm`, `robust` | W1 |
| `ai-vocabulary` | `delve`, `delves`, `delved`, `delving`, `tapestry`, `tapestries`, `testament`, `underscore`, `underscores`, `underscored`, `underscoring`, `pivotal`, `intricate`, `intricately`, `foster`, `fosters`, `fostered`, `fostering`, `boast`, `boasts`, `boasted`, `boasting`, `meticulous`, `meticulously`, `crucial`, `crucially` | W2 |
| `anthropomorphic` | `thinks`, `believes`, `remembers`, `complains`, `refuses`, `wants`, `expects`, `asks`, `knows`, `assumes`, `decides`, `says`, `sees`, `speaks`, `wishes`, `hopes`, `cares`, `forgets`, `realizes`, `feels` | S2 |
| `implementation` | `api`, `backend`, `back end`, `endpoint`, `payload`, `null`, `undefined`, `nan`, `stack trace`, `json`, `http`, `https`, `localhost`, `database`, `config`, `status code`, `error code`, `request failed`, `failed to fetch`, `internal server error`, `invalid input` | copy-specific |

The `ai-vocabulary` group is W2's list as `tech-writing`'s `prose_checks.py` spells it,
less *landscape* and *landscapes*, which name a photo orientation in a photo app. The
`anthropomorphic` group holds the third-person forms of that script's S2 verb stems. Only
the third-person forms are banned: copy addresses the user as *you*, so "wants" in a string
almost always has the app as its subject, while "you want" stays legal. A third-person
match is skipped when the token before it is U+FFFC, which stands for an argument such as
a person's name, or one of these person subjects:

| Person subject |
|---|
| `who` |
| `anyone` |
| `everyone` |
| `someone` |

The U+E000 that masks an allowlist term does not skip a match, so "GitHub thinks this
repo is private" fails even when GitHub is a term.

Several words common in assistant prose stay off the lists because a UI uses them
literally:

- *just* and *quick* alone: "Just now" is a timestamp and "Quick filters" a control. The
  condescension group bans the phrases that carry the difficulty judgment instead.
- *simple*: a "Simple view" names a mode; *simply* stays banned.
- *clear*: "Clear cache" and "Clear filters" are actions.
- *cache*, *session*, *timeout* and *exception*: "Clear cache", "Session timeout" and a
  browser's site exceptions are settings a user manages. A leaked exception class is still
  caught by `pascal-case`.
- *unlock*: a photo app unlocks a locked album.

The patterns below catch what a phrase list cannot: implementation leaks, and the
lowercase *us*, which is banned while the abbreviation "US" is not. The finding names
the pattern's key:

| Key | Pattern | Case | Catches |
|---|---|---|---|
| `first-person-us` | `\bus\b` | exact | "Contact us" |
| `status-code` | `\b(?:HTTP\|status\|error\|code\|returned)\s*[:#]?\s*[1-5][0-9]{2}\b` | ignore | "Error 503", "HTTP 404", "returned 500" |
| `errno` | `\bE[A-Z]{4,}\b` | exact | "ENOENT", "EACCES" |
| `camel-case` | `\b[a-z]+[A-Z][A-Za-z0-9]*\b` | exact | "profileId" |
| `pascal-case` | `\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*\b` | exact | "TypeError", "IndexedDB" |
| `snake-case` | `\b[A-Za-z0-9]+_[A-Za-z0-9_]+\b` | exact | "not_found", "PERMISSION_DENIED" |
| `function-call` | `\b[A-Za-z_][A-Za-z0-9_.]*\(\)` | exact | "fetch()" |
| `url` | `\b[a-z][a-z0-9+.-]*://` | ignore | "https://", "chrome-extension://" |
| `hostname` | `\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com\|net\|org\|io\|dev\|app\|local\|internal)\b` | ignore | "api.example.com" |
| `file-name` | `\b[A-Za-z0-9_-]+\.(?:json\|js\|ts\|tsx\|py\|txt\|log\|db\|sqlite\|yaml\|yml)\b` | ignore | "en.json" |
| `hex-number` | `\b0x[0-9a-f]+\b` | ignore | "0x80070005" |
| `code-span` | `` ` `` | exact | a backtick |

`errno` also matches an all-caps word of five or more letters that starts with E, such as
"EXPORT". Sentence case makes such a word rare, and the allowlist covers a justified
one.

Phrases and patterns are matched together. Where two matches in a rendering overlap, the
longest wins and consumes its span, so "Tell us" yields the `tell us` phrase and not the
`first-person-us` pattern as well. Between overlapping matches of equal length, the
earlier start wins, then the one listed first, phrases before patterns.

The banned checks give these results on worked cases, with `GitHub` as an allowlist term;
the test in this skill checks each row:

| Message | Finding |
|---|---|
| "GitHub thinks this repo is private" | `thinks` (anthropomorphic) |
| "Open GitHub’s settings" | none |
| "Tell us more" | `tell us` (assistant) |
| "Contact us" | `first-person-us` (pattern) |
| "Print on US Letter" | none |
| "{name} wants to share an album" | none |
| "Someone wants to share an album" | none |
| "Thanks for your patience" | `thanks for your patience` (courtesy) |

Emoji are banned by code point. A literal character inside one of these ranges takes a
finding with the key `emoji`:

| From | To | Block |
|---|---|---|
| `U+2600` | `U+27BF` | Miscellaneous Symbols and Dingbats |
| `U+2B00` | `U+2BFF` | Miscellaneous Symbols and Arrows |
| `U+FE0F` | `U+FE0F` | the emoji presentation selector |
| `U+1F000` | `U+1FAFF` | the pictograph and emoji blocks |

A proper noun such as "GitHub" or "YouTube" trips `pascal-case`, and a product's domain
trips `hostname`. The allowlist's `terms` exempt such names from every banned phrase and
pattern; a single justified use takes an allowlist entry instead.

### Length limits

The limits are stated in characters of the English source, measured as defined above.
Material 3 rarely gives a limit in characters. Where it does, the table uses that number
(a badge holds at most four characters, "999+" included). Where M3 gives a container width,
the limit is the number of characters that, lengthened by the pseudo-locale's 40%, still
fit one line of that width at about half an em per character of the component's type
style. A menu item is the worked case: M3's 280dp maximum width less 12dp of padding on
each side leaves 256dp, which holds about 36 characters of 14px label text, and 36 divided
by 1.4 gives 25. The dialog title follows the same arithmetic at the maximum dialog width:
560dp less 48dp of padding holds about 42 characters of 24px headline text, and 42 divided
by 1.4 gives 30. Where M3 gives only a line count or the advice to stay short, the limit is
a house judgment of what the kind needs, and the basis column records that.

The limits gate concision, and UX-1 gates fit. Check `overflow` measures the rendered text
in every locale and fails a string that does not fit its box; `copy-scan` fails a string
longer than its kind's job needs before any browser runs. The kinds and their limits are
these:

| Kind | Limit | Terminal period | Question mark | Ellipsis | Basis |
|---|---|---|---|---|---|
| `button` | 20 | never | no | no | M3: one line, never truncated; about three words, house judgment |
| `snackbarAction` | 12 | never | no | no | M3 moves a long action to its own line; one verb fits |
| `tab` | 16 | never | no | no | M3: short labels; fixed tabs share one row |
| `nav` | 12 | never | no | no | M3 navigation bar and rail: short labels; house judgment |
| `chip` | 24 | never | no | no | M3: one line |
| `menu` | 25 | never | no | no | derived from M3's 280dp maximum menu width |
| `badge` | 4 | never | no | no | M3: at most four characters |
| `tooltip` | 40 | never | no | no | M3 plain tooltip: a brief label for an icon-only control |
| `label` | 32 | never | no | no | M3 field label: one line; house judgment |
| `placeholder` | 32 | never | no | no | M3 text field: fits the field beside its label; house judgment |
| `helper` | 60 | multi | no | no | M3 supporting text: one line; 60 is house judgment |
| `link` | 40 | never | no | no | copy-specific: a destination's name |
| `status` | 32 | never | no | yes | copy-specific: a state on one line |
| `heading` | 40 | never | no | no | M3 top app bar headline: one line; house judgment |
| `dialogTitle` | 30 | never | yes | no | derived from M3's 560dp maximum dialog width |
| `dialogBody` | 150 | multi | yes | no | copy-specific: two sentences under UX-9 |
| `snackbar` | 60 | multi | no | no | M3: at most two lines; house judgment |
| `error` | 100 | multi | no | no | copy-specific: the action and the reason (ADR 0040) |
| `emptyTitle` | 40 | never | no | no | copy-specific: one line |
| `emptyBody` | 100 | multi | no | no | copy-specific: one or two sentences |
| `listItem` | 40 | never | no | no | M3 list item headline: one line |
| `listSupporting` | 80 | multi | no | no | M3 list supporting text: at most two lines |
| `body` | 160 | multi | yes | no | copy-specific: two sentences under UX-9 |
| `fragment` | 20 | never | no | no | copy-specific: a phrase inside another message |
| `a11y` | 60 | never | no | no | copy-specific: a name read aloud, never shown |

A length finding states the measured length, the limit and the kind.

### Punctuation

Punctuation rules come in two forms. A fixed pattern applies to every message, reading
either the renderings or the raw ICU source as its `Reads` column records; a per-kind rule
reads the kind's columns in the length table. The table lists the fixed patterns, then the
per-kind rules:

| Key | Pattern | Reads | House voice |
|---|---|---|---|
| `exclamation` | `!` | rendering | D3 |
| `ascii-ellipsis` | `\.\.\.` | rendering | copy-specific |
| `straight-double-quote` | `"` | source | copy-specific |
| `straight-apostrophe` | `'` | source | copy-specific |
| `en-dash` | `\u2013` | rendering | S12 |
| `spaced-em-dash` | `\s\u2014\|\u2014\s` | rendering | S12 |
| `double-hyphen` | `--` | rendering | S12 |
| `double-space` | ` {2}` | rendering | copy-specific |
| `edge-whitespace` | `^\s\|\s$` | rendering | copy-specific |
| `space-before-punctuation` | `\s[.,;:?\u2026]` | rendering | copy-specific |
| `trailing-colon` | `:$` | rendering | copy-specific |
| `terminal-period` | per kind | rendering | copy-specific |
| `question-mark` | per kind | rendering | copy-specific |
| `ellipsis` | per kind | rendering | copy-specific |

The per-kind rules are defined as follows:

- `terminal-period`: under `never`, a rendering does not end with a period. Under `multi`,
  a rendering of one sentence does not end with a period, and a rendering of two or more
  sentences ends every sentence, the last included, with a period or a question mark. A
  rendering holds two or more sentences when a period or question mark followed by a space
  occurs before its end, unless that period ends one of the abbreviations below. A
  rendering that ends in U+FFFC is exempt, because the argument's text is unknown.
- `question-mark`: a `?` anywhere in a message whose kind is marked `no`.
- `ellipsis`: the ellipsis character (U+2026) anywhere in a message whose kind is marked
  `no`, or anywhere but the last position in a kind marked `yes`. The ellipsis marks an
  action in progress; truncation is the renderer's ellipsis, never the copy's.

The sentence detector skips these abbreviations:

| Abbreviation |
|---|
| `e.g.` |
| `i.e.` |
| `etc.` |
| `vs.` |

The `multi` and `ellipsis` rules are house judgment informed by Material's earlier writing
guidance ([m1.material.io](https://m1.material.io/style/writing.html)): omit the period on
fragments and single sentences, use it in a group of two or more sentences, and use the
ellipsis for an action in progress, never on a menu item or button that opens a dialog.
Material 3's content-design pages could not be read outside a browser as of 2026-12-10, so
this file does not cite them.

### The allowlist

A justified exception goes in the repository's allowlist file. The repository's check may
name the file's path; the default is `copy-scan-allow.json` beside `en.json`. The file has
this shape:

```json
{
  "version": 1,
  "terms": ["GitHub", "YouTube"],
  "entries": [
    {
      "id": "settings.account.export.button",
      "category": "banned",
      "key": "json",
      "reason": "The button exports the JSON file other photo tools import, and JSON is the format's name."
    },
    {
      "id": "settings.sync.disable.dialogBody",
      "category": "length",
      "limit": 180,
      "reason": "The dialog warns of two consequences the owner asked to keep together (2026-12-10)."
    }
  ]
}
```

`terms` lists proper nouns, such as brands and product names. Before the banned phrases
and patterns run, the scan replaces every case-sensitive occurrence of a term with U+E000,
a private-use character that no phrase or pattern matches. An occurrence counts when the
character on each side of it is not a letter or digit, so "GitHub’s settings" masks
the term. A masked term trips no phrase, case or hostname pattern, and it does not skip
an `anthropomorphic` match; length and punctuation still count the term as its own
characters. These rules govern the entries:

- Each entry excuses exactly one finding of one message. `id` is a full message id, with no
  wildcards.
- `category` is `banned`, `length` or `punctuation`. A `banned` entry names the phrase, the
  pattern key or `emoji` as its `key`; a `punctuation` entry names the punctuation key.
- A `length` entry has no `key` and gives a raised `limit`, so the message still fails if
  it grows past the new ceiling. No entry excuses a missing component kind or a syntax
  error.
- `reason` is a non-empty sentence that states why the exception holds.

The allowlist is checked as well. Each of these is a finding in the category `allowlist`,
so the file shrinks as the copy improves:

- an entry that excuses nothing, because the message is gone or the finding no longer
  occurs
- a second entry with the same `id`, `category` and `key`
- a `length` entry whose `limit` is not above the kind's limit
- a term that occurs in no message

A named allowlist path that does not exist stops the scan with exit status 2. A missing
file at the default path means the repository has no allowlist, and the scan runs without
one.

### Output and exit status

The scan prints one line per finding to standard output, sorted by message id, then
category, then key. A finding is reported once per message, category and key, however many
renderings or occurrences produce it; a length finding reports the longest rendering, and a
banned finding quotes the first occurrence. Every line cites the rule and the category in
this form:

```text
UX-13 copy-scan/<category>: <message id>: <detail>
```

The categories are `banned`, `length` and `punctuation`, the three of ADR 0046, plus
`syntax` for a message that does not parse as ICU MessageFormat and `allowlist` for the
allowlist's own findings. A message with a syntax error takes only the checks marked
`source`. The detail for each category takes this shape:

```text
UX-13 copy-scan/banned: library.star.done.snackbar: "successfully" (assistant)
UX-13 copy-scan/banned: pipeline.job.failed.error: pattern status-code matches "Error 503"
UX-13 copy-scan/length: library.sync.done.snackbar: 63 characters, limit 60 for snackbar
UX-13 copy-scan/length: library.sync.done: no component kind; end the id with a kind from copy-scan.json
UX-13 copy-scan/punctuation: library.star.add.button: terminal-period: a button takes no terminal period
UX-13 copy-scan/syntax: library.star.count.status: unclosed brace at offset 14
UX-13 copy-scan/allowlist: settings.account.export.button: entry for banned "json" excuses nothing; remove it
```

The exit status is one of three values:

- 0: no findings. The scan prints nothing.
- 1: one or more findings, each on its own line. A syntax error gates like any other
  finding.
- 2: the scan could not run: arguments it does not accept, a catalog, data or allowlist
  file that cannot be read or does not parse, a data file whose `version` the scan does
  not support, that lacks a section or that holds a pattern which does not compile, a
  malformed allowlist entry, or a named allowlist path that does not exist. One line on
  standard error names the cause, in the form `UX-13 copy-scan: error: <cause>`. Any
  other error that stops the scan exits 2 with such a line as well, so status 1 always
  means findings.

## The data file

`copy-scan.json` holds every list and limit above, and a repository's check reads it
instead of restating the tables. Its top-level keys are these:

- `version`: an integer, 1 for this file. It versions the schema: a field added, removed or
  given a different meaning takes the next integer, and a scan exits 2 on a version it does
  not support. An edit to a list or a limit keeps the version, so a repository picks it up
  by copying the file.
- `spec`: the path of this document in the efficiency repository.
- `measure`: an object with the integer widths `argument` and `plural_number`.
- `kinds`: an object from camelCase kind name to an object with `limit` (a positive
  integer), `terminal_period` (`never` or `multi`), `question_mark` (a boolean) and
  `ellipsis` (a boolean).
- `banned.phrases`: an object from group name to an array of lowercase phrases, always
  matched case-insensitively.
- `banned.person_subjects`: the lowercase words after which an `anthropomorphic` match is
  skipped.
- `banned.patterns`: an array of objects with `key`, `pattern` and `ignore_case`. The
  boolean `ignore_case` is required, with no default: true adds the `i` flag, and false
  keeps the pattern case-sensitive, as `first-person-us` needs.
- `banned.emoji_ranges`: an array of two-element arrays, each the first and last code point
  of a range as hexadecimal strings without the `U+` prefix.
- `punctuation.patterns`: an array of objects with `key`, `pattern` and `reads` (`source`
  or `rendering`), matched case-sensitively.
- `punctuation.abbreviations`: the abbreviations the sentence detector skips.
- `punctuation.per_kind`: the keys of the per-kind rules, whose values live in `kinds`.

The kind names in `kinds` are the strings the length table and the message ids use, with
no aliases.

A repository vendors the file: it copies `copy-scan.json` byte for byte from a commit of
this repository, records that commit beside the copy, and refreshes the copy by a deliberate
change, because its scan exits 2 on every version but its own. Instaload vendors it in
`typescript/i18n/copy-scan/`, whose BUILD file names the source commit, and a test there
pins the version.
