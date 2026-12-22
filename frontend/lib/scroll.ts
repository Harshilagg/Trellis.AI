/** Clamp to 0..1. */
export const cl = (x: number): number => Math.max(0, Math.min(1, x));

/** Cubic ease in-out. */
export const ez = (x: number): number =>
  x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;

/** Progress of p through the segment a..b, clamped. */
export const seg = (p: number, a: number, b: number): number => cl((p - a) / (b - a));

/** How far a tall pinned section has scrolled through the window, 0..1. */
export const pinProgress = (el: Element, calm: boolean): number => {
  if (calm) return 1;
  const r = el.getBoundingClientRect();
  return cl(-r.top / (r.height - innerHeight));
};
