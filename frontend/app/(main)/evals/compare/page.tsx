import type { Metadata } from 'next';
import Link from 'next/link';
import { Empty, Title } from '@/components/dashboard/title';
import { Notice } from '@/components/ui/notice';
import { Score } from '@/components/ui/score';
import { Tag } from '@/components/ui/tag';
import { api, attempt, read, type Schemas } from '@/lib/api/client';
import { plural } from '@/lib/format';
import { one, type QueryProps } from '@/lib/paging';
import { runLabel } from '@/lib/run-label';

export const metadata: Metadata = { title: 'Compare' };

function Flips({
  title,
  flips,
  diff,
}: {
  title: string;
  flips: Schemas['Flip'][];
  diff: Schemas['RunComparison'];
}) {
  const broken = title === 'Broken';
  return (
    <section className="panel stack">
      <div className="panel-head">
        <h2>
          {title} ({flips.length})
        </h2>
        <Tag icon={broken ? 'no' : 'yes'}>{broken ? 'Passed before' : 'Failed before'}</Tag>
      </div>
      {flips.length ? (
        <ul className="stack">
          {flips.map((f) => (
            <li key={f.case_id} className="row">
              <span>{f.case_id}</span>
              <Link className="link" href={`/evals/runs/${diff.before}/cases/${f.case_id}`}>
                Before<span className="sr">: {f.case_id}</span>
              </Link>
              <Link className="link" href={`/evals/runs/${diff.after}/cases/${f.case_id}`}>
                After<span className="sr">: {f.case_id}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="soft">None.</p>
      )}
    </section>
  );
}

function Difference({ diff }: { diff: Schemas['RunComparison'] }) {
  const { score_before: a, score_after: b, fixed, broken } = diff;
  const same = !fixed.length && !broken.length;
  const points = ((b.pass_rate ?? 0) - (a.pass_rate ?? 0)) * 100;
  return (
    <>
      <Notice
        title={
          diff.gap_is_real
            ? `It really got ${points > 0 ? 'better' : 'worse'}`
            : same
              ? 'No case changed'
              : 'No clear difference'
        }
      >
        {!same &&
          `${points > 0 ? '+' : ''}${points.toFixed(1).replace('-', '−')} points: ${fixed.length} fixed, ${broken.length} broken. ${
            diff.gap_is_real
              ? 'Chance alone would rarely give this. '
              : 'This could be chance. More cases are needed to be sure. '
          }`}
        {plural(diff.cases_compared, 'case')} compared
        {diff.cases_left_out > 0 &&
          `, ${diff.cases_left_out} left out because only one run has them, they changed, or they have no result`}
        .
      </Notice>
      {diff.graded_differently && (
        <Notice title="The AI grader worked differently in these two runs">
          Another grader, or another way of asking it, was used. A changed result can come from the
          grading, not from your system. Run the earlier release again to be sure.
        </Notice>
      )}
      {!!diff.counted_differently?.length && (
        <Notice title="Different ready-made checks count in these two runs">
          {diff.counted_differently.join(', ')}. A changed result can come from the check, not from
          your system.
        </Notice>
      )}
      <div className="cols">
        <section className="panel stack">
          <h2>Before: {diff.subject_before}</h2>
          <Score score={a} counts={`${a.passed} of ${a.decided} passed`} />
        </section>
        <section className="panel stack">
          <h2>After: {diff.subject_after}</h2>
          <Score score={b} counts={`${b.passed} of ${b.decided} passed`} />
        </section>
      </div>
      <div className="cols">
        <Flips title="Broken" flips={broken} diff={diff} />
        <Flips title="Fixed" flips={fixed} diff={diff} />
      </div>
    </>
  );
}

export default async function Compare({ searchParams }: QueryProps) {
  const query = await searchParams;
  const client = await api();
  const runs = (await read(client.GET('/api/v1/runs'))).filter((r) => r.progress.done);
  if (runs.length < 2)
    return (
      <>
        <Title title="Compare" about="What changed between two runs." />
        <Empty
          title="You need two runs"
          about="Run the same dataset before and after a change, then see here what got better and what broke."
        >
          <Link className="btn" href="/evals/runs/new">
            New run
          </Link>
        </Empty>
      </>
    );
  const [before, after, subject] = ['before', 'after', 'model'].map((n) => one(query, n));
  const models = [
    ...new Set(runs.filter((r) => r.run.subjects.length > 1).flatMap((r) => r.run.subjects)),
  ].sort();
  const found =
    before && after
      ? await attempt(
          client.GET('/api/v1/compare', {
            params: { query: { before, after, subject: subject || undefined } },
          }),
        )
      : null;
  const options = runs.map((r) => (
    <option key={r.run.id} value={r.run.id}>
      {runLabel(r.run)}
    </option>
  ));
  return (
    <>
      <Title
        title="Compare"
        about="What changed between two runs, and whether it could be chance."
      />
      <div className="stack">
        <form className="form panel" action="/evals/compare" key={`${before} ${after} ${subject}`}>
          <div className="pair">
            <div className="field">
              <label htmlFor="before">Before</label>
              <select id="before" name="before" defaultValue={before || runs[1]?.run.id}>
                {options}
              </select>
            </div>
            <div className="field">
              <label htmlFor="after">After</label>
              <select id="after" name="after" defaultValue={after || runs[0]?.run.id}>
                {options}
              </select>
            </div>
          </div>
          {models.length > 0 && (
            <div className="field">
              <label htmlFor="model">Model, if a run has several</label>
              <select id="model" name="model" defaultValue={subject}>
                <option value="">Any</option>
                {models.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </div>
          )}
          <div>
            <button className="btn">Compare</button>
          </div>
        </form>
        {found &&
          (found.error !== undefined ? (
            <Notice strong title="These can’t be compared">
              {found.error}
            </Notice>
          ) : (
            <Difference diff={found.data} />
          ))}
      </div>
    </>
  );
}
