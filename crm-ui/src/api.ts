import { t } from './i18n';
import { createClient, type SupabaseClient } from '@supabase/supabase-js';

// نفس طريقة الواجهة القديمة: الدخول من Supabase (auth بس)، وكل الداتا من
// Flask بالتوكن. مفاتيح Supabase العامة جاية من /api/config مش مكتوبة هنا.
let _sb: Promise<SupabaseClient> | null = null;

// وعد واحد مشترك: من غيره كل نداء متزامن كان بيعمل عميل Supabase جديد
export function supabase(): Promise<SupabaseClient> {
  _sb ??= makeClient().catch((e) => { _sb = null; throw e; });
  return _sb;
}

async function makeClient(): Promise<SupabaseClient> {
  // النت بيقطع ثواني أحيانًا — من غير إعادة المحاولة الصفحة كلها بتفضل فاضية
  let cfg: any = null;
  for (let i = 0; i < 4 && !cfg; i++) {
    try {
      const r = await fetch('/api/config');
      if (r.ok) cfg = await r.json();
    } catch { /* نحاول تاني */ }
    if (!cfg) await new Promise((res) => setTimeout(res, 1500 * (i + 1)));
  }
  if (!cfg) throw new ApiError(t('السيرفر مش بيرد — اتأكد من النت وجرّب تاني'), 503);
  return createClient(cfg.supabase_url, cfg.supabase_anon_key, {
    auth: { persistSession: true, autoRefreshToken: true, storageKey: 'alsaeb-crm-ui' },
  });
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

// تقرير المراجعة (٥ أكتوبر): /api/me و/api/me/today كانوا بيتطلبوا كذا مرة في نفس الصفحة.
// أي GET لنفس المسار وهو لسه شغّال → نفس الوعد، من غير طلب تاني للسيرفر.
const _inflight = new Map<string, Promise<any>>();

export function api<T = any>(path: string, opts: { method?: string; body?: unknown; raw?: boolean } = {}): Promise<T> {
  const isGet = (opts.method || 'GET') === 'GET' && opts.body === undefined;
  if (!isGet) return _api<T>(path, opts);
  const k = `${path}|${opts.raw ? 1 : 0}`;
  const hit = _inflight.get(k);
  if (hit) return hit;
  const p = _api<T>(path, opts).finally(() => _inflight.delete(k));
  _inflight.set(k, p);
  return p;
}

async function _api<T = any>(path: string, opts: { method?: string; body?: unknown; raw?: boolean } = {}): Promise<T> {
  const sb = await supabase();
  const { data } = await sb.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(t('سجّل دخول الأول'), 401);
  const res = await fetch(path, {
    method: opts.method || 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
      'X-Requested-With': 'XMLHttpRequest',
      ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok || json.status === 'error') {
    throw new ApiError(json.message || t('خطأ {0}', res.status), res.status);
  }
  // `raw`: كود الرد والرسالة كمان (إضافة ليد مكرر بترجع 200 مش 201 — لازم نفرّق)
  if (opts.raw) return { httpStatus: res.status, message: json.message, data: json.data ?? json } as T;
  // السيرفر بيرجّع {status, message, data} — الواجهة محتاجة `data` بس
  return (json.data ?? json) as T;
}

export const STATUS: Record<string, { label: string; color: string }> = {
  new: { label: t('جديد'), color: 'blue' },
  contacted: { label: t('تم التواصل'), color: 'cyan' },
  interested: { label: t('مهتم'), color: 'geekblue' },
  no_answer: { label: t('مردّش'), color: 'purple' },
  meeting_set: { label: t('اجتماع محدد'), color: 'gold' },
  negotiation: { label: t('تفاوض'), color: 'orange' },
  closed_won: { label: t('صفقة ناجحة'), color: 'green' },
  closed_lost: { label: t('خسارة'), color: 'red' },
  rejected: { label: t('مرفوض'), color: 'default' },
};

export const SOURCE: Record<string, string> = {
  manual: t('يدوي'), excel_import: t('استيراد Excel'), referral: t('إحالة'), website: t('الموقع'), facebook: 'Facebook',
  instagram: 'Instagram', google: 'Google', tiktok: 'TikTok', snapchat: 'Snapchat', whatsapp: t('واتساب'),
  whatsapp_qr: t('واتساب (QR)'), whatsapp_qualform: t('تأهيل واتساب'), facebook_lead_ad: t('إعلان فيسبوك'),
  walk_in: t('زيارة مباشرة'), phone: t('مكالمة هاتفية'), propertyfinder: 'Property Finder', bayut: 'Bayut', other: t('أخرى'),
};
