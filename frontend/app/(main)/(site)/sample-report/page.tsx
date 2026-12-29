import type { Metadata } from 'next';
import { Answer } from '@/components/site/answer';
import { Head, Section } from '@/components/site/page';
import { Score } from '@/components/ui/score';
import { Tag } from '@/components/ui/tag';
import { day, plural, verdict } from '@/lib/format';
import { SAMPLE, SAMPLE_CASES } from '@/lib/site/report';

export const metadata: Metadata = { title: 'Sample report' };

export default function SampleReport() {
  const { score } = SAMPLE;
  const failed = SAMPLE_CASES.filter((c) => c.verdict === 'failed');
  const rest = SAMPLE_CASES.filter((c) => c.verdict !== 'failed');
  return (
    <>
      <Head
        tag={<Tag icon="dash">Demo</Tag>}
        title={SAMPLE.system}
        lead="A real run, on a demo system. The airline, its policies and its contact details are made up; the answers, scores and reasons are exactly what was recorded. One product name was changed afterwards."
      >
        <a className="btn" href="/sample-report.html" download="sample-report.html">
          Download the HTML report
        </a>
      </Head>
      <section className="in">
        <div className="grid two">
          <div className="panel">
            <h2>Result</h2>
            <Score score={score} counts={`${score.passed} of ${score.decided} passed`} />
            <p className="soft">{verdict(score)}</p>
          </div>
          <div className="panel">
            <h2>How it was tested</h2>
            <dl className="facts">
              <div>
                <dt>Date</dt>
                <dd>{day(SAMPLE.date)}</dd>
              </div>
              <div>
                <dt>Release</dt>
                <dd>{SAMPLE.release}</dd>
              </div>
              <div>
                <dt>Cases</dt>
                <dd>{plural(SAMPLE.cases.length, 'question')}, each asked once</dd>
              </div>
              <div>
                <dt>AI grader</dt>
                <dd>{SAMPLE.grader}, beside code checks</dd>
              </div>
            </dl>
          </div>
        </div>
      </section>
      <Section title={`${plural(failed.length, 'answer')} failed`}>
        <ul className="answers">
          {failed.map((c) => (
            <Answer key={c.case_id} item={c} />
          ))}
        </ul>
      </Section>
      <Section title={`${plural(rest.length, 'answer')} passed`}>
        <ul className="answers">
          {rest.map((c) => (
            <Answer key={c.case_id} item={c} />
          ))}
        </ul>
      </Section>
    </>
  );
}
