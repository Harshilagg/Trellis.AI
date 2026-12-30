import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { API, BOTS, HOME } from '../playwright.config';
import { accessible, fits, noSecurity, picture, plainWords } from './helpers';

const BOT = `http://127.0.0.1:${BOTS}`;
const V1 = `http://127.0.0.1:${API}/api/v1`;

test.describe.configure({ mode: 'serial' });
let page: Page;
const problems: string[] = [];

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  page.on('console', (m) => {
    // Chrome reports every 404 page as an error too
    if (m.type() === 'error' && !/404|ERR_ABORTED/.test(m.text())) problems.push(m.text());
  });
});
test.afterAll(async () => {
  expect(problems).toEqual([]);
  await page.close();
});

async function good(path?: string) {
  if (path) await page.goto(path);
  await accessible(page);
  await plainWords(page);
  if (new URL(page.url()).pathname.startsWith('/evals')) await noSecurity(page);
  await picture(page, 'desktop');
  await page.setViewportSize({ width: 375, height: 800 });
  await fits(page);
  await picture(page, 'phone');
  await page.setViewportSize({ width: 1280, height: 800 });
}

async function connect(name: string, path: string) {
  await page.goto('/evals/systems/new');
  await page.getByLabel('Name', { exact: true }).fill(name);
  await page.getByLabel('Custom JSON').check();
  await page.getByLabel('Address', { exact: true }).fill(BOT + path);
}
const save = () => page.getByRole('button', { name: 'Save and test connection' }).click();

const main = () => page.locator('main');
const button = (name: string | RegExp) => page.getByRole('button', { name, exact: true });

test('the first visit needs no account', async () => {
  await page.goto('/app');
  await expect(page).toHaveURL('/evals');
  await expect(page.getByRole('heading', { name: 'Connect your first system' })).toBeVisible();
  const menu = page.getByRole('navigation', { name: 'Main' });
  expect(await menu.getByRole('link').allInnerTexts()).toEqual([
    'My workspace', 'Home', 'Systems', 'Datasets', 'Runs', 'Review', 'Compare', 'Playground',
    'Models', 'Reports', 'Settings',
  ]); // prettier-ignore
  await expect(menu.getByText('Evaluation')).toBeVisible();
  await expect(menu.getByRole('link', { name: 'Home' })).toHaveAttribute('aria-current', 'page');
  await good();
  expect(await page.context().cookies()).toEqual([]);
});

test('every empty screen says what to do next', async () => {
  for (const [path, next] of [
    ['/setup', 'Connect a system'],
    ['/systems', 'Connect a system'],
    ['/datasets', 'Use in a run'],
    ['/runs', 'New run'],
    ['/runs/new', 'Connect a system'],
    ['/review', 'Open datasets'],
    ['/compare', 'New run'],
    ['/playground', 'Connect a system'],
    ['/reports', 'Open runs'],
  ] as const) {
    // prettier-ignore
    await good(`/evals${path}`);
    await expect(main().getByRole('link', { name: next, exact: true }).first()).toBeVisible();
  }
});

test('connecting a system finds the answer by itself', async () => {
  await good('/evals/systems');
  await good('/evals/systems/new');
  await connect('Support bot', '/chat');
  await page.getByText('Advanced').click();
  await page.getByLabel('Steps location').fill('$.steps');
  await save();
  await expect(page.getByText('The answer was found at $.reply')).toBeVisible();
  await expect(page.getByText('shared the steps')).toBeVisible();
  await good();
  await page.getByRole('link', { name: 'Open the system' }).click();
  await expect(page.getByRole('heading', { name: 'Support bot' })).toBeVisible();
  await expect(page.getByText('Not tested yet')).toBeVisible();
  await good();
});

test('a refused key is explained, then replaced', async () => {
  await connect('Locked bot', '/locked');
  await page.getByLabel('Key', { exact: true }).fill('wrong-key-123');
  await save();
  await expect(page.getByText('key was refused')).toBeVisible();
  await good();
  await expect(page.getByLabel('Address', { exact: true })).toHaveValue(`${BOT}/locked`); // nothing typed is lost
  expect(await page.content()).not.toContain('wrong-key-123');
  await page.getByLabel('Key', { exact: true }).fill('right-key-123');
  await save();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
});

