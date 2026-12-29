'use client';

export default function Problem({ reset }: { reset: () => void }) {
  return (
    <div className="empty" role="alert">
      <h2>This page couldn’t be loaded</h2>
      <p>
        It may have stopped. Check the terminal that runs it, start it again if needed, then retry.
      </p>
      <button className="btn" onClick={reset}>
        Try again
      </button>
    </div>
  );
}
