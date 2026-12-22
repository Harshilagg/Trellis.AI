'use client';

import {
  Fragment,
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
  type RefObject,
} from 'react';
import {
  CASES_PER_MEASURE as N,
  DASHBOARD,
  MEASURES as M,
  SYSTEMS as S,
} from '@/content/site-content';
import {
  failure,
  firstCase,
  geometry,
  nextFailure,
  nextInMeasure,
  petalPath,
  score,
  verdict,
} from '@/lib/dashboard';
import { FailFlower } from '../Symbols';

type Sel = [number, number];
const MIN_BAR = 5;

/**
 * The example eval dashboard: one stem per measure, a leaf for every passed case and a flower
 * for every failure. Drag the pass bar, pick a flower, or switch systems.
 */
export function Dashboard({ winRef }: { winRef: RefObject<HTMLDivElement | null> }) {
  const [s, setS] = useState(0);
  const [bar, setBar] = useState(9);
  const [sel, setSel] = useState<Sel>(() => firstCase(S[0]!));
  /** Bumped by chart(): remounting the stems replays their grow animation. */
  const [run, setRun] = useState(0);
  const [size, setSize] = useState({ W: 0, H: 0 });
  const ch = useRef<SVGSVGElement>(null);
  const drag = useRef(false);

  const sys = S[s]!;
  const G = size.W ? geometry(size.W, size.H) : null;

  const chart = useCallback(() => {
    const el = ch.current;
    if (!el || !el.clientWidth) return;
    setSize({ W: el.clientWidth, H: el.clientHeight });
    setRun((r) => r + 1);
  }, []);

  /* Redraw when the chart's width changes, like the reference ResizeObserver. */
  useEffect(() => {
    const el = ch.current;
    if (!el) return;
    let cw = 0;
    const ro = new ResizeObserver(() => {
      if (el.clientWidth !== cw) {
        cw = el.clientWidth;
        chart();
      }
    });
    ro.observe(el);
    const touch = (e: TouchEvent) => {
      if (drag.current) e.preventDefault();
    };
    el.addEventListener('touchmove', touch, { passive: false });
    return () => {
      ro.disconnect();
      el.removeEventListener('touchmove', touch);
    };
  }, [chart]);

  const pickSystem = (i: number) => {
    setS(i);
    setSel(firstCase(S[i]!));
    chart();
  };

  const updateBar = (clientY: number) => {
    if (!G || !ch.current) return;
    const b = Math.max(
      MIN_BAR,
      Math.min(N, Math.round((G.b - (clientY - ch.current.getBoundingClientRect().top)) / G.st)),
    );
    setBar(b);
  };

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    const target = e.target as Element;
    if (!target.closest('.rail') || !ch.current) return;
    /* a flower under the rail still wins */
    const n = document
      .elementsFromPoint(e.clientX, e.clientY)
      .map((x) => x.closest?.('.n'))
      .find(Boolean) as SVGGElement | undefined;
    const lab = e.clientX - ch.current.getBoundingClientRect().left < 120;
    if (n && !lab) {
      setSel([+n.dataset.m!, +n.dataset.i!]);
      return;
    }
    drag.current = true;
    ch.current.setPointerCapture(e.pointerId);
  };

  const onChartClick = (e: MouseEvent<SVGSVGElement>) => {
    const n = (e.target as Element).closest<SVGGElement>('.n');
    if (n) setSel([+n.dataset.m!, +n.dataset.i!]);
  };
  const onChartKey = (e: KeyboardEvent<SVGSVGElement>) => {
    const n = (e.target as Element).closest<SVGGElement>('.n');
    if (n && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      setSel([+n.dataset.m!, +n.dataset.i!]);
    }
  };
  const onRailKey = (e: KeyboardEvent<SVGGElement>) => {
    const d = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    setBar((b) => Math.max(MIN_BAR, Math.min(N, b + d)));
  };

  const [m, i] = sel;
  const f = failure(sys, m, i);
  const short = M.filter((_, k) => score(sys, k) < bar).length;

  return (
    <div className="win" ref={winRef}>
      <div className="sd" id="sys" role="group" aria-label={DASHBOARD.systemsAria}>
        <p>{DASHBOARD.systemsLabel}</p>
        {S.map((x, k) => (
          <button key={x.n} data-i={k} aria-pressed={k === s} onClick={() => pickSystem(k)}>
            {x.n}
          </button>
        ))}
      </div>
      <div className="mn">
        <div className="mh">
          <p id="vd" aria-live="polite">
            {verdict(short)}
          </p>
          <button className="btn q s" id="again" onClick={chart}>
            {DASHBOARD.runAgain}
          </button>
        </div>
        <svg
          id="ch"
          ref={ch}
          role="group"
          aria-label={DASHBOARD.chartAria}
          onClick={onChartClick}
          onKeyDown={onChartKey}
          onPointerDown={onPointerDown}
          onPointerMove={(e) => drag.current && updateBar(e.clientY)}
          onPointerUp={() => (drag.current = false)}
          onPointerCancel={() => (drag.current = false)}
        >
          {G && (
            <>
              <Fragment key={run}>
                <Stems sysIndex={s} sel={sel} G={G} />
              </Fragment>
              <g
                className="rail"
                transform={`translate(0 ${G.Y(bar)})`}
                tabIndex={0}
                role="slider"
                aria-label="Pass bar"
                aria-valuemin={MIN_BAR}
                aria-valuemax={N}
                aria-valuenow={bar}
                onKeyDown={onRailKey}
              >
                <rect
                  x="0"
                  y="-13"
                  width={G.W}
                  height="26"
                  fill="transparent"
                  style={{ fill: 'transparent' }}
                />
                <line x1="0" x2={G.W} />
                <rect x="0" y="-13" width="118" height="26" rx="13" />
                <text x="13" y="4.5">{`Pass bar ${bar} of 12`}</text>
              </g>
            </>
          )}
        </svg>
        <div className="ms" id="ms">
          {M.map((name, k) => (
            <button key={name} data-m={k} onClick={() => setSel(nextInMeasure(sys, sel, k))}>
              <b>{name}</b>
              <span>{`${score(sys, k)}${score(sys, k) < bar ? ', short' : ' passed'}`}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="ins">
        <div id="case" aria-live="polite">
          {f ? (
            <>
              <h3>
                <FailFlower />
                <span>{`${M[m]}, case ${i + 1}`}</span>
              </h3>
              <dl>
                <div>
                  <dt>{DASHBOARD.asked}</dt>
                  <dd>{f[2]}</dd>
                </div>
                <div>
                  <dt>{DASHBOARD.answered}</dt>
                  <dd>{f[3]}</dd>
                </div>
                <div>
                  <dt>{DASHBOARD.why}</dt>
                  <dd>{f[4]}</dd>
                </div>
              </dl>
            </>
          ) : (
            <>
              <h3>{`${M[m]}, case ${i + 1}`}</h3>
              <p>{DASHBOARD.passedCase}</p>
            </>
          )}
        </div>
        <button className="btn s" id="nf" onClick={() => setSel(nextFailure(sys, sel))}>
          {DASHBOARD.nextFailure}
        </button>
      </div>
    </div>
  );
}

/** Grid lines, stems, leaves and flowers, in the reference's paint order. */
function Stems({
  sysIndex,
  sel,
  G,
}: {
  sysIndex: number;
  sel: Sel;
  G: ReturnType<typeof geometry>;
}) {
  const sys = S[sysIndex]!;
  const { W, Y, X, z } = G;
  const out: ReactNode[] = [];
  for (const h of [3, 6, 9, 12])
    out.push(<line key={`gd${h}`} className="gd" x1="0" x2={W} y1={Y(h)} y2={Y(h)} />);
  for (let m = 0; m < 5; m++) {
    let h = 0,
      d = '';
    const flowers: ReactNode[] = [];
    const top = score(sys, m);
    for (let q = -0.7; q <= top; q += 0.15)
      d += (d ? 'L' : 'M') + X(m, q).toFixed(1) + ' ' + Y(q).toFixed(1);
    out.push(<path key={`st${m}`} className="st" pathLength={1} d={d} />);
    for (let i = 0; i < N; i++) {
      const f = failure(sys, m, i);
      if (!f) h++;
      const L = i % 2 ? 1 : -1,
        x = X(m, h),
        y = Y(h),
        dl = (0.15 + i * 0.1 + m * 0.04).toFixed(2),
        on = sel[0] === m && sel[1] === i;
      const cls = `n ${on ? 'on' : ''}`;
      if (f) {
        const q = z * 2.15,
          cx = x + L * z * 0.95;
        flowers.push(
          <g
            key={`n${m}-${i}`}
            className={cls}
            data-m={m}
            data-i={i}
            tabIndex={0}
            role="button"
            aria-label={`${M[m]} case ${i + 1}, failed`}
          >
            <path d={`M${x} ${y}L${cx} ${y}`} stroke="#8fa79b" strokeWidth="2" />
            <circle className="ring" cx={cx} cy={y} r={q * 0.68} />
            <circle cx={cx} cy={y} r={q * 0.6} fill="transparent" />
            <g className="pp" style={{ '--d': dl, transformOrigin: '50% 50%' } as CSSProperties}>
              <svg x={cx - q / 2} y={y - q * 0.52} width={q} height={q} color="#173b2d">
                <use href="#fl" />
              </svg>
            </g>
          </g>,
        );
      } else
        out.push(
          <g
            key={`n${m}-${i}`}
            className={cls}
            data-m={m}
            data-i={i}
            transform={`translate(${x} ${y}) rotate(${L > 0 ? 8 : -98})`}
          >
            <g className="pp" style={{ '--d': dl, transformOrigin: '0 100%' } as CSSProperties}>
              <path className="lf" d={petalPath(z)} />
            </g>
          </g>,
        );
    }
    out.push(...flowers);
  }
  return <>{out}</>;
}
