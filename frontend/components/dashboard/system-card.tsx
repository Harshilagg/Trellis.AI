import Link from 'next/link';
import { Score } from '@/components/ui/score';
import { Tag } from '@/components/ui/tag';
import type { components } from '@/lib/api/schema';
import { day, percent, plural } from '@/lib/format';
import { ENVIRONMENT, KIND } from '@/lib/names';

type Summary = components['schemas']['SystemSummary'];
type Point = NonNullable<Summary['latest']>;

export const isReady = (t: Summary['target']) => t.request_format === 'openai' || !!t.answer_path;
const release = (p: Point) => p.release_label ?? day(p.created_at);

/** The latest score in words, next to the one before it on the same cases. */
export function LatestScore({ system }: { system: Summary }) {
  const { latest, previous, target } = system;
  if (!latest)
    return (
      <p className="soft">
        {isReady(target)
          ? 'Not tested yet. Start a run to get its first score.'
          : 'Test the connection first, to find where the answer is.'}
      </p>
    );
  const { passed, decided } = latest.score;
  return (
    <div>
      <Score score={latest.score} counts={`${passed} of ${plural(decided, 'case')} passed`} />
      <p className="soft">
        {release(latest)}, on {latest.pack_name}.
        {previous?.score.pass_rate != null &&
          ` Before, on the same cases: ${percent(previous.score.pass_rate)} (${release(previous)}).`}
      </p>
    </div>
  );
}

export function SystemCard({ system }: { system: Summary }) {
  const { target } = system;
  return (
    <section className="panel system">
      <div className="stack">
        <h2>
          <Link href={`/evals/systems/${target.id}`}>{target.name}</Link>
        </h2>
        <p className="soft">
          {KIND[target.kind ?? 'chatbot']},{' '}
          {ENVIRONMENT[target.environment ?? 'test']?.toLowerCase()}
        </p>
        {!isReady(target) && (
          <div>
            <Tag icon="pause">Not ready</Tag>
          </div>
        )}
        <div className="row">
          <Link className="link" href={`/evals/systems/${target.id}`}>
            Open
          </Link>
          {isReady(target) ? (
            <Link className="link" href={`/evals/systems/${target.id}/playground`}>
              Ask a question
            </Link>
          ) : (
            <Link className="link" href={`/evals/systems/${target.id}/connection`}>
              Finish connecting
            </Link>
          )}
        </div>
      </div>
      <LatestScore system={system} />
    </section>
  );
}
