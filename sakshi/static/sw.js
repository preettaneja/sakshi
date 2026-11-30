// Cache the app shell so the inspector page opens with no network. API calls are never cached.
const V = "sakshi-v5", SHELL = ["/inspector.html", "/inspector.js", "/sakshi-core.js", "/style.css", "/manifest.json", "/icon.svg", "/index.html", "/dashboard.js", "/verify.html", "/verify.js", "/chrome.js", "/summary.js", "/explore.js", "/qr-sheet.html", "/qr-sheet.js", "/api.html", "/api.js"];
self.addEventListener("install", e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; }).catch(() => caches.match(e.request)));
});
