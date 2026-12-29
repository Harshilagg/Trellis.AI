import type { Metadata } from 'next';
import { ActionForm, Submit } from '@/components/dashboard/form';
import { SystemForm } from '@/components/dashboard/system-form';
import { system, type SystemProps } from '@/lib/system';
import { valuesOf } from '@/lib/system-values';
import { removeSystem } from '@/lib/systems';

export const metadata: Metadata = { title: 'Connection' };

export default async function Connection({ params }: SystemProps) {
  const target = await system((await params).id);
  return (
    <div className="stack">
      <SystemForm
        start={{ id: target.id, hasKey: target.has_key, values: valuesOf(target), turn: 0 }}
      />
      <details className="panel reply">
        <summary>Remove this system</summary>
        <ActionForm action={removeSystem.bind(null, target.id)}>
          <p className="soft">
            This deletes the connection and its key. Finished runs keep their results.
          </p>
          <label className="choice">
            <input type="checkbox" name="sure" required />
            Yes, remove {target.name}
          </label>
          <div>
            <Submit quiet busy="Removing">
              Remove
            </Submit>
          </div>
        </ActionForm>
      </details>
    </div>
  );
}
