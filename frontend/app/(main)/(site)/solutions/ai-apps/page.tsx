import type { Metadata } from 'next';
import { Head, List, SeeReport, Section, Start, Steps } from '@/components/site/page';

export const metadata: Metadata = { title: 'For teams shipping AI apps' };

export default function AiApps() {
  return (
    <>
      <Head
        title="Check a release before customers see it"
        lead="A small change to a prompt, a model or a document can break answers that used to be right. Run the same cases on every release and see exactly which ones changed."
      >
        <Start />
        <SeeReport />
      </Head>
      <Section title="How a release check goes">
        <Steps
          items={[
            [
              'Write down what must stay right',
              'Take real questions your users ask, without their personal data. Say for each what a right answer must contain.',
            ],
            [
              'Run them on today’s release',
              'This is your baseline. Name the run after the release.',
            ],
            [
              'Change something, and run again',
              'You see each case that was fixed or broken, and whether the gap could be chance.',
            ],
          ]}
        />
      </Section>
      <Section title="Built for live systems">
        <List
          items={[
            'You set how many requests a day your system may get, and it never gets more.',
            'You are warned before a run on a production system.',
            'An agent gets each question only once, because repeating it could repeat an action.',
            'After five failures in a row a run stops, so a system that is down isn’t flooded.',
          ]}
        />
      </Section>
    </>
  );
}
