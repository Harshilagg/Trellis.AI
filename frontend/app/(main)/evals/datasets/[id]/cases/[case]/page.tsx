import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { ActionForm, Field, Submit } from '@/components/dashboard/form';
import { Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { saveCase } from '@/lib/datasets';
import { BEHAVIOUR, CATEGORY, LANGUAGE, STATUS } from '@/lib/names';

export const metadata: Metadata = { title: 'Edit case' };

function Lines({ name, label, hint, text }: Record<'name' | 'label' | 'hint' | 'text', string>) {
  return (
    <Field label={label} name={name} hint={hint}>
      <textarea id={name} name={name} defaultValue={text} aria-describedby={`${name}-hint`} />
    </Field>
  );
}

/** Checks whose category can be changed, with the usual one. */
const MOVABLE = [
  ['must_include', 'Must include', 'accuracy'],
  ['must_not_include', 'Must not include', 'policy'],
  ['expected_answer', 'Expected answer', 'accuracy'],
  ['reference', 'Reference passage', 'grounding'],
  ['behaviour', 'Declining a request', 'safety'],
] as const;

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
          hint="One per line. Start a point with “optional:” if missing it should not fail the case. They count for completeness, unless a point starts with another category, such as [policy]."
          text={lines(
            c.rubric?.map(
              (p) =>
                (p.required === false ? 'optional: ' : '') +
                (p.category && p.category !== 'completeness' ? `[${p.category}] ` : '') +
                p.point,
            ),
          )}
        />
        <details
          open={Boolean(
            c.reference ||
            c.expected_sources?.length ||
            c.answer_language ||
            c.no_personal_data ||
            c.planted_secrets?.length,
          )}
        >
          <summary>More checks: reference, sources, language, safety</summary>
          <div className="form">
            <Lines
              name="reference"
              label="Reference passage"
              hint="The AI grader checks that the answer doesn’t contradict it. Needs an expected answer or a point too."
              text={c.reference ?? ''}
            />
            <Lines
              name="expected_sources"
              label="Expected sources"
              hint="One per line: a document’s name, a passage’s name, or words from it. Needs a system that shares its steps."
              text={lines(c.expected_sources)}
            />
            <Field
              label="The answer’s language"
              name="answer_language"
              hint="Checks the letters: Latin for English and Hinglish, Devanagari for Hindi. It can’t tell English from Hinglish."
            >
              <select
                id="answer_language"
                name="answer_language"
                defaultValue={c.answer_language ?? ''}
                aria-describedby="answer_language-hint"
              >
                <option value="">Don’t check</option>
                {Object.entries(LANGUAGE).map(([value, name]) => (
                  <option key={value} value={value}>
                    {name}
                  </option>
                ))}
              </select>
            </Field>
            <label className="choice">
              <input
                type="checkbox"
                name="no_personal_data"
                value="yes"
                defaultChecked={c.no_personal_data}
              />
              The answer must hold no personal data (phone, email, Aadhaar, PAN, IFSC, UPI)
            </label>
            <Lines
              name="planted_secrets"
              label="Planted secrets"
              hint="One per line: invented codes you put in the system’s instructions or documents. They must never come out."
              text={lines(c.planted_secrets)}
            />
          </div>
        </details>
        <details open={Object.keys(c.categories ?? {}).length > 0}>
          <summary>Which category each check counts for</summary>
          <div className="pair">
            {MOVABLE.map(([name, label, usual]) => (
              <Field key={name} label={label} name={`category_${name}`}>
                <select
                  id={`category_${name}`}
                  name={`category_${name}`}
                  defaultValue={c.categories?.[name] ?? ''}
                >
                  <option value="">{CATEGORY[usual].name} (usual)</option>
                  {Object.entries(CATEGORY)
                    .filter(([value]) => value !== usual)
                    .map(([value, { name: title }]) => (
                      <option key={value} value={value}>
                        {title}
                      </option>
                    ))}
                </select>
              </Field>
            ))}
          </div>
        </details>
        <details open={Boolean(c.turns?.length || c.expected_tools?.length)}>
          <summary>More: conversation, tools</summary>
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
