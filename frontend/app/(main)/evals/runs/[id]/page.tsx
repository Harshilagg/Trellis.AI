import type { Metadata } from 'next';
import Link from 'next/link';
import { Categories } from '@/components/dashboard/categories';
import { Filter, Pages } from '@/components/dashboard/filter';
import { ActionForm, Submit } from '@/components/dashboard/form';
import { ReadyScores } from '@/components/dashboard/ready-scores';
import { Refresh } from '@/components/dashboard/refresh';
import { RunProgress } from '@/components/dashboard/run-progress';
import { Title } from '@/components/dashboard/title';
import { RangeBar, Score } from '@/components/ui/score';
import { Outcome } from '@/components/ui/tag';
import { api, read, type Schemas } from '@/lib/api/client';
import { percent, plural, range, when, words } from '@/lib/format';
import { asked, CATEGORY, LANGUAGE, OPEN, plain, reason } from '@/lib/names';
import { one, paged, type QueryProps } from '@/lib/paging';
import { runLabel } from '@/lib/run-label';
import { makeReport } from '@/lib/runs';
import type { SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'Results' };

type S = Schemas['Score'];
const BY: Record<string, string> = {
  subsector: 'Area',
  task: 'Topic',
  language: 'Language',
  difficulty: 'Difficulty',
  behaviour: 'What was expected',
};
const SHOW: Record<string, { name: string; count: (s: S) => number }> = {
  failed: { name: 'Failed', count: (s) => s.failed + s.errors },
  not_answered: { name: 'Not answered', count: (s) => s.not_answered },
  skipped: { name: 'Not checked', count: (s) => s.skipped },
  passed: { name: 'Passed', count: (s) => s.passed },
};

const rate = (s: S) => (s.pass_rate === null ? 'No result yet' : percent(s.pass_rate));
const likely = (s: S) => (s.low === null || s.high === null ? '–' : range(s.low, s.high));

/** The answer first: one sentence, then the numbers behind it. */
function Verdict({ subject, complete }: { subject: Schemas['SubjectScore']; complete: boolean }) {
  const s = subject.overall;
  const asked = s.passed + s.failed + s.errors + s.skipped + s.not_answered;
  return (
    <section className="panel stack">
      <h2>{complete ? 'Score' : 'Score so far'}</h2>
      <Score score={s} counts={`answered ${asked - s.not_answered} of ${asked}`} />
      {s.low !== null && s.high !== null && (
        <p>
          {s.passed} of {plural(s.decided, 'answer')} passed. With other questions of the same kind,
          expect between {percent(s.low)} and {percent(s.high)}.
          {s.decided < 20 && ' So few cases can only give a rough idea.'}
        </p>
      )}
      <dl className="facts counts">
        {[
          ['Passed', s.passed],
          ['Failed', s.failed],
          ['Failed: error in the reply', s.errors],
          ['Not checked', s.skipped],
          ['Not answered: system unavailable', s.not_answered],
        ].map(([name, n]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{n}</dd>
          </div>
        ))}
      </dl>
      <p className="soft">
        “Not checked” and “not answered” are left out of the score.
        {subject.latency_p50_ms != null &&
          ` Usual time for an answer: ${(subject.latency_p50_ms / 1000).toFixed(1)} seconds.`}
      </p>
    </section>
  );
}

