import { Tag } from '@/components/ui/tag';
import type { Schemas } from '@/lib/api/client';
import { plural } from '@/lib/format';
import { sentence } from '@/lib/names';

type Claim = NonNullable<Schemas['GradeView']['claims']>[number];

function Said({ claim: c }: { claim: Claim }) {
  if (c.passed === null) return <Tag icon="dash">Unclear</Tag>;
  return <Tag icon={c.passed ? 'yes' : 'no'}>{c.passed ? 'Yes' : 'No'}</Tag>;
}

/** What the AI grader said, claim by claim. Folded while there is nothing to look into. */
export function Claims({ claims, folded }: { claims: Claim[]; folded: boolean }) {
  if (!claims.length) return null;
  return (
    <details open={!folded}>
      <summary>
        {plural(claims.length, 'claim')}, {claims.length > 1 && 'each '}with its quote
      </summary>
      <ul className="claims">
        {claims.map((c, n) => (
          <li key={n}>
            <Said claim={c} />
            <div>
              <p>{c.claim}</p>
              {c.evidence && (
                <p className="soft">
                  “{c.evidence}”{c.source && ` (${c.source})`}
                </p>
              )}
              {c.note && <p className="soft">{sentence(c.note)}</p>}
            </div>
          </li>
        ))}
      </ul>
    </details>
  );
}
