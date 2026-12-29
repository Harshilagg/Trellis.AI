import { Outcome } from '@/components/ui/tag';
import { reason } from '@/lib/names';
import type { SAMPLE_CASES } from '@/lib/site/report';

/** One answer from the demo report. Everything in it is plain text. */
export function Answer({ item }: { item: (typeof SAMPLE_CASES)[number] }) {
  const missed = (item.grades ?? []).filter((g) => g.outcome === 'failed');
  return (
    <li className={item.verdict === 'failed' ? 'answer failed' : 'answer'}>
      <Outcome verdict={item.verdict} />
      <h3>{item.question}</h3>
      <dl>
        <div>
          <dt>The system said</dt>
          <dd>{item.answer ?? item.error}</dd>
        </div>
        <div>
          <dt>A right answer</dt>
          <dd>{item.expected_answer}</dd>
        </div>
        {missed.length > 0 && (
          <div>
            <dt>Why it failed</dt>
            {missed.map((g, n) => (
              <dd key={n}>{reason(g.reason ?? '')}</dd>
            ))}
          </div>
        )}
      </dl>
    </li>
  );
}
