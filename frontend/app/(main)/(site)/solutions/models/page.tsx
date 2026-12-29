import type { Metadata } from 'next';
import Link from 'next/link';
import { Head, List, Section, Start } from '@/components/site/page';
import { Tag } from '@/components/ui/tag';

export const metadata: Metadata = { title: 'For teams building or choosing models' };

export default function Models() {
  return (
    <>
      <Head
        title="Choose a model on your own questions"
        lead="A public ranking says how a model does on someone else’s test. What matters is how it does on yours, and whether the difference between two models is real."
      >
        <Link className="btn" href="/evals/runs/new?compare=models" prefetch={false}>
          Compare models
        </Link>
        <Start />
        <Link className="btn quiet" href="/docs/reading-a-score">
          How to read a score
        </Link>
      </Head>
      <Section
        title="Today: any model with an address"
        sub="A model you serve yourself, or fine-tuned, can be connected like any other system in the OpenAI-compatible format. Run the same cases on two of them and compare."
      />
      <Section
        title="Today: several hosted models at once"
        sub="Run one dataset on the models set up on your computer, and read their scores side by side, each with its likely range. You see how many requests each has left today before you start."
      />
      <Section title="Next: your own choice of models">
        <div className="grid two">
          <div className="panel">
            <Tag icon="clock">Being built</Tag>
            <List
              icon="clock"
              items={[
                'Add any model with your own key, on a page instead of in a file',
                'Set a daily limit for each',
              ]}
            />
          </div>
          <div className="panel">
            <h3>Why there is no leaderboard here</h3>
            <p className="soft">
              We will publish one when its cases have been reviewed by experts. Until then, any
              ranking would claim more than we can show.
            </p>
          </div>
        </div>
      </Section>
    </>
  );
}
