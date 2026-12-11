# TypeScript

Scope: how TypeScript is laid out, built, checked and tested, so that a
reader of `typescript/` needs the same map as a reader of `rust/`.
Audience: anyone adding or changing TypeScript or JavaScript.
Prerequisites: layout.md, bazel.md. The stack is React with strict
TypeScript, Vite, type-aware ESLint, Prettier, Vitest and knip, under
Bazel through rules_js and rules_ts.

## TS-1. The layout mirrors the other trees

```
typescript/
  package.json, pnpm-lock.yaml, pnpm-workspace.yaml   one dependency set for the tree
  tsconfig.base.json     the compiler settings every app extends
  tsconfig.json          names no files; options for tools that run at the root
  eslint.config.js, prettier.config.js, knip.jsonc
  tools/                 programs the Bazel wrappers run: the Vitest launcher, the format check
  proto/                 ts_proto_library targets mirroring proto/, generated code only
  screenshots/           the shared screenshot harness and browser project (TS-11), sizes/ beside it
  web/                   one app per directory
    BUILD.bazel, tsconfig.json, vite.config.ts, index.html, main.tsx
    app.tsx, app_test.tsx, vitest_setup.ts
    vitest.browser.config.ts   the app's browser project, with screenshot suites
    <screen>/            a subpackage per screen, each with its own BUILD file
    lang/                the committed message catalog and its provider (TS-14)
    screenshots/         the app's state tables, suites and goldens (TS-11, TS-12)
```

The `screenshots/` and `lang/` entries exist only in a repository that
uses the screenshot suite and the message catalog.

- One `ts_library` per directory, each with its own BUILD file. No
  `src/`. An app's root directory holds `index.html`, the entry point,
  the Vite config and the tsconfig every deeper package names.
- `main.tsx` mounts the app and holds nothing else.
- Tests are `<file>_test.ts` and `<file>_test.tsx` beside the code, one
  `ts_test` per package. No two files under one app's tree share a name.
- Programs the wrappers run live in `typescript/tools/`, inside the tree:
  Node resolves a script's imports by walking up from the script's own
  directory, and `//typescript:node_modules` is the only place packages
  are linked. The Starlark wrappers stay in `tools/typescript/`.

## TS-2. The wrappers declare every check beside the code

```python
load("//tools/typescript:defs.bzl", "ts_library", "ts_test")

ts_library(
    name = "greeting",
    srcs = ["greeting.tsx"],
    tsconfig = "//typescript/web:tsconfig",
    visibility = ["//typescript/web:__subpackages__"],
    deps = ["//typescript:node_modules/react"],
)

ts_test(
    name = "greeting_test",
    srcs = ["greeting_test.tsx"],
    config = "//typescript/web:vite_config",
    tsconfig = "//typescript/web:tsconfig",
    deps = [":greeting", "//typescript:node_modules/vitest"],
)
```

- `ts_library` yields `<name>` (a `js_library` carrying the sources),
  `<name>_types` (a `ts_project` that type-checks and emits declarations),
  `<name>_eslint_test` and `<name>_format_test`.
- `ts_test` yields `<name>` (the Vitest run) plus the same three over the
  test files.
- `vite_app(name, srcs, deps, config)` yields `<name>` (the production
  build, a `dist/` directory) and `<name>_dev` (the dev server).

`tsconfig` is required: a symbolic macro may depend only on what its
caller hands it or what its own package sees, and an app's `ts_config` is
neither by default. `deps` names `ts_library` targets and
`//typescript:node_modules/<package>` labels, nothing else. A library
written in JavaScript (the programs under `typescript/tools/`) is a
`ts_library` with `allow_js` under a tsconfig with `allowJs` and
`checkJs`: the compiler checks it through its JSDoc types and emits its
declarations.

## TS-3. The type check emits declarations and fails the build

`<name>_types` runs `tsc` with `declaration` and `emitDeclarationOnly`. A
type error fails `bazel build //...`, as clippy does for Rust. The `.d.ts`
files are how one library's check sees another's exports: under Bazel a
check sees only its own sources and its dependencies' outputs, so a
dependency on a `ts_library` becomes a dependency on its `_types`. Vite
and Vitest transpile from the sources and never read the declarations.
Type checking runs per package, so a change in a leaf re-checks only
what depends on it.

**Rejected.** A no-emit check per package (cannot see dependencies'
sources under Bazel); one check per app (loses per-package granularity
and re-checks the whole app on every change).

## TS-4. One compiler, pinned exactly

Every entry in `package.json` is an exact version (`--save-exact`), so a
bump is a visible diff. rules_ts mirrors the TypeScript version from
`package.json`; Node and pnpm are pinned in `MODULE.bazel` and must exist
in the rulesets' mirrored tables, or the bump needs an integrity value.
Nothing is installed on the machine:

    bazel run -- @pnpm//:pnpm --dir $PWD/typescript add --save-dev --save-exact <package>@<version>
    bazel run -- @pnpm//:pnpm --dir $PWD/typescript install --lockfile-only

