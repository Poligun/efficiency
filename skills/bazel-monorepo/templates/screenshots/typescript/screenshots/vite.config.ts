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
      exclude: ["**/*_test.ts", "vite.config.ts"],
    },
  },
});
