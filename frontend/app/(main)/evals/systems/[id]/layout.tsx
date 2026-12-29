import { Links } from '@/components/dashboard/links';
import { Title } from '@/components/dashboard/title';
import { ENVIRONMENT, KIND } from '@/lib/names';
import { system, type SystemProps } from '@/lib/system';

export default async function SystemLayout({
  children,
  params,
}: SystemProps & { children: React.ReactNode }) {
  const target = await system((await params).id);
  const base = `/evals/systems/${target.id}`;
  return (
    <>
      <Title
        title={target.name}
        about={`${KIND[target.kind ?? 'chatbot']}, ${ENVIRONMENT[target.environment ?? 'test']?.toLowerCase()}`}
        back={{ href: '/evals/systems', name: 'Systems' }}
      />
      <nav className="tabs" aria-label={`Parts of ${target.name}`}>
        <Links
          root={base}
          items={[
            { href: base, name: 'Overview' },
            { href: `${base}/connection`, name: 'Connection' },
            { href: `${base}/evals`, name: 'Runs' },
            { href: `${base}/activity`, name: 'Activity' },
            { href: `${base}/playground`, name: 'Playground' },
          ]}
        />
      </nav>
      {children}
    </>
  );
}
