/* Service Worker（自動生成: tools/build_pwa.py）
 * 方針: 同一オリジンGETのみ対象。HTMLはネットワーク優先、静的はSWR。
 * 別オリジン(広告/解析/フォント/Supabase)には介入しない。
 */
const CACHE = 'uw-pwa-8955dbfd8f';
const CORE = ["/underwriting/", "/underwriting/index.html", "/underwriting/site-pages.css", "/underwriting/site-theme.css", "/underwriting/seo-editorial.css", "/underwriting/site-q-index.js", "/underwriting/site-config.js", "/underwriting/exam-site-data-past.js", "/underwriting/exam-site-data-practice.js", "/underwriting/exam-site-data-ichimondou.js", "/underwriting/assets/brand/icon-192.png", "/underwriting/assets/app-d54f4efdf046.css", "/underwriting/assets/app-1c1ba8cc0cb5.js", "/underwriting/assets/app-6c20ea6e630c.js", "/underwriting/assets/app-2f8c00722079.js", "/underwriting/assets/app-375249e9ccff.js"];

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil((async () => {
    const c = await caches.open(CACHE);
    // 1件でも失敗してinstallを止めないよう個別に追加する
    await Promise.allSettled(CORE.map((u) => c.add(new Request(u, { cache: 'reload' }))));
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE && k.startsWith('uw-pwa-')).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  // 同一オリジンのみ介入（広告・解析・フォント・外部APIはネットワークに委ねる）
  if (url.origin !== self.location.origin) return;

  // HTMLナビゲーション: ネットワーク優先・失敗時のみキャッシュ（古い内容に固定しない）
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      try {
        const net = await fetch(req);
        try { const c = await caches.open(CACHE); c.put(req, net.clone()); } catch (e) {}
        return net;
      } catch (e) {
        const cached = (await caches.match(req)) || (await caches.match('/underwriting/index.html')) || (await caches.match('/underwriting/'));
        return cached || Response.error();
      }
    })());
    return;
  }

  // 設定ファイル: ネットワーク優先（HTMLとの版ずれ防止）・失敗時のみキャッシュ
  if (/\/site-config\.js$/.test(url.pathname)) {
    event.respondWith((async () => {
      try {
        const net = await fetch(req, { cache: 'no-cache' });
        if (net && net.status === 200) {
          try { const c = await caches.open(CACHE); c.put(req, net.clone()); } catch (e) {}
        }
        return net;
      } catch (e) {
        return (await caches.match(req)) || Response.error();
      }
    })());
    return;
  }

  // 静的アセット: stale-while-revalidate（即表示＋裏で更新）
  event.respondWith((async () => {
    const cached = await caches.match(req);
    const fetchP = fetch(req).then((net) => {
      if (net && net.status === 200 && net.type === 'basic') {
        caches.open(CACHE).then((c) => c.put(req, net.clone())).catch(() => {});
      }
      return net;
    }).catch(() => null);
    return cached || (await fetchP) || Response.error();
  })());
});
