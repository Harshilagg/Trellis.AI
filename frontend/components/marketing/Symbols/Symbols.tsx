/** The logo mark and the pink flower, defined once and reused with <use>. Paths match design/logo. */
export function Symbols() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      <symbol id="mark" viewBox="2 2 96 96">
        <g transform="rotate(45 50 50)">
          {[0, 90, 180, 270].map((r) => (
            <g key={r} transform={`rotate(${r} 50 50) translate(50 47) rotate(-45)`}>
              <path d="M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z" />
            </g>
          ))}
        </g>
      </symbol>
      <symbol id="fl" viewBox="-1 -3 102 102">
        <g fill="#ff6fa3">
          {[0, 120, 240].map((r) => (
            <g key={r} transform={`rotate(${r} 50 50) translate(50 47) rotate(-45)`}>
              <path d="M0 0V-10.2A23.8 23.8 0 0 1 23.8 -34H34V-23.8A23.8 23.8 0 0 1 10.2 0z" />
            </g>
          ))}
        </g>
        <circle cx="50" cy="50" r="6.5" fill="currentColor" />
      </symbol>
    </svg>
  );
}

/** The small pink flower that marks a failure. */
export function FailFlower() {
  return (
    <svg className="fl" aria-hidden="true">
      <use href="#fl" />
    </svg>
  );
}

/** The logo mark. */
export function Mark() {
  return (
    <svg aria-hidden="true">
      <use href="#mark" />
    </svg>
  );
}
