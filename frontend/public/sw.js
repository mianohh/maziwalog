/* MaziwaLog service worker.
 *
 * What it does, and deliberately does not do:
 *
 *   - Navigations are network-first, so a cooperative always sees the
 *     current build; the cached copy is only the offline fallback.
 *   - /assets/* is cache-first because Vite content-hashes those files:
 *     an unchanged hash is byte-identical, so the network adds nothing.
 *   - /api/* is never cached. Milk intake, balances, and M-Pesa receipts
 *     are money: a stale response would be worse than no response.
 *   - Only GET requests from our own origin are touched at all. Writes
 *     pass straight through, and so do Google Fonts and Daraja.
 *
 * Bump VERSION on every deploy that changes behaviour. Older caches are
 * dropped in `activate`, which only runs once no page is still controlled
 * by the previous worker, so an open tab never loses the assets it has
 * already loaded.
 */

const VERSION = 'maziwalog-v1'
const SHELL_CACHE = `${VERSION}-shell`
const ASSET_CACHE = `${VERSION}-assets`
const SHELL_URL = '/'

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) => cache.add(SHELL_URL))
      /* A failed precache must not block installation: the network-first
         navigation handler still fetches the shell whenever we are online. */
      .catch(() => undefined),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys()
      await Promise.all(
        names
          .filter((name) => !name.startsWith(`${VERSION}-`))
          .map((name) => caches.delete(name)),
      )
      /* Take control of the page that just registered us, so the first
         visit is offline-capable without forcing a reload. */
      await self.clients.claim()
    })(),
  )
})

self.addEventListener('fetch', (event) => {
  const { request } = event

  /* Writes are never intercepted, and neither is anything off-origin. */
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return

  /* The ledger itself: always live, never stored. */
  if (url.pathname.startsWith('/api/')) return

  if (request.mode === 'navigate') {
    event.respondWith(networkFirstShell(request))
    return
  }

  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(cacheFirst(request))
    return
  }

  staleWhileRevalidate(event)
})

/* Navigations: the network decides, the cache only covers the gap. */
async function networkFirstShell(request) {
  try {
    const fresh = await fetch(request)
    if (fresh && fresh.ok) {
      /* Every extension-less route serves the same index.html, so one
         entry under `/` is the whole offline shell. */
      const cache = await caches.open(SHELL_CACHE)
      await cache.put(SHELL_URL, fresh.clone())
    }
    return fresh
  } catch {
    return (await caches.match(SHELL_URL)) || offlinePage()
  }
}

/* Content-hashed bundles: identical hash, identical bytes. */
async function cacheFirst(request) {
  const cached = await caches.match(request)
  if (cached) return cached

  const fresh = await fetch(request)
  if (fresh && fresh.ok) {
    const cache = await caches.open(ASSET_CACHE)
    await cache.put(request, fresh.clone())
  }
  return fresh
}

/* Icons, images, the manifest: answer from the cache straight away and
   refresh behind it. Both promises are created while the event is still
   active, which is what lets `waitUntil` keep the refresh alive after the
   response has already been sent. */
function staleWhileRevalidate(event) {
  const { request } = event

  const refresh = fetch(request)
    .then(async (fresh) => {
      if (fresh && fresh.ok) {
        const cache = await caches.open(ASSET_CACHE)
        await cache.put(request, fresh.clone())
      }
      return fresh
    })
    .catch(() => undefined)

  event.waitUntil(refresh)
  event.respondWith(
    caches
      .match(request)
      .then((cached) => cached || refresh)
      .then((response) => response || offlinePage()),
  )
}

function offlinePage() {
  return new Response(
    '<!doctype html><html lang="en"><head><meta charset="utf-8">' +
      '<meta name="viewport" content="width=device-width, initial-scale=1">' +
      '<title>Offline | MaziwaLog</title></head>' +
      '<body style="font-family:system-ui,sans-serif;background:#fff;color:#171717;' +
      'display:grid;place-items:center;min-height:100vh;margin:0;text-align:center">' +
      '<div><h1 style="font-size:20px;margin:0 0 8px">You are offline</h1>' +
      '<p style="font-size:14px;color:#525252;margin:0">' +
      'MaziwaLog needs a connection to load the ledger. ' +
      'Reconnect and try again.</p></div></body></html>',
    { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } },
  )
}
