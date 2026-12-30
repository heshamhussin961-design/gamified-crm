import { lang, systemText, t } from './i18n';

/*
 * الجلسة بقت في Cookie محمية (HttpOnly) بيحطها السيرفر — تقرير المراجعة ٥ أكتوبر.
 * قبلها التوكن كان في localStorage وأي جافاسكربت على الدومين يقدر يقراه.
 * دلوقتي الواجهة مابتشوفش التوكن خالص: المتصفح بيبعته لوحده مع كل طلب لنفس الدومين،
 * و`sa_li` (مش سري) بيقول بس «فيه جلسة» عشان نعرف نفتح الدخول ولا التطبيق.
 */
export const hasSession = () => document.cookie.split('; ').some((c) => c === 'sa_li=1');

// نقلة مرة واحدة للي كان داخل بالطريقة القديمة: الـrefresh token القديم بيتبدّل
// بجلسة كوكي، وبيتمسح من localStorage — محدش بيتطلب منه يدخل تاني بسبب النقلة.
const LEGACY = 'alsaeb-crm-ui';
let _adopt: Promise<void> | null = null;
export function adoptLegacySession(): Promise<void> {
  _adopt ??= (async () => {
    let rt = '';
    try { rt = JSON.parse(localStorage.getItem(LEGACY) || 'null')?.refresh_token || ''; } catch { /* مفيش */ }
    try { localStorage.removeItem(LEGACY); } catch { /* مش مهم */ }
    if (!rt || hasSession()) return;
    await fetch('/api/auth/adopt', { method: 'POST', credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: rt }) }).catch(() => undefined);
  })();
  return _adopt;
}

// تجديد الجلسة (الـaccess بيخلص كل ساعة) — وعد واحد لكل الطلبات اللي رجعت 401 في نفس اللحظة.
// بيرجّع كود رد السيرفر (0 = النت وقع).
let _refresh: Promise<number> | null = null;
function refreshSession(): Promise<number> {
  _refresh ??= fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin',
    headers: { 'X-Requested-With': 'XMLHttpRequest' } })
    .then((r) => r.status).catch(() => 0).finally(() => { setTimeout(() => { _refresh = null; }, 1000); });
  return _refresh;
}

// ⚠️ ٧ أكتوبر: الجلسة ماتت والـrefresh فضل يتنده كل ٥ ثواني (من live.ts) لحد ما
// السيرفر قفل /api/auth/ بـ429 — فالموظف ماعرفش يدخل تاني لما حاول. والشاشات
// كانت بتملى رسايل خطأ من غير ما حد يرجّعه للدخول.
// دلوقتي: الـrefresh يرجع 401 (السيرفر مسح الكوكيز) → مفيش refresh تاني في الصفحة دي،
// ونقلة واحدة لصفحة الدخول. النت الواقع أو 429 مش «جلسة ميتة» — مابنطلّعوش.
let _dead = false;
export const isSessionDead = () => _dead;
function notifyLogout() {
  // No identifiers or session data. Other tabs verify their own current session.
  try {
    localStorage.setItem('barq:estate:session-change', 'ended');
    localStorage.removeItem('barq:estate:session-change');
  } catch {
    // Storage can be unavailable. The page still rechecks on restoration.
  }
}
function sessionDead() {
  if (_dead) return;
  _dead = true;
  notifyLogout();
  window.dispatchEvent(new Event('barq:profile-reset'));
  window.location.assign(import.meta.env.BASE_URL);
}

