import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { describe, expect, it, onTestFinished } from "vitest";
import type { TestModule, Vitest } from "vitest/node";

import {
  type Files,
  GoldensReporter,
  keepGoldens,
  nodeFiles,
  removeStale,
} from "./reporter";
import type { RunSettings } from "./run";

/** Files in memory, keyed by resolved path. */
function memoryFiles(
  initial: Record<string, string>,
): Files & { readonly all: Map<string, string> } {
  const all = new Map(
    Object.entries(initial).map(([file, text]) => [path.resolve(file), text]),
  );
  return {
    all,
    list: (dir) => {
      const prefix = path.resolve(dir) + path.sep;
      return Promise.resolve(
        [...all.keys()]
          .filter((file) => file.startsWith(prefix))
          .map((file) => file.slice(prefix.length).split(path.sep).join("/")),
      );
    },
    copy: (from, to) => {
      const text = all.get(path.resolve(from));
      if (text === undefined) {
        return Promise.reject(new Error(`no ${from}`));
      }
      all.set(path.resolve(to), text);
      return Promise.resolve();
    },
    remove: (file) => {
      all.delete(path.resolve(file));
      return Promise.resolve();
    },
  };
}

const LAPTOP = "s/__screenshots__/windows/laptop/light/en";

describe("keepGoldens", () => {
  it("copies the golden of each failed capture beside its actual image", async () => {
    const files = memoryFiles({
      [`/root/${LAPTOP}/home.png`]: "golden",
      [`/out/${LAPTOP}/home-actual.png`]: "actual",
      [`/out/${LAPTOP}/home-diff.png`]: "diff",
    });
    await keepGoldens(files, "/out", "/root");
    expect(files.all.get(path.resolve(`/out/${LAPTOP}/home-golden.png`))).toBe(
      "golden",
    );
    expect(files.all.size).toBe(4);
  });

  it("leaves a capture with no golden alone", async () => {
    const files = memoryFiles({ [`/out/${LAPTOP}/new-actual.png`]: "actual" });
    await keepGoldens(files, "/out", "/root");
    expect(files.all.size).toBe(1);
  });
});

describe("removeStale", () => {
  it("removes the platform's goldens no capture resolved, at every depth, and keeps the rest", async () => {
    const kept = path.resolve(
      "/src/s/__screenshots__/windows/laptop/light/en/kept.png",
    );
    const gone = [
      path.resolve("/src/s/__screenshots__/windows/laptop/light/en/gone.png"),
      path.resolve(
        "/src/s/dialogs/__screenshots__/windows/phone/dark/en/gone.png",
      ),
    ];
    const otherHost = path.resolve(
      "/src/s/__screenshots__/macos/laptop/light/en/gone.png",
    );
    const files = memoryFiles(
      Object.fromEntries([kept, ...gone, otherHost].map((file) => [file, ""])),
    );
    const removed = await removeStale(
      files,
      path.resolve("/src/s"),
      "windows",
      new Set([kept]),
    );
    expect(removed.sort()).toEqual([...gone].sort());
    expect([...files.all.keys()].sort()).toEqual([kept, otherHost].sort());
  });
});

