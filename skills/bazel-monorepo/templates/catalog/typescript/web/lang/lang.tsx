// The app's catalogs and the provider every entry, test and screenshot
// state renders under (docs/conventions/typescript.md, TS-14). en.json is
// extracted from the app's message declarations by
// `bazel run //typescript/web/lang:messages` and committed; every other
// locale's catalog is translated from it.
import type { JSX, ReactNode } from "react";
import { IntlProvider } from "react-intl";

import en from "./en.json";

/** The catalogs by locale: message id to ICU text. */
export const CATALOGS: Readonly<
  Record<string, Readonly<Record<string, string>>>
> = { en };

/**
 * Renders `children` in `locale`'s messages, with English as the default a
 * message missing from the catalog falls back to. A locale without a
 * catalog is refused rather than shown in English unannounced.
 */
export function Localized({
  locale,
  children,
}: {
  locale: string;
  children: ReactNode;
}): JSX.Element {
  const messages = CATALOGS[locale];
  if (messages === undefined) {
    throw new Error(`no catalog for the locale "${locale}"`);
  }
  return (
    <IntlProvider locale={locale} defaultLocale="en" messages={messages}>
      {children}
    </IntlProvider>
  );
}
