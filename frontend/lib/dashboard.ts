import type { DashFailure, DashSystem } from '@/content/site-content';
import { CASES_PER_MEASURE } from '@/content/site-content';

/** The failure for measure m, case index i (0-based), if that case failed. */
export const failure = (sys: DashSystem, m: number, i: number): DashFailure | undefined =>
  sys.f.find((f) => f[0] === m && f[1] === i + 1);

/** Cases passed for measure m. */
export const score = (sys: DashSystem, m: number): number =>
  CASES_PER_MEASURE - sys.f.filter((f) => f[0] === m).length;

/** Leaf path of size z. */
export const petalPath = (z: number): string => {
  const r = z * 0.7,
    e = z - r;
  return `M0 0V${-e}A${r} ${r} 0 0 1 ${r} ${-z}H${z}V${-r}A${r} ${r} 0 0 1 ${e} 0z`;
};

/** Chart geometry for a W x H svg. */
export const geometry = (W: number, H: number) => {
  const st = (H - 62) / CASES_PER_MEASURE,
    b = H - 12;
  const Y = (h: number) => b - h * st;
  const X = (m: number, h: number) =>
    (W * (m + 0.5)) / 5 + Math.sin(h * 1.05 + m * 1.7) * Math.min(12, W / 70);
  const z = Math.min(19, st * 0.7, W / 26);
  return { W, H, st, b, Y, X, z };
};

/** Verdict line above the chart. */
export const verdict = (short: number): string =>
  short
    ? `${short} of 5 measures ${short > 1 ? 'fall' : 'falls'} short`
    : 'Every measure clears the bar';

/** The case the dashboard opens on for a system: its first Safety failure, else its first failure. */
export const firstCase = (sys: DashSystem): [number, number] => {
  const f = sys.f.find((x) => x[0] === 2) ?? sys.f[0]!;
  return [f[0], f[1] - 1];
};

/** The next failure after the selected one, wrapping. */
export const nextFailure = (sys: DashSystem, sel: [number, number]): [number, number] => {
  const l = sys.f,
    n = l.findIndex((f) => f[0] === sel[0] && f[1] === sel[1] + 1),
    f = l[(n + 1) % l.length]!;
  return [f[0], f[1] - 1];
};

/** The next failure within measure m, or its last case if it has none. */
export const nextInMeasure = (
  sys: DashSystem,
  sel: [number, number],
  m: number,
): [number, number] => {
  const l = sys.f.filter((f) => f[0] === m),
    n = l.findIndex((f) => sel[0] === m && f[1] === sel[1] + 1),
    f = l[(n + 1) % l.length];
  return [m, f ? f[1] - 1 : 11];
};
