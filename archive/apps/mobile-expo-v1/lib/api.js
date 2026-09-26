import { Platform } from 'react-native';
import { Session } from './session';

// عنوان الباك-إند — نفس السيرفر
export const BASE_URL = 'https://al-saeb-crm.online';

const baseHeaders = {
  'X-Requested-With': 'AlSaebMobile',
  'Accept': 'application/json',
  'Content-Type': 'application/json; charset=utf-8',
};

function authHeaders() {
  const h = { ...baseHeaders };
  const t = Session.token;
  if (t) h['Authorization'] = `Bearer ${t}`;
  // حصة المعدّل على السيرفر بقت لكل جهاز. من غير الهيدر ده كل
  // أجهزة الموظف بتتحسب جهاز واحد اسمه `web` وبتاكل حصة بعض.
  const d = Session.deviceId;
  if (d) h['X-Device-Id'] = d;
  return h;
}

// ---------- config ----------
async function loadConfig() {
  const r = await fetch(`${BASE_URL}/api/config`, { headers: baseHeaders });
  if (!r.ok) throw new Error('تعذّر الاتصال بالخادم');
  const j = await r.json();
  const d = j.data || j;
  await Session.setSupabase(d.supabase_url, d.supabase_anon_key);
}

// ---------- login ----------
async function login(email, password) {
  if (!Session.supabaseUrl) await loadConfig();
  const url = Session.supabaseUrl, key = Session.supabaseKey;
  const r = await fetch(`${url}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: { apikey: key, 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const j = await r.json();
  if (!r.ok || !j.access_token) {
    throw new Error(j.error_description || j.msg || 'بيانات الدخول غير صحيحة');
  }
  await Session.setToken(j.access_token);
  await Session.setRefresh(j.refresh_token);
}

/* ═══════════════════════════════════════════════════════════════
 *  التحقق بخطوتين
 * ═══════════════════════════════════════════════════════════════
 *
 *  ⚠️ Supabase **بتسجّل العامل ومابتمنعش الدخول** — التوكن بيرجع
 *  بمستوى `aal1` حتى لو المستخدم مفعّل 2FA، والمنع شغل التطبيق.
 *  السيرفر بقى بيرفض `aal1` ويرد `mfa_required` (شوف
 *  `mfa_incomplete` في core.py)، والدوال دي هي اللي بتكمّل الخطوة.
 *
 *  من غيرها الموظف اللي مفعّل 2FA بياخد «خطأ في الخادم (401)»
 *  ويتقفل بره التطبيق من غير ما يعرف ليه.
 * ═══════════════════════════════════════════════════════════════ */

// العوامل المسجّلة على الحساب — بنستخدم أول واحد **متحقق منه**
async function mfaFactors() {
  const url = Session.supabaseUrl, key = Session.supabaseKey;
  const r = await fetch(`${url}/auth/v1/user`, {
    headers: { apikey: key, Authorization: `Bearer ${Session.token}` },
  });
  if (!r.ok) return [];
  const j = await r.json().catch(() => ({}));
  return (j.factors || []).filter((f) => f.status === 'verified');
}

// هل الجلسة الحالية ناقصة الخطوة التانية؟
async function mfaNeeded() {
  try {
    return (await mfaFactors()).length > 0 && aalOf(Session.token) === 'aal1';
  } catch {
    return false;
  }
}

// قراءة `aal` من جسم التوكن — التوقيع اتحقق منه السيرفر خلاص
function aalOf(token) {
  try {
    const body = String(token || '').split('.')[1];
    const pad = '='.repeat((4 - (body.length % 4)) % 4);
    const json = decodeURIComponent(escape(atob(body.replace(/-/g, '+').replace(/_/g, '/') + pad)));
    return JSON.parse(json).aal || '';
  } catch {
    return '';
  }
}

// الكود اللي المستخدم كتبه → توكن بمستوى أعلى
async function mfaChallengeVerify(code) {
  const url = Session.supabaseUrl, key = Session.supabaseKey;
  const factors = await mfaFactors();
  if (!factors.length) throw new Error('مفيش تحقق بخطوتين على الحساب ده');
  const fid = factors[0].id;
  const H = { apikey: key, Authorization: `Bearer ${Session.token}`,
              'Content-Type': 'application/json' };

  const ch = await fetch(`${url}/auth/v1/factors/${fid}/challenge`, {
    method: 'POST', headers: H, body: '{}',
  });
  const chj = await ch.json().catch(() => ({}));
  if (!ch.ok || !chj.id) throw new Error(chj.msg || 'تعذّر بدء التحقق');

  const vr = await fetch(`${url}/auth/v1/factors/${fid}/verify`, {
    method: 'POST', headers: H,
    body: JSON.stringify({ challenge_id: chj.id, code: String(code || '').trim() }),
  });
  const vj = await vr.json().catch(() => ({}));
  if (!vr.ok || !vj.access_token) throw new Error('الكود غلط أو انتهت صلاحيته');

  // التوكن الجديد بمستوى aal2 — بيحل محل القديم
  await Session.setToken(vj.access_token);
  if (vj.refresh_token) await Session.setRefresh(vj.refresh_token);
}

/* ══════════════════════════════════════════════════════════════════
 *  تجديد التوكن — **اقرا ده قبل أي تعديل هنا**
 * ══════════════════════════════════════════════════════════════════
 *
 *  العطل اللي الحتة دي اتكتبت عشانه، وهو مقيس مش نظري:
 *
 *  في `clienterr.log` بتاريخ ٢٥/٨، جهاز iPhone حاول يسجّل توكن
 *  الإشعارات **٤ مرات** بين ١١:٢٩ و١١:٤٥ وكلها رجعت:
 *      "انتهت صلاحية الجلسة — سجل دخول مرة تانية"
 *  والخامسة بس هي اللي نجحت. ونفس الحاجة على جهاز سامسونج ١١:١٤.
 *  المندوب شايف «الجلسة انتهت» وهو مسجّل دخول من دقيقة.
 *
 *  السبب: **Supabase بتدوّر الـrefresh token.** أول ما تستعمله،
 *  بيتحرق ويتولّد واحد جديد. والتطبيق بيطلق طلبات متوازية أول ما
 *  يفتح (الشاشة + تسجيل الإشعارات + الحضور). كلهم بياخدوا 401 في
 *  نفس اللحظة، وكل واحد بينده `refresh()` لوحده بنفس الـrefresh
 *  token. الأول بينجح ويحرقه — والباقي بيستعملوا توكن محروق فيفشلوا.
 *
 *  وأوحش من كده: `Session.setRefresh` كانت بتتكتب من كل واحد فيهم،
 *  فالتوكن الجديد السليم كان ممكن يتكتب فوقه توكن قديم من نداء
 *  اتأخّر — يعني الجلسة تموت بالكامل والمندوب يعيد تسجيل الدخول.
 *
 *  التلات حاجات اللي بيقفلوا ده:
 *    ١. **نداء واحد بس** (single-flight): أي حد بيطلب تجديد وفيه
 *       تجديد ماشي، بيستنى نفس الوعد بدل ما يبدأ واحد جديد.
 *    ٢. **تجديد استباقي**: بنقرا `exp` من التوكن ونجدّد قبل ما
 *       ينتهي بدقيقتين — فالـ401 مابيحصلش من الأصل.
 *    ٣. **مانكتبش فوق التوكن لو التجديد فشل** — الفشل بيسيب اللي
 *       معانا زي ما هو عشان المحاولة الجاية تلاقي حاجة تشتغل بيها.
 * ══════════════════════════════════════════════════════════════════ */

// ثواني قبل الانتهاء بنجدّد فيها استباقيًا. دقيقتين مش ثانية:
// الشبكة على تليفون ممكن تاخد ثواني، والساعة في الجهاز ممكن تكون
// مفروقة شوية عن السيرفر — والاتنين بيخلّوا هامش ضيّق يفشل.
const TOKEN_MARGIN_MS = 120000;

function tokenExpMs(t) {
  try {
    let p = String(t).split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    p += '='.repeat((4 - (p.length % 4)) % 4);
    return (JSON.parse(globalThis.atob(p)).exp || 0) * 1000;
  } catch { return 0; }   // مش مقروء → نسيبه للسلوك القديم (401 + إعادة محاولة)
}

let _refreshing = null;

async function _doRefresh() {
  const { supabaseUrl: url, supabaseKey: key, refreshToken: rt } = Session;
  if (!url || !key || !rt) return false;
  try {
    const r = await fetch(`${url}/auth/v1/token?grant_type=refresh_token`, {
      method: 'POST',
      headers: { apikey: key, 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: rt }),
    });
    const j = await r.json();
    if (!j.access_token) {
      // ⚠️ **مانمسحش التوكن هنا.** الفشل ممكن يكون شبكة واقعة أو
      // سباق — ومسح الجلسة معناه إن المندوب يتقفل بره وهو شغّال.
      // اللي بيقفله بجد هو تسجيل خروج صريح بس.
      _reportAuth('refresh-failed', j.error_description || j.error || j.msg || 'مفيش access_token');
      return false;
    }
    await Session.setToken(j.access_token);
    if (j.refresh_token) await Session.setRefresh(j.refresh_token);
    return true;
  } catch (e) {
    _reportAuth('refresh-network', String(e && e.message).slice(0, 120));
    return false;
  }
}

// نداء واحد مهما اتنده كام مرة — ده جوهر الإصلاح.
function refresh() {
  if (!_refreshing) {
    _refreshing = _doRefresh().finally(() => { _refreshing = null; });
  }
  return _refreshing;
}

// التجديد الاستباقي: لو التوكن قرّب ينتهي، نجدّد **قبل** ما نبعت.
async function ensureFreshToken() {
  const t = Session.token;
  if (!t) return;
  const exp = tokenExpMs(t);
  if (exp && exp - Date.now() > TOKEN_MARGIN_MS) return;
  await refresh();
}

// تبليغ صامت — نفس مسار `push.js`. من غيره، فشل التجديد بيفضل
// صندوق أسود زي ما كان، ومحدش هيعرف إنه رجع غير من شكوى موظف.
function _reportAuth(stage, detail) {
  try {
    // ⚠️ التوكن بيتبعت عشان السجل يعرف ده بلاغ **مين**.
    // من غيره السجل بيقول «iPhone 17 فشل ٥ مرات» ومحدش يعرف ده
    // تليفون مين — واللي حصل فعلاً إننا استنتجنا صاحبه من وقت الفشل
    // مقابل آخر ظهور للموظف. ترجيح مش دليل.
    // لو التوكن نفسه هو اللي باظ، السيرفر بيكتب البلاغ من غير اسم —
    // أحسن من إننا مانبلّغش خالص.
    const h = { 'Content-Type': 'application/json' };
    try { if (Session.token) h['Authorization'] = `Bearer ${Session.token}`; } catch {}
    fetch(`${BASE_URL}/api/_clientlog`, {
      method: 'POST',
      headers: h,
      body: JSON.stringify({
        kind: 'auth', stage, detail: String(detail ?? '').slice(0, 300),
        platform: Platform.OS, at: new Date().toISOString(),
      }),
    }).catch(() => {});
  } catch { /* المبلّغ ما يرميش */ }
}

async function req(method, path, body) {
  const opts = () => ({
    method,
    headers: authHeaders(),
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  await ensureFreshToken();
  let r = await fetch(`${BASE_URL}${path}`, opts());
  if (r.status === 401) {
    // ⚠️ 401 بكود `mfa_required` **مش جلسة منتهية** — دي جلسة صحيحة
    // ناقصها كود التحقق. تجديد التوكن مش هيصلحها (هيرجع نفس
    // المستوى)، فبنعلّم الخطأ عشان الشاشة تفتح خانة الكود.
    const peek = await r.clone().json().catch(() => null);
    if (peek && peek.code === 'mfa_required') {
      const e = new Error(peek.message || 'محتاج كود التحقق بخطوتين');
      e.code = 'mfa_required';
      throw e;
    }
    if (await refresh()) r = await fetch(`${BASE_URL}${path}`, opts());
  }
  if (r.status >= 300) {
    let msg = '';
    try { const j = await r.json(); msg = j.message || j.error || ''; } catch {}
    throw new Error(msg || `خطأ في الخادم (${r.status})`);
  }
  return r.json();
}

const get = (p) => req('GET', p);
const post = (p, b) => req('POST', p, b || {});
const patch = (p, b) => req('PATCH', p, b || {});

// ⚠️ رفع ملف (multipart) لازم headers مختلفة عن باقي النداءات —
// من غير `Content-Type` يدوي، عشان fetch يحط الـboundary بنفسه.
// لو حطينا `application/json` زي `authHeaders()` العادية، السيرفر
// بيرفض الطلب من الأول.
async function reqForm(path, formData) {
  await ensureFreshToken();
  const h = { 'X-Requested-With': 'AlSaebMobile', 'Accept': 'application/json' };
  if (Session.token) h['Authorization'] = `Bearer ${Session.token}`;
  if (Session.deviceId) h['X-Device-Id'] = Session.deviceId;
  let r = await fetch(`${BASE_URL}${path}`, { method: 'POST', headers: h, body: formData });
  if (r.status === 401 && (await refresh())) {
    if (Session.token) h['Authorization'] = `Bearer ${Session.token}`;
    r = await fetch(`${BASE_URL}${path}`, { method: 'POST', headers: h, body: formData });
  }
  if (r.status >= 300) {
    let msg = '';
    try { const j = await r.json(); msg = j.message || j.error || ''; } catch {}
    throw new Error(msg || `خطأ في الخادم (${r.status})`);
  }
  return r.json();
}

const leadEvents = new Set();
export function onLeadChange(fn) { leadEvents.add(fn); return () => leadEvents.delete(fn); }

export const Api = {
  login, loadConfig, mfaNeeded, mfaChallengeVerify,

  async me() { return (await get('/api/me')).employee || {}; },
  // ⚠️ `platform` كانت مكتوبة ثابتة `'android'` من أيام ما التطبيق
  // كان أندرويد بس. بعد ما اشتغل على iOS، أول توكن من أيفون اتسجّل
  // على إنه أندرويد — والبلاغ من نفس الجهاز كان بيقول `ios` بوضوح.
  //
  // مابيمنعش الإشعار من الوصول (التوجيه على شكل التوكن مش على العمود)،
  // بس بيخلّي أي إحصائية أو فلترة بالمنصة تكدب.
  // لغة الواجهة — السيرفر بيستخدمها في نص الإشعار
  setLanguage(lang) {
    return post('/api/me/language', { lang });
  },
  savePushToken(token) {
    return post('/api/me/push-token', { token, platform: Platform.OS });
  },

  async leads({ page = 1, perPage = 30, search = '', status = '' } = {}) {
    const q = new URLSearchParams({ page: String(page), per_page: String(perPage) });
    if (search) q.set('search', search);
    if (status) q.set('status', status);
    const j = await get(`/api/leads?${q.toString()}`);
    const d = j.data || j;
    return {
      leads: d.leads || [],
      total: d.total ?? d.count ?? null,
      hasMore: (d.leads || []).length >= perPage,
    };
  },
  createLead(name, phone, email, notes) {
    return post('/api/leads', {
      name, phone, source: 'mobile',
      ...(email ? { email } : {}), ...(notes ? { notes } : {}),
    });
  },

  // قايمة الزملاء + تحويل الليد
  async employees() {
    const j = await get('/api/employees/names');
    return j.data?.employees || j.employees || [];
  },
  transferLead(id, employeeId) { return post(`/api/leads/${id}/transfer`, { employee_id: employeeId }); },

  // التحفيز
  async leaderboard(period = 'weekly') { const j = await get(`/api/leaderboard?period=${period}`); return (j.data || j).leaderboard || (j.data || j).employees || j.leaderboard || []; },
  async badges() { const j = await get('/api/badges'); return (j.data || j).badges || []; },
  async store() { const j = await get('/api/store'); return (j.data || j).items || (j.data || j).store || []; },
  buyItem(itemId) { return post('/api/store/buy', { item_id: itemId }); },

  // تعديل بيانات العميل
  updateLead(id, body) { return patch(`/api/leads/${id}`, body); },

  async offplan() {
    const j = await get('/api/offplan');
    return j.data?.projects || j.projects || j.data || [];
  },

  async notes(id) {
    const j = await get(`/api/leads/${id}/notes`);
    return j.data?.notes || j.notes || [];
  },
  addNote(id, note) { return post(`/api/leads/${id}/notes`, { note_text: note }); },
  // ⚠️ القايمة بتفضل شايلة نسختها القديمة لحد الريفرش — فبنبلّغها
  // بعد ما السيرفر يأكّد، وهي بتحدّث الصف ده بس (من غير ما تفقد مكانها).
  async setStatus(id, status) {
    const r = await patch(`/api/leads/${id}/status`, { status });
    leadEvents.forEach((fn) => fn({ id, status }));
    return r;
  },
  // مفيش قيمة افتراضية عن قصد — الشاشة لازم تسأل المندوب.
  logCall(id, outcome) { return post('/api/actions/call', { lead_id: id, outcome }); },
  logWhatsapp(id) { return post('/api/actions/whatsapp', { lead_id: id }); },
  logMeeting(id) { return post('/api/actions/meeting', { lead_id: id }); },

  async attStatus() {
    const j = await get('/api/attendance/status');
    const d = j.data || j;
    return { ...d, isIn: d.status === 'checked_in' };
  },
  checkin(coords) { return post('/api/attendance/checkin', coords || {}); },  // { latitude, longitude, accuracy }
  checkout(coords) { return post('/api/attendance/checkout', coords || {}); },
  async attHistory(limit = 30) { const j = await get(`/api/attendance/history?limit=${limit}`); return (j.data || j).history || []; },

  // الصورة الشخصية والاسم
  updateProfile(body) { return patch('/api/me/profile', body); },
  // كلمة السر
  changePassword(newPassword) { return post('/api/auth/password/update', { new_password: newPassword }); },

  async quests(status = 'pending') {
    const j = await get(`/api/quests?status=${status}`);
    return j.quests || j.data?.quests || [];
  },
  completeQuest(id) { return post(`/api/quests/${id}/complete`); },

  async notifications(limit = 20) {
    // ⚠️ المسار بيرجّع `events` مش `notifications` — كان بيدوّر على مفتاح
    // مش موجود فيرجّع [] دايمًا، وشاشة الإشعارات في التطبيق تفضل فاضية
    // على طول رغم إن الإشعارات بتوصل كبانر. المصدر نفسه هو `activity_feed`
    // (نفس اللي بيقراه جرس الويب).
    const j = await get(`/api/my/notifications?limit=${limit}`);
    const events = j.data?.events || j.events || [];
    // شكل activity_feed: {title, message, created_at}. شاشة الإشعارات
    // بتعرض body، فبنطابق message → body عشان النص يبان.
    return events.map((e) => ({
      id: e.id, title: e.title, body: e.message, created_at: e.created_at,
    }));
  },

  async ptMy() { const j = await get('/api/partnerships/my'); return j.data || j; },
  ptAccept(id) { return post(`/api/partnerships/${id}/accept`); },
  ptReject(id) { return post(`/api/partnerships/${id}/reject`); },
  ptEnd(id) { return post(`/api/partnerships/${id}/end`); },

  // الشات الداخلي — نفس الـAPI اللي شاشة الويب بتستخدمها
  // (`/api/chat/*`)، آخر ٢٤ ساعة بس (قرار السيرفر، مش هنا).
  async chatConversations() {
    const j = await get('/api/chat/conversations');
    return (j.data || j).conversations || [];
  },
  async chatMessages(otherId) {
    const j = await get(`/api/chat/messages/${otherId}`);
    const d = j.data || j;
    return { messages: d.messages || [], peerTyping: !!d.peer_typing };
  },
  chatSend(receiverId, content) {
    return post('/api/chat/messages', { receiver_id: receiverId, content });
  },
  chatSendVoice(receiverId, fileUri, durationSec) {
    const fd = new FormData();
    fd.append('receiver_id', receiverId);
    fd.append('duration_sec', String(Math.round(durationSec || 0)));
    // @ts-ignore — شكل React Native لملف الـFormData، مش شكل الويب
    fd.append('file', { uri: fileUri, name: 'voice.m4a', type: 'audio/m4a' });
    return reqForm('/api/chat/voice', fd);
  },
};

// مفاتيح حالات الليد (الترتيب مهم) — النص بيتترجم من prefs
export const LEAD_STATUS_KEYS = [
  'new', 'contacted', 'interested', 'meeting_set',
  'negotiation', 'closed_won', 'closed_lost', 'no_answer',
];

// للتوافق مع الكود القديم (عربي افتراضي)
export const LEAD_STATUSES = {
  new: 'جديد',
  contacted: 'تم التواصل',
  interested: 'مهتم',
  meeting_set: 'موعد محدد',
  negotiation: 'تفاوض',
  closed_won: 'فاز',
  closed_lost: 'خسارة',
  no_answer: 'لم يرد',
};

export const COLORS = {
  navy: '#0D1126',
  navy2: '#1C254A',
  gold: '#D4AF37',
  bg: '#F5F6FA',
};
