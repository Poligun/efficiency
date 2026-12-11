// The rule a surface's state table keeps before any test runs
// (docs/conventions/typescript.md, TS-11): every golden it names has a name
// of its own. A repeated row or a repeated form factor, scheme or locale
// would capture twice into one golden, and the second capture would
// silently stand for the first.

/** What checkTable reads of a surface. */
export interface Table {
  readonly formFactors: readonly string[];
  readonly schemes: readonly string[];
  readonly locales: readonly string[];
  readonly states: readonly { readonly name: string }[];
}

/** The first entry of `values` seen before, or undefined. */
function repeated(values: readonly string[]): string | undefined {
  const seen = new Set<string>();
  for (const value of values) {
    if (seen.has(value)) {
      return value;
    }
    seen.add(value);
  }
  return undefined;
}

/** Throws on a repeated state name, form factor, scheme or locale, naming it. */
export function checkTable(table: Table): void {
  const lists: [string, readonly string[]][] = [
    ["state", table.states.map((state) => state.name)],
    ["form factor", table.formFactors],
    ["scheme", table.schemes],
    ["locale", table.locales],
  ];
  for (const [what, values] of lists) {
    const twice = repeated(values);
    if (twice !== undefined) {
      throw new Error(
        `The state table names the ${what} "${twice}" twice; each golden needs a name of its own`,
      );
    }
  }
}
