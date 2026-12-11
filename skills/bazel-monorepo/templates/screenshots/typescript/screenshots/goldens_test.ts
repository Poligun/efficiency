import { describe, expect, it } from "vitest";

import {
  captureName,
  goldenPath,
  keptGolden,
  platformDirectory,
} from "./goldens";

const home = {
  state: "home",
  formFactor: "laptop",
  scheme: "light",
  locale: "en",
} as const;

describe("captureName", () => {
  it("names the form factor, scheme and locale as directories and the state as the file", () => {
    expect(captureName(home)).toBe("laptop/light/en/home");
    expect(captureName({ ...home, scheme: "dark", locale: "en-GB" })).toBe(
      "laptop/dark/en-GB/home",
    );
  });

  it("gives every combination of a state the same file name", () => {
    const phone = captureName({ ...home, formFactor: "phone" });
    const dark = captureName({ ...home, scheme: "dark" });
    expect(phone.split("/").at(-1)).toBe(dark.split("/").at(-1));
  });

  it("names a fixed size's directory as it names a form factor", () => {
    expect(captureName({ ...home, formFactor: "popup" })).toBe(
      "popup/light/en/home",
    );
  });

  it("refuses a name Vitest would rewrite", () => {
    expect(() => captureName({ ...home, state: "no data" })).toThrow(/no data/);
    expect(() => captureName({ ...home, state: "a/b" })).toThrow(/a\/b/);
    expect(() => captureName({ ...home, formFactor: "pop up" })).toThrow(
      /pop up/,
    );
    expect(() => captureName({ ...home, locale: "zh.CN" })).toThrow(/zh\.CN/);
  });

  it("refuses a name Vitest would fold into another", () => {
    expect(captureName({ ...home, state: "a-b" })).toBe("laptop/light/en/a-b");
    expect(() => captureName({ ...home, state: "a-" })).toThrow(/"a-"/);
    expect(() => captureName({ ...home, state: "a--b" })).toThrow(/"a--b"/);
    expect(() => captureName({ ...home, state: "-a" })).toThrow(/"-a"/);
  });
});

describe("platformDirectory", () => {
  it("names Windows and macOS by their goldens directories", () => {
    expect(platformDirectory("win32")).toBe("windows");
    expect(platformDirectory("darwin")).toBe("macos");
  });

  it("keeps any other platform as Node names it", () => {
    expect(platformDirectory("linux")).toBe("linux");
  });
});

describe("goldenPath", () => {
  it("places a golden under the suite and its platform", () => {
    expect(
      goldenPath("screenshots", "win32", "laptop/light/en/home", ".png"),
    ).toBe("screenshots/__screenshots__/windows/laptop/light/en/home.png");
  });
});

describe("keptGolden", () => {
  it("names the golden beside a failed capture and where its copy goes", () => {
    expect(
      keptGolden("s/__screenshots__/windows/laptop/light/en/home-actual.png"),
    ).toEqual({
      golden: "s/__screenshots__/windows/laptop/light/en/home.png",
      copy: "s/__screenshots__/windows/laptop/light/en/home-golden.png",
    });
  });

  it("ignores the diff and anything else in the outputs", () => {
    expect(
      keptGolden("s/__screenshots__/windows/laptop/light/en/home-diff.png"),
    ).toBeNull();
    expect(keptGolden("failures/home.png")).toBeNull();
  });
});
