'use client';

import { useEffect } from 'react';
import { $ } from '@/lib/home/dom';
import { silk } from '@/lib/home/silk';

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
          <li className="pc c0"><div className="art"><canvas id="silk6" aria-hidden="true"></canvas></div><span className="tag">Available now</span><div className="tx3"><h3>Evals</h3><p>Test RAG applications, chatbots and agents before a release, and compare it with the last one.</p></div><div className="nt"><a href="/products/evals" aria-label="About Evals"><Arrow /></a></div></li>
          <li className="pc c1"><div className="art"><i className="dots"></i></div><span className="tag">Available now</span><div className="tx3"><h3>Data</h3><p>Datasets: what you test with. Your own, and a public sample for Indian banking, payments, lending and insurance.</p></div><div className="nt"><a href="/products/data" aria-label="About Data"><Arrow /></a></div></li>
          <li className="pc c2"><div className="art"><canvas id="silk7" aria-hidden="true"></canvas></div><span className="tag">Coming soon</span><div className="tx3"><h3>Security</h3><p>Attack tests for the systems you already connected, run only with the owner’s permission.</p></div><div className="nt"><a href="/products/security" aria-label="About Security"><Arrow /></a></div></li>
          <li className="pc c3"><div className="art"><i className="dots"></i></div><span className="tag">Built in</span><div className="tx3"><h3>Privacy</h3><p>It runs on your own computer, and stores your cases, answers and keys there.</p></div><div className="nt"><a href="/trust" aria-label="What happens to your data"><Arrow /></a></div></li>
        </ul>
      </div>
    </section>
  );
}