function SideBySide({ subjects }: { subjects: Schemas['SubjectScore'][] }) {
  const sorted = [...subjects].sort(
    (a, b) => (b.overall.pass_rate ?? -1) - (a.overall.pass_rate ?? -1),
  );
  return (
    <section className="panel stack">
      <h2>Models side by side</h2>
      <div className="scroll">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Score</th>
              <th scope="col">Likely range</th>
              <th scope="col">
                <span className="sr">As a bar</span>
              </th>
              <th scope="col">Passed</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(({ subject, overall: s }) => (
              <tr key={subject}>
                <td>{subject}</td>
                <td className="num">{rate(s)}</td>
                <td className="num">{likely(s)}</td>
                <td className="bar">
                  {s.pass_rate !== null && s.low !== null && s.high !== null && (
                    <RangeBar rate={s.pass_rate} low={s.low} high={s.high} />
                  )}
                </td>
                <td className="num">
                  {s.passed} of {s.decided}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="soft">Where the likely ranges overlap, the order can be chance.</p>
    </section>
  );
}

function Breakdown({ subject, named }: { subject: Schemas['SubjectScore']; named: boolean }) {
  const groups = Object.entries(BY).flatMap(([key, name]) => {
    const values = Object.entries(subject.by[key] ?? {});
    return values.length > 1 ? [{ key, name, values }] : [];
  });
  if (!groups.length || !subject.overall.decided) return null;
  return (
    <section className="panel stack">
      <h2>{named ? `${subject.subject}, by group` : 'By group'}</h2>
      {groups.map(({ key, name, values }) => (
        <div key={key} className="scroll">
          <table className="table">
            <thead>
              <tr>
                <th scope="col" className="wide">
                  {name}
                </th>
                <th scope="col">Score</th>
                <th scope="col">Likely range</th>
                <th scope="col">Passed</th>
              </tr>
            </thead>
            <tbody>
              {values.map(([value, s]) => (
                <tr key={value}>
                  <td className="wide">
                    {key === 'language' ? (LANGUAGE[value] ?? value) : words(value)}
                  </td>
                  <td className="num">{rate(s)}</td>
                  <td className="num">{likely(s)}</td>
                  <td className="num">
                    {s.passed} of {s.decided}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </section>
  );
}

type Category = Schemas['CheckCategory'];
/** How an answer did on one ready-made check. */
const ready = (c: Schemas['CaseView'], check: string) => c.grades?.find((g) => g.ready === check);

/** What went wrong, each reason once. With a category or a ready-made check, only its reasons. */
const why = (c: Schemas['CaseView'], category?: Category, check?: string) =>
  c.error
    ? [plain(c.error)]
    : [
        ...new Set(
          (c.grades ?? [])
            .filter(
              (g) =>
                check
                  ? g.ready === check
                  : g.outcome !== 'passed' &&
                    (!category || g.category === category) &&
                    !(g.ready && g.optional), // shown beside the score, not as a reason for it
            )
            .map(
              (g) =>
                (g.optional && !g.ready ? 'Optional point: ' : '') +
                (reason(g.reason) || asked(g.point ?? '')),
            ),
        ),
      ];
const short = (text: string, most = 220) =>
  text.length > most ? `${text.slice(0, most - 1)}…` : text;

export default async function RunResults({ params, searchParams }: SystemProps & QueryProps) {
  const { id } = await params;
  const query = await searchParams;
  const client = await api();
  const path = { params: { path: { run_id: id } } };
  const [view, status] = await Promise.all([
    read(client.GET('/api/v1/runs/{run_id}', path)),
    read(client.GET('/api/v1/status')),
  ]);
  const { run, progress } = view;
  const open = OPEN.includes(progress.state);
  const base = `/evals/runs/${id}`;
  const [results, answers, all] = progress.done
    ? await Promise.all([
        read(client.GET('/api/v1/runs/{run_id}/results', path)),
        read(client.GET('/api/v1/runs/{run_id}/cases', path)),
        read(client.GET('/api/v1/runs')),
      ])
    : [null, [], []];
  const subjects = results?.subjects ?? [];
  const many = run.subjects.length > 1;
  const named = one(query, 'category');
  const category = named in CATEGORY ? (named as Category) : undefined;
  const check = subjects[0]?.ready?.find((r) => r.check === one(query, 'check'));
  // with a category or a check, an answer's result is how it did there
  const outcome = (c: Schemas['CaseView']) =>
    check ? ready(c, check.check)?.outcome : category ? c.categories?.[category] : c.verdict;
  const part = check || category;
  const chosen = answers.filter(outcome);
  const kinds = Object.entries(SHOW).filter(([key]) => !part || key !== 'not_answered');
  const count = (key: string) =>
    part
      ? chosen.filter((c) => outcome(c) === key).length
      : subjects.reduce((sum, s) => sum + (SHOW[key]?.count(s.overall) ?? 0), 0);
  const only = check ? `check=${check.check}&` : category ? `category=${category}&` : '';
  const wanted = one(query, 'show');
  // the failures first: they are what a reader can act on
  const show = wanted in SHOW || wanted === 'all' ? wanted : count('failed') ? 'failed' : 'all';
  const list = paged(
    chosen.filter(
      (c) => show === 'all' || outcome(c) === show || (show === 'failed' && outcome(c) === 'error'),
    ),
    one(query, 'page'),
  );
  const others = all.filter((r) => r.run.id !== id && r.progress.done);
  return (
    <>
      <Title
        title={run.subjects.join(', ')}
        about={[
          `${run.pack_name}, ${plural(run.cases, 'case')}`,
          run.spec.release_label && `release ${run.spec.release_label}`,
          (run.spec.repeats ?? 1) > 1 && `each asked ${run.spec.repeats} times`,
          `started ${when(run.created_at)}`,
          run.judge ? `AI grader ${run.judge}` : 'no AI grader',
        ]
          .filter(Boolean)
          .join(' · ')}
        back={{ href: '/evals/runs', name: 'Runs' }}
      />
      {open && <Refresh seconds={progress.state === 'paused_for_quota' ? 30 : 3} />}
      <div className="stack">
        <RunProgress view={view} working={status.worker_running} />
        {many && subjects.length > 0 && <SideBySide subjects={subjects} />}
        {!many &&
          subjects.map((s) => (
            <Verdict key={s.subject} subject={s} complete={results?.complete ?? false} />
          ))}
        {results?.subjects.some((s) => s.overall.decided + s.overall.skipped > 0) && (
          <Categories
            subjects={subjects}
            chosen={check ? '' : (category ?? '')}
            href={(name) => `${base}?category=${name}#answers`}
          />
        )}
        <ReadyScores
          subjects={subjects}
          chosen={check?.check ?? ''}
          href={(id) => `${base}?check=${id}#answers`}
        />
        {results && (
          <section className="panel stack" id="answers">
            <div className="panel-head">
              <h2>
                {check
                  ? `Answers: ${check.name}`
                  : category
                    ? `Answers: ${CATEGORY[category].name.toLowerCase()}`
                    : 'Answers'}
              </h2>
              {part && (
                <Link className="link" href={`${base}#answers`} scroll={false}>
                  Show all answers
                </Link>
              )}
            </div>
            <Filter
              label="Which answers to show"
              now={show}
              options={[
                ...kinds.map(([value, { name }]) => ({
                  value,
                  name: `${name} (${count(value)})`,
                  href: `${base}?${only}show=${value}`,
                })),
                { value: 'all', name: `All (${chosen.length})`, href: `${base}?${only}show=all` },
              ]}
            />
            {list.total ? (
              <div className="scroll">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Question</th>
                      {many && <th scope="col">Model</th>}
                      <th scope="col">Result</th>
                      <th scope="col">Why</th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.items.map((c) => (
                      <tr key={`${c.case_id} ${c.subject} ${c.repeat}`}>
                        <td className="wide">
                          <Link className="link" href={`${base}/cases/${c.case_id}`}>
                            {short(c.question, 160)}
                          </Link>
                          {c.repeat > 0 && <span className="soft"> (time {c.repeat + 1})</span>}
                        </td>
                        {many && <td>{c.subject}</td>}
                        <td>
                          <Outcome verdict={outcome(c) ?? c.verdict} />
                        </td>
                        <td className="wide soft">
                          {why(c, category, check?.check).map((text, n) => (
                            <p key={n}>{short(text)}</p>
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="soft">No answers with this result.</p>
            )}
            <Pages list={list} href={(page) => `${base}?${only}show=${show}&page=${page}`} />
          </section>
        )}
        {subjects.map((s) => (
          <Breakdown key={s.subject} subject={s} named={many} />
        ))}
        {results && (
          <div className="cols">
            <section className="panel stack">
              <h2>Compare with an earlier run</h2>
              {others.length ? (
                <form className="form" action="/evals/compare">
                  <input type="hidden" name="after" value={id} />
                  <div className="field">
                    <label htmlFor="before">Earlier run</label>
                    <select id="before" name="before">
                      {others.map((r) => (
                        <option key={r.run.id} value={r.run.id}>
                          {runLabel(r.run)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <button className="btn quiet">Compare</button>
                  </div>
                </form>
              ) : (
                <p className="soft">After a second run you can compare the two here.</p>
              )}
            </section>
            <section className="panel stack">
              <h2>Make a report</h2>
              <p className="soft">
                One file with the score, what failed and how it was checked. It holds questions and
                answers, so share it with care.
              </p>
              <ActionForm action={makeReport.bind(null, id)}>
                <div className="row">
                  <Submit quiet busy="Making it" name="format" value="html">
                    HTML report
                  </Submit>
                  <Submit quiet busy="Making it" name="format" value="json">
                    JSON report
                  </Submit>
                </div>
              </ActionForm>
            </section>
          </div>
        )}
      </div>
    </>
  );
}
