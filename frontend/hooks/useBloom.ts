'use client';

import { useEffect, useRef, type RefObject } from 'react';
import { VERTEX_SHADER, compiledFragmentShader } from '@/lib/shader';
import { prefersReducedMotion } from './useReducedMotion';

/** centre x, centre y, scale, optional fade line height, optional fade line x. */
export type BloomPlacement = [number, number, number, number?, number?];
export interface BloomOptions {
  /** 0 on white, 1 on green. */
  dark: 0 | 1;
  /** Where the flower sits, measured each frame. */
  at: (canvas: HTMLCanvasElement) => BloomPlacement;
}

/**
 * The translucent flower, ported from the reference bloom(): a full-screen triangle and the
 * fragment shader. Pauses off screen. On a slow device it halves the resolution, then holds
 * still. With reduced motion it draws one still frame.
 */
export const useBloom = (canvasRef: RefObject<HTMLCanvasElement | null>, o: BloomOptions): void => {
  const opts = useRef(o);
  useEffect(() => {
    opts.current = o;
  });

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const gl = cv.getContext('webgl', {
      antialias: false,
      alpha: false,
      preserveDrawingBuffer: true,
    });
    if (!gl) return;
    const calm = prefersReducedMotion();
    const sh = (t: number, s: string) => {
      const x = gl.createShader(t)!;
      gl.shaderSource(x, s);
      gl.compileShader(x);
      if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(x));
      return x;
    };
    const P = gl.createProgram();
    gl.attachShader(P, sh(gl.VERTEX_SHADER, VERTEX_SHADER));
    gl.attachShader(P, sh(gl.FRAGMENT_SHADER, compiledFragmentShader()));
    gl.linkProgram(P);
    if (!gl.getProgramParameter(P, gl.LINK_STATUS)) {
      cv.style.display = 'none';
      return;
    }
    gl.useProgram(P);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.bindAttribLocation(P, 0, 'a');
    gl.vertexAttribPointer(gl.getAttribLocation(P, 'a'), 2, gl.FLOAT, false, 0, 0);
    const U = (n: string) => gl.getUniformLocation(P, n);
    const u = {
      R: U('R'),
      M: U('M'),
      T: U('T'),
      D: U('D'),
      Z: U('Z'),
      O: U('O'),
      C: U('C'),
      HH: U('HH'),
      HX: U('HX'),
    };
    let mx = 0,
      my = 0,
      x = 0,
      y = 0,
      on = false,
      raf = 0,
      t0 = 0,
      last = 0,
      res = 1,
      slow = 0,
      fr = 0,
      still = false;

    function size() {
      const d = Math.min(devicePixelRatio || 1, 1.25) * res,
        w = cv!.clientWidth,
        h = cv!.clientHeight;
      if (!w) return;
      cv!.width = w * d;
      cv!.height = h * d;
      gl!.viewport(0, 0, cv!.width, cv!.height);
      paint(performance.now());
    }
    function paint(t: number) {
      if (!t0) t0 = t;
      x += (mx - x) * 0.05;
      y += (my - y) * 0.05;
      const p = opts.current.at(cv!),
        op = calm || still ? 1 : 1 - Math.pow(1 - Math.min(1, (t - t0) / 2200), 3);
      gl!.uniform2f(u.R, cv!.width, cv!.height);
      gl!.uniform2f(u.M, x, y);
      gl!.uniform1f(u.T, calm ? 4 : t / 1000);
      gl!.uniform1f(u.D, opts.current.dark);
      gl!.uniform1f(u.Z, p[2]);
      gl!.uniform1f(u.O, op);
      gl!.uniform2f(u.C, p[0], p[1]);
      gl!.uniform1f(u.HH, p[3] || 0);
      gl!.uniform1f(u.HX, p[4] ?? 0.5);
      gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    }
    /* slow device: halve the resolution, then hold the flower still */
    function loop(t: number) {
      raf = 0;
      if (t - last > 30) {
        if (last && t - last < 1500) {
          fr++;
          if (t - last > 75) slow++;
          if (fr === 12) {
            if (slow > 7) {
              if (res === 1) {
                res = 0.5;
                size();
              } else still = true;
            }
            fr = slow = 0;
          }
        }
        last = t;
        paint(t);
      }
      if (on && !calm && !still) raf = requestAnimationFrame(loop);
    }
    const move = (e: PointerEvent) => {
      mx = (e.clientX / innerWidth) * 2 - 1;
      my = 1 - (e.clientY / innerHeight) * 2;
    };
    addEventListener('pointermove', move, { passive: true });
    const ro = new ResizeObserver(size);
    ro.observe(cv);
    const io = new IntersectionObserver(([e]) => {
      on = !!e?.isIntersecting;
      if (on && !raf && !still) raf = requestAnimationFrame(loop);
    });
    io.observe(cv);
    return () => {
      removeEventListener('pointermove', move);
      ro.disconnect();
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [canvasRef]);
};
