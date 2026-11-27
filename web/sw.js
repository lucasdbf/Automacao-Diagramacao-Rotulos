// Casca do app em cache (rede primeiro, para as edições aparecerem). A API nunca é cacheada.
const V = "imposicao-v2", CASCA = ["/", "/style.css", "/app.js", "/orcamento.js", "/manifest.webmanifest", "/icon.svg"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(CASCA)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => {
    const copia = r.clone(); caches.open(V).then(c => c.put(e.request, copia)); return r;
  }).catch(() => caches.match(e.request)));
});
