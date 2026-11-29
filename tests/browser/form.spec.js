import { test, expect } from '@playwright/test';

test('form loads on this device', async ({ page }) => {
  await page.goto('/docs/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#assistant')).toBeVisible();
  await expect(page.locator('#progress')).toContainText('Machine and size');
});

test('chat helper explains a concept', async ({ page }) => {
  await page.goto('/docs/index.html');
  await page.locator('#chat-input').fill('What does sensorless homing do?');
  await page.locator('#chat-send').click();
  await expect(page.locator('#chat-log')).toContainText('StallGuard');
});

test('help link opens a new tab and keeps progress', async ({ page, context }) => {
  await page.goto('/docs/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  const before = await page.locator('#progress').textContent();
  const popupPromise = context.waitForEvent('page');
  await page.locator('.help').first().click();
  const popup = await popupPromise;
  await expect(popup).toHaveURL(/github\.com/);
  expect(await page.locator('#progress').textContent()).toBe(before);
  await popup.close();
});

test('advanced mode reveals extra options', async ({ page }) => {
  await page.goto('/docs/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#custom_bed')).toHaveCount(0);
  await page.locator('#advanced-mode').check();
  await expect(page.locator('#custom_bed')).toBeVisible();
});

test('all steps can be navigated', async ({ page }) => {
  await page.goto('/docs/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  while (await page.locator('#next').isVisible()) {
    await page.locator('#next').click();
  }
  await expect(page.locator('#generate')).toBeVisible();
  await expect(page.locator('#progress')).toContainText('Review and download');
});

test('generation produces four downloads', async ({ page }) => {
  test.skip(test.info().project.name !== 'desktop-chromium', 'generation checked on desktop only');
  test.setTimeout(180000);
  await page.goto('/docs/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  while (await page.locator('#next').isVisible()) await page.locator('#next').click();
  await page.locator('#generate').click();
  await page.waitForTimeout(10000);
  if (await page.locator('#error').isVisible()) {
    console.log('FORM ERROR:', await page.locator('#error').textContent());
  }
  await expect(page.locator('#downloads a')).toHaveCount(4, { timeout: 120000 });
  await expect(page.locator('#result')).toBeVisible();
});
