/** Lighthouse accessibility score must be at least 95, on desktop and mobile. */
import { chromium, expect, test } from '@playwright/test';
import lighthouse from 'lighthouse';

for (const formFactor of ['desktop', 'mobile'] as const) {
  test(`lighthouse accessibility ≥ 95 (${formFactor})`, async ({ baseURL }) => {
    const PORT = formFactor === 'desktop' ? 9333 : 9334;
    const browser = await chromium.launch({
      channel: 'chrome',
      args: [`--remote-debugging-port=${PORT}`],
    });
    try {
      const result = await lighthouse(
        `${baseURL}/`,
        { port: PORT, output: 'json', logLevel: 'error', onlyCategories: ['accessibility'] },
        {
          extends: 'lighthouse:default',
          settings:
            formFactor === 'desktop'
              ? {
                  formFactor,
                  screenEmulation: {
                    mobile: false,
                    width: 1440,
                    height: 900,
                    deviceScaleFactor: 1,
                    disabled: false,
                  },
                }
              : { formFactor },
        },
      );
      const cat = result!.lhr.categories.accessibility!;
      const failing = Object.values(result!.lhr.audits)
        .filter((a) => a.score !== null && a.score < 1 && a.scoreDisplayMode === 'binary')
        .map((a) => a.id);
      expect(
        Math.round((cat.score ?? 0) * 100),
        `failing audits: ${failing.join(', ')}`,
      ).toBeGreaterThanOrEqual(95);
    } finally {
      await browser.close();
    }
  });
}
