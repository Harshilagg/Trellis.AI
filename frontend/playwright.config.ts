import { defineConfig, devices } from '@playwright/test';

const PORT = 4310;

export default defineConfig({
  testDir: './tests',
  timeout: 120_000,
  fullyParallel: true,
  workers: 4,
  reporter: [['list']],
  use: { baseURL: `http://127.0.0.1:${PORT}`, ...devices['Desktop Chrome'], deviceScaleFactor: 1 },
  webServer: {
    command: `node scripts/serve.mjs out`,
    url: `http://127.0.0.1:${PORT}/`,
    reuseExistingServer: true,
    env: { PORT: String(PORT) },
  },
  projects: [
    {
      name: 'visual',
      testDir: './tests/visual',
      use: { contextOptions: { reducedMotion: 'reduce' } },
    },
    /* Motion on: the three WebGL canvases need a GPU, so use installed Chrome. Playwright's
       headless shell renders WebGL in software at a few frames a second. */
    {
      name: 'behaviour',
      testDir: './tests/behaviour',
      use: { channel: 'chrome', contextOptions: { reducedMotion: 'no-preference' } },
    },
    { name: 'a11y', testDir: './tests/a11y', use: { channel: 'chrome' } },
  ],
});
