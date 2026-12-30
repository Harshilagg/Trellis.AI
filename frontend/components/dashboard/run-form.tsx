'use client';

import Link from 'next/link';
import { useActionState, useState } from 'react';
import { Notice } from '@/components/ui/notice';
import type { components } from '@/lib/api/schema';
import type { Catalogue, Chosen } from '@/lib/checks';
import { plural, words } from '@/lib/format';
import { plain, provider, sentence } from '@/lib/names';
import { planRun, type PlanState } from '@/lib/runs';
import { SAMPLE } from '@/lib/sample';
import { ChecksFields } from './checks';
import { Field, Submit } from './form';

type Schemas = components['schemas'];
type Model = Schemas['ModelInfo'];
export interface RunChoices {
  systems: { id: string; name: string }[];
  models: Model[]; // only those that can be asked now
  graders: { own: Model | null; sample: Model | null };
  allowed: string[]; // providers that may see the user's data
  datasets: {
    id: string;
    name: string;
    accepted: number;
    versions: Schemas['PackVersion'][];
    checks: Chosen[];
  }[];
  checks: Catalogue;
  sample: { sector: string; areas: { name: string; cases: number }[] };
}
export interface RunStart {
  compare: boolean;
  system: string;
  dataset: string;
}
const FOR = { target: 'System', model: 'Model', judge: 'AI grader' };

