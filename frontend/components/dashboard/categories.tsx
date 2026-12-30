import Link from 'next/link';
import { RangeBar } from '@/components/ui/score';
import type { Schemas } from '@/lib/api/client';
import { percent, plural, range } from '@/lib/format';
import { CATEGORY } from '@/lib/names';

type S = Schemas['SubjectScore'];
type Row = NonNullable<S['categories']>[number];

const NEEDS: Record<string, string> = {
  ai_grader: 'needs the AI grader',
  steps: 'needs a system that shares its steps',
};
/** Why some answers have no result here. */
const open = ({ score, needs }: Row) =>
  `${score.skipped} not checked${needs?.length ? `: ${needs.map((n) => NEEDS[n]).join(' and ')}` : ''}`;

function Card({
  row,
  href,
  chosen,
  mixed,
}: {
  row: Row;
  href: string;
  chosen: boolean;
  mixed: boolean;
}) {
  const { name, about, add } = CATEGORY[row.category];
  const { pass_rate: rate, low, high, passed, decided, failed, skipped } = row.score;
  const body = (
    <>
      <span className="category-name">{name}</span>
      <span className="soft">{about}</span>
      {rate !== null && low !== null && high !== null ? (
        <>
          <strong>{percent(rate)}</strong>
          <RangeBar rate={rate} low={low} high={high} />
          <span>Likely range {range(low, high)}</span>
          <span className="soft">
            {passed} of {decided} passed{failed > 0 && `, ${failed} failed`}
          </span>
          {skipped > 0 && <span className="soft">{open(row)}</span>}
        </>
      ) : skipped > 0 ? (
        <>
          <strong className="none">Not checked</strong>
          <span className="soft">
            {plural(skipped, 'answer')}: {open(row).split(': ')[1] ?? 'no clear result'}
          </span>
        </>
      ) : (
        <>
          <strong className="none">{mixed ? 'Not split up' : 'No checks yet'}</strong>
          <span className="soft">{mixed ? 'See the note below.' : add}</span>
        </>
      )}
    </>
  );
  return decided + skipped ? (
    <Link className="category" href={href} scroll={false} aria-current={chosen || undefined}>
      {body}
    </Link>
  ) : (
    <div className="category empty-category">{body}</div>
  );
}

/** What kind of check passed and failed. Each opens its answers below. */
export function Categories({
  subjects,
  chosen,
  href,
}: {
  subjects: S[];
  chosen: string;
  href: (category: string) => string;
}) {
  const mixed = subjects.reduce((sum, s) => sum + (s.not_split ?? 0), 0);
  const [first] = subjects;
  if (!first?.categories?.length) return null;
  return (
    <section className="panel stack">
      <h2>What was checked</h2>
      <p className="soft">
        Each check belongs to one category. An answer counts once in every category it has checks
        for. Choose one to see its answers.
      </p>
      {subjects.length === 1 ? (
        <ul className="categories">
          {first.categories.map((row) => (
            <li key={row.category}>
              <Card
                row={row}
                href={href(row.category)}
                chosen={chosen === row.category}
                mixed={mixed > 0}
              />
            </li>
          ))}
        </ul>
      ) : (
        <div className="scroll">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Category</th>
                {subjects.map((s) => (
                  <th key={s.subject} scope="col">
                    {s.subject}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {first.categories.map(({ category }, n) => (
                <tr key={category}>
                  <th scope="row">
                    <Link
                      className="link"
                      href={href(category)}
                      scroll={false}
                      aria-current={chosen === category || undefined}
                    >
                      {CATEGORY[category].name}
                    </Link>
                  </th>
                  {subjects.map((s) => {
                    const row = s.categories?.[n];
                    const { pass_rate: rate, low, high } = row?.score ?? {};
                    return (
                      <td key={s.subject} className="num">
                        {row && rate != null && low != null && high != null ? (
                          <>
                            {percent(rate)}
                            <p className="soft">
                              {range(low, high)}, {row.score.passed} of {row.score.decided}
                            </p>
                          </>
                        ) : row?.score.skipped ? (
                          'Not checked'
                        ) : (
                          'No checks'
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mixed > 0 && (
        <p>
          In {plural(mixed, 'answer')} the AI grader gave one result for several points together, so
          its result is in the score but in no category. Run the dataset again to see it split up.
        </p>
      )}
    </section>
  );
}
