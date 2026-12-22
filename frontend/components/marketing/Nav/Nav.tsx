'use client';

import { useState } from 'react';
import { NAV_LINKS, PLAN_CTA } from '@/content/site-content';
import { useScrollFrame } from '@/hooks/useScrollFrame';
import { Mark } from '../Symbols';

/** Floating pill navigation. Highlights the section in view until the planner arrives. */
export function Nav() {
  const [current, setCurrent] = useState<string | null>(null);
  useScrollFrame(() => {
    let cur: string | null = null;
    for (const { href } of NAV_LINKS) {
      const t = document.querySelector(href);
      if (t && t.getBoundingClientRect().top < innerHeight * 0.45) cur = href;
    }
    const plan = document.getElementById('plan');
    setCurrent(plan && plan.getBoundingClientRect().top > innerHeight * 0.45 ? cur : null);
  });
  return (
    <header className="nav">
      <a href="#top" aria-label="Home">
        <Mark />
      </a>
      {NAV_LINKS.map(({ href, label }) => (
        <a
          key={href}
          className={current === href ? 'k on' : 'k'}
          href={href}
          aria-current={current === href ? 'location' : undefined}
        >
          {label}
        </a>
      ))}
      <a className="btn s" href="#plan">
        {PLAN_CTA}
      </a>
    </header>
  );
}
