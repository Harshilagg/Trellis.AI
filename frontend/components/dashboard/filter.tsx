import Link from 'next/link';
import type { Paged } from '@/lib/paging';

/** Links that choose what a list shows. */
export function Filter({
  label,
  now,
  options,
}: {
  label: string;
  now: string;
  options: { value: string; name: string; href: string }[];
}) {
  return (
    <nav aria-label={label}>
      <ul className="filter">
        {options.map((o) => (
          <li key={o.value}>
            <Link href={o.href} scroll={false} aria-current={o.value === now ? 'true' : undefined}>
              {o.name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Earlier and later parts of a long list. Nothing if all of it is shown. */
export function Pages({ list, href }: { list: Paged<unknown>; href: (page: number) => string }) {
  if (list.pages < 2) return null;
  return (
    <nav className="row" aria-label="Pages">
      {list.page > 1 && (
        <Link className="btn quiet" href={href(list.page - 1)}>
          Earlier
        </Link>
      )}
      <span className="soft">
        Page {list.page} of {list.pages}
      </span>
      {list.page < list.pages && (
        <Link className="btn quiet" href={href(list.page + 1)}>
          Later
        </Link>
      )}
    </nav>
  );
}
