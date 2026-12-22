/**
 * Pixel comparison of the built page against design/reference.html, with reduced motion on
 * and every Bloom canvas masked. The limit is 0.5% of pixels. Never loosen it.
 */
import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import pixelmatch from 'pixelmatch';
import { PNG } from 'pngjs';
import { REFERENCE_URL, SITE_URL, freshRaster, settle } from '../helpers';

const LIMIT = 0.005;
const WIDTHS = [360, 768, 1024, 1180, 1440, 1920];
const HEIGHT = 900;
const SECTIONS = [
  '.nav',
  '.hero',
  '#brief',
  '#tests',
  '#how',
  '#products',
  '#questions',
  '#plan',
  'footer.end',
];
const DIFF_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '__diff__');

type Shot = (page: Page) => Promise<Buffer>;
const masks = (page: Page) => [page.locator('canvas')];

async function capture(page: Page, url: string, width: number, shot: Shot): Promise<Buffer> {
  await page.setViewportSize({ width, height: HEIGHT });
  await page.goto(url);
  await settle(page);
  await freshRaster(page);
  return shot(page);
}

function compare(name: string, a: Buffer, b: Buffer): number {
  const ref = PNG.sync.read(a),
    got = PNG.sync.read(b);
  expect(`${got.width}x${got.height}`, `${name}: size`).toBe(`${ref.width}x${ref.height}`);
  const diff = new PNG({ width: ref.width, height: ref.height });
  const bad = pixelmatch(ref.data, got.data, diff.data, ref.width, ref.height, { threshold: 0.1 });
  const ratio = bad / (ref.width * ref.height);
  if (ratio > LIMIT) {
    mkdirSync(DIFF_DIR, { recursive: true });
    const f = name.replace(/[^a-z0-9-]+/gi, '_');
    writeFileSync(resolve(DIFF_DIR, `${f}.ref.png`), a);
    writeFileSync(resolve(DIFF_DIR, `${f}.got.png`), b);
    writeFileSync(resolve(DIFF_DIR, `${f}.diff.png`), PNG.sync.write(diff));
  }
  return ratio;
}

async function check(page: Page, name: string, width: number, shot: Shot) {
  const ref = await capture(page, REFERENCE_URL, width, shot);
  const got = await capture(page, SITE_URL, width, shot);
  const ratio = compare(name, ref, got);
  expect(ratio, `${name}: ${(ratio * 100).toFixed(3)}% of pixels differ`).toBeLessThanOrEqual(
    LIMIT,
  );
}

for (const width of WIDTHS) {
  test.describe(`${width}px`, () => {
    for (const sel of SECTIONS) {
      test(`section ${sel}`, async ({ page }) => {
        await check(page, `${width}-${sel}`, width, (p) =>
          p
            .locator(sel)
            .first()
            .screenshot({ mask: masks(p), animations: 'disabled' }),
        );
      });
    }

    test('full page', async ({ page }) => {
      await check(page, `${width}-full`, width, (p) =>
        p.screenshot({ fullPage: true, mask: masks(p), animations: 'disabled' }),
      );
    });

    for (const [sel, at] of [
      ['#brief', 0],
      ['#brief', 0.5],
      ['#tests', 0],
      ['#tests', 0.5],
    ] as const) {
      test(`scrolled into ${sel} at ${at}`, async ({ page }) => {
        await check(page, `${width}-${sel}-${at}`, width, async (p) => {
          await p.evaluate(
            ([s, f]) => {
              const el = document.querySelector<HTMLElement>(s)!;
              scrollTo(0, el.offsetTop + el.offsetHeight * f);
            },
            [sel, at] as const,
          );
          await p.evaluate(
            () =>
              new Promise<void>((r) =>
                requestAnimationFrame(() => requestAnimationFrame(() => r())),
              ),
          );
          await freshRaster(p);
          return p.screenshot({ mask: masks(p), animations: 'disabled' });
        });
      });
    }
  });
}
