'use client';

import { useActionState } from 'react';
import { useFormStatus } from 'react-dom';
import { Notice } from '@/components/ui/notice';

export interface FormState {
  error?: string;
  done?: string; // what was saved, when the page stays
}

export function Submit({
  children,
  busy,
  quiet = false,
  ...rest
}: {
  children: React.ReactNode;
  busy: string;
  quiet?: boolean;
  name?: string;
  value?: string;
}) {
  const { pending } = useFormStatus();
  return (
    <button className={quiet ? 'btn quiet' : 'btn'} disabled={pending} {...rest}>
      {pending ? busy : children}
    </button>
  );
}

export function Field({
  label,
  hint,
  name,
  children,
}: {
  label: string;
  hint?: React.ReactNode;
  name: string;
  children: React.ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {children}
      {hint && (
        <p className="hint" id={`${name}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

/** A form that shows what went wrong above its fields. */
export function ActionForm({
  action,
  children,
}: {
  action: (state: FormState, data: FormData) => Promise<FormState>;
  children: React.ReactNode;
}) {
  const [state, send] = useActionState(action, {});
  return (
    // React empties a form after its action; keep what was typed, in case it has to be corrected
    <form className="form" action={send} onReset={(event) => event.preventDefault()}>
      {state.error && (
        <Notice strong title="That didn’t work">
          {state.error}
        </Notice>
      )}
      <div role="status">{state.done && <Notice title={state.done} />}</div>
      {children}
    </form>
  );
}
