// The greeting screen's state table (docs/conventions/typescript.md,
// TS-11): each row is the app as the entry point mounts it, with the props a
// state needs. The suite beside it captures every row at each form factor,
// scheme and locale below; a tool that shows the states imports this table
// without running Vitest.
import type { ReactNode } from "react";
import type { BrowserPage, Locator } from "vitest/browser";

import type { Surface } from "../../screenshots/screenshots";
import { App } from "../app";
{{#if catalog}}
import { Localized } from "../lang/lang";
{{/if}}

/** The app greeting `name`, as a state's render function. */
{{#if catalog}}
function greeting(name: string): (locale: string) => ReactNode {
  return (locale) => (
    <Localized locale={locale}>
      <App name={name} />
    </Localized>
  );
}
{{/if}}
{{#if !catalog}}
function greeting(name: string): () => ReactNode {
  return () => <App name={name} />;
}
{{/if}}

/** The heading the greeting shows once it has rendered. */
function heading(text: string): (page: BrowserPage) => Locator {
  return (page) => page.getByRole("heading", { name: text });
}

export const SURFACE: Surface = {
  formFactors: ["phone", "laptop"],
  schemes: ["light", "dark"],
  locales: ["en"],
  states: [
    {
      name: "short_name",
      render: greeting("Ada"),
      settled: heading("Hello, Ada!"),
    },
    {
      name: "long_name",
      render: greeting("Maximiliane Augusta Wilhelmina von Hohenberg"),
      settled: heading("Hello, Maximiliane Augusta Wilhelmina von Hohenberg!"),
    },
  ],
};
