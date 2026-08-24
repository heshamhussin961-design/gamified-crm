// AlSaeb CRM - Service Worker
//
// ══════════════════════════════════════════════════════════════
//  ⚠️ اسم الكاش **بيتولّد من نسخة النشر** — مش رقم مكتوب بالإيد
// ══════════════════════════════════════════════════════════════
//
// كان `alsaeb-vendor-local-1786920000` — رقم ثابت، والتعليق فوقه
// كان بيقول «لازم يتغيّر مع أي تعديل في /admin». ومحدش غيّره.
//
// النتيجة: الـSW مخزّن نسخة `/admin` القديمة تحت نفس الاسم، وأي
// نشر جديد مايوصلش. حسين فضل شايف توقيت غلط بعد ٣ محاولات
// تحديث، والملف على السيرفر مصلّح — الكاش هو اللي كان بيرجّع
// القديم. تعليق بيقول «افتكر تغيّر» مش حل: الآلية اللي محتاجة
// إن حد يفتكرها هتتنسي.
//
// دلوقتي التسجيل بيبعت `?v=` بنسخة النشر، والـSW بياخد الرقم من
// عنوانه هو. رقم جديد = ملف SW جديد في نظر المتصفح = install
// جديد = الكاش القديم بيتمسح في `activate` تلقائيًا.
const SW_VER = new URL(self.location.href).searchParams.get('v') || 'dev';
const CACHE = 'alsaeb-' + SW_VER;
const SHELL = [
  '/admin',
    '/static/manifest.json',
];
// CDN assets cached on first use
const CDN_HOSTS = ['cdn.jsdelivr.net', 'cdn.tailwindcss.com', 'unpkg.com', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);

  // Network-first for API calls — return offline fallback if network fails
  if (url.pathname.startsWith('/api/')) {
    e.respondWith(
      fetch(e.request).catch(() => new Response(JSON.stringify({ offline: true, status: 'error', message: 'أنت أوفلاين' }), {
        status: 503, headers: { 'Content-Type': 'application/json' },
      }))
    );
    return;
  }

  // Cache-first for CDN assets (Tailwind, Phaser, Supabase JS, fonts)
  if (CDN_HOSTS.some((h) => url.hostname.includes(h))) {
    e.respondWith(
      caches.match(e.request).then((cached) =>
        cached || fetch(e.request).then((res) => {
          if (res.ok) {
            const clone = res.clone();
            caches.open(CACHE).then((c) => c.put(e.request, clone));
          }
          return res;
        })
      )
    );
    return;
  }

  if (e.request.method !== 'GET') return;

  // ⚠️ **صفحات HTML لازم network-first** — مش stale-while-revalidate.
  //
  // العطلة اللي كانت موجودة: `/admin` كانت بتتقدّم من الكاش الأول،
  // والصفحة المخزّنة بتشاور على `app-admin.js?v=رقم_قديم`. فبعد أي
  // نشر المستخدم يفضل شايف النسخة القديمة **نشرة كاملة ورا** —
  // التحديث يوصل السيرفر وما يبانش عنده غير في الفتحة اللي بعدها.
  //
  // الحل: نجيب الـHTML من الشبكة الأول (وهو صغير)، فدايمًا معاه
  // أحدث أرقام `?v=`. الكاش احتياطي للأوفلاين بس.
  const isHTML = e.request.mode === 'navigate' ||
                 (e.request.headers.get('accept') || '').includes('text/html');
  if (isHTML) {
    e.respondWith(
      fetch(e.request).then((res) => {
        if (res.ok) {
          const clone = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, clone));
        }
        return res;
      }).catch(() => caches.match(e.request).then((c) => c || caches.match('/admin')))
    );
    return;
  }

  // الأصول المرقّمة (`?v=`) ثابتة برقمها — cache-first للأبد. أي
  // تعديل بيغيّر الرقم فيبقى URL جديد مش موجود في الكاش، فيتجاب.
  e.respondWith(
    caches.match(e.request).then((cached) => {
      const networkFetch = fetch(e.request).then((res) => {
        if (res.ok) {
          const clone = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, clone));
        }
        return res;
      }).catch(() => cached);
      return cached || networkFetch;
    })
  );
});

// ==================== Push Notifications ====================
self.addEventListener('push', (e) => {
  let data = { title: 'AlSaeb CRM', body: 'لديك إشعار جديد', url: '/admin' };
  try {
    if (e.data) data = Object.assign(data, e.data.json());
  } catch (_) {}
  e.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: '/static/icon-192.png',
      badge: '/static/icon-192.png',
      tag: 'crm-push-' + Date.now(),
      data: { url: data.url || '/admin' },
      vibrate: [200, 100, 200],
      requireInteraction: true,
    })
  );
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || '/admin';
  e.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const c of list) {
        if (c.url.includes('/admin') && 'focus' in c) return c.focus();
      }
      return clients.openWindow(url);
    })
  );
});