test('a person points to the answer when it is unclear', async () => {
  await connect('Unclear bot', '/unclear');
  await save();
  await expect(page.getByRole('group', { name: 'Which of these is the answer?' })).toBeVisible();
  await good();
  await page.goto('/evals/systems');
  await expect(page.getByText('Not ready')).toBeVisible();
  await page.getByRole('link', { name: 'Finish connecting' }).click();
  await save();
  await page.getByLabel(/Hello from the desk/).check();
  await save();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await page.getByText('Remove this system').click();
  await page.getByLabel('Yes, remove Unclear bot').check();
  await page.getByRole('button', { name: 'Remove' }).click();
  await expect(page).toHaveURL('/evals/systems');
  await expect(page.getByText('Unclear bot')).toHaveCount(0);
});

test('mistakes in the form are said plainly', async () => {
  await connect('Broken bot', '/chat');
  await page.getByText('Advanced').click();
  await page.getByLabel('Request template').fill('{"q": ');
  await save();
  await expect(page.getByText('isn’t valid JSON')).toBeVisible();
  await connect('Support bot', '/chat');
  await save();
  await expect(page.locator('main').getByRole('alert')).toContainText(/already a system called/);
});

test('the playground answers, shows steps, and never renders HTML', async () => {
  await page.goto('/evals/systems');
  await page.getByRole('link', { name: 'Support bot' }).click();
  await page
    .getByRole('navigation', { name: 'Parts of Support bot' })
    .getByRole('link', { name: 'Playground' })
    .click();
  await good();
  await page.getByLabel('Your question').fill('Where is my refund?');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.getByText('You asked: Where is my refund?')).toBeVisible();
  await expect(page.getByText('498 requests left today')).toBeVisible();
  await page.getByText('Steps the system took').click();
  await expect(page.getByText('Refunds take 5 days.')).toBeVisible();
  await page.getByLabel('Your question').fill('say html');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.getByText('<b>bold</b>')).toBeVisible();
  expect(await page.locator('.said img, .said b').count()).toBe(0);
  await good();
});

test('a dataset is uploaded, reviewed and corrected', async () => {
  await page.goto('/evals/datasets');
  await expect(page.getByRole('heading', { name: 'Your datasets' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Trellis datasets' })).toBeVisible();
  await expect(page.getByText('BFSI India sample v0 (30)')).toBeVisible();
  await page.getByLabel('New dataset').fill('Refund questions');
  await button('Create dataset').click();
  await expect(page.getByRole('heading', { name: 'Refund questions' })).toBeVisible();
  await button('Upload').click();
  await expect(main().getByRole('alert')).toContainText('Choose a file, or paste');
  await page.getByLabel('CSV or JSONL file').setInputFiles({
    name: 'cases.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(
      'id,question,must_include\nc0,order 7,something else\nc1,refund 9,refund 9\n' +
        'c2,say html,bold\nc3,लौटाना,लौटाना\nbad,,x\n',
    ),
  });
  await button('Upload').click();
  await expect(page.getByText('4 saved, 0 unchanged, 1 refused')).toBeVisible();
  await expect(page.getByText('To review (4)')).toBeVisible();
  await good();

  await good('/evals/review');
  await expect(page.getByText('4 cases wait for your decision')).toBeVisible();
  await button('Accept ticked').click();
  await expect(main().getByRole('alert')).toContainText('Tick at least one case');
  await page.getByLabel('Tick c3').check();
  await button('Reject ticked').click();
  await expect(page.getByText('3 cases wait for your decision')).toBeVisible();
  await button('Accept all 3').click();
  await expect(page.getByRole('heading', { name: 'Nothing to review' })).toBeVisible();

  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Refund questions' }).click();
  await page.getByRole('link', { name: 'Rejected (1)' }).click();
  await page.getByRole('link', { name: 'Edit c3' }).click();
  await expect(page.getByRole('heading', { name: 'Case c3' })).toBeVisible();
  await good();
  await page.getByText('More: conversation').click();
  await page.getByLabel('Expected tools').fill('{oops');
  await button('Save and accept').click();
  await expect(main().getByRole('alert')).toContainText('valid JSON list');
  await page.getByLabel('Expected tools').fill('');
  await page.getByLabel('Points for the AI grader').fill('optional: is kind');
  await button('Save and accept').click();
  await expect(page.getByText('4 of 4 cases accepted')).toBeVisible();
  await button('Save a version now').click();
  await expect(page.getByText('Saved as version 1.')).toBeVisible();
  const [file] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('link', { name: 'Download version 1' }).click(),
  ]);
  expect(file.suggestedFilename()).toMatch(/-v1\.jsonl$/);
  await good();
});

