'use client';

import { useEffect, useRef } from 'react';
import { PICTURES } from '@/content/pictures';
import { reducedMotion } from '@/lib/dom';

type Card = HTMLDivElement & { n: number; on?: 0 | 1; e?: 'l' | 'r' };

/** The wheel: you stand inside a ring of cards. The middle is far away, both edges are close, and nearer cards overlap farther ones.
 *  Each card is a normal page element bent into place with a CSS 3D transform (no WebGL). */
export function PictureWheel() {
  const rbRef = useRef<HTMLDivElement>(null);
  const lbRef = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const rb = rbRef.current!, box = rb.parentElement!, sec = box.closest<HTMLElement>('.hx')!, lb = lbRef.current!, calm = reducedMotion(), N = PICTURES.length, CN = N * Math.ceil(20 / N), A = 370, B = 500; rb.setAttribute('aria-label', 'Pictures for ' + PICTURES.map(p => p[1]).join(', '));
    const ac = new AbortController(), signal = ac.signal;
    const cards = Array.from({ length: CN }, (_, i) => { const [src, name] = PICTURES[i % N]!, d = document.createElement('div') as Card, b = document.createElement('b'), m = new Image(), v = document.createElement('i'); d.className = 'rc'; b.textContent = name; m.alt = ''; m.draggable = false; m.onerror = () => m.remove(); m.src = src; d.append(b, m, v); d.n = i % N; rb.append(d); return d });
    let W = 0, H = 0, SM = 7, hc = 80, F = 170, off = .5, vel = 0, hov = 0, sp = 1, yaw = 0, tyaw = 0, drag: { x: number; mv?: 1 } | null = null, last = 0, raf = 0, seen = true;
    function size() { W = box.clientWidth; H = box.clientHeight; if (!W) return; SM = W < 700 ? 3.6 : Math.max(5.4, Math.min(7.6, W / 205)); const he = H * .93; hc = he * (W < 700 ? .33 : .225); F = he - hc; draw() }
    /* place on the ring (0 = far middle, +-SM = screen edges) to screen position, and height there */
    const X = (s: number) => { const t = Math.abs(s) / SM, g = t < 1 ? .6 * t + .5175 * t * t - .3 * t * t * t : .8175 + (t - 1) * .735; return W / 2 + yaw * W * .018 * Math.max(0, 1 - t) + Math.sign(s) * g / .8175 * W / 2 * 1.03 },/* height follows a wide circle: almost flat in the middle, rounding up more and more towards the edges */HH = (x: number) => { const t = ((x - W / 2) / (W / 2)) ** 2; return hc + F * t * (.72 + .28 * t) };
    function draw() {
      if (!W) return; for (let i = 0; i < CN; i++) {
        const c = cards[i]!; let s = ((i - off) % CN + CN) % CN; if (s > CN / 2) s -= CN; const v = Math.abs(s); if (v > SM + 1.7) { if (c.on !== 0) { c.on = 0; c.style.visibility = 'hidden' } continue } if (c.on !== 1) { c.on = 1; c.style.visibility = 'visible' }
        const d = s < 0 ? -1 : 1, a = X(s - .5), b = X(s + .5), k = Math.min(1, v), ext = Math.max(0, .74 * HH((a + b) / 2) - (b - a)) * k * k * (3 - 2 * k), x0 = d < 0 ? a - ext : a, x1 = d < 0 ? b : b + ext, w = x1 - x0, h0 = HH(x0), h1 = HH(x1), g = (h0 / h1 - 1) / A, m = w * (1 + g * A) / A;
        c.style.transform = `matrix3d(${(m + x0 * g).toFixed(6)},0,0,${g.toFixed(9)},0,${(h0 / B).toFixed(6)},0,0,0,0,1,0,${x0.toFixed(3)},0,0,1)`; c.style.zIndex = String(Math.round(v * 10) + 1); const e = d < 0 ? 'l' : 'r'; const sh = c.lastChild as HTMLElement; if (c.e !== e) { c.e = e; sh.className = e } sh.style.opacity = String(k)
      }
    }
    function label(e: PointerEvent) { const c = drag && drag.mv ? null : document.elementFromPoint(e.clientX, e.clientY)?.closest<Card>('.rc'); hov = c ? 1 : 0; if (!c) { lb.className = ''; return } const b = box.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; lb.textContent = PICTURES[c.n]![1]; lb.style.transform = `translate(${Math.max(20, Math.min(W - lb.offsetWidth - 20, x - lb.offsetWidth / 2))}px,${y - 54}px)`; lb.className = 'on' }
    function tick(now: number) { raf = 0; if (!seen || sec.hidden || document.hidden) return; const dt = Math.min(50, now - (last || now)); last = now; sp += ((hov ? .15 : 1) - sp) * .06; if (!drag) { off -= dt * .00034 * sp - vel; vel *= .94 } yaw += (tyaw - yaw) * .05; draw(); go() }
    const go = () => { if (!raf && !calm) raf = requestAnimationFrame(tick) };
    let sy = scrollY; addEventListener('scroll', () => { if (!calm && seen) vel -= Math.max(-.02, Math.min(.02, (scrollY - sy) * .00022)); sy = scrollY; go() }, { passive: true, signal });
    sec.addEventListener('pointermove', e => { if (e.pointerType !== 'touch') tyaw = (e.clientX / innerWidth - .5) * -2 }, { signal });
    box.addEventListener('pointermove', e => { if (drag) { const d = (e.clientX - drag.x) / (W / 2 / SM); if (Math.abs(d) > .02) drag.mv = 1; off -= d; vel = -d * .35; drag.x = e.clientX; if (calm) draw() } if (e.pointerType !== 'touch') label(e) }, { signal });
    box.addEventListener('pointerleave', () => { hov = 0; lb.className = '' }, { signal });
    box.addEventListener('pointerdown', e => { if (e.button) return; drag = { x: e.clientX }; vel = 0; box.setPointerCapture(e.pointerId); box.classList.add('g') }, { signal });
    const up = () => { drag = null; box.classList.remove('g') }; box.addEventListener('pointerup', up, { signal }); box.addEventListener('pointercancel', up, { signal });
    const io = new IntersectionObserver(e => { seen = e[0]!.isIntersecting; last = 0; go() }); io.observe(box); const ro = new ResizeObserver(size); ro.observe(box); document.addEventListener('visibilitychange', () => { last = 0; go() }, { signal }); size(); go();
    return () => { ac.abort(); io.disconnect(); ro.disconnect(); cancelAnimationFrame(raf); rb.replaceChildren(); lb.className = ''; box.classList.remove('g') };
  }, []);
  return (
    <div className="rib">
      <div id="rb" ref={rbRef} role="img"></div>
      <span id="rn" ref={lbRef} aria-hidden="true"></span>
    </div>
  );
}
