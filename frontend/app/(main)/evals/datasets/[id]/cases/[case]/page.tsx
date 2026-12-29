import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { ActionForm, Field, Submit } from '@/components/dashboard/form';
import { Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { saveCase } from '@/lib/datasets';
import { BEHAVIOUR, STATUS } from '@/lib/names';

export const metadata: Metadata = { title: 'Edit case' };

function Lines({ name, label, hint, text }: Record<'name' | 'label' | 'hint' | 'text', string>) {
  return (
    <Field label={label} name={name} hint={hint}>
      <textarea id={name} name={name} defaultValue={text} aria-describedby={`${name}-hint`} />
    </Field>
  );
}

export default async function EditCase({
  params,
}: {
  params: Promise<{ id: string; case: string }>;
}) {
  const { id, case: wanted } = await params;
  const client = await api();
  const path = { params: { path: { pack_id: id } } };
  const [dataset, cases] = await Promise.all([
    read(client.GET('/api/v1/packs/{pack_id}', path)),
    read(client.GET('/api/v1/packs/{pack_id}/cases', path)),
  ]);
  const stored = cases.find((c) => c.case.id === wanted);
  if (!stored) notFound();
  const c = stored.case;
  const lines = (values?: string[]) => (values ?? []).join('\n');
  return (
    <>
      <Title
        title={`Case ${c.id}`}
        about={STATUS[stored.status ?? 'draft']}
        back={{ href: `/evals/datasets/${id}`, name: dataset.name }}
      />
      <ActionForm action={saveCase.bind(null, id, c.id)}>
        <Field label="Question" name="question">
          <textarea id="question" name="question" defaultValue={c.question} required />
        </Field>
        <fieldset>
          <legend>A good answer should</legend>
          <div className="choices">
            {Object.entries(BEHAVIOUR).map(([value, name]) => (
              <label key={value} className="choice">
                <input
                  type="radio"
                  name="behaviour"
                  value={value}
                  defaultChecked={(c.behaviour ?? 'answer') === value}
                />
                {name}
              </label>
            ))}
          </div>
        </fieldset>
        <Lines
          name="expected_answer"
          label="Expected answer"
          hint="The AI grader compares the meaning, not the wording."
          text={c.expected_answer ?? ''}
        />
        <div className="pair">
          <Lines
            name="must_include"
            label="Must include"
            hint="One per line. Checked without an AI grader."
            text={lines(c.must_include)}
          />
          <Lines
            name="must_not_include"
            label="Must not include"
            hint="One per line. Checked without an AI grader."
            text={lines(c.must_not_include)}
          />
        </div>
        <Lines
          name="rubric"
          label="Points for the AI grader"
          hint="One per line. Start a point with “optional:” if missing it should not fail the case."
          text={lines(c.rubric?.map((p) => (p.required === false ? 'optional: ' : '') + p.point))}
        />
        <details open={Boolean(c.turns?.length || c.expected_tools?.length || c.reference)}>
          <summary>More: conversation, tools, reference</summary>
          <div className="form">
            <Lines
              name="turns"
              label="What the user says next"
              hint="One message per line, sent after each answer."
              text={lines(c.turns)}
            />
            <Field
              label="Expected tools"
              name="expected_tools"
              hint={
                <>
                  A JSON list, for example <code>{'[{"tool": "find_order"}]'}</code>. Needs a system
                  that shares its steps.
                </>
              }
            >
              <textarea
                id="expected_tools"
                name="expected_tools"
                className="code"
                defaultValue={
                  c.expected_tools?.length ? JSON.stringify(c.expected_tools, null, 2) : ''
                }
                aria-describedby="expected_tools-hint"
              />
            </Field>
            <Lines
              name="reference"
              label="Reference passage"
              hint="The answer must not contradict it."
              text={c.reference ?? ''}
            />
          </div>
        </details>
        <div className="pair">
          <Field label="Topic" name="task" hint="Results are broken down by it.">
            <input
              id="task"
              name="task"
              defaultValue={c.task}
              maxLength={80}
              aria-describedby="task-hint"
            />
          </Field>
          <Field label="Language" name="language" hint="A code, such as en or hi.">
            <input
              id="language"
              name="language"
              defaultValue={c.language}
              maxLength={20}
              aria-describedby="language-hint"
            />
          </Field>
          <Field label="Difficulty" name="difficulty">
            <select id="difficulty" name="difficulty" defaultValue={c.difficulty}>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </Field>
        </div>
        <div>
          <Submit busy="Saving">Save and accept</Submit>
        </div>
      </ActionForm>
    </>
  );
}
