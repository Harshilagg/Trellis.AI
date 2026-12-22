export interface Plan {
  w: string;
  m: string[];
  l: string[];
  n: number;
}

/** "a and b", "a, b and c", or "4 languages" / "4 measures". */
export const list = (l: readonly string[], noun: 'languages' | 'measures'): string =>
  l.length < 3
    ? l.join(' and ')
    : l.length > 3
      ? `${l.length} ${noun}`
      : l.slice(0, -1).join(', ') + ' and ' + l.at(-1);

/** Cases split across measures, remainder to the first ones. */
export const share = (p: Plan): [string, number][] => {
  const b = Math.floor(p.n / p.m.length);
  return p.m.map((m, i) => [m, b + (i < p.n % p.m.length ? 1 : 0)]);
};

/** Capitalised option label. */
export const label = (q: string | number): string =>
  String(q)[0]!.toUpperCase() + String(q).slice(1);

/** The plain-text plan the Copy plan button writes to the clipboard. */
export const planText = (p: Plan): string =>
  `Eval plan\nTesting: ${p.w}\nLanguages: ${p.l.join(', ')}\nCases: ${p.n}\n${share(p)
    .map((q) => `  ${q[0]}: ${q[1]}`)
    .join(
      '\n',
    )}\nFirst step: collect ${Math.min(50, p.n)} real questions, remove personal details, and agree what a correct answer looks like.`;
