import Link from 'next/link';
import type { ReactNode } from 'react';

/**
 * Renders this repo's own docs as React elements: headings, paragraphs, lists, tables, code blocks,
 * links, bold and inline code. Text is never turned into HTML.
 */

export interface Links {
  /** A link in the file to a page of the site, or null for plain text. */
  (href: string): string | null;
}

const INLINE = /(`[^`]+`)|\*\*([^*]+(?:\*(?!\*)[^*]+)*)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;

function inline(text: string, links: Links): ReactNode[] {
  const out: ReactNode[] = [];
  let at = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > at) out.push(text.slice(at, m.index));
    at = m.index + m[0].length;
    const key = m.index;
    if (m[1]) out.push(<code key={key}>{m[1].slice(1, -1)}</code>);
    else if (m[2]) out.push(<strong key={key}>{inline(m[2], links)}</strong>);
    else if (m[3] && m[4]) {
      const to = links(m[4]);
      const label = inline(m[3], links);
      if (to === null) out.push(...label);
      else if (/^https?:/.test(to))
        out.push(
          <a key={key} href={to} rel="noreferrer">
            {label}
          </a>,
        );
      else
        out.push(
          <Link key={key} href={to}>
            {label}
          </Link>,
        );
    }
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}

export const slug = (heading: string) =>
  heading
    .toLowerCase()
    .replace(/[`*]/g, '')
    .replace(/[^\p{L}\p{N}\s-]/gu, '')
    .trim()
    .replace(/\s+/g, '-');

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, '')
    .split(/(?<!\\)\|(?=(?:[^`]*`[^`]*`)*[^`]*$)/)
    .map((c) => c.trim());

const ITEM = /^(\s*)(?:[-*]|\d+\.)\s+(.*)$/;
const SPECIAL = /^(#{1,3} |```|\||\s*(?:[-*]|\d+\.)\s)/;

export function Markdown({ source, links }: { source: string; links: Links }) {
  const lines = source.split('\n');
  const out: ReactNode[] = [];
  let i = 0;
  const line = () => lines[i] ?? '';
  while (i < lines.length) {
    const key = i;
    const now = line();
    if (!now.trim()) {
      i += 1;
    } else if (now.startsWith('```')) {
      const code: string[] = [];
      for (i += 1; i < lines.length && !line().startsWith('```'); i += 1) code.push(line());
      i += 1;
      out.push(
        <pre key={key} tabIndex={0}>
          <code>{code.join('\n')}</code>
        </pre>,
      );
    } else if (/^#{2,3} /.test(now)) {
      const Heading = now.startsWith('### ') ? 'h3' : 'h2';
      const text = now.replace(/^#+ /, '');
      out.push(
        <Heading key={key} id={slug(text)}>
          {inline(text, links)}
        </Heading>,
      );
      i += 1;
    } else if (now.startsWith('|')) {
      const head = cells(now);
      const rows: string[][] = [];
      for (i += 2; line().startsWith('|'); i += 1) rows.push(cells(line()));
      out.push(
        <div
          key={key}
          className="scroll"
          tabIndex={0}
          role="region"
          aria-label={`Table: ${head.join(', ').replace(/[`*]/g, '')}`}
        >
          <table className="table">
            <thead>
              <tr>
                {head.map((c, n) => (
                  <th key={n} scope="col">
                    {inline(c, links)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, r) => (
                <tr key={r}>
                  {row.map((c, n) => (
                    <td key={n}>{inline(c, links)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
    } else if (ITEM.test(now)) {
      const ordered = /^\s*\d/.test(now);
      const items: string[] = [];
      for (; line().trim(); i += 1) {
        const m = ITEM.exec(line());
        if (m) items.push(m[2] ?? '');
        else items[items.length - 1] += ` ${line().trim()}`;
      }
      const List = ordered ? 'ol' : 'ul';
      out.push(
        <List key={key}>
          {items.map((item, n) => (
            <li key={n}>{inline(item, links)}</li>
          ))}
        </List>,
      );
    } else {
      const words = [now.trim()];
      for (i += 1; line().trim() && !SPECIAL.test(line()); i += 1) words.push(line().trim());
      out.push(<p key={key}>{inline(words.join(' '), links)}</p>);
    }
  }
  return <div className="prose">{out}</div>;
}
