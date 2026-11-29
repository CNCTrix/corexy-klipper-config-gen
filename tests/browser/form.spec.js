import { test, expect } from '@playwright/test';

test('form loads on this device', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#progress')).toContainText('Machine and size');
});

test('question mark shows an explanation on the same page', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('.help').first().click();
  await expect(page.locator('.help-box').first()).toBeVisible();
  await expect(page.locator('.help-box').first()).toContainText('gantry');
});

test('help stays on the form and links to the field guide', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  const before = await page.locator('#progress').textContent();
  await page.locator('.help').first().click();
  await expect(page.locator('.help-box').first()).toBeVisible();
  await expect(page.locator('.help-box a').first()).toHaveAttribute('href', /FIELD_GUIDE\.md/);
  expect(await page.locator('#progress').textContent()).toBe(before);
});

test('advanced mode reveals extra options', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await expect(page.locator('#build_x')).toHaveCount(0);
  await page.locator('#advanced-mode').check();
  await expect(page.locator('#build_x')).toBeVisible();
});

test('all steps can be navigated', async ({ page }) => {
  await page.goto('/index.html');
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
  await page.goto('/index.html');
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
