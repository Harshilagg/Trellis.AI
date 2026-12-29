import { Notice } from '@/components/ui/notice';
import type { components } from '@/lib/api/schema';
import { sentence } from '@/lib/names';

type Test = components['schemas']['ConnectionTest'];

/** What came back from a connection test, in plain words. */
export function TestResult({ test }: { test: Test }) {
  return (
    <div className="stack" aria-live="polite">
      {test.ok ? (
        <Notice title="Connected">
          It answered in {(test.latency_ms / 1000).toFixed(1)} seconds: “{test.answer}”
          {test.answer_path_saved && ` The answer was found at ${test.answer_path_saved}.`}
          {test.has_trace && ' It also shared the steps it took.'}
        </Notice>
      ) : (
        <Notice strong title={test.answer_places?.length ? 'Almost there' : 'Not connected yet'}>
          {sentence(test.reason)}
        </Notice>
      )}
      {!test.ok && test.raw_reply && (
        <details className="reply panel">
          <summary>What your system sent back</summary>
          <pre tabIndex={0}>{test.raw_reply}</pre>
        </details>
      )}
    </div>
  );
}
