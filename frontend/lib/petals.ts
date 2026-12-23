/** Petals follow the cursor; each layer turns by a different amount, only while its flower is on screen. Returns a cleanup function. */
export function followCursor(b: HTMLElement, g: number): () => void {
  const L = [...b.querySelectorAll<HTMLElement>('i')]; let on = false;
  const io = new IntersectionObserver(([e]) => { on = e!.isIntersecting; b.classList.toggle('go', on) }); io.observe(b);
  const move = (e: PointerEvent) => { if (!on) return; const x = e.clientX / innerWidth * 2 - 1, y = e.clientY / innerHeight * 2 - 1; L.forEach((l, k) => { l.style.rotate = x * g * [2, -3.5, 6][k]! + 'deg'; l.style.translate = `${x * g * (k + 1) * 7}px ${y * g * (k + 1) * 7}px` }) };
  addEventListener('pointermove', move, { passive: true });
  return () => { io.disconnect(); removeEventListener('pointermove', move); b.classList.remove('go'); L.forEach(l => { l.style.rotate = ''; l.style.translate = '' }) };
}
