// antd 5 + React 19: من غيره Modal.confirm و message بيتنده ومايظهرش حاجة
// (زرار «مسح نهائي» كان بيدوس ومايحصلش أي حاجة).
import '@ant-design/v5-patch-for-react-19';
import React from 'react';
import { createRoot } from 'react-dom/client';
import './csp'; // لازم أول حاجة — قبل أي ستايل يتحط
import { adoptLegacySession, hasSession } from './api';
import './styles.css';

// ⚠️ تقرير المراجعة (٥ أكتوبر): أول فتح للدخول كان بيحمّل التطبيق كله (~٢ ميجا).
// لو مفيش جلسة → صفحة الدخول لوحدها (antd بس)، والتطبيق بيتحمّل بعد الدخول.
// اللي كان داخل بالطريقة القديمة بتتنقل جلسته الأول، فمابيشوفش صفحة الدخول.
(async () => {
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
