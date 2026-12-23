'use client';

import { useRef, useState, type FormEvent } from 'react';

const NOTE = 'Product updates only.';

/** Waitlist form. TODO: connect to a form backend, then show a real confirmation. Until then it says nothing was sent. */
export function SignUp() {
  const input = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState(NOTE);
  const [invalid, setInvalid] = useState<boolean | undefined>(undefined);
  const submit = (e: FormEvent) => {
    e.preventDefault(); const i = input.current!, ok = !!i.value.trim() && i.checkValidity();
    setInvalid(!ok); setMsg(ok ? 'This form isn’t connected yet, so your email was not sent or saved.' : 'Enter an email address like you@company.com.'); if (!ok) i.focus();
  };
  return (
    <>
      <form className="jf" id="jf" noValidate onSubmit={submit}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="2" y="4" width="16" height="12" rx="2.5" /><path d="M2.5 6l7.5 5 7.5-5" /></svg>
        <input ref={input} id="em" name="email" type="email" autoComplete="email" placeholder="Enter your email" aria-label="Email address" aria-describedby="jm" aria-invalid={invalid} />
        <button className="btn">Join the waitlist</button>
      </form>
      <p className="jm" id="jm" role="status">{msg}</p>
    </>
  );
}
