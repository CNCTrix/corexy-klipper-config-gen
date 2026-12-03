import { test, expect } from '@playwright/test';

async function downloadText(page, name) {
  const link = page.locator(`#downloads a[download="${name}"]`);
  const href = await link.getAttribute('href');
  return page.evaluate(async (url) => (await fetch(url)).text(), href);
}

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

test('moving bed offers its own revisions', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#printer', 'moving_bed');
  await expect(page.locator('#revision option')).toHaveCount(3);
  await expect(page.locator('#revision')).toHaveValue('original');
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

test('moving bed generation uses the chosen revision', async ({ page }) => {
  test.skip(test.info().project.name !== 'desktop-chromium', 'generation checked on desktop only');
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#printer', 'moving_bed');
  await page.selectOption('#revision', 'r2');
  while (await page.locator('#next').isVisible()) await page.locator('#next').click();
  await expect(page.locator('#step')).toContainText('Revision: r2');
  await page.locator('#generate').click();
  await expect(page.locator('#downloads a')).toHaveCount(4, { timeout: 120000 });
  await expect(page.locator('#result')).toBeVisible();

  const manifest = JSON.parse(await downloadText(page, 'manifest.json'));
  expect(manifest.selection.printer).toBe('moving_bed');
  expect(manifest.selection.revision).toBe('r2');

  const printerCfg = await downloadText(page, 'printer.cfg');
  expect(printerCfg).toContain('# Machine: moving-bed CoreXY R2 300mm');
  expect(printerCfg).not.toContain('moving-bed CoreXY Original');
  expect(printerCfg).not.toContain('moving-bed CoreXY R1 ');
});

test('invalid input shows a readable error', async ({ page }) => {
  test.skip(test.info().project.name !== 'desktop-chromium', 'generation checked on desktop only');
  test.setTimeout(180000);
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.selectOption('#bed', 'custom');
  await page.fill('#custom_bed_size', '-5');
  await page.locator('#custom_bed_size').blur();
  while (await page.locator('#next').isVisible()) await page.locator('#next').click();
  await page.locator('#generate').click();
  await expect(page.locator('#error')).toBeVisible({ timeout: 120000 });
  await expect(page.locator('#error')).toContainText('bed size must be greater than zero');
  await expect(page.locator('#error')).not.toContainText('[object Object]');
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