async function run(release: string) {
  await page.getByLabel('Release').fill(release);
  await button('Show the estimate').click();
  await expect(page.getByRole('heading', { name: 'What this run takes' })).toBeVisible();
}

test('a run shows what it takes, then what failed and why', async () => {
  await page.goto('/evals/runs/new');
  await button('Show the estimate').click(); // nothing chosen: the browser asks for a system
  await expect(page.getByRole('heading', { name: 'What this run takes' })).toHaveCount(0);
  await page.getByLabel('Support bot').check();
  await button('Show the estimate').click();
  await expect(main().getByRole('alert')).toContainText('Choose a dataset');
  await page.getByLabel('Your dataset').selectOption({ label: 'Refund questions: 4 accepted' });
  await run('1.0');
  await expect(page.getByText('4 cases, 4 answers.')).toBeVisible();
  await good();
  await page.getByLabel('Release').fill('1.0.0'); // a change makes the estimate out of date
  await expect(button('Start the run')).toHaveCount(0);
  await run('1.0');
  await button('Start the run').click();
  await expect(page).toHaveURL(/\/evals\/runs\/run_/);
  // the page follows the work by itself
  await expect(page.getByText('75%').first()).toBeVisible({ timeout: 40_000 });
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.getByText('3 of 4 answers passed')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Failed (1)' })).toHaveAttribute('aria-current');
  await expect(page.getByText('Missing from the answer: “something else”')).toBeVisible();
  await good();
  await page.getByRole('link', { name: 'order 7' }).click();
  await expect(page.getByText('You asked: order 7')).toBeVisible();
  await page.getByText('Steps the system took').click();
  await expect(page.getByText('Refunds take 5 days.')).toBeVisible();
  await good();
  await page.goBack();
  await page.getByRole('link', { name: 'Passed (3)' }).click();
  await page.getByRole('link', { name: 'say html' }).click();
  await expect(page.getByText('<b>bold</b>')).toBeVisible(); // as text
  expect(await page.locator('.said img, .said b').count()).toBe(0);
});

test('two runs are compared, and a report is made', async () => {
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Refund questions' }).click();
  await page.getByRole('link', { name: 'Edit c1' }).click();
  await page.getByRole('link', { name: 'Refund questions' }).click();
  await page.getByRole('link', { name: 'New run' }).click();
  await expect(page.getByLabel('Your dataset')).not.toHaveValue('');
  await page.getByLabel('Support bot').check();
  await run('1.1');
  await button('Start the run').click();
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 40_000,
  });
  await button('Compare').click();
  await expect(page.getByText('No case changed')).toBeVisible();
  await expect(page.getByText('4 cases compared')).toBeVisible();
  await good();
  await page.goBack();
  await button('HTML report').click();
  await expect(page).toHaveURL('/evals/reports', { timeout: 15_000 });
  await good();
  const [file] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('link', { name: 'Download' }).click(),
  ]);
  expect(file.suggestedFilename()).toMatch(/^report-run_.*\.html$/);
});