`pnpm-workspace.yaml` carries pnpm's settings: `allowBuilds` is empty, so
no package runs an install script, and `peerDependencyRules` names each
deliberate peer exception with the condition for dropping it.

Two pins are couplings to watch (dependencies.md): TypeScript stays on
the last JavaScript-based 6.x line until typescript-eslint supports the
native 7 compiler, because type-aware lint is the point; and Vite stays
on 7 while Vite 8's bundler fails under the Bazel sandbox.

## TS-5. Strictness lives in the base tsconfig and the ESLint config, once

`tsconfig.base.json` turns on `strict`, `noUncheckedIndexedAccess`,
`exactOptionalPropertyTypes`, `noPropertyAccessFromIndexSignature`,
`noImplicitOverride`, `noFallthroughCasesInSwitch`, `verbatimModuleSyntax`
and `isolatedModules`; an app's `tsconfig.json` extends it and adds only
its file list. `eslint.config.js` runs typescript-eslint's
`strictTypeChecked` and `stylisticTypeChecked` presets with the project
service, React hooks, accessibility, import ordering and cycle detection,
and Prettier's config last. Every rule is an error; an `eslint-disable`
comment carries a description, and an unused one is itself an error.
Default exports are forbidden except in tool configuration files.
Prettier runs on its defaults.

Three things the lint sandbox needs that a plain checkout provides for
free, each declared in `//typescript:eslint_config` or its data:
`package.json` beside the sources (the import plugin walks up to it),
`chalk` as a direct dependency (the report formatter resolves it from
ESLint's directory) and the typescript-eslint parser as a direct
dependency (the import plugin resolves it by name).

**Rejected.** Biome: faster, but without the type-aware rules.

## TS-6. Tests run under Vitest, one target per package, with coverage

`ts_test` runs Vitest through `//typescript/tools:vitest_runner` in the
app's directory with the target's files as filters, so each target runs
exactly its own files under the app's `vite.config.ts` (jsdom, Testing
Library). Under `bazel coverage` the launcher turns on the V8 provider,
writes lcov and rewrites every path to start at the workspace, which is
what the patch-coverage gate compares against the diff. The launcher
fails a run that matched fewer files than it was asked for, so a renamed
test cannot pass by running nothing. The format test is Prettier through
its API, because Prettier's command line refuses a path that is a
symbolic link and every sandboxed input is one. `vitest_setup.ts`
registers Testing Library's cleanup after every test, which Testing
Library does on its own only when it finds a global `afterEach`.

## TS-7. Vite builds and serves

`vite_app` runs `vite build` as a Bazel action whose output is `dist/`,
and `bazel run //typescript/<app>:app_dev` starts the Vite dev server,
which syncs the target's files into a scratch tree and serves them with
fast refresh. The dev server binds localhost with `strictPort`, so a busy
port fails loudly rather than moving the app to an origin a server's
allowlist would refuse. A plain `bazel run` serves the files as they were
when it started; rerun it after editing, or run under `ibazel`.

## TS-8. Editors and on-demand tools read the store through one link

`tools/setup.sh` links `typescript/node_modules` to the Bazel-built store
(`bazel-bin/typescript/node_modules`), gitignored and Bazel-ignored, so an
editor's TypeScript service and ESLint extension resolve packages and
`bazel run //typescript:knip` reads the tree. knip finds exports nothing
imports and dependencies nothing uses; it runs on demand rather than as a
test because over a test's runfiles it resolves no import. Packages only
Bazel targets consume are named in `knip.jsonc`'s `ignoreDependencies`.

## TS-9. Every string a screen shows is a message

When an app grows user-facing copy, each string is declared beside its
screen through an internationalization library with an explicit id and a
description, extracted into a committed catalog that a test keeps in step
with the sources, and formatted through `Intl` for dates, numbers and
plurals. Copy is written for the person using the screen: what happened
and what to do, never a class name, a status code or a command.

**Applies when.** The app shows copy to people. A tool or an internal
page may skip the catalog; it may not put literals in JSX once a catalog
exists. TS-14 and TS-15 are the mechanism.

## TS-10. The gates are the same commands as for every language

- `bazel build //...` type-checks every library and builds the app.
- `bazel test //...` fails on an ESLint finding, an unformatted file, a
  failing Vitest test and a type error in a test file.
- `bazel run //:format -- <file>` formats TypeScript, JavaScript, JSON,
  CSS and HTML through Prettier. `bazel build --config=eslint //...` lints
  the whole tree at once.
