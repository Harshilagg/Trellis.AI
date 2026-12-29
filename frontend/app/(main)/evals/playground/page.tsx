import type { Metadata } from 'next';
import Link from 'next/link';
import { AskSystem } from '@/components/dashboard/ask-system';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { one, type QueryProps } from '@/lib/paging';
import { Filter } from '@/components/dashboard/filter';

export const metadata: Metadata = { title: 'Playground' };

export default async function PlaygroundPage({ searchParams }: QueryProps) {
  const wanted = one(await searchParams, 'system');
  const systems = await read((await api()).GET('/api/v1/targets'));
  const chosen = systems.find((s) => s.id === wanted) ?? systems[0];
  return (
    <>
      <Title title="Playground" about="Ask a system one question and read what it says." />
      {chosen ? (
        <div className="stack">
          {systems.length > 1 && (
            <Filter
              label="Which system to ask"
              now={chosen.id}
              options={systems.map((s) => ({
                value: s.id,
                name: s.name,
                href: `/evals/playground?system=${s.id}`,
              }))}
            />
          )}
          <AskSystem key={chosen.id} target={chosen} />
        </div>
      ) : (
        <Empty title="No system connected" about="Connect one, then ask it a question here.">
          <Link className="btn" href="/evals/systems/new">
            Connect a system
          </Link>
        </Empty>
      )}
    </>
  );
}
