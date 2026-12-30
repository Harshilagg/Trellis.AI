import type { Metadata } from 'next';
import { Claims } from '@/components/dashboard/claims';
import { Empty, Title } from '@/components/dashboard/title';
import { Trail } from '@/components/dashboard/trail';
import { Outcome, Tag } from '@/components/ui/tag';
import { api, read, type Schemas } from '@/lib/api/client';
import { plural } from '@/lib/format';
import { asked, CATEGORY, CHECK, plain, reason, sentence } from '@/lib/names';

export const metadata: Metadata = { title: 'One answer' };
const WHO: Record<string, string> = { user: 'User', assistant: 'System', system: 'Instructions' };

function Checks({ grades }: { grades: Schemas['GradeView'][] }) {
  return (
    <div className="scroll">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Check</th>
            <th scope="col">Category</th>
            <th scope="col">Result</th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {grades.map((g, n) => (
            <tr key={n}>
              <td className={g.point ? 'wide' : undefined}>
                {g.point
                  ? asked(g.point)
                  : (CHECK[g.grader] ?? plain(g.grader.replaceAll('_', ' ')))}
                {g.optional && <span className="soft"> (optional)</span>}
              </td>
              <td>{g.category ? CATEGORY[g.category].name : 'Several together'}</td>
              <td>
                {g.optional && g.outcome === 'failed' ? (
                  <Tag icon="dash">Missed</Tag>
                ) : (
                  <Outcome verdict={g.outcome} />
                )}
              </td>
              <td className="wide soft">{reason(g.reason)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Also({ grades }: { grades: Schemas['GradeView'][] }) {
  return (
    <>
      <h3>Also checked</h3>
      <div className="scroll">
        <table className="table stacked">
          <thead>
            <tr>
              <th scope="col">Ready-made check</th>
              <th scope="col">Result</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {grades.map((g) => (
              <tr key={g.ready}>
                <td>
                  {g.name}
                  <p className="soft">
                    {g.optional ? 'Shown beside the score' : 'Counts in the score'}
                  </p>
                </td>
                <td>
                  <Outcome verdict={g.outcome} />
                </td>
                <td className="wide">
                  <p className="soft">{reason(g.reason)}</p>
                  <Claims claims={g.claims ?? []} folded={g.outcome === 'passed'} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {grades.some((g) => g.claims?.length) && (
        <p className="soft">
          Code looked up every quote. Whether a claim is judged right is up to the AI grader, so
          read the quotes before you act on one answer.
        </p>
      )}
    </>
  );
}

export default async function OneAnswer({
  params,
}: {
  params: Promise<{ id: string; case: string }>;
}) {
  const { id, case: caseId } = await params;
  const client = await api();
  const [{ run }, views] = await Promise.all([
    read(client.GET('/api/v1/runs/{run_id}', { params: { path: { run_id: id } } })),
    read(
      client.GET('/api/v1/runs/{run_id}/cases/{case_id}', {
        params: { path: { run_id: id, case_id: caseId } },
      }),
    ),
  ]);
  const back = { href: `/evals/runs/${id}`, name: `Results of ${run.subjects.join(', ')}` };
  const first = views[0];
  if (!first)
    return (
      <>
        <Title title={`Case ${caseId}`} back={back} />
        <Empty title="Not asked yet" about="The run has not reached this case." />
      </>
    );
  const several = views.length > 1;
  return (
    <>
      <Title
        title={`Case ${caseId}`}
        about={several ? plural(views.length, 'answer') : undefined}
        back={back}
      />
      <div className="stack">
        <section className="panel stack">
          <h2>Question</h2>
          <p className="said">{first.question}</p>
          {first.expected_answer && (
            <>
              <h3>Expected answer</h3>
              <p className="said soft">{first.expected_answer}</p>
            </>
          )}
          {first.reference && (
            <>
              <h3>Reference passage</h3>
              <p className="said soft">{first.reference}</p>
            </>
          )}
          {first.quotes?.map((q) => (
            <div key={q} className="stack">
              <h3>From the official source</h3>
              <blockquote className="said soft">“{q}”</blockquote>
            </div>
          ))}
        </section>
        {views.map((v) => (
          <section key={`${v.subject} ${v.repeat}`} className="panel stack">
            <div className="panel-head">
              <h2>
                {several
                  ? `${v.subject}${(run.spec.repeats ?? 1) > 1 ? `, time ${v.repeat + 1}` : ''}`
                  : 'Answer'}
              </h2>
              <Outcome verdict={v.verdict} />
            </div>
            {v.error && <p>{sentence(v.error)}</p>}
            {v.transcript ? (
              <ol className="trail">
                {v.transcript.map((m, n) => (
                  <li key={n}>
                    <b>{WHO[m.role ?? ''] ?? m.role}</b>
                    <p>{m.content}</p>
                  </li>
                ))}
              </ol>
            ) : (
              v.answer != null && <p className="said">{v.answer}</p>
            )}
            {v.grades?.some((g) => !g.ready) && (
              <Checks grades={v.grades.filter((g) => !g.ready)} />
            )}
            {v.grades?.some((g) => g.ready) && <Also grades={v.grades.filter((g) => g.ready)} />}
            <Trail trace={v.trace} />
          </section>
        ))}
      </div>
    </>
  );
}
