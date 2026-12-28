'use client';

import { useEffect, useRef } from 'react';
import { onScrollFrame } from '@/lib/dom';
import { Mark } from '../Symbols';

/** The dark menu tab hanging from the frame: mark left, section links centred, button right.
 *  The current section's link gets a light grey pill, until the planner arrives. */
export function Nav() {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const ac = new AbortController();
    onScrollFrame(() => {
    const H = innerHeight, ks = [...ref.current!.querySelectorAll<HTMLAnchorElement>('.k')];
    let cur: HTMLAnchorElement | null = null;
    for (const a of ks) if (document.querySelector(a.hash)!.getBoundingClientRect().top < H * .45) cur = a;
    ks.forEach(a => a.classList.toggle('on', a === cur && document.getElementById('plan')!.getBoundingClientRect().top > H * .45));
    }, ac.signal);
    return () => ac.abort();
  }, []);
  return (
    <header className="nav" ref={ref}>
      <a href="#top" aria-label="Home">
        <Mark />
      </a>
      <nav className="nl" aria-label="Sections">
        <a className="k" href="#see">See it work</a>
        <a className="k" href="#how">Why AI fails</a>
        <a className="k" href="#products">Products</a>
        <a className="k" href="#steps">How it works</a>
      </nav>
      <a className="btn s" href="#plan">
        <span>Plan an eval</span>
        <i aria-hidden="true">
          <svg viewBox="0 0 20 20"><path d="M6 6l8 8M14 7.5V14H7.5" /></svg>
        </i>
      </a>
    </header>
  );
}
