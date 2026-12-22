'use client';

import { Fragment, useEffect, useRef, useState } from 'react';
import { HOW, ROUNDS } from '@/content/site-content';
import { FailFlower } from '../Symbols';

const T = HOW.wrong;

/** Spot the sentence that contradicts the source. Three rounds, with a running score. */
export function WrongSentence() {
  const [r, setR] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [pts, setPts] = useState(0);
  const [done, setDone] = useState(0);
  const next = useRef<HTMLButtonElement>(null);
  const focusNext = useRef(false);
  const x = ROUNDS[r]!;
  const p = picked;

  useEffect(() => {
    if (focusNext.current) {
      focusNext.current = false;
      next.current?.focus({ preventScroll: true });
    }
  }, [picked]);

  const pick = (i: number) => {
    if (p != null) return;
    setDone((d) => d + 1);
    if (i === x.b) setPts((v) => v + 1);
    focusNext.current = true;
    setPicked(i);
  };
  const onNext = () => {
    const nr = (r + 1) % 3;
    setR(nr);
    if (!nr) {
      setPts(0);
      setDone(0);
    }
    setPicked(null);
  };

  return (
    <div className="cd a1">
      <h3>{T.title}</h3>
      <p>{T.lede}</p>
      <div className="pap">
        <p className="src" id="src">
          {x.t + T.example}
          {x.d.map((l, i) => (
            <Fragment key={i}>
              {i > 0 && ' '}
              {p != null && i === x.h ? <mark>{l}</mark> : l}
            </Fragment>
          ))}
        </p>
        <p className="q" id="q">
          {x.q}
        </p>
        <div className="sn" id="sn">
          {x.a.map((l, i) => (
            <button
              key={`${r}-${i}`}
              data-i={i}
              disabled={p != null}
              className={p == null ? '' : i === x.b ? 'bad' : i === p ? 'miss' : ''}
              onClick={() => pick(i)}
            >
              <span>{l}</span>
              {p != null && i === x.b ? <FailFlower /> : null}
            </button>
          ))}
        </div>
        <div className="ft">
          <p id="fb" aria-live="polite">
            {p == null ? (
              done ? (
                T.found(pts, done)
              ) : (
                T.start
              )
            ) : (
              <>
                <b>{p === x.b ? T.hit : T.miss}</b> {x.w}
              </>
            )}
          </p>
          <button className="btn s" id="nx" disabled={p == null} ref={next} onClick={onNext}>
            {r === 2 && p != null ? T.again : T.next}
          </button>
        </div>
      </div>
    </div>
  );
}
