/* Portal de dados da PRA: abre mais rápido e funciona sem internet com a última cópia.
   Página e dados: busca primeiro na rede (sempre a versão mais nova) e usa a cópia se estiver sem conexão.
   Bibliotecas, ícones e vídeo: usa a cópia guardada. */
const VERSAO = 'pra-v17';
const FIXOS = ['lib/minisearch.js', 'lib/xlsx.full.min.js', 'lib/jspdf.umd.min.js', 'lib/jspdf.plugin.autotable.min.js', 'lib/echarts.min.js', 'icones/icone-192.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(VERSAO).then(c => c.addAll(FIXOS)).catch(() => {})); self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSAO).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;     // Supabase e IA: nunca do cache
  const fixo = /\/(lib|icones)\//.test(u.pathname) || /\.(mp4|jpg)$/.test(u.pathname);
  if (fixo) { e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(n => { const c = n.clone(); caches.open(VERSAO).then(x => x.put(e.request, c)); return n; }))); return; }
  e.respondWith(fetch(e.request).then(n => { if (n.ok && !/\/data\/bi\//.test(u.pathname)) { const c = n.clone(); caches.open(VERSAO).then(x => x.put(e.request, c)); } return n; }).catch(() => caches.match(e.request)));
});
