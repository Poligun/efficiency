import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

{{#if catalog}}
import { Localized } from "../lang/lang";

import { greetedName, Greeting } from "./greeting";

describe("greetedName", () => {
  it("keeps the name", () => {
    expect(greetedName("Ada")).toBe("Ada");
  });

  it("trims whitespace", () => {
    expect(greetedName("  Ada ")).toBe("Ada");
  });

  it("refuses an empty name", () => {
    expect(() => greetedName("   ")).toThrow("a name is required");
  });
});

describe("Greeting", () => {
  it("renders the catalog's greeting as the heading", () => {
    render(
      <Localized locale="en">
        <Greeting name="Ada" />
      </Localized>,
    );
    expect(screen.getByRole("heading", { name: "Hello, Ada!" })).toBeDefined();
  });
});
{{/if}}
{{#if !catalog}}
import { greet, Greeting } from "./greeting";

describe("greet", () => {
  it("names the person", () => {
    expect(greet("Ada")).toBe("Hello, Ada!");
  });

  it("trims whitespace", () => {
    expect(greet("  Ada ")).toBe("Hello, Ada!");
  });

  it("refuses an empty name", () => {
    expect(() => greet("   ")).toThrow("a name is required");
  });
});

describe("Greeting", () => {
  it("renders the greeting as the heading", () => {
    render(<Greeting name="Ada" />);
    expect(screen.getByRole("heading", { name: "Hello, Ada!" })).toBeDefined();
  });
});
{{/if}}