- `bazel run //:coverage_gate` counts TypeScript lines like the others.
- Where the features exist, `bazel test //...` also fails on a capture
  that differs from its golden on a host with a pinned browser (TS-11) and
  on a committed catalog that differs from its extraction (TS-14).

## TS-11. A surface's states are a table, and a screenshot suite captures every row

A surface (a screen, a page, a popup) declares its states in
`<surface>_states.tsx`, which exports `SURFACE`: the states, each with a
name, a render function that takes the locale, a locator that is visible
once the state has settled and optional steps before the capture; and
the form factors, colour schemes and locales the surface supports. The
suite beside it, `<surface>_screenshots_test.tsx`, passes the table to
`screenshotSuite`. The table imports the harness for types only, so a
tool that shows every state can read it without running Vitest.

```python
load("//tools/typescript:defs.bzl", "screenshot_test")

screenshot_test(
    name = "screenshots",
    srcs = ["greeting_screenshots_test.tsx", "greeting_states.tsx"],
    config = "//typescript/web:vitest_browser_config",
    goldens = glob(["__screenshots__/**"], allow_empty = True),
    tsconfig = "//typescript/web:tsconfig",
    deps = ["//typescript/screenshots", "//typescript/web", ...],
)
```

- `screenshot_test` yields `<name>`, the comparison, and `<name>_update`,
  the target `bazel run` uses to write the host's goldens into the source
  tree, plus the same `_types`, `_eslint_test` and `_format_test` as
  `ts_test`. Both run the Vitest launcher with the app's browser project,
  `vitest.browser.config.ts`, which applies the shared `screenshotConfig`
  from `typescript/screenshots/` to the app's own `vite.config.ts`.
- The suite runs in Vitest's browser mode with the Playwright provider.
  One test covers one state at one form factor, scheme and locale: it
  sizes the viewport, emulates the scheme, switches animations,
  transitions and the caret off, waits for the settled locator, the
  images, the fonts and every running animation, then compares the frame
  with its golden through pixelmatch at threshold 0 and no mismatched
  pixels allowed.
- The form factors are one viewport per Material 3 window size class, in
  CSS pixels at device scale factor 1: phone 412×915, tablet 820×1180,
  laptop 1512×982, desktop 1920×1080 and wide 2560×1440. They live in
  `typescript/screenshots/sizes/`, a package that imports nothing. A
  surface that no class describes, such as a popup of a fixed size, names
  a fixed size of its own, which takes the form factor's place in the
  golden's path.
- The comparison runs with Vitest's CI semantics, so a missing golden
  fails instead of being written: goldens enter the tree only through the
  update target. A mismatch leaves the actual image, the diff and a copy
  of the golden side by side under the test's undeclared outputs, laid
  out as the goldens are.
- An update that ran every suite file and passed also removes the host's
  goldens no state names. A filtered, failed or interrupted update
  removes nothing.
- A change that moves pixels regenerates the goldens in the same change,
  and its description says which goldens changed and why.

**Why.** The table is the specification of the surface's states and its
regression test at once, and an exact comparison catches the one-pixel
shift that a tolerance would absorb. A reviewer reads the change through
the image diff the hosting platform renders.

**Rejected.** Playwright's own test runner: a second runner beside
Vitest, outside the app's Vite configuration. A comparison tolerance
above zero: it hides exactly the small shifts the suite exists to catch.
Markup snapshots under jsdom: they carry no layout.

**Applies when.** An app has a surface whose layout matters to a person,
and a host with a pinned browser (TS-13) can gate it.

## TS-12. Goldens live per platform, form factor, scheme and locale

A golden's path beside its suite is
`__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png`.
The platform is `windows`, `macos`, or Node's name for any other host.
Every combination of one state shares one file name, so a directory holds
the whole surface at one setting, and two settings of a state compare as
two files of the same name. A state, form factor or locale name uses
letters, digits and `_`, joined by single hyphens, because Vitest rewrites
other characters and folds repeated hyphens without a word; the harness
throws on any other name and on a table that names one golden twice.

Fonts rasterize differently on each operating system, so each host keeps
its own set. The set of the gating host gates every merge through
`bazel test //...`; as of 2026-12-10 that host is Windows x64, the one
host with a pinned browser. A macOS set may be committed beside it; it is
compared and regenerated only on a Mac and never gates a merge.

**Rejected.** The state, scheme and locale joined into the file name
under `<platform>/<form-factor>/`: the name of one state then changes
with every setting, and one directory mixes settings. Vitest's default
path, which buries the browser and the platform in the file name and
groups nothing by size.

**Applies when.** TS-11 applies.

## TS-13. The suite's browser is a pinned archive, and other hosts skip the suite

