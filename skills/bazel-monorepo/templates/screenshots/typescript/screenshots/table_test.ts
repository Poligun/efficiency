import { describe, expect, it } from "vitest";

import { checkTable } from "./table";

const table = {
  formFactors: ["laptop", "desktop"],
  schemes: ["light", "dark"],
  locales: ["en"],
  states: [{ name: "home" }, { name: "empty" }],
} as const;

describe("checkTable", () => {
  it("accepts a table whose every golden has a name of its own", () => {
    expect(() => {
      checkTable(table);
    }).not.toThrow();
  });

  it("refuses a repeated state name, which two rows would share a golden under", () => {
    expect(() => {
      checkTable({ ...table, states: [{ name: "home" }, { name: "home" }] });
    }).toThrow(/state "home"/);
  });

  it("refuses a repeated form factor, scheme or locale", () => {
    expect(() => {
      checkTable({ ...table, formFactors: ["laptop", "laptop"] });
    }).toThrow(/form factor "laptop"/);
    expect(() => {
      checkTable({ ...table, schemes: ["dark", "dark"] });
    }).toThrow(/scheme "dark"/);
    expect(() => {
      checkTable({ ...table, locales: ["en", "en"] });
    }).toThrow(/locale "en"/);
  });
});
