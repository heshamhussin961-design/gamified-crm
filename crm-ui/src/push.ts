import { api } from './api';

/**
 * إشعارات على الجهاز (Web Push). بتشتغل بس لو السيرفر عنده مفتاح VAPID
 * (`/api/config` بيرجّع vapid_public_key) — من غيره بترجّع سبب واضح.
 */
function b64ToBytes(b64: string) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

// الـservice worker بيطلب إعادة تسجيل لما الاشتراك يتجدّد (pushsubscriptionchange)
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', (e) => {
    if (e.data?.type === 'push-resubscribe' && 'Notification' in window && Notification.permission === 'granted') {
      enablePush().catch(() => undefined);
    }
  });
}

export async function enablePush(): Promise<'ok' | 'no-key' | 'denied' | 'unsupported'> {
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'unsupported';
  const cfg = await fetch('/api/config').then((r) => r.json()).catch(() => ({}));
  if (!cfg.vapid_public_key) return 'no-key';
  if ((await Notification.requestPermission()) !== 'granted') return 'denied';
  const reg = await navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`);
  await navigator.serviceWorker.ready;
  const sub = (await reg.pushManager.getSubscription())
    || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(cfg.vapid_public_key) }));
  await api('/api/push/subscribe', { method: 'POST', body: { platform: 'web', subscription: sub.toJSON() } });
  return 'ok';
}
