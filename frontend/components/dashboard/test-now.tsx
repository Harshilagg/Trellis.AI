'use client';

import { useActionState } from 'react';
import { Notice } from '@/components/ui/notice';
import { testSystem } from '@/lib/systems';
import { Submit } from './form';
import { TestResult } from './test-result';

type State = Awaited<ReturnType<typeof testSystem>>;

export function TestNow({ id }: { id: string }) {
  const [state, send] = useActionState((): Promise<State> => testSystem(id), {});
  return (
    <form className="stack" action={send}>
      {state.error && (
        <Notice strong title="Not tested">
          {state.error}
        </Notice>
      )}
      {state.test && <TestResult test={state.test} />}
      <div>
        <Submit quiet busy="Testing">
          Test connection
        </Submit>
      </div>
    </form>
  );
}
