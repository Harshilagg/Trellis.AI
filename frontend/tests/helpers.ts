import { expect, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const axe = readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8');

/** The product has no name yet. Only commands and addresses, shown as code, may hold the old one. */
async function nameless(page: Page): Promise<void> {
  const words = await page.evaluate(() => {
    const body = document.body.cloneNode(true) as HTMLElement;
    body.querySelectorAll('code, pre, script, style').forEach((e) => e.remove());
    const labels = [...body.querySelectorAll('[aria-label], [title], [alt]')].map(
      (e) => `${e.getAttribute('aria-label')} ${e.getAttribute('title')} ${e.getAttribute('alt')}`,
    );
    return [document.title, body.textContent, ...labels].join(' ');
  });
  // the one place where people see it, as the owner asked
  const rest = words.replaceAll('Trellis datasets', '');
  expect(/.{0,30}trellis.{0,30}/i.exec(rest)?.[0], page.url()).toBeUndefined();
}

/** Automatic accessibility checks: names, labels, structure and contrast (WCAG A and AA). */
export async function accessible(page: Page): Promise<void> {
  await nameless(page);
  await page.evaluate(axe);
  const problems = await page.evaluate(async () => {
    // @ts-expect-error axe was added to the page above
    const found = await window.axe.run(document, {
      runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'],
    });
    return found.violations.map(
      (v: { id: string; nodes: { html: string; failureSummary: string }[] }) =>
        `${v.id}: ${v.nodes[0]?.html.slice(0, 160)} ${v.nodes[0]?.failureSummary.slice(0, 200)}`,
    );
  });
  expect(problems, page.url()).toEqual([]);
}

/** Words of the backend, and quotas, that must not be on a screen. */
const INTERNAL =
  /\b(targets?|judges?|wilson|client pack|trellis pack|traces?|breaker|firestore|quota|\w+_API_KEY\w*|private_test)\b/i;

/** In the app a test is a run and its questions are a dataset. There is nothing to sign in to. */
const OTHER_WORDS = /\b(evals?|packs?|case sets?|sign(ed)? (in|out)|organi[sz]ation)\b/i;

export async function plainWords(page: Page): Promise<void> {
  const text = await page.locator('main').innerText();
  expect(INTERNAL.exec(text)?.[0], page.url()).toBeUndefined();
  if (new URL(page.url()).pathname.startsWith('/evals'))
    expect(OTHER_WORDS.exec(text)?.[0], page.url()).toBeUndefined();
}

/** Evals never mentions the other product: no text, label, title or link. */
export async function noSecurity(page: Page): Promise<void> {
  const found = await page.evaluate(() => {
    const body = document.body.cloneNode(true) as HTMLElement;
    body.querySelectorAll('script, style').forEach((e) => e.remove());
    const said = [document.title, body.textContent];
    for (const e of document.querySelectorAll('body *:not(script)'))
      for (const { name, value } of e.attributes) said.push(`${name}=${value}`);
    return said.filter((s) => /security/i.test(s ?? '')).map((s) => s?.slice(0, 200));
  });
  expect(found, page.url()).toEqual([]);
}

/** Nothing may be wider than the window, and no link or button may cover another. */
export async function fits(page: Page): Promise<void> {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra, `${page.url()} scrolls sideways`).toBeLessThanOrEqual(0);
  const covered = await page.evaluate(() => {
    const boxes = [...document.querySelectorAll('a:not(.skip), button')]
      .filter((e) => e.checkVisibility())
      .flatMap((e) => [...e.getClientRects()].map((r) => ({ e, r })));
    return boxes.flatMap((a, n) =>
      boxes
        .slice(n + 1)
        .filter(
          (b) =>
            a.e !== b.e &&
            Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left) > 2 &&
            Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top) > 6,
        )
        .map((b) => `${a.e.textContent} / ${b.e.textContent}`),
    );
  });
  expect(covered, `${page.url()} has overlapping links`).toEqual([]);
}

const taken = new Map<string, number>(); // a page in several states gets a picture of each

/** With SHOTS=folder, keep a picture of the page, to look at it. */
export async function picture(page: Page, size: 'desktop' | 'phone'): Promise<void> {
  const folder = process.env.SHOTS;
  if (!folder) return;
  const name = new URL(page.url()).pathname.replace(/_[0-9a-f]{12}/, '').replaceAll('/', '-');
  const nth = (taken.get(size + name) ?? 0) + 1;
  taken.set(size + name, nth);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `${folder}/${size}${name}${nth > 1 ? `--${nth}` : ''}.png`,
    fullPage: true,
  });
}
