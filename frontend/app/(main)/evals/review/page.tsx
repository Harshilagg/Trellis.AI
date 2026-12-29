import type { Metadata } from 'next';
import Link from 'next/link';
import { CaseReview } from '@/components/dashboard/case-review';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { plural } from '@/lib/format';

export const metadata: Metadata = { title: 'Review' };
const MOST = 50;

export default async function Review() {
  const client = await api();
  const datasets = await read(client.GET('/api/v1/packs'));
  const waiting = (
    await Promise.all(
      datasets.map(async (dataset) => ({
        dataset,
        cases: await read(
          client.GET('/api/v1/packs/{pack_id}/cases', {
            params: { path: { pack_id: dataset.id }, query: { status: 'draft' } },
          }),
        ),
      })),
    )
  ).filter((d) => d.cases.length);
  const total = waiting.reduce((sum, d) => sum + d.cases.length, 0);
  return (
    <>
      <Title
        title="Review"
        about={
          total
            ? `${plural(total, 'case')} ${total === 1 ? 'waits' : 'wait'} for your decision. Only accepted cases run.`
            : 'Cases that wait for your decision.'
        }
      />
      {waiting.length ? (
        <div className="stack">
          {waiting.map(({ dataset, cases }) => (
            <section key={dataset.id} className="panel stack">
              <div className="panel-head">
                <h2>{dataset.name}</h2>
                <Link className="link" href={`/evals/datasets/${dataset.id}?show=draft`}>
                  {cases.length > MOST ? `Show all ${cases.length}` : 'Open dataset'}
                </Link>
              </div>
              <CaseReview
                dataset={dataset.id}
                cases={cases.slice(0, MOST)}
                waiting={cases.length}
              />
            </section>
          ))}
        </div>
      ) : (
        <Empty
          title="Nothing to review"
          about="Cases you upload wait here until you accept or reject them."
        >
          <Link className="btn" href="/evals/datasets">
            Open datasets
          </Link>
        </Empty>
      )}
    </>
  );
}
