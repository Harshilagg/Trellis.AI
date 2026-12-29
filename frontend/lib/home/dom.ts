/** Small helpers shared by the components that port design/script.js. Browser only. */

export const $ = <T extends HTMLElement = HTMLElement>(id: string): T => document.getElementById(id) as T;

/** Reduced motion, read once when a component starts (the design reads it once at load). */
export const reducedMotion = (): boolean => matchMedia('(prefers-reduced-motion:reduce)').matches;

export const YES = '<svg class="ic" aria-hidden="true"><use href="#yes"/></svg>';
export const NO = '<svg class="ic no" aria-hidden="true"><use href="#no"/></svg>';

export const cl = (x: number): number => Math.max(0, Math.min(1, x));

/** Runs `fn` now, once per frame while the page scrolls or resizes, and again when fonts load. Stops when `signal` aborts. */
export function onScrollFrame(fn: () => void, signal: AbortSignal): void {
  let sq = 0;
  const tick = () => { if (!sq) sq = requestAnimationFrame(() => { sq = 0; fn() }) };
  addEventListener('scroll', tick, { passive: true, signal }); addEventListener('resize', tick, { signal });
  signal.addEventListener('abort', () => cancelAnimationFrame(sq));
  fn(); document.fonts?.ready.then(() => { if (!signal.aborted) fn() });
}
