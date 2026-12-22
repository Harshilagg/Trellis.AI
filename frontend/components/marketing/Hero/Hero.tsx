'use client';

import { useRef } from 'react';
import { HERO } from '@/content/site-content';
import type { BloomPlacement } from '@/hooks/useBloom';
import { Bloom } from '../Bloom';
import { Dashboard } from '../Dashboard';

/** Headline, calls to action, and the live dashboard with the flower opening behind it. */
export function Hero() {
  const win = useRef<HTMLDivElement>(null);
  /* centre x, centre y, scale: the flower sits behind the top of the dashboard */
  const at = (cv: HTMLCanvasElement): BloomPlacement => {
    const h = cv.clientHeight,
      w = cv.clientWidth,
      wn = win.current;
    if (!wn) return [0.5, 0.5, 1];
    const op = wn.offsetParent as HTMLElement | null;
    const t = wn.offsetTop + (op && op !== cv.parentNode ? op.offsetTop : 0);
    if (w >= 1180)
      return [
        (wn.offsetLeft + wn.offsetWidth * 0.5) / w,
        1 - (t + wn.offsetHeight * 0.52) / h,
        Math.max(w * 0.4, h * 0.62) / h,
        -1,
        0.13,
      ];
    return [
      0.5,
      1 - (t + (w < 700 ? 70 : 130)) / h,
      Math.min(Math.max(w * 0.53, 430), 860) / h,
      1 - (t - 20) / h,
    ];
  };
  return (
    <section className="hero">
      <Bloom id="bloom" dark={0} at={at} />
      <div className="in">
        <div className="c">
          <h1>
            {HERO.titleLines[0]}
            <br />
            {HERO.titleLines[1]}
          </h1>
          <p>{HERO.lede}</p>
          <div className="cta">
            <a className="btn" href="#plan">
              {HERO.primary}
            </a>
            <a className="btn q" href="#brief">
              {HERO.secondary}
            </a>
          </div>
        </div>
        <div className="wr">
          <Dashboard winRef={win} />
          <p className="hint">{HERO.hint}</p>
        </div>
      </div>
    </section>
  );
}