`MODULE.bazel` pins Playwright's build of Chromium's headless shell as an
`http_archive` with its digest: the revision that playwright-core's
`browsers.json` names for the `playwright` version in `package.json`.
`tools/chromium/` selects the archive by host, the suite launches the
binary by its runfiles path, and Playwright's own browser download never
runs. `screenshot_test` declares `target_compatible_with` from
`tools/chromium:defs.bzl`, so on a host without an archive
`bazel test //...` skips the suite with Bazel's incompatible-target note
(testing.md TE-1). Adding a host means an archive, a `config_setting` and
a branch in each select.

The browser project pins the rest of what a pixel depends on: software
raster with one colour profile and no LCD text, device scale factor 1, a
window that holds the largest form factor unscaled, the UTC time zone and
the `en-US` browser locale. Its server listens on a free port of
127.0.0.1, strictly, so suites that Bazel runs in parallel never share a
server and nothing listens on a wildcard address.

`playwright` and the archive's revision are a pinned set
(dependencies.md DE-3), and so are the Vitest packages.

**Why.** A browser that changes under the suite changes every golden.
Playwright's installer downloads into a per-user cache outside Bazel's
view, with no digest the repository checks.

**Rejected.** `playwright install` at test time: a network fetch inside
a test, unpinned. The machine's own Chrome: its version moves with the
machine's updates.

**Applies when.** TS-11 applies. The suite's only host is Windows x64,
where the gating goldens are captured, following the source's contract:
the Windows set gates every merge, a macOS set may be committed but never
gates, and the suite does not run under WSL. Windows x64 lies outside
the hosts the rest of this package supports (bazel.md BZ-3), and on those
supported hosts, Linux and macOS, the suite is skipped. On Windows the
`.bazelrc` adds `--enable_runfiles`, which the rules_js launcher needs
there, and every host keeps a test's undeclared outputs unzipped so a
failed capture's images open as they are.

## TS-14. The catalog is extracted by a Bazel action, and a test holds it to the committed file

An app's English catalog, `en.json` in its `lang/` package, is what the
FormatJS command line extracts from the app's message declarations in
its `simple` format: id to text, ids sorted. It is committed.
`messages_catalog` in `tools/typescript/catalog.bzl` declares the three
targets:

```python
load("//tools/typescript:catalog.bzl", "messages_catalog")

messages_catalog(
    name = "messages",
    srcs = ["//typescript/web", "//typescript/web/greeting"],
    catalog = "en.json",
)
```

- `messages_extracted` runs the extraction as a Bazel action over the
  sources of the `ts_library` targets in `srcs`, so it reads exactly the
  files those targets own. Every library that declares copy the app shows
  is in the list.
- `bazel run //typescript/web/lang:messages` writes the extraction over
  `en.json`.
- `messages_test` fails when the committed file differs from the
  extraction, and its message names the run command.

The `lang/` package also holds the provider that the entry point, the
tests and the screenshot states render under. Every other locale's
catalog is translated from `en.json`.

**Why.** The catalog is the input of translation and of any copy review,
so it is a file a reviewer reads in the change that alters the copy. A
test keeps it from drifting from the code.

**Rejected.** A script that extracts over the working tree: it reads
files no target owns and gates nothing. A catalog generated at build time
and never committed: a copy change then shows no reviewable diff, and a
translator has no file to start from. aspect_bazel_lib's own diff test
for `write_source_files`: as of version 2.22.5 its Windows script reads
the comparison's exit status before the comparison runs, so it passes
whatever the files hold. skylib's `diff_test` compares instead.

**Applies when.** TS-9 applies: the app shows copy to people.

## TS-15. A message id names its screen, part, name and kind

Messages are declared with react-intl's `defineMessages` beside the code
that shows them. Each carries an explicit `id`, the English
`defaultMessage` and a `description` for the translator, and the type
parameter declares each message's arguments, so a missing argument fails
the type check:

```tsx
const messages = defineMessages<{ title: { name: string } }>({
  title: {
    id: "greeting.page.title.heading",
    defaultMessage: "Hello, {name}!",
    description: "The page's heading, greeting the person by name.",
  },
});
```

The id has at least four dot-separated camelCase segments,
`screen.part.name.kind`: in the example, the greeting screen's page title,
a heading. The first segment is the screen that shows the text, not the
app. The last segment is the component kind the text fills (`button`,
`heading`, `snackbar`, `dialogTitle` and the rest), as the copy rules of
this collection's ux-designer skill list them, where each kind carries
its length and punctuation limits. An id with fewer than four segments
has no kind.

**Why.** The `simple` format keeps the id and the text and drops the
description, so a kind in the id reaches the catalog and every check that
reads it. The id appears at each call site, so a heading whose id ends in
`button` shows in review. A change of kind changes the id and drops the
message's translations; accepted, since the kind's length budget changes
too.

**Rejected.** Generated ids: a content hash changes with every edit of
the text and drops the translations. The kind in the description: the
extraction drops it.

**Applies when.** TS-14 applies.
