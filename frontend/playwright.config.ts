import { defineConfig, devices } from '@playwright/test';
import { tmpdir } from 'node:os';
import path from 'node:path';

export const WEB = 3100;
export const API = 8700;
export const BOTS = 8701;
/** Where the browser tests keep their data. */
export const HOME = path.join(tmpdir(), 'trellis-browser-tests');

/** Starts all of Trellis with a store of its own, and some systems to test. Never the user's data. */
export default defineConfig({
  testDir: './tests',
  timeout: 45_000,
  workers: 2,
  reporter: [['list']],
  use: {
    baseURL: `http://127.0.0.1:${WEB}`,
    ...devices['Desktop Chrome'],
    channel: 'chrome',
    // or a check may see a colour halfway through a fade
    contextOptions: { reducedMotion: 'reduce' },
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: `python3 tests/bots.py ${BOTS}`,
      url: `http://127.0.0.1:${BOTS}/`,
    },
    {
      command: `sh -c 'rm -rf "$TRELLIS_HOME" && exec uv run trellis app start --port ${WEB} --api-port ${API}'`,
      cwd: '..',
      url: `http://127.0.0.1:${WEB}/`,
      timeout: 180_000,
      gracefulShutdown: { signal: 'SIGTERM', timeout: 12_000 },
      env: {
        TRELLIS_HOME: HOME,
        TRELLIS_SECRET_KEY: 'only-for-browser-tests-0123456789abcdef',
        TRELLIS_ACCESS_PASSWORD: '',
        // makes models appear as set up. No test starts a run with one, so nothing is ever sent.
        GROQ_API_KEY: 'not-a-real-key-for-browser-tests',
        GROQ_API_KEY_2: '',
        GEMINI_API_KEY: '',
        OPENROUTER_API_KEY: '',
      },
    },
  ],
});
