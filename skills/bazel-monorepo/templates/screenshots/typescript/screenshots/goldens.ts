// Where a golden lives (docs/conventions/typescript.md, TS-12):
// `__screenshots__/<platform>/<form-factor>/<scheme>/<locale>/<state>.png`
// beside the suite, so every combination of a state carries the same file
// name. The page names a capture with captureName; the browser project
// (browser_config.ts) turns that name into the golden's path, and its
// reporter (reporter.ts) keeps a copy of each golden beside a failed
// capture's actual image and diff.

export type Scheme = "light" | "dark";

/** One golden: a state at one form factor or fixed size, colour scheme and locale. */
export interface Capture {
  readonly state: string;
  /** The form factor, or the name of the surface's fixed size (sizes/sizes.ts). */
  readonly formFactor: string;
  readonly scheme: Scheme;
  readonly locale: string;
}

// The names Vitest keeps as they are: it drops other characters and folds
// repeated or trailing hyphens without a word, so `a-` and `a`, or `a--b`
// and `a-b`, would otherwise share a golden.
const NAME = /^[A-Za-z0-9_]+(-[A-Za-z0-9_]+)*$/;

/** The name a capture passes to toMatchScreenshot: `<form-factor>/<scheme>/<locale>/<state>`. */
export function captureName({
  state,
  formFactor,
  scheme,
  locale,
}: Capture): string {
  for (const part of [state, formFactor, locale]) {
    if (!NAME.test(part)) {
      throw new Error(
        `"${part}" is not a golden name: use letters, digits and '_', joined by single hyphens`,
      );
    }
  }
  return `${formFactor}/${scheme}/${locale}/${state}`;
}

/** The goldens directory of a host, from Node's name for its platform. */
export function platformDirectory(platform: string): string {
  switch (platform) {
    case "win32":
      return "windows";
    case "darwin":
      return "macos";
    default:
      return platform;
  }
}

/**
 * A golden's path relative to the directory the suite runs from:
 * `<suite>/__screenshots__/<platform>/<name><ext>`, with `/` separators.
 */
export function goldenPath(
  suiteDirectory: string,
  platform: string,
  name: string,
  ext: string,
): string {
  return `${suiteDirectory}/__screenshots__/${platformDirectory(platform)}/${name}${ext}`;
}

const ACTUAL = "-actual.png";

/**
 * For a failed capture's actual image, laid out under the outputs as the
 * golden is under the tree, the golden's path and the name its copy takes
 * beside the actual image; null for any other file.
 */
export function keptGolden(
  actual: string,
): { golden: string; copy: string } | null {
  if (!actual.endsWith(ACTUAL)) {
    return null;
  }
  const stem = actual.slice(0, -ACTUAL.length);
  return { golden: `${stem}.png`, copy: `${stem}-golden.png` };
}
