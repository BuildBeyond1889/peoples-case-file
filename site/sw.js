// Network-first shell cache. Bump CACHE on every release (and ?v=N in index.html).
const CACHE = 'pcf-v90';
const SHELL = ['./', 'index.html', 'style.css?v=38', 'app.js?v=49', 'graph.js?v=5', 'path.js?v=7', 'sect.js?v=1', 'nat.js?v=50', 'manifest.webmanifest', 'data/sample.geojson', 'icons/icon-192.png', 'icons/icon-512.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  if (e.request.headers.has('range') || u.pathname.endsWith('.pmtiles')) return;   // map tiles: partial reads, straight to the network
  e.respondWith(
    fetch(e.request).then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then((m) => m || (e.request.mode === 'navigate' ? caches.match('index.html') : Response.error())))
  );
});
