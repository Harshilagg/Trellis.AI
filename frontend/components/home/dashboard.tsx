'use client';

import { useEffect, type RefObject } from 'react';
import { DM, DS, MS } from '@/content/home/examples';
import { $, NO, YES, reducedMotion } from '@/lib/home/dom';
import type { DotFieldApi } from './dot-field';

/** Header dashboard: domain and data source change the example, the result and the questions behind it. */
export function Dashboard({ fieldRef }: { fieldRef: RefObject<DotFieldApi | null> }) {
  useEffect(() => {
    const calm = reducedMotion(), db0 = $('db0'), dmn = $('dmn'), dsr = $('dsr');
    let d0 = 0, s0 = 0, dt: ReturnType<typeof setInterval> | 0 = 0;
    const wall0 = () => { const t = dmn.children[d0]; if (t) fieldRef.current?.wave(t) };
    function test0(f?: string) {
      const D = DM[d0]!, [q, a, v, b] = D[1][s0]!, bad = b != null, F = ([] as number[]).concat(bad ? b : []); dmn.innerHTML = DM.map((x, i) => `<button data-i="${i}" aria-pressed="${i === d0}">${x[0]}</button>`).join(''); dsr.innerHTML = DS.map((x, i) => `<button data-i="${i}" aria-pressed="${i === s0}">${x}</button>`).join(''); $('d0q').textContent = q; $('d0a').textContent = a; $('d0v').className = bad ? 'bad' : ''; $('d0v').innerHTML = (bad ? NO : YES) + `<span>${v}</span>`; $('d0m').innerHTML = MS.map((m, i) => `<li class="${F.includes(i) ? 'x' : ''}">${F.includes(i) ? NO : YES}<span>${m}</span><em>${F.includes(i) ? 'Failed' : 'Passed'}</em></li>`).join(''); const e = db0.querySelector('.dy')!; e.classList.remove('sw'); void (e as HTMLElement).offsetWidth; e.classList.add('sw'); if (f) { const t = $(f).querySelector<HTMLElement>('[aria-pressed=true]')!; t.focus({ preventScroll: true }) }
      const t = dmn.children[d0] as HTMLElement, n = dmn; n.scrollTo({ left: t.offsetLeft - n.clientWidth / 2 + t.offsetWidth / 2, behavior: calm ? 'auto' : 'smooth' })
    }
    const stop0 = () => { clearInterval(dt); dt = 0 };
    dmn.onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) { stop0(); d0 = +b.dataset.i!; test0('dmn'); wall0() } };
    dsr.onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) { stop0(); s0 = +b.dataset.i!; test0('dsr') } };
    test0(); wall0();
    db0.addEventListener('pointerenter', stop0); db0.addEventListener('focusin', stop0);
    if (!calm) dt = setInterval(() => { if (document.hidden || scrollY > innerHeight * 1.6 || !fieldRef.current?.idle()) return; d0 = (d0 + 1) % DM.length; if (d0 === 0) s0 = 1 - s0; test0(); wall0() }, 7600);
    return () => { stop0(); dmn.onclick = dsr.onclick = null; db0.removeEventListener('pointerenter', stop0); db0.removeEventListener('focusin', stop0) };
  }, [fieldRef]);
  return (
    <div className="db0" id="db0">
      <div className="dt0">
        <div className="dm" id="dmn" role="group" aria-label="Domain"></div>
        <div className="ds" id="dsr" role="group" aria-label="Data used for the test"></div>
      </div>
      <div className="dy">
        <div className="dq" aria-live="polite">
          <p id="d0q"></p>
          <p id="d0a"></p>
          <p id="d0v"></p>
        </div>
        <ul id="d0m" aria-label="What was tested"></ul>
      </div>
      <p className="dn">
        <span>Example results</span>
      </p>
    </div>
  );
}
