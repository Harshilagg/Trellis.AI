import { expect, test } from '@playwright/test';
import { spawn, type ChildProcess } from 'node:child_process';
import { API } from '../playwright.config';
import { movedTo } from '../lib/moved';

const PORT = 3101;
const PASSWORD = 'open sesame 42';
const LOCKED = `http://127.0.0.1:${PORT}`;

/** Next.js started by hand, without `trellis app start` and its own check. */
function next(host: string[], password: string) {
  const program: ChildProcess = spawn(
    process.execPath,
    ['node_modules/next/dist/bin/next', 'start', ...host, '-p', String(PORT)],
    {
      env: {
        PATH: process.env.PATH,
        NODE_ENV: 'production',
        TRELLIS_API_URL: `http://127.0.0.1:${API}`,
        TRELLIS_ACCESS_PASSWORD: password,
      },
    },
  );
  let said = '';
  program.stdout?.on('data', (d) => (said += d));
  program.stderr?.on('data', (d) => (said += d));
  const over = new Promise<number | null>((done) => program.on('exit', done));
  return { program, over, said: () => said };
}

test.describe.configure({ mode: 'serial' });

test('old addresses lead to the new ones', async ({ request }) => {
  for (const [old, now] of [
    ['/app', '/evals'],
    ['/app/', '/evals'],
    ['/app/systems', '/evals/systems'],
    ['/app/systems/new', '/evals/systems/new'],
    ['/app/systems/tgt_1', '/evals/systems/tgt_1'],
    ['/app/systems/tgt_1/evals', '/evals/systems/tgt_1/evals'],
    ['/app/systems/tgt_1/connection', '/evals/systems/tgt_1/connection'],
    ['/app/systems/tgt_1/activity', '/evals/systems/tgt_1/activity'],
    ['/app/systems/tgt_1/playground', '/evals/systems/tgt_1/playground'],
    ['/app/systems/tgt_1/cases', '/evals/datasets?system=tgt_1'],
    ['/app/systems/tgt_1/security', '/security'],
    ['/app/security', '/security'],
    ['/app/setup', '/evals/setup'],
    ['/app/sign-in', '/evals'],
    ['/app/anything', '/evals'],
  ] as const) {
    // prettier-ignore
    expect(movedTo(old), old).toBe(now);
    const reply = await request.get(old, { maxRedirects: 0 });
    // Next.js first takes the slash off the end
    expect([307, 308], old).toContain(reply.status());
    if (!old.endsWith('/')) expect(reply.headers().location, old).toBe(now);
  }
  expect(movedTo('/apple')).toBeNull();
  for (const path of ['/app/systems', '/app/security', '/app/setup', '/app/sign-in'])
    expect((await request.get(path)).status(), path).toBe(200);
});

test('other names and other websites are refused', async ({ request }) => {
  for (const host of ['evil.example', 'evil.example:3100', '127.0.0.1.evil.example'])
    for (const path of ['/', '/evals', '/app'])
      expect((await request.get(path, { headers: { host } })).status(), host).toBe(421);
  for (const origin of ['https://evil.example', 'http://127.0.0.1:9999', 'null'])
    expect((await request.post('/evals', { headers: { origin } })).status(), origin).toBe(403);
});

test('Next.js itself refuses an address others can reach', async () => {
  for (const [host, password, why] of [
    [['-H', '0.0.0.0'], '', 'TRELLIS_ACCESS_PASSWORD'],
    [['-H', '::'], '', 'TRELLIS_ACCESS_PASSWORD'],
    [['--hostname=0.0.0.0'], '', 'TRELLIS_ACCESS_PASSWORD'],
    [[], '', 'TRELLIS_ACCESS_PASSWORD'], // its own default is every address
    [['-H', '0.0.0.0'], 'short', 'at least 12'],
  ] as const) {
    const server = next([...host], password);
    expect(await server.over, host.join(' ')).toBe(1);
    expect(server.said()).toContain(why);
    if (password) expect(server.said()).not.toContain(password);
  }
});

test('with the password set, every page asks for it', async ({ request, browser }) => {
  const server = next(['-H', '0.0.0.0'], PASSWORD);
  const basic = (p: string) => ({ authorization: `Basic ${btoa(`me:${p}`)}` });
  try {
    await expect
      .poll(
        () =>
          request.get(LOCKED).then(
            (r) => r.status(),
            () => 0,
          ),
        { timeout: 20_000 },
      )
      .toBe(401);
    for (const path of [
      '/',
      '/evals',
      '/evals/settings',
      '/evals/reports/rep_1',
      '/security',
      '/app',
      '/docs',
      '/trust',
      '/sample-report.html',
      '/evals/nothing',
    ])
      // prettier-ignore
      for (const headers of [{}, basic('wrong'), { authorization: 'Bearer trl_x' }]) {
        const reply = await request.get(LOCKED + path, { headers, maxRedirects: 0 });
        expect(reply.status(), path).toBe(401);
        expect(reply.headers()['www-authenticate']).toContain('Basic');
      }
    const evil = { ...basic(PASSWORD), origin: 'https://evil.example' };
    expect((await request.post(`${LOCKED}/evals`, { headers: evil })).status()).toBe(403);
    const inside = await browser.newContext({
      baseURL: LOCKED,
      httpCredentials: { username: 'me', password: PASSWORD },
    });
    const page = await inside.newPage();
    await page.goto('/evals/settings');
    await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();
    await inside.close();
    expect(server.said()).not.toContain(PASSWORD);
    expect(server.said()).not.toContain(btoa(`me:${PASSWORD}`));
  } finally {
    server.program.kill();
    await server.over;
  }
});
