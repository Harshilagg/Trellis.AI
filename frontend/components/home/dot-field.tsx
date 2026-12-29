'use client';

import { useEffect, useRef, type RefObject } from 'react';
import { reducedMotion } from '@/lib/home/dom';

export interface DotFieldApi {
  /** True when the cursor has not moved over the header for 4 seconds. */
  idle: () => boolean;
  /** A ripple from the middle of the given element. */
  wave: (from: Element) => void;
}

/** Background of the header: a quiet field of dots that opens around the cursor and ripples on a click or a domain change. */
export function DotField({ apiRef }: { apiRef: RefObject<DotFieldApi | null> }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current!, sec = cv.parentElement!, cx = cv.getContext('2d')!, calm = reducedMotion(), G = 30, R = 190;
    const ac = new AbortController(), signal = ac.signal;
    type Dot = { x: number; y: number; a: number };
    type Wave = { x: number; y: number; r: number; v: number; m: number; a: number };
    let W = 0, H = 0, D: Dot[] = [], px = 0, py = 0, tx = 0, ty = 0, on = 0, pw = 0, last = -1e5, waves: Wave[] = [], raf = 0;
    function size() {
      const b = sec.getBoundingClientRect(); if (!b.width) return; W = b.width; H = b.height; const q = Math.min(devicePixelRatio || 1, 2); cv.width = W * q; cv.height = H * q; cx.setTransform(q, 0, 0, q, 0, 0); cx.fillStyle = '#fff';
      const rs = [...sec.querySelectorAll('h1,.ld,.rw')].map(e => { const g = document.createRange(); g.selectNodeContents(e); const a = g.getBoundingClientRect(); return [a.left - b.left - 18, a.top - b.top - 6, a.right - b.left + 18, a.bottom - b.top + 6] as const }), c = sec.querySelector('#db0')!.getBoundingClientRect(), db = [c.left - b.left - 4, c.top - b.top - 4, c.right - b.left + 4, c.bottom - b.top + 4] as const, In = (R: readonly number[], x: number, y: number) => x > R[0]! && x < R[2]! && y > R[1]! && y < R[3]!;
      D = []; for (let y = G / 2; y < H; y += G) for (let x = (W % G) / 2 + G / 2; x < W; x += G) if (!In(db, x, y)) D.push({ x, y, a: (rs.some(R => In(R, x, y)) ? .35 : 1) * Math.min(1, (H - y) / 150) }); draw(performance.now()); go()
    }
    function draw(now: number) {
      cx.clearRect(0, 0, W, H); for (const d of D) {
        let x = d.x, y = d.y, s = 0; if (pw > .01) { const dx = x - px, dy = y - py, q = Math.hypot(dx, dy); if (q < R) { const f = 1 - q / R; s = f * f * pw; if (!calm && q > .1) { const p = 26 * f * f * pw * Math.min(1, q / 14); x += dx / q * p; y += dy / q * p } } }
        for (const w of waves) { const dx = d.x - w.x, dy = d.y - w.y, q = Math.hypot(dx, dy), k = Math.abs(q - w.r); if (k < 70) { const f = (1 - k / 70); s = Math.max(s, f * f * w.a * .75); if (q > .1) { x += dx / q * f * 8 * w.a; y += dy / q * f * 8 * w.a } } }
        const br = calm ? .5 : .5 + .5 * Math.sin(now * .0007 + d.x * .006 - d.y * .009); cx.globalAlpha = d.a * Math.min(1, .15 + br * .2 + s * .75); cx.beginPath(); cx.arc(x, y, 1.15 + s * 1.9, 0, 7); cx.fill()
      }
    }
    function tick(now: number) { raf = 0; if (sec.hidden || document.hidden || scrollY > H) return; px += (tx - px) * .18; py += (ty - py) * .18; pw += (on - pw) * .1; waves = waves.filter(w => { w.r += w.v; w.a = Math.max(0, 1 - w.r / w.m); return w.a > 0 }); draw(now); go() }
    const go = () => { if (!raf && !calm) raf = requestAnimationFrame(tick) };
    sec.addEventListener('pointermove', e => { if (e.pointerType === 'touch') return; const b = sec.getBoundingClientRect(); tx = e.clientX - b.left; ty = e.clientY - b.top; if (pw < .02) { px = tx; py = ty } on = 1; last = performance.now(); if (calm) { px = tx; py = ty; pw = 1; draw(last) } }, { signal });
    sec.addEventListener('pointerleave', () => { on = 0; if (calm) { pw = 0; draw(0) } }, { signal });
    sec.addEventListener('click', e => { if (calm || (e.target as Element).closest('a,button,#db0')) return; const b = sec.getBoundingClientRect(); waves.push({ x: e.clientX - b.left, y: e.clientY - b.top, r: 0, v: 9, m: 620, a: 1 }) }, { signal });
    const ro = new ResizeObserver(size); ro.observe(sec); ro.observe(sec.querySelector('.hc')!); addEventListener('scroll', go, { passive: true, signal }); document.addEventListener('visibilitychange', go, { signal });
    apiRef.current = { idle: () => performance.now() - last > 4000, wave(from) { if (!W || calm) return; const a = from.getBoundingClientRect(), b = sec.getBoundingClientRect(); waves.push({ x: a.left + a.width / 2 - b.left, y: a.top + a.height / 2 - b.top, r: 0, v: 12, m: 900, a: .8 }) } };
    return () => { ac.abort(); ro.disconnect(); cancelAnimationFrame(raf); apiRef.current = null };
  }, [apiRef]);
  return <canvas id="w0" ref={ref} aria-hidden="true"></canvas>;
}
