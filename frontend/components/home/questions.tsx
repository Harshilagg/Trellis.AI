const QUESTIONS = [
  ['What can you test?', 'RAG applications, chatbots and agents. If it takes a question or a task and gives something back, it can be tested.'],
  ['What is a case?', 'One question or task, the answer your AI gave, what a correct answer looks like, and a verdict with the reason.'],
  ['Who decides what counts as correct?', 'You do. The rules come from your own policies and documents, and are agreed before the first run.'],
  ['How many cases do I need?', '200 well-chosen cases are a sensible start. Variety matters more than volume, so avoid many copies of the same question.'],
  ['Which languages do you cover?', 'Your own cases can be in any language. The public sample has English, Hinglish and Hindi.'],
] as const;

/** Questions: accordion. */
export function Questions() {
  return (
    <section className="sec" id="questions">
      <i className="ln" aria-hidden="true"></i>
      <div className="in fq">
        <div className="fh"><h2>Before the first run.</h2></div>
        <ul>
          {QUESTIONS.map(([q, a], i) => (
            <li key={q}><details open={i === 0}><summary>{q}</summary><p>{a}</p></details></li>
          ))}
        </ul>
      </div>
    </section>
  );
}
