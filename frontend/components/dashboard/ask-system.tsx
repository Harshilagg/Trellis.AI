import Link from 'next/link';
import { Notice } from '@/components/ui/notice';
import { api, read, type Schemas } from '@/lib/api/client';
import { Playground } from './playground';
import { isReady } from './system-card';
import { Empty } from './title';

/** The playground of one system, with what to know before asking. */
export async function AskSystem({ target }: { target: Schemas['Target'] }) {
  if (!isReady(target))
    return (
      <Empty title="Finish connecting first" about="Show where the answer is in its reply.">
        <Link className="btn" href={`/evals/systems/${target.id}/connection`}>
          Finish connecting
        </Link>
      </Empty>
    );
  const usage = await read((await api()).GET('/api/v1/targets/usage'));
  const acts = target.kind === 'agent' || target.kind === 'mcp';
  return (
    <div className="stack">
      {acts && (
        <Notice title="This system can act">
          A question may really send an email or change a record. Use test accounts.
        </Notice>
      )}
      {target.environment === 'production' && (
        <Notice title="This is the production copy">Your question goes to the live system.</Notice>
      )}
      <Playground id={target.id} left={usage.find((u) => u.target_id === target.id)?.left ?? 0} />
      <p className="soft">
        Questions and answers here aren’t stored. They disappear when you leave the page.
      </p>
    </div>
  );
}
