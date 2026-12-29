/** Line icons, 20 × 20. They always stand beside a word. */
const SHAPES = {
  yes: 'M4.5 10.5l3.7 3.7 7.3-8',
  no: 'M5.5 5.5l9 9M14.5 5.5l-9 9',
  dash: 'M5 10h10',
  clock: 'M10 5.5V10l3 2M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0z',
  pause: 'M7.5 5v10M12.5 5v10',
  down: 'M5.5 8l4.5 4.5L14.5 8',
  go: 'M6 6l8 8M14 7v7H7',
} as const;
export type IconName = keyof typeof SHAPES;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 20 20" aria-hidden="true">
      <path d={SHAPES[name]} />
    </svg>
  );
}

const PETAL = 'M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z';

/** The logo. */
export function Mark() {
  return (
    <svg className="mark" viewBox="2 2 96 96" aria-hidden="true">
      {[45, 135, 225, 315].map((turn) => (
        <g key={turn} transform={`rotate(${turn} 50 50)`}>
          <path transform="translate(50 47) rotate(-45)" d={PETAL} />
        </g>
      ))}
    </svg>
  );
}
