'use client';

import Link from 'next/link';
import { useActionState, useState } from 'react';
import { Notice } from '@/components/ui/notice';
import { KIND } from '@/lib/names';
import { saveSystem, type SystemState, type Values } from '@/lib/systems';
import { Field, Submit } from './form';
import { TestResult } from './test-result';

/** Always in view for a system that can change things; others find it under Advanced. */
function Reset({
  address,
  setAddress,
  method,
  setMethod,
  advised,
}: {
  address: string;
  setAddress: (address: string) => void;
  method: string;
  setMethod: (method: string) => void;
  advised: boolean;
}) {
  return (
    <fieldset>
      <legend>Reset before each run{advised ? ' (recommended)' : ' (optional)'}</legend>
      <p className="hint" id="reset-about">
        {advised &&
          'This system can change things, so one run can affect the next. A reset lets every run start from the same data. '}
        It is called once before a run’s first question, and the run stops if it fails. Testing the
        connection doesn’t call it. Use it only on a test copy, because it may delete data.
      </p>
      <div className="pair">
        <Field
          label="Reset address"
          name="reset_address"
          hint="A path such as /reset, or a full address."
        >
          <input
            id="reset_address"
            name="reset_address" // not "reset": that would hide form.reset(), which React calls
            defaultValue={address}
            onChange={(e) => setAddress(e.target.value)}
            aria-describedby="reset_address-hint reset-about"
          />
        </Field>
        <Field label="Reset method" name="reset_method">
          <select
            id="reset_method"
            name="reset_method"
            defaultValue={method}
            onChange={(e) => setMethod(e.target.value)}
          >
            {['POST', 'PUT', 'PATCH', 'DELETE', 'GET'].map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </Field>
      </div>
    </fieldset>
  );
}

function Fields({
  values: v,
  hasKey,
  test,
}: {
  values: Values;
  hasKey: boolean;
  test: SystemState['test'];
}) {
  const [custom, setCustom] = useState(v.format === 'custom');
  // these fields keep a default value: React resets the form after saving, which a menu with a
  // fixed value does not survive
  const [kind, setKind] = useState(v.kind);
  const [address, setAddress] = useState(v.reset_address ?? '');
  const [method, setMethod] = useState(v.reset_method ?? 'POST');
  const acts = kind === 'agent' || kind === 'mcp';
  const reset = <Reset {...{ address, setAddress, method, setMethod, advised: acts }} />;
  const places = custom ? (test?.answer_places ?? []) : [];
  return (
    <>
      <div className="pair">
        <Field label="Name" name="name">
          <input id="name" name="name" defaultValue={v.name} maxLength={100} required />
        </Field>
        <Field label="What it is" name="kind">
          <select
            id="kind"
            name="kind"
            defaultValue={v.kind}
            onChange={(e) => setKind(e.target.value)}
          >
            {['chatbot', 'rag', 'agent', 'mcp', 'model'].map((k) => (
              <option key={k} value={k}>
                {KIND[k]}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <fieldset>
        <legend>Which copy is this?</legend>
        <div className="choices">
          <label className="choice">
            <input
              type="radio"
              name="environment"
              value="test"
              defaultChecked={v.environment !== 'production'}
            />
            A test copy
          </label>
          <label className="choice">
            <input
              type="radio"
              name="environment"
              value="production"
              defaultChecked={v.environment === 'production'}
            />
            Production, with real users
          </label>
        </div>
      </fieldset>
      <fieldset>
        <legend>How it takes a question</legend>
        <div className="choices">
          <label className="choice">
            <input
              type="radio"
              name="format"
              value="openai"
              checked={!custom}
              onChange={() => setCustom(false)}
            />
            OpenAI-compatible
          </label>
          <label className="choice">
            <input
              type="radio"
              name="format"
              value="custom"
              checked={custom}
              onChange={() => setCustom(true)}
            />
            Custom JSON
          </label>
        </div>
      </fieldset>
      <Field
        label="Address"
        name="url"
        hint={
          custom
            ? 'The full address your app sends questions to.'
            : 'It usually ends in /v1 or /chat/completions.'
        }
      >
        <input
          id="url"
          name="url"
          type="url"
          defaultValue={v.url}
          required
          aria-describedby="url-hint"
        />
      </Field>
      <div className="pair">
        <Field
          label="Key"
          name="key"
          hint={
            hasKey
              ? 'A key is saved. Leave this empty to keep it.'
              : 'Leave empty if it needs none. It is saved safely and never shown again.'
          }
        >
          <input
            id="key"
            name="key"
            type="password"
            autoComplete="off"
            aria-describedby="key-hint"
          />
        </Field>
        {!custom && (
          <Field label="Model name" name="model" hint="What your system calls it in a request.">
            <input
              id="model"
              name="model"
              defaultValue={v.model}
              required
              aria-describedby="model-hint"
            />
          </Field>
        )}
      </div>
      {places.length > 0 && (
        <fieldset className="panel">
          <legend>Which of these is the answer?</legend>
          {places.map((p, n) => (
            <label key={p.path} className="choice block">
              <input type="radio" name="place" value={p.path} defaultChecked={n === 0} />
              <span>
                {p.text}
                <br />
                <code className="soft">{p.path}</code>
              </span>
            </label>
          ))}
        </fieldset>
      )}
      {acts && reset}
      <details open={test ? !test.ok && !places.length : false}>
        <summary>Advanced</summary>
        <div className="form">
          {custom && (
            <>
              <Field
                label="Request template"
                name="template"
                hint={
                  <>
                    JSON with <code>{'{question}'}</code> where the question goes. You can also use{' '}
                    <code>{'{history}'}</code>, <code>{'{session_id}'}</code>,{' '}
                    <code>{'{system_prompt}'}</code> and <code>{'{context}'}</code>.
                  </>
                }
              >
                <textarea
                  id="template"
                  name="template"
                  className="code"
                  defaultValue={v.template}
                  aria-describedby="template-hint"
                />
              </Field>
              <div className="pair">
                <Field
                  label="Answer location"
                  name="answer"
                  hint="Leave empty to let the test find it. Example: $.data.reply"
                >
                  <input
                    id="answer"
                    name="answer"
                    defaultValue={v.answer}
                    aria-describedby="answer-hint"
                  />
                </Field>
                <Field label="Request method" name="method">
                  <select id="method" name="method" defaultValue={v.method}>
                    {['POST', 'GET', 'PUT', 'PATCH'].map((m) => (
                      <option key={m}>{m}</option>
                    ))}
                  </select>
                </Field>
              </div>
            </>
          )}
          <div className="pair">
            <Field
              label="Steps location"
              name="trace"
              hint="Where the reply lists what an agent did, if it does."
            >
              <input id="trace" name="trace" defaultValue={v.trace} aria-describedby="trace-hint" />
            </Field>
            <Field label="Daily limit" name="cap" hint="Requests in 24 hours, including tests.">
              <input
                id="cap"
                name="cap"
                type="number"
                min={1}
                max={100000}
                defaultValue={v.cap}
                required
                aria-describedby="cap-hint"
              />
            </Field>
            <Field label="Key header" name="header">
              <input id="header" name="header" defaultValue={v.header} />
            </Field>
            <Field
              label="Text before the key"
              name="prefix"
              hint="Used only in the Authorization header."
            >
              <input
                id="prefix"
                name="prefix"
                defaultValue={v.prefix}
                aria-describedby="prefix-hint"
              />
            </Field>
            <Field label="Wait at most (seconds)" name="wait">
              <input
                id="wait"
                name="wait"
                type="number"
                min={1}
                max={600}
                defaultValue={v.wait}
                required
              />
            </Field>
          </div>
          {!acts && reset}
          <Field
            label="System prompt"
            name="system_prompt"
            hint="Sent with every question. Most connected apps have their own, so leave this empty."
          >
            <textarea
              id="system_prompt"
              name="system_prompt"
              defaultValue={v.system_prompt}
              aria-describedby="system_prompt-hint"
            />
          </Field>
          <Field label="Context" name="context" hint="Extra text sent with every question.">
            <textarea
              id="context"
              name="context"
              defaultValue={v.context}
              aria-describedby="context-hint"
            />
          </Field>
          <label className="choice">
            <input type="checkbox" name="steps" defaultChecked={v.steps !== 'off'} />
            Keep the steps it took, so you can read them in results
          </label>
        </div>
      </details>
    </>
  );
}

export function SystemForm({ start }: { start: SystemState }) {
  const [state, send] = useActionState(saveSystem, start);
  return (
    <div className="stack">
      {state.error && (
        <Notice strong title={state.id && !start.id ? 'Saved, but not tested' : 'That didn’t work'}>
          {state.error}
        </Notice>
      )}
      {state.test && <TestResult test={state.test} />}
      {state.test?.ok && state.id && (
        <div className="row">
          <Link className="btn" href={`/evals/systems/${state.id}/playground`}>
            Ask it a question
          </Link>
          <Link className="btn quiet" href={`/evals/systems/${state.id}`}>
            Open the system
          </Link>
        </div>
      )}
      <form className="form" action={send}>
        <div className="form" key={state.turn}>
          <Fields values={state.values} hasKey={state.hasKey ?? false} test={state.test} />
        </div>
        <div className="row">
          <Submit busy="Testing the connection">Save and test connection</Submit>
          <span className="soft">Sends one short greeting.</span>
        </div>
      </form>
    </div>
  );
}
