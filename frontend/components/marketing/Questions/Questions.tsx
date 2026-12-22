import { QUESTIONS, QUESTIONS_HEADING } from '@/content/site-content';

/** Frequently asked questions, as native disclosure widgets. The first one starts open. */
export function Questions() {
  return (
    <section className="sec" id="questions" style={{ paddingTop: 0 }}>
      <div className="in fq">
        <div className="fh">
          <h2>{QUESTIONS_HEADING}</h2>
        </div>
        <ul>
          {QUESTIONS.map(({ q, a }, i) => (
            <li key={q}>
              <details open={i === 0}>
                <summary>{q}</summary>
                <p>{a}</p>
              </details>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
