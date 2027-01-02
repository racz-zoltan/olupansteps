// Túraterv + Nyomozós séta – közös service worker
// Az app héját (HTML, ikonok, MapLibre) gyorsítótárazza, így gyenge térerőnél is indul.
// A térképcsempék és betűk is cache-be kerülnek, amikor egyszer letöltődtek.
const V = 'turaterv-nyomozas-v462';
const SHELL = ['./', './index.html', './turaterv.html', './nyomozas.html', './common.js', './bemutato.js', ...['rajzolas', 'koppintas', 'lezaras', 'repules', 'nyomozas'].map(k => `./bemutato/${k}.jpg`), './shell.js', './shell.css', './finom.css', './anim.css',  './fonts.css','./vendor/argon2.umd.min.js', './fonts/special-elite-latin-400-normal.woff2', './fonts/special-elite-latin-ext-400-normal.woff2', './fonts/inter-latin-400-normal.woff2', './fonts/inter-latin-600-normal.woff2', './fonts/inter-latin-700-normal.woff2', './fonts/inter-latin-ext-400-normal.woff2', './fonts/inter-latin-ext-600-normal.woff2', './fonts/inter-latin-ext-700-normal.woff2', './adatkezeles.html', './jogi-nyilatkozat.html', './manifest.webmanifest',
  './icons/icon-192.png', './icons/icon-512.png', './icons/badge-96.png', './icons/favicon.svg', './icons/apple-touch-icon.png',
  // a térképkönyvtárak, betűk és ikonok az app saját fájljai (nem külső CDN-ről)
  './lib/maplibre-gl.js', './lib/maplibre-gl.css', './lib/pmtiles.js', './lib/basemaps.js', './lib/contour.js', './lib/qrcode.js', './lib/egbolt.json',
  './assets/sprites/v4/light.json', './assets/sprites/v4/light.png', './assets/sprites/v4/light@2x.json', './assets/sprites/v4/light@2x.png',
  ...['Noto Sans Regular', 'Noto Sans Medium', 'Noto Sans Italic'].flatMap(f => ['0-255', '256-511'].map(r => `./assets/fonts/${f}/${r}.pbf`))];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(V).then(c => Promise.allSettled(SHELL.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V && k !== 'nyomozas-tiles' && k !== 'tt-offline' && k !== 'nyomozas-audio').map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request; if (r.method !== 'GET') return;
  const u = new URL(r.url);
  // PMTiles: tartománykérések (Range), ezeket nem tesszük cache-be, mennek egyenesen a tárhelyre
  if (r.headers.has('range') || /\.(pmtiles|mp4)(\?|$)/.test(u.pathname)) return;
  // offline mentett domborzati csempék (saját R2 dem/ mappa): előbb a mentett példány
  if (/\/dem\/\d+\/\d+\/\d+$/.test(u.pathname)) {
    e.respondWith(caches.open('tt-offline').then(c => c.match(r.url)).then(hit => hit || fetch(r)));
    return;
  }
  // hívások hangfájljai: a nevük a szöveg ujjlenyomata, tehát sosem változnak, mehetnek cache-ből (offline is)
  // (a cím ?v= része a hang neve: hangcsere után új cím, a régi példányt töröljük)
  if (/\/audio\/[0-9a-f]{16}\.mp3$/.test(u.pathname)) {
    e.respondWith(caches.open('nyomozas-audio').then(async c => (await c.match(r.url)) || fetch(r).then(async res => {
      if (res.ok) { for (const k of await c.keys()) if (new URL(k.url).pathname === u.pathname && k.url !== r.url) c.delete(k); c.put(r.url, res.clone()); }
      return res; })));
    return;
  }
  if (/\/audio\/index\.json$/.test(u.pathname)) return; // mindig friss
  // élő adatforrások (Nominatim, Overpass, Open-Meteo, domborzat, Transitous menetrend): mindig hálózatról
  if (/nominatim|photon|overpass|open-meteo|elevation-tiles|amazonaws|transitous/.test(u.host)) return;
  // az app saját könyvtárai, betűi és ikonjai: cache-first (a verzióváltáskor a SHELL újratöltődik)
  if (u.origin === self.location.origin && /\/(lib|assets)\//.test(u.pathname)) {
    e.respondWith(caches.match(r).then(hit => hit || fetch(r).then(res => { if (res.ok) { const cp = res.clone(); caches.open(V).then(c => c.put(r, cp)); } return res; })));
    return;
  }
  // HTML: előbb hálózat (hogy a frissítés megérkezzen), ha nincs net, a cache
  if (r.mode === 'navigate') {
    const key = new URL(u.pathname, self.location).href;
    e.respondWith(fetch(r).then(res => { const cp = res.clone(); caches.open(V).then(c => c.put(key, cp)); return res; })
      .catch(() => caches.match(key, { ignoreSearch: true }).then(h => h || caches.match('./turaterv.html'))));
    return;
  }
  // könyvtárak (unpkg): cache-first, első letöltéskor eltesszük
  if (u.host === 'unpkg.com') {
    e.respondWith(caches.match(r).then(hit => hit || fetch(r).then(res => { if (res.ok) { const cp = res.clone(); caches.open(V).then(c => c.put(r, cp)); } return res; })));
    return;
  }
  // térkép (CARTO csempe, stílus, betűk): cache, mellette frissítés
  if (/cartocdn\.com|protomaps\.github\.io|fonts\.(gstatic|googleapis)\.com/.test(u.host)) {
    e.respondWith(caches.open('nyomozas-tiles').then(async c => {
      const hit = await c.match(r);
      const net = fetch(r).then(res => { if (res.ok) c.put(r, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    }));
    return;
  }
  e.respondWith(caches.match(r).then(hit => hit || fetch(r)));
});
// értesítésre koppintva vissza a játékba
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(cs => {
    const c = cs.find(x => 'focus' in x);
    return c ? c.focus() : self.clients.openWindow(e.notification.data?.url || './nyomozas.html');
  }));
});
