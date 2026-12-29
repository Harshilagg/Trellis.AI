'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

interface MenuLink {
  href: string;
  name: string;
}
interface MenuGroup {
  name: string;
  items: MenuLink[];
}

/** The links of a menu, with the current one marked. `root` matches only itself. */
export function Links({ items, root }: { items: (MenuLink | MenuGroup)[]; root: string }) {
  const path = usePathname();
  const here = (href: string) =>
    path === href || (href !== root && path.startsWith(`${href}/`)) ? ('page' as const) : undefined;
  return (
    <ul>
      {items.map((item) =>
        'items' in item ? (
          <li key={item.name}>
            <span className="side-group">{item.name}</span>
            <Links items={item.items} root={root} />
          </li>
        ) : (
          <li key={item.href}>
            <Link href={item.href} aria-current={here(item.href)}>
              {item.name}
            </Link>
          </li>
        ),
      )}
    </ul>
  );
}
