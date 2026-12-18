/* Offline shell for the guided form.
 *
 * The generator itself runs in Pyodide, which is fetched from a versioned CDN
 * URL. The first online visit caches the page, the catalogs and the Python
 * sources; Pyodide and its assets are cached as they are fetched. After that the
 * form opens without a network. Same-origin files are network-first so editing
 * the form still updates, with the cache as the offline fallback; CDN URLs are
 * cache-first because the pinned version never changes.
 */

const CACHE = 'corexy-form-v8';

const SHELL = [
  './index.html',
  './styles.css',
  './app.js',
  './chat-knowledge.json',
  './data/printers.json',
  './data/motion_motors.json',
  './data/boards.json',
  './data/toolheads.json',
  './data/can_adapters.json',
  './data/toolhead_designs.json',
  './data/toolhead_components.json',
  './data/probes.json',
  './data/mains.json',
  './data/thermistors.json',
  './data/machines.json',
  './generate.py',
  './corexycfg/__init__.py',
  './corexycfg/flags.py',
  './corexycfg/model.py',
  './corexycfg/geometry.py',
  './corexycfg/render.py',
  './corexycfg/validate.py',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  const sameOrigin = url.origin === self.location.origin;
  const pyodideAsset = url.hostname === 'cdn.jsdelivr.net';
  if (!sameOrigin && !pyodideAsset) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(request);
    if (!sameOrigin && cached) return cached;
    try {
      const response = await fetch(request);
      if (response.ok) cache.put(request, response.clone());
      return response;
    } catch (error) {
      if (cached) return cached;
      if (request.mode === 'navigate') {
        const fallback = await cache.match('./index.html');
        if (fallback) return fallback;
      }
      throw error;
    }
  })());
});
