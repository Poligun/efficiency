import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  checkUpdateTree,
  fullRun,
  platformGoldens,
  runSettings,
  staleGoldens,
} from "./run";

describe("runSettings", () => {
  it("reads what the screenshot test sets", () => {
    expect(
      runSettings(
        {
          JS_BINARY__RUNFILES: "/runfiles",
          SCREENSHOT_CHROMIUM: "chromium/chrome-headless-shell.exe",
          TEST_UNDECLARED_OUTPUTS_DIR: "/outputs",
          TEST_TMPDIR: "/test-tmp",
        },
        "/tmp",
      ),
    ).toEqual({
      executable: path.resolve(
        "/runfiles",
        "chromium/chrome-headless-shell.exe",
      ),
      outputs: "/outputs",
      scratch: path.join("/test-tmp", "screenshots"),
      update: undefined,
    });
  });

  it("falls back to Playwright's browser and the system's temporary directory by hand", () => {
    expect(runSettings({}, "/tmp")).toEqual({
      executable: undefined,
      outputs: undefined,
      scratch: path.join("/tmp", "screenshots"),
      update: undefined,
    });
  });

  it("writes an update into the tree `bazel run` names", () => {
    expect(
      runSettings(
        {
          SCREENSHOT_UPDATE: "1",
          BUILD_WORKSPACE_DIRECTORY: "/src",
          SCREENSHOT_APP: "typescript/web",
          SCREENSHOT_SUITE: "typescript/web/screenshots",
        },
        "/tmp",
      ).update,
    ).toEqual({
      workspace: "/src",
      app: "typescript/web",
      suite: "typescript/web/screenshots",
    });
  });

  it("refuses an update outside `bazel run` or without its packages", () => {
    expect(() => runSettings({ SCREENSHOT_UPDATE: "1" }, "/tmp")).toThrow(
      /outside `bazel run`/,
    );
    expect(() =>
      runSettings(
        { SCREENSHOT_UPDATE: "1", BUILD_WORKSPACE_DIRECTORY: "/src" },
        "/tmp",
      ),
    ).toThrow(/SCREENSHOT_APP and SCREENSHOT_SUITE/);
  });
});

describe("fullRun", () => {
  const full = {
    reason: "passed",
    namePattern: undefined,
    ran: ["s/a_screenshots_test.tsx"],
    suiteFiles: ["s/a_screenshots_test.tsx"],
    errors: 0,
  } as const;

  it("holds for a passing run of every suite file", () => {
    expect(fullRun(full)).toBe(true);
  });

  it("fails for a failed or interrupted run, a name filter, a file left out or an error outside the tests", () => {
    expect(fullRun({ ...full, reason: "failed" })).toBe(false);
    expect(fullRun({ ...full, reason: "interrupted" })).toBe(false);
    expect(fullRun({ ...full, namePattern: /laptop/ })).toBe(false);
    expect(
      fullRun({
        ...full,
        suiteFiles: [...full.suiteFiles, "s/b_screenshots_test.tsx"],
      }),
    ).toBe(false);
    expect(fullRun({ ...full, errors: 1 })).toBe(false);
  });
});

describe("platformGoldens", () => {
  it("picks one platform's goldens at every depth of the suite package", () => {
    expect(
      platformGoldens(
        [
          "__screenshots__/windows/laptop/light/en/a.png",
          "dialogs/__screenshots__/windows/phone/dark/en/b.png",
          "__screenshots__/macos/laptop/light/en/a.png",
          "__screenshots__/windows/notes.txt",
          "greeting_screenshots_test.tsx",
          "my__screenshots__/windows/laptop/light/en/c.png",
        ],
        "windows",
      ),
    ).toEqual([
      "__screenshots__/windows/laptop/light/en/a.png",
      "dialogs/__screenshots__/windows/phone/dark/en/b.png",
    ]);
  });
});

describe("staleGoldens", () => {
  it("names the goldens no capture resolved", () => {
    expect(
      staleGoldens(["/g/a.png", "/g/b.png"], new Set(["/g/a.png"])),
    ).toEqual(["/g/b.png"]);
  });
});

describe("checkUpdateTree", () => {
  const tree = new Set([
    path.resolve("/src", "MODULE.bazel"),
    path.resolve("/src", "s"),
  ]);
  const exists = (file: string) => tree.has(file);

  it("accepts the source tree that holds the suite", () => {
    expect(() => {
      checkUpdateTree(
        { workspace: "/src", suite: "s", runfiles: "/out/update.runfiles" },
        exists,
      );
    }).not.toThrow();
  });

  it("refuses a tree without the workspace root or the suite", () => {
    expect(() => {
      checkUpdateTree(
        { workspace: "/elsewhere", suite: "s", runfiles: undefined },
        exists,
      );
    }).toThrow(/MODULE\.bazel/);
    expect(() => {
      checkUpdateTree(
        { workspace: "/src", suite: "other", runfiles: undefined },
        exists,
      );
    }).toThrow(/other/);
  });

  it("refuses a tree inside the runfiles, where a golden would be lost", () => {
    const main = "/out/update.runfiles/_main";
    const inRunfiles = new Set([
      path.resolve(main, "MODULE.bazel"),
      path.resolve(main, "s"),
    ]);
    expect(() => {
      checkUpdateTree(
        { workspace: main, suite: "s", runfiles: "/out/update.runfiles" },
        (file) => inRunfiles.has(file),
      );
    }).toThrow(/inside the runfiles/);
  });
});
