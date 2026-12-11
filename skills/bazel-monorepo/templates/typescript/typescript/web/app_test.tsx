import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "./app";
{{#if catalog}}
import { Localized } from "./lang/lang";
{{/if}}

describe("App", () => {
  it("greets the name it is given", () => {
{{#if catalog}}
    render(
      <Localized locale="en">
        <App name="Ada" />
      </Localized>,
    );
{{/if}}
{{#if !catalog}}
    render(<App name="Ada" />);
{{/if}}
    expect(screen.getByRole("heading", { name: "Hello, Ada!" })).toBeDefined();
  });
});
