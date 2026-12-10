// Service worker: deja la app instalable y abre el "cascarón" sin conexión.
// Los datos (/api) siempre van a la red: nunca se guardan finanzas en caché.
const CACHE = "finanzas-gpa-v2";
const CASCARON = ["/", "/index.html", "/styles.css", "/app.js", "/manifest.webmanifest", "/iconos/icono-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CASCARON)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api") || url.pathname.startsWith("/auth") ||
      url.pathname === "/config.json") return;
  // Red primero, caché como respaldo sin conexión.
  e.respondWith(fetch(e.request).then((r) => {
    const copia = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia)); return r;
  }).catch(() => caches.match(e.request).then((r) => r || caches.match("/"))));
});
