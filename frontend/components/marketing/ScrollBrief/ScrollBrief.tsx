'use client';

import { Fragment, useRef } from 'react';
import { BRIEF } from '@/content/site-content';
import type { BloomPlacement } from '@/hooks/useBloom';
import { useScrollProgress } from '@/hooks/useScrollProgress';
import { cl, ez, seg } from '@/lib/scroll';
import { Bloom } from '../Bloom';

const at = (cv: HTMLCanvasElement): BloomPlacement => {
  const h = cv.clientHeight,
    w = cv.clientWidth;
  return [0.5, 0.16, Math.max(w * 0.62, h * 0.8) / h, 3];
};

/** A customer question lights up word by word, then a good answer grows to fill the screen. */
export function ScrollBrief() {
  const section = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const ask = useRef<HTMLParagraphElement>(null);
  const reply = useRef<HTMLDivElement>(null);
  const once = useRef<HTMLElement>(null);

  useScrollProgress(section, (p, calm) => {
    const sec = section.current!,
      words = ask.current!.children,
      rp = reply.current!.style,
      H = stage.current!.clientHeight;
    const r = sec.getBoundingClientRect().top,
      n = words.length,
      k = calm
        ? 1
        : cl((innerHeight * 0.75 - r) / (innerHeight * 0.75)) * 0.5 + seg(p, 0, 0.2) * 0.5;
    for (let i = 0; i < n; i++) words[i]!.classList.toggle('on', (i + 0.5) / n < k);
    const q = ez(seg(p, 0.2, 0.74)),
      c = 0.17 + 0.83 * q;
    rp.transform = `translateY(${((1 - q) * H * 0.2).toFixed(1)}px) scale(${c.toFixed(4)})`;
    rp.borderRadius = (26 / c).toFixed(1) + 'px';
    rp.opacity = String(seg(p, 0.1, 0.22));
    once.current!.style.opacity = p > 0.76 ? '1' : '0';
  });

  const words = BRIEF.ask.split(' ');
  return (
    <section className="pin" id="brief" ref={section}>
      <div ref={stage}>
        <p className="ask" id="ask" ref={ask}>
          {words.map((w, i) => (
            <Fragment key={i}>
              {i > 0 && ' '}
              <span>{w}</span>
            </Fragment>
          ))}
        </p>
        <div className="reply" id="reply" ref={reply}>
          <Bloom id="bloom3" dark={0} at={at} />
          <p>{BRIEF.reply}</p>
          <b id="once" ref={once}>
            {BRIEF.once}
          </b>
        </div>
      </div>
    </section>
  );
}
