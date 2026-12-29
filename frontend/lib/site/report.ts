import data from '@/content/sample-report.json';
import type { components } from '@/lib/api/schema';

type CaseView = Omit<components['schemas']['CaseView'], 'subject' | 'repeat'>;

/** A real run of a demo system: a support assistant for an airline that doesn't exist. */
export const SAMPLE = data as unknown as {
  system: string;
  release: string;
  date: string;
  grader: string;
  score: components['schemas']['Score'];
  cases: CaseView[];
};

const ORDER = ['failed', 'error', 'not_answered', 'skipped', 'passed'];
export const SAMPLE_CASES = [...SAMPLE.cases].sort(
  (a, b) => ORDER.indexOf(a.verdict) - ORDER.indexOf(b.verdict),
);
