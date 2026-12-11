// The harness every surface's screenshot suite runs
// (docs/conventions/typescript.md, TS-11): a state table in, one Vitest test
// per state, form factor, colour scheme and locale out. Each test sizes the
// frame, emulates the scheme, mounts the state with the page stilled, waits
// until the state has settled, its images have loaded and nothing moves, and
// compares the frame against the committed golden. It runs inside the
// browser page and uses `document` and Vitest's page directly: with
// still.ts it is the suite's browser seam.
import type { ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it, onTestFinished } from "vitest";
import { type BrowserPage, type Locator, commands, page } from "vitest/browser";

import { type Scheme, captureName } from "./goldens";
import { type FixedSize, type Size, sizeOf } from "./sizes/sizes";
import { imagesLoaded, motionOver, still } from "./still";
import { checkTable } from "./table";

export { FORM_FACTORS } from "./sizes/sizes";
export type { FixedSize, FormFactor, Size, Viewport } from "./sizes/sizes";
export type { Scheme } from "./goldens";

/** One row of a state table: what is mounted, and what shows once it has settled. */
export interface State {
  /** The golden's file name for the state: letters, digits, '-' and '_'. */
  readonly name: string;
  /** The tree to mount, its fixtures included, in the capture's locale. */
  render(locale: string): ReactNode;
  /** An element that is visible once the state has settled and not before. */
  settled(page: BrowserPage): Locator;
  /** Steps on the page before the capture, such as opening a menu. */
  act?(page: BrowserPage): Promise<void>;
}

/**
 * A surface's state table: its states and the form factors, schemes and
 * locales it supports. It lives in `<surface>_states.tsx` beside the suite,
 * which imports it, so a tool can read the table without running Vitest.
 */
export interface Surface {
  /** The form factors the surface supports, or its one fixed size. */
  readonly formFactors: readonly Size[];
  readonly schemes: readonly Scheme[];
  readonly locales: readonly string[];
  readonly states: readonly State[];
}

/**
 * Mounts `state` in a frame of `size`, stilled, and resolves once it has
 * settled, acted, loaded its images and stopped moving; resolves the frame,
 * a transparent box over the viewport.
 */
async function mount(
  state: State,
  size: FixedSize,
  scheme: Scheme,
  locale: string,
): Promise<HTMLElement> {
  await page.viewport(size.width, size.height);
  await commands.emulateMedia({ colorScheme: scheme });
  const unstill = still();
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  // The capture's frame: a transparent box over the viewport, so every
  // golden has the size's dimensions whatever the page's own height.
  const frame = document.createElement("div");
  frame.style.cssText = "position: fixed; inset: 0; pointer-events: none;";
  // This test's page goes with it, pass or fail, so the next capture
  // starts from an empty body.
  onTestFinished(() => {
    root.unmount();
    unstill();
    document.body.replaceChildren();
  });
  root.render(state.render(locale));
  await expect.element(state.settled(page)).toBeVisible();
  if (state.act !== undefined) {
    await state.act(page);
  }
  document.body.append(frame);
  await imagesLoaded();
  await document.fonts.ready;
  await motionOver();
  return frame;
}

/**
 * Declares the suite's tests: every state at every form factor, scheme and
 * locale the surface supports, each compared against its golden.
 */
export function screenshotSuite(surface: Surface): void {
  const sizes = surface.formFactors.map(sizeOf);
  // A fixed size's name stands in for a form factor's in the goldens' path,
  // so the table's check reads the names.
  checkTable({ ...surface, formFactors: sizes.map((size) => size.name) });
  for (const state of surface.states) {
    describe(state.name, () => {
      for (const size of sizes) {
        for (const scheme of surface.schemes) {
          for (const locale of surface.locales) {
            it(`${size.name} ${scheme} ${locale}`, async () => {
              const frame = await mount(state, size, scheme, locale);
              await expect
                .element(page.elementLocator(frame))
                .toMatchScreenshot(
                  captureName({
                    state: state.name,
                    formFactor: size.name,
                    scheme,
                    locale,
                  }),
                );
            });
          }
        }
      }
    });
  }
}
