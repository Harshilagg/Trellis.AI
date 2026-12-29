/** A decorative picture. Next's own Image sets an inline style, which the page's policy forbids. */
export function Picture({ name }: { name: 'banking' | 'healthcare' | 'insurance' }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={`/pictures/${name}.webp`} alt="" width={640} height={400} loading="lazy" />
  );
}
