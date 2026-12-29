import type { Metadata } from 'next';
import Link from 'next/link';
import { History } from '@/components/dashboard/history';
import { Empty } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { percent, range, when } from '@/lib/format';
import type { SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'Runs of a system' };

export default async function SystemEvals({ params }: SystemProps) {
  const { id } = await params;
  const points = await read(
    (await api()).GET('/api/v1/targets/{target_id}/history', {
      params: { path: { target_id: id } },
    }),
  );
  const latest = points.at(-1);
  if (!latest)
    return (
      <Empty
        title="No finished runs"
        about="Run the same cases on every release to see whether it gets better."
      >
        <Link className="btn" href={`/evals/runs/new?system=${id}`}>
          New run
        </Link>
      </Empty>
    );
  const same = points.filter((p) => p.fingerprint === latest.fingerprint);
  return (
    <div className="stack">
      <section className="panel">
        <div className="panel-head">
          <h2>{latest.pack_name}, by release</h2>
          <span className="soft">Bar: likely range. Line: score.</span>
        </div>
        <History points={same} />
        {points.length > same.length && (
          <p className="soft">
            Only runs that asked exactly the same cases as the latest one are drawn, because others
            can’t be compared directly.
          </p>
        )}
      </section>
      <section className="panel">
        <h2 className="sr">All finished runs</h2>
        <div className="scroll">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Release</th>
                <th scope="col">Score</th>
                <th scope="col">Likely range</th>
                <th scope="col">Passed</th>
                <th scope="col">Dataset</th>
                <th scope="col">Started</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().map((p) => (
                <tr key={p.run_id}>
                  <td>
                    <Link className="link" href={`/evals/runs/${p.run_id}`}>
                      {p.release_label ?? 'No name'}
                    </Link>
                  </td>
                  <td className="num">
                    {p.score.pass_rate === null ? 'No result yet' : percent(p.score.pass_rate)}
                  </td>
                  <td className="num">
                    {p.score.low === null || p.score.high === null
                      ? '–'
                      : range(p.score.low, p.score.high)}
                  </td>
                  <td className="num">
                    {p.score.passed} of {p.score.decided}
                  </td>
                  <td>{p.pack_name}</td>
                  <td className="num">{when(p.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
