import type { Metadata } from 'next';
import { api, read } from '@/lib/api/client';
import { when } from '@/lib/format';
import { ACTION } from '@/lib/names';
import type { SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'Activity' };

/** The parts of an entry worth reading; ids are left out. */
function detail(action: string, d: Record<string, string>): string {
  if (action === 'start run') return `Data sent to: ${d.client_data_sent_to ?? 'unknown'}`;
  if (d.ok) return d.ok === 'true' ? 'It answered' : 'No usable answer';
  return '';
}

export default async function Activity({ params }: SystemProps) {
  const { id } = await params;
  const events = await read(
    (await api()).GET('/api/v1/audit', { params: { query: { target: id, limit: 200 } } }),
  );
  return (
    <section className="panel">
      <h2 className="sr">What was done with this system</h2>
      <div className="scroll">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">When</th>
              <th scope="col">Who</th>
              <th scope="col">What</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e, n) => (
              <tr key={n}>
                <td className="num">{when(e.at)}</td>
                <td>{e.actor}</td>
                <td>{ACTION[e.action] ?? e.action}</td>
                <td className="soft">{detail(e.action, e.detail ?? {})}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!events.length && <p className="soft">Nothing yet.</p>}
    </section>
  );
}
