// What a screenshot suite does in the page so a capture is the same on every
// run (docs/conventions/typescript.md, TS-11): switch transitions,
// animations and the caret off, wait for the images in view, and wait until
// nothing moves, inside shadow trees as well. It runs inside the browser
// page and reads `document` and `requestAnimationFrame` directly: with
// screenshots.tsx it is the suite's browser seam, code whose job is the
// browser itself, and the page it reads is the one under capture.
// The module the declaration below adds a command to; a type-only import,
// so loading this file loads nothing.
import type {} from "vitest/browser";

/** The media features a capture pins on the page. */
export interface Media {
  readonly colorScheme: "light" | "dark";
}

declare module "vitest/browser" {
  interface BrowserCommands {
    /** Emulates the media features on the page; the command lives in browser_commands.ts. */
    emulateMedia: (media: Media) => Promise<void>;
  }
}

/** What a suite pins in the page for every capture. */
const STILL = `
  *, *::before, *::after {
    transition: none !important;
    animation: none !important;
    caret-color: transparent !important;
  }
`;

/**
 * Switches transitions, animations and the caret off for everything in the
 * document, through a `<style>` in the head; the returned function removes it.
 */
export function still(): () => void {
  const style = document.createElement("style");
  style.textContent = STILL;
  document.head.append(style);
  return () => {
    style.remove();
  };
}

/** Every open shadow root on the page, however deep. */
function shadowRoots(root: ParentNode): ShadowRoot[] {
  const found: ShadowRoot[] = [];
  for (const element of root.querySelectorAll("*")) {
    if (element.shadowRoot !== null) {
      found.push(element.shadowRoot, ...shadowRoots(element.shadowRoot));
    }
  }
  return found;
}

/**
 * Whether an animation ends on its own. An infinite one, such as a progress
 * spinner, never finishes; Playwright's capture resets it to its first
 * frame, so it is no reason to wait.
 */
function ends(animation: Animation): boolean {
  return animation.effect?.getComputedTiming().iterations !== Infinity;
}

/**
 * The finite animations and transitions running in the document and inside
 * components that draw in shadow trees, which the document's own list
 * leaves out.
 */
function running(): Animation[] {
  return shadowRoots(document)
    .flatMap((root) => Array.from(root.children))
    .flatMap((element) => element.getAnimations({ subtree: true }))
    .concat(document.getAnimations())
    .filter(
      (animation) => animation.playState === "running" && ends(animation),
    );
}

/** An animation as an error message names it: its CSS name or property, and its element. */
function described(animation: Animation): string {
  const name =
    animation instanceof CSSAnimation
      ? animation.animationName
      : animation instanceof CSSTransition
        ? `transition of ${animation.transitionProperty}`
        : animation.id || "animation";
  const target =
    animation.effect instanceof KeyframeEffect ? animation.effect.target : null;
  return target === null ? name : `${name} on <${target.localName}>`;
}

/** How long one image may take to load and decode before the capture fails, in ms. */
const IMAGE_MS = 5000;

/** The image's decode, or an error naming it once it has taken longer than IMAGE_MS. */
async function decoded(image: HTMLImageElement): Promise<void> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(
        new Error(
          `The image did not load within ${String(IMAGE_MS)} ms: ${image.currentSrc || image.src}`,
        ),
      );
    }, IMAGE_MS);
  });
  try {
    // A failed image shows as failed, which is a picture too.
    await Promise.race([image.decode().catch(() => undefined), late]);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Every image that is laid out has loaded and decoded, or failed, in the
 * document and in open shadow trees. An image that takes longer than
 * IMAGE_MS fails the capture with its URL rather than hanging the suite.
 */
export async function imagesLoaded(): Promise<void> {
  const images = [document, ...shadowRoots(document)].flatMap((root) =>
    Array.from(root.querySelectorAll("img")),
  );
  const shown = images.filter(
    (image) => image.getClientRects().length > 0 && image.loading !== "lazy",
  );
  await Promise.all(shown.map(decoded));
}

async function nextFrame(): Promise<void> {
  await new Promise((resolve) => requestAnimationFrame(resolve));
}

/** How many looks motionOver takes before it gives up: about five seconds of frames. */
const LOOKS = 300;

/**
 * Every finite animation and transition on the page has run to its end.
 * `still` stills the document's own elements; a component that draws in a
 * shadow tree is out of that style's reach. The page counts as still once
 * two looks a frame apart both find nothing moving, since a transition
 * starts a frame after the change that causes it. Something that keeps
 * moving past the last look fails the capture with what it is, rather than
 * hanging the suite.
 */
export async function motionOver(): Promise<void> {
  let quiet = 0;
  for (let look = 0; look < LOOKS; look++) {
    const moving = running();
    if (moving.length > 0) {
      // A short animation ends within the look; a long one costs a frame,
      // so the cap and its error hold whatever runs in a shadow tree.
      await Promise.race([
        Promise.allSettled(moving.map((animation) => animation.finished)),
        nextFrame(),
      ]);
    }
    quiet = moving.length === 0 ? quiet + 1 : 0;
    if (quiet === 2) {
      return;
    }
    await nextFrame();
  }
  const moving = running().map(described);
  throw new Error(
    `The page did not come to rest: ${moving.join(", ") || "motion that stopped at the last look"}`,
  );
}
