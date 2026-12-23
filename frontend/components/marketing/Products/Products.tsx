'use client';

import { useEffect } from 'react';
import { $ } from '@/lib/dom';
import { silk } from '@/lib/silk';

function Arrow() {
  return <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 14L14 6M7.500 6H14v6.500" /></svg>;
}

/** Products: four notched cards, alternate ones lower. */
export function Products() {
  useEffect(() => {
    const a = silk($<HTMLCanvasElement>('silk6'), ['#0e0f12', '#e2e4e8', '#ffffff', '#6d7078'], 11, -.9), b = silk($<HTMLCanvasElement>('silk7'), ['#111215', '#6d7078', '#c4c7cd', '#2a2b2e', '#e2e4e8'], 23, .8);
    return () => { a(); b() };
  }, []);
  return (
    <section className="sec" id="products">
      <i className="ln" aria-hidden="true"></i>
      <div className="in">
        <h2 className="hd">Evals come first. The rest is growing.</h2>
        <ul className="pcs">
          <li className="pc c0"><div className="art"><canvas id="silk6" aria-hidden="true"></canvas></div><span className="tag">Available first</span><div className="tx3"><h3>Evals</h3><p>Benchmark models, RAG applications and agents, before release and in production.</p></div><div className="nt"><a href="#plan" aria-label="Evals: plan an eval"><Arrow /></a></div></li>
          <li className="pc c1"><div className="art"><i className="dots"></i></div><span className="tag">Next</span><div className="tx3"><h3>Expert data</h3><p>Indian-language and domain data, written and checked by people who know the field.</p></div><div className="nt"><a href="#join" aria-label="Expert data: get early access"><Arrow /></a></div></li>
          <li className="pc c2"><div className="art"><canvas id="silk7" aria-hidden="true"></canvas></div><span className="tag">Later</span><div className="tx3"><h3>Agent environments</h3><p>Working software where agents can act, fail and be scored.</p></div><div className="nt"><a href="#join" aria-label="Agent environments: get early access"><Arrow /></a></div></li>
          <li className="pc c3"><div className="art"><i className="dots"></i></div><span className="tag">Later</span><div className="tx3"><h3>Private models</h3><p>For sensitive data, a specialised workflow, or very high usage.</p></div><div className="nt"><a href="#join" aria-label="Private models: get early access"><Arrow /></a></div></li>
        </ul>
      </div>
    </section>
  );
}
