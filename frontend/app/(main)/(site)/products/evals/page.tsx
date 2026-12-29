import type { Metadata } from 'next';
import Link from 'next/link';
import { Head, List, Panel, SeeReport, Section, Start } from '@/components/site/page';
import { Tag } from '@/components/ui/tag';
import { BUILDING, PLANNED, TODAY } from '@/lib/site/features';

export const metadata: Metadata = { title: 'Evals' };

export default function Evals() {
  return (
    <>
      <Head
        title="Know what your AI gets wrong"
        lead="Evals asks your system the questions that matter to you, checks each answer against what you expect, and keeps the result so you can compare the next release."
      >
        <Start />
        <SeeReport />
      </Head>
      <Section title="Two ways in">
        <div className="grid two">
          <Panel title="Test my system">
            <p className="soft">
              Connect a chatbot, RAG app or agent over HTTP. It is tested from outside, through its
              own address, as a user would meet it. Any JSON API works, and so does the
              OpenAI-compatible format.
            </p>
            <Link className="link" href="/docs/connect-a-system">
              How to connect a system
            </Link>
          </Panel>
          <Panel title="Compare models">
            <p className="soft">
              Run the same cases on several hosted models, with your own model keys and a daily
              limit for each.
            </p>
            <Tag icon="clock">Being built</Tag>
          </Panel>
        </div>
      </Section>
      <Section
        title="What it checks"
        sub="Code does what code can do. An AI grader is optional, and only looks at what code can’t decide."
      >
        <div className="grid two">
          <Panel title="Checked by code">
            <List
              items={[
                'Words an answer must contain, or must not',
                'Which tools an agent used, how often, and with which values',
                'Whether a risky action waited for a person’s approval',
              ]}
            />
          </Panel>
          <Panel title="Checked by an AI grader">
            <List
              items={[
                'Whether the answer means the same as the expected one',
                'Whether it makes the points you listed, required or optional',
                'Whether it refused, or asked a question first, when it should have',
              ]}
            />
            <p className="soft">
              AI graders make mistakes, so every verdict comes with its reason.
            </p>
          </Panel>
        </div>
      </Section>
      <Section
        title="A result you can act on"
        sub="Outages don’t lower the score: when your system can’t be reached, the case is listed as not answered and can be asked again."
      >
        <List
          items={[
            'A score with its likely range, and results by task, language, difficulty and behaviour',
            'Every failed answer next to the right one, with the reason',
            'The steps an agent took, if it shares them',
            'A comparison with an earlier release, on the cases both answered',
            'HTML and JSON reports',
          ]}
        />
      </Section>
      <Section title="What works today, and what doesn’t yet">
        <div className="grid three">
          <Panel title="Today">
            <List items={TODAY} />
          </Panel>
          <Panel title="Being built">
            <List items={BUILDING} icon="clock" />
          </Panel>
          <Panel title="Planned">
            <List items={PLANNED} icon="dash" />
          </Panel>
        </div>
      </Section>
    </>
  );
}
