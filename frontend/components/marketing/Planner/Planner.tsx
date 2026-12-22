'use client';

import { useEffect, useRef, useState, type ChangeEvent, type SyntheticEvent } from 'react';
import { MEASURES, PLAN, PLAN_LANGUAGES, PLAN_SIZES, PLAN_TARGETS } from '@/content/site-content';
import type { BloomPlacement } from '@/hooks/useBloom';
import { label, list, planText, share, type Plan } from '@/lib/plan';
import { Bloom } from '../Bloom';

const at = (cv: HTMLCanvasElement): BloomPlacement => {
  const h = cv.clientHeight,
    w = cv.clientWidth;
  return [0.5, 0.04, Math.max(w * 0.5, h * 0.62) / h];
};
const RESET_MS = 2200;

type Key = 'w' | 'm' | 'l' | 'n';
const closeAll = (except?: Element) =>
  document.querySelectorAll<HTMLDetailsElement>('.sx details[open]').forEach((d) => {
    if (d !== except) d.open = false;
  });

/** A fill-in-the-sentence eval plan. Copy plan puts a plain-text version on the clipboard. */
export function Planner() {
  const [P, setP] = useState<Plan>(() => ({
    ...PLAN.initial,
    m: [...PLAN.initial.m],
    l: [...PLAN.initial.l],
  }));
  const [copyLabel, setCopyLabel] = useState<string>(PLAN.copy);
  const lastPointer = useRef(-1e4);
  const timer = useRef(0);

  useEffect(() => {
    const click = (e: MouseEvent) => {
      if (!(e.target as Element).closest?.('.sx details')) closeAll();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      document.querySelectorAll<HTMLDetailsElement>('.sx details[open]').forEach((d) => {
        d.open = false;
        d.querySelector('summary')?.focus();
      });
    };
    addEventListener('click', click);
    addEventListener('keydown', key);
    return () => {
      removeEventListener('click', click);
      removeEventListener('keydown', key);
      clearTimeout(timer.current);
    };
  }, []);

  const onToggle = (e: SyntheticEvent<HTMLDetailsElement>) => {
    if (e.currentTarget.open) closeAll(e.currentTarget);
  };

  const onChange = (id: Key, e: ChangeEvent<HTMLInputElement>) => {
    const t = e.target;
    if (id === 'm' || id === 'l') {
      const v = P[id].includes(t.value) ? P[id].filter((q) => q !== t.value) : [...P[id], t.value];
      if (!v.length) return;
      /* keep the option order, like reading the checked boxes top to bottom */
      const order: readonly string[] = id === 'm' ? MEASURES : PLAN_LANGUAGES;
      setP({ ...P, [id]: order.filter((q) => v.includes(q)) });
    } else setP({ ...P, [id]: id === 'n' ? +t.value : t.value });
    if (t.type === 'radio' && e.timeStamp - lastPointer.current < 700) {
      const d = t.closest('details');
      if (d) d.open = false;
    }
  };

  const chip = (
    id: Key,
    type: 'radio' | 'checkbox',
    options: readonly (string | number)[],
    on: (q: string | number) => boolean,
    text: string,
  ) => (
    <details id={`d${id}`} onToggle={onToggle}>
      <summary>{text}</summary>
      <div className="mu">
        {options.map((q, i) => (
          <label key={q}>
            <input
              type={type}
              name={`p${id}`}
              id={`p${id}${i}`}
              value={q}
              checked={on(q)}
              onChange={(e) => onChange(id, e)}
            />
            {label(q)}
          </label>
        ))}
      </div>
    </details>
  );

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(planText(P));
      setCopyLabel(PLAN.copied);
    } catch {
      setCopyLabel(PLAN.blocked);
    }
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopyLabel(PLAN.copy), RESET_MS);
  };

  return (
    <section className="plan" id="plan">
      <div className="bg">
        <Bloom id="bloom2" dark={1} at={at} />
      </div>
      <h2>{PLAN.heading}</h2>
      <div className="sx" id="sx" onPointerDown={(e) => (lastPointer.current = e.timeStamp)}>
        Test {chip('w', 'radio', PLAN_TARGETS, (q) => q === P.w, P.w)} for{' '}
        {chip(
          'm',
          'checkbox',
          MEASURES,
          (q) => P.m.includes(String(q)),
          list(P.m, 'measures').toLowerCase(),
        )}{' '}
        in{' '}
        {chip(
          'l',
          'checkbox',
          PLAN_LANGUAGES,
          (q) => P.l.includes(String(q)),
          list(P.l, 'languages'),
        )}
        , with {chip('n', 'radio', PLAN_SIZES, (q) => q === P.n, `${P.n} cases`)}.
      </div>
      <div className="res">
        <ul id="rs" aria-live="polite">
          {share(P).map(([m, n]) => (
            <li key={m}>
              <b>{n}</b>
              <span>{`${m} cases`}</span>
            </li>
          ))}
        </ul>
        <button className="btn" id="cp" onClick={copy}>
          {copyLabel}
        </button>
      </div>
    </section>
  );
}
