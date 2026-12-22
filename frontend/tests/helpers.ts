import type { Page } from '@playwright/test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, resolve } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
/** The design reference, opened straight from disk. */
export const REFERENCE_URL = pathToFileURL(resolve(here, '../../design/reference.html')).href;
/** The built page, served from out/. */
export const SITE_URL = '/';

/** Wait until fonts are in, the dashboard has drawn, and two frames have painted. */
export async function settle(page: Page): Promise<void> {
  await page.waitForLoadState('load');
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await page.locator('#ch .n').first().waitFor({ state: 'attached' });
  await page.evaluate(
    () => new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))),
  );
}

/**
 * Repaint composited layers from scratch. A layer with will-change:transform keeps the raster
 * it got at its first position, so its text depends on when web fonts arrived (in the
 * reference this flips between runs). Dropping and restoring will-change gives both pages a
 * fresh raster at their final position. It changes paint history only, never layout.
 */
export async function freshRaster(page: Page): Promise<void> {
  await page.evaluate(async () => {
    const frames = () =>
      new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())));
    const s = document.createElement('style');
    s.textContent = '*{will-change:auto!important}';
    document.head.append(s);
    await frames();
    s.remove();
    await frames();
  });
}
