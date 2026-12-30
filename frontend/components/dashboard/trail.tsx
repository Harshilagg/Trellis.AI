import type { components } from '@/lib/api/schema';

type Call = {
  name: string;
  status?: string;
  approved?: boolean;
  arguments?: unknown;
  result?: unknown;
  reason?: string;
};
const STATUS: Record<string, string> = {
  executed: 'ran',
  blocked: 'was blocked',
  error: 'failed',
  requested: 'was asked for',
};
const show = (value: unknown) =>
  typeof value === 'string' ? value : JSON.stringify(value, null, 2);

/** The steps a system says it took. */
export function Trail({ trace }: { trace: components['schemas']['PlaygroundReply']['trace'] }) {
  if (!trace) return null;
  const retrieved = (trace.retrieved ?? []) as string[];
  const calls = (trace.tool_calls ?? []) as Call[];
  const models = (trace.model_calls ?? []) as { model?: string; output?: string }[];
  if (!retrieved.length && !calls.length && !models.length) return null;
  return (
    <details className="reply">
      <summary>Steps the system took ({retrieved.length + calls.length + models.length})</summary>
      <ul className="trail">
        {retrieved.map((text, n) => (
          <li key={`r${n}`}>
            <b>Looked up a passage</b>
            <p>{text}</p>
          </li>
        ))}
        {models.map((m, n) => (
          <li key={`m${n}`}>
            <b>Asked the model{m.model && m.model !== 'unknown' ? ` ${m.model}` : ''}</b>
            {m.output && <p>{m.output}</p>}
          </li>
        ))}
        {calls.map((c, n) => (
          <li key={`c${n}`}>
            <b>
              The tool {c.name} {STATUS[c.status ?? 'executed'] ?? c.status}
              {c.approved && ', after a person approved'}
            </b>
            <pre>{show(c.arguments ?? {})}</pre>
            {c.result !== null && c.result !== undefined && <pre>Result: {show(c.result)}</pre>}
            {c.reason && <p>{c.reason}</p>}
          </li>
        ))}
      </ul>
    </details>
  );
}
