import type { Metadata } from 'next';
import Link from 'next/link';
import { SystemCard } from '@/components/dashboard/system-card';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';

export const metadata: Metadata = { title: 'Systems' };

export default async function Systems() {
  const { systems } = await read((await api()).GET('/api/v1/overview'));
  return (
    <>
      <Title title="Systems" about="The chatbots, RAG apps and agents you test.">
        {systems.length > 0 && (
          <Link className="btn" href="/evals/systems/new">
            Connect a system
          </Link>
        )}
      </Title>
      {systems.length ? (
        <div className="stack">
          {systems.map((s) => (
            <SystemCard key={s.target.id} system={s} />
          ))}
        </div>
      ) : (
        <Empty
          title="No system connected"
          about="A system is tested through its own address, as a user would meet it. No access to your code is needed."
        >
          <Link className="btn" href="/evals/systems/new">
            Connect a system
          </Link>
        </Empty>
      )}
    </>
  );
}
