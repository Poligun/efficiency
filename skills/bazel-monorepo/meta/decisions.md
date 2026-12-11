# bazel-monorepo: decision log

Dated entries, newest last. Each records a choice about the package
itself, not about the conventions it carries; those live in `references/`
with their own rationale.

## 2026-10-15: one skill with apply, assess and consult modes

Considered two skills (a setup skill and an assess skill, the pm-setup
and project-manager split). Rejected: the two modes read the same corpus
and the assess checklist is the apply order reversed, so a split would
duplicate the routing table and let the two drift. The tech-writing
skill's two-mode shape is the precedent.

## 2026-10-15: apply is a script, not a procedure

The first draft had the agent copy templates by hand from a manifest.
Rejected on the package's own automation rule: deterministic work is a
program. `apply.py` with `{{#if}}` blocks replaced a "parts" scheme
(language-specific fragments concatenated in order) because a whole file
with conditional sections reads as the file it produces, and a fragment
does not.

## 2026-10-15: references are copied into the target

The alternative was to point the target's `AGENTS.md` at the skill. The
target must stand alone: a later agent session there may not have the
skill installed, and the user asked for the rationale to travel. The cost
is a copy that can drift from the package; accepted, with no sync
obligation in either direction, as pm-setup does with its templates.

## 2026-10-15: Python is part of the core

The source repository's Python arrived for the coverage gate before it
had a Python program, and its conventions came later. Here the coverage
gate, the process seam and the mypy runner are Python programs under the
conventions from the start, so the Python layout is not optional. The
interview tells the user rather than asking.

## 2026-10-15: the Python binary wrapper gains an `args` attribute

The source wrapper had none; the coverage gate there lived outside the
wrappers. Here the gate is a `py_binary` under the wrappers, and its
threshold and compare branch are fixed arguments of the target. A
one-attribute addition, `configurable = False` like the rest.

## 2026-10-15: lockfiles ship with the templates

`uv.lock` and `pnpm-lock.yaml` for the pinned manifests are templates
rather than generated at bootstrap, because rules_js refuses a missing
pnpm lockfile at module resolution and a bootstrap that needs a
two-phase `MODULE.bazel` is a trap. The regeneration commands are in
dependencies.md for when a manifest changes.

## 2026-10-15: fresh examples only

Per the user's instruction: no example is lifted or distilled from the
source repository, with the exception of infrastructure code (wrappers,
lint wiring, the Vitest launcher, the Prettier check, the mypy runner,
the process seam), which carries no domain. The `hello` programs and the
`greeting` proto were written for the package.

## 2026-10-15: the C toolchain and a rules_go pin are part of the core

Found by the core-only acceptance run on a host with no system compiler.
Without Rust, nothing registered a C toolchain, and the format entry
point's launcher (rules_multirun) failed to resolve one; and the
transitive rules_go that rules_lint's format runner pulls in predates
Bazel 9's removal of the native CcInfo symbol, which the proto feature's
protobuf dependency had been lifting by accident. The LLVM toolchain
block moved from the Rust feature into the core, and `rules_go` is
pinned at the root with a comment saying why. Both keep the promise that
a fresh Linux machine needs only Bazel.

## 2026-12-10: the screenshot suite and the message catalog are optional TypeScript features

Provenance: scarlet built both first (its screenshot-test decision
record, the FormatJS amendment of its TypeScript record, and
`tools/typescript/i18n.bzl`), and instaload ported them; this package
takes instaload's port at its main branch, commit 48a36fc, which keeps
each state table in a `.states.tsx` file of its own and the form factors
in a `sizes/` package. Only the tooling is taken. The example surface,
its states and its one message were written for this package, and the
design checks that instaload runs inside its suites are left out
(IMPROVEMENTS.md).

The choices about the package itself:

- **Two features, each needing `--typescript`.** `--screenshots` and
  `--catalog` are selected the way `--proto` is, and apply.py exits with
  an error when either is selected without TypeScript. Their files live in the `screenshots/` and
  `catalog/` template directories; where they change a TypeScript
  template (the example screen, the app's BUILD file, the Vite config,
  knip's configuration), a conditional block carries the change, and a
  TypeScript-only apply renders those files exactly as before.
- **The npm packages of both features ship in every TypeScript
  manifest.** One `pnpm-lock.yaml` serves every feature combination, as
  the protobuf packages already do. A lockfile per combination would be
  four large files to keep in step. rules_js fetches a package only when
  a target depends on it, so an unused entry costs lock lines and nothing
  at build time; knip is told to ignore the unused ones.
- **The golden layout is `__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png`.**
  The source's decision record puts the scheme and the locale in the
  file name; the owner directed on 2026-12-10 that they be directories, so
  every combination of a state has the same file name (typescript.md
  TS-12).
- **`screenshot_test` is one symbolic macro in defs.bzl that also yields
  the update target**, `<name>_update`. The source has two plain macros,
  so the update target can carry a short name; here one declaration keeps
  the suite's files and dependencies in one place, and the macro shares
  the type check and the lint tests with `ts_test`. The run reuses the
  Vitest launcher, whose `--config` option takes the app's second Vite
  project, so each app owns a `vitest.browser.config.ts` that applies the
  shared `screenshotConfig` to its own Vite config, where the source has
  one browser project at the repository root.
- **`messages_catalog` is a plain macro in its own file**, because
  `write_source_files` globs its package and a symbolic macro may not.
  The extraction reads the sources of `ts_library` targets, which carry
  the sources themselves; the source reads emitted JavaScript, which this
  package's declaration-only type check does not produce.
- **Windows x64 is the suite's only host.** The source's contract makes
  the Windows set the gating one, keeps macOS goldens committed but never
  gating, and runs no suite under WSL; the source pins only the Windows
  archive, with its digest. Windows x64 lies outside the hosts the rest of
  the package supports (bazel.md BZ-3), so the `.bazelrc` gains
  `build:windows --enable_runfiles` for the rules_js launcher, and Linux
  and macOS skip the suite. Archives for them are an improvement item.
- **No Vite patch.** The source patches Vite 8.2.2 so its port probe
  stays off the wildcard addresses, which on Windows trigger a firewall
  prompt. Vite 7.3.6, which this package pins, binds the configured host
  with no probe, so the patch has nothing to change; DE-3's Vite 8 row
  carries the obligation.
- **Pins as of 2026-12-10.** Playwright 1.65.2 and the headless shell
  159.0.8154.6, react-intl 12.2.3, @formatjs/cli 6.23.3 and bazel_skylib
  1.9.2 are the versions instaload pins at commits d3d8502 and 48a36fc,
  which agree. @vitest/browser-playwright follows this package's Vitest,
  5.0.2, rather than the source's 4.1.11, and rules_js stays at this
  package's 3.4.1 rather than the source's 3.4.0.
