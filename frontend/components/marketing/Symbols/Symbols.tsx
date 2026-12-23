/** Icons used across the page, defined once and reused with <use>: the logo mark, tick, cross and the flower. Copied from design/index.html. */
const SYMBOLS =
  '<symbol id="mark" viewBox="2 2 96 96"><g transform="rotate(45 50 50)"><g transform="rotate(0 50 50) translate(50 47) rotate(-45)"><path d="M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z"/></g><g transform="rotate(90 50 50) translate(50 47) rotate(-45)"><path d="M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z"/></g><g transform="rotate(180 50 50) translate(50 47) rotate(-45)"><path d="M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z"/></g><g transform="rotate(270 50 50) translate(50 47) rotate(-45)"><path d="M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z"/></g></g></symbol><symbol id="yes" viewBox="0 0 20 20"><path d="M4.500 10.500l3.700 3.700 7.300-8" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round"/></symbol><symbol id="no" viewBox="0 0 20 20"><path d="M5.500 5.500l9 9M14.500 5.500l-9 9" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round"/></symbol><symbol id="fl" viewBox="-102 -102 204 204"><path d="M0 0C-15 -15 -36 -38 -34 -62C-32 -84 -13 -92 0 -101C13 -92 32 -84 34 -62C36 -38 15 -15 0 0Z" transform="rotate(0) scale(1)" fill="#e2e4e8"/><path d="M0 0C-15 -15 -36 -38 -34 -62C-32 -84 -13 -92 0 -101C13 -92 32 -84 34 -62C36 -38 15 -15 0 0Z" transform="rotate(144) scale(1)" fill="#e2e4e8"/><path d="M0 0C-15 -15 -36 -38 -34 -62C-32 -84 -13 -92 0 -101C13 -92 32 -84 34 -62C36 -38 15 -15 0 0Z" transform="rotate(216) scale(1)" fill="#e2e4e8"/><path d="M0 0C-15 -15 -36 -38 -34 -62C-32 -84 -13 -92 0 -101C13 -92 32 -84 34 -62C36 -38 15 -15 0 0Z" transform="rotate(288) scale(1)" fill="#e2e4e8"/><path d="M0 0C-15 -15 -36 -38 -34 -62C-32 -84 -13 -92 0 -101C13 -92 32 -84 34 -62C36 -38 15 -15 0 0Z" transform="rotate(72) scale(0.66)" fill="currentColor"/></symbol>';

export function Symbols() {
  return (
    <svg
      width="0"
      height="0"
      style={{ position: 'absolute' }}
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: SYMBOLS }}
    ></svg>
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
