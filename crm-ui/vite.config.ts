import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// التطوير على الجهاز: الـAPI بيتنده من السيرفر الحقيقي عن طريق البروكسي
// (نفس الأصل = مفيش CORS). في الإنتاج الواجهة هتتخدم من نفس الدومين.
export default defineConfig(({mode})=>({
  define: {__CONTRACTOR_BUILD__: JSON.stringify(mode==='construction')},
  base: '/app/',
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      '/api': { target: 'https://al-saeb-crm.online', changeOrigin: true, secure: true },
    },
  },
}));
