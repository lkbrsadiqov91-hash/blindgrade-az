/**
 * Service Worker for BlindGrade AZ PWA
 * Network-first strategy for instant updates
 */
const CACHE_NAME = 'blindgrade-az-v2';
const ASSETS_TO_CACHE = [
  '/',
  '/manifest.json',
  '/static/styles.css',
  '/static/app.js',
  '/static/karabakh_uni_logo.svg',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(ASSETS_TO_CACHE).catch(() => {});
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            return caches.delete(key);
          }
        })
      );
    })
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  event.respondWith(
    fetch(event.request)
      .then((networkResponse) => {
        if (event.request.method === 'GET' && networkResponse && networkResponse.status === 200) {
          const responseToCache = networkResponse.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(event.request, responseToCache);
          });
        }
        return networkResponse;
      })
      .catch(async () => {
        const cached = await caches.match(event.request);
        if (cached) {
          return cached;
        }
        if (event.request.url.includes('/api/')) {
          return new Response(JSON.stringify({ error: 'Oflayn rejim. Zəhmət olmasa internet bağlantınızı yoxlayın.' }), {
            headers: { 'Content-Type': 'application/json' }
          });
        }
        return new Response('Oflayn rejim', { status: 503, statusText: 'Offline' });
      })
  );
});