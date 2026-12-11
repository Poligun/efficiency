import { render, screen } from "@testing-library/react";
import { FormattedMessage } from "react-intl";
import { describe, expect, it } from "vitest";

import { CATALOGS, Localized } from "./lang";

describe("Localized", () => {
  it("renders a message in the locale's catalog", () => {
    render(
      <Localized locale="en">
        <FormattedMessage
          id="greeting.page.title.heading"
          values={{ name: "Ada" }}
        />
      </Localized>,
    );
    expect(screen.getByText("Hello, Ada!")).toBeDefined();
  });

  it("refuses a locale without a catalog", () => {
    expect(() =>
      render(
        <Localized locale="xx">
          <span />
        </Localized>,
      ),
    ).toThrow(/"xx"/);
  });
});

describe("CATALOGS", () => {
  it("holds English, the catalog every other one is translated from", () => {
    expect(Object.keys(CATALOGS)).toEqual(["en"]);
  });
});
