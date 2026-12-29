'use client';

import { useEffect, useRef } from 'react';
import { reducedMotion } from '@/lib/home/dom';

/* The simulation grids are read by index thousands of times a frame. Typed loosely so the maths below
   stays exactly as written in design/script.js, without a non-null assertion on every read. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Grid = any;

/** Ink cursor in the planner card: a small fluid simulation run on the processor and painted on a 2D canvas (no WebGL).
 *  Moving the cursor pushes the liquid and leaves silver ink that swirls, spreads and fades. */
export function InkCanvas() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current!, sec = cv.closest<HTMLElement>('.plan')!, cx = cv.getContext('2d')!, ox = cx; if (reducedMotion()) return;
    const ac = new AbortController(), signal = ac.signal;
    let NX = 0, NY = 0, DX = 0, DY = 0, u: Grid, v: Grid, u0: Grid, v0: Grid, p: Grid, p0: Grid, dv: Grid, w: Grid, d: Grid, d0: Grid, im: ImageData, raf = 0, last = 0, px = -1, py = -1; const S = 2, q: [number, number, number, number, number][] = [];
    function size() { const b = sec.getBoundingClientRect(); if (!b.width) return; const W = b.width, H = b.height; NX = Math.max(48, Math.min(150, Math.round(W / 8))); NY = Math.max(32, Math.round(NX * H / W)); if (NY > 120) { NX = Math.round(NX * 120 / NY); NY = 120 } DX = NX * S; DY = NY * S; const n = NX * NY; [u, v, u0, v0, p, p0, dv, w] = Array.from({ length: 8 }, () => new Float32Array(n)); d = new Float32Array(DX * DY); d0 = new Float32Array(DX * DY); im = ox.createImageData(DX, DY); cv.width = DX; cv.height = DY }
    const EA: Grid = new Float32Array(1025); for (let i = 0; i < 1025; i++) EA[i] = 1 - Math.exp(-i / 1024 * 1.5 * 1.7);
    function advect(o: Grid, f: Grid, U: Grid, V: Grid, nx: number, ny: number, sc: number, dt: number, fade: number) {/* U,V in velocity-grid cells per second; sc = target cells per velocity cell */
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        let a, b; if (sc === 1) { const k = j * nx + i; a = U[k]; b = V[k] } else { let gx = (i + .5) / sc - .5, gy = (j + .5) / sc - .5; gx = gx < 0 ? 0 : gx > NX - 1.001 ? NX - 1.001 : gx; gy = gy < 0 ? 0 : gy > NY - 1.001 ? NY - 1.001 : gy; const x = gx | 0, y = gy | 0, fx = gx - x, fy = gy - y, k = y * NX + x; a = (U[k] * (1 - fx) + U[k + 1] * fx) * (1 - fy) + (U[k + NX] * (1 - fx) + U[k + NX + 1] * fx) * fy; b = (V[k] * (1 - fx) + V[k + 1] * fx) * (1 - fy) + (V[k + NX] * (1 - fx) + V[k + NX + 1] * fx) * fy }
        let X = i - a * dt * sc, Y = j - b * dt * sc; X = X < 0 ? 0 : X > nx - 1.001 ? nx - 1.001 : X; Y = Y < 0 ? 0 : Y > ny - 1.001 ? ny - 1.001 : Y; const x = X | 0, y = Y | 0, fx = X - x, fy = Y - y, k = y * nx + x; o[j * nx + i] = ((f[k] * (1 - fx) + f[k + 1] * fx) * (1 - fy) + (f[k + nx] * (1 - fx) + f[k + nx + 1] * fx) * fy) * fade
      }
    }
    function splat(x: number, y: number, dx: number, dy: number, amt: number) {/* x,y 0..1; dx,dy cells per second */const r = NX * .0115 + .7, gx = x * NX, gy = y * NY, R = Math.ceil(r * 3); for (let j = Math.max(0, gy - R | 0); j < Math.min(NY, gy + R); j++) for (let i = Math.max(0, gx - R | 0); i < Math.min(NX, gx + R); i++) { const g = Math.exp(-((i + .5 - gx) ** 2 + (j + .5 - gy) ** 2) / (r * r)), k = j * NX + i; u[k] += dx * g; v[k] += dy * g }
      const rr = r * S * .8, hx = x * DX, hy = y * DY, Q = Math.ceil(rr * 2.6); for (let j = Math.max(0, hy - Q | 0); j < Math.min(DY, hy + Q); j++) for (let i = Math.max(0, hx - Q | 0); i < Math.min(DX, hx + Q); i++) { const k = j * DX + i; d[k] = Math.min(1.5, d[k] + amt * Math.exp(-((i + .5 - hx) ** 2 + (j + .5 - hy) ** 2) / (rr * rr))) }
    }
    function step(dt: number) {
      const n = NX, m = NY;
      /* curl keeps the swirls alive */
      for (let j = 1; j < m - 1; j++) for (let i = 1; i < n - 1; i++) { const k = j * n + i; w[k] = (v[k + 1] - v[k - 1] - u[k + n] + u[k - n]) * .5 }
      for (let j = 2; j < m - 2; j++) for (let i = 2; i < n - 2; i++) { const k = j * n + i, a = (Math.abs(w[k + 1]) - Math.abs(w[k - 1])) * .5, b = (Math.abs(w[k + n]) - Math.abs(w[k - n])) * .5, l = Math.hypot(a, b) + 1e-3, c = w[k] * dt * 13; u[k] += b / l * c; v[k] -= a / l * c }
      /* keep it incompressible, so it flows like liquid */
      for (let j = 1; j < m - 1; j++) for (let i = 1; i < n - 1; i++) { const k = j * n + i; dv[k] = (u[k + 1] - u[k - 1] + v[k + n] - v[k - n]) * .5; p[k] *= .8 }
      for (let t = 0; t < 14; t++) { for (let j = 1; j < m - 1; j++) for (let i = 1; i < n - 1; i++) { const k = j * n + i; p0[k] = (p[k - 1] + p[k + 1] + p[k - n] + p[k + n] - dv[k]) * .25 }[p, p0] = [p0, p] }
      for (let j = 1; j < m - 1; j++) for (let i = 1; i < n - 1; i++) { const k = j * n + i; u[k] -= (p[k + 1] - p[k - 1]) * .5; v[k] -= (p[k + n] - p[k - n]) * .5 }
      const f = Math.exp(-dt * .55); advect(u0, u, u, v, n, m, 1, dt, f); advect(v0, v, u, v, n, m, 1, dt, f);[u, u0] = [u0, u];[v, v0] = [v0, v]; advect(d0, d, u, v, DX, DY, S, dt, Math.exp(-dt * .8));[d, d0] = [d0, d]
    }
    function paint() {
      const D = im.data; let mx = 0; for (let j = 0; j < DY; j++) for (let i = 0; i < DX; i++) { const k = j * DX + i, c = d[k]; if (c > mx) mx = c;/* light the surface from the upper left, like wet silver */const gx = (i ? d[k - 1] : c) - (i < DX - 1 ? d[k + 1] : c), gy = (j ? d[k - DX] : c) - (j < DY - 1 ? d[k + DX] : c), l = Math.max(-.5, Math.min(1, (gx + gy) * -1.9)), a = EA[c * 682 | 0], t = k * 4, b = 132 + 58 * a + 92 * l; D[t] = b; D[t + 1] = b + 3; D[t + 2] = b + 9; D[t + 3] = a * (158 + 70 * (l > 0 ? l : 0)) }
      ox.putImageData(im, 0, 0); return mx
    }
    function tick(now: number) { raf = 0; const dt = Math.min(.033, Math.max(.008, (now - (last || now - 16)) / 1000)); last = now; for (const e of q.splice(0)) splat(...e); step(dt); const mx = paint(); if (mx > .03 || q.length) go(); else { cx.clearRect(0, 0, cv.width, cv.height); last = 0; d.fill(0); u.fill(0); v.fill(0); p.fill(0) } }
    const go = () => { if (!raf && !document.hidden) raf = requestAnimationFrame(tick) };
    let pt = 0; function move(e: PointerEvent) { const b = sec.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height, t = performance.now(); if (px >= 0 && t - pt < 200) { const ds = Math.max(.008, (t - pt) / 1000), ax = (x - px) * NX, ay = (y - py) * NY, L = Math.hypot(ax, ay), n = Math.max(1, Math.min(14, Math.ceil(L / 2))); if (L > .02) { const lim = Math.min(1, 150 / (L / ds)), vx = ax / ds * lim * 1.5 / Math.sqrt(n), vy = ay / ds * lim * 1.5 / Math.sqrt(n); for (let k = 1; k <= n; k++)q.push([px + (x - px) * k / n, py + (y - py) * k / n, vx, vy, Math.min(.55, .15 + L * .06)]) } } px = x; py = y; pt = t; go() }
    sec.addEventListener('pointermove', move, { passive: true, signal }); sec.addEventListener('pointerleave', () => px = -1, { signal });
    sec.addEventListener('pointerdown', e => { const b = sec.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height; for (let k = 0; k < 7; k++) { const a = k / 7 * 6.283; q.push([x + Math.cos(a) * .008, y + Math.sin(a) * .016, Math.cos(a) * 48, Math.sin(a) * 48, .2]) } go() }, { passive: true, signal });
    const ro = new ResizeObserver(size); ro.observe(sec); document.addEventListener('visibilitychange', () => { last = 0; go() }, { signal }); size();
    return () => { ac.abort(); ro.disconnect(); cancelAnimationFrame(raf); cx.clearRect(0, 0, cv.width, cv.height) };
  }, []);
  return <div className="bg"><canvas id="ink" ref={ref} aria-hidden="true"></canvas></div>;
}
