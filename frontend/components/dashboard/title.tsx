import Link from 'next/link';

export function Title({
  title,
  about,
  back,
  children,
}: {
  title: string;
  about?: React.ReactNode;
  back?: { href: string; name: string };
  children?: React.ReactNode;
}) {
  return (
    <header className="title">
      <div>
        {back && (
          <Link className="crumb link" href={back.href}>
            {back.name}
          </Link>
        )}
        <h1>{title}</h1>
        {about && <p>{about}</p>}
      </div>
      {children && <div className="row">{children}</div>}
    </header>
  );
}

export function Empty({
  title,
  about,
  children,
}: {
  title: string;
  about: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      <p>{about}</p>
      {children && <div className="row">{children}</div>}
    </div>
  );
}
