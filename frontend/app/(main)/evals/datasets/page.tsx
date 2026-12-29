import type { Metadata } from 'next';
import Link from 'next/link';
import { ActionForm, Field, Submit } from '@/components/dashboard/form';
import { Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { createDataset } from '@/lib/datasets';
import { plural, when, words } from '@/lib/format';
import { one, type QueryProps } from '@/lib/paging';
import { SAMPLE } from '@/lib/sample';
import { system } from '@/lib/system';

export const metadata: Metadata = { title: 'Datasets' };

/** What one system was tested on. */
async function UsedBy({ id }: { id: string }) {
  const target = await system(id);
  const uses = await read(
    (await api()).GET('/api/v1/targets/{target_id}/packs', { params: { path: { target_id: id } } }),
  );
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Used to test {target.name}</h2>
        <Link className="link" href="/evals/datasets">
          Show all datasets
        </Link>
      </div>
      {uses.length ? (
        <div className="scroll">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Dataset</th>
                <th scope="col">Version</th>
                <th scope="col">Cases</th>
                <th scope="col">Runs</th>
                <th scope="col">Last run</th>
              </tr>
            </thead>
            <tbody>
              {uses.map((u) => (
                <tr key={u.last_run_id}>
                  <td>
                    {u.pack_id ? (
                      <Link className="link" href={`/evals/datasets/${u.pack_id}`}>
                        {u.pack_name}
                      </Link>
                    ) : (
                      u.pack_name
                    )}
                  </td>
                  <td className="num">{u.version ?? '–'}</td>
                  <td className="num">{u.cases}</td>
                  <td className="num">{u.runs}</td>
                  <td className="num">
                    <Link className="link" href={`/evals/runs/${u.last_run_id}`}>
                      {when(u.last_at)}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="soft">
          No run yet. <Link href={`/evals/runs/new?system=${id}`}>Start one</Link> with any dataset.
        </p>
      )}
    </section>
  );
}

export default async function Datasets({ searchParams }: QueryProps) {
  const chosen = one(await searchParams, 'system');
  const client = await api();
  const [mine, sample] = await Promise.all([
    read(client.GET('/api/v1/packs')),
    read(client.GET('/api/v1/catalogue')),
  ]);
  const counted = await Promise.all(
    mine.map(async (d) => {
      const cases = await read(
        client.GET('/api/v1/packs/{pack_id}/cases', { params: { path: { pack_id: d.id } } }),
      );
      const count = (status: string) => cases.filter((c) => c.status === status).length;
      return { ...d, accepted: count('accepted'), draft: count('draft'), out: count('rejected') };
    }),
  );
  const ready = sample.filter((row) => row.cases > 0);
  const total = ready.reduce((sum, row) => sum + row.cases, 0);
  return (
    <>
      <Title
        title="Datasets"
        about="The questions you test with, and how each answer is checked."
      />
      <div className="stack">
        {chosen && <UsedBy id={chosen} />}
        <section className="panel stack">
          <h2>Your datasets</h2>
          {counted.length ? (
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Accepted</th>
                    <th scope="col">To review</th>
                    <th scope="col">Rejected</th>
                    <th scope="col">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {counted.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <Link className="link" href={`/evals/datasets/${d.id}`}>
                          {d.name}
                        </Link>
                      </td>
                      <td className="num">{d.accepted}</td>
                      <td className="num">{d.draft}</td>
                      <td className="num">{d.out}</td>
                      <td className="num">{when(d.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="soft">
              None yet. Create one, then upload questions your users really ask. They stay on your
              computer.
            </p>
          )}
          <ActionForm action={createDataset}>
            <Field label="New dataset" name="name" hint="For example: Card questions">
              <input id="name" name="name" maxLength={100} required aria-describedby="name-hint" />
            </Field>
            <div>
              <Submit quiet={counted.length > 0} busy="Creating">
                Create dataset
              </Submit>
            </div>
          </ActionForm>
        </section>
        <section className="panel stack">
          <h2>Trellis datasets</h2>
          <div className="row between">
            <div>
              <b>
                {SAMPLE} ({total})
              </b>
              <p className="soft">
                Public questions on Indian banking, payments, lending and insurance. Each quotes its
                official source.
              </p>
            </div>
            <Link className="btn" href="/evals/runs/new?dataset=sample">
              Use in a run
            </Link>
          </div>
          <details className="reply">
            <summary>What is in it</summary>
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Area</th>
                    <th scope="col">Topic</th>
                    <th scope="col">Cases</th>
                  </tr>
                </thead>
                <tbody>
                  {ready.map((row) => (
                    <tr key={`${row.subsector}/${row.task}`}>
                      <td>{words(row.subsector)}</td>
                      <td>{words(row.task)}</td>
                      <td className="num">{plural(row.cases, 'case')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      </div>
    </>
  );
}
