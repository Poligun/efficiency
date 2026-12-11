// The Node side's decisions about a screenshot run
// (docs/conventions/typescript.md, TS-11), apart from the process and the
// filesystem: what the environment screenshot_test sets means, whether an
// update ran in full, and which goldens it left stale. browser_config.ts
// and reporter.ts are the wiring over them.
import path from "node:path";

/** Where an update writes: the source tree and the suite's place in it. */
export interface Update {
  /** The source tree `bazel run` was started in. */
  readonly workspace: string;
  /** The app's package, the Vitest root the goldens' paths start at. */
  readonly app: string;
  /** The suite's package, whose stale goldens a full update removes. */
  readonly suite: string;
}

/** What a run is asked to do, from the environment screenshot_test sets. */
export interface RunSettings {
  /** The browser Bazel put in runfiles; Playwright's own when run by hand. */
  readonly executable: string | undefined;
  /** Bazel's undeclared test outputs, where a failed capture's images go. */
  readonly outputs: string | undefined;
  /** A directory for what nobody reads: Vitest's attachment copies, a diff outside Bazel. */
  readonly scratch: string;
  /** For an update, where the goldens are written. */
  readonly update: Update | undefined;
}

type Env = Readonly<Record<string, string | undefined>>;

/**
 * Reads the run's settings from `env`, with `tmpdir` for scratch when Bazel
 * names no test directory. An update outside `bazel run` is refused:
 * nothing names the tree to write into, and the runfiles are no place for
 * goldens.
 */
export function runSettings(env: Env, tmpdir: string): RunSettings {
  const runfiles = env["JS_BINARY__RUNFILES"];
  const chromium = env["SCREENSHOT_CHROMIUM"];
  return {
    executable:
      runfiles !== undefined && chromium !== undefined
        ? path.resolve(runfiles, chromium)
        : undefined,
    outputs: env["TEST_UNDECLARED_OUTPUTS_DIR"],
    scratch: path.join(env["TEST_TMPDIR"] ?? tmpdir, "screenshots"),
    update: env["SCREENSHOT_UPDATE"] === "1" ? updateOf(env) : undefined,
  };
}

function updateOf(env: Env): Update {
  const workspace = env["BUILD_WORKSPACE_DIRECTORY"];
  const app = env["SCREENSHOT_APP"];
  const suite = env["SCREENSHOT_SUITE"];
  if (workspace === undefined) {
    throw new Error(
      "SCREENSHOT_UPDATE is set outside `bazel run`: nothing names the tree to write into",
    );
  }
  if (app === undefined || suite === undefined) {
    throw new Error(
      "SCREENSHOT_UPDATE needs SCREENSHOT_APP and SCREENSHOT_SUITE, which screenshot_test sets",
    );
  }
  return { workspace, app, suite };
}

/**
 * Refuses an update whose tree is not the source tree that holds the suite:
 * one without the workspace's MODULE.bazel, one without the suite's
 * package, or one inside the runfiles Vitest runs from. The update checks
 * this before it captures or removes anything, so a golden is never written
 * where it would be lost. `exists` is the filesystem's answer for a path.
 */
export function checkUpdateTree(
  {
    workspace,
    suite,
    runfiles,
  }: { workspace: string; suite: string; runfiles: string | undefined },
  exists: (file: string) => boolean,
): void {
  const tree = path.resolve(workspace);
  const refuse = (why: string): never => {
    throw new Error(
      `The screenshot update refuses to write into ${tree}: ${why}`,
    );
  };
  if (!exists(path.join(tree, "MODULE.bazel"))) {
    refuse(
      "it holds no MODULE.bazel, so it is not the workspace `bazel run` was started in",
    );
  }
  if (!exists(path.join(tree, suite))) {
    refuse(`it holds no ${suite}`);
  }
  if (runfiles !== undefined) {
    const inside = path.relative(path.resolve(runfiles), tree);
    if (!inside.startsWith("..") && !path.isAbsolute(inside)) {
      refuse(`it lies inside the runfiles at ${runfiles}`);
    }
  }
}

/** What a finished run reports, as fullRun reads it. */
export interface FinishedRun {
  /** Vitest's verdict on the run. */
  readonly reason: "passed" | "failed" | "interrupted";
  /** A test-name filter the run was given, if any. */
  readonly namePattern: unknown;
  /** The suite files that ran, relative to the workspace. */
  readonly ran: readonly string[];
  /** The suite files in the suite's package, relative to the workspace. */
  readonly suiteFiles: readonly string[];
  /** How many errors the run reported outside any test. */
  readonly errors: number;
}

/**
 * Whether a run captured every state of the suite: it passed, with no error
 * outside the tests, no name filter, and every suite file run. Only such a
 * run knows which goldens are stale; a filtered, failed or interrupted
 * update removes nothing.
 */
export function fullRun({
  reason,
  namePattern,
  ran,
  suiteFiles,
  errors,
}: FinishedRun): boolean {
  const done = new Set(ran);
  return (
    reason === "passed" &&
    errors === 0 &&
    (namePattern === undefined || namePattern === null) &&
    suiteFiles.every((file) => done.has(file))
  );
}

/**
 * The goldens of one platform among `files`, the suite package's files
 * relative to it with `/` separators: every `__screenshots__/<platform>/`
 * at any depth.
 */
export function platformGoldens(
  files: readonly string[],
  platform: string,
): string[] {
  const marker = `__screenshots__/${platform}/`;
  return files.filter(
    (file) =>
      file.endsWith(".png") &&
      (file.startsWith(marker) || file.includes(`/${marker}`)),
  );
}

/** The goldens in `existing` that the run did not capture, so no state of the table names them. */
export function staleGoldens(
  existing: readonly string[],
  captured: ReadonlySet<string>,
): string[] {
  return existing.filter((golden) => !captured.has(golden));
}
