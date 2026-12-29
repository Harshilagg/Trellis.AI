/** The kinds of file a dataset can come from. */
export const KINDS: Record<string, 'csv' | 'jsonl'> = {
  csv: 'csv',
  jsonl: 'jsonl',
  ndjson: 'jsonl',
  json: 'jsonl',
};

/** One entry per line, as the forms show lists. */
export const toLines = (text: string) =>
  text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