describe("GoldensReporter", () => {
  // The app's directory as Vitest runs it, and the source tree an update
  // writes into, with the suite's package inside it.
  const root = path.resolve("/runfiles/typescript/web");
  const suiteDir = path.resolve("/src/typescript/web/screenshots");
  const golden = (name: string) =>
    path.join(suiteDir, `__screenshots__/windows/laptop/light/en/${name}`);
  const suiteFile = path.join(suiteDir, "greeting_screenshots_test.tsx");
  const update = {
    workspace: path.resolve("/src"),
    app: "typescript/web",
    suite: "typescript/web/screenshots",
  };

  /** A Vitest instance as the reporter reads it, recording what it logs. */
  function vitest(testNamePattern?: RegExp): {
    instance: Vitest;
    logs: string[];
  } {
    const logs: string[] = [];
    const instance = {
      config: { root, testNamePattern },
      logger: {
        log: (message: string) => {
          logs.push(message);
        },
      },
    } as unknown as Vitest;
    return { instance, logs };
  }

  /** The suite file as a finished run reports it. */
  const modules = [
    { moduleId: path.join(root, "screenshots/greeting_screenshots_test.tsx") },
  ] as unknown as TestModule[];

  function settings(changes: Partial<RunSettings>): RunSettings {
    return {
      executable: undefined,
      outputs: undefined,
      scratch: "/tmp",
      update: undefined,
      ...changes,
    };
  }

  function sourceTree() {
    return memoryFiles({
      [suiteFile]: "",
      [golden("home.png")]: "",
      [golden("old.png")]: "",
    });
  }

  it("removes the goldens no state captured after a full update", async () => {
    const files = sourceTree();
    const reporter = new GoldensReporter(settings({ update }), "win32", files);
    const { instance, logs } = vitest();
    reporter.onInit(instance);
    reporter.capture(golden("home.png"));
    await reporter.onTestRunEnd(modules, [], "passed");
    expect([...files.all.keys()].sort()).toEqual(
      [suiteFile, golden("home.png")].sort(),
    );
    expect(logs).toEqual([`Removed the stale golden ${golden("old.png")}`]);
  });

  it("removes nothing after a failed or filtered update, and says so", async () => {
    for (const [reason, pattern] of [
      ["failed", undefined],
      ["passed", /laptop/],
    ] as const) {
      const files = sourceTree();
      const reporter = new GoldensReporter(
        settings({ update }),
        "win32",
        files,
      );
      const { instance, logs } = vitest(pattern);
      reporter.onInit(instance);
      reporter.capture(golden("home.png"));
      await reporter.onTestRunEnd(modules, [], reason);
      expect(files.all.size).toBe(3);
      expect(logs).toEqual([
        "Not a full update: goldens no state captured are left in place.",
      ]);
    }
  });

  it("keeps a copy of each failed capture's golden in the outputs of a test run", async () => {
    const files = memoryFiles({
      [path.join(
        root,
        "screenshots/__screenshots__/windows/laptop/light/en/home.png",
      )]: "golden",
      [`/out/screenshots/__screenshots__/windows/laptop/light/en/home-actual.png`]:
        "actual",
    });
    const reporter = new GoldensReporter(
      settings({ outputs: path.resolve("/out") }),
      "win32",
      files,
    );
    reporter.onInit(vitest().instance);
    await reporter.onTestRunEnd(modules, [], "failed");
    expect(
      files.all.get(
        path.resolve(
          "/out/screenshots/__screenshots__/windows/laptop/light/en/home-golden.png",
        ),
      ),
    ).toBe("golden");
  });

  it("does nothing before Vitest has initialised it", async () => {
    const files = sourceTree();
    const reporter = new GoldensReporter(settings({ update }), "win32", files);
    await reporter.onTestRunEnd(modules, [], "passed");
    expect(files.all.size).toBe(3);
  });
});

describe("nodeFiles", () => {
  it("lists, copies and removes on a real directory, and lists a missing one as empty", async () => {
    const dir = await mkdtemp(path.join(os.tmpdir(), "screenshots-files-"));
    onTestFinished(() => rm(dir, { recursive: true, force: true }));
    await mkdir(path.join(dir, "laptop"));
    await writeFile(path.join(dir, "laptop", "a.png"), "a");
    const files = nodeFiles();
    expect(await files.list(dir)).toEqual(["laptop/a.png"]);
    await files.copy(
      path.join(dir, "laptop", "a.png"),
      path.join(dir, "b.png"),
    );
    expect(await readFile(path.join(dir, "b.png"), "utf8")).toBe("a");
    await files.remove(path.join(dir, "laptop", "a.png"));
    expect(await files.list(dir)).toEqual(["b.png"]);
    expect(await files.list(path.join(dir, "missing"))).toEqual([]);
  });
});
