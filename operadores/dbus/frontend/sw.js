/* #546: service worker mínimo. Solo actúa cuando falla la carga de una página (la app o la analítica): si no hay red hasta el servidor
   o llega un 5xx (la Raspberry) o un 52x (Cloudflare con el origen caído), enseña la pantalla propia, sin-servidor.html, en vez de la
   del navegador o la de Cloudflare. No guarda la app ni los datos: todo lo demás va a la red como sin él, y una versión nueva se ve al
   momento. Solo cubre a quien ya abrió la app una vez (la primera visita con el servidor caído, solo Cloudflare). VERSION lleva la huella
   de sin-servidor.html (los 12 primeros de su sha256; la prueba lo exige): si la pantalla cambia, se instala de nuevo */
const VERSION = 'sin-servidor-263da30b2add';
const PAGINA = new URL('sin-servidor.html', self.registration.scope).href;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.add(new Request(PAGINA, { cache: 'reload' }))).then(() => self.skipWaiting()));
});

// Fuera lo de versiones anteriores; la precarga de la navegación evita esperar a que arranque el service worker para pedir la página
self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== VERSION) await caches.delete(k);
    await self.registration.navigationPreload?.enable();
    await self.clients.claim();
  })());
});

const caida = (r) => r.status >= 500;
async function propia() {
  const r = await caches.match(PAGINA, { cacheName: VERSION });
  return r && new Response(await r.blob(), { status: 503, statusText: 'Service Unavailable',
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
}
async function navegar(e) {
  try {
    const r = (await e.preloadResponse) || (await fetch(e.request));
    return caida(r) ? (await propia()) || r : r;
  } catch {
    return (await propia()) || Response.error();
  }
}

// Solo las navegaciones (abrir o recargar una página); los ficheros de la app y /api/*, sin tocar
self.addEventListener('fetch', (e) => {
  if (e.request.mode === 'navigate' && e.request.method === 'GET') e.respondWith(navegar(e));
});
