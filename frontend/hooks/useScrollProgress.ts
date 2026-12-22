'use client';

import type { RefObject } from 'react';
import { pinProgress } from '@/lib/scroll';
import { prefersReducedMotion } from './useReducedMotion';
import { useScrollFrame } from './useScrollFrame';

/**
 * For a tall section whose child is `position: sticky`: reports how far the section has
 * scrolled through the window (0..1) on every frame it moves. With reduced motion the
 * section is one screen tall and progress is always 1, so final states show.
 */
export const useScrollProgress = (
  section: RefObject<HTMLElement | null>,
  onProgress: (p: number, calm: boolean) => void,
): void => {
  useScrollFrame(() => {
    const el = section.current;
    if (!el) return;
    const calm = prefersReducedMotion();
    onProgress(pinProgress(el, calm), calm);
  });
};
