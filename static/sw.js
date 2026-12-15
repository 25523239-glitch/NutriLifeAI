// NutriLife AI Service Worker (offline shell fallback only).
// PENTING: Data kesehatan pengguna TIDAK disimpan dalam cache offline tanpa enkripsi.
const CACHE_NAME = "nutrilife-static-v2";
const OFFLINE_ASSETS = ["/app/static/manifest.json", "/app/static/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(OFFLINE_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  // Jangan pernah men-cache endpoint data/API/websocket Streamlit yang memuat data kesehatan sensitif
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/_stcore") || event.request.method !== "GET") {
    return;
  }
  if (url.pathname.startsWith("/app/static/")) {
    event.respondWith(
      caches.match(event.request).then((cached) => cached || fetch(event.request))
    );
  }
});
