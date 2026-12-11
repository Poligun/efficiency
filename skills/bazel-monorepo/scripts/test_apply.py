#!/usr/bin/env python3
"""Tests for apply.py, build_index.py and scrub_check.py.

The contract: the renderer resolves nested and negated conditions and
substitutes only the known placeholders; feature directories apply only
when every feature in their name is selected; an apply into an empty
directory writes every file with no marker left behind and refuses to
overwrite without --force; the convention documents are filtered by
feature; the rule index is current; and the package is free of forbidden
terms.

Run:  python3 test_apply.py   (stdlib only)
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import apply  # noqa: E402
import build_index  # noqa: E402
import scrub_check  # noqa: E402

VALUES = {"name": "demo", "ENV_PREFIX": "DEMO", "main_branch": "main", "date": "2026-01-01"}

# The SHA-256 of every file a TypeScript-only apply writes, taken from the
# templates before the screenshot and catalog features joined. The three
# manifests carry the features' packages (one lockfile serves every
# combination) and the convention documents describe the features, so
# those are left out. A deliberate change to a TypeScript template rewrites
# the pin with `python test_apply.py --repin`.
PIN = os.path.join(HERE, "testdata", "typescript_only.sha256")
UNPINNED = {"typescript/package.json", "typescript/pnpm-lock.yaml", "typescript/knip.jsonc"}


def typescript_only_digests() -> dict[str, str]:
    """Path to SHA-256 for the files of a TypeScript-only apply the pin covers."""
    digests = {}
    for relative, content, _ in apply.render_all({"typescript"}, VALUES):
        relative = relative.replace(os.sep, "/")
        if relative in UNPINNED or relative.startswith("docs/conventions/"):
            continue
        digests[relative] = hashlib.sha256(content).hexdigest()
    return digests


def write_pin() -> None:
    os.makedirs(os.path.dirname(PIN), exist_ok=True)
    with open(PIN, "w", encoding="utf-8", newline="\n") as handle:
        for relative, digest in sorted(typescript_only_digests().items()):
            handle.write(f"{digest}  {relative}\n")


class RenderTest(unittest.TestCase):
    def test_keeps_a_block_whose_features_are_selected(self) -> None:
        text = "a\n{{#if rust}}\nb\n{{/if}}\nc\n"
        self.assertEqual(apply.render(text, {"rust"}, VALUES), "a\nb\nc\n")
        self.assertEqual(apply.render(text, set(), VALUES), "a\nc\n")

    def test_requires_every_feature_in_a_compound_condition(self) -> None:
        text = "{{#if proto rust}}\nx\n{{/if}}\n"
        self.assertEqual(apply.render(text, {"proto", "rust"}, VALUES), "x\n")
        self.assertEqual(apply.render(text, {"proto"}, VALUES), "")

    def test_negation_and_nesting(self) -> None:
        text = "{{#if !rust}}\nno-rust\n{{#if typescript}}\nts\n{{/if}}\n{{/if}}\n"
        self.assertEqual(apply.render(text, {"typescript"}, VALUES), "no-rust\nts\n")
        self.assertEqual(apply.render(text, {"rust", "typescript"}, VALUES), "")
        self.assertEqual(apply.render(text, set(), VALUES), "no-rust\n")

    def test_substitutes_known_placeholders_and_leaves_others(self) -> None:
        text = "{{name}} {{ENV_PREFIX}} {{languages}}"
        self.assertEqual(apply.render(text, set(), VALUES), "demo DEMO {{languages}}")

    def test_rejects_unbalanced_blocks_and_unknown_features(self) -> None:
        with self.assertRaises(apply.ApplyError):
            apply.render("{{#if rust}}\n", set(), VALUES)
        with self.assertRaises(apply.ApplyError):
            apply.render("{{/if}}\n", set(), VALUES)
        with self.assertRaises(apply.ApplyError):
            apply.render("{{#if cobol}}\n{{/if}}\n", set(), VALUES)


class PlanTest(unittest.TestCase):
    def test_core_alone_excludes_language_directories(self) -> None:
        dirs = apply.feature_dirs(set())
        self.assertEqual(dirs, ["core"])

    def test_compound_directory_needs_both_features(self) -> None:
        self.assertNotIn("proto+rust", apply.feature_dirs({"proto"}))
        self.assertIn("proto+rust", apply.feature_dirs({"proto", "rust"}))
        self.assertEqual(apply.feature_dirs({"proto", "rust"})[0], "core")

    def test_conventions_follow_features(self) -> None:
        self.assertNotIn("rust.md", apply.conventions(set()))
        self.assertIn("rust.md", apply.conventions({"rust"}))
        self.assertIn("layout.md", apply.conventions(set()))


class ApplyTest(unittest.TestCase):
    def test_full_apply_leaves_no_markers_and_refuses_overwrite(self) -> None:
        selected = set(apply.FEATURES)
        with tempfile.TemporaryDirectory() as target:
            actions = apply.apply(target, selected, VALUES, force=False, dry_run=False)
            self.assertTrue(all(action.startswith("write") for action in actions))
            written = []
            for root, _, names in os.walk(target):
                for name in names:
                    written.append(os.path.join(root, name))
            self.assertGreater(len(written), 80)
            for path in written:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    body = handle.read()
                self.assertNotIn("{{#if", body, path)
                self.assertNotIn("{{/if}}", body, path)
                self.assertNotIn("{{name}}", body, path)
            self.assertTrue(os.access(os.path.join(target, "githooks", "pre-push"), os.X_OK))
            self.assertTrue(os.path.exists(os.path.join(target, "docs", "conventions", "rust.md")))
            with self.assertRaises(apply.ApplyError):
                apply.apply(target, selected, VALUES, force=False, dry_run=False)
            again = apply.apply(target, selected, VALUES, force=True, dry_run=False)
            self.assertTrue(all(action.startswith("replace") for action in again))

    def test_core_only_apply_has_no_language_trees(self) -> None:
        with tempfile.TemporaryDirectory() as target:
            apply.apply(target, set(), VALUES, force=False, dry_run=False)
            self.assertFalse(os.path.exists(os.path.join(target, "rust")))
            self.assertFalse(os.path.exists(os.path.join(target, "typescript")))
            self.assertFalse(os.path.exists(os.path.join(target, "docs", "conventions", "rust.md")))
            with open(os.path.join(target, "BUILD.bazel"), encoding="utf-8") as handle:
                self.assertNotIn("rustfmt", handle.read())
            with open(os.path.join(target, ".bazelrc"), encoding="utf-8") as handle:
                self.assertIn("instrumentation_filter=//python[/:]\n", handle.read())
            with open(os.path.join(target, "uv.lock"), encoding="utf-8") as handle:
                self.assertIn('name = "demo"', handle.read())

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as target:
            apply.apply(target, set(), VALUES, force=False, dry_run=True)
            self.assertEqual(os.listdir(target), [])


def read(target: str, *parts: str) -> str:
    with open(os.path.join(target, *parts), encoding="utf-8") as handle:
        return handle.read()


def applied(selected: set[str]) -> tempfile.TemporaryDirectory:
    """A temporary directory holding a fresh apply of `selected`."""
    target = tempfile.TemporaryDirectory()
    apply.apply(target.name, selected, VALUES, force=False, dry_run=False)
    return target


class TypeScriptFeatureTest(unittest.TestCase):
    """The screenshot suite and the message catalog, alone, together and with the rest."""

    SCREENSHOT_FILES = (
        ("tools", "chromium", "BUILD.bazel"),
        ("tools", "chromium", "defs.bzl"),
        ("typescript", "screenshots", "screenshots.tsx"),
        ("typescript", "screenshots", "browser_config.ts"),
        ("typescript", "screenshots", "goldens.ts"),
        ("typescript", "screenshots", "sizes", "sizes.ts"),
        ("typescript", "web", "vitest.browser.config.ts"),
        ("typescript", "web", "screenshots", "greeting_states.tsx"),
        ("typescript", "web", "screenshots", "greeting_screenshots_test.tsx"),
    )
    CATALOG_FILES = (
        ("tools", "typescript", "catalog.bzl"),
        ("typescript", "web", "lang", "en.json"),
        ("typescript", "web", "lang", "lang.tsx"),
        ("typescript", "web", "lang", "BUILD.bazel"),
    )

    def test_each_needs_typescript(self) -> None:
        self.assertIn("--typescript", apply.feature_error({"screenshots"}) or "")
        self.assertIn("--typescript", apply.feature_error({"catalog", "rust"}) or "")
        self.assertIsNone(apply.feature_error({"typescript", "screenshots", "catalog"}))
        self.assertIn("--proto", apply.feature_error({"proto"}) or "")
        self.assertEqual(apply.main(["--target", "unused", "--name", "n", "--env-prefix", "N", "--catalog"]), 1)

    def test_typescript_alone_renders_as_before_the_features(self) -> None:
        with open(PIN, encoding="utf-8") as handle:
            pinned = dict(reversed(line.split()) for line in handle if line.strip())
        self.assertEqual(typescript_only_digests(), pinned)

    def test_feature_directories_follow_selection(self) -> None:
        self.assertNotIn("screenshots", apply.feature_dirs({"typescript"}))
        self.assertNotIn("catalog", apply.feature_dirs({"typescript"}))
        self.assertIn("screenshots", apply.feature_dirs({"typescript", "screenshots"}))
        self.assertIn("catalog", apply.feature_dirs({"typescript", "catalog"}))

    def test_typescript_alone_carries_neither_feature(self) -> None:
        with applied({"typescript"}) as target:
            for parts in self.SCREENSHOT_FILES + self.CATALOG_FILES:
                self.assertFalse(os.path.exists(os.path.join(target, *parts)), parts)
            defs = read(target, "tools", "typescript", "defs.bzl")
            self.assertNotIn("screenshot_test", defs)
            self.assertNotIn("_js_binary", defs)
            module = read(target, "MODULE.bazel")
            self.assertNotIn("chromium_headless_shell_win64", module)
            self.assertNotIn("bazel_skylib", module)
            self.assertNotIn("--enable_runfiles", read(target, ".bazelrc"))
            greeting = read(target, "typescript", "web", "greeting", "greeting.tsx")
            self.assertIn("return `Hello, ${trimmed}!`;", greeting)
            self.assertNotIn("react-intl", greeting)
            # The one lockfile serves every combination, so the packages are
            # in the manifest and knip is told they are unused.
            manifest = read(target, "typescript", "package.json")
            for package in ("@vitest/browser-playwright", "playwright", "react-intl", "@formatjs/cli"):
                self.assertIn(f'"{package}"', manifest)
            knip = read(target, "typescript", "knip.jsonc")
            self.assertIn('"react-intl"', knip)
            self.assertIn('"@vitest/browser-playwright"', knip)

    def test_screenshots_lay_the_suite_and_wire_it(self) -> None:
        with applied({"typescript", "screenshots"}) as target:
            for parts in self.SCREENSHOT_FILES:
                self.assertTrue(os.path.exists(os.path.join(target, *parts)), parts)
            for parts in self.CATALOG_FILES:
                self.assertFalse(os.path.exists(os.path.join(target, *parts)), parts)
            defs = read(target, "tools", "typescript", "defs.bzl")
            self.assertIn("screenshot_test = macro(", defs)
            self.assertIn('load("//tools/chromium:defs.bzl", "chromium_hosts")', defs)
            self.assertIn('name = name + "_update"', defs)
            module = read(target, "MODULE.bazel")
            self.assertIn('name = "chromium_headless_shell_win64"', module)
            self.assertIn("sha256 = ", module)
            self.assertIn("159.0.8154.6", module)
            bazelrc = read(target, ".bazelrc")
            self.assertIn("build:windows --enable_runfiles\n", bazelrc)
            self.assertIn("test --nozip_undeclared_test_outputs\n", bazelrc)
            web = read(target, "typescript", "web", "BUILD.bazel")
            self.assertIn('name = "vitest_browser_config"', web)
            self.assertNotIn("//typescript/web/lang", web)
            suite = read(target, "typescript", "web", "screenshots", "BUILD.bazel")
            self.assertIn("screenshot_test(", suite)
            self.assertIn('"__screenshots__/**"', suite)
            self.assertIn("exclude: [...configDefaults.exclude", read(target, "typescript", "web", "vite.config.ts"))
            states = read(target, "typescript", "web", "screenshots", "greeting_states.tsx")
            self.assertIn("export const SURFACE: Surface", states)
            self.assertNotIn("Localized", states)
            goldens = read(target, "typescript", "screenshots", "goldens.ts")
            self.assertIn("return `${formFactor}/${scheme}/${locale}/${state}`;", goldens)
            knip = read(target, "typescript", "knip.jsonc")
            self.assertIn('"web/vitest.browser.config.ts"', knip)
            self.assertNotIn('"@vitest/browser-playwright"', knip)

    def test_catalog_lays_the_macro_and_converts_the_example(self) -> None:
        with applied({"typescript", "catalog"}) as target:
            for parts in self.CATALOG_FILES:
                self.assertTrue(os.path.exists(os.path.join(target, *parts)), parts)
            for parts in self.SCREENSHOT_FILES:
                self.assertFalse(os.path.exists(os.path.join(target, *parts)), parts)
            catalog = read(target, "tools", "typescript", "catalog.bzl")
            self.assertIn("def messages_catalog(", catalog)
            self.assertIn("write_source_files(", catalog)
            self.assertIn("diff_test(", catalog)
            module = read(target, "MODULE.bazel")
            self.assertIn('bazel_dep(name = "bazel_skylib", version = "1.9.2")', module)
            self.assertNotIn("chromium_headless_shell_win64", module)
            greeting = read(target, "typescript", "web", "greeting", "greeting.tsx")
            self.assertIn('id: "greeting.page.title.heading"', greeting)
            self.assertIn("defineMessages<{ title: { name: string } }>", greeting)
            self.assertNotIn("Hello, ${", greeting)
            # The committed catalog is what the extraction writes for the
            # example: one message, ids sorted, two-space JSON.
            self.assertEqual(
                read(target, "typescript", "web", "lang", "en.json"),
                '{\n  "greeting.page.title.heading": "Hello, {name}!"\n}\n',
            )
            self.assertIn('name = "messages"', read(target, "typescript", "web", "lang", "BUILD.bazel"))
            self.assertIn('"//typescript/web/lang"', read(target, "typescript", "web", "BUILD.bazel"))
            self.assertIn("<Localized locale=\"en\">", read(target, "typescript", "web", "main.tsx"))
            self.assertNotIn('"react-intl"', read(target, "typescript", "knip.jsonc"))

    def test_every_feature_together_is_clean(self) -> None:
        with applied(set(apply.FEATURES)) as target:
            for parts in self.SCREENSHOT_FILES + self.CATALOG_FILES:
                self.assertTrue(os.path.exists(os.path.join(target, *parts)), parts)
            states = read(target, "typescript", "web", "screenshots", "greeting_states.tsx")
            self.assertIn('import { Localized } from "../lang/lang";', states)
            self.assertIn('"//typescript/web/lang"', read(target, "typescript", "web", "screenshots", "BUILD.bazel"))
            agents = read(target, "AGENTS.md")
            self.assertIn("screenshots_update", agents)
            self.assertIn("//typescript/web/lang:messages", agents)
            # The rest of the module is untouched by the two features.
            module = read(target, "MODULE.bazel")
            self.assertIn('bazel_dep(name = "rules_rust"', module)
            self.assertIn('bazel_dep(name = "aspect_rules_js", version = "3.4.1")', module)
            self.assertEqual(scrub_check.scan(target, []), [])


class PreflightTest(unittest.TestCase):
    def test_collision_leaves_the_target_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as target:
            with open(os.path.join(target, "AGENTS.md"), "w", encoding="utf-8") as handle:
                handle.write("mine\n")
            with self.assertRaises(apply.ApplyError) as refused:
                apply.apply(target, set(), VALUES, force=False, dry_run=False)
            self.assertIn("AGENTS.md", str(refused.exception))
            self.assertEqual(os.listdir(target), ["AGENTS.md"])

    def test_main_branch_is_validated(self) -> None:
        with self.assertRaises(SystemExit):
            apply.parse_args(["--target", "t", "--name", "n", "--env-prefix", "N", "--main-branch", 'a"b'])
        args = apply.parse_args(["--target", "t", "--name", "n", "--env-prefix", "N", "--main-branch", "release/1.0"])
        self.assertEqual(args.main_branch, "release/1.0")


class ScrubTest(unittest.TestCase):
    def test_explicit_missing_list_is_an_error(self) -> None:
        with self.assertRaises(scrub_check.MissingTerms):
            scrub_check.terms_file("/nonexistent/terms.txt")
        with self.assertRaises(scrub_check.MissingTerms):
            scrub_check.terms_file(None, "/nonexistent/terms.txt")

    def test_home_paths_of_every_shape_are_caught(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            # Built from parts so this file's own source does not carry a path
            # the check would flag.
            lines = [
                "a " + "/".join(["", "home", "dev42", "x"]),
                "b " + "/".join(["", "Users", "j.doe-x", "y"]),
                "c " + "\\".join(["C:", "Users", "dev", "z"]),
                "d " + "/".join(["", "home", ""]),
            ]
            with open(os.path.join(root, "note.md"), "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            hits = scrub_check.scan(root, [])
            self.assertEqual([hit[1] for hit in hits], [1, 2, 3])

    def test_private_terms_are_found_in_any_file_including_the_checker(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "x.md"), "w", encoding="utf-8") as handle:
                handle.write("the Zebraquux project\n")
            self.assertEqual([hit[2] for hit in scrub_check.scan(root, ["zebraquux"])], ["Zebraquux"])
        own = os.path.basename(scrub_check.__file__)
        self.assertTrue(
            any(hit[0] == own for hit in scrub_check.scan(os.path.dirname(scrub_check.__file__), ["absolute home path"])),
        )


class IndexTest(unittest.TestCase):
    def test_slugs_match_a_markdown_renderer(self) -> None:
        self.assertEqual(build_index.slug("BZ-4. Language rules are loaded from the repository's wrappers"),
                         "bz-4-language-rules-are-loaded-from-the-repositorys-wrappers")
        self.assertEqual(build_index.slug("AG-1. `AGENTS.md` is the one rules file"), "ag-1-agentsmd-is-the-one-rules-file")
        self.assertEqual(build_index.slug("GA-1. `bazel build //...` and `bazel test //...` are the gate"),
                         "ga-1-bazel-build--and-bazel-test--are-the-gate")


class PackageTest(unittest.TestCase):
    def test_rule_index_is_current(self) -> None:
        with open(build_index.INDEX, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), build_index.render())

    def test_package_is_scrubbed(self) -> None:
        terms = scrub_check.load_terms(scrub_check.terms_file(None))
        self.assertEqual(scrub_check.scan(scrub_check.PACKAGE, terms), [])


if __name__ == "__main__":
    if "--repin" in sys.argv:
        write_pin()
        print(f"wrote {PIN}")
    else:
        unittest.main()
