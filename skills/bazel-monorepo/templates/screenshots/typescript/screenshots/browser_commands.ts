// The browser command a screenshot suite calls from the page
// (docs/conventions/typescript.md, TS-11). A command runs on the Node side,
// where Playwright's page object lives; still.ts declares it for the page,
// and browser_config.ts installs it.
// The provider's types give a command's context Playwright's page.
import type {} from "@vitest/browser-playwright";
import type { BrowserCommand } from "vitest/node";

import type { Media } from "./still";

/**
 * Emulates the media features on Playwright's page: what the page reads
 * through prefers-color-scheme, with motion reduced.
 */
export const emulateMedia: BrowserCommand<[Media]> = async (
  { page },
  media,
) => {
  await page.emulateMedia({
    colorScheme: media.colorScheme,
    reducedMotion: "reduce",
  });
};
