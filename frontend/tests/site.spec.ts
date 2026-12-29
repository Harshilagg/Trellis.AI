import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { accessible, fits, picture, plainWords } from './helpers';

const PAGES = [
  '/', '/products/evals', '/products/security', '/products/data', '/solutions/ai-apps',
  '/solutions/models', '/solutions/bfsi', '/solutions/healthcare', '/docs',
  '/docs/getting-started', '/docs/connect-a-system', '/docs/case-format',
  '/docs/reading-a-score', '/docs/trace-format', '/sample-report', '/trust', '/get-started',
]; // prettier-ignore

for (const path of PAGES)
  test(`page ${path}`, async ({ page }) => {
    const problems: string[] = [];
    page.on('console', (m) => m.type() === 'error' && problems.push(m.text()));
    page.on('request', (r) => {
      const url = new URL(r.url());
      if (url.hostname !== '127.0.0.1') problems.push(`loads ${url.href}`);
    });
    const reply = await page.goto(path);
    expect(reply?.status()).toBe(200);
    await expect(page.locator('h1')).toHaveCount(1);
    await accessible(page);
    // these describe formats and rules in the API's own words
    if (!/docs|trust/.test(path)) await plainWords(page);
    await picture(page, 'desktop');
    await page.setViewportSize({ width: 375, height: 800 });
    await fits(page);
    await picture(page, 'phone');
    expect(problems).toEqual([]);
  });

test('every link of the site leads somewhere', async ({ page, request }) => {
  const links = new Set<string>();
  for (const path of PAGES) {
    await page.goto(path);
    const hrefs = await page
      .locator('a[href^="/"]')
      .evaluateAll((all) => all.map((a) => a.getAttribute('href') ?? ''));
    hrefs.forEach((href) => links.add(href));
  }
  for (const link of links) {
    const [path = '', place] = link.split('#');
    const reply = await request.get(path);
    expect(reply.status(), link).toBe(200);
    if (place) expect(await reply.text(), link).toContain(`id="${place}"`);
  }
});

test('numbers about the sample come from the pack', async ({ page }) => {
  const pack = readFileSync('../packs/bfsi_india_v0_public_sample.jsonl', 'utf8');
  const total = pack.split('\n').filter(Boolean).length;
  await page.goto('/products/data');
  await expect(page.getByText(`${total} questions about Indian banking`)).toBeVisible();
  const counts = await page.locator('table td.num').allInnerTexts();
  expect(counts.reduce((sum, n) => sum + Number(n), 0)).toBe(total);
});

test('the sample report is the real one, and holds nothing private', async ({ page, request }) => {
  await page.goto('/sample-report');
  await expect(page.locator('.answer.failed')).toHaveCount(5);
  await expect(page.getByText('66.7%')).toBeVisible();
  const report = await request.get('/sample-report.html');
  expect(report.headers()['content-security-policy']).toContain('sandbox');
  const text = await report.text();
  expect(text).not.toMatch(/\/Users\/|skymiles|org_[0-9a-f]{12}|tgt_[0-9a-f]{12}/i);
});

test('the menu works with the keyboard, the mouse and on a phone', async ({ page }) => {
  for (const path of ['/', '/trust']) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(path);
    const products = page.getByRole('button', { name: 'Products' });
    const sectors = page.getByRole('button', { name: 'Sectors' });
    const security = page.getByRole('link', { name: /Security Coming soon/ });
    await products.focus();
    await page.keyboard.press('Enter');
    await expect(security).toBeVisible();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Escape');
    await expect(security).toBeHidden();
    await expect(products).toBeFocused();
    // one list at a time, and a click elsewhere closes it
    await products.click();
    await sectors.click();
    await expect(products).toHaveAttribute('aria-expanded', 'false');
    await expect(sectors).toHaveAttribute('aria-expanded', 'true');
    await page.mouse.click(640, 700);
    await expect(sectors).toHaveAttribute('aria-expanded', 'false');

    await page.setViewportSize({ width: 375, height: 800 });
    const menu = page.getByRole('button', { name: 'Menu' });
    await expect(products).toBeHidden();
    await menu.click();
    await products.click();
    await sectors.click();
    await expect(security).toBeVisible();
    const box = await page.locator('.topbar').boundingBox();
    expect(box!.x).toBeGreaterThan(0);
    expect(box!.x + box!.width).toBeLessThan(375);
    await page.keyboard.press('Escape');
    await expect(products).toBeHidden();
    await menu.click();
    await sectors.click();
    await page.getByRole('link', { name: /Healthcare With/ }).click();
    await expect(page).toHaveURL('/solutions/healthcare');
  }
});

test('the menu marks where you are', async ({ page }) => {
  await page.goto('/docs/trace-format');
  const main = page.getByRole('navigation', { name: 'Main' });
  await expect(main.getByRole('link', { name: 'Docs' })).toHaveAttribute('aria-current', 'page');
  await page.goto('/products/data');
  await expect(main.getByRole('button', { name: 'Products' })).toHaveClass(/current/);
});

test('only this computer’s own names are answered', async ({ request }) => {
  const reply = await request.get('/', { headers: { host: 'trellis.attacker.test' } });
  expect(reply.status()).toBe(421);
});

test('the partner form checks its answers and never pretends to send', async ({ page }) => {
  await page.goto('/get-started');
  const form = page.getByRole('form', { name: 'Build it with us' });
  await form.getByRole('button', { name: 'Send' }).click();
  await expect(form.getByLabel('Company')).toBeFocused();
  await expect(form.locator('em')).toHaveCount(6);
  await accessible(page);

  await form.getByLabel('Company').fill('Example Ltd');
  await form.getByLabel('Work email').fill('someone@example.com');
  await form.getByLabel('Your role').fill('Engineer');
  await form.getByLabel('Agent').check();
  await form.getByLabel('Sector').selectOption('Insurance');
  await form.getByLabel('Accuracy').check();
  await form.getByLabel('Data leaks').check();
  const posts: string[] = [];
  page.on('request', (r) => r.method() === 'POST' && posts.push(r.url()));
  await form.getByRole('button', { name: 'Send' }).click();
  await expect(form.getByRole('status')).toContainText('nothing was sent');
  await expect(form.locator('em')).toHaveCount(0);
  expect(posts).toEqual([]);
});
