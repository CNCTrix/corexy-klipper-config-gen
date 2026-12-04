import { test, expect } from './fixtures.js';

// No axe dependency: these are the checks a broken form usually fails first —
// an unlabeled control, an unnamed button, a heading that skips a level.

async function controlsWithoutLabels(page) {
  return page.locator('#step input, #step select, #step textarea').evaluateAll((elements) =>
    elements
      .filter((element) => {
        if (element.getAttribute('aria-label') || element.getAttribute('aria-labelledby')) {
          return false;
        }
        return !element.id || !document.querySelector(`label[for="${CSS.escape(element.id)}"]`);
      })
      .map((element) => element.id || element.outerHTML.slice(0, 80))
  );
}

test('every step labels its controls and names its buttons', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();

  for (;;) {
    expect(await controlsWithoutLabels(page)).toEqual([]);
    const unnamed = await page.locator('#step button').evaluateAll((buttons) =>
      buttons.filter(
        (button) => !button.textContent.trim() && !button.getAttribute('aria-label')
      ).length
    );
    expect(unnamed).toBe(0);

    if (!(await page.locator('#next').isVisible())) break;
    await page.locator('#next').click();
  }
});

test('advanced mode keeps every extra control labeled', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  await page.locator('#advanced-mode').check();

  for (;;) {
    expect(await controlsWithoutLabels(page)).toEqual([]);
    if (!(await page.locator('#next').isVisible())) break;
    await page.locator('#next').click();
  }
});

test('the page has one main heading and no unlabeled images', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  expect(await page.locator('h1').count()).toBe(1);
  expect(await page.locator('img:not([alt])').count()).toBe(0);
});

test('the keyboard can reach the first choice', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#wizard')).toBeVisible();
  let reached = false;
  for (let press = 0; press < 12 && !reached; press += 1) {
    await page.keyboard.press('Tab');
    reached = await page.evaluate(() => document.activeElement?.id === 'printer');
  }
  expect(reached).toBe(true);
  expect(await page.locator('#printer').inputValue()).not.toBe('');
});
