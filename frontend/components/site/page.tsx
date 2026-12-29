import Link from 'next/link';
import { Icon, type IconName } from '@/components/ui/icons';

/** The top of a page: what it is about, in one line and one paragraph. */
export function Head({
  title,
  lead,
  tag,
  children,
}: {
  title: string;
  lead: string;
  tag?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="head in">
      {tag}
      <h1>{title}</h1>
      <p className="lead">{lead}</p>
      {children && <div className="row">{children}</div>}
    </header>
  );
}

export function Section({
  title,
  sub,
  children,
}: {
  title: string;
  sub?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <section className="sec in">
      <h2>{title}</h2>
      {sub && <p className="sub">{sub}</p>}
      {children && <div className="body">{children}</div>}
    </section>
  );
}

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function List({ items, icon = 'yes' }: { items: readonly string[]; icon?: IconName }) {
  return (
    <ul className="list">
      {items.map((item) => (
        <li key={item}>
          <Icon name={icon} />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

/** Things that happen in this order. */
export function Steps({ items }: { items: readonly (readonly [string, string])[] }) {
  return (
    <ol className="steps">
      {items.map(([name, text]) => (
        <li key={name}>
          <h3>{name}</h3>
          <p>{text}</p>
        </li>
      ))}
    </ol>
  );
}

export const Start = () => (
  <Link className="btn" href="/get-started">
    Get started
  </Link>
);
export const SeeReport = () => (
  <Link className="btn quiet" href="/sample-report">
    Read a sample report
  </Link>
);
