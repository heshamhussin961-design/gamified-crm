import { api } from './api';

/**
 * جسر تطبيق الموبايل (WebView). التطبيق بيحط توكن الإشعارات في
 * `window.__nativePush` ويبعت حدث `nativepush`؛ هنا بنسجّله باسم
 * المستخدم اللي داخل — نفس `/api/me/push-token` بتاع التطبيق القديم.
 */
declare global {
  interface Window {
    ReactNativeWebView?: { postMessage(s: string): void };
    __nativePush?: { token: string; platform: string };
  }
}

export const isNativeApp = () => !!window.ReactNativeWebView;

let sent = '';
export function syncNativePush() {
  const p = window.__nativePush;
  if (!p?.token || p.token === sent) return;
  sent = p.token;
  api('/api/me/push-token', { method: 'POST', body: { token: p.token, platform: p.platform } }).catch(() => { sent = ''; });
}
window.addEventListener('nativepush', syncNativePush);
