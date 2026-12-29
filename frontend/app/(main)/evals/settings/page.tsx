import type { Metadata } from 'next';
import { ActionForm, Field, Submit } from '@/components/dashboard/form';
import { NewToken } from '@/components/dashboard/new-token';
import { Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { day, when, words } from '@/lib/format';
import { ACTION, DETAIL, plain, provider, sentence, YES } from '@/lib/names';
import { deleteAll, revokeToken, saveSettings } from '@/lib/settings';

export const metadata: Metadata = { title: 'Settings' };

/** The parts of an entry worth reading; ids are left out. */
const details = (detail: Record<string, string>) =>
  Object.entries(detail)
    .filter(([key]) => !/(_id|^run|^report|^token)$/.test(key))
    .map(
      ([key, value]) => `${DETAIL[key] ?? words(key).toLowerCase()}: ${YES[value] ?? plain(value)}`,
    )
    .join(', ');

export default async function Settings() {
  const client = await api();
  const [settings, providers, tokens, events] = await Promise.all([
    read(client.GET('/api/v1/settings')),
    read(client.GET('/api/v1/outside-providers')),
    read(client.GET('/api/v1/tokens')),
    read(client.GET('/api/v1/audit', { params: { query: { limit: 100 } } })),
  ]);
  return (
    <>
      <Title
        title="Settings"
        about="Your data stays on this computer, except what you allow here."
      />
      <div className="stack">
        <section className="panel stack">
          <h2>Your data</h2>
          <ActionForm action={saveSettings}>
            <Field
              label="Keep answers for (days)"
              name="retention_days"
              hint="A smaller number deletes older answers at once. Scores stay."
            >
              <input
                id="retention_days"
                name="retention_days"
                type="number"
                min={1}
                max={365}
                defaultValue={settings.retention_days}
                required
                aria-describedby="retention_days-hint"
              />
            </Field>
            <fieldset>
              <legend>Outside models</legend>
              <label className="choice">
                <input
                  type="checkbox"
                  name="allow"
                  defaultChecked={settings.allow_outside_processing}
                />
                Outside models may see my data
              </label>
              <p className="soft">
                Needed for the AI grader, and to run your own cases on hosted models. Your questions
                and answers then go to the providers you choose:
              </p>
              {providers.map((p) => (
                <label key={p.name} className="choice block">
                  <input
                    type="checkbox"
                    name="provider"
                    value={p.name}
                    disabled={!p.can_be_allowed}
                    defaultChecked={settings.outside_providers?.includes(p.name)}
                  />
                  <span>
                    {provider(p.name)}
                    {!p.can_be_allowed && ' (can’t be allowed)'}
                    <br />
                    <small className="soft">
                      {sentence(p.terms_say)}
                      {p.checked && ` Checked ${day(p.checked)}.`}
                    </small>
                  </span>
                </label>
              ))}
              <p className="soft">
                If you take a provider away, open runs that need it are cancelled.
              </p>
            </fieldset>
            <div>
              <Submit busy="Saving">Save</Submit>
            </div>
          </ActionForm>
        </section>

        <section className="panel stack">
          <h2>API tokens</h2>
          <p className="soft">For scripts, such as a check before each release.</p>
          {tokens.length > 0 && (
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Created</th>
                    <th scope="col">
                      <span className="sr">Revoke</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {tokens.map((t) => (
                    <tr key={t.id}>
                      <td>{t.name}</td>
                      <td className="num">{when(t.created_at)}</td>
                      <td>
                        <ActionForm action={revokeToken.bind(null, t.id)}>
                          <div>
                            <Submit quiet busy="Revoking">
                              Revoke
                            </Submit>
                          </div>
                        </ActionForm>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <NewToken />
        </section>

        <section className="panel stack">
          <h2>Activity</h2>
          {events.length ? (
            <div className="scroll tall" tabIndex={0} role="region" aria-label="Activity log">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">When</th>
                    <th scope="col">Who</th>
                    <th scope="col">What</th>
                    <th scope="col">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {events.map((e, n) => (
                    <tr key={n}>
                      <td className="num">{when(e.at)}</td>
                      <td>{e.actor}</td>
                      <td>{ACTION[e.action] ?? plain(e.action)}</td>
                      <td className="wide soft">{details(e.detail ?? {})}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="soft">Nothing yet.</p>
          )}
        </section>

        <details className="panel reply">
          <summary>Delete all data</summary>
          <ActionForm action={deleteAll}>
            <p className="soft">
              This deletes every system, key, dataset, run, answer, report and the activity log.
              Settings and tokens stay. It can’t be undone.
            </p>
            <Field label="To confirm, type: delete all data" name="confirm">
              <input id="confirm" name="confirm" autoComplete="off" required />
            </Field>
            <div>
              <Submit quiet busy="Deleting">
                Delete all data
              </Submit>
            </div>
          </ActionForm>
        </details>
      </div>
    </>
  );
}
