'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

export function DocsNav({ pages }: { pages: { slug: string; title: string }[] }) {
  const path = usePathname();
  return (
    <nav aria-label="Docs">
      <ul>
        {pages.map((p) => (
          <li key={p.slug}>
            <Link
              href={`/docs/${p.slug}`}
              aria-current={path === `/docs/${p.slug}` ? 'page' : undefined}
            >
              {p.title}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
