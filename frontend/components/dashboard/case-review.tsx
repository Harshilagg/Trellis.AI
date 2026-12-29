'use client';

import Link from 'next/link';
import { Tag } from '@/components/ui/tag';
import type { components } from '@/lib/api/schema';
import { decide } from '@/lib/datasets';
import { BEHAVIOUR, STATUS } from '@/lib/names';
import { ActionForm, Submit } from './form';

type Stored = components['schemas']['StoredClientCase'];
const ICON = { draft: 'clock', accepted: 'yes', rejected: 'no' } as const;

/** What a good answer does, in a few words. */
function expected({ case: c }: Stored): string {
  if (c.expected_answer) return c.expected_answer;
  if (c.must_include?.length) return `Must include: ${c.must_include.join(', ')}`;
  if (c.behaviour && c.behaviour !== 'answer') return BEHAVIOUR[c.behaviour] ?? c.behaviour;
  if (c.must_not_include?.length) return `Must not include: ${c.must_not_include.join(', ')}`;
  if (c.expected_tools?.length) return `Tools: ${c.expected_tools.map((t) => t.tool).join(', ')}`;
  return c.rubric?.map((p) => p.point).join('; ') ?? '';
}

/** Cases with a tick each, and what to do with the ticked ones. */
export function CaseReview({
  dataset,
  cases,
  waiting,
}: {
  dataset: string;
  cases: Stored[];
  waiting: number;
}) {
  return (
    <ActionForm action={decide.bind(null, dataset)}>
      <div className="scroll">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">
                <span className="sr">Tick</span>
              </th>
              <th scope="col">Question</th>
              <th scope="col">Expected</th>
              <th scope="col">State</th>
              <th scope="col">
                <span className="sr">Edit</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {cases.map((stored) => {
              const { id, question } = stored.case;
              const status = stored.status ?? 'draft';
              return (
                <tr key={id}>
                  <td>
                    <input type="checkbox" name="case" value={id} aria-label={`Tick ${id}`} />
                  </td>
                  <td className="wide">
                    {question}
                    <br />
                    <small className="soft">{id}</small>
                  </td>
                  <td className="wide soft">{expected(stored)}</td>
                  <td>
                    <Tag icon={ICON[status]}>{STATUS[status]}</Tag>
                  </td>
                  <td>
                    <Link
                      className="link"
                      href={`/evals/datasets/${dataset}/cases/${id}`}
                      aria-label={`Edit ${id}`}
                    >
                      Edit
                    </Link>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="row">
        <Submit busy="Saving" name="decision" value="accepted">
          Accept ticked
        </Submit>
        <Submit quiet busy="Saving" name="decision" value="rejected">
          Reject ticked
        </Submit>
        {waiting > 0 && (
          <Submit quiet busy="Saving" name="decision" value="accepted all">
            {`Accept all ${waiting}`}
          </Submit>
        )}
      </div>
    </ActionForm>
  );
}
