'use client';

import { useEffect } from 'react';
import { GL, M, NS, T } from '@/content/home/examples';
import { $ } from '@/lib/home/dom';
import { InkCanvas } from './ink-canvas';

type Plan = { w: string; m: string[]; l: string[]; n: number };

/** Planner: a sentence with four editable parts and a copy button. Silver ink follows the cursor behind the text. */
export function Planner() {
  useEffect(() => {
    const ac = new AbortController(), signal = ac.signal; let copied: ReturnType<typeof setTimeout> | undefined;
    const P: Plan = { w: 'a RAG application', m: ['Accuracy', 'Safety'], l: ['English', 'Hindi'], n: 200 };
    const list = (l: string[]) => l.length < 3 ? l.join(' and ') : l.length > 3 ? `${l.length} ${l === P.l ? 'languages' : 'measures'}` : l.slice(0, -1).join(', ') + ' and ' + l.at(-1);
    const chip = <Q extends string | number>(id: string, ty: string, o: readonly Q[], on: (q: Q) => boolean, tx: string) => `<details id="d${id}"><summary>${tx}</summary><div class="mu">${o.map((q, i) => `<label><input type="${ty}" name="p${id}" id="p${id}${i}" value="${q}" ${on(q) ? 'checked' : ''}>${String(q)[0]!.toUpperCase() + String(q).slice(1)}</label>`).join('')}</div></details>`;
    const share = () => { const b = Math.floor(P.n / P.m.length); return P.m.map((m, i) => [m, b + (i < P.n % P.m.length ? 1 : 0)] as const) }, low = (l: string[]) => list(l).toLowerCase();
    function res() { $('rs').innerHTML = share().map(q => `<li><b>${q[1]}</b><span>${q[0]} cases</span></li>`).join(''); const q = (i: string, t: string) => $('d' + i).querySelector('summary')!.textContent = t; q('w', P.w); q('m', low(P.m)); q('l', list(P.l)); q('n', P.n + ' cases') }
    function plan() { $('sx').innerHTML = `Test ${chip('w', 'radio', T, q => q === P.w, '')} for ${chip('m', 'checkbox', M, q => P.m.includes(q), '')} in ${chip('l', 'checkbox', GL, q => P.l.includes(q), '')}, with ${chip('n', 'radio', NS, q => q === P.n, '')}.`; res() }
    let lp = -1e4;
    $('sx').onchange = e => { const t = e.target as HTMLInputElement, id = t.name[1] as 'w' | 'm' | 'l' | 'n', v = [...document.getElementsByName(t.name) as NodeListOf<HTMLInputElement>].filter(q => q.checked).map(q => q.value); if (id === 'm' || id === 'l') { if (!v.length) { t.checked = true; return } P[id] = v } else if (id === 'n') { P[id] = +t.value } else { P[id] = t.value } res(); if (t.type === 'radio' && performance.now() - lp < 700) t.closest('details')!.open = false };
    $('sx').addEventListener('pointerdown', () => lp = performance.now(), { signal });
    $('sx').addEventListener('toggle', e => { const d0 = e.target as HTMLDetailsElement; if (d0.open) document.querySelectorAll<HTMLDetailsElement>('.sx details[open]').forEach(d => d !== d0 && (d.open = false)) }, { capture: true, signal });
    addEventListener('click', e => { if (!(e.target as Element).closest('.sx details')) document.querySelectorAll<HTMLDetailsElement>('.sx details[open]').forEach(d => d.open = false) }, { signal });
    addEventListener('keydown', e => { if (e.key === 'Escape') document.querySelectorAll<HTMLDetailsElement>('.sx details[open]').forEach(d => { d.open = false; d.querySelector('summary')!.focus() }) }, { signal });
    $('cp').onclick = async e => { const b = e.currentTarget as HTMLButtonElement; try { await navigator.clipboard.writeText(`Eval plan\nTesting: ${P.w}\nLanguages: ${P.l.join(', ')}\nCases: ${P.n}\n${share().map(q => `  ${q[0]}: ${q[1]}`).join('\n')}\nFirst step: collect ${Math.min(50, P.n)} real questions, remove personal details, and agree what a correct answer looks like.`); b.textContent = 'Plan copied' } catch { b.textContent = 'Copy blocked by browser' } clearTimeout(copied); copied = setTimeout(() => b.textContent = 'Copy plan', 2200) };
    plan();
    return () => { ac.abort(); clearTimeout(copied); $('sx').onchange = null; $('cp').onclick = null; $('cp').textContent = 'Copy plan' };
  }, []);
  return (
    <div className="cell">
      <i className="ln" aria-hidden="true"></i>
      <section className="plan" id="plan">
        <InkCanvas />
        <h2>Plan your first eval. Change any part of the sentence.</h2>
        <div className="sx" id="sx"></div>
        <div className="res">
          <ul id="rs" aria-live="polite"></ul>
          <button className="btn" id="cp">Copy plan</button>
        </div>
      </section>
    </div>
  );
}
