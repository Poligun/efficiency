// The greeting screen and the function behind it. The function is exported
// on its own so the logic is testable without rendering.
import type { JSX } from "react";
{{#if catalog}}
import { defineMessages, FormattedMessage } from "react-intl";

// The screen's copy (docs/conventions/typescript.md, TS-15): an explicit id
// `screen.part.name.kind`, the English text, and a description for the
// translator. The type parameter declares each message's arguments, so a
// missing one fails the type check.
const messages = defineMessages<{ title: { name: string } }>({
  title: {
    id: "greeting.page.title.heading",
    defaultMessage: "Hello, {name}!",
    description: "The page's heading, greeting the person by name.",
  },
});

export function greetedName(name: string): string {
  const trimmed = name.trim();
  if (trimmed === "") {
    throw new Error("a name is required");
  }
  return trimmed;
}

export function Greeting({ name }: { name: string }): JSX.Element {
  return (
    <h1>
      <FormattedMessage
        {...messages.title}
        values={{ name: greetedName(name) }}
      />
    </h1>
  );
}
{{/if}}
{{#if !catalog}}

export function greet(name: string): string {
  const trimmed = name.trim();
  if (trimmed === "") {
    throw new Error("a name is required");
  }
  return `Hello, ${trimmed}!`;
}

export function Greeting({ name }: { name: string }): JSX.Element {
  return <h1>{greet(name)}</h1>;
}
{{/if}}
