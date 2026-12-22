'use client';

import { useRef } from 'react';
import { useBloom, type BloomOptions } from '@/hooks/useBloom';

interface BloomProps extends BloomOptions {
  id: string;
}

/** A canvas that draws the flower. Decorative, hidden from assistive technology. */
export function Bloom({ id, dark, at }: BloomProps) {
  const ref = useRef<HTMLCanvasElement>(null);
  useBloom(ref, { dark, at });
  return <canvas id={id} ref={ref} aria-hidden="true" />;
}
