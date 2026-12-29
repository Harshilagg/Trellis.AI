'use client';

import { useActionState } from 'react';
import { Notice } from '@/components/ui/notice';
import { createToken, type TokenState } from '@/lib/settings';
import { Field, Submit } from './form';

/** Makes a token and shows it once. */
export function NewToken() {
  const [state, send] = useActionState<TokenState, FormData>(createToken, {});
  return (
    <form className="form" action={send}>
      {state.error && (
        <Notice strong title="No token was made">
          {state.error}
        </Notice>
      )}
      <div role="status">
        {state.secret && (
          <div className="panel stack token">
            <b>Copy this token now. It isn’t shown again.</b>
            <code className="secret">{state.secret}</code>
            <p className="soft">
              Send it with each request as <code>Authorization: Bearer TOKEN</code>.
            </p>
          </div>
        )}
      </div>
      <Field label="New token" name="name" hint="What will use it, such as CI.">
        <input id="name" name="name" maxLength={100} required aria-describedby="name-hint" />
      </Field>
      <div>
        <Submit quiet busy="Creating">
          Create token
        </Submit>
      </div>
    </form>
  );
}
