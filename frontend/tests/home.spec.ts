import { expect, test } from '@playwright/test';
import { fits } from './helpers';

test.beforeEach(async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#d0q')).not.toBeEmpty(); // its scripts have started
});

test('the example at the top follows the domain and the data', async ({ page }) => {
  await page.getByRole('button', { name: 'Banking', exact: true }).click();
  await expect(page.getByText('What does it cost to close the loan early?')).toBeVisible();
  await page.getByRole('button', { name: 'Industry data' }).click();
  await expect(page.getByText('It shared another customer’s details.')).toBeVisible();
  await expect(page.getByText('Example results')).toBeVisible();
});

test('the wheel has its pictures, and they are bent into place', async ({ page }) => {
  await expect(page.locator('.rc img')).toHaveCount(20);
  const bent = await page
    .locator('.rc')
    .evaluateAll((all) => all.filter((e) => getComputedStyle(e).transform.startsWith('matrix')));
  expect(bent.length).toBeGreaterThan(8);
});

test('values that were style attributes in the design still arrive', async ({ page }) => {
  const read = (selector: string, name: string) =>
    page
      .locator(selector)
      .evaluateAll((all, n) => all.map((e) => getComputedStyle(e).getPropertyValue(n)), name);
  expect((await read('#sp i', '--x')).filter(Boolean)).toHaveLength(5);
  expect((await read('#sl i', '--b')).filter(Boolean)).toHaveLength(5);
  expect((await read('.st3 li', '--i')).filter(Boolean)).toEqual(['0', '1', '2']);
  expect((await read('#wg i', '--n')).at(-1)).toBe('89');
});

test('the sample card counts real questions', async ({ page }) => {
  await expect(page.locator('#wn')).toHaveText('30 questions ready');
  await page.locator('#wc').getByRole('button', { name: 'Lending' }).click();
  await expect(page.locator('#wn')).toHaveText('21 questions ready');
});

test('the three failures and the planner work', async ({ page }) => {
  await page.getByRole('button', { name: 'Your refund will arrive in 5 to 7' }).click();
  await expect(page.locator('#v2')).toHaveText('Mistake found');
  await page.getByRole('tab', { name: 'Tamil' }).click();
  await expect(page.locator('#lp .big')).toHaveAttribute('lang', 'ta');
  await page.locator('#dn summary').click();
  await page.getByLabel('500 cases').or(page.locator('#pn3')).first().check();
  await expect(page.locator('#rs')).toContainText('250');
});

test('buttons lead to the product', async ({ page }) => {
  await page.locator('#join').getByRole('link', { name: 'Get started' }).click();
  await expect(page).toHaveURL('/get-started');
  await page.getByRole('link', { name: 'Home' }).first().click();
  await expect(page).toHaveURL('/');
  await page.getByRole('link', { name: 'Open app' }).first().click();
  await expect(page).toHaveURL('/evals');
});

test('it fits a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await fits(page);
});
