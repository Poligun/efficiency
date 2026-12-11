// Vitest configuration for the screenshot tooling's own unit tests: Node,
// no DOM and no browser. The suites themselves run under an app's browser
// project (browser_config.ts).
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["**/*_test.ts"],
    coverage: {
      provider: "v8",
      include: ["**/*.ts"],
      // The browser seam: these run only inside a suite's browser project,
      // where no coverage is taken, the way the Vitest launcher is left out
      // of typescript/tools' report. Their logic lives in the files the
      // unit tests cover.
      exclude: [
        "**/*_test.ts",
        "vite.config.ts",
        "browser_commands.ts",
        "browser_config.ts",
        "still.ts",
      ],
    },
  },
});
