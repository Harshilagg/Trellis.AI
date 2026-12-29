'use client';

import { useEffect, useRef } from 'react';
import { reducedMotion } from '@/lib/home/dom';
import { followCursor } from '@/lib/home/petals';

/** The bloom in the sign-up section: three pre-rendered petal layers, moved by CSS and the cursor. */
export function Flower() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const b = ref.current!, f = b.firstElementChild as HTMLElement;
    /* centre and size in pixels: the flower sits behind the results card */
    const at = (w: number, h: number) => [w / 2, h * .98, Math.max(w * .44, h * .62)] as [number, number, number, number?];
    const put = () => { const w = b.clientWidth, h = b.clientHeight; if (!w) return; const [x, y, z, m] = at(w, h); f.style.cssText = `left:${x}px;top:${y}px;width:${z * 3.1}px;height:${z * 3.1}px`; b.style.setProperty('--hy', (m || 0) + 'px') };
    put(); const ro = new ResizeObserver(put); ro.observe(b);
    const stop = reducedMotion() ? undefined : followCursor(b, 1.9);
    return () => { ro.disconnect(); stop?.() };
  }, []);
  return (
    <div id="bloom4" ref={ref} aria-hidden="true">
      <div className="fw3"><i className="p0"></i><i className="p1"></i><i className="p2"></i></div>
    </div>
  );
}
