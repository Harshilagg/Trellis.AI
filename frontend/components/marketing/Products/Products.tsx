import { PRODUCTS, PRODUCTS_HEADING, type Product } from '@/content/site-content';

const LEAF = 'M0 0V-7.8A18.2 18.2 0 0 1 18.2 -26H26V-18.2A18.2 18.2 0 0 1 7.8 0z';
const PETAL = 'M0 0V-13.8A32.2 32.2 0 0 1 32.2 -46H46V-32.2A32.2 32.2 0 0 1 13.8 0z';

/** A flower per product, more open the further along it is. */
function ProductFlower({ p }: { p: Product }) {
  return (
    <svg viewBox="0 0 200 250" aria-hidden="true">
      <path d={`M100 250V${p.head}`} stroke="#8fa79b" strokeWidth="2.5" />
      <path transform="translate(100 228) rotate(17)" d={LEAF} fill="#bccdc4" />
      {p.leaves === 2 && (
        <path transform="translate(100 205) rotate(-107)" d={LEAF} fill="#bccdc4" />
      )}
      <g transform={`translate(100 ${p.head})`}>
        {[
          [-p.angle, '0.8'],
          [p.angle, '0.8'],
          [0, '0.92'],
        ].map(([r, o]) => (
          <g key={r} transform={`rotate(${r}) scale(${p.squash} 1)`}>
            <path transform="rotate(-45)" d={PETAL} fill="#ff6fa3" fillOpacity={o} />
          </g>
        ))}
        <circle r={p.core} fill="#173b2d" />
      </g>
    </svg>
  );
}

/** What is available now and what comes next. */
export function Products() {
  return (
    <section className="sec" id="products">
      <div className="in">
        <h2 className="hd m">{PRODUCTS_HEADING}</h2>
        <ul className="pr">
          {PRODUCTS.map((p) => (
            <li key={p.title}>
              <ProductFlower p={p} />
              <h3>{p.title}</h3>
              <p>{p.text}</p>
              <b>{p.stage}</b>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
