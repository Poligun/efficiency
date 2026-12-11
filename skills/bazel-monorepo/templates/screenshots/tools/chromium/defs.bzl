"""The hosts the screenshot suites run on (docs/conventions/typescript.md, TS-13)."""

def chromium_hosts():
    """Constraints for `target_compatible_with`: the hosts a Chromium archive is pinned for.

    On any other host a screenshot_test is incompatible, so
    `bazel test //...` skips it with Bazel's standard note. The archive in
    MODULE.bazel and the aliases in BUILD.bazel are where a host is added.

    Returns:
        A select over the supported hosts: empty where an archive is pinned,
        `@platforms//:incompatible` elsewhere.
    """
    return select({
        Label("//tools/chromium:windows_x64"): [],
        "//conditions:default": ["@platforms//:incompatible"],
    })
