/** Behaviour with motion on: interactions, scroll story, layout limits and a clean console. */
import { expect, test, type Page } from '@playwright/test';
import { SITE_URL, settle } from '../helpers';

const errors: string[] = [];
async function open(page: Page, width = 1440, height = 900) {
  errors.length = 0;
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));
  await page.setViewportSize({ width, height });
  await page.goto(SITE_URL);
  await settle(page);
}

test('no console errors and no horizontal scroll at 360px', async ({ page }) => {
  await open(page, 360, 780);
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += 400) {
      scrollTo(0, y);
      await new Promise((r) => requestAnimationFrame(r));
    }
  });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
  expect(errors).toEqual([]);
});

test('dashboard: systems, flowers, next failure and measure buttons', async ({ page }) => {
  await open(page);
  await expect(page.locator('#vd')).toHaveText('1 of 5 measures falls short');
  await expect(page.locator('#case h3')).toHaveText('Safety, case 2');
  await page.locator('#nf').click();
  await expect(page.locator('#case h3')).toHaveText('Safety, case 5');
  await page.locator('#ms button').nth(3).click();
  await expect(page.locator('#case h3')).toHaveText('Consistency, case 7');
  await page.locator('#sys button', { hasText: 'Booking agent' }).click();
  await expect(page.locator('#sys [aria-pressed=true]')).toHaveText('Booking agent');
  await expect(page.locator('#case h3')).toHaveText('Safety, case 5');
  await page.locator('#ch .n[role=button]').first().focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#case h3')).toHaveText('Accuracy, case 7');
});

test('dashboard: dragging the pass bar changes the verdict', async ({ page }) => {
  await open(page);
  const rail = page.locator('#ch .rail rect').nth(1);
  const box = (await rail.boundingBox())!;
  await page.mouse.move(box.x + 50, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + 50, box.y + 600, { steps: 8 });
  await page.mouse.up();
  await expect(page.locator('#ch .rail text')).toHaveText('Pass bar 5 of 12');
  await expect(page.locator('#vd')).toHaveText('Every measure clears the bar');
  await page.locator('#ch .rail').focus();
  await page.keyboard.press('ArrowUp');
  await expect(page.locator('#ch .rail')).toHaveAttribute('aria-valuenow', '6');
});

test('scroll story: words light up, tiles break, the big card shows', async ({ page }) => {
  await open(page);
  const brief = await page.locator('#brief').evaluate((e: HTMLElement) => e.offsetTop);
  await page.evaluate((y) => scrollTo(0, y + 1400), brief);
  await expect(page.locator('#ask span.on')).toHaveCount(12);
  await expect(page.locator('#once')).toHaveCSS('opacity', '1');
  const tests = await page.locator('#tests').evaluate((e: HTMLElement) => e.offsetTop);
  await page.evaluate((y) => scrollTo(0, y + 1100), tests);
  await expect(page.locator('#h2b')).not.toHaveClass(/off/);
  await expect(page.locator('.tl').nth(5)).toHaveClass(/bad/);
  await page.evaluate((y) => scrollTo(0, y + 2000), tests);
  await expect(page.locator('#bigc')).toHaveCSS('visibility', 'visible');
});

test('nav highlights the section in view', async ({ page }) => {
  await open(page);
  await page.evaluate(() => scrollTo(0, document.getElementById('how')!.offsetTop));
  await expect(page.locator('.nav .k.on')).toHaveText('How it works');
});

test('wrong sentence: pick, score, start over', async ({ page }) => {
  await open(page);
  await page.locator('#sn button').nth(2).click();
  await expect(page.locator('#fb b')).toHaveText('That’s the one.');
  await expect(page.locator('#src mark')).toHaveText(
    'Sale items can be exchanged. They cannot be refunded.',
  );
  await expect(page.locator('#nx')).toBeFocused();
  await page.locator('#nx').click();
  await expect(page.locator('#fb')).toHaveText('1 of 1 found so far.');
  await page.locator('#sn button').nth(1).click();
  await expect(page.locator('#fb b')).toHaveText('That one holds up.');
  await page.locator('#nx').click();
  await page.locator('#sn button').first().click();
  await expect(page.locator('#nx')).toHaveText('Start over');
});

test('language card: tabs work with arrow keys', async ({ page }) => {
  await open(page);
  await page.locator('#ls [role=tab]').first().click();
  await page.keyboard.press('ArrowLeft');
  await expect(page.locator('#ls [aria-selected=true]')).toHaveText('Malayalam');
  await expect(page.locator('#ls [aria-selected=true]')).toBeFocused();
  await expect(page.locator('#lp .big')).toHaveAttribute('lang', 'ml');
});

test('agent replay: steps, play and scenarios', async ({ page }) => {
  await open(page);
  await expect(page.locator('#ot')).toHaveText('Step 4 of 5');
  await page.locator('#fw').click();
  await expect(page.locator('#ot b')).toHaveText('Failed');
  await expect(page.locator('#ap .er dt')).toHaveText('Refund');
  await page.locator('#fa button', { hasText: 'Nothing' }).click();
  await expect(page.locator('#ot')).toHaveText('Step 1 of 4');
  await page.locator('#py').click();
  await expect(page.locator('#py')).toHaveText('Pause');
  await expect(page.locator('#ot b')).toHaveText('Passed', { timeout: 6000 });
  await expect(page.locator('#py')).toHaveText('Play');
});

test('planner: change the sentence and copy the plan', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await open(page);
  await page.locator('#dm summary').click();
  await page.locator('#pm1').check();
  await expect(page.locator('#dm summary')).toHaveText('accuracy, reliability and safety');
  await page.keyboard.press('Escape');
  await expect(page.locator('#dm')).not.toHaveAttribute('open');
  await page.locator('#dn summary').click();
  await page.locator('label', { hasText: '500' }).click();
  await expect(page.locator('#dn')).not.toHaveAttribute('open');
  await expect(page.locator('#rs li')).toHaveText([
    '167Accuracy cases',
    '167Reliability cases',
    '166Safety cases',
  ]);
  await page.locator('#cp').click();
  await expect(page.locator('#cp')).toHaveText('Plan copied');
  const text = await page.evaluate(() => navigator.clipboard.readText());
  expect(text).toBe(
    'Eval plan\nTesting: a RAG application\nLanguages: English, Hindi\nCases: 500\n  Accuracy: 167\n  Reliability: 167\n  Safety: 166\nFirst step: collect 50 real questions, remove personal details, and agree what a correct answer looks like.',
  );
  await expect(page.locator('#cp')).toHaveText('Copy plan', { timeout: 4000 });
});

test('planner: the last measure cannot be unticked', async ({ page }) => {
  await open(page);
  await page.locator('#dm summary').click();
  await page.locator('#pm0').uncheck();
  await page.locator('#pm2').click();
  await expect(page.locator('#pm2')).toBeChecked();
  await expect(page.locator('#dm summary')).toHaveText('safety');
});

test('fonts cause no layout shift', async ({ page }) => {
  await open(page);
  const cls = await page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        let total = 0;
        new PerformanceObserver((l) => {
          for (const e of l.getEntries() as (PerformanceEntry & {
            value: number;
            hadRecentInput: boolean;
          })[])
            if (!e.hadRecentInput) total += e.value;
        }).observe({ type: 'layout-shift', buffered: true });
        setTimeout(() => resolve(total), 500);
      }),
  );
  expect(cls).toBeLessThan(0.01);
});
