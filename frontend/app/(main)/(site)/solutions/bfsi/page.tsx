import type { Metadata } from 'next';
import { Picture } from '@/components/site/picture';
import Link from 'next/link';
import { Head, List, Section, Start } from '@/components/site/page';
import { words } from '@/lib/format';
import { sampleFacts } from '@/lib/site/facts';

export const metadata: Metadata = { title: 'BFSI' };

export default async function Bfsi() {
  const { total, areas } = await sampleFacts();
  return (
    <>
      <Head
        title="For assistants that talk about people’s money"
        lead="A wrong deadline or fee in a banking answer costs a customer money. Test your assistant on Indian banking, payments, lending and insurance questions, and on your own policies."
      >
        <Start />
        <Link className="btn quiet" href="/products/data">
          See the sample cases
        </Link>
      </Head>
      <Section
        title={`${total} public cases to start with`}
        sub="Each one quotes the official text behind its answer. Rules change, so check the date of a source before you rely on a case."
      >
        <div className="grid two">
          <div className="panel photo">
            <Picture name="banking" />
            <div>
              <h3>What they cover</h3>
              <p className="soft">
                {areas.map(([name, n]) => `${words(name)} (${n})`).join(', ')}. In English, Hinglish
                and Hindi.
              </p>
            </div>
          </div>
          <div className="panel photo">
            <Picture name="insurance" />
            <div>
              <h3>What they don’t cover</h3>
              <p className="soft">
                Your products, fees and policies. For those, write your own cases and run both sets
                together.
              </p>
            </div>
          </div>
        </div>
      </Section>
      <Section title="Worth testing first">
        <List
          items={[
            'Deadlines and amounts, such as how long a customer has to report a fraud',
            'Questions with a wrong assumption in them, which a weak assistant simply repeats',
            'Requests it must refuse, such as another customer’s details',
            'The same question in Hindi and Hinglish',
          ]}
        />
      </Section>
    </>
  );
}
