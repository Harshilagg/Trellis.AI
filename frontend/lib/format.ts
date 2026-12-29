import type { components } from './api/schema';

type Score = components['schemas']['Score'];

/** 0.667 as "66.7%". */
export const percent = (value: number) => `${(value * 100).toFixed(1).replace(/\.0$/, '')}%`;

/** "41.7% to 84.8%" */
export const range = (low: number, high: number) => `${percent(low)} to ${percent(high)}`;

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export { plural };

const WHEN = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const DAY = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' });
export const when = (iso: string) => WHEN.format(new Date(iso));
export const day = (iso: string) => DAY.format(new Date(iso));

/** snake_case from the API as words. */
export const words = (name: string) => {
  const text = name.replaceAll('_', ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** The 95% Wilson interval, as trellis_core computes it. */
export function likelyRange(passed: number, decided: number): [number, number] {
  const z = 1.959963984540054;
  const p = passed / decided;
  const d = 1 + (z * z) / decided;
  const mid = (p + (z * z) / (2 * decided)) / d;
  const half = (z * Math.sqrt((p * (1 - p)) / decided + (z * z) / (4 * decided * decided))) / d;
  return [Math.max(0, mid - half), Math.min(1, mid + half)];
}

/** One plain sentence about a score. */
export function verdict(score: Score): string {
  if (score.pass_rate === null || score.low === null || score.high === null)
    return 'There is no result yet.';
  const failed = score.decided - score.passed;
  const wide = score.high - score.low;
  const first =
    failed === 0
      ? `All ${plural(score.decided, 'answer')} passed.`
      : `${failed} of ${plural(score.decided, 'answer')} failed.`;
  const second =
    wide > 0.3
      ? 'With this few cases the range is wide, so add cases before you rely on the score.'
      : wide > 0.15
        ? 'The range is fairly wide. More cases would narrow it.'
        : 'The range is narrow enough to compare releases.';
  return `${first} ${second}`;
}
