'use client';

import { useEffect, useRef } from 'react';
import { cl, onScrollFrame, reducedMotion } from '@/lib/home/dom';

const TEXT = 'One good answer proves very little. We ask the same thing every way your customers will, then show you the answer that breaks and the reason it broke.';

/** Statement: letters sharpen one after another while scrolling. */
export function Statement() {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const stl = ref.current!, calm = reducedMotion(), ac = new AbortController();
    stl.innerHTML = stl.textContent!.split(' ').map(w => `<span class="w">${[...w].map(c => `<i>${c}</i>`).join('')}</span>`).join(' ');
    const sl3 = [...stl.querySelectorAll('i')], sv = sl3.map(() => -1);
    onScrollFrame(() => {
      const H = innerHeight, q = stl.getBoundingClientRect(), k = cl((H * .96 - q.top) / (H * .42 + q.height * .55)), n = sl3.length, sp = 26; sl3.forEach((e, i) => { const v = calm ? 1 : Math.round(cl((k * (n + sp) - i) / sp) * 20) / 20; if (v === sv[i]) return; sv[i] = v; e.style.opacity = v === 1 ? '' : (.1 + .9 * v).toFixed(2); e.style.filter = v === 1 ? '' : `blur(${((1 - v) * 11).toFixed(1)}px)` });
    }, ac.signal);
    return () => { ac.abort(); stl.textContent = TEXT };
  }, []);
  return (
    <section className="in" id="say">
      <i className="ln" aria-hidden="true"></i>
      <p id="stm">
        <span className="vh">{TEXT}</span>
        <span id="stl" ref={ref} aria-hidden="true">{TEXT}</span>
      </p>
    </section>
  );
}
