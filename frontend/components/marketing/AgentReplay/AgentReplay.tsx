'use client';

import { useEffect, useReducer } from 'react';
import { BASE_ORDER, HOW, SCENARIOS } from '@/content/site-content';
import { FailFlower } from '../Symbols';

const T = HOW.agent;
const STEP_MS = 1100;

interface State {
  a: number;
  k: number;
  playing: boolean;
}
type Action = { t: 'scenario'; a: number } | { t: 'next' } | { t: 'play' } | { t: 'tick' };

const last = (a: number) => SCENARIOS[a]!.s.length - 1;
const go = (s: State) => (s.k < last(s.a) ? s.k + 1 : 0);

function reducer(s: State, x: Action): State {
  switch (x.t) {
    case 'scenario':
      return { a: x.a, k: 0, playing: false };
    case 'next':
      return { ...s, k: go(s), playing: false };
    case 'play':
      if (s.playing) return { ...s, playing: false };
      return { ...s, k: s.k === last(s.a) ? 0 : s.k, playing: true };
    case 'tick': {
      const k = go(s);
      return { ...s, k, playing: k !== last(s.a) };
    }
  }
}

/** Replay an example refund agent step by step under four different things going wrong. */
export function AgentReplay() {
  const [{ a, k, playing }, dispatch] = useReducer(reducer, { a: 1, k: 3, playing: false });

  useEffect(() => {
    if (!playing) return;
    const tm = setInterval(() => dispatch({ t: 'tick' }), STEP_MS);
    return () => clearInterval(tm);
  }, [playing]);

  const x = SCENARIOS[a]!;
  const v: Record<string, string> = { ...BASE_ORDER, ...x.o };
  x.s.slice(0, k + 1).forEach((q) => {
    if (q[2]) v[q[1]] = q[2];
  });
  const c = x.s[k]!;
  const end = k === x.s.length - 1;

  return (
    <div className="cd a3">
      <div className="t">
        <h3>{T.title}</h3>
        <p>{T.lede}</p>
        <div className="fa" id="fa" role="group" aria-label={T.groupAria}>
          {SCENARIOS.map((q, i) => (
            <button
              key={q.n}
              data-i={i}
              aria-pressed={i === a}
              onClick={() => dispatch({ t: 'scenario', a: i })}
            >
              {q.n}
            </button>
          ))}
        </div>
        <ol className="lg" id="lg">
          {x.s.map((q, i) => (
            <li key={i} className={`${i <= k ? 'd' : ''} ${q[4] && i <= k ? 'x' : ''}`}>
              <i>{q[4] && i <= k ? <FailFlower /> : null}</i>
              {q[0]}
            </li>
          ))}
        </ol>
        <div className="ot" id="ot" aria-live="polite">
          {end ? (
            <>
              <b>{x.v[0]}</b>
              {x.v[1]}
            </>
          ) : (
            T.step(k + 1, x.s.length)
          )}
        </div>
        <div className="rw">
          <button className="btn s" id="fw" onClick={() => dispatch({ t: 'next' })}>
            {end ? T.again : T.nextStep}
          </button>
          <button className="btn q s" id="py" onClick={() => dispatch({ t: 'play' })}>
            {playing ? T.pause : T.play}
          </button>
        </div>
      </div>
      <div className="ap" id="ap">
        <header>
          <span>{T.order}</span>
          <span>{T.orders}</span>
        </header>
        <dl>
          {Object.entries(v).map(([q, w]) => (
            <div key={q} className={q === c[1] ? (c[4] ? 'er' : 'ch') : ''}>
              <dt>{q}</dt>
              <dd>{w}</dd>
              {q === c[1] && c[4] ? <FailFlower /> : null}
            </div>
          ))}
        </dl>
        <footer>
          {T.actions.map((q) => (
            <span key={q} className={c[3] === q ? 'on' : ''}>
              {q}
            </span>
          ))}
        </footer>
      </div>
    </div>
  );
}
