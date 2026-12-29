import 'server-only';
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import path from 'node:path';

/** The repo folder. The website shows its files, so it can't drift from them. */
export const REPO = path.join(process.cwd(), '..');

export const DOCS = [
  { slug: 'getting-started', title: 'Getting started', file: 'getting-started.md' },
  { slug: 'connect-a-system', title: 'Connect a system', file: 'connect-a-system.md' },
  { slug: 'case-format', title: 'Write test cases', file: 'client-case-format.md' },
  { slug: 'reading-a-score', title: 'Read a score', file: 'reading-a-score.md' },
  { slug: 'trace-format', title: 'Share an agent’s steps', file: 'trace-format.md' },
] as const;

const PAGE: Record<string, string> = {
  ...Object.fromEntries(DOCS.map((d) => [d.file, `/docs/${d.slug}`])),
  'client-data-handling.md': '/trust',
};

/** The text of a doc without its title line. */
export async function doc(file: string): Promise<string> {
  const text = await readFile(path.join(REPO, 'docs', file), 'utf8');
  return text.replace(/^# .*\n/, '');
}

/** Links between docs become links between pages; links to other files become plain text. */
export function docLink(href: string): string | null {
  if (/^https:\/\/|^#|^\//.test(href)) return href;
  const [file = '', place] = href.split('#');
  const page = PAGE[file];
  return page ? page + (place ? `#${place}` : '') : null;
}

/** Whether the site may call the code open source. */
export const hasLicence = () => existsSync(path.join(REPO, 'LICENSE'));
