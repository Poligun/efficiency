// The browser project a screenshot suite runs under
// (docs/conventions/typescript.md, TS-11): Vitest's browser mode over the
// Chromium headless shell Bazel pins, driven by Playwright, on top of an
// app's own Vite config. An app's vitest.browser.config.ts is this function
// applied to its vite.config.ts; everything that makes a capture the same on
// every run is here, once.
//
// The environment screenshot_test sets (tools/typescript/defs.bzl) reaches
// run.ts: the browser's runfiles path, the app's and the suite's packages,
// and for the update target the source tree `bazel run` names. A golden is
// compared exactly; on a mismatch the actual image, the diff and a copy of
// the golden land under Bazel's undeclared test outputs, and an update that
// captured every state removes the goldens no state names (reporter.ts).
import { existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";

import { playwright } from "@vitest/browser-playwright";
import {
  type ViteUserConfig,
  configDefaults,
  mergeConfig,
} from "vitest/config";

import { emulateMedia } from "./browser_commands";
import { goldenPath } from "./goldens";
import { freePort } from "./ports";
import { GoldensReporter, nodeFiles } from "./reporter";
import { checkUpdateTree, runSettings } from "./run";
import { largestViewport } from "./sizes/sizes";

// The browser server's host, which the port probe and the server share. A
// literal loopback address, so nothing listens on a wildcard address.
const HOST = "127.0.0.1";

// Software raster, one colour profile, no LCD text and no partial raster:
// what keeps two runs' pixels the same, the corners of a rounded border
// included.
const STILL_RASTER = [
  "--font-render-hinting=none",
  "--disable-gpu",
  "--disable-gpu-rasterization",
  "--force-color-profile=srgb",
  "--disable-lcd-text",
  "--disable-partial-raster",
  "--disable-skia-runtime-opts",
];

/** The suite files a browser project runs: `<surface>_screenshots_test.tsx`. */
export const SUITE_FILES = "**/*_screenshots_test.tsx";

/** An app's browser project: `base`, its Vite config, run in Chromium against the goldens. */
export async function screenshotConfig(
  base: ViteUserConfig,
): Promise<ViteUserConfig> {
  const settings = runSettings(process.env, os.tmpdir());
  const { executable, outputs, scratch, update } = settings;
  if (update !== undefined) {
    checkUpdateTree(
      {
        workspace: update.workspace,
        suite: update.suite,
        runfiles: process.env["JS_BINARY__RUNFILES"],
      },
      existsSync,
    );
  }
  const goldens = new GoldensReporter(settings, process.platform, nodeFiles());
  const overrides: ViteUserConfig = {
    // Vite's dependency cache goes to scratch: under Bazel the tree a
    // suite runs from is read-only.
    cacheDir: path.join(scratch, "vite"),
    server: {
      // The browser server writes goldens and diffs outside the app's
      // directory (the source tree on an update, Bazel's outputs on a
      // failure), and Bazel's symlinked runfiles resolve outside it too;
      // Vite's strict file-system allow list refuses both.
      fs: { strict: false },
    },
    test: {
      update: update !== undefined,
      reporters: ["default", goldens],
      // Vitest's own copies of failure attachments; the readable ones are
      // the diffs below.
      attachmentsDir: path.join(scratch, "attachments"),
      // In browser mode `api` is the browser server: pinned to a free port
      // on the loopback address, strictly, so concurrent suites never share
      // one and nothing listens on a wildcard address.
      api: { host: HOST, port: await freePort(HOST), strictPort: true },
      browser: {
        enabled: true,
        headless: true,
        screenshotFailures: outputs !== undefined,
        screenshotDirectory: path.join(outputs ?? scratch, "failures"),
        commands: { emulateMedia },
        provider: playwright({
          launchOptions: {
            ...(executable === undefined ? {} : { executablePath: executable }),
            args: STILL_RASTER,
          },
          // The page's zone and language, pinned, so no golden depends on
          // the host; the window holds the largest form factor unscaled.
          contextOptions: {
            timezoneId: "UTC",
            locale: "en-US",
            deviceScaleFactor: 1,
            viewport: largestViewport(),
          },
        }),
        instances: [{ browser: "chromium" }],
        expect: {
          toMatchScreenshot: {
            comparatorName: "pixelmatch",
            comparatorOptions: { threshold: 0, allowedMismatchedPixels: 0 },
            resolveScreenshotPath: ({
              root,
              testFileDirectory,
              arg,
              platform,
              ext,
            }) =>
              goldens.capture(
                update === undefined
                  ? path.join(
                      root,
                      goldenPath(testFileDirectory, platform, arg, ext),
                    )
                  : path.join(
                      update.workspace,
                      update.app,
                      goldenPath(testFileDirectory, platform, arg, ext),
                    ),
              ),
            resolveDiffPath: ({ testFileDirectory, arg, platform, ext }) =>
              path.join(
                outputs ?? scratch,
                goldenPath(testFileDirectory, platform, arg, ext),
              ),
          },
        },
      },
    },
  };
  const config: ViteUserConfig = mergeConfig(base, overrides);
  // The app's unit tests run under its vite.config.ts; this project runs
  // the suites alone, with no setup file of the unit tests.
  return {
    ...config,
    test: {
      ...config.test,
      include: [SUITE_FILES],
      exclude: [...configDefaults.exclude],
      setupFiles: [],
    },
  };
}
