import type { Metadata } from 'next';
import Link from 'next/link';
import { Title } from '@/components/dashboard/title';
import { Tag } from '@/components/ui/tag';
import { api, read } from '@/lib/api/client';

export const metadata: Metadata = { title: 'First steps' };

export default async function FirstSteps() {
  const seen = await read((await api()).GET('/api/v1/overview'));
  const steps = [
    {
      name: 'Connect a system',
      about:
        'A chatbot, RAG app or agent that answers over HTTP. One greeting checks that it does.',
      done: seen.systems.length > 0,
      href: '/evals/systems/new',
    },
    {
      name: 'Add a dataset',
      about: 'Upload your own questions, or skip this and use the public sample.',
      done: seen.client_packs > 0,
      href: '/evals/datasets',
    },
    {
      name: 'Start a run',
      about:
        'You see how many requests it takes before anything is sent. Five cases are enough to try.',
      done: seen.runs.length > 0,
      href: '/evals/runs/new',
    },
  ];
  const next = steps.find((s) => !s.done);
  return (
    <>
      <Title
        title="First steps"
        about="From nothing to a first result. There is no account to create."
      />
      <ol className="steps-done">
        {steps.map((s, n) => (
          <li key={s.name} className="panel">
            <div>
              <h2>
                {n + 1}. {s.name}
              </h2>
              <p className="soft">{s.about}</p>
            </div>
            {s.done && <Tag icon="yes">Done</Tag>}
            <Link className={s === next ? 'btn' : 'btn quiet'} href={s.href}>
              {s.name}
            </Link>
          </li>
        ))}
      </ol>
    </>
  );
}
