// The Node side of a screenshot run around the tests
// (docs/conventions/typescript.md, TS-11), as a Vitest reporter. After a
// failed comparison, each golden is copied beside its actual image and diff
// in Bazel's undeclared outputs, so the three can be read together. After an
// update that captured every state, the host's goldens that no state
// captured are removed. The decisions are run.ts's; the filesystem is the
// Files seam.
import { copyFile, readdir, rm } from "node:fs/promises";
import path from "node:path";

import type { Reporter, TestModule, Vitest } from "vitest/node";

import { keptGolden, platformDirectory } from "./goldens";
import {
  type RunSettings,
  fullRun,
  platformGoldens,
  staleGoldens,
} from "./run";

/** The filesystem as the reporter uses it. */
export interface Files {
  /** Every file under `dir`, relative to it with `/` separators; none when `dir` is missing. */
  list(dir: string): Promise<string[]>;
  copy(from: string, to: string): Promise<void>;
  remove(file: string): Promise<void>;
}

/** Files over Node's filesystem. */
export function nodeFiles(): Files {
  return {
    list: async (dir) => {
      const entries = await readdir(dir, {
        recursive: true,
        withFileTypes: true,
      }).catch(() => []);
      return entries
        .filter((entry) => entry.isFile())
        .map((entry) =>
          path
            .relative(dir, path.join(entry.parentPath, entry.name))
            .split(path.sep)
            .join("/"),
        );
    },
    copy: (from, to) => copyFile(from, to),
    remove: (file) => rm(file, { force: true }),
  };
}

/** Copies the golden of each failed capture under `outputs` beside it, from the tree at `root`. */
export async function keepGoldens(
  files: Files,
  outputs: string,
  root: string,
): Promise<void> {
  for (const file of await files.list(outputs)) {
    const kept = keptGolden(file);
    if (kept !== null) {
      // A missing golden has nothing to keep; its capture is there already.
      await files
        .copy(path.join(root, kept.golden), path.join(outputs, kept.copy))
        .catch(() => undefined);
    }
  }
}

/**
 * Removes the `platform` goldens anywhere under the suite package `dir`
 * that are not in `captured` (absolute paths); returns what it removed.
 */
export async function removeStale(
  files: Files,
  dir: string,
  platform: string,
  captured: ReadonlySet<string>,
): Promise<string[]> {
  const existing = platformGoldens(await files.list(dir), platform).map(
    (file) => path.join(dir, file),
  );
  const stale = staleGoldens(existing, captured);
  for (const golden of stale) {
    await files.remove(golden);
  }
  return stale;
}

const SUITE_FILE = "_screenshots_test.tsx";

/** The reporter the browser project installs; `capture` records each golden a run resolves. */
export class GoldensReporter implements Reporter {
  private readonly captured = new Set<string>();
  private vitest: Vitest | undefined;

  constructor(
    private readonly settings: RunSettings,
    private readonly platform: string,
    private readonly files: Files,
  ) {}

  /** Records the golden of one capture and returns its path. */
  capture(golden: string): string {
    this.captured.add(path.resolve(golden));
    return golden;
  }

  onInit(vitest: Vitest): void {
    this.vitest = vitest;
  }

  async onTestRunEnd(
    modules: readonly TestModule[],
    errors: readonly unknown[],
    reason: "passed" | "failed" | "interrupted",
  ): Promise<void> {
    const vitest = this.vitest;
    if (vitest === undefined) {
      return;
    }
    const { outputs, update } = this.settings;
    const root = vitest.config.root;
    if (outputs !== undefined) {
      await keepGoldens(this.files, outputs, root);
    }
    if (update === undefined) {
      return;
    }
    const inWorkspace = (file: string) =>
      path.posix.join(
        update.app,
        path.relative(root, file).split(path.sep).join("/"),
      );
    const suiteDir = path.join(update.workspace, update.suite);
    const full = fullRun({
      reason,
      namePattern: vitest.config.testNamePattern,
      ran: modules.map((module) => inWorkspace(module.moduleId)),
      suiteFiles: (await this.files.list(suiteDir))
        .filter((file) => file.endsWith(SUITE_FILE))
        .map((file) => `${update.suite}/${file}`),
      errors: errors.length,
    });
    if (!full) {
      vitest.logger.log(
        "Not a full update: goldens no state captured are left in place.",
      );
      return;
    }
    const platform = platformDirectory(this.platform);
    for (const golden of await removeStale(
      this.files,
      suiteDir,
      platform,
      this.captured,
    )) {
      vitest.logger.log(`Removed the stale golden ${golden}`);
    }
  }
}
