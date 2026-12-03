import { test as base, expect } from '@playwright/test';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

// The form loads Pyodide from jsDelivr. Cache every response under that prefix
// on disk so repeat runs skip the ~20 MB download and a slow CDN does not fail
// a run that already has the files.
const PYODIDE_CDN = 'https://cdn.jsdelivr.net/pyodide/';
const CACHE_DIR = path.resolve('.cache', 'pyodide');
const DROPPED_HEADERS = new Set(['content-encoding', 'content-length', 'transfer-encoding', 'connection']);

function cacheEntry(url) {
  const key = crypto.createHash('sha1').update(url).digest('hex');
  return { body: path.join(CACHE_DIR, `${key}.bin`), meta: path.join(CACHE_DIR, `${key}.json`) };
}

function readCache(url) {
  const { body, meta } = cacheEntry(url);
  if (!fs.existsSync(body) || !fs.existsSync(meta)) return null;
  return { body: fs.readFileSync(body), ...JSON.parse(fs.readFileSync(meta, 'utf8')) };
}

function writeCache(url, status, headers, body) {
  const { body: bodyPath, meta } = cacheEntry(url);
  fs.mkdirSync(CACHE_DIR, { recursive: true });
  const temporary = `${bodyPath}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, body);
  fs.renameSync(temporary, bodyPath);
  fs.writeFileSync(meta, JSON.stringify({ url, status, headers }));
}

export const test = base.extend({
  page: async ({ page }, use) => {
    await page.route(`${PYODIDE_CDN}**`, async (route) => {
      const url = route.request().url();
      const cached = readCache(url);
      if (cached) {
        await route.fulfill({ status: cached.status, headers: cached.headers, body: cached.body });
        return;
      }
      const response = await route.fetch();
      const body = await response.body();
      const headers = Object.fromEntries(
        Object.entries(response.headers())
          .filter(([name]) => !DROPPED_HEADERS.has(name.toLowerCase()))
      );
      writeCache(url, response.status(), headers, body);
      await route.fulfill({ status: response.status(), headers, body });
    });
    await use(page);
  },
});

export { expect };
