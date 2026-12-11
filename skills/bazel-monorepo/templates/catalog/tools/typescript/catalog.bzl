"""An app's message catalog (docs/conventions/typescript.md, TS-14): extraction, write-back and test.

Copy is declared beside the code that shows it with react-intl's
`defineMessages`, each message with an explicit id (TS-15) and its English
text. The English catalog, `en.json` in the app's `lang` package, is what
the FormatJS command line extracts from those declarations in its `simple`
format (id to text, ids sorted), and it is committed:

    load("//tools/typescript:catalog.bzl", "messages_catalog")

    messages_catalog(
        name = "messages",
        srcs = ["//typescript/web", "//typescript/web/greeting"],
        catalog = "en.json",
    )

    bazel run //typescript/web/lang:messages        # rewrite en.json from the sources
    bazel test //typescript/web/lang:messages_test  # en.json is what the sources declare

The extraction runs as a Bazel action over the sources of the ts_library
targets named, so it sees exactly the files those targets own. The test
compares the extraction with the committed file, so a message added,
changed or removed without a rerun fails `bazel test //...` and names the
command that fixes it.

This is a plain macro, unlike the symbolic ones in defs.bzl:
write_source_files globs the package to check that the catalog exists, and
a symbolic macro may not glob.
"""

load("@aspect_bazel_lib//lib:write_source_files.bzl", "write_source_files")
load("@bazel_skylib//rules:diff_test.bzl", "diff_test")
load("@npm//typescript:@formatjs/cli/package_json.bzl", formatjs_bin = "bin")

def messages_catalog(name, srcs, catalog, visibility = None):
    """Declares the extraction, the write-back and the catalog test for one app.

    Args:
        name: The run target that writes the catalog; the test is
            `<name>_test` and the extraction `<name>_extracted`.
        srcs: The ts_library targets whose messages the app shows; the
            extraction reads their sources.
        catalog: The committed English catalog, a file of this package.
        visibility: The visibility of the three targets.
    """
    extracted = name + "_extracted.json"
    formatjs_bin.formatjs(
        name = name + "_extracted",
        srcs = srcs,
        outs = [extracted],
        args = ["extract"] + ["$(rootpaths %s)" % src for src in srcs] + [
            "--format",
            "simple",
            "--extract-source-location",
            "false",
            "--out-file",
            "$(rootpath %s)" % extracted,
        ],
        visibility = visibility,
    )
    write_source_files(
        name = name,
        files = {catalog: ":" + name + "_extracted"},
        # skylib's test below compares instead: as of aspect_bazel_lib
        # 2.22.5, its own diff test's Windows script reads fc's exit status
        # before fc runs, so it passes whatever the two files hold.
        diff_test = False,
        visibility = visibility,
    )
    diff_test(
        name = name + "_test",
        file1 = ":" + name + "_extracted",
        file2 = catalog,
        failure_message = "%s is out of date; run `bazel run //%s:%s` to update it." % (catalog, native.package_name(), name),
        size = "small",
        visibility = visibility,
    )
