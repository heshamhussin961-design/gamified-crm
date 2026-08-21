/* ══════════════════════════════════════════════════════════════════
 *  تعريفات للأسماء الجاية من بره الكود — عشان فحص الأنواع مايبلّغش
 *  عنها غلط ويفضل باقي البلاغات حقيقي.
 *
 *  ⚠️ مايتحطش هنا غير اللي فعلاً بييجي من CDN أو من المتصفح.
 *  أي اسم بتاعنا لازم يبقى معرّف في كود بيتحمّل على نفس الصفحة —
 *  ودي بالظبط الحاجة اللي الفحص موجود عشانها.
 * ══════════════════════════════════════════════════════════════════ */

// مكتبات من CDN
declare const Chart: any;          // chart.js
declare const supabase: any;       // Supabase JS SDK
declare const XLSX: any;           // sheetjs
declare const L: any;              // leaflet (الخرايط)
declare const THREE: any;          // three.js (عالم اللعبة)

// حاجات المشروع اللي بتتعرّف على window من ملفات تانية
interface Window {
  __H: Record<string, Function>;
  __on: (ev: string, fn: Function) => string;
  __bind: (el: Element | null, ev: string, fn: Function) => void;
  [key: string]: any;
}

declare const __on: (ev: string, fn: Function) => string;
declare const __bind: (el: Element | null, ev: string, fn: Function) => void;
