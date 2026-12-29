import type { Metadata } from 'next';
import Link from 'next/link';
import { Head, List, Panel, Section, Start } from '@/components/site/page';
import { Tag } from '@/components/ui/tag';
import { words } from '@/lib/format';
import { sampleFacts } from '@/lib/site/facts';

export const metadata: Metadata = { title: 'Datasets' };

const LANGUAGE: Record<string, string> = { en: 'English', hinglish: 'Hinglish', hi: 'Hindi' };

export default async function Data() {
  const { total, areas, languages, example } = await sampleFacts();
  return (
    <>
      <Head
        title="Datasets: what you test with"
        lead={`A dataset is a set of questions, each with how to check its answer. It is a part of Evals. Bring your own and keep it on your computer. To see how a good case looks, start with the public sample: ${total} questions about Indian banking, payments, lending and insurance.`}
      >
        <Start />
        <Link className="btn quiet" href="/docs/case-format">
          How to write a case
        </Link>
      </Head>
      <Section
        title="Your own datasets"
        sub="Your cases are never used to train models or to build other datasets."
      >
        <List
          items={[
            'Upload JSONL or CSV. Good rows are saved, and each refused row says why.',
            'Only cases you accept are run.',
            'Uploads are checked for things that look like personal data.',
            'A saved version never changes, so an old score can always be explained.',
          ]}
        />
      </Section>
      <Section
        title="The public sample"
        sub="Every case quotes the official text its answer comes from. The cases were checked against their sources. They have not been reviewed by outside experts."
      >
        <div className="grid two">
          <div className="panel">
            <h3>What is in it</h3>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Area</th>
                  <th scope="col">Cases</th>
                </tr>
              </thead>
              <tbody>
                {areas.map(([name, n]) => (
                  <tr key={name}>
                    <td>{words(name)}</td>
                    <td className="num">{n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="soft">
              {languages.map(([code, n]) => `${LANGUAGE[code] ?? code} ${n}`).join(', ')}.
            </p>
          </div>
          <div className="panel">
            <h3>One of them</h3>
            <p>{example.question}</p>
            <p className="soft">Right answer: {example.expected}</p>
            <blockquote className="soft">Source: “{example.quote}”</blockquote>
          </div>
        </div>
      </Section>
      <Section title="Larger sector packs">
        <Panel title="Planned">
          <p className="soft">
            Larger packs for each sector are planned. They are not part of what you can install
            today, because cases that everyone can read stop being a fair test.
          </p>
          <Tag icon="dash">Planned</Tag>
        </Panel>
      </Section>
    </>
  );
}
