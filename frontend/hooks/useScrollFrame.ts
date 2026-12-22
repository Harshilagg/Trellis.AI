'use client';

import { useEffect, useRef } from 'react';

type Listener = () => void;
const listeners = new Set<Listener>();
let queued = 0;

const runAll = () => {
  queued = 0;
  listeners.forEach((l) => l());
};
const tick = () => {
  if (!queued) queued = requestAnimationFrame(runAll);
};

/**
 * Calls `onFrame` at most once per animation frame while the page scrolls or resizes,
 * once on mount, and again when web fonts finish loading. Every scroll-driven part of the
 * page shares one scroll listener, like the reference's single story() pass.
 */
export const useScrollFrame = (onFrame: Listener): void => {
  const cb = useRef(onFrame);
  useEffect(() => {
    cb.current = onFrame;
  });
  useEffect(() => {
    const l: Listener = () => cb.current();
    if (listeners.size === 0) {
      addEventListener('scroll', tick, { passive: true });
      addEventListener('resize', tick);
    }
    listeners.add(l);
    l();
    let live = true;
    document.fonts?.ready.then(() => live && l());
    return () => {
      live = false;
      listeners.delete(l);
      if (listeners.size === 0) {
        removeEventListener('scroll', tick);
        removeEventListener('resize', tick);
      }
    };
  }, []);
};
