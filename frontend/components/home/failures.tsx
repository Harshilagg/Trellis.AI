'use client';

import { useEffect, useRef } from 'react';
import { A, L, R, base0 } from '@/content/home/examples';
import { $, NO, cl, onScrollFrame, reducedMotion } from '@/lib/home/dom';
import { silk } from '@/lib/home/silk';

const HEADING = 'Three ways an AI fails without you noticing';

/** Three failures: the stage is pinned while the list on the left steps through language, wrong sentence and refund agent.
 *  Below 1080px wide or 660px tall it becomes a normal stacked list. */
export function Failures() {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const calm = reducedMotion(), ac = new AbortController(), fs = ref.current!, timers = new Set<ReturnType<typeof setInterval>>();
    const stopSilk = silk($<HTMLCanvasElement>('silk5'), ['#141518', '#e2e4e8', '#565961', '#ffffff', '#56575a'], 3, .7);

    /* ---------- Scroll: heading lights up, stage changes, timeline fills ---------- */
    const words = (e: HTMLElement) => { e.innerHTML = e.textContent!.split(' ').map(w => `<span>${w}</span>`).join(' '); return [...e.children] }, light = (l: Element[], k: number) => l.forEach((e, i) => e.classList.toggle('on', (i + .5) / l.length < k));
    const hw = words($('fh')), fb3 = [...$('fi').querySelectorAll('button')], sc = [...fs.querySelectorAll<HTMLElement>('.sc3')]; let fi = -1;
    onScrollFrame(() => {
      const H = innerHeight;
      const flat = calm || innerWidth < 1080 || H < 660; fs.classList.toggle('flat', flat); if (flat) { light(hw, 1); sc.forEach(e => { e.inert = false; e.classList.add('on') }); fi = -1 } else { const q = fs.getBoundingClientRect(), p = cl(-q.top / (q.height - H)), n = Math.min(2, Math.floor(p * 3)); light(hw, .34 + cl(p * 3 - n) * .0 + n * .33 + .01 * +(n === 2) + .0); $('fp').style.width = cl(p * 3 - n) * 100 + '%'; if (n !== fi) { fi = n; $('fc').textContent = `${n + 1} of 3`; fb3.forEach((e, i) => { e.classList.toggle('on', i === n); e.setAttribute('aria-expanded', String(i === n)) }); sc.forEach((e, i) => { e.classList.toggle('on', i === n); e.inert = i !== n }) } }
    }, ac.signal);
    $('fi').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) { const q = fs.getBoundingClientRect(); scrollTo({ top: scrollY + q.top + (q.height - innerHeight) * (+b.dataset.i! + .45) / 3, behavior: 'smooth' }) } };

    /* ---------- It sounds right, but isn't ---------- */
    let r = 0, pts = 0, done = 0;
    function round(p?: number) { const x = R[r]!; $('src').innerHTML = x.t + ', example: ' + x.d.map((l, i) => p != null && i === x.h ? `<mark>${l}</mark>` : l).join(' '); $('q').textContent = x.q; $('sn').innerHTML = x.a.map((l, i) => `<button data-i="${i}" ${p != null ? 'disabled' : ''} class="${p == null ? '' : i === x.b ? 'bad' : i === p ? 'miss' : ''}"><span>${l}</span>${p != null && i === x.b ? NO : ''}</button>`).join(''); $('fb').innerHTML = p == null ? (done ? `${pts} of ${done} found so far.` : 'Three answers to check.') : `<b>${p === x.b ? 'That’s the one.' : 'That one holds up.'}</b> ${x.w}`; $<HTMLButtonElement>('nx').disabled = p == null; $('v2').textContent = p == null ? 'Find the mistake' : p === x.b ? 'Mistake found' : 'Look again'; $('nx').textContent = r === 2 && p != null ? 'Start over' : 'Next' }
    $('sn').onclick = e => { const b = (e.target as Element).closest<HTMLButtonElement>('button'); if (!b || b.disabled) return; const p = +b.dataset.i!; done++; if (p === R[r]!.b) pts++; round(p); $('nx').focus({ preventScroll: true }) }; $('nx').onclick = () => { r = (r + 1) % 3; if (!r) pts = done = 0; round() }; round();

    /* ---------- It misreads the language ---------- */
    function lang(i: number, f?: number) { const l = L[i]!; $('lp').innerHTML = `<p class="big" lang="${l[2]}"><span>${l[3]}</span></p><p class="ck"><b>${l[4]}</b>${l[5]}</p>`; $('ls').innerHTML = L.map((q, j) => `<button role="tab" data-i="${j}" aria-selected="${j === i}" tabindex="${j === i ? 0 : -1}">${q[0]}</button>`).join(''); if (f) ($('ls').children[i] as HTMLElement).focus() }
    $('ls').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) lang(+b.dataset.i!, 1) }; $('ls').onkeydown = e => { const d = ({ ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 } as Record<string, number>)[e.key]; if (d) { e.preventDefault(); lang((+(document.activeElement as HTMLElement).dataset.i! + d + 8) % 8, 1) } }; lang(0);

    /* ---------- It acts before it checks ---------- */
    let a = 1, k = 3, tm: ReturnType<typeof setInterval> | 0 = 0;
    function sim() {
      const x = A[a]!, v: Record<string, string> = { ...base0, ...x.o }, c = x.s[k]!; x.s.slice(0, k + 1).forEach(q => { if (q[2]) v[q[1]] = q[2] }); $('fa').innerHTML = A.map((q, i) => `<button data-i="${i}" aria-pressed="${i === a}">${q.n}</button>`).join('');
      $('ap').innerHTML = `<header><span>Order 4471</span><span>Orders</span></header><dl>${Object.entries(v).map(([q, w]) => `<div class="${q === c[1] ? c[4] ? 'er' : 'ch' : ''}"><dt>${q}</dt><dd>${w}</dd>${q === c[1] && c[4] ? NO : ''}</div>`).join('')}</dl><footer>${['Refund', 'Message'].map(q => `<span class="${c[3] === q ? 'on' : ''}">${q}</span>`).join('')}</footer>`;
      $('lg').innerHTML = x.s.map((q, i) => `<li class="${i <= k ? 'd' : ''} ${q[4] && i <= k ? 'x' : ''}"><i>${q[4] && i <= k ? NO : ''}</i>${q[0]}</li>`).join(''); const e = k === x.s.length - 1; $('ot').innerHTML = e ? `<b>${x.v[0]}</b>${x.v[1]}` : `Now: ${c[0].toLowerCase()}`; $('v3').textContent = e ? x.v[0] : `Step ${k + 1} of ${x.s.length}`; $('fw').textContent = e ? 'Start over' : 'Next step'; $('py').textContent = tm ? 'Pause' : 'Play'
    }
    const stop = () => { clearInterval(tm); timers.delete(tm as ReturnType<typeof setInterval>); tm = 0 }, go = () => { k = k < A[a]!.s.length - 1 ? k + 1 : 0 };
    $('fa').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (!b) return; stop(); a = +b.dataset.i!; k = 0; sim(); ($('fa').children[a] as HTMLElement).focus() }; $('fw').onclick = () => { stop(); go(); sim() }; $('py').onclick = () => { if (tm) { stop(); return sim() } if (k === A[a]!.s.length - 1) k = 0; tm = setInterval(() => { go(); if (k === A[a]!.s.length - 1) stop(); sim() }, 1100); timers.add(tm); sim() }; sim();

    return () => { ac.abort(); stopSilk(); stop(); timers.forEach(clearInterval); for (const id of ['fi', 'sn', 'nx', 'ls', 'fa', 'fw', 'py']) { $(id).onclick = null } $('ls').onkeydown = null; $('fh').textContent = HEADING; fs.classList.remove('flat') };
  }, []);
  return (
    <section id="how" ref={ref}>
      <i className="ln" aria-hidden="true"></i>
      <div className="fv">
        <div className="in fw">
          <div className="fl0">
            <h2 id="fh">{HEADING}</h2>
            <ol id="fi">
              <li><button data-i="0"><b>It misreads the language</b><span><em>The facts are right, but the wrong word for “you” makes it rude.</em></span></button></li>
              <li><button data-i="1"><b>It sounds right, but isn’t</b><span><em>Two true facts, joined into a false promise. Find the sentence.</em></span></button></li>
              <li><button data-i="2"><b>It acts before it checks</b><span><em>An agent has to refund an order. Pick what goes wrong and watch it.</em></span></button></li>
            </ol>
          </div>
          <div className="stage" id="stg">
            <div className="sbg"><canvas id="silk5" aria-hidden="true"></canvas></div>
            <div className="sc3">
              <div className="mt3"><h3>It misreads the language</h3><p>The facts are right, but the wrong word for “you” makes it rude.</p></div>
              <span className="tg">Support reply</span><span className="vd">8 languages to try</span>
              <div className="gl"><div id="lp" role="tabpanel"></div><div className="ls" id="ls" role="tablist" aria-label="Language"></div></div>
              <p className="ty">“My refund still hasn’t come.”</p>
            </div>
            <div className="sc3">
              <div className="mt3"><h3>It sounds right, but isn’t</h3><p>Two true facts, joined into a false promise. Find the sentence.</p></div>
              <span className="tg">Document answer</span><span className="vd" id="v2">Find the mistake</span>
              <div className="gl"><p className="src" id="src"></p><div className="sn" id="sn"></div><div className="ft"><p id="fb" aria-live="polite"></p><button className="btn s" id="nx" disabled>Next</button></div></div>
              <p className="ty" id="q"></p>
            </div>
            <div className="sc3">
              <div className="mt3"><h3>It acts before it checks</h3><p>An agent has to refund an order. Pick what goes wrong and watch it.</p></div>
              <span className="tg">Refund agent</span><span className="vd" id="v3"></span>
              <div className="gl"><div className="fa" id="fa" role="group" aria-label="What goes wrong"></div><div className="ag"><div><ol className="lg" id="lg"></ol><div className="ot" id="ot" aria-live="polite"></div><div className="rw"><button className="btn s" id="fw">Next step</button><button className="btn q s" id="py">Play</button></div></div><div className="ap" id="ap"></div></div></div>
              <p className="ty">“Refund order 4471 if it arrived damaged.”</p>
            </div>
            <div className="nb"><div><span id="fc">1 of 3</span><i><u id="fp"></u></i></div></div>
          </div>
        </div>
      </div>
    </section>
  );
}
