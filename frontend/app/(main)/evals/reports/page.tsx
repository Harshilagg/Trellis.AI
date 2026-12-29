import type { Metadata } from 'next';
import Link from 'next/link';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { when } from '@/lib/format';
import { runLabel } from '@/lib/run-label';

export const metadata: Metadata = { title: 'Reports' };

export default async function Reports() {
  const client = await api();
  const [reports, runs] = await Promise.all([
    read(client.GET('/api/v1/reports')),
    read(client.GET('/api/v1/runs')),
  ]);
  const run = (id: string) => runs.find((r) => r.run.id === id)?.run;
  return (
    <>
      <Title
        title="Reports"
        about="Files to share: the score, what failed and how it was checked."
      />
      {reports.length ? (
        <section className="panel stack">
          <div className="scroll">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Format</th>
                  <th scope="col">Made</th>
                  <th scope="col">
                    <span className="sr">Download</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r) => {
                  const about = run(r.run_id);
                  return (
                    <tr key={r.id}>
                      <td>
                        <Link className="link" href={`/evals/runs/${r.run_id}`}>
                          {about ? runLabel(about) : r.run_id}
                        </Link>
                      </td>
                      <td>{r.format.toUpperCase()}</td>
                      <td className="num">{when(r.created_at)}</td>
                      <td>
                        <a className="link" href={`/evals/reports/${r.id}`} download>
                          Download
                        </a>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="soft">
            Reports hold answers, so they are deleted here at the same time as the answers. A file
            you downloaded is yours to look after.
          </p>
        </section>
      ) : (
        <Empty title="No reports yet" about="Open a run and choose “HTML report” at the end of it.">
          <Link className="btn" href="/evals/runs">
            Open runs
          </Link>
        </Empty>
      )}
    </>
  );
}
