// Minimal installability Service Worker (network-first pass-through so Realtime & API calls stay fresh)
self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", () => {
  // Intentionally pass-through to network
});
