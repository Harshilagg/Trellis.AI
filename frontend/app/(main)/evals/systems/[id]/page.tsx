import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { Refresh } from '@/components/dashboard/refresh';
import { RunNotice } from '@/components/dashboard/run-state';
import { isReady, LatestScore } from '@/components/dashboard/system-card';
import { TestNow } from '@/components/dashboard/test-now';
import { Notice } from '@/components/ui/notice';
import { api, read } from '@/lib/api/client';
import { plural } from '@/lib/format';
import type { SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'System' };

export default async function SystemOverview({ params }: SystemProps) {
  const { id } = await params;
  const client = await api();
  const seen = await read(client.GET('/api/v1/overview'));
  const mine = seen.systems.find((s) => s.target.id === id);
  if (!mine) notFound();
  const { target } = mine;
  const uses = await read(
    client.GET('/api/v1/targets/{target_id}/packs', { params: { path: { target_id: id } } }),
  );
  return (
    <div className="stack">
      {mine.open_run && (
        <>
          <Refresh seconds={5} />
          <RunNotice view={mine.open_run} href={`/evals/runs/${mine.open_run.run.id}`} />
        </>
      )}
      {!isReady(target) && (
        <Notice
          strong
          title="This system isn’t ready"
          action={
            <Link className="btn" href={`/evals/systems/${id}/connection`}>
              Finish connecting
            </Link>
          }
        >
          Show where the answer is in its reply.
        </Notice>
      )}
      <section className="panel stack">
        <h2>Latest score</h2>
        <LatestScore system={mine} />
        <div className="row">
          {isReady(target) && (
            <Link className="btn" href={`/evals/runs/new?system=${id}`}>
              New run
            </Link>
          )}
          {mine.latest && (
            <Link className="link" href={`/evals/runs/${mine.latest.run_id}`}>
              See what failed
            </Link>
          )}
        </div>
      </section>
      <div className="cols">
        <section className="panel">
          <div className="panel-head">
            <h2>Connection</h2>
            <Link className="link" href={`/evals/systems/${id}/connection`}>
              Change
            </Link>
          </div>
          <dl className="facts">
            <div>
              <dt>Address</dt>
              <dd>{target.url}</dd>
            </div>
            <div>
              <dt>Format</dt>
              <dd>{target.request_format === 'custom' ? 'Custom JSON' : 'OpenAI-compatible'}</dd>
            </div>
            <div>
              <dt>Key</dt>
              <dd>{target.has_key ? 'Saved' : 'None'}</dd>
            </div>
            {target.reset_url && (
              <div>
                <dt>Reset before each run</dt>
                <dd>
                  {target.reset_method} {target.reset_url}
                </dd>
              </div>
            )}
            <div>
              <dt>Requests left today</dt>
              <dd>
                {mine.left_today} of {target.daily_request_cap}
              </dd>
            </div>
          </dl>
          <br />
          <TestNow id={id} />
        </section>
        <section className="panel stack">
          <h2>Datasets it was tested on</h2>
          {uses.length ? (
            <ul className="stack">
              {uses.slice(0, 5).map((u) => (
                <li key={u.last_run_id}>
                  {u.pack_name}, {plural(u.cases, 'case')}
                  <span className="soft"> · {plural(u.runs, 'run')}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="soft">None yet. The datasets of its runs are listed here.</p>
          )}
          <div>
            <Link className="link" href={`/evals/datasets?system=${id}`}>
              Open datasets
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
