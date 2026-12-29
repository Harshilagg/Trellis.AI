'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { Icon, Mark } from '@/components/ui/icons';

const GROUPS = [
  {
    name: 'Products',
    entries: [
      ['/products/evals', 'Evals', 'Is it good, and how sure are we?'],
      ['/products/security', 'Security', 'Coming soon'],
      ['/products/data', 'Data', 'Datasets: what you test with'],
    ],
  },
  {
    name: 'Sectors',
    entries: [
      ['/solutions/bfsi', 'Banking and insurance', 'Payments, lending, complaints, policies'],
      ['/solutions/healthcare', 'Healthcare', 'With your own cases'],
    ],
  },
] as const;
const PAGES = [
  ['/sample-report', 'Sample report'],
  ['/trust', 'Trust'],
  ['/docs', 'Docs'],
] as const;

/** The bar at the top of every website page. It grows out of the border around the window. */
export function Nav() {
  const path = usePathname();
  const [menu, setMenu] = useState(false);
  const [open, setOpen] = useState<readonly string[]>([]);
  const bar = useRef<HTMLElement>(null);
  const close = () => {
    setOpen([]);
    setMenu(false);
  };
  // one list at a time in the bar; on a phone they open under each other
  const toggle = (name: string) =>
    setOpen(open.includes(name) ? open.filter((n) => n !== name) : menu ? [...open, name] : [name]);
  const here = (href: string) => path === href || path.startsWith(`${href}/`);

  useEffect(() => {
    const outside = (e: Event) => {
      if (!bar.current?.contains(e.target as Node)) close();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      const opener = bar.current?.querySelector<HTMLElement>('button[aria-expanded="true"]');
      const inside = bar.current?.contains(document.activeElement);
      close();
      if (inside) opener?.focus();
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    document.addEventListener('keydown', key);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
      document.removeEventListener('keydown', key);
    };
  }, []);

  return (
    <>
      <div className="frame" aria-hidden="true" />
      <header ref={bar} className={menu ? 'topbar open' : 'topbar'}>
        <a className="topbar-logo" href="/" aria-label="Home">
          <Mark />
        </a>
        <nav id="menu" className="topbar-links" aria-label="Main">
          {GROUPS.map(({ name, entries }) => (
            <div key={name} className={open.includes(name) ? 'topbar-group open' : 'topbar-group'}>
              <button
                type="button"
                className={
                  entries.some(([href]) => here(href)) ? 'topbar-item current' : 'topbar-item'
                }
                aria-expanded={open.includes(name)}
                onClick={() => toggle(name)}
              >
                {name}
                <Icon name="down" />
              </button>
              <div className="topbar-drop">
                {entries.map(([href, title, about]) => (
                  <Link
                    key={href}
                    href={href}
                    onClick={close}
                    aria-current={here(href) ? 'page' : undefined}
                  >
                    <b>{title}</b>
                    <span>{about}</span>
                  </Link>
                ))}
              </div>
            </div>
          ))}
          {PAGES.map(([href, title]) => (
            <Link
              key={href}
              className="topbar-item"
              href={href}
              onClick={close}
              aria-current={here(href) ? 'page' : undefined}
            >
              {title}
            </Link>
          ))}
          <Link className="topbar-item topbar-in-menu" href="/evals" prefetch={false}>
            Open app
          </Link>
        </nav>
        <div className="topbar-end">
          <Link className="topbar-item topbar-open-app" href="/evals" prefetch={false}>
            Open app
          </Link>
          <Link className="topbar-start" href="/get-started" onClick={close}>
            <span>Get started</span>
            <Icon name="go" />
          </Link>
          <button
            type="button"
            className="topbar-menu"
            aria-label="Menu"
            aria-expanded={menu}
            aria-controls="menu"
            onClick={() => (menu ? close() : setMenu(true))}
          >
            <i />
            <i />
          </button>
        </div>
      </header>
    </>
  );
}
