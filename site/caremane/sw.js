/* Service Worker（自動生成: tools/build_pwa.py）
 * 方針: 同一オリジンGETのみ対象。HTMLはネットワーク優先、静的はSWR。
 * 別オリジン(広告/解析/フォント/Supabase)には介入しない。
 */
const CACHE = 'cm-pwa-8eaff20246';
const CORE = ["/caremane/", "/caremane/index.html", "/caremane/site-pages.css", "/caremane/site-theme.css", "/caremane/seo-editorial.css", "/caremane/site-q-index.js", "/caremane/site-config.js", "/caremane/exam-site-data-past.js", "/caremane/exam-site-data-practice.js", "/caremane/exam-site-data-ichimondou.js", "/caremane/assets/brand/icon-192.png", "/caremane/assets/app-41007d5cd93b.css", "/caremane/assets/app-51c51a9ebf68.js", "/caremane/assets/app-6c20ea6e630c.js", "/caremane/assets/app-b7e0e791d019.js", "/caremane/assets/app-ac9476c90dd8.js"];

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
    await Promise.all(keys.filter((k) => k !== CACHE && k.startsWith('cm-pwa-')).map((k) => caches.delete(k)));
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
        const cached = (await caches.match(req)) || (await caches.match('/caremane/index.html')) || (await caches.match('/caremane/'));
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