function EstimateView({ estimate: e }: { estimate: Schemas['Estimate'] }) {
  return (
    <section className="panel stack" aria-label="Estimate">
      <h2>What this run takes</h2>
      <p>
        {plural(e.cases, 'case')}, {plural(e.answers, 'answer')}.{' '}
        {e.days === 1
          ? 'It fits in what is left of today’s limits.'
          : `It takes about ${e.days} days at the daily limits, and goes on by itself.`}
      </p>
      <div className="scroll">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Sent to</th>
              <th scope="col">What it is</th>
              <th scope="col">Requests</th>
              <th scope="col">Left today</th>
              <th scope="col">Days</th>
            </tr>
          </thead>
          <tbody>
            {e.requests.map((r) => (
              <tr key={`${r.purpose} ${r.name}`}>
                <td>{r.name}</td>
                <td>{FOR[r.purpose]}</td>
                <td className="num">{r.requests}</td>
                <td className="num">
                  {r.left_today} of {r.daily_limit}
                </td>
                <td className="num">{r.days}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {e.warnings?.map((w) => (
        <Notice key={w} title={sentence(w)} />
      ))}
    </section>
  );
}

export function RunForm({ choices, start }: { choices: RunChoices; start: RunStart }) {
  const { systems, models, graders, allowed, datasets, sample, checks } = choices;
  const [state, send] = useActionState<PlanState, FormData>(planRun, { turn: 0 });
  const [compare, setCompare] = useState(start.compare);
  const [dataset, setDataset] = useState(start.dataset === 'sample' ? '' : start.dataset);
  const [grading, setGrading] = useState(false);
  const [asOf, setAsOf] = useState(-1); // the estimate that a later change made out of date
  const estimate = asOf === state.turn ? undefined : state.estimate;

  const own = !compare || Boolean(dataset);
  const grader = own ? graders.own : graders.sample;
  const used = datasets.find((d) => d.id === dataset.split('@')[0]);
  const barred = own && grader && !allowed.includes(grader.provider);
  const total = sample.areas.reduce((sum, a) => sum + a.cases, 0);
  return (
    <form
      className="form"
      action={send}
      onChange={() => setAsOf(state.turn)}
      onReset={(event) => event.preventDefault()}
    >
      <fieldset>
        <legend>What do you want to do?</legend>
        <div className="choices">
          <label className="choice">
            <input
              type="radio"
              name="what"
              value="system"
              checked={!compare}
              onChange={() => setCompare(false)}
            />
            Test my system
          </label>
          <label className="choice">
            <input
              type="radio"
              name="what"
              value="models"
              checked={compare}
              onChange={() => setCompare(true)}
            />
            Compare models
          </label>
        </div>
      </fieldset>

      {!compare &&
        (systems.length ? (
          <fieldset>
            <legend>System</legend>
            <div className="choices">
              {systems.map((s) => (
                <label key={s.id} className="choice">
                  <input
                    type="radio"
                    name="system"
                    value={s.id}
                    defaultChecked={s.id === start.system || systems.length === 1}
                    required
                  />
                  {s.name}
                </label>
              ))}
            </div>
          </fieldset>
        ) : (
          <Notice
            title="No system is ready"
            action={
              <Link className="btn" href="/evals/systems/new">
                Connect a system
              </Link>
            }
          >
            Connect one first, or compare models instead.
          </Notice>
        ))}
      {compare &&
        (models.length ? (
          <fieldset>
            <legend>Models</legend>
            <div className="choices">
              {models.map((m) => (
                <label key={m.name} className="choice block">
                  <input type="checkbox" name="model" value={m.name} />
                  <span>
                    {m.name}
                    <br />
                    <small className="soft">
                      {m.left} of {m.limit} requests left today
                      {!allowed.includes(m.provider) && '. Only with the public sample'}
                    </small>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        ) : (
          <Notice
            title="No model is set up"
            action={
              <Link className="btn" href="/evals/models">
                How to set one up
              </Link>
            }
          >
            Models need a key of yours on this computer.
          </Notice>
        ))}

      <Field
        label="Your dataset"
        name="dataset"
        hint={
          datasets.length ? 'Only accepted cases run.' : 'You have none yet. Use the sample below.'
        }
      >
        <select
          id="dataset"
          name="dataset"
          value={dataset}
          onChange={(e) => setDataset(e.target.value)}
          aria-describedby="dataset-hint"
        >
          <option value="">None</option>
          {datasets.map((d) => [
            <option key={d.id} value={d.id} disabled={!d.accepted}>
              {d.name}: {d.accepted ? `${d.accepted} accepted` : 'nothing accepted yet'}
            </option>,
            ...d.versions.map((v) => (
              <option key={`${d.id}@${v.version}`} value={`${d.id}@${v.version}`}>
                {d.name}, version {v.version}: {v.cases}
              </option>
            )),
          ])}
        </select>
      </Field>
      <fieldset>
        <legend>
          Trellis datasets: {SAMPLE} ({total})
        </legend>
        <input type="hidden" name="sector" value={sample.sector} />
        <input type="hidden" name="areas" value={sample.areas.length} />
        <div className="choices">
          {sample.areas.map((a) => (
            <label key={a.name} className="choice">
              <input
                type="checkbox"
                name="area"
                value={a.name}
                defaultChecked={start.dataset === 'sample'}
              />
              {words(a.name)} ({a.cases})
            </label>
          ))}
        </div>
      </fieldset>

      <div className="pair">
        <Field label="Release" name="release" hint="Optional. To follow scores over time.">
          <input
            id="release"
            name="release"
            maxLength={100}
            placeholder="1.4"
            aria-describedby="release-hint"
          />
        </Field>
        <Field label="Use at most this many cases" name="most" hint="Empty means all.">
          <input id="most" name="most" type="number" min={1} aria-describedby="most-hint" />
        </Field>
      </div>

      <fieldset>
        <legend>AI grader</legend>
        <label className="choice">
          <input
            type="checkbox"
            name="grader"
            checked={grading && Boolean(grader?.ready)}
            disabled={!grader?.ready}
            onChange={(e) => setGrading(e.target.checked)}
          />
          Also check answers with an AI grader
        </label>
        <p className="soft">
          {grader?.ready
            ? `${grader.name} at ${provider(grader.provider)}. Needed for expected answers, points and the ready-made checks marked “AI grader”, not for fixed words.`
            : 'No AI grader is set up, so only fixed words, tools and formats are checked. That is enough for the public sample.'}
        </p>
        {grading && barred && (
          <Notice
            title={`${provider(grader.provider)} may not see your data yet`}
            action={
              <Link className="link" href="/evals/settings">
                Open settings
              </Link>
            }
          >
            The grader reads your questions and answers, and for some ready-made checks the passages
            and steps of your system. Allow the provider first.
          </Notice>
        )}
      </fieldset>

      <fieldset>
        <legend>Ready-made checks</legend>
        {/* a new dataset brings its own */}
        <ChecksFields key={used?.id ?? ''} catalogue={checks} chosen={used?.checks ?? []} folded />
      </fieldset>

      <details>
        <summary>More options</summary>
        <div className="form">
          <Field
            label="Ask each case this many times"
            name="repeats"
            hint="More than once shows whether answers change from one time to the next."
          >
            <input
              id="repeats"
              name="repeats"
              type="number"
              min={1}
              max={10}
              defaultValue={1}
              aria-describedby="repeats-hint"
            />
          </Field>
          <Field label="System prompt" name="system_prompt" hint="Instead of the system’s own.">
            <textarea
              id="system_prompt"
              name="system_prompt"
              aria-describedby="system_prompt-hint"
            />
          </Field>
          <Field label="Context" name="context" hint="Extra text sent with every question.">
            <textarea id="context" name="context" aria-describedby="context-hint" />
          </Field>
        </div>
      </details>

      <div className="stack" aria-live="polite">
        {state.error && asOf !== state.turn && (
          <Notice strong title="That didn’t work">
            {plain(state.error)}
          </Notice>
        )}
        {estimate && <EstimateView estimate={estimate} />}
      </div>
      <div className="row">
        {estimate && (
          <Submit busy="Starting" name="do" value="start">
            Start the run
          </Submit>
        )}
        <Submit quiet={Boolean(estimate)} busy="Working it out" name="do" value="estimate">
          {estimate ? 'Estimate again' : 'Show the estimate'}
        </Submit>
        {!estimate && <span className="soft">Nothing is sent yet.</span>}
      </div>
    </form>
  );
}
