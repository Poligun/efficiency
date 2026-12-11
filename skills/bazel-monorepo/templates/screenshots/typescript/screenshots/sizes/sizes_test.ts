import { describe, expect, it } from "vitest";

import { FORM_FACTORS, largestViewport, sizeOf } from "./sizes";

describe("FORM_FACTORS", () => {
  it("holds one viewport per Material 3 window size class", () => {
    expect(FORM_FACTORS).toEqual({
      phone: { width: 412, height: 915 },
      tablet: { width: 820, height: 1180 },
      laptop: { width: 1512, height: 982 },
      desktop: { width: 1920, height: 1080 },
      wide: { width: 2560, height: 1440 },
    });
  });
});

describe("largestViewport", () => {
  it("holds every form factor unscaled", () => {
    expect(largestViewport()).toEqual({ width: 2560, height: 1440 });
  });

  it("takes the width and the height from different viewports", () => {
    expect(
      largestViewport({
        portrait: { width: 400, height: 900 },
        landscape: { width: 900, height: 400 },
      }),
    ).toEqual({ width: 900, height: 900 });
  });
});

describe("sizeOf", () => {
  it("names a form factor by itself, at its viewport", () => {
    expect(sizeOf("laptop")).toEqual({
      name: "laptop",
      width: 1512,
      height: 982,
    });
  });

  it("keeps a fixed size as the surface declares it", () => {
    const popup = { name: "popup", width: 380, height: 600 };
    expect(sizeOf(popup)).toEqual(popup);
  });

  it("refuses a fixed size the browser window would scale down", () => {
    expect(() => sizeOf({ name: "poster", width: 3000, height: 600 })).toThrow(
      /poster/,
    );
  });

  it("refuses a fixed size named after a form factor", () => {
    expect(() => sizeOf({ name: "phone", width: 380, height: 600 })).toThrow(
      /"phone"/,
    );
  });
});
