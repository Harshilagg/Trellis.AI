import type { Metadata } from 'next';
import Link from 'next/link';

export const metadata: Metadata = { title: 'Docs' };

const ABOUT = [
  ['getting-started', 'Getting started', 'Install it and get a first score.'],
  [
    'connect-a-system',
    'Connect a system',
    'The two request formats, keys, limits and common errors.',
  ],
  [
    'case-format',
    'Write test cases',
    'The JSONL and CSV format, with required and optional points.',
  ],
  ['reading-a-score', 'Read a score', 'What the likely range means, and what counts as a failure.'],
  ['trace-format', 'Share an agent’s steps', 'Check which tools an agent used.'],
] as const;

export default function Docs() {
  return (
    <>
      <h1>Docs</h1>
      <ul className="steps">
        {ABOUT.map(([slug, name, text]) => (
          <li key={slug}>
            <h2>
              <Link className="link" href={`/docs/${slug}`}>
                {name}
              </Link>
            </h2>
            <p>{text}</p>
          </li>
        ))}
      </ul>
    </>
  );
}
