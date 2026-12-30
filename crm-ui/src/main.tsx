// antd 5 + React 19: من غيره Modal.confirm و message بيتنده ومايظهرش حاجة
// (زرار «مسح نهائي» كان بيدوس ومايحصلش أي حاجة).
import '@ant-design/v5-patch-for-react-19';
import React from 'react';
import { createRoot } from 'react-dom/client';
import './csp'; // لازم أول حاجة — قبل أي ستايل يتحط
import { adoptLegacySession, hasSession } from './api';
import { loadCompanyBrand } from './companyBrand';
import './appearance';
import './styles.css';
document.documentElement.classList.add('barq-ui');
import './tokens.css';
import './glass.css';
import './glass2.css';
import './workspace.css';
import './studio2027.css';
import './barq-coast.css';
document.documentElement.classList.add('ui-glass');
if (navigator.hardwareConcurrency <= 4) document.documentElement.classList.add('glass-lite');

// ─── أعطال المتصفح → /api/_clientlog (نفس شكل static/js/error-reporter.js بتاع /admin) ───
// من غيره /app كان مابيبعتش ولا خطأ، فـ«صفر أعطال» في /admin/health كان معناه «مفيش حد بيعدّ».
// حدود: ٢٠ بلاغ للصفحة، ونفس الخطأ مايتبعتش مرتين، وفشل الإرسال بيتبلع (مبلّغ بيرمي أخطاء = حلقة).
// أخطاء الرسم في React 19 (من غير ErrorBoundary) بتوصل لـwindow 'error' عن طريق reportError.
let _sent = 0;
const _seen = new Set<string>();
function report(kind: string, p: { message?: unknown; source?: unknown; line?: number; col?: number; stack?: unknown }) {
  try {
    const key = `${kind}|${p.message || ''}|${p.line || ''}`;
    if (_sent >= 20 || _seen.has(key)) return;
    _seen.add(key);
    _sent++;
    fetch('/api/_clientlog', {
      method: 'POST', credentials: 'same-origin', keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind,
        message: String(p.message || '').slice(0, 500),
        source: String(p.source || '').slice(0, 300),
        line: p.line,
        col: p.col,
        stack: String(p.stack || '').slice(0, 1500),
        page: location.pathname + location.search,
        cascade: false,
        ua: navigator.userAgent.slice(0, 200),
        at: new Date().toISOString(),
      }),
    }).catch(() => undefined);
  } catch { /* ولا حتى هنا */ }
}
window.addEventListener('error', (e) => {
  const el = e.target as (HTMLElement & { src?: string; href?: string }) | null;
  if (el && el !== (window as unknown) && el.tagName) {
    report('resource', { message: 'فشل تحميل ' + el.tagName, source: el.src || el.href || '' });
    return;
  }
  report('error', { message: e.message, source: e.filename, line: e.lineno, col: e.colno, stack: e.error?.stack });
}, true); // capture عشان أخطاء تحميل الموارد كمان
window.addEventListener('unhandledrejection', (e) => {
  const r = e.reason;
  report('promise', { message: (r && (r.message || String(r))) || 'وعد مرفوض من غير سبب', stack: r?.stack });
});
// جزء من التطبيق (chunk) ماتحمّلش — غالبًا نشر جديد والصفحة قديمة
window.addEventListener('vite:preloadError', (e) => {
  report('resource', { message: 'فشل تحميل جزء من التطبيق', source: String((e as Event & { payload?: unknown }).payload || '') });
});

// ⚠️ تقرير المراجعة (٥ أكتوبر): أول فتح للدخول كان بيحمّل التطبيق كله (~٢ ميجا).
// لو مفيش جلسة → صفحة الدخول لوحدها (antd بس)، والتطبيق بيتحمّل بعد الدخول.
// اللي كان داخل بالطريقة القديمة بتتنقل جلسته الأول، فمابيشوفش صفحة الدخول.
(async () => {
  await loadCompanyBrand();
  await adoptLegacySession();
  const Root = hasSession()
    ? (await import('./App')).default
    : (await import('./LoginApp')).default;
  createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <Root />
    </React.StrictMode>,
  );
})();

// كان سكريبت inline في index.html — اتنقل هنا عشان الـCSP يبقى script-src 'self' بس
if ('serviceWorker' in navigator) navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).catch(() => {});
