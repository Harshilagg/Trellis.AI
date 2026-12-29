import type { Metadata } from 'next';
import Link from 'next/link';
import { Pages } from '@/components/dashboard/filter';
import { Refresh } from '@/components/dashboard/refresh';
import { RunTable } from '@/components/dashboard/run-table';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { OPEN } from '@/lib/names';
import { one, paged, type QueryProps } from '@/lib/paging';

export const metadata: Metadata = { title: 'Runs' };

export default async function Runs({ searchParams }: QueryProps) {
  const runs = await read((await api()).GET('/api/v1/runs'));
  const list = paged(runs, one(await searchParams, 'page'));
  return (
    <>
      <Title title="Runs" about="Each run asks every case of a dataset and checks the answers.">
        {runs.length > 0 && (
          <Link className="btn" href="/evals/runs/new">
            New run
          </Link>
        )}
      </Title>
      {runs.some((r) => OPEN.includes(r.progress.state)) && <Refresh seconds={5} />}
      {runs.length ? (
        <section className="panel stack">
          <RunTable runs={list.items} />
          <Pages list={list} href={(page) => `/evals/runs?page=${page}`} />
        </section>
      ) : (
        <Empty
          title="No runs yet"
          about="Test a system, or compare models. You see what it takes before anything is sent."
        >
          <Link className="btn" href="/evals/runs/new">
            New run
          </Link>
        </Empty>
      )}
    </>
  );
}
