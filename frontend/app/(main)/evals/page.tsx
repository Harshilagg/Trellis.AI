import type { Metadata } from 'next';
import Link from 'next/link';
import { Refresh } from '@/components/dashboard/refresh';
import { RunNotice } from '@/components/dashboard/run-state';
import { RunTable } from '@/components/dashboard/run-table';
import { SystemCard } from '@/components/dashboard/system-card';
import { Empty, Title } from '@/components/dashboard/title';
import { Notice } from '@/components/ui/notice';
import { api, read } from '@/lib/api/client';
import { OPEN } from '@/lib/names';

export const metadata: Metadata = { title: 'Home' };

export default async function Home() {
  const client = await api();
  const [seen, status] = await Promise.all([
    read(client.GET('/api/v1/overview')),
    read(client.GET('/api/v1/status')),
  ]);
  const open = seen.runs.some((r) => OPEN.includes(r.progress.state));
  // the newest run of each system or set of models: an older problem has been dealt with
  const newest = seen.runs.filter(
    (r, n) => seen.runs.findIndex((o) => o.run.subjects.join() === r.run.subjects.join()) === n,
  );
  if (!seen.systems.length && !seen.runs.length)
    return (
      <>
        <Title title="Home" />
        <Empty
          title="Connect your first system"
          about="A chatbot, RAG app or agent that answers over HTTP. You need its address, and its key if it has one. Then you can ask it a question or start a run."
        >
          <Link className="btn" href="/evals/systems/new">
            Connect a system
          </Link>
          <Link className="btn quiet" href="/evals/setup">
            See all first steps
          </Link>
        </Empty>
      </>
    );
  return (
    <>
      <Title title="Home">
        <Link className="btn" href="/evals/runs/new">
          New run
        </Link>
      </Title>
      {open && <Refresh seconds={5} />}
      <div className="stack">
        {open && !status.worker_running && (
          <Notice strong title="Nothing is working on your runs">
            The worker isn’t running. Stop everything and start it again with{' '}
            <code>uv run trellis app start</code>.
          </Notice>
        )}
        {newest.map((r) => (
          <RunNotice key={r.run.id} view={r} href={`/evals/runs/${r.run.id}`} />
        ))}
        {seen.systems.map((s) => (
          <SystemCard key={s.target.id} system={s} />
        ))}
        {!seen.systems.length && (
          <Empty title="No system connected" about="Connect one to test it on your own cases.">
            <Link className="btn" href="/evals/systems/new">
              Connect a system
            </Link>
          </Empty>
        )}
        {seen.runs.length > 0 && (
          <section className="panel">
            <div className="panel-head">
              <h2>Latest runs</h2>
              <Link className="link" href="/evals/runs">
                All runs
              </Link>
            </div>
            <RunTable runs={seen.runs} />
          </section>
        )}
      </div>
    </>
  );
}
