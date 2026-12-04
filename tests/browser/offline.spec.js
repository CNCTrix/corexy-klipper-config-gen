import { test, expect } from './fixtures.js';

test('the form opens and generates offline after one online run', async ({ page, context }, testInfo) => {
  test.skip(
    testInfo.project.name !== 'desktop-chromium',
    'service workers are checked on desktop Chromium only'
  );
  test.setTimeout(120_000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));

  // The first load installs and activates the worker, but does not control the
  // page yet; one reload hands the navigation to it. Generating once online also
  // fetches the Pyodide runtime, which the worker caches as it goes.
  await page.reload();
  await expect(page.locator('#wizard')).toBeVisible();
  expect(await page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);

  async function generate() {
    for (;;) {
      if (await page.locator('#generate').isVisible()) break;
      await page.locator('#next').click();
    }
    await page.locator('#generate').click();
    await expect(page.locator('#downloads a')).toHaveCount(6, { timeout: 90_000 });
  }

  await generate();

  await context.setOffline(true);
  await page.reload();
  await expect(page.locator('#wizard')).toBeVisible({ timeout: 20_000 });
  await generate();
  await context.setOffline(false);
});
