import type { Metadata } from 'next';
import Link from 'next/link';
import { CaseReview } from '@/components/dashboard/case-review';
import { ChecksFields } from '@/components/dashboard/checks';
import { Filter, Pages } from '@/components/dashboard/filter';
import { ActionForm, Submit } from '@/components/dashboard/form';
import { Title } from '@/components/dashboard/title';
import { Upload } from '@/components/dashboard/upload';
import { api, read } from '@/lib/api/client';
import { removeDataset, saveChecks, saveVersion } from '@/lib/datasets';
import { plural, when } from '@/lib/format';
import { STATUS } from '@/lib/names';
import { one, paged, type QueryProps } from '@/lib/paging';
import type { SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'Dataset' };

export default async function Dataset({ params, searchParams }: SystemProps & QueryProps) {
  const { id } = await params;
  const query = await searchParams;
  const client = await api();
  const path = { params: { path: { pack_id: id } } };
  const [dataset, cases, versions, catalogue] = await Promise.all([
    read(client.GET('/api/v1/packs/{pack_id}', path)),
    read(client.GET('/api/v1/packs/{pack_id}/cases', path)),
    read(client.GET('/api/v1/packs/{pack_id}/versions', path)),
    read(client.GET('/api/v1/checks')),
  ]);
  const base = `/evals/datasets/${id}`;
  const count = (status: string) => cases.filter((c) => c.status === status).length;
  const wanted = one(query, 'show');
  const show = wanted in STATUS ? wanted : '';
  const list = paged(
    cases.filter((c) => !show || c.status === show),
    one(query, 'page'),
  );
  const accepted = count('accepted');
  return (
    <>
      <Title
        title={dataset.name}
        about={
          cases.length
            ? `${accepted} of ${plural(cases.length, 'case')} accepted. Only accepted cases run.`
            : 'No cases yet.'
        }
        back={{ href: '/evals/datasets', name: 'Datasets' }}
      >
        {accepted > 0 && (
          <Link className="btn" href={`/evals/runs/new?dataset=${id}`}>
            New run
          </Link>
        )}
      </Title>
      <div className="stack">
        {cases.length > 0 && (
          <section className="panel stack">
            <h2>Cases</h2>
            <Filter
              label="Which cases to show"
              now={show}
              options={[
                { value: '', name: `All (${cases.length})`, href: base },
                ...Object.entries(STATUS).map(([value, name]) => ({
                  value,
                  name: `${name} (${count(value)})`,
                  href: `${base}?show=${value}`,
                })),
              ]}
            />
            {list.total ? (
              <CaseReview dataset={id} cases={list.items} waiting={count('draft')} />
            ) : (
              <p className="soft">No cases here.</p>
            )}
            <Pages list={list} href={(page) => `${base}?show=${show}&page=${page}`} />
          </section>
        )}
        <Upload id={id} first={!cases.length} />
        <section className="panel stack" id="checks">
          <h2>Ready-made checks</h2>
          <p className="soft">
            They work on any answer, without anything written in a case, and cost no requests. A new
            run starts with the ones switched on here. Results are shown beside the score, unless
            you let a check count: then a failure fails the answer.
          </p>
          <ActionForm action={saveChecks.bind(null, id)}>
            <ChecksFields catalogue={catalogue} chosen={dataset.checks ?? []} />
            <div>
              <Submit busy="Saving">Save the checks</Submit>
            </div>
          </ActionForm>
        </section>
        {cases.length > 0 && (
          <section className="panel stack">
            <h2>Versions</h2>
            <p className="soft">
              Each run saves the accepted cases as a version by itself, so that an old score can be
              reproduced.
            </p>
            {versions.length > 0 && (
              <div className="scroll">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Version</th>
                      <th scope="col">Cases</th>
                      <th scope="col">Saved</th>
                      <th scope="col">
                        <span className="sr">Download</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...versions].reverse().map((v) => (
                      <tr key={v.version}>
                        <td className="num">{v.version}</td>
                        <td className="num">{v.cases}</td>
                        <td className="num">{when(v.created_at)}</td>
                        <td>
                          <a className="link" href={`${base}/versions/${v.version}`} download>
                            Download
                            <span className="sr"> version {v.version}</span>
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {accepted > 0 && (
              <ActionForm action={saveVersion.bind(null, id)}>
                <div>
                  <Submit quiet busy="Saving">
                    Save a version now
                  </Submit>
                </div>
              </ActionForm>
            )}
          </section>
        )}
        <details className="panel reply">
          <summary>Delete this dataset</summary>
          <ActionForm action={removeDataset.bind(null, id)}>
            <p className="soft">
              This deletes its cases and versions. Finished runs keep the cases they used.
            </p>
            <label className="choice">
              <input type="checkbox" name="sure" required />
              Yes, delete {dataset.name}
            </label>
            <div>
              <Submit quiet busy="Deleting">
                Delete
              </Submit>
            </div>
          </ActionForm>
        </details>
      </div>
    </>
  );
}
