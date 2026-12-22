'use client';

import { useRef } from 'react';
import { BREAKING_VARIANT as BI, TESTS, VARIANTS } from '@/content/site-content';
import { useScrollProgress } from '@/hooks/useScrollProgress';
import { cl, ez, seg } from '@/lib/scroll';
import { FailFlower } from '../Symbols';

/** The same question asked twelve ways fans out into a grid; one breaks and grows into a card. */
export function ScrollTests() {
  const section = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const h2a = useRef<HTMLHeadingElement>(null);
  const h2b = useRef<HTMLHeadingElement>(null);
  const tiles = useRef<HTMLDivElement>(null);
  const big = useRef<HTMLDivElement>(null);

  useScrollProgress(section, (p) => {
    const W = document.documentElement.clientWidth,
      H = stage.current!.clientHeight;
    const nc = W > 700 ? 4 : 3,
      nr = 12 / nc,
      g = W > 700 ? 12 : 8,
      G = Math.min(1240, W - 32),
      top = Math.max(170, H * 0.255),
      aw = Math.min(G, W - 32),
      ah = H - top - 24,
      tw = (aw - g * (nc - 1)) / nc,
      th = (ah - g * (nr - 1)) / nr,
      s = ez(seg(p, 0.04, 0.36)),
      brk = p > 0.47,
      e = ez(seg(p, 0.54, 0.8));
    h2a.current!.classList.toggle('off', brk);
    h2b.current!.classList.toggle('off', !brk);
    const X = (i: number) => (W - aw) / 2 + (i % nc) * (tw + g),
      Y = (i: number) => top + Math.floor(i / nc) * (th + g),
      cx = (W - tw) / 2,
      cy = top + (ah - th) / 2;
    Array.from(tiles.current!.children as HTMLCollectionOf<HTMLElement>).forEach((t, i) => {
      const l = ez(cl(s * 1.35 - (11 - i) * 0.03)),
        x = cx + (X(i) - cx) * l,
        y = cy + (Y(i) - cy) * l,
        rt = (1 - l) * (i % 2 ? 1 : -1) * (i * 0.9);
      t.style.width = tw + 'px';
      t.style.height = th + 'px';
      t.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) rotate(${rt.toFixed(2)}deg)`;
      t.style.zIndex = String(12 - i);
      t.style.opacity = String(i === BI ? (e > 0.02 ? 0 : 1) : 1 - 0.92 * e);
      t.classList.toggle('bad', brk && i === BI);
    });
    const b = big.current!,
      bw = b.offsetWidth,
      bh = b.offsetHeight,
      sx = tw / bw,
      sy = th / bh,
      fy = top + Math.max(0, (ah - bh) / 2),
      mx = X(BI) + tw / 2 - W / 2,
      my = Y(BI) + th / 2 - (fy + bh / 2);
    b.style.transform = `translate(calc(-50% + ${(mx * (1 - e)).toFixed(1)}px),${(fy + my * (1 - e)).toFixed(1)}px) scale(${(sx + (1 - sx) * e).toFixed(4)},${(sy + (1 - sy) * e).toFixed(4)})`;
    b.style.opacity = String(seg(e, 0.02, 0.3));
    b.style.visibility = e > 0.02 ? 'visible' : 'hidden';
  });

  return (
    <section className="pin" id="tests" ref={section}>
      <div id="stage" ref={stage}>
        <div className="two">
          <h2 id="h2a" ref={h2a}>
            {TESTS.before}
          </h2>
          <h2 id="h2b" className="off" ref={h2b}>
            {TESTS.after}
          </h2>
        </div>
        <div id="tiles" ref={tiles}>
          {VARIANTS.map((v) => (
            <div className="tl" key={v[0]}>
              <span>{v[0]}</span>
              <p>{v[1]}</p>
              {v[2] ? <FailFlower /> : null}
              <i></i>
            </div>
          ))}
        </div>
        <div className="bigc" id="bigc" ref={big}>
          <h3>
            <FailFlower />
            {TESTS.card.title}
          </h3>
          <dl>
            {TESTS.card.rows.map(([dt, dd]) => (
              <div key={dt}>
                <dt>{dt}</dt>
                <dd>{dd}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}
