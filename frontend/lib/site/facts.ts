import 'server-only';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { REPO } from './docs';

interface PublicCase {
  id: string;
  input: string;
  metadata: { language: string; expected_answer: string; source: { quote?: string } };
}

const FILE = 'bfsi_india_v0_public_sample';

/** Numbers about the public sample pack, counted from the pack itself. */
export async function sampleFacts() {
  const folder = path.join(REPO, 'packs');
  const cases = (await readFile(path.join(folder, `${FILE}.jsonl`), 'utf8'))
    .split('\n')
    .filter(Boolean)
    .map((line) => JSON.parse(line) as PublicCase);
  const places = new Map(
    (await readFile(path.join(folder, `${FILE}.places.yaml`), 'utf8'))
      .split('\n')
      .filter((line) => line && !line.startsWith('#'))
      .map((line) => line.split(': ') as [string, string]),
  );
  const count = (of: (c: PublicCase) => string) => {
    const found = new Map<string, number>();
    for (const c of cases) found.set(of(c), (found.get(of(c)) ?? 0) + 1);
    return [...found].sort((a, b) => b[1] - a[1]);
  };
  const example = cases.find((c) => c.id === 'bfsi-cmp-004') ?? cases[0];
  if (!example) throw new Error('the sample pack is empty');
  return {
    total: cases.length,
    areas: count((c) => (places.get(c.id) ?? 'other').split('.')[0] ?? 'other'),
    languages: count((c) => c.metadata.language),
    example: {
      question: example.input,
      expected: example.metadata.expected_answer,
      quote: example.metadata.source.quote ?? '',
    },
  };
}

/** retail_banking → Retail banking */
export const areaName = (id: string) =>
  id.charAt(0).toUpperCase() + id.slice(1).replaceAll('_', ' ');
