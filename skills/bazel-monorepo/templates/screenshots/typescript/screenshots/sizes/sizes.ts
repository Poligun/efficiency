// The sizes a screenshot suite captures at (docs/conventions/typescript.md,
// TS-11): one viewport per Material 3 window size class, in CSS pixels at
// device scale factor 1, and a surface's own fixed size where no class
// describes it. The package imports nothing, so a page that is no Vitest
// run can read it alone; the harness in typescript/screenshots re-exports it.

/** A viewport in CSS pixels. */
export interface Viewport {
  readonly width: number;
  readonly height: number;
}

export const FORM_FACTORS = {
  phone: { width: 412, height: 915 },
  tablet: { width: 820, height: 1180 },
  laptop: { width: 1512, height: 982 },
  desktop: { width: 1920, height: 1080 },
  wide: { width: 2560, height: 1440 },
} as const satisfies Record<string, Viewport>;

export type FormFactor = keyof typeof FORM_FACTORS;

/**
 * The smallest window that holds each of `viewports` unscaled. Vitest's
 * orchestrator scales the test frame down to fit its page, which would
 * shrink every capture larger than the page, so the browser's own window
 * is at least this large.
 */
export function largestViewport(
  viewports: Readonly<Record<string, Viewport>> = FORM_FACTORS,
): Viewport {
  const all = Object.values(viewports);
  return {
    width: Math.max(...all.map((viewport) => viewport.width)),
    height: Math.max(...all.map((viewport) => viewport.height)),
  };
}

/**
 * A surface's own viewport under its own name, for a surface no window size
 * class describes, such as a popup of a fixed size. The name is the
 * goldens' directory in place of a form factor.
 */
export interface FixedSize extends Viewport {
  readonly name: string;
}

/** What a state table captures at: a form factor, or the surface's fixed size. */
export type Size = FormFactor | FixedSize;

/**
 * A size's directory name and viewport. A fixed size named after a form
 * factor is refused, since its goldens would share that form factor's
 * directory, and so is one larger than the browser window, which holds the
 * largest form factor: the orchestrator would scale its captures down.
 */
export function sizeOf(size: Size): FixedSize {
  if (typeof size === "string") {
    return { name: size, ...FORM_FACTORS[size] };
  }
  if (Object.keys(FORM_FACTORS).includes(size.name)) {
    throw new Error(
      `"${size.name}" is a form factor's name: a fixed size needs a name of its own`,
    );
  }
  const largest = largestViewport();
  if (size.width > largest.width || size.height > largest.height) {
    throw new Error(
      `"${size.name}" (${String(size.width)}x${String(size.height)}) is larger than the browser window`,
    );
  }
  return size;
}
