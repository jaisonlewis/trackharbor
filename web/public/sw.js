// TrackHarbor service worker for PWA installability and offline audio.
//
// Two caches:
// - trackharbor-v1: App shell (HTML, JS, CSS, icons) — cache-first.
// - trackharbor-media-v1: Audio blobs for offline playback — cache-first
//   for matching requests, network fallback otherwise.
//
// API calls (non-streaming) always go to network.
// Streaming requests (/api/v1/stream/*) check the media cache first, then
// fall back to network. This enables offline playback of cached tracks.

const SHELL_CACHE = "trackharbor-v1";
const MEDIA_CACHE = "trackharbor-media-v1";
const APP_SHELL = [
  "/",
  "/index.html",
  "/manifest.webmanifest",
  "/favicon.svg",
  "/icon-192.png",
  "/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(APP_SHELL))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== SHELL_CACHE && k !== MEDIA_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  // Only handle GET requests.
  if (req.method !== "GET") return;

  const url = new URL(req.url);

  // Streaming requests: check media cache first, fall back to network.
  // This enables offline playback of previously cached audio.
  if (url.pathname.startsWith("/api/v1/stream/") && !url.pathname.includes("/info") && !url.pathname.includes("/export") && !url.pathname.includes("/next-info")) {
    event.respondWith(
      caches.open(MEDIA_CACHE).then(async (cache) => {
        // Try to find a cached response for this audio file.
        // The cache key is stored as trackharbor:audio:{id}:{profile}.
        // We also try the raw URL as a fallback key.
        const urlMatch = await cache.match(req.url);
        if (urlMatch) return urlMatch;

        // Check for offline cache keys (trackharbor:audio:...)
        // The client stores these with a synthetic key, so we also
        // try matching by the request URL pattern.
        const allKeys = await cache.keys();
        for (const key of allKeys) {
          const keyUrl = key.url;
          // Match by audio_file_id in the URL path.
          if (keyUrl.includes(`/stream/${_extractAudioFileId(url.pathname)}`)) {
            const match = await cache.match(key);
            if (match) return match;
          }
        }

        // No cache hit — fetch from network.
        const resp = await fetch(req);
        return resp;
      }).catch(() => fetch(req))
    );
    return;
  }

  // Other API calls: always go to network (no caching).
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/rest/")) {
    return;
  }

  // App shell: cache-first, network fallback.
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req)
        .then((resp) => {
          // Cache successful responses for same-origin requests.
          if (resp.ok && url.origin === self.location.origin) {
            const clone = resp.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(req, clone));
          }
          return resp;
        })
        .catch(() => cached);
    })
  );
});

// Extract the audio_file_id from a /api/v1/stream/{id}... path.
function _extractAudioFileId(pathname) {
  const parts = pathname.split("/");
  // /api/v1/stream/{id}... → parts = ["", "api", "v1", "stream", "{id}", ...]
  if (parts.length >= 5 && parts[3] === "stream") {
    return parts[4];
  }
  return "";
}

// Handle messages from the client (e.g., cache a track for offline use).
self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "CACHE_TRACK") {
    const { url, key } = event.data;
    event.waitUntil(
      caches.open(MEDIA_CACHE).then(async (cache) => {
        const resp = await fetch(url);
        if (resp.ok) {
          await cache.put(key, resp);
          // Notify the client that caching is complete.
          event.source?.postMessage({ type: "CACHE_COMPLETE", key, success: true });
        }
      }).catch(() => {
        event.source?.postMessage({ type: "CACHE_COMPLETE", key, success: false });
      })
    );
  }

  if (event.data && event.data.type === "UNCACHE_TRACK") {
    const { key } = event.data;
    event.waitUntil(
      caches.open(MEDIA_CACHE).then((cache) => cache.delete(key))
    );
  }

  if (event.data && event.data.type === "GET_CACHED_TRACKS") {
    event.waitUntil(
      caches.open(MEDIA_CACHE).then(async (cache) => {
        const keys = await cache.keys();
        const trackIds = keys
          .map((k) => k.url)
          .filter((u) => u.includes("trackharbor:audio:"))
          .map((u) => {
            const match = u.match(/trackharbor:audio:(\d+)/);
            return match ? parseInt(match[1], 10) : null;
          })
          .filter((id) => id !== null);
        event.source?.postMessage({ type: "CACHED_TRACKS", trackIds });
      })
    );
  }
});
