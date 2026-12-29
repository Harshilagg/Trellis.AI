import type { Metadata } from 'next';
import Link from 'next/link';
import { Empty, Title } from '@/components/dashboard/title';
import { api, read, type Schemas } from '@/lib/api/client';
import { percent, range } from '@/lib/format';
import { provider } from '@/lib/names';

export const metadata: Metadata = { title: 'Models' };

export default async function Models() {
  const client = await api();
  const [found, settings] = await Promise.all([
    read(client.GET('/api/v1/models')),
    read(client.GET('/api/v1/settings')),
  ]);
  const allowed = settings.allow_outside_processing ? (settings.outside_providers ?? []) : [];
  const models = found.models.filter((m) => m.ready);
  const graders = [found.client_judge, found.judge].filter(
    (m, n, all): m is Schemas['ModelInfo'] =>
      !!m?.ready && all.findIndex((o) => o?.name === m.name) === n,
  );
  const scored = await Promise.all(
    models.map(async (model) => {
      const history = await read(
        client.GET('/api/v1/models/{name}/history', { params: { path: { name: model.name } } }),
      );
      return { model, latest: history.at(-1) };
    }),
  );
  const left = (m: Schemas['ModelInfo']) =>
    m.provider_left == null ? m.left : Math.min(m.left, m.provider_left);
  const setUp = (
    <section className="panel stack">
      <h2>Set up a model</h2>
      <p className="soft">
        Copy <code>.env.example</code> to <code>.env</code>, put your key there, and start the app
        again with that file: <code>uv run --env-file .env trellis app start</code>. The file stays
        on your computer. Keys are never shown here.
      </p>
    </section>
  );
  return (
    <>
      <Title
        title="Models"
        about="The models set up on this computer, and how many requests each has left today."
      >
        {models.length > 1 && (
          <Link className="btn" href="/evals/runs/new?compare=models">
            Compare models
          </Link>
        )}
      </Title>
      <div className="stack">
        {scored.length ? (
          <section className="panel stack">
            <h2>For runs</h2>
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Model</th>
                    <th scope="col">Provider</th>
                    <th scope="col">Left today</th>
                    <th scope="col">Your data</th>
                    <th scope="col">Latest score</th>
                  </tr>
                </thead>
                <tbody>
                  {scored.map(({ model: m, latest }) => (
                    <tr key={m.name}>
                      <td>{m.name}</td>
                      <td>{provider(m.provider)}</td>
                      <td className="num">
                        {left(m)} of {m.limit}
                      </td>
                      <td>{allowed.includes(m.provider) ? 'Allowed' : 'Public sample only'}</td>
                      <td className="num">
                        {latest?.score.pass_rate != null ? (
                          <Link className="link" href={`/evals/runs/${latest.run_id}`}>
                            {percent(latest.score.pass_rate)} (
                            {range(latest.score.low ?? 0, latest.score.high ?? 0)})
                          </Link>
                        ) : (
                          '–'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="soft">
              Models of one provider can share a daily limit. You choose in{' '}
              <Link href="/evals/settings">Settings</Link> which providers may see your own cases.
            </p>
          </section>
        ) : (
          <Empty
            title="No model is set up"
            about="You can test your own system without one. To compare models, add a key of yours."
          >
            <Link className="btn" href="/evals/runs/new">
              Test my system
            </Link>
          </Empty>
        )}
        {graders.length > 0 && (
          <section className="panel stack">
            <h2>AI grader</h2>
            <p className="soft">Reads an answer and says whether it meets your points.</p>
            <ul className="stack">
              {graders.map((m) => (
                <li key={m.name}>
                  {m.name} at {provider(m.provider)}
                  <span className="soft">
                    {' '}
                    · {left(m)} of {m.limit} left today
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
        {setUp}
      </div>
    </>
  );
}
