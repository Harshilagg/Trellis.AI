import Link from 'next/link';
import { Tag } from '@/components/ui/tag';
import type { Schemas } from '@/lib/api/client';
import { reason, sentence } from '@/lib/names';

type S = Schemas['SubjectScore'];
type Row = NonNullable<S['ready']>[number];

function Counts({ row }: { row?: Row }) {
  const { passed = 0, failed = 0, skipped = 0 } = row?.score ?? {};
  if (!passed && !failed && !skipped) return <span className="soft">No case for it</span>;
  return (
    <>
      {passed} passed, {failed} failed
      {skipped > 0 && `, ${skipped} not checked`}
      {Object.entries(row?.not_checked ?? {}).map(([why, n]) => (
        <p key={why} className="soft">
          {n} not checked: {sentence(reason(why))}
        </p>
      ))}
    </>
  );
}

/** The ready-made checks of a run. Each opens its answers below. */
export function ReadyScores({
  subjects,
  chosen,
  href,
}: {
  subjects: S[];
  chosen: string;
  href: (check: string) => string;
}) {
  const rows = subjects[0]?.ready ?? [];
  if (!rows.length) return null;
  return (
    <section className="panel stack">
      <h2>Also checked</h2>
      <p className="soft">
        Ready-made checks look at every answer in the same way. They are shown beside the score. One
        marked “counts” can also fail an answer. Choose one to see its answers.
      </p>
      {rows.some((r) => r.ai) && (
        <p className="soft">
          How often the AI grader is right has not been measured yet. Open an answer to read its
          quotes.
        </p>
      )}
      <div className="scroll">
        <table className={subjects.length > 1 ? 'table' : 'table narrow'}>
          <thead>
            <tr>
              <th scope="col">Check</th>
              {subjects.map((s) => (
                <th key={s.subject} scope="col">
                  {subjects.length > 1 ? s.subject : 'Result'}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, n) => (
              <tr key={row.check}>
                <th scope="row">
                  <Link
                    className="link"
                    href={href(row.check)}
                    scroll={false}
                    aria-current={chosen === row.check || undefined}
                  >
                    {row.name}
                  </Link>
                  <p className="soft">
                    <small>{row.metric}</small>
                  </p>
                  {row.counts && <Tag icon="yes">Counts</Tag>}
                  {row.ai && <Tag icon="dash">AI grader</Tag>}
                </th>
                {subjects.map((s) => (
                  <td key={s.subject}>
                    <Counts row={s.ready?.[n]} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