/** fetch بالكوكي + تجديد تلقائي مرة واحدة لو الجلسة خلصت. */
export async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  await adoptLegacySession();
  const go = () => fetch(path, { ...init, credentials: 'same-origin',
    headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept-Language': lang, ...(init.headers || {}) } });
  let res = await go();
  if (res.status === 401 && !_dead && !path.startsWith('/api/auth/')) {
    const code = await res.clone().json().then((j) => j.code).catch(() => '');
    if (code !== 'mfa_required') {
      const st = await refreshSession();
      if (st >= 200 && st < 300) res = await go();
      else if (st === 401) sessionDead();
    }
  }
  return res;
}

/** دخول بالإيميل والباسورد → {mfa_required} لو الحساب عليه 2FA. */
export async function authLogin(email: string, password: string): Promise<{ mfa_required?: boolean }> {
  return api('/api/auth/login', { method: 'POST', body: { email, password } });
}
export async function authMfa(code: string) { return api('/api/auth/mfa', { method: 'POST', body: { code } }); }
export async function authLogout() {
  window.dispatchEvent(new Event('barq:profile-reset'));
  await api('/api/auth/logout', { method: 'POST' }).then(notifyLogout, () => undefined);
}

/** رفع ملف (FormData) بنفس الجلسة. */
export async function apiUpload<T = any>(path: string, fd: FormData): Promise<T> {
  const r = await authFetch(path, { method: 'POST', body: fd });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.status === 'error') throw new ApiError(j.message || t('الرفع فشل'), r.status);
  return (j.data ?? j) as T;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(systemText(message));
    this.status = status;
  }
}

// تقرير المراجعة (٥ أكتوبر): /api/me و/api/me/today كانوا بيتطلبوا كذا مرة في نفس الصفحة.
// أي GET لنفس المسار وهو لسه شغّال → نفس الوعد، من غير طلب تاني للسيرفر.
const _inflight = new Map<string, Promise<any>>();

export function api<T = any>(path: string, opts: { method?: string; body?: unknown; signal?: AbortSignal; raw?: boolean; dedupe?: boolean } = {}): Promise<T> {
  const isGet = (opts.method || 'GET') === 'GET' && opts.body === undefined;
  if (!isGet || opts.signal || opts.dedupe === false) return _api<T>(path, opts);
  const k = `${path}|${opts.raw ? 1 : 0}`;
  const hit = _inflight.get(k);
  if (hit) return hit;
  const p = _api<T>(path, opts).finally(() => _inflight.delete(k));
  _inflight.set(k, p);
  return p;
}

async function _api<T = any>(path: string, opts: { method?: string; body?: unknown; signal?: AbortSignal; raw?: boolean } = {}): Promise<T> {
  const res = await authFetch(path, {
    signal: opts.signal,
    method: opts.method || 'GET',
    headers: opts.body !== undefined ? { 'Content-Type': 'application/json' } : {},
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok || json.status === 'error') {
    throw new ApiError(json.message || t('خطأ {0}', res.status), res.status);
  }
  // `raw`: كود الرد والرسالة كمان (إضافة ليد مكرر بترجع 200 مش 201 — لازم نفرّق)
  if (opts.raw) return { httpStatus: res.status, message: systemText(json.message), data: json.data ?? json } as T;
  // السيرفر بيرجّع {status, message, data} — الواجهة محتاجة `data` بس
  return (json.data ?? json) as T;
}

/**
 * POST بيرجّع سطور NDJSON (زي /api/agent/ask مع stream): كل سطر بيتبعت لـonEvent أول ما يوصل،
 * والسطر اللي فيه done بيرجع كنتيجة. لو السيرفر رجّع JSON عادي (نسخة قديمة) بيرجع data بتاعه.
 */
export async function apiStream<T = any>(path: string, body: unknown, onEvent: (ev: any) => void): Promise<T> {
  const res = await authFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok || !(res.headers.get('content-type') || '').includes('ndjson') || !res.body) {
    const json = await res.json().catch(() => ({}));
    if (!res.ok || json.status === 'error') throw new ApiError(json.message || t('خطأ {0}', res.status), res.status);
    return (json.data ?? json) as T;
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  let final: T | null = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line) continue;
      const ev = JSON.parse(line);
      if (ev.done) final = ev.data as T; else onEvent(ev);
    }
  }
  if (final === null) throw new ApiError(t('الرد اتقطع — جرّب تاني'), 502);
  return final;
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
  whatsapp_qr: t('واتساب (QR)'), whatsapp_history: t('سجل واتساب السابق'), whatsapp_qualform: t('تأهيل واتساب'), facebook_lead_ad: t('إعلان فيسبوك'),
  walk_in: t('زيارة مباشرة'), phone: t('مكالمة هاتفية'), propertyfinder: 'Property Finder', bayut: 'Bayut', other: t('أخرى'),
};
