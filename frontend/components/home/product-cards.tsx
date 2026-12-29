'use client';

import { useEffect, useRef } from 'react';
import { BI, SP, V } from '@/content/home/examples';
import { $, NO, YES, cl, onScrollFrame, reducedMotion } from '@/lib/home/dom';

/** What a fix changed: [name, change, direction]. The bar lengths are in home.css. */
const FIX = [['Safety', '8 to 12', 'up'], ['Accuracy', '10 to 11', 'up'], ['Reliability', '11', ''], ['Consistency', '11', ''], ['Performance', '10 to 9', 'dn']] as const;
const DOTS = 90;

type Glide = HTMLElement & { _v?: number };

/** Four working product cards that glide in from the edges and settle into a grid. */
export function ProductCards({ areas }: { areas: [name: string, questions: number][] }) {
  const bento = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const calm = reducedMotion(), ac = new AbortController(), signal = ac.signal;

    /* ---------- One question, twelve ways ---------- */
    let vt: ReturnType<typeof setInterval> | undefined;
    function way(i: number, f?: number) { const v = V[i]!, b = !!v[3]; $('ways').innerHTML = V.map((q, j) => `<button data-i="${j}" class="${q[3] ? 'x' : ''}" aria-pressed="${j === i}">${q[3] ? NO : YES}${q[0]}</button>`).join(''); $('jn').textContent = `${i + 1} of 12`; $('jq').textContent = v[1]; $('ja').innerHTML = v[2]; $('ja').lang = i === 3 ? 'hi' : 'en'; $('jw').className = 'why' + (b ? ' bad' : ''); $('jw').innerHTML = b ? `${NO}<span><b>This is the one.</b> ${v[3]}</span>` : YES + '<span>Matches the policy.</span>'; if (f) ($('ways').children[i] as HTMLElement).focus({ preventScroll: true }) }
    way(BI); $('ways').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) { clearInterval(vt); way(+b.dataset.i!, 1) } };
    let io: IntersectionObserver | undefined;
    if (!calm) { io = new IntersectionObserver(([e], o) => { if (!e!.isIntersecting) return; o.disconnect(); let i = 0; way(0); vt = setInterval(() => { way(++i); if (i === BI) clearInterval(vt) }, 850) }, { threshold: .6 }); io.observe($('ways')) }

    /* ---------- Trace explorer ---------- */
    let so = 3;
    function spans(f?: number) { $('sp').innerHTML = SP.map((q, i) => `<button data-i="${i}" aria-pressed="${i === so}" class="${q[5] ? 'bad' : ''}"><span>${q[0]}</span><i></i><em>${q[2].toFixed(1)} s</em></button>`).join(''); [...$('sp').querySelectorAll('i')].forEach((e, i) => { const q = SP[i]!; e.style.setProperty('--x', `${q[1] / 3.6 * 100}%`); e.style.setProperty('--w', `max(12px,${q[2] / 3.6 * 100}%)`) }); const q = SP[so]!; $('td').innerHTML = `<h3>${q[0]}</h3><p>${q[3]}</p><blockquote class="${q[5] ? 'bad' : ''}">${q[4]}</blockquote>`; if (f) ($('sp').children[so] as HTMLElement).focus() }
    $('sp').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (b) { so = +b.dataset.i!; spans(1) } }; spans();

    /* ---------- See what a fix changed ---------- */
    const replay = (i: string) => { const v = $(i); v.replaceChildren(...[...v.childNodes].map(n => n.cloneNode(true))) }; $('rr').onclick = () => replay('sl');

    /* ---------- The public sample, by area: three petals for each question ---------- */
    let wv = areas.map((_, i) => i); const all = areas.reduce((sum, [, n]) => sum + n, 0);
    function cases(f?: number) { $('wc').innerHTML = areas.map(([q], i) => `<button data-i="${i}" aria-pressed="${wv.includes(i)}">${q}</button>`).join(''); const n = wv.reduce((sum, i) => sum + areas[i]![1], 0); if (!$('wg').children.length) { $('wg').innerHTML = '<i></i>'.repeat(DOTS); [...$('wg').children].forEach((e, i) => (e as HTMLElement).style.setProperty('--n', String(i))) } [...$('wg').children].forEach((e, i) => e.classList.toggle('on', i < Math.round(n / all * DOTS))); $('wn').textContent = `${n} ${n === 1 ? 'question' : 'questions'} ready`; if (f != null) ($('wc').children[f] as HTMLElement).focus() }
    $('wc').onclick = e => { const b = (e.target as Element).closest<HTMLElement>('button'); if (!b) return; const i = +b.dataset.i!; wv = wv.includes(i) ? wv.filter(q => q !== i) : [...wv, i]; cases(i) }; cases();

    /* ---------- Cards start small, dim and spread to the edges, then glide into the grid ---------- */
    const bn = bento.current!, bts = [...bn.children] as Glide[], WAY = [[-.42, .06], [.42, .02], [.1, .16], [.5, .1]] as const;
    const put = (e: HTMLElement, x: number, y: number, z: number, b: number, o: number) => { e.style.transform = z === 1 && !x && !y ? '' : `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0) scale(${z.toFixed(4)})`; e.style.filter = b > .05 ? `blur(${b.toFixed(2)}px)` : ''; e.style.opacity = o >= .999 ? '' : o.toFixed(3) };
    onScrollFrame(() => {
      const H = innerHeight, W = innerWidth, bt = bn.getBoundingClientRect().top, nar = W < 700; bts.forEach((e, i) => { const top = bt + e.offsetTop - bn.offsetTop, off = e.offsetTop - bn.offsetTop, end = nar ? .62 : off < 40 ? .4 : Math.max(.58, (100 + off) / H + .02), p = calm ? 1 : cl((1.04 - top / H) / (1.04 - Math.min(.9, end))), v = 1 - Math.pow(1 - p, 1.7), d = 1 - v, [x, y] = WAY[i]!; if (e._v === v) return; e._v = v; put(e, nar ? (i % 2 ? 1 : -1) * d * 60 : x * W * d, y * H * d, 1 - .36 * d, d * 18, .1 + .9 * v) });
    }, signal);

    return () => { ac.abort(); io?.disconnect(); clearInterval(vt); for (const id of ['ways', 'sp', 'rr', 'wc']) $(id).onclick = null; $('wg').innerHTML = ''; bts.forEach(e => { e._v = undefined; put(e, 0, 0, 1, 0, 1) }) };
  }, [areas]);
  return (
    <section className="in" id="see">
      <i className="ln" aria-hidden="true"></i>
      <div className="bento" ref={bento}>
        <div className="bt b1">
          <h2>One question, asked twelve ways</h2>
          <p>Eleven answers hold up. One gets the policy wrong.</p>
          <div className="chat">
            <header>
              <span>Returns assistant</span>
              <span id="jn"></span>
            </header>
            <div className="msg" aria-live="polite">
              <p className="me" id="jq"></p>
              <p className="ai" id="ja"></p>
              <p className="why" id="jw"></p>
            </div>
            <div className="ways" id="ways" role="group" aria-label="Ways of asking"></div>
          </div>
        </div>
        <div className="bt b2">
          <div>
            <h3>Follow a wrong answer back to its cause</h3>
            <p>If your system shares its steps, you see which one went wrong.</p>
          </div>
          <div className="pan">
            <div className="sp" id="sp" role="group" aria-label="Steps in this answer"></div>
            <div className="td" id="td" aria-live="polite"></div>
          </div>
        </div>
        <div className="bt b3">
          <h3>See what a fix changed</h3>
          <div id="sl" role="img" aria-label="Safety rose from 8 to 12. Accuracy rose from 10 to 11. Performance slipped from 10 to 9.">
            {FIX.map(([name, change, way]) => <div key={name} className={way}><p><span>{name}</span><span>{change}</span></p><i><u></u></i></div>)}
          </div>
          <button className="btn q s" id="rr">Run again</button>
        </div>
        <div className="bt b4">
          <h3>Start with a public question set</h3>
          <div className="wc" id="wc" role="group" aria-label="Areas of the sample"></div>
          <div className="wg" id="wg" aria-hidden="true"></div>
          <p className="wn" id="wn" aria-live="polite"></p>
        </div>
      </div>
    </section>
  );
}
