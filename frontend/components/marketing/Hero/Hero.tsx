'use client';

import { useRef } from 'react';
import { Dashboard } from '../Dashboard';
import { DotField, type DotFieldApi } from '../DotField';
import { PictureWheel } from '../PictureWheel';

/** Header: headline, picture wheel, paragraph, two buttons and the dashboard, over a quiet field of dots. */
export function Hero() {
  const fieldRef = useRef<DotFieldApi | null>(null);
  return (
    <section className="hx h0x">
      <DotField apiRef={fieldRef} />
      <div className="hc">
        <h1>We test your AI for accuracy, safety and more.</h1>
        <PictureWheel />
        <p className="ld">In any domain, on your own data or on industry data. You see every answer that failed, and why.</p>
        <div className="rw">
          <a className="btn" href="#plan">Plan an eval</a>
          <a className="btn q" href="#see">See how it works</a>
        </div>
        <Dashboard fieldRef={fieldRef} />
      </div>
    </section>
  );
}
