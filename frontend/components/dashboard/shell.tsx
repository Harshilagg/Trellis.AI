import Link from 'next/link';
import { Mark } from '@/components/ui/icons';

/** The frame of an app: its menu at the side, the work beside it. */
export function Shell({
  home,
  name,
  menu,
  children,
}: {
  home: string;
  name: string;
  menu: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="dash">
      <a className="skip" href="#work">
        Skip to the content
      </a>
      <nav className="side" aria-label="Main">
        <Link className="brand" href={home}>
          <Mark />
          <span>{name}</span>
        </Link>
        {menu}
      </nav>
      <main className="work" id="work" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
