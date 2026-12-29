'use client';

import { useState, type FormEvent } from 'react';

const KINDS = ['Chatbot', 'RAG app', 'Agent', 'MCP server', 'Model'];
const SECTORS = ['Banking and finance', 'Insurance', 'Healthcare', 'Something else'];
const TESTS = [
  'Accuracy',
  'Following our rules',
  'Prompt injection',
  'Data leaks',
  'Tool misuse',
  'Indian languages',
];

type Name = 'company' | 'email' | 'role' | 'kind' | 'sector' | 'tests';
type Problems = Partial<Record<Name, string>>;

function check(form: HTMLFormElement): Problems {
  const data = new FormData(form);
  const text = (name: Name) => String(data.get(name) ?? '').trim();
  const email = form.elements.namedItem('email') as HTMLInputElement;
  const found: Problems = {};
  if (!text('company')) found.company = 'Add your company name.';
  if (!text('email') || !email.validity.valid)
    found.email = 'Enter an email address like you@company.com.';
  if (!text('role')) found.role = 'Add your role.';
  if (!text('kind')) found.kind = 'Choose one.';
  if (!text('sector')) found.sector = 'Choose a sector.';
  if (!text('tests')) found.tests = 'Choose at least one.';
  return found;
}

/** Nothing receives this form yet, so it says so instead of pretending to send. */
export function PartnerForm() {
  const [problems, setProblems] = useState<Problems>({});
  const [checked, setChecked] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const found = check(form);
    setProblems(found);
    const first = Object.keys(found)[0];
    setChecked(!first);
    if (first) form.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  }

  const state = (name: Name) => ({
    name,
    'aria-invalid': Boolean(problems[name]),
    'aria-describedby': problems[name] ? `partner-${name}-problem` : undefined,
  });
  const problem = (name: Name) =>
    problems[name] && <em id={`partner-${name}-problem`}>{problems[name]}</em>;

  const field = (name: Name, label: string, more: React.ComponentProps<'input'> = {}) => (
    <div className="fld">
      <label htmlFor={`partner-${name}`}>{label}</label>
      <input id={`partner-${name}`} type="text" required {...more} {...state(name)} />
      {problem(name)}
    </div>
  );
  const pick = (name: Name, label: string, type: 'radio' | 'checkbox', options: string[]) => (
    <fieldset className="pick">
      <legend>{label}</legend>
      {options.map((option) => (
        <label key={option}>
          <input type={type} value={option} {...state(name)} />
          <span>{option}</span>
        </label>
      ))}
      {problem(name)}
    </fieldset>
  );

  return (
    <form
      aria-label="Build it with us"
      noValidate
      onSubmit={submit}
      onChange={() => setChecked(false)}
    >
      {field('company', 'Company', { autoComplete: 'organization' })}
      {field('email', 'Work email', { type: 'email', autoComplete: 'email' })}
      {field('role', 'Your role', { autoComplete: 'organization-title' })}
      {pick('kind', 'What kind of AI is it?', 'radio', KINDS)}
      <div className="fld">
        <label htmlFor="partner-sector">Sector</label>
        <select id="partner-sector" required defaultValue="" {...state('sector')}>
          <option value="">Choose one</option>
          {SECTORS.map((sector) => (
            <option key={sector}>{sector}</option>
          ))}
        </select>
        {problem('sector')}
      </div>
      {pick('tests', 'What should we test first?', 'checkbox', TESTS)}
      <div className="fld">
        <label htmlFor="partner-note">
          Anything else? <i>Optional</i>
        </label>
        <textarea id="partner-note" name="note" rows={3} />
      </div>
      <button className="btn" type="submit">
        Send
      </button>
      <p className="sent" role="status">
        {checked &&
          'Everything looks right, but this form isn’t connected yet, so nothing was sent.'}
      </p>
    </form>
  );
}