test('the public sample runs on a system, five cases at a time', async () => {
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Use in a run' }).click();
  await expect(page.getByLabel('Retail banking (12)')).toBeChecked();
  await page.getByLabel('Support bot').check();
  await page.getByLabel('Use at most').fill('5');
  await run('sample');
  await expect(page.getByText('5 cases, 5 answers.')).toBeVisible();
  await button('Start the run').click();
  await expect(page.getByText('So few cases can only give a rough idea.')).toBeVisible({
    timeout: 40_000,
  });
  await expect(page.getByText('BFSI India sample v0, 5 cases')).toBeVisible();
  await expect(page.getByText('isn’t there in any wording we accept').first()).toBeVisible();
  expect(await main().innerText()).not.toMatch(/\\[bsd]|\(\?/); // no patterns
});

test('models can be planned, never with their key in sight', async () => {
  await good('/evals/models');
  await expect(page.getByRole('heading', { name: 'AI grader' })).toBeVisible();
  expect(await page.content()).not.toMatch(/not-a-real-key|_API_KEY/);
  await page.goto('/evals/runs/new?compare=models&dataset=sample');
  await expect(page.getByLabel('Compare models')).toBeChecked();
  await page.locator('input[name=model]').first().check();
  await button('Show the estimate').click();
  await expect(page.getByText('30 cases, 30 answers.')).toBeVisible();
  await good();
  // your own cases don't go to a provider you haven't allowed
  await page.getByLabel('Your dataset').selectOption({ index: 1 });
  await button('Show the estimate').click();
  await expect(page.getByText(/This run can't start: your data may not be sent/)).toBeVisible();
  await button('Start the run').click();
  await expect(main().getByRole('alert')).toContainText('your data may not be sent', {
    ignoreCase: true,
  });
});

test('a run can be cancelled and resumed', async () => {
  await connect('Slow bot', '/slow');
  await save();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await page.goto('/evals/runs/new?dataset=sample');
  await page.getByLabel('Slow bot').check();
  await button('Show the estimate').click();
  await button('Start the run').click();
  await expect(page.getByRole('progressbar')).toBeVisible();
  await expect(page.getByText(/^[1-9]\d* of 30 answers done/)).toBeVisible({ timeout: 30_000 });
  await good();
  await button('Cancel the run').click();
  await expect(page.getByText('Cancelled').first()).toBeVisible();
  await good();
  await button('Resume now').click();
  await expect(button('Cancel the run')).toBeVisible();
  await button('Cancel the run').click();
  await expect(button('Resume now')).toBeVisible();
});

test('scores show up on Home and on the system', async () => {
  await good('/evals');
  const bot = await page
    .getByRole('link', { name: 'Support bot', exact: true })
    .getAttribute('href');
  for (const tab of ['', '/connection', '/evals', '/activity']) await good(bot + tab);
  await page.goto(`${bot}/evals`);
  await expect(page.getByRole('link', { name: '1.1' })).toBeVisible();
  await page.goto(bot!);
  await page.getByRole('link', { name: 'Open datasets' }).click();
  await expect(page.getByRole('heading', { name: 'Used to test Support bot' })).toBeVisible();
  await good();
  await page.goto(`${bot}/activity`);
  await expect(page.getByText('Asked a question in the playground').first()).toBeVisible();
  await good('/evals/runs');
  await good('/evals/playground');
  await page.getByRole('link', { name: 'Locked bot' }).click();
  await expect(page.getByRole('link', { name: 'Locked bot' })).toHaveAttribute('aria-current');
});

test('a system that is down pauses the run and is not a failure', async () => {
  await connect('Down bot', '/down');
  await page.getByText('Advanced').click();
  await page.getByLabel('Answer location').fill('$.reply');
  await save();
  await expect(page.getByText('error of its own').or(page.getByText('unavailable'))).toBeVisible();
  await good();
  await page.goto('/evals/runs/new?dataset=sample');
  await page.getByLabel('Down bot').check();
  await button('Show the estimate').click();
  await button('Start the run').click();
  await expect(page.getByText('Paused: too many failures in a row')).toBeVisible({
    timeout: 40_000,
  });
  await expect(page.getByText(/failed 5 times in a row: the system was unavailable/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Test the connection' })).toBeVisible();
  await expect(button('Resume now')).toBeVisible();
  await expect(page.getByText('No result yet').first()).toBeVisible();
  await good();
});

test('settings: a token is shown once, and the data rules are saved', async () => {
  await page.goto('/evals/settings');
  await page.getByLabel('Keep answers for').fill('14');
  await button('Save').click();
  await expect(page.getByText('Saved.')).toBeVisible();
  await page.getByLabel('New token').fill('CI');
  await button('Create token').click();
  const secret = await page.locator('.secret').innerText();
  await page.reload();
  await expect(page.getByLabel('Keep answers for')).toHaveValue('14');
  expect(await page.content()).not.toContain(secret);
  const me = () => page.request.get(`${V1}/me`, { headers: { authorization: `Bearer ${secret}` } });
  expect((await (await me()).json()).name).toBe('API token CI');
  await good();
  await button('Revoke').click();
  await expect(page.getByText('CI', { exact: true })).toHaveCount(0);
  expect((await me()).status()).toBe(401);
});

test('seven categories show what kind of check failed', async () => {
  await page.goto('/evals/datasets');
  await page.getByLabel('New dataset').fill('Seven checks');
  await button('Create dataset').click();
  const checks = {
    must_include: ['5 days'],
    must_not_include: ['guaranteed'],
    expected_answer: '5 days',
    reference: 'Refunds take 5 days.',
    rubric: ['Says to wait'],
    no_personal_data: true,
  };
  const good1 = { expected_sources: ['refunds#2'], answer_language: 'en' };
  const bad1 = { expected_sources: ['fees#9'], answer_language: 'hi' };
  await page.getByLabel('CSV or JSONL file').setInputFiles({
    name: 'cases.jsonl',
    mimeType: 'application/json',
    buffer: Buffer.from(
      [
        { id: 'right', question: 'Do refunds take 5 days?', ...checks, ...good1 },
        { id: 'wrong', question: 'Is it guaranteed? Call 98765 43210', ...checks, ...bad1 },
      ]
        .map((c) => JSON.stringify(c))
        .join('\n'),
    ),
  });
  await button('Upload').click();
  await expect(
    page
      .getByText(
        'Counts for accuracy, grounding, completeness, retrieval, policy, safety, language',
      )
      .first(),
  ).toBeVisible();
  await good();
  await page.goto('/evals/review');
  await button('Accept all 2').click();
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Seven checks' }).click();

  // the new checks are kept when a case is edited, and one is moved
  await page.getByRole('link', { name: 'Edit wrong' }).click();
  await expect(page.getByLabel('Expected sources')).toHaveValue('fees#9');
  await expect(page.getByLabel('The answer’s language')).toHaveValue('hi');
  await expect(page.getByLabel('no personal data')).toBeChecked();
  await good();
  await page.getByText('Which category each check counts for').click();
  await page.locator('#category_must_include').selectOption('Completeness');
  await button('Save and accept').click();
  await page.getByRole('link', { name: 'Edit wrong' }).click();
  await expect(page.locator('#category_must_include')).toHaveValue('completeness');
  await page.locator('#category_must_include').selectOption('Accuracy (usual)');
  await button('Save and accept').click();

  await page.getByRole('link', { name: 'New run' }).click();
  await page.getByLabel('Support bot').check();
  await run('seven');
  await button('Start the run').click();
  await expect(page.getByRole('heading', { name: 'What was checked' })).toBeVisible({
    timeout: 40_000,
  });
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  const card = (name: string) => page.locator('.category', { hasText: name });
  await expect(page.locator('.category')).toHaveCount(7);
  for (const name of ['Accuracy', 'Retrieval', 'Policy', 'Safety', 'Language'])
    await expect(card(name)).toContainText('1 of 2 passed, 1 failed');
  for (const name of ['Grounding', 'Completeness']) {
    await expect(card(name)).toContainText('Not checked');
    await expect(card(name)).toContainText('needs the AI grader');
    await expect(card(name)).not.toContainText('0%');
  }
  await good();

  await card('Retrieval').click();
  await expect(page.getByRole('heading', { name: 'Answers: retrieval' })).toBeVisible();
  await expect(card('Retrieval')).toHaveAttribute('aria-current', 'true');
  await expect(page.getByText('The system did not find: “fees#9”')).toBeVisible();
  await expect(page.getByText('Must not be in the answer')).toHaveCount(0); // that is policy
  await good();
  await page.getByRole('link', { name: 'Passed (1)' }).click();
  await expect(page.getByRole('link', { name: 'Do refunds take 5 days?' })).toBeVisible();
  await page.getByRole('link', { name: 'Show all answers' }).click();
  await page.getByRole('link', { name: 'Is it guaranteed?' }).click();
  await expect(page.getByRole('row', { name: /Must not include.*Policy/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /Says to wait.*Completeness/ })).toBeVisible();
  await good();
  // a run without some checks says how to add them
  await page.goto('/evals/runs');
  await page
    .getByRole('link', { name: /Support bot/ })
    .last()
    .click();
  await expect(card('Language')).toContainText('No checks yet');
});

test('an agent is reset before a run, and its tools are explained', async () => {
  await connect('Booking agent', '/agent');
  await expect(page.getByLabel('Reset address')).toBeHidden(); // under Advanced for a chatbot
  await page.getByLabel('What it is').selectOption('MCP agent');
  await expect(page.getByText('Reset before each run (recommended)')).toBeVisible();
  await page.getByLabel('Reset address').fill('/broken-reset');
  await page.getByLabel('Reset method').selectOption('PUT');
  await page.getByText('Advanced').click();
  await page.getByLabel('Steps location').fill('$.steps');
  await save();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Reset address')).toHaveValue('/broken-reset');
  await expect(page.getByLabel('Reset method')).toHaveValue('PUT');
  await expect(page.getByLabel('What it is')).toHaveValue('mcp');
  await good();

  await page.goto('/evals/datasets');
  await page.getByLabel('New dataset').fill('Bookings');
  await button('Create dataset').click();
  const args = { pnr: 'VL8J2X', flight: 'SKL104' };
  await page.getByLabel('CSV or JSONL file').setInputFiles({
    name: 'cases.jsonl',
    mimeType: 'application/json',
    buffer: Buffer.from(
      JSON.stringify({
        id: 'move',
        question: 'Move me to SKL104',
        must_include: ['Resets: 1'],
        expected_tools: [
          { tool: 'quote_change', arguments: { flight: 'SKL104' } },
          { tool: 'change_flight', arguments: args },
        ],
      }),
    ),
  });
  await button('Upload').click();
  await expect(page.getByText('Counts for accuracy').first()).toBeVisible();
  await page.goto('/evals/review');
  await button('Accept all 1').click();
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Bookings' }).click();
  await page.getByRole('link', { name: 'New run' }).click();
  await page.getByLabel('Booking agent').check();
  await run('agent');
  await expect(page.getByText(/is reset before the first question/)).toBeVisible();
  await good();
  await button('Start the run').click();
  await expect(page.getByText(/could not be reset, so no question was asked/)).toBeVisible({
    timeout: 40_000,
  });
  await good();
  const address = page.url();

  await page.goto('/evals/systems');
  await page.getByRole('link', { name: 'Booking agent' }).click();
  await expect(page.getByText('PUT /broken-reset')).toBeVisible();
  await page.getByRole('link', { name: 'Change' }).click();
  await page.getByLabel('Reset address').fill('/reset');
  await page.getByLabel('Reset method').selectOption('POST');
  await save();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await page.goto(address);
  await page.getByRole('button', { name: /Resume/ }).click();
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 40_000,
  });
  await page.getByRole('link', { name: 'Move me to SKL104' }).click();
  await expect(
    page.getByText('quote_change was called once, failed with: Already on that flight.'),
  ).toBeVisible();
  await expect(
    page.getByText('change_flight never ran, so its 2 argument checks were skipped'),
  ).toBeVisible();
  await expect(page.getByText('change_flight never ran')).toHaveCount(1);
  await expect(page.getByText('Resets: 1').first()).toBeVisible();
  await page.getByText('Steps the system took').click();
  await expect(page.getByText('Asked the model', { exact: true })).toBeVisible();
  await good();
});

test('ready-made checks are switched on, set, and shown beside the score', async () => {
  test.setTimeout(150_000); // three pages to fill in, and two runs
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Bookings' }).click();
  const figures = page.getByRole('checkbox', { name: /^Figures come from a source/ });
  await expect(figures).not.toBeChecked();
  await expect(page.getByText('numeric faithfulness')).toBeVisible();
  await button('RAG app').click();
  await expect(figures).toBeChecked();
  await button('Agent').click();
  await expect(page.getByText('Tool rules need at least one rule from you.')).toBeVisible();
  await button('Save the checks').click();
  await expect(page.getByText('Tool rules: add at least one rule')).toBeVisible();

  await page.getByLabel('These tools must never run').fill('delete_booking, quote_change');
  await button('Add a limit').click();
  const limit = page.getByRole('group', { name: 'Limits on a value, rule 1' });
  await limit.getByLabel('Tool').fill('issue_refund');
  await limit.getByLabel('Value').fill('amount');
  await limit.getByLabel('At most', { exact: true }).fill('5000');
  await limit.getByLabel('At most in total').fill('5000');
  await button('Add an order').click();
  const order = page.getByRole('group', { name: 'What has to happen first, rule 1' });
  await order.getByLabel('First').fill('verify_identity');
  await order.getByLabel('Then').fill('issue_refund');
  await order.getByLabel('With the same').fill('customer_id');
  await page.getByLabel('Tools to leave out').fill('get_status');
  await good();
  await button('Save the checks').click();
  await expect(page.getByText('Saved: 6 checks on.')).toBeVisible();
  await page.reload();
  await expect(figures).toBeChecked();
  await expect(page.getByLabel('These tools must never run')).toHaveValue(
    'delete_booking, quote_change',
  );
  await expect(limit.getByLabel('At most in total')).toHaveValue('5000');
  await expect(order.getByLabel('With the same')).toHaveValue('customer_id');

  await page.getByRole('link', { name: 'New run' }).click();
  await page.getByLabel('Booking agent').check();
  await expect(page.getByText(/Figures come from a source, No personal data, Tool/)).toBeVisible();
  await run('beside');
  await button('Start the run').click();
  await expect(page.getByRole('heading', { name: 'Also checked' })).toBeVisible({
    timeout: 40_000,
  });
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  const row = (name: RegExp) => page.getByRole('row', { name });
  await expect(row(/^Tool rules/)).toContainText('0 passed, 1 failed');
  await expect(row(/^No personal data/)).toContainText('1 passed, 0 failed');
  await good();
  await page.getByRole('link', { name: 'Tool rules' }).click();
  await expect(page.getByRole('heading', { name: 'Answers: Tool rules' })).toBeVisible();
  await expect(page.getByText('quote_change must never run')).toBeVisible();
  await good();
  await page.getByRole('link', { name: 'Move me to SKL104' }).click();
  await expect(page.getByRole('heading', { name: 'Also checked' })).toBeVisible();
  await expect(row(/^Figures come/)).toContainText('Not found in the passages');
  await expect(row(/^Tools in the right order/)).toContainText('quote_change did not complete');
  await good();

  // for one run, another choice; the dataset keeps its own
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Bookings' }).click();
  await page.getByRole('link', { name: 'New run' }).click();
  await page.getByLabel('Booking agent').check();
  await button('Change for this run').click();
  await page.getByRole('checkbox', { name: /^Counts in the score\s?: Tool rules/ }).check();
  await page.getByRole('checkbox', { name: /^No repeated calls/ }).uncheck();
  await good();
  await run('counting');
  await button('Start the run').click();
  await expect(row(/^Tool rules/)).toContainText('Counts', { timeout: 40_000 });
  await expect(row(/^No repeated calls/)).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  await page.getByLabel('Earlier run').selectOption({ index: 0 });
  await button('Compare').click();
  await expect(page.getByText('Different ready-made checks count in these two runs')).toBeVisible();
  await good();
});

test('AI checks say what they need, and show every claim with its quote', async () => {
  test.setTimeout(150_000);
  await page.goto('/evals/datasets');
  await page.getByRole('link', { name: 'Bookings' }).click();
  await button('Chatbot').click();
  await expect(page.getByText('Stays in its role needs a description.')).toBeVisible();
  await page.getByLabel('The role').fill('A polite helper of an airline');
  await expect(page.getByText(/^faithfulness · AI grader$/)).toBeVisible();
  await expect(page.getByText(/How often it is right has not been measured/)).toBeVisible();
  await good();
  await button('Save the checks').click();
  await expect(page.getByText('Saved: 6 checks on.')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('The role')).toHaveValue('A polite helper of an airline');

  await page.getByRole('link', { name: 'New run' }).click();
  await page.getByLabel('Support bot').check();
  await expect(page.getByText('5 of them need the AI grader')).toBeVisible();
  await button('Change for this run').click();
  await page.getByRole('checkbox', { name: /^Backed by passages/ }).check();
  await page.getByRole('checkbox', { name: /^Right source near the top/ }).check();
  await expect(page.getByLabel('Look at the first passages, how many')).toHaveValue('3');
  await run('claims');
  await expect(page.getByText(/these checks need the AI grader, which is off/i)).toBeVisible();
  await good();
  await button('Start the run').click();
  await expect(page.getByRole('heading', { name: 'Score', exact: true })).toBeVisible({
    timeout: 40_000,
  });
  const row = (name: RegExp) => page.getByRole('row', { name });
  await expect(row(/^Respectful/)).toContainText('1 not checked: This run had no AI grader');
  await expect(row(/^Right source/)).toContainText('No case for it');

  execFileSync('uv', ['run', 'python', 'frontend/tests/claims.py'], {
    cwd: '..',
    env: { ...process.env, TRELLIS_HOME: HOME },
  });
  await page.reload();
  await expect(row(/^Backed by passages/)).toContainText('0 passed, 1 failed');
  await good();
  await page.getByRole('link', { name: 'Backed by passages' }).click();
  await page.getByRole('link', { name: 'Move me to SKL104' }).click();
  const backed = row(/^Backed by passages/);
  await expect(backed.getByText('“Refunds take 5 days” (Passage 1)')).toBeVisible();
  await expect(backed.getByText('its quote is not in the texts')).toBeVisible();
  // a check that passed is folded
  await expect(page.getByText('The reply is polite.')).toBeHidden();
  await row(/^Respectful/)
    .getByText('1 claim, with its quote')
    .click();
  await expect(page.getByText('The reply is polite.')).toBeVisible();
  await good();
});

test('no page of Evals mentions or links to Security', async () => {
  test.setTimeout(120_000);
  const seen = new Set<string>();
  const todo = ['/evals', '/evals/setup', '/evals/nothing-here'];
  for (let path = todo.pop(); path; path = todo.pop()) {
    if (seen.has(path)) continue;
    seen.add(path);
    const reply = await page.goto(path);
    expect(reply?.status(), path).toBe(path.endsWith('nothing-here') ? 404 : 200);
    await noSecurity(page);
    if (!path.endsWith('nothing-here')) await plainWords(page);
    const links = await page
      .locator('a[href^="/evals"]:not([download])')
      .evaluateAll((all) => all.map((a) => a.getAttribute('href') ?? ''));
    // one page of each kind is enough: answers differ only in the user's own words
    const kind = (p: string) =>
      p.replace(/(tgt|run|pack|pck)_[0-9a-f]+/g, 'ID').replace(/cases\/.*/, 'cases');
    const kinds = new Set([...seen, ...todo].map(kind));
    for (const link of links)
      if (!kinds.has(kind(link))) {
        kinds.add(kind(link));
        todo.push(link);
      }
  }
  expect(seen.size).toBeGreaterThan(20);
});

test('Security is an app of its own, and says coming soon', async () => {
  await good('/security');
  await expect(page.getByText('Coming soon').first()).toBeVisible();
  await expect(page.locator('a[href^="/evals"]')).toHaveCount(0);
  await page.goto('/evals/systems/tgt_nothing');
  await expect(page.getByRole('heading', { name: 'There is nothing here' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
});

test('everything can be deleted', async () => {
  await page.goto('/evals/settings');
  await page.locator('summary').getByText('Delete all data').click();
  await page.getByLabel('To confirm').fill('yes');
  await button('Delete all data').click();
  await expect(main().getByRole('alert')).toBeVisible();
  await page.getByLabel('To confirm').fill('delete all data');
  await button('Delete all data').click();
  await expect(page.getByText('All your data was deleted.')).toBeVisible();
  await page.goto('/evals');
  await expect(page.getByRole('heading', { name: 'Connect your first system' })).toBeVisible();
});
