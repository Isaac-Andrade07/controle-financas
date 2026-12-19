// Service worker: permite instalar o app e abrir a tela mesmo sem internet.
// Os arquivos do site são buscados na rede primeiro (para receber atualizações) e,
// sem conexão, vêm do cache. Os dados financeiros (API) nunca ficam em cache.

const CACHE = "minhas-financas-v5";
const ARQUIVOS = [
  "./", "index.html", "manifest.webmanifest", "css/style.css",
  "js/tema.js", "js/app.js", "js/api.js", "js/config.js", "js/regras.js", "js/graficos.js",
  "icones/icone-192.png", "icones/icone-512.png"
];

self.addEventListener("install", evento => {
  evento.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ARQUIVOS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", evento => {
  evento.waitUntil(
    caches.keys()
      .then(chaves => Promise.all(chaves.filter(c => c !== CACHE).map(c => caches.delete(c))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", evento => {
  const url = new URL(evento.request.url);
  if (evento.request.method !== "GET" || url.origin !== location.origin || url.pathname.includes("/api/")) return;
  evento.respondWith(
    fetch(evento.request)
      .then(resposta => {
        const copia = resposta.clone();
        caches.open(CACHE).then(cache => cache.put(evento.request, copia));
        return resposta;
      })
      .catch(() => caches.match(evento.request).then(r => r || caches.match("index.html")))
  );
});
