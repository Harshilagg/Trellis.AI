'use client';

import { useActionState } from 'react';
import { Notice } from '@/components/ui/notice';
import { plain } from '@/lib/names';
import { askSystem, type TalkState } from '@/lib/systems';
import { Field, Submit } from './form';
import { Trail } from './trail';

export function Playground({ id, left }: { id: string; left: number }) {
  const [state, send] = useActionState<TalkState, FormData>(askSystem.bind(null, id), { said: [] });
  const now = state.said[0]?.reply.left_today ?? left;
  return (
    <div className="stack">
      <form className="form" action={send}>
        {state.error && (
          <Notice strong title="The question wasn’t sent">
            {state.error}
          </Notice>
        )}
        <Field
          label="Your question"
          name="question"
          hint={`${now} requests left today. Each question uses one, and starts a new conversation.`}
        >
          <textarea
            key={state.unsent ?? state.said.length}
            id="question"
            name="question"
            defaultValue={state.unsent}
            maxLength={20000}
            required
            aria-describedby="question-hint"
          />
        </Field>
        <div>
          <Submit busy="Waiting for the answer">Ask</Submit>
        </div>
      </form>
      <ol className="talk" aria-live="polite" aria-label="Answers, newest first">
        {state.said.map(({ question, reply }, n) => (
          <li key={state.said.length - n} className="panel">
            <h2>{question}</h2>
            {reply.ok ? (
              <>
                <p className="said">{reply.answer}</p>
                <p className="soft">Answered in {(reply.latency_ms / 1000).toFixed(1)} seconds</p>
              </>
            ) : (
              <p className="said">
                <b>No answer.</b>{' '}
                {plain(reply.reason.charAt(0).toUpperCase() + reply.reason.slice(1))}.
              </p>
            )}
            <Trail trace={reply.trace} />
          </li>
        ))}
      </ol>
    </div>
  );
}
