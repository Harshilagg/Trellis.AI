'use client';

import { useSyncExternalStore } from 'react';

const QUERY = '(prefers-reduced-motion:reduce)';

const subscribe = (cb: () => void) => {
  const mq = matchMedia(QUERY);
  mq.addEventListener('change', cb);
  return () => mq.removeEventListener('change', cb);
};

/** True when the visitor asked for reduced motion. False during server rendering. */
export const useReducedMotion = (): boolean =>
  useSyncExternalStore(
    subscribe,
    () => matchMedia(QUERY).matches,
    () => false,
  );

/** Read once, outside React (the reference reads it once at load). */
export const prefersReducedMotion = (): boolean =>
  typeof window !== 'undefined' && matchMedia(QUERY).matches;
