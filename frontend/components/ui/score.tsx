import { percent, range } from '@/lib/format';

interface Rated {
  pass_rate: number | null;
  low: number | null;
  high: number | null;
}

/** The likely range as a bar from 0 to 100%, with a line at the score. */
export function RangeBar({ rate, low, high }: { rate: number; low: number; high: number }) {
  return (
    <svg
      className="range"
      role="img"
      aria-label={`Score ${percent(rate)}, likely range ${range(low, high)}`}
    >
      <rect className="track" width="100%" height="100%" rx="9" />
      <rect
        className="likely"
        x={`${low * 100}%`}
        width={`${Math.max(1, (high - low) * 100)}%`}
        height="100%"
        rx="9"
      />
      <svg x={`${rate * 100}%`} overflow="visible" aria-hidden="true">
        <rect className="point" x="-2" y="-4" width="4" height="26" rx="2" />
      </svg>
    </svg>
  );
}

/** A score is never shown without its likely range. */
export function Score({
  score,
  counts,
  bar = true,
}: {
  score: Rated;
  counts?: string;
  bar?: boolean;
}) {
  const { pass_rate: rate, low, high } = score;
  if (rate === null || low === null || high === null)
    return (
      <div className="score">
        <strong>–</strong>
        <p>No result yet</p>
      </div>
    );
  return (
    <div className="score">
      <strong>{percent(rate)}</strong>
      <p>
        Likely range {range(low, high)}
        {counts && <span className="soft"> · {counts}</span>}
      </p>
      {bar && (
        <>
          <RangeBar rate={rate} low={low} high={high} />
          <div className="scale" aria-hidden="true">
            <span>0%</span>
            <span>100%</span>
          </div>
        </>
      )}
    </div>
  );
}
