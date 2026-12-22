'use client';

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { HOW, LANGUAGES } from '@/content/site-content';

const T = HOW.language;
const KEYS: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/** The same complaint in eight Indian languages, with what a grader must watch for in each. */
export function LanguageCard() {
  const [cur, setCur] = useState(0);
  const tabs = useRef<HTMLDivElement>(null);
  const focus = useRef(false);
  const l = LANGUAGES[cur]!;

  useEffect(() => {
    if (focus.current) {
      focus.current = false;
      (tabs.current?.children[cur] as HTMLElement | undefined)?.focus();
    }
  }, [cur]);

  const go = (i: number) => {
    focus.current = true;
    setCur(i);
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const d = KEYS[e.key];
    if (!d) return;
    e.preventDefault();
    go((cur + d + LANGUAGES.length) % LANGUAGES.length);
  };

  return (
    <div className="cd a2">
      <h3>{T.title}</h3>
      <p>{T.lede}</p>
      <div id="lp" role="tabpanel" aria-labelledby={`lt${cur}`}>
        <p className="big" lang={l[2]}>
          <span>{l[3]}</span>
        </p>
        <p className="ck">
          <b>{l[4]}</b>
          {l[5]}
        </p>
      </div>
      <div
        className="ls"
        id="ls"
        role="tablist"
        aria-label={T.tablistAria}
        ref={tabs}
        onKeyDown={onKey}
      >
        {LANGUAGES.map((q, j) => (
          <button
            key={q[0]}
            id={`lt${j}`}
            role="tab"
            data-i={j}
            aria-selected={j === cur}
            aria-controls="lp"
            tabIndex={j === cur ? 0 : -1}
            onClick={() => go(j)}
          >
            {q[0]}
          </button>
        ))}
      </div>
    </div>
  );
}
