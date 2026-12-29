import type { Metadata } from 'next';
import { Picture } from '@/components/site/picture';
import Link from 'next/link';
import { Head, List, Section, Start } from '@/components/site/page';
import { Tag } from '@/components/ui/tag';

export const metadata: Metadata = { title: 'Healthcare' };

export default function Healthcare() {
  return (
    <>
      <Head
        title="Healthcare, with your own cases"
        lead="You can test a patient assistant or a hospital help desk today, on cases you write. There are no ready-made healthcare cases yet."
      >
        <Start />
        <Link className="btn quiet" href="/docs/case-format">
          How to write a case
        </Link>
      </Head>
      <Section title="Where this stands">
        <div className="grid two">
          <div className="panel photo">
            <Picture name="healthcare" />
            <div>
              <h3>What you can test now</h3>
              <p className="soft">
                Appointments, bills, claims and general information: whether answers match your own
                policies, and whether the assistant hands over when it should.
              </p>
            </div>
          </div>
          <div className="panel">
            <h3>Ready-made healthcare cases</h3>
            <p className="soft">
              These are being prepared. None will be offered before it has been reviewed.
            </p>
            <Tag icon="dash">Planned</Tag>
          </div>
        </div>
      </Section>
      <Section title="Please don’t">
        <List
          icon="no"
          items={[
            'Put real patient data in a test case. Uploads are checked for some kinds of personal data, but the check can’t find names or record numbers reliably.',
            'Treat a good score as clinical approval. Answers are checked against your cases, which can’t show whether they are medically safe.',
          ]}
        />
      </Section>
    </>
  );
}
