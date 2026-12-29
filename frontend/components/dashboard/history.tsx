import type { components } from '@/lib/api/schema';
import { day, percent, range } from '@/lib/format';

type Point = components['schemas']['HistoryPoint'];
const HEIGHT = 230;
const TOP = 26;
const BASE = 190;
const STEP = 108;
const LEFT = 48;
const MOST = 8;

const label = (p: Point) => p.release_label ?? day(p.created_at);
const short = (text: string) => (text.length > 14 ? `${text.slice(0, 13)}…` : text);

/** Scores by release on one set of cases: a bar for the likely range, a line at the score. */
export function History({ points }: { points: Point[] }) {
  const shown = points.filter((p) => p.score.pass_rate !== null).slice(-MOST);
  const width = Math.max(270, LEFT + shown.length * STEP);
  const y = (rate: number) => BASE - rate * (BASE - TOP);
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Chart of scores by release">
      <svg
        className="chart"
        width={width}
        height={HEIGHT}
        viewBox={`0 0 ${width} ${HEIGHT}`}
        role="img"
        aria-label="Scores by release. The table below has the same numbers."
      >
        {[0, 0.5, 1].map((r) => (
          <g key={r}>
            <line className="grid-line" x1={LEFT} x2={width} y1={y(r)} y2={y(r)} />
            <text x={LEFT - 10} y={y(r) + 4} textAnchor="end">
              {percent(r)}
            </text>
          </g>
        ))}
        {shown.map((p, n) => {
          const x = LEFT + n * STEP + STEP / 2;
          const { pass_rate: rate, low, high } = p.score;
          return (
            <g key={p.run_id}>
              <title>{`${label(p)}: ${percent(rate ?? 0)}, likely range ${range(low ?? 0, high ?? 0)}`}</title>
              <rect
                className="likely"
                x={x - 9}
                width="18"
                rx="9"
                y={y(high ?? 0)}
                height={Math.max(4, y(low ?? 0) - y(high ?? 0))}
              />
              <rect
                className="point"
                x={x - 15}
                width="30"
                y={y(rate ?? 0) - 1.5}
                height="3"
                rx="1.5"
              />
              <text className="value" x={x + 20} y={y(rate ?? 0) + 4}>
                {percent(rate ?? 0)}
              </text>
              <text x={x} y={HEIGHT - 14} textAnchor="middle">
                {short(label(p))}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
