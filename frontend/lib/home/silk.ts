/** Light streaks: drawn once, blurred by CSS. Returns a function that stops redrawing on resize. */
export function silk(cv: HTMLCanvasElement, C: readonly string[], sd: number, tilt: number): () => void {
  const c = cv.getContext('2d')!, R = (n: number) => { const v = Math.sin((n + sd) * 127.1) * 43758.5; return v - Math.floor(v) };
  const go = () => { const W = cv.width = cv.clientWidth / 2 | 0, H = cv.height = cv.clientHeight / 2 | 0; if (!W) return; c.fillStyle = C[0]!; c.fillRect(0, 0, W, H); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round'; for (let i = 0; i < 34; i++) { const y = (R(i) * 1.7 - .35) * H, a = (R(i + 40) - .5) * H * .5; c.strokeStyle = C[1 + i % (C.length - 1)]!; c.globalAlpha = .1 + .4 * R(i + 80) ** 2; c.lineWidth = (3 + R(i + 120) ** 2 * 34) * W / 330; c.beginPath(); c.moveTo(-20, y + tilt * H * .5); c.bezierCurveTo(W * .35, y + a + tilt * H * .2, W * .6, y - a - tilt * H * .25, W + 20, y - tilt * H * .5); c.stroke() } c.globalAlpha = 1; c.globalCompositeOperation = 'source-over' };
  const ro = new ResizeObserver(go); ro.observe(cv); return () => ro.disconnect();
}
