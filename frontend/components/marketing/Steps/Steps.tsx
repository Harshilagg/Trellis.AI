'use client';

import { useEffect, useRef, type CSSProperties } from 'react';
import { cl, onScrollFrame, reducedMotion } from '@/lib/dom';
import { followCursor } from '@/lib/petals';

const STEPS = [
  ['Collect the cases', 'Start with real questions your users ask. Remove personal details, and agree what a correct answer looks like.', ['p2']],
  ['Run and grade', 'Your AI answers every case. Each claim is checked against your own documents and policies.', ['p1', 'p2']],
  ['Fix, then run it again', 'Failures come back with the question, the answer and the reason. Make the change, run the same cases, and see what moved.', ['p0', 'p1', 'p2']],
] as const;

/** Steps: the heading stays while three cards stack on top of each other. */
export function Steps() {
  const ref = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const calm = reducedMotion(), ac = new AbortController(), stp = [...ref.current!.querySelectorAll<HTMLElement>(':scope > li')];
    const petals = calm ? [] : ['g0', 'g1', 'g2'].map(id => followCursor(document.getElementById(id)!, 1.6));
    onScrollFrame(() => {
      const H = innerHeight;
      if (!calm && innerWidth > 860) stp.forEach((e, i) => { const n = stp[i + 1], k = n ? cl(1 - (n.getBoundingClientRect().top - 120 - 18 * (i + 1)) / (e.offsetHeight * .9)) : 0; e.style.transform = k ? `scale(${1 - .05 * k})` : ''; e.style.filter = k ? `brightness(${1 - .35 * k})` : '' });
      stp.forEach(e => { if (calm || e.getBoundingClientRect().top < H * .72) e.classList.add('gw') });
    }, ac.signal);
    return () => { ac.abort(); petals.forEach(p => p()); stp.forEach(e => { e.style.transform = ''; e.style.filter = '' }) };
  }, []);
  return (
    <section className="sec" id="steps">
      <i className="ln" aria-hidden="true"></i>
      <div className="in st3">
        <div className="sl">
          <h2>Three steps, then repeat.</h2>
          <p>An eval is only useful if you can run it again after every change.</p>
          <a className="btn" href="#plan">Plan an eval</a>
        </div>
        <ol ref={ref}>
          {STEPS.map(([h, p, petals], i) => (
            <li key={h} style={{ '--i': i } as CSSProperties}>
              <div><h3>{h}</h3><p>{p}</p></div>
              <span className="bl" id={`g${i}`} aria-hidden="true"><span className="fw3">{petals.map(c => <i key={c} className={c}></i>)}</span></span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
