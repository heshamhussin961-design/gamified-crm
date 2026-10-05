// service worker: «تثبيت كتطبيق» + إشعارات الجهاز. مابيخزّنش داتا —
// الـCRM لازم يكلّم السيرفر دايمًا عشان الأرقام تبقى حقيقية.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || 'برق CRM', {
    body: d.body || '', icon: '/app/icon-512.png', badge: '/app/icon-512.png', data: { url: d.url || '/app/' }, dir: 'auto',
  }));
});
// المتصفح ساعات بيجدّد الاشتراك لوحده — من غير ده الإشعارات بتقف ومحدش يعرف.
// بنبلّغ الصفحة المفتوحة تسجّله (هي اللي معاها توكن الدخول).
self.addEventListener('pushsubscriptionchange', (e) => {
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then((cs) => cs.forEach((c) => c.postMessage({ type: 'push-resubscribe' }))));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || '/app/';
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then((cs) => {
    for (const c of cs) { if ('focus' in c) { c.navigate(url); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});
