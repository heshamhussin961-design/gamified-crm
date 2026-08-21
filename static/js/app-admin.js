/* ══════════════════════════════════════════════════════════════════
 *  منطق واجهة AlSaeb CRM — كان جوّه templates/admin.html
 * ══════════════════════════════════════════════════════════════════
 *
 *  الملف ده كان بلوك <script> واحد بـ٥٢٠ كيلوبايت جوّه القالب —
 *  ٥٨٪ من حجمه كله. وده كان بيتكلّف مرتين:
 *
 *    ١. الـHTML مش قابل للتخزين المؤقت، فالـ٥٢٠ ك كانوا بيتنزّلوا
 *       **من الأول في كل فتحة للصفحة**. دلوقتي عليه `?v=` مشتق من
 *       وقت التعديل، فبياخد `immutable, max-age=31536000` — يتنزّل
 *       مرة واحدة ويفضل في الكاش لحد ما يتعدّل فعلاً.
 *    ٢. القالب كان ١٥,٣٣٠ سطر، والتنقّل فيه شبه مستحيل.
 *
 *  ⚠️ الملف ده بيتحمّل **من غير** `defer` وفي نفس مكانه القديم
 *  بالظبط في القالب. ده مقصود: آخر سطر فيه `bootstrap()`، وهو
 *  بيشتغل والماركب اللي بعد نقطة التحميل لسه ماتحلّلش — زي ما كان
 *  بالظبط وهو inline. أي نقل لمكان تاني أو إضافة `defer` بيغيّر
 *  حالة الـDOM وقت التشغيل.
 *
 *  المحتوى اتنقل حرفيًا — صفر تعديل على أي سطر.
 * ══════════════════════════════════════════════════════════════════ */
// ============================================================
// CONFIG + SUPABASE
// ============================================================
var supabase, accessToken = null, currentUser = null;
const $ = (q) => document.querySelector(q);
const $$ = (q) => document.querySelectorAll(q);

// Session persistence configuration (helpers loaded from session-persist.js)
const SESSION_KEY = 'alsaeb-auth';

async function bootstrap() {
  try {
    const cfg = await fetch('/api/config').then(r => r.json());
    restoreSession(); // bring session back from cookie if localStorage was wiped
    supabase = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, {
      auth: { persistSession: true, autoRefreshToken: true, storageKey: SESSION_KEY, storage: window.localStorage }
    });

    // Auto-refresh token when it expires + keep cookie backup in sync
    supabase.auth.onAuthStateChange((event, session) => {
      if (session) {
        accessToken = session.access_token;
        backupSession();
      } else if (event === 'SIGNED_OUT') {
        clearSessionBackup();
        location.reload();
      }
    });
    const { data: { session } } = await supabase.auth.getSession();
    if (session) backupSession();
    if (session) {
      accessToken = session.access_token;
      await loadMe();
    } else {
      showLogin();
    }
  } catch (err) {
    console.error('Bootstrap error:', err);
    showLogin();
  }
}

// ============================================================
// AUTH
// ============================================================
function showLogin() {
  $('#login-view').classList.remove('hidden');
  $('#app-view').classList.add('hidden');
}
function showApp() {
  $('#login-view').classList.add('hidden');
  $('#app-view').classList.remove('hidden');
  // جولة الترحيب: **بعد** الدخول بس، وللأدمن/المدير بس. محتواها عن
  // «أقسام الإدارة» — مالوش لازمة لمندوب المبيعات، وكان بيظهر فوق
  // شاشة الدخول قبل كده ويغطّيها. دلوقتي بيتنده من هنا والدور معروف.
  try {
    const r = currentRoleRaw();
    if ((r === 'owner' || r === 'admin' || r === 'manager') && window.__startAdminOnboarding) {
      window.__startAdminOnboarding();
    }
  } catch (e) {}
}

$('#login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const email = $('#login-email').value;
  const password = $('#login-password').value;
  const errBox = $('#login-error');
  errBox.classList.add('hidden');

  try {
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) {
      errBox.textContent = error.message;
      errBox.classList.remove('hidden');
      return;
    }
    accessToken = data.session.access_token;
    await loadMe();
  } catch (err) {
    console.error('Login error:', err);
    errBox.textContent = err.message || 'حصل خطأ في الاتصال';
    errBox.classList.remove('hidden');
  }
});

$('#logout-btn').addEventListener('click', async () => {
  clearSessionBackup();
  await supabase.auth.signOut();
  accessToken = null;
  currentUser = null;
  showLogin();
});

async function loadMe() {
  try {
    const res = await api('/api/me');
    currentUser = res.employee || res.data?.employee || res;
    const emp = currentUser.employee || currentUser;
    // owner لازم يكون هنا. الباك إند بيعرفه (core.ROLE_ALIASES) بس
    // الواجهة كانت بتقارن بقايمة مكتوبة بالنص — فبتعمل signOut لأي
    // دور جديد وترمي المستخدم بره وهو مصرّح له فعلاً.
    if (!['owner', 'admin', 'manager', 'sales_agent'].includes(emp.role)) {
      toast('❌ حساب غير مصرّح له', 'error');
      clearSessionBackup();
      await supabase.auth.signOut();
      showLogin();
      return;
    }
    $('#me-name').textContent = emp.full_name || emp.email;
    $('#me-email').textContent = emp.email;
    // Update avatar initial
    const initial = (emp.full_name || emp.email || '?').charAt(0).toUpperCase();
    const avatarEl = $('#me-avatar');
    if (avatarEl) avatarEl.textContent = initial;
    // Update gamification badge in top bar
    const lvlEl = document.getElementById('topbar-level');
    const xpEl = document.getElementById('topbar-xp-value');
    if (lvlEl) lvlEl.textContent = 'Lv ' + (emp.level || 1);
    if (xpEl) xpEl.textContent = ((emp.total_xp || 0).toLocaleString()) + ' XP';
    showApp();
    try { applyRoleGating(); } catch (e) {}
    try { initPush(); } catch (e) {}
    var _h = (location.hash || '').replace('#', '').split('/')[0];
    navigate(_h && document.querySelector('[data-view="' + _h + '"]') ? _h : 'dashboard');
  } catch (err) {
    console.error(err);
    showLogin();
  }
}

// ============================================================
// تقرير الموظفين
// ============================================================
// كل الأرقام جاية من السيرفر جاهزة — الواجهة مابتحسبش حاجة.
// أي حساب هنا معناه نسخة تانية من المنطق تتعارض مع الأصل بعد شهر.

const _STAGE_UI = {
  reclaim: { c: '#ef4444', t: 'سحب الليدز الساكتة' },
  hold:    { c: '#f59e0b', t: 'وقف الليدز الجديدة' },
  warn:    { c: '#eab308', t: 'تنبيه' },
};

const _ACTION_AR = {
  call_made: 'مكالمات', whatsapp_sent: 'واتساب', meeting_booked: 'اجتماعات',
  deal_closed: 'صفقات', status_changed: 'تغيير حالة', note_added: 'ملاحظات',
  check_in: 'حضور', check_out: 'انصراف', lead_updated: 'تعديل ليد',
};

async function loadStaffReport() {
  const list = document.getElementById('staff-list');
  const sum = document.getElementById('staff-summary');
  if (!list) return;
  list.innerHTML = '<div class="text-slate-500 text-sm">بحمّل…</div>';

  let d;
  try {
    const r = await api('/api/reports/employees');
    d = r.data || r;
  } catch (e) {
    list.innerHTML = '<div class="text-red-400 text-sm">التقرير مافتحش</div>';
    return;
  }

  const t = d.target || {};
  sum.innerHTML =
    '<div style="white-space:pre-line;line-height:1.9">'
    + esc(d.summary || '').replace(/\*\*(.+?)\*\*/g, '<b>$1</b>') + '</div>'
    + `<div class="text-xs text-slate-500 mt-3 pt-3"
            style="border-top:1px solid var(--color-border)">
         الحد ${t.target}/يوم · محسوب من وسيط ${t.median_active} لـ
         ${t.active_agents} مندوب على ${t.sample_days} يوم ·
         التقييم من ${d.min_leads_to_evaluate} ليد فأكتر ·
         ${d.enforcing ? '<b style="color:#f59e0b">التنفيذ مفعّل</b>'
                       : 'عرض فقط — التنفيذ مقفول'}
       </div>`;

  list.innerHTML = (d.employees || []).map((e) => {
    const st = e.stage ? _STAGE_UI[e.stage] : null;
    const chips = Object.entries(e.breakdown || {})
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => `<span class="chip">${esc(_ACTION_AR[k] || k)}: ${v}</span>`)
      .join(' ') || '<span class="text-slate-500 text-xs">مفيش حركات</span>';
    const outs = Object.entries(e.call_outcomes || {})
      .map(([k, v]) => `${esc(k)}: ${v}`).join(' · ');

    return `
    <div class="card-v2" style="padding:16px">
      <div class="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div class="font-bold text-lg">${esc(e.name)}</div>
          <div class="text-xs text-slate-500">
            ${e.open_leads} ليد مفتوح ·
            ${e.actions_counted} حركة محسوبة (${e.per_day}/يوم)
            ${e.last_activity ? ' · آخر حركة ' + esc(String(e.last_activity).slice(0, 10)) : ''}
          </div>
        </div>
        ${st ? `<span class="chip" style="background:${st.c}22;color:${st.c};
                       border:1px solid ${st.c}55">${st.t} · ${e.days_below} يوم</span>`
             : (e.evaluated
                 ? '<span class="chip" style="background:#10b98122;color:#10b981">تمام</span>'
                 : '<span class="chip text-slate-400">مش متقيّم</span>')}
      </div>
      <div class="mt-3 flex flex-wrap gap-1">${chips}</div>
      ${outs ? `<div class="text-xs text-slate-500 mt-2">نتايج المكالمات: ${outs}</div>` : ''}

      <div class="mt-3 pt-3 text-sm" style="border-top:1px solid var(--color-border)">
        <span class="text-crm-primary font-bold">🧠 صائب:</span> ${esc(e.verdict)}
      </div>

      <div class="mt-3">
        <div class="text-xs text-slate-500 mb-2 flex items-center gap-1">
          <i class="ti ti-timeline"></i> صائب بيحكي شغله
        </div>
        <div class="card rounded-xl p-3 space-y-2 overflow-y-auto text-xs"
             style="max-height:260px">
          ${(e.timeline || []).length
            ? e.timeline.map((f) => `
                <div class="pb-2 border-b border-slate-800/60 last:border-0">
                  <div class="text-slate-300">${esc(f.text)}</div>
                  <div class="text-[10px] text-slate-600 mt-0.5">
                    ${f.at ? new Date(f.at).toLocaleString(LOC()) : ''}
                  </div>
                </div>`).join('')
            : '<div class="text-slate-500 text-center py-4">مفيش حركة في الفترة دي.</div>'}
        </div>
      </div>
    </div>`;
  }).join('') || '<div class="text-slate-500 text-sm">مفيش مندوبين نشطين</div>';
}

// ============================================================
// نتيجة المكالمة
// ============================================================
// بتتسأل بعد ما المندوب يقفل السماعة. القايمة بتيجي من السيرفر
// (/api/actions/call/outcomes) عشان تفضل نسخة واحدة — لو زوّدنا
// نتيجة في الباك إند تظهر هنا لوحدها من غير ما نعدّل الواجهة.
//
// فيه زرار «مش دلوقتي» عن قصد: لو الوحيد المخرج هو إنه يختار نتيجة،
// المندوب هيدوس أي حاجة عشان يقفل النافذة — وساعتها البيانات تبقى
// غلط بدل ما تبقى ناقصة، والغلط أوحش.

let _callOutcomesCache = null;

async function _loadCallOutcomes() {
  if (_callOutcomesCache) return _callOutcomesCache;
  const r = await api('/api/actions/call/outcomes');
  _callOutcomesCache = (r.data || r).outcomes || [];
  return _callOutcomesCache;
}

async function askCallOutcome(leadId, leadName) {
  let outcomes;
  try { outcomes = await _loadCallOutcomes(); } catch (e) { return; }

  const wrap = document.createElement('div');
  wrap.className = 'fixed inset-0 z-[9999] flex items-center justify-center';
  wrap.style.background = 'rgba(0,0,0,.6)';
  wrap.innerHTML = `
    <div class="card-v2" style="max-width:420px;width:92%;padding:20px">
      <h3 style="font-weight:700;margin-bottom:4px">📞 المكالمة خلصت؟</h3>
      <p style="opacity:.7;font-size:13px;margin-bottom:14px">${esc(leadName)}</p>
      <div id="co-btns" style="display:flex;flex-wrap:wrap;gap:8px"></div>
      <div style="margin-top:14px">
        <label style="font-size:12px;opacity:.7">متابعة يوم (اختياري)</label>
        <input id="co-follow" type="date"
               style="width:100%;padding:8px;border-radius:8px;
                      background:var(--color-surface);
                      border:1px solid var(--color-border);color:inherit" />
      </div>
      <textarea id="co-notes" rows="2" placeholder="ملاحظة سريعة (اختياري)"
        style="width:100%;margin-top:10px;padding:8px;border-radius:8px;
               background:var(--color-surface);
               border:1px solid var(--color-border);color:inherit"></textarea>
      <button id="co-skip" class="btn btn-secondary btn-sm"
              style="margin-top:12px;width:100%">مش دلوقتي</button>
    </div>`;
  document.body.appendChild(wrap);

  const close = () => wrap.remove();
  wrap.querySelector('#co-skip').onclick = close;
  wrap.onclick = (e) => { if (e.target === wrap) close(); };

  const box = wrap.querySelector('#co-btns');
  outcomes.forEach((o) => {
    const b = document.createElement('button');
    b.className = 'chip';
    b.textContent = o.label;
    b.onclick = async () => {
      b.disabled = true;
      try {
        await api('/api/actions/call', {
          method: 'POST',
          body: JSON.stringify({
            lead_id: leadId,
            outcome: o.value,
            follow_up_at: wrap.querySelector('#co-follow').value || null,
            notes: wrap.querySelector('#co-notes').value || null,
          }),
        });
        toast('اتسجّلت ✅', 'success');
        close();
        if (typeof openLeadDetail === 'function') openLeadDetail(leadId);
      } catch (err) {
        b.disabled = false;
        toast('ماتسجّلتش — جرّب تاني', 'error');
      }
    };
    box.appendChild(b);
  });
}

// ============================================================
// PUSH NOTIFICATIONS — تسجيل الجهاز
// ============================================================
// الكود ده كان في agent.html، واتمسح معاها. الباك إند
// (/api/push/subscribe) والـservice worker (static/sw.js) فضلوا
// شغّالين — بس مفيش حد بيسجّل الجهاز، فجدول push_subscriptions
// فاضي وكل إشعار في النظام بيتبعت في الفاضي من غير ما يفشل.
//
// ⚠️ مابنطلبش الإذن أول ما الصفحة تفتح. المتصفح بيحرق الطلب لو
// اترفض مرة، ومابيسألش تاني بسهولة. فبنطلبه بس لو المستخدم لسه
// ماردّش (default) — واللي رفض بيرجّعه من إعدادات المتصفح.

async function initPush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) return;
  if (Notification.permission === 'denied') return;

  const reg = await navigator.serviceWorker.register('/static/sw.js');
  await navigator.serviceWorker.ready;

  if (Notification.permission === 'default') {
    if (await Notification.requestPermission() !== 'granted') return;
  }

  // المفتاح العام بييجي من السيرفر — مش مكتوب في الواجهة
  const cfg = await (await fetch('/api/config')).json();
  const key = (cfg.data || cfg).vapid_public_key;
  if (!key) { console.warn('push: مفيش VAPID_PUBLIC_KEY'); return; }

  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: _urlB64ToUint8(key),
    });
  }
  await api('/api/push/subscribe', {
    method: 'POST',
    body: JSON.stringify({ platform: 'web', subscription: sub.toJSON() }),
  });
  console.log('push: الجهاز اتسجّل');
}

function _urlB64ToUint8(b64) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

// ============================================================
// API HELPER
// ============================================================
// جلب التوكن الحالي — من المتغيّر أو من جلسة Supabase.
async function _freshToken() {
  if (window.supabase && supabase.auth) {
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (session && session.access_token) {
        accessToken = session.access_token;
        return accessToken;
      }
    } catch (e) {}
  }
  return accessToken || null;
}

// ═══════════════════════════════════════════════════════════════
//  تجديد التوكن **قبل** ما يتبعت
// ═══════════════════════════════════════════════════════════════
//
// ⚠️ **المشكلة اللي ده اتعمل لها:** الإعداد سليم — `autoRefreshToken`
// شغّال و`onAuthStateChange` بيحدّث `accessToken`. لكن مؤقّت التجديد
// بتاع Supabase **بيقف لما التبويب يتخفي أو الجهاز ينام**. المستخدم
// اللي سايب التبويب مفتوح ساعتين بيرجع بتوكن منتهي.
//
// النتيجة في لوج السيرفر: `403 … token is expired` من Supabase، وبعدين
// ٤٠١ من فلاسك، وبعدين تجديد وإعادة محاولة. بيصلّح نفسه — بس بيهدر
// نداء شبكة كامل في كل مرة، والسيرفر بيتحمّل نداء تحقق فاشل من غير داعي.
//
// دلوقتي بنقرا `exp` من التوكن نفسه وبنجدّد لو فاضلّه أقل من دقيقة.
// الطلب مابيخرجش بتوكن ميت أصلاً.
function _tokenExpMs(t) {
  try {
    let p = t.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    p += '='.repeat((4 - p.length % 4) % 4);
    return (JSON.parse(atob(p)).exp || 0) * 1000;
  } catch (e) { return 0; }   // مش مقروء → نسيبه للسلوك القديم (401 + إعادة محاولة)
}

// ⚠️ single-flight: من غيره، ١٠ طلبات متوازية بعد رجوع التبويب
// بتطلب ١٠ تجديدات في نفس اللحظة. الكل بيستنى نفس الوعد.
let _refreshing = null;
async function _ensureFreshToken() {
  const exp = accessToken ? _tokenExpMs(accessToken) : 0;
  const needs = !accessToken || (exp && exp - Date.now() < 60000);
  if (!needs) return accessToken;
  if (!_refreshing) {
    _refreshing = (async () => {
      try {
        // `getSession` بتجدّد لوحدها لو التوكن منتهي. بننده
        // `refreshSession` بس لو رجعت بتوكن لسه قرّب — يعني المؤقّت
        // كان واقف فعلاً.
        let t = await _freshToken();
        if (t && _tokenExpMs(t) - Date.now() < 60000 && supabase?.auth?.refreshSession) {
          const { data } = await supabase.auth.refreshSession();
          if (data?.session?.access_token) { accessToken = data.session.access_token; t = accessToken; }
        }
        return t;
      } catch (e) {
        return accessToken;   // فشل التجديد → نكمّل باللي معانا، و401 هيتصرّف
      } finally { _refreshing = null; }
    })();
  }
  return _refreshing;
}

// مسارات ردّت 403 → متمنوعة لحد الوقت ده. بتتمسح مع أي تحميل للصفحة،
// فتغيير دور المستخدم بيسري بعد أول ريفريش.
const _forbiddenUntil = new Map();
const _FORBIDDEN_TTL = 5 * 60 * 1000;

async function api(path, opts = {}) {
  await _ensureFreshToken();

  // ⚠️ من غير الفحص ده، `'Bearer ' + null` بيبعت الكلمة "Bearer null"
  // حرفيًا. Supabase بترد عليها 403، والسيرفر بيرجّع 401، وboot()
  // بيفهمها إنك مش مسجّل ويرجّعك لشاشة الدخول — **وإنت داخل فعلاً**.
  // ده كان بيعمل لوب: تسجّل دخول، نداء واحد يسبق التوكن، تترمي بره.
  // الفشل بصوت واضح هنا أحسن من طلب مضمون فشله.
  if (!accessToken) {
    const err = new Error('الجلسة لسه بتتحمّل — حاول تاني');
    err.code = 'NO_SESSION';
    throw err;
  }

  // ⚠️ قاطع دورة الـ403 — عطل حقيقي اتقاس على الإنتاج.
  //
  // لوج nginx: **١٥٢ طلب في دقيقة واحدة** على `/api/admin/employees`،
  // كلهم 403، من متصفح مستخدم واحد (٩٠٤ إجمالاً). المستخدم مانيجر
  // أو مندوب، وشاشة بتعيد الرسم بتنده الدالة اللي بتجيب الموظفين في
  // كل مرة — كل مرة 403، وكل مرة تتنده تاني.
  //
  // نفس عيلة الباگ اللي فوق: الـ401 كان بيعمل لوب لحد ما اتحطّ حد.
  // الفرق إن الـ403 **مش هيتحل بإعادة المحاولة أصلاً** — الدور
  // مابيتغيّرش وسط الجلسة. فالمحاولة التانية مضمون فشلها.
  //
  // على GET بس: الرسم المتكرر هو اللي بيعمل اللوب، وطلب المستخدم
  // (POST/PATCH/DELETE) لازم يوصل ويجاوب فورًا مهما حصل.
  const _isGet = !opts.method || opts.method.toUpperCase() === 'GET';
  if (_isGet) {
    const until = _forbiddenUntil.get(path);
    if (until && Date.now() < until) {
      const err = new Error('مالكش صلاحية على ده');
      err.status = 403;
      err.suppressed = true;   // اللي بينده يقدر يفرّق بين ده وبين 403 جديد
      throw err;
    }
  }

  const send = (token) => fetch(path, {
    ...opts,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer ' + token,
      ...(opts.headers || {}),
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });

  let res = await send(accessToken);

  // 401 = التوكن باظ أو انتهى. نجدّده ونجرّب **مرة واحدة** بس.
  // من غير الحد ده بيبقى لوب لا نهائي على السيرفر.
  if (res.status === 401 && !opts._retried) {
    accessToken = null;
    const fresh = await _freshToken();
    if (fresh) res = await send(fresh);
  }

  // سجّل المنع عشان الطلب الجاي على نفس المسار مايطلعش أصلاً
  if (res.status === 403 && _isGet) _forbiddenUntil.set(path, Date.now() + _FORBIDDEN_TTL);

  const body = await res.json().catch(() => ({}));
  // raw: بنرجّع الرد كامل (message + status) مش data بس — مسار
  // إضافة الليد محتاج يعرف اتعمل ولا الرقم كان موجود خلاص.
  if (opts.raw && res.ok) { body._status = res.status; return body; }
  if (!res.ok) {
    let _m = body.message || body.error || `HTTP ${res.status}`;
    if (typeof _m !== 'string') _m = (_m && _m.message) ? _m.message : JSON.stringify(_m);
    const err = new Error(_m);
    err.status = res.status;
    throw err;
  }
  return body.data ?? body;
}

function toast(msg, type = 'ok') {
  const host = $('#toast-host');
  const el = document.createElement('div');
  el.className = 'toast px-4 py-2 rounded-lg text-sm font-medium';
  // warn = مش نجاح ومش خطأ: العملية عدّت بس النتيجة مش اللي المستخدم
  // متوقعها (زي رقم مكرر). لازم تبان مختلفة عن الأخضر وإلا هيفتكرها تمام.
  el.style.cssText = type === 'error'
    ? 'background: rgba(255,45,120,0.9); border: 1px solid rgba(255,45,120,0.5); box-shadow: 0 0 15px rgba(255,45,120,0.3); color: white;'
    : type === 'warn'
    ? 'background: rgba(255,183,3,0.95); color: #1a1a2e; font-weight: 700; box-shadow: 0 0 15px rgba(255,183,3,0.35);'
    : 'background: rgba(57,255,20,0.85); color: #050510; font-weight: 600; box-shadow: 0 0 15px rgba(57,255,20,0.3);';
  el.textContent = (typeof msg === 'string') ? msg : (msg && msg.message ? msg.message : JSON.stringify(msg));
  host.appendChild(el);
  setTimeout(() => el.remove(), type === 'warn' ? 7000 : 3500);
}

async function runAction(path, method, body) {
  try {
    await api(path, { method, body });
    toast('✅ تم بنجاح');
    if (path.includes('leaderboard')) loadLeaderboard();
  } catch (err) {
    toast(err.message, 'error');
  }
}

// ============================================================
// NAV
// ============================================================
$$('[data-nav]').forEach(btn => {
  btn.addEventListener('click', () => navigate(btn.dataset.nav));
});

// ============================================================
// [مرحلة0] الأقسام كصفحات بتابات داخلية + الأكسس بالأدوار
// ============================================================
const NAV_TABS = {
  sales:      { label:'المبيعات', tabs:[
    { v:'leads',        t:'الليدز',          i:'ti-target' },
    { v:'offers',       t:'العروض',           i:'ti-send' },
    { v:'lead-pool',    t:'أرشيف الليدز',     i:'ti-archive' },
    { v:'distribute',   t:'توزيع الليدز',    i:'ti-rocket' },
    { v:'owners',       t:'الملّاك',          i:'ti-user' },
  ]},
  realestate: { label:'العقارات', tabs:[
    { v:'listings',     t:'العقارات',         i:'ti-home' },
    { v:'offplan',      t:'المشاريع',         i:'ti-building-skyscraper' },
    { v:'developers',   t:'دليل المطورين',    i:'ti-building-community' },
    { v:'external-sales', t:'سيلز خارجي', i:'ti-user-star' },
    { v:'archive',      t:'الأرشيف',          i:'ti-archive' },
    { v:'workflow',     t:'الموافقات',       i:'ti-checklist' },
    { v:'map',          t:'الخريطة',          i:'ti-map-2' },
  ]},
  accounts:   { label:'الحسابات', tabs:[
    { v:'accounts',     t:'لوحة الحسابات',    i:'ti-report-money' },
    { v:'transactions', t:'العمليات',          i:'ti-cash' },
  ]},
  marketing:  { label:'التسويق', tabs:[
    { v:'ads',          t:'الإعلانات',        i:'ti-speakerphone' },
    { v:'projects',     t:'الحملات',          i:'ti-folder' },
  ]},
  wa:         { label:'واتساب والبوت', tabs:[
    { v:'whatsapp',     t:'واتساب (QR)',       i:'ti-brand-whatsapp' },
    { v:'integrations', t:'واتساب Business',   i:'ti-brand-whatsapp', int:'whatsapp' },
    { v:'bot-chats',    t:'محادثات البوتات',   i:'ti-messages' },
  ]},
  team:       { label:'الفريق', tabs:[
    { v:'team',         t:'الفريق',            i:'ti-users' },
    { v:'attendance',   t:'الحضور والانصراف',  i:'ti-clipboard-check' },
    { v:'leaderboard',  t:'لوحة الشرف',        i:'ti-trophy' },
    { v:'partnerships', t:'الشراكات',          i:'ti-heart-handshake' },
  ]},
  reports:    { label:'التقارير', tabs:[
    { v:'kpi',          t:'مؤشرات الأداء',     i:'ti-chart-line' },
    { v:'staff-report', t:'الموظفين',          i:'ti-user-search' },
    { v:'ai-report',    t:'تقرير AI',          i:'ti-robot' },
    { v:'agent-chat',   t:'شات الوكيل',        i:'ti-message-chatbot' },
    // للمالك وحده — `roleAllows` بيخفيها عن الأدمن عن طريق OWNER_ONLY
    { v:'activity',     t:'سجل النشاط',        i:'ti-history' },
  ]},
  settings:   { label:'الإعدادات', tabs:[
    { v:'integrations', t:'المنصّات',          i:'ti-plug', int:'propertyfinder' },
    { v:'customfields', t:'حقول مخصصة',        i:'ti-adjustments' },
    { v:'webhooks',     t:'وصلات الربط',       i:'ti-link' },
    { v:'database',     t:'قاعدة البيانات',    i:'ti-database' },
    { v:'audit',        t:'سجل الأدمن',        i:'ti-shield-check' },
  ]},
};

// أول قسم يحتوي كل view (للحالات غير المكررة)
const VIEW_SECTION = {};
Object.keys(NAV_TABS).forEach(sec => NAV_TABS[sec].tabs.forEach(t => { if (!(t.v in VIEW_SECTION)) VIEW_SECTION[t.v] = sec; }));
VIEW_SECTION['lead-detail'] = 'sales';
VIEW_SECTION['att-monthly'] = 'team';

// صلاحيات الأدوار — null = مفيش قيود (أدمن)
const ROLE_ALLOW = {
  admin: null,
  manager: new Set(['dashboard','my-account','leads','offers','lead-pool','distribute','workflow','lead-detail','listings','owners','offplan','developers','transactions','accounts','external-sales','map','ads','projects','whatsapp','integrations','bot-chats','team','attendance','att-monthly','leaderboard','partnerships','kpi','ai-report','emp-report','staff-report','agent-chat']),
  sales_agent: new Set(['dashboard','my-account','leads','offers','lead-pool','lead-detail','listings','owners','offplan','developers','transactions','external-sales','map','ads','projects','attendance','leaderboard','partnerships','agent-chat']),
};
function currentRoleRaw(){ const e = (currentUser && (currentUser.employee || currentUser)) || {}; return e.role || 'admin'; }
// owner = أدمن + صلاحيات حسّاسة زيادة. الواجهة مالهاش شاشات خاصة
// بالـowner لسه، فبنعامله كأدمن — نفس ROLE_ALIASES في core.py.
// من غير التطبيع ده كل `role === 'admin'` في الصفحة بتفشل معاه.
function currentRole(){ const r = currentRoleRaw(); return r === 'owner' ? 'admin' : r; }
// ⚠️ شاشات للمالك **وحده** — مش للأدمن.
//
// `currentRole()` بيطبّع `owner` لـ`admin` (شوف التعليق فوق)،
// و`ROLE_ALLOW.admin = null` يعني مفيش قيود. فأي شاشة تتضاف بالطريقة
// العادية الأدمن بيشوفها.
//
// سجل النشاط استثناء: حسين طلبه «يظهر لحسابي أنا بس». الأدمن بيشوف
// بيانات العملاء، لكن **مين بيراقب مين** قرار مالك النظام لوحده.
// عشان كده بنقارن بالدور **الخام** قبل التطبيع.
//
// الواجهة بتخفي بس — المنع الحقيقي في `@check_role(['owner'])` على
// المسار. الاتنين مطلوبين: من غير الإخفاء الأدمن بيشوف زرار بيرمي
// 403، ومن غير المسار الإخفاء مجرد ديكور.
const OWNER_ONLY = new Set(['activity']);
function roleAllows(view){
  if (OWNER_ONLY.has(view)) return currentRoleRaw() === 'owner';
  const s = ROLE_ALLOW[currentRole()]; return !s || s.has(view);
}
function allowedTabs(sec){ return (NAV_TABS[sec] ? NAV_TABS[sec].tabs : []).filter(t => roleAllows(t.v)); }

let _activeSection = null;
function sectionOf(name){
  if (_activeSection && NAV_TABS[_activeSection] && NAV_TABS[_activeSection].tabs.some(t => t.v === name)) return _activeSection;
  return VIEW_SECTION[name] || null;
}

// إخفاء أزرار الأقسام اللي مفيهاش أي تاب مسموح للدور الحالي
function applyRoleGating(){
  document.querySelectorAll('#main-nav [data-sec]').forEach(btn => {
    btn.classList.toggle('hidden', allowedTabs(btn.dataset.sec).length === 0);
  });
}

// فتح قسم → أول تاب مسموح بيه
function openSection(sec){
  const t = allowedTabs(sec)[0];
  if (!t) return;
  _activeSection = sec;
  if (t.int) window._intDefaultTab = t.int;
  if (t.sol) window._solDefaultTab = t.sol;
  navigate(t.v);
}
$$('[data-sec]').forEach(btn => btn.addEventListener('click', () => openSection(btn.dataset.sec)));

// رسم شريط التابات + تفعيل القسم في السايدبار
function renderSectionUI(name){
  const sec = sectionOf(name);
  _activeSection = sec;
  document.querySelectorAll('#main-nav [data-sec]').forEach(b => b.classList.toggle('active', b.dataset.sec === sec));
  const dash = document.querySelector('#main-nav [data-nav="dashboard"]');
  if (dash) dash.classList.toggle('active', name === 'dashboard');
  const strip = document.getElementById('tab-strip');
  if (!strip) return;
  const tabs = sec ? allowedTabs(sec) : [];
  if (!sec || tabs.length < 2) { strip.classList.add('hidden'); strip.innerHTML = ''; return; }
  strip.innerHTML = tabs.map(t => {
    const active = (t.v === name) && (!t.int || window._intDefaultTab === t.int) && (!t.sol || window._solDefaultTab === t.sol);
    return `<button type="button" class="tab-btn${active ? ' active' : ''}" data-go="${t.v}"${t.int ? ` data-int="${t.int}"` : ''}${t.sol ? ` data-sol="${t.sol}"` : ''}><i class="ti ${t.i}"></i><span>${t.t}</span></button>`;
  }).join('');
  if (!strip.querySelector('.tab-btn.active')) {
    const fb = strip.querySelector(`.tab-btn[data-go="${name}"]`);
    if (fb) fb.classList.add('active');
  }
  strip.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
    _activeSection = sec;
    if (b.dataset.int) window._intDefaultTab = b.dataset.int;
    if (b.dataset.sol) window._solDefaultTab = b.dataset.sol;
    navigate(b.dataset.go);
  }));
  strip.classList.remove('hidden');
}

// فتح رابط عام بأمان — `window.open('')` بيفتح `about:blank`، وفي
// تطبيق الويندوز (Electron) الرابط ده بيتسلّم لنظام التشغيل فيطلع
// دايالوج «Get an app to open this 'about' link». الرابط الفاضي
// معناه إن العرض لسه مانشرش، فالصح إننا نقول كده مش نفتح نافذة.
function openPublicUrl(url) {
  const u = (url || '').trim();
  if (!u || !/^https?:\/\//i.test(u)) {
    toast('مفيش رابط عام للعرض ده — انشره الأول', 'error');
    return;
  }
  window.open(u, '_blank');
}

// ═══════════════════════════════════════════════════════════════
//  تحميل المكتبات التقيلة عند أول حاجة فعلية
// ═══════════════════════════════════════════════════════════════
//
//  Chart.js + jsPDF + autotable + Leaflet + markercluster + draw
//  كانوا بيتحمّلوا **مقدماً في كل زيارة** — قرب ٨٠٠ كيلوبايت جافاسكربت
//  تتنزّل وتتفكّ وتتنفّذ عشان مندوب فاتح صفحة الليدز ومش هيفتح خريطة
//  ولا هيصدّر PDF.
//
//  دلوقتي كل مجموعة بتتحمّل أول مرة الشاشة اللي محتاجاها تتفتح.
//  الوعد بيتخزّن، فالتحميل بيحصل مرة واحدة بس مهما اتنده كام مرة.
//
//  ⚠️ لو ضفت شاشة جديدة بترسم رسم بياني أو خريطة، ضيفها في
//  `SCREEN_LIBS` تحت — وإلا `Chart`/`L` مش هيكونوا موجودين وقتها.
//  ⚠️ **مصدر المكتبات سيرفرك، مش CDN.**
//
//  أول نسخة من ده كانت بتحمّل من jsdelivr/unpkg/cdnjs عند الطلب، وده
//  كسّر تصدير PDF في البرنامج المكتبي: التحميل بيعلّق، ومافيش مهلة،
//  فالزر بيقفل من غير أي رسالة. تحويل ميزة شغّالة لميزة معلّقة أسوأ
//  من تحميل زيادة.
//
//  محلياً: الملفات في `static/vendor/` (٩٢٤ كيلوبايت على القرص، بس
//  مابتتحمّل غير عند أول استخدام). قِسنا السيرفر المحلي عند ٣ مللي
//  مقابل CDN غير مضمون — فده أسرع وأضمن، وشغّال لو النت واقع.
//
//  للتحديث: `npm i <pkg>` ونسخ الملف من `dist/` لـ`static/vendor/`.
const _LIB_SRC = {
  chart: { js: ['/static/vendor/chart.umd.js?v=1'] },
  // ⚠️ ده كان **الوحيد** اللي فات من التأجيل.
  //
  // Chart وjsPDF وLeaflet كلهم اتنقلوا هنا، بس `xlsx.min.js` فضل
  // وسم `<script>` عادي في آخر الصفحة — و**٨٦١ كيلوبايت**، أكبر
  // من التلاتة مجتمعين. بيتحمّل في كل فتحة للصفحة، لميزة (تصدير
  // إكسل) معظم الجلسات مابتفتحهاش.
  //
  // `exports-pro.js` بينده `ensureLib('xlsx')` قبل أول استخدام.
  xlsx: { js: ['/static/js/xlsx.min.js?v=1'] },
  pdf: {
    js: [
      '/static/vendor/jspdf.umd.min.js?v=1',
      '/static/vendor/jspdf.plugin.autotable.min.js?v=1',
    ],
  },
  leaflet: {
    css: [
      '/static/vendor/leaflet.css?v=1',
      '/static/vendor/MarkerCluster.css?v=1',
      '/static/vendor/MarkerCluster.Default.css?v=1',
      '/static/vendor/leaflet.draw.css?v=1',
    ],
    // الترتيب مهم: markercluster وdraw إضافات على leaflet نفسه.
    js: [
      '/static/vendor/leaflet.js?v=1',
      '/static/vendor/leaflet.markercluster.js?v=1',
      '/static/vendor/leaflet.draw.js?v=1',
    ],
  },
};
const _libPromises = {};

// المهلة مش رفاهية — من غيرها الطلب اللي بيعلّق (مش بيفشل) بيخلّي
// الوعد مستنّي للأبد، والزر بيقفل من غير رسالة. اللي حصل فعلاً.
const _LIB_TIMEOUT_MS = 15000;

function _loadOneScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = src;
    s.async = false;   // بيحفظ الترتيب بين السكربتات المضافة ديناميكياً
    let done = false;
    const finish = (fn, arg) => { if (!done) { done = true; clearTimeout(timer); fn(arg); } };
    const timer = setTimeout(
      () => finish(reject, new Error('انتهت المهلة عند تحميل ' + src)),
      _LIB_TIMEOUT_MS);
    s.onload = () => finish(resolve);
    s.onerror = () => finish(reject, new Error('تعذّر تحميل ' + src));
    document.head.appendChild(s);
  });
}

function ensureLib(key) {
  if (_libPromises[key]) return _libPromises[key];
  const def = _LIB_SRC[key];
  if (!def) return Promise.resolve();
  (def.css || []).forEach(href => {
    const l = document.createElement('link');
    l.rel = 'stylesheet'; l.href = href;
    document.head.appendChild(l);
  });
  // بالتسلسل — الإضافات لازم تلاقي الأساس محمّل قبلها
  let chain = Promise.resolve();
  (def.js || []).forEach(src => { chain = chain.then(() => _loadOneScript(src)); });
  (def.fallback || []).forEach(([src, needed]) => {
    chain = chain.then(() => (needed() ? _loadOneScript(src) : null));
  });
  _libPromises[key] = chain.catch(err => {
    // الفشل مايكسرش الصفحة — بس يتقال. وبنشيل الوعد المكسور عشان
    // المحاولة الجاية تحاول من جديد بدل ما تفضل فاشلة للأبد.
    delete _libPromises[key];
    console.warn('ensureLib:', key, err);
    try { toast('تعذّر تحميل مكتبة (' + key + ') — جرّب تاني', 'error'); } catch (e) {}
    throw err;
  });
  return _libPromises[key];
}

// أي شاشة محتاجة أنهي مكتبة
const SCREEN_LIBS = {
  dashboard: ['chart'],
  kpi: ['chart'],
  accounts: ['chart'],
  transactions: ['chart'],
  ads: ['chart'],
  solutions: ['chart'],
  leads: ['chart'],
  'staff-report': ['chart'],
  'ai-report': ['chart'],
  map: ['leaflet'],
  listings: ['leaflet'],
  'external-sales': ['leaflet'],
};

// ═══════════════════════════════════════════════════════════════
//  سجل التايمرات — كل polling خاص بشاشة لازم يعدّي من هنا
// ═══════════════════════════════════════════════════════════════
//
// ⚠️ **المشكلة اللي السجل ده اتعمل لها:** التايمرات كانت متعرّفة
// كل واحد لوحده، وإلغاؤها متروك لظروف. الـfeed (كل ٨ ثواني) كان
// بيتلغي **بس** لو المستخدم دوس على عنصر `[data-nav]` — يعني
// الرجوع بزرار المتصفح أو تغيير الـhash كان بيسيبه شغّال للأبد.
// و«المتصلين» (كل ٣٠ ثانية) مكانش بيتلغي خالص.
//
// النتيجة: مستخدم بيلف على ٥ شاشات بيسيب وراه ٥ لوبات شغالة مع
// بعض على نفس الصفحة، وكلها بتضرب السيرفر وهو مش شايف الشاشة أصلاً.
//
// دلوقتي `navigate()` بينضّف كل حاجة قبل ما يحمّل الشاشة الجديدة،
// والتايمر بيقف كمان لما التبويب يتخفي.
const _viewTimers = [];
function viewInterval(fn, ms) {
  const id = setInterval(fn, ms);
  _viewTimers.push(id);
  return id;
}
function clearViewTimers() {
  while (_viewTimers.length) clearInterval(_viewTimers.pop());
}
// تبويب مخفي = مفيش حد بيتفرج. بنوقف كل تايمرات الشاشة، وأول ما
// يرجع بنعيد تحميل الشاشة الحالية مرة واحدة (أدق من إننا نكمّل على
// بيانات قديمة).
document.addEventListener('visibilitychange', () => {
  if (document.hidden) clearViewTimers();
  else if (window._currentView) { try { navigate(window._currentView, true); } catch (e) {} }
});
window.addEventListener('beforeunload', clearViewTimers);

function navigate(name, fromPopState) {
  if (!roleAllows(name)) { toast('🔒 مالكش صلاحية للصفحة دي', 'error'); name = 'dashboard'; }
  // ⚠️ التنضيف قبل أي حاجة تانية. لو اتحط بعد `loader[name]()`،
  // التايمر اللي الشاشة الجديدة لسه مسجّلاه بيتمسح هو كمان.
  clearViewTimers();
  window._currentView = name;
  $$('[data-nav]').forEach(b => b.classList.toggle('active', b.dataset.nav === name));
  $$('.view').forEach(v => v.classList.toggle('hidden', v.dataset.view !== name));
  try { renderSectionUI(name); } catch (e) {}
  // إغلاق السايدبار على الموبايل بعد الاختيار
  if (window.innerWidth < 768) {
    document.getElementById('sidebar')?.classList.add('hidden');
    document.getElementById('sidebar-overlay')?.classList.add('hidden');
  }
  const loader = {
    activity: loadActivity,
    dashboard: loadDashboard,
    distribute: loadDistribute,
    leads: loadLeads,
    listings: loadListings,
    owners: loadOwners,
    'external-sales': loadExternalSales,
    offplan: loadOffplan,
    developers: loadDevelopers,
    transactions: loadTransactions,
    accounts: loadAccounts,
    offers: loadOffers,
    'lead-pool': loadLeadPool,
    'my-account': loadMyAccount,
    projects: loadProjects,
    ads: () => { loadAdCampaigns(); loadLiveAds(); },
    team: loadTeam,
    'emp-report': loadEmployeesReport,
    attendance: loadAttendanceTab,
    'att-monthly': loadMonthlyAttendance,
    partnerships: loadPartnerships,
    webhooks: loadWebhooks,
    'ai-report': loadAIReportTab,
    'agent-chat': loadAgentChat,
    'staff-report': loadStaffReport,
    leaderboard: loadLeaderboard,
    feed: loadFeed,
    audit: loadAudit,
    rotation: loadRotation,
    workflow: loadWorkflow,
    kpi: loadKPI,
    map: loadMap,
    customfields: () => loadCustomFields('lead'),
    database: loadDatabase,
    'game-events': loadGameEvents,
    whatsapp: loadWhatsapp,
    archive: loadArchive,
    'bot-chats': loadBotChats,
    'job-apps': loadJobApps,
    // SOLUTIONS — merged tabbed page
    solutions: loadSolutionsPage,
    // INTEGRATIONS — merged tabbed page
    integrations: loadIntegrationsPage,
  }[name];
  if (loader) {
    // المكتبات الأول لو الشاشة محتاجة حاجة، وبعدين الرندر. لو مافيش
    // مكتبات مطلوبة بنشتغل فوراً بنفس التصرّف القديم (متزامن).
    const need = SCREEN_LIBS[name];
    if (need && need.length) {
      Promise.all(need.map(ensureLib)).then(() => loader()).catch(() => {});
    } else {
      loader();
    }
  }
  // Push to browser history so back-button works
  if (!fromPopState) {
    try { history.pushState({ view: name }, '', '#' + name); } catch (e) {}
  }
}

// Back/forward browser navigation
window.addEventListener('popstate', (e) => {
  // Handle lead-detail deep link
  if (e.state?.view === 'lead-detail' && e.state.leadId) {
    ldCurrentId = e.state.leadId;
    $$('[data-nav]').forEach(b => b.classList.remove('active'));
    $$('.view').forEach(v => v.classList.toggle('hidden', v.dataset.view !== 'lead-detail'));
    loadLeadDetail(e.state.leadId);
    return;
  }
  const hash = location.hash.replace('#', '');
  const name = (e.state && e.state.view) || hash.split('/')[0] || 'dashboard';
  navigate(name, true);
});
window.addEventListener('langchange', () => {
  const hash = location.hash.replace('#', '') || 'dashboard';
  const name = hash.split('/')[0];
  navigate(name, true);
  try { if (typeof loadOnlineUsers === 'function') loadOnlineUsers(); } catch (e) {}
});
window.addEventListener('DOMContentLoaded', () => {
  const initial = location.hash.replace('#', '');
  // Deep-link to lead-detail: #lead-detail/{id}
  if (initial.startsWith('lead-detail/')) {
    const id = initial.slice('lead-detail/'.length);
    if (id) setTimeout(() => openLeadDetail(id), 50);
    return;
  }
  if (initial && document.querySelector(`[data-view="${initial}"]`)) {
    setTimeout(() => navigate(initial, true), 50);
  }
});

// ============================================================
// DASHBOARD
// ============================================================
const STATUS_LABELS = {
  get new() { return getLang() === 'en' ? 'New' : 'جديد'; },
  get no_answer() { return getLang() === 'en' ? 'No Answer' : 'لم يرد'; },
  get rejected() { return getLang() === 'en' ? 'Not Interested' : 'غير مهتم'; },
  get contacted() { return getLang() === 'en' ? 'Contacted' : 'تم التواصل'; },
  get interested() { return getLang() === 'en' ? 'Interested' : 'مهتم'; },
  get meeting_set() { return getLang() === 'en' ? 'Meeting Set' : 'ميتنج'; },
  get negotiation() { return getLang() === 'en' ? 'Negotiation' : 'تفاوض'; },
  get closed_won() { return getLang() === 'en' ? 'Closed Won 🏆' : 'فاز 🏆'; },
  get closed_lost() { return getLang() === 'en' ? 'Closed Lost' : 'خسارة'; },
  get hot() { return getLang() === 'en' ? 'Hot 🔥' : 'ساخن 🔥'; },
};

let dealsChart = null;
let realtimeChannel = null;

async function loadOnlineUsers() {
  try {
    const r = await api('/api/admin/online-users');
    const users = r.users || [];
    const total = r.count || 0;
    const active = r.active_count || 0;
    const isEn = getLang() === 'en';
    document.getElementById('online-count').textContent = isEn
      ? `${active} Active / ${total} Present`
      : `${active} نشط / ${total} موجود`;
    const list = document.getElementById('online-users-list');
    if (!users.length) {
      list.innerHTML = `<div style="font-size: var(--fs-xs); color: var(--color-text-dim); padding: var(--space-1) 0;">${isEn ? 'No employees online' : 'لا يوجد موظفين متصلين'}</div>`;
      return;
    }
    list.innerHTML = users.map(u => {
      const initial = (u.full_name || u.email || '?').charAt(0).toUpperCase();
      const color = u.avatar_color || '#2563EB';
      const dot = u.is_active
        ? '<span style="display:inline-block; width:6px; height:6px; background:var(--color-success); border-radius:50%; box-shadow:0 0 6px rgba(34,197,94,0.7);"></span>'
        : '<span style="display:inline-block; width:6px; height:6px; background:var(--color-warning); border-radius:50%;"></span>';
      const lockBadge = u.is_locked ? '<span>🔒</span>' : '';
      const ago = u.minutes_ago === 0
        ? (isEn ? 'now' : 'الآن')
        : (u.minutes_ago < 60
            ? `${u.minutes_ago}${isEn ? 'm' : 'د'}`
            : `${Math.floor(u.minutes_ago/60)}${isEn ? 'h' : 'س'}`);
      return `<div style="display:inline-flex; align-items:center; gap:var(--space-2); padding:4px var(--space-2); border-radius:var(--radius-full); background:var(--color-surface); border:1px solid var(--color-divider); font-size:var(--fs-xs);">
        ${dot}
        <div style="width:20px; height:20px; border-radius:50%; display:flex; align-items:center; justify-content:center; color:#fff; font-size:10px; font-weight:var(--fw-bold); background:${color};">${initial}</div>
        <span style="color:var(--color-text); font-weight:var(--fw-medium);">${esc(u.full_name || u.email || '—')}</span>
        ${lockBadge}
        <span style="color:var(--color-text-dim); font-size:10px;">· ${ago}</span>
      </div>`;
    }).join('');
  } catch (e) {
    document.getElementById('online-users-list').innerHTML = '<div class="text-xs text-slate-500">تعذر التحميل</div>';
  }
}

let _onlineUsersInterval = null;
function startOnlineUsersPolling() {
  loadOnlineUsers();
  if (_onlineUsersInterval) clearInterval(_onlineUsersInterval);
  // كان `setInterval` عادي — يعني بيفضل شغّال بعد ما تسيب الشاشة
  // للأبد. `viewInterval` بيخلّي `navigate()` يقفله.
  _onlineUsersInterval = viewInterval(loadOnlineUsers, 30000);
}

async function loadMyDashboard() {
  const host = document.querySelector('.view[data-view="dashboard"]');
  if (!host) return;
  // ⚠️ الشاشة كلها بتتمسح وتتحط مكانها سطر «جاري التحميل» — يعني
  // ارتفاع الصفحة بينهار لسطر واحد وبعدين يرجع كامل. قفزة مضمونة
  // في كل مرة المندوب يفتح الداشبورد.
  //
  // `min-height` بتمسك الطول لحد ما المحتوى الحقيقي ييجي. الرقم
  // تقريبي عن قصد — مش لازم يبقى مظبوط، لازم بس يمنع الانهيار.
  host.style.minHeight = '70vh';
  host.innerHTML = '<div class="text-slate-400 text-sm p-4">جاري التحميل...</div>';
  try {
    const d = await api('/api/me/summary');
    const me = d.me || {}, pl = d.pipeline || {};
    const labels = { new:'جديد', contacted:'تواصل', interested:'مهتم', meeting_set:'ميتنج', negotiation:'تفاوض', closed_won:'فاز', closed_lost:'خسارة', no_answer:'مردّش', rejected:'مرفوض' };
    const order = ['new','contacted','interested','meeting_set','negotiation','closed_won','closed_lost'];
    const att = d.attendance;
    const attTxt = !att ? '\u26aa لسه ماسجلتش حضور' : att.check_out ? '\u2705 سجّلت انصراف' : (att.status === 'late' ? '\u23f0 حاضر (متأخر)' : '\ud83d\udfe2 حاضر');
    host.innerHTML = `
      <div class="mb-4"><h2 class="text-xl font-bold font-heading">أهلاً ${esc(me.full_name || '')} \ud83d\udc4b</h2>
        <p class="text-sm text-slate-400">ملخّص شغلك النهاردة</p></div>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">ليدزي</div><div class="text-2xl font-bold">${d.total_leads || 0}</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">صفقاتي</div><div class="text-2xl font-bold" style="color:var(--color-success,#22c55e)">${me.total_deals || 0}</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">المستوى</div><div class="text-2xl font-bold" style="color:var(--color-primary)">Lv ${me.level || 1}</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">النقاط</div><div class="text-2xl font-bold">${(me.total_xp || 0).toLocaleString()} XP</div></div>
      </div>
      <div class="card-v2 mb-4" style="padding:16px;"><div class="font-bold mb-1">حضوري النهاردة</div><div class="text-sm">${attTxt}</div></div>
      <div class="card-v2" style="padding:16px;"><div class="font-bold mb-3">ليدزي حسب الحالة</div>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-2">
        ${order.map(s => `<div style="padding:10px;border:1px solid var(--color-divider);border-radius:8px;text-align:center;"><div class="text-lg font-bold">${pl[s] || 0}</div><div class="text-xs text-slate-400">${labels[s] || s}</div></div>`).join('')}
        </div>
      </div>`;
  } catch (err) { host.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(err.message || '')}</div>`; }
}

async function loadDashboard() {
  if (currentRole() === 'sales_agent') { loadMyDashboard(); return; }
  startOnlineUsersPolling();
  try {
    // ⚠️ النداءين كانوا بالتتابع: stats (~٥٠٠ms) → ١٢٠ سطر رسم →
    // feed (~٤٠٠ms) → رسم. يعني المستخدم بيستنى مجموع الاتنين.
    // دلوقتي الـfeed بيطلع من هنا ويتعمله await في مكانه بعدين، فبيرجع
    // في الوقت اللي الرسم شغّال فيه أصلاً.
    //
    // `.catch` هنا **مش زيادة**: من غيره لو الـfeed فشل قبل ما نوصل
    // لنقطة الـawait، المتصفح بيرمي unhandledrejection.
    const feedPromise = api('/api/feed?limit=8').catch(() => null);
    const data = await api('/api/admin/dashboard/stats');
    const pipeline = (data.pipeline || []).reduce((acc, r) => { acc[r.status] = r.count; return acc; }, {});
    const cards = Object.keys(STATUS_LABELS).map(s => `
      <div style="padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider); transition: border-color var(--t-fast);"
           ${__on('mouseover', function (event) { this.style.borderColor='var(--color-primary-ring)' })} ${__on('mouseout', function (event) { this.style.borderColor='var(--color-divider)' })}>
        <div style="font-size: 11px; color: var(--color-text-muted); margin-bottom: 4px; text-transform: uppercase; letter-spacing: 0.04em;">${STATUS_LABELS[s]}</div>
        <div style="font-size: var(--fs-2xl); font-weight: var(--fw-extrabold); color: var(--color-text); font-family: var(--font-heading); line-height: 1;">${pipeline[s] || 0}</div>
        <span class="chip status-${s}" style="margin-top: var(--space-2); display: inline-block;">${s}</span>
      </div>`).join('');
    $('#pipeline-cards').innerHTML = cards;

    // التقسيمة جنب عنوان المسار — الكل / مسحوب / أرشيف.
    // `assigned_count` و `pool_count` جايين من get_assigned_count/get_pool_count.
    const _split = $('#pipeline-split');
    if (_split) {
      const _all = Object.values(pipeline).reduce((a, b) => a + (b || 0), 0);
      const _asg = data.assigned_count, _pool = data.pool_count;
      const _cell = (lbl, val, color) =>
        `<div style="text-align:center;">
           <div style="color:var(--color-text-muted); font-size:10px; text-transform:uppercase; letter-spacing:.04em;">${lbl}</div>
           <div style="font-weight:var(--fw-bold); font-family:var(--font-heading); color:${color};">${(val ?? 0).toLocaleString()}</div>
         </div>`;
      _split.innerHTML = (_asg == null && _pool == null)
        ? _cell('الكل', _all, 'var(--color-text)')
        : _cell('الكل', _all, 'var(--color-text)')
          + _cell('مسحوب', _asg, 'var(--color-primary)')
          + _cell('أرشيف', _pool, 'var(--color-text-muted)');
    }

    renderDealsChart(data.trends || []);
    subscribeRealtime();

    const hunters = data.leaderboard_mini || [];
    $('#top-hunters').innerHTML = hunters.length ? hunters.map((h, i) => `
      <div style="display: flex; align-items: center; justify-content: space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider); transition: all var(--t-fast);"
           ${__on('mouseover', function (event) { this.style.borderColor='var(--color-primary-ring)'; this.style.background='var(--color-primary-soft)' })} ${__on('mouseout', function (event) { this.style.borderColor='var(--color-divider)'; this.style.background='var(--color-surface)' })}>
        <div style="display: flex; align-items: center; gap: var(--space-3);">
          <div style="font-size: var(--fs-xl);">${['🥇','🥈','🥉'][i] || '🎖'}</div>
          <div>
            <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(h.full_name)}</div>
            <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">Level ${h.level} · ${h.total_deals || 0} صفقة</div>
          </div>
        </div>
        <div style="color: var(--color-primary); font-weight: var(--fw-bold); font-family: var(--font-heading); font-size: var(--fs-sm);">${(h.total_xp||0).toLocaleString()} XP</div>
      </div>`).join('') : '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد بيانات بعد</div>';

    // Conversion Funnel
    const funnel = data.funnel || [];
    const funnelMax = Math.max(1, ...funnel.map(f => f.count));
    const funnelColors = { new: '#2563EB', contacted: '#38bdf8', interested: '#2563EB', meeting_set: '#3B82F6', negotiation: '#fb923c', closed_won: '#22c55e', closed_lost: '#ef4444' };
    const funnelLabels = { new: 'جديد', contacted: 'تم التواصل', interested: 'مهتم', meeting_set: 'ميتنج', negotiation: 'تفاوض', closed_won: 'فاز', closed_lost: 'خسارة' };
    $('#funnel-chart').innerHTML = funnel.map(f => {
      const pct = Math.max(3, (f.count / funnelMax) * 100);
      const color = funnelColors[f.status] || '#2563EB';
      return `<div class="flex items-center gap-3">
        <div class="w-16 text-xs text-slate-500 text-left">${funnelLabels[f.status]||f.status}</div>
        <div class="flex-1 h-6 bg-crm-surface rounded-md overflow-hidden relative">
          <div class="h-full rounded-md transition-all duration-700" style="width:${pct}%; background:${color}33; border:1px solid ${color}55"></div>
          <span class="absolute inset-0 flex items-center justify-center text-xs font-bold" style="color:${color}">${f.count}</span>
        </div>
      </div>`;
    }).join('');

    // Campaign Performance Chart
    const campaigns = data.campaigns || [];
    if (campaigns.length) {
      const cCtx = document.getElementById('campaigns-chart');
      if (window._campChart) window._campChart.destroy();
      window._campChart = new Chart(cCtx, {
        type: 'bar',
        data: {
          labels: campaigns.map(c => c.name),
          datasets: [
            { label: getLang() === 'en' ? 'Total' : 'إجمالي', data: campaigns.map(c => c.total), backgroundColor: 'rgba(37,99,235,0.5)', borderColor: '#2563EB', borderWidth: 1 },
            { label: getLang() === 'en' ? 'Deals' : 'صفقات', data: campaigns.map(c => c.won), backgroundColor: 'rgba(57,255,20,0.5)', borderColor: '#22c55e', borderWidth: 1 },
          ],
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { labels: { color: 'rgba(37,99,235,0.5)', font: { size: 11 } } } },
          scales: {
            x: { ticks: { color: 'rgba(37,99,235,0.4)', font: { size: 10 } }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: 'rgba(37,99,235,0.4)', stepSize: 1, precision: 0 }, grid: { color: 'rgba(37,99,235,0.06)' } },
          },
        },
      });
    } else {
      document.getElementById('campaigns-chart')?.parentElement && (document.getElementById('campaigns-chart').parentElement.innerHTML = '<div class="flex items-center justify-center h-full text-slate-500/40 text-sm">لا توجد حملات</div>');
    }

    // Quick Stats
    const pipeTotal = Object.values(pipeline).reduce((a, b) => a + b, 0);
    const wonCount = pipeline['closed_won'] || 0;
    const convRate = pipeTotal > 0 ? Math.round(wonCount / pipeTotal * 100) : 0;
    $('#dash-quick-stats').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">إجمالي الليدز</div>
        <div class="kpi-value" style="color: var(--color-primary);">${pipeTotal.toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">عبر كل المراحل</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">صفقات مغلقة</div>
        <div class="kpi-value" style="color: var(--color-success);">${wonCount.toLocaleString()}</div>
        <div class="kpi-delta up">🏆 صفقة ناجحة</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">معدل التحويل</div>
        <div class="kpi-value" style="color: var(--color-accent);">${convRate}<span style="font-size: var(--fs-2xl); color: var(--color-text-muted);">%</span></div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">من إجمالي الليدز</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">فريق نشط</div>
        <div class="kpi-value" style="color: var(--color-warning);">${(data.team_active ?? hunters.length).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">مندوب مبيعات نشط</div>
      </div>`;

    // Recent Feed
    try {
      const feedData = await feedPromise;   // اتبعت من أول الدالة
      if (!feedData) throw new Error('feed unavailable');
      const events = feedData.events || [];
      $('#dash-recent-feed').innerHTML = events.length ? events.map(e => `
        <div style="display: flex; align-items: flex-start; gap: var(--space-2); padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider); transition: border-color var(--t-fast);"
             ${__on('mouseover', function (event) { this.style.borderColor='var(--color-primary-ring)' })} ${__on('mouseout', function (event) { this.style.borderColor='var(--color-divider)' })}>
          <div style="font-size: var(--fs-lg); line-height: 1; padding-top: 2px;">${e.icon || '📌'}</div>
          <div style="flex: 1; min-width: 0;">
            <div style="font-size: var(--fs-sm); color: var(--color-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">${esc(e.title)}</div>
            <div style="font-size: 10px; color: var(--color-text-dim); margin-top: 2px;">${new Date(e.created_at).toLocaleString(LOC())}</div>
          </div>
        </div>`).join('') : '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أحداث</div>';
    } catch { $('#dash-recent-feed').innerHTML = '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أحداث</div>'; }

    // Activity Doughnut Chart
    renderActivityDoughnut(data.trends || []);

    // Team Radar Chart
    renderTeamRadar(hunters);

  } catch (err) {
    toast(err.message, 'error');
  }
}

function renderActivityDoughnut(trends) {
  const counts = { whatsapp_sent: 0, call_made: 0, deal_closed: 0, meeting_booked: 0, note_added: 0 };
  trends.forEach(t => { if (t.action in counts) counts[t.action]++; });
  const isEn = getLang() === 'en';
  const labels = isEn
    ? ['WhatsApp Messages', 'Calls', 'Deals', 'Meetings', 'Notes']
    : ['رسائل واتساب', 'مكالمات', 'صفقات', 'اجتماعات', 'ملاحظات'];
  const values = Object.values(counts);
  const colors = ['#22c55e', '#2563EB', '#2563EB', '#1E3A8A', '#64748b'];

  const ctx = document.getElementById('activity-doughnut');
  if (!ctx) return;
  if (window._actDoughnut) window._actDoughnut.destroy();
  window._actDoughnut = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{ data: values, backgroundColor: colors, borderColor: '#0c0f1a', borderWidth: 3 }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      cutout: '65%',
      plugins: {
        legend: {
          position: 'right',
          labels: { color: '#94a3b8', font: { size: 11 }, padding: 12, usePointStyle: true, pointStyleWidth: 10 }
        }
      }
    }
  });
}

function renderTeamRadar(hunters) {
  const ctx = document.getElementById('team-radar');
  const isEn = getLang() === 'en';
  if (!ctx || !hunters.length) {
    if (ctx) ctx.parentElement.innerHTML = `<div class="flex items-center justify-center h-full text-slate-500 text-sm">${isEn ? 'Not enough data' : 'لا توجد بيانات كافية'}</div>`;
    return;
  }
  const top = hunters.slice(0, 5);
  const labels = isEn
    ? ['XP', 'Deals', 'Messages', 'Calls', 'Level']
    : ['XP', 'صفقات', 'رسائل', 'مكالمات', 'مستوى'];
  const maxXP = Math.max(1, ...top.map(h => h.total_xp || 0));
  const maxDeals = Math.max(1, ...top.map(h => h.total_deals || 0));
  const maxMsgs = Math.max(1, ...top.map(h => h.total_messages || 0));
  const maxCalls = Math.max(1, ...top.map(h => h.total_calls || 0));
  const maxLevel = Math.max(1, ...top.map(h => h.level || 1));
  const radarColors = ['#2563EB', '#22c55e', '#2563EB', '#ef4444', '#1E3A8A'];

  if (window._teamRadar) window._teamRadar.destroy();
  window._teamRadar = new Chart(ctx, {
    type: 'radar',
    data: {
      labels,
      datasets: top.map((h, i) => ({
        label: h.full_name || 'Agent',
        data: [
          ((h.total_xp || 0) / maxXP) * 100,
          ((h.total_deals || 0) / maxDeals) * 100,
          ((h.total_messages || 0) / maxMsgs) * 100,
          ((h.total_calls || 0) / maxCalls) * 100,
          ((h.level || 1) / maxLevel) * 100
        ],
        borderColor: radarColors[i % radarColors.length],
        backgroundColor: radarColors[i % radarColors.length] + '15',
        borderWidth: 2,
        pointRadius: 3,
        pointBackgroundColor: radarColors[i % radarColors.length],
      }))
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        r: {
          angleLines: { color: 'rgba(148,163,184,0.1)' },
          grid: { color: 'rgba(148,163,184,0.1)' },
          pointLabels: { color: '#94a3b8', font: { size: 11 } },
          ticks: { display: false },
          suggestedMin: 0, suggestedMax: 100,
        }
      },
      plugins: {
        legend: {
          position: 'bottom',
          labels: { color: '#94a3b8', font: { size: 10 }, padding: 8, usePointStyle: true }
        }
      }
    }
  });
}

function renderDealsChart(trends) {
  // Bucket deals by day (last 7 days)
  const days = [];
  const counts = {};
  for (let i = 6; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    const key = d.toISOString().slice(0, 10);
    days.push(key);
    counts[key] = 0;
  }
  trends.forEach(t => {
    const key = (t.created_at || '').slice(0, 10);
    if (key in counts) counts[key] += 1;
  });
  const values = days.map(k => counts[k]);
  const labels = days.map(k => k.slice(5));

  const ctx = document.getElementById('deals-chart');
  if (dealsChart) dealsChart.destroy();
  dealsChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: getLang() === 'en' ? 'Deals' : 'صفقات',
        data: values,
        borderColor: '#2563EB',
        backgroundColor: 'rgba(37,99,235,0.08)',
        fill: true,
        tension: 0.35,
        pointRadius: 5,
        pointBackgroundColor: '#2563EB',
        pointBorderColor: '#050510',
        pointBorderWidth: 2,
        borderWidth: 2,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: { beginAtZero: true, min: 0, suggestedMax: 5, ticks: { stepSize: 1, precision: 0, color: 'rgba(37,99,235,0.4)' }, grid: { color: 'rgba(37,99,235,0.06)' } },
        x: { ticks: { color: 'rgba(37,99,235,0.4)' }, grid: { display: false } },
      },
    },
  });
}

function subscribeRealtime() {
  if (realtimeChannel) return;  // already subscribed
  try {
    realtimeChannel = supabase
      .channel('admin-feed')
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'activity_feed' },
        (payload) => {
          const ev = payload.new;
          if (ev.event_type === 'deal_closed') {
            toast(`🎉 ${esc(ev.title)}`);
            // nudge trend chart
            if (dealsChart) {
              const last = dealsChart.data.datasets[0].data;
              last[last.length - 1] = (last[last.length - 1] || 0) + 1;
              dealsChart.update('none');
            }
          } else if (ev.event_type === 'level_up') {
            toast(`⬆️ ${esc(ev.title)}`);
          }
          // refresh feed if visible, and dashboard recent feed
          const feedVisible = !document.querySelector('[data-view="feed"]').classList.contains('hidden');
          if (feedVisible) fetchFeed();
          const dashVisible = !document.querySelector('[data-view="dashboard"]').classList.contains('hidden');
          if (dashVisible) {
            api('/api/feed?limit=8').then(d => {
              const events = d.events || [];
              $('#dash-recent-feed').innerHTML = events.length ? events.map(e => `
                <div class="flex items-start gap-2 p-2 rounded-lg bg-crm-surface/30 border border-slate-700/15">
                  <div class="text-lg mt-0.5">${e.icon || '📌'}</div>
                  <div class="flex-1 min-w-0">
                    <div class="text-sm text-slate-300 truncate">${esc(e.title)}</div>
                    <div class="text-[10px] text-sky-400/30">${new Date(e.created_at).toLocaleString(LOC())}</div>
                  </div>
                </div>`).join('') : '';
            }).catch(() => {});
          }
        })
      .subscribe((status) => {
        if (status === 'SUBSCRIBED') $('#live-dot').classList.remove('hidden');
      });
  } catch (err) { console.warn('Realtime disabled:', err); }
}

// ============================================================
// DISTRIBUTE
// ============================================================
async function loadDistribute() {
  const _ps = $('#projects-search')?.value?.trim() || '';
  const _pdf = $('#projects-filter-date-from')?.value || '';
  const _pdt = $('#projects-filter-date-to')?.value || '';
  const _pqs = new URLSearchParams();
  if (_ps) _pqs.set('search', _ps);
  if (_pdf) _pqs.set('date_from', _pdf);
  if (_pdt) _pqs.set('date_to', _pdt);

  // ⚠️ الاتنين دول كانوا **بالتتابع**: `await` للحملات، وبعد ما يخلص
  // `await` للموظفين. الطلبين مالهمش أي علاقة ببعض — التاني مش
  // مستني نتيجة الأول — فكانوا بيجمعوا وقتهم على الفاضي.
  // `allSettled` مش `all`: لو واحد وقع، التاني يفضل يكمّل ويملا
  // قايمته. `all` كانت هتضيّع الاتنين بسبب واحد.
  const [projRes] = await Promise.allSettled([
    api('/api/projects' + (_pqs.toString() ? '?' + _pqs.toString() : '')),
    fillEmployeeSelect('#distr-emp', '— اختر الموظف —'),
  ]);

  if (projRes.status === 'fulfilled') {
    const projects = projRes.value.projects || [];
    $('#dist-project').innerHTML =
      '<option value="">— كل الحملات —</option>' +
      projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
  } else {
    toast(projRes.reason?.message || 'تعذّر تحميل الحملات', 'error');
  }
}

$('#dist-range-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const employee_id = $('#distr-emp').value;
  const start = parseInt($('#distr-start').value, 10);
  const end = parseInt($('#distr-end').value, 10);
  const box = $('#distr-range-result');
  if (!employee_id) { toast('اختر الموظف', 'error'); return; }
  if (!start || !end || end < start) { toast('النطاق غير صحيح', 'error'); return; }
  box.classList.remove('hidden');
  box.innerHTML = '<div class="text-slate-500">⏳ جاري التوزيع…</div>';
  try {
    const data = await api('/api/leads/assign-range', {
      method: 'POST',
      body: { employee_id, start, end, project_id: $('#dist-project').value || null },
    });
    box.innerHTML = `<div class="card rounded-lg p-4 border border-emerald-600/40 bg-emerald-900/20">
      <div class="font-bold text-emerald-300">✅ تم تخصيص ${data.assigned} ليد (من ${data.from} إلى ${data.to})</div></div>`;
    if (typeof loadLeads === 'function') loadLeads();
  } catch (err) {
    box.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
  }
});

$('#distribute-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const project_id = $('#dist-project').value || null;
  const limit = parseInt($('#dist-limit').value, 10);
  const resultBox = $('#dist-result');
  resultBox.classList.remove('hidden');
  resultBox.innerHTML = '<div class="text-slate-500">⏳ جاري التوزيع…</div>';

  try {
    const data = await api('/api/leads/bulk-assign', {
      method: 'POST',
      body: { project_id, limit },
    });
    resultBox.innerHTML = `
      <div class="card rounded-lg p-4 border border-emerald-600/40 bg-emerald-900/20">
        <div class="font-bold text-emerald-300 mb-2">✅ تم التوزيع</div>
        <pre class="text-xs text-slate-300 overflow-x-auto">${JSON.stringify(data, null, 2)}</pre>
      </div>`;
  } catch (err) {
    resultBox.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
  }
});

// ============================================================
// LEADS
// ============================================================
let leadsDebounce = null;
let leadsPage = 1;
// عدد الصفوف في الصفحة — قابل للتغيير من الواجهة ومحفوظ
let LEADS_PER_PAGE = 25;
(function(){
  try {
    const v = parseInt(localStorage.getItem('alsaeb_leads_per_page') || '25', 10);
    if ([25, 50, 100, 200].includes(v)) LEADS_PER_PAGE = v;
  } catch (e) {}
})();
function setLeadsPerPage(v){
  const n = parseInt(v, 10);
  if (![25, 50, 100, 200].includes(n)) return;
  LEADS_PER_PAGE = n;
  try { localStorage.setItem('alsaeb_leads_per_page', String(n)); } catch (e) {}
  leadsPage = 1;
  selectedLeadIds.clear();
  loadLeads();
}

$('#leads-status').addEventListener('change', () => { leadsPage = 1; loadLeads(); });
$('#leads-search').addEventListener('input', () => {
  clearTimeout(leadsDebounce);
  leadsDebounce = setTimeout(() => { leadsPage = 1; loadLeads(); }, 300);
});

function toggleAdvancedFilters() {
  const panel = $('#leads-advanced-filters');
  const btn = $('#leads-adv-toggle');
  const isHidden = panel.classList.toggle('hidden');
  btn.querySelector('span').textContent = isHidden ? '🔻' : '🔺';
  if (!isHidden) populateAdvancedFilterDropdowns();
}
/* ═══════════════════════════════════════════════════════════════
   قائمة الموظفين — مصدر واحد لكل القوائم المنسدلة.
   كان الإسناد الجماعي بينسخ خياراته من فلتر البحث المتقدم، والفلتر
   ده مابيتملّاش إلا لما تفتح "بحث متقدم" — فالقايمة كانت تطلع فاضية.
   بنستخدم /api/employees/names لأنه متاح لكل الموظفين (مش الأدمن بس).
   ═══════════════════════════════════════════════════════════════ */
let _EMP_OPTIONS = null;
async function getEmployeeOptions(force) {
  if (_EMP_OPTIONS && !force) return _EMP_OPTIONS;
  let list = [];
  try {
    const d = await api('/api/employees/names');
    list = d.employees || [];
  } catch (e) {
    // احتياطي للأدمن بس. `/api/admin/employees` محمي بـ
    // `@check_role(['admin','manager'])` — فلو نديناه للمندوب بيرجّع
    // 403 مؤكّد، وبيتكتب في الكونسول كل مرة كأنه عطلة. المندوب
    // مصدره الوحيد `/api/employees/names` فوق؛ لو فشل نسيبها فاضية.
    const r = currentRole();
    if (r === 'admin' || r === 'owner' || r === 'manager') {
      try {
        const d2 = await api('/api/admin/employees');
        list = d2.employees || [];
      } catch (e2) { list = []; }
    }
  }
  _EMP_OPTIONS = list
    .filter(m => m && m.id)
    .map(m => ({ id: m.id, name: m.full_name || m.email || m.id.slice(0, 8) }))
    .sort((a, b) => a.name.localeCompare(b.name, 'ar'));
  return _EMP_OPTIONS;
}
/** يملّي أي <select> بأسماء الموظفين. placeholder = نص الخيار الأول */
async function fillEmployeeSelect(sel, placeholder) {
  const el = (typeof sel === 'string') ? document.querySelector(sel) : sel;
  if (!el) return;
  const emps = await getEmployeeOptions();
  const cur = el.value;
  el.innerHTML = `<option value="">${placeholder || '— اختر موظف —'}</option>` +
    emps.map(m => `<option value="${m.id}">${esc(m.name)}</option>`).join('');
  if (cur) el.value = cur;
  if (!emps.length) {
    el.innerHTML = `<option value="">لا يوجد موظفين</option>`;
  }
}

async function populateAdvancedFilterDropdowns() {
  try {
    await fillEmployeeSelect('#leads-filter-employee', 'كل الموظفين');
    const empSel = $('#leads-filter-employee');
    const projSel = $('#leads-filter-project');
    if (projSel.options.length <= 1) { try { const pd = await api('/api/projects'); (pd.projects || []).forEach(p => projSel.add(new Option(p.name, p.id))); } catch (e) {} }
    const campSel = $('#leads-filter-campaign');
    if (campSel.options.length <= 1) { try { const cd = await api('/api/admin/ads'); (cd.campaigns || cd.ads || []).forEach(c => campSel.add(new Option(c.name || c.campaign_name || c.id, c.id))); } catch (e) {} }
    const devSel = $('#leads-filter-developer');
    if (devSel && devSel.options.length <= 1) { try { const dd = await api('/api/developers?slim=1'); (dd.developers || []).forEach(d => devSel.add(new Option(d.name, d.name))); } catch (e) {} }
    const offSel = $('#leads-filter-offplan');
    if (offSel && offSel.options.length <= 1) { try { const od = await api('/api/offplan'); (od.projects || []).forEach(p => offSel.add(new Option(p.name, p.id))); } catch (e) {} }
  } catch (e) {}
}
function clearAdvancedFilters() {
  ['leads-filter-employee','leads-filter-project','leads-filter-campaign','leads-filter-source','leads-filter-quality','leads-filter-developer','leads-filter-offplan','leads-filter-date-from','leads-filter-date-to','leads-filter-property-type','leads-filter-rooms','leads-filter-nationality','leads-filter-community','leads-filter-meta-form','leads-filter-budget-min','leads-filter-budget-max'].forEach(id => { const el = $('#' + id); if (el) el.value = ''; });
  selectedAgentId = ''; if (typeof renderAgentsPanel === 'function') renderAgentsPanel();
  leadsPage = 1; loadLeads();
}
['leads-filter-employee','leads-filter-project','leads-filter-campaign','leads-filter-source','leads-filter-quality','leads-filter-developer','leads-filter-offplan','leads-filter-date-from','leads-filter-date-to','leads-filter-property-type','leads-filter-rooms'].forEach(id => {
  const el = $('#' + id); if (el) el.addEventListener('change', () => { leadsPage = 1; loadLeads(); });
});
// Text/number Pixxi filters: debounce so we don't hammer the server on every keystroke
(function(){
  let _leadFilterT;
  ['leads-filter-nationality','leads-filter-community','leads-filter-meta-form','leads-filter-budget-min','leads-filter-budget-max'].forEach(id => {
    const el = $('#' + id);
    if (el) el.addEventListener('input', () => { clearTimeout(_leadFilterT); _leadFilterT = setTimeout(() => { leadsPage = 1; loadLeads(); }, 450); });
  });
})();

// Pixxi tabs: '', 'active', 'deal', 'pool'
let leadGroup = '';
function setLeadGroup(g, btn) {
  leadGroup = g;
  document.querySelectorAll('.lead-tab').forEach(t => t.classList.toggle('active', t === btn));
  leadsPage = 1; loadLeads();
}

// View mode: 'table' | 'kanban' | 'cards'
let leadsView = 'table';

// ⚠️ `loadLeads` كان بيرسم **التلات عروض** (جدول + كانبان + كروت)
// في كل تحميل، والظاهر منهم واحد بس. يعني ٣ أضعاف بناء الـDOM و٣
// أضعاف تسجيل المعالجات على الفاضي. على جهاز متوسط ده كان بيقفل
// الخيط الرئيسي ~٢.٥ ثانية في كل إعادة رسم = «تهنيجة».
// دلوقتي بنرسم الظاهر بس، والباقي بيتأجّل لحد ما المستخدم يفتحه.
let _leadsData = [];
let _leadsDrawn = '';
function visibleLeadsView() {
  // الموبايل مقفول على الكروت من الـCSS (تحت 768px) مهما كان `leadsView`
  try { if (window.matchMedia('(max-width:767px)').matches) return 'cards'; } catch (e) {}
  return leadsView;
}
function drawLeads(leads) {
  _leadsData = leads;
  const v = visibleLeadsView();
  if (v === 'cards') renderLeadsCards(leads);
  else if (v === 'kanban') renderLeadsKanban(leads);
  else renderLeadsTable(leads);
  _leadsDrawn = v;
}
// لو العرض الظاهر اتغيّر (زرار العرض أو تدوير الشاشة) نرسم اللي ناقص
function redrawLeadsIfNeeded() {
  if (_leadsDrawn && _leadsDrawn !== visibleLeadsView()) drawLeads(_leadsData);
}
window.addEventListener('resize', (function () {
  let t = null;
  return function () { clearTimeout(t); t = setTimeout(redrawLeadsIfNeeded, 200); };
})());

function setLeadsView(mode) {
  leadsView = mode;
  $('#leads-view-table-btn').classList.toggle('active', mode === 'table');
  $('#leads-view-kanban-btn').classList.toggle('active', mode === 'kanban');
  const cardsBtn = $('#leads-view-cards-btn'); if (cardsBtn) cardsBtn.classList.toggle('active', mode === 'cards');
  $('#leads-table-wrap').classList.toggle('hidden', mode !== 'table');
  $('#leads-kanban-wrap').classList.toggle('hidden', mode !== 'kanban');
  const cardsWrap = $('#leads-cards-wrap'); if (cardsWrap) cardsWrap.classList.toggle('hidden', mode !== 'cards');
  // Pagination relevant in table + cards views (both server-paginated)
  $('#leads-pagination').style.display = (mode === 'kanban') ? 'none' : '';
  redrawLeadsIfNeeded();
}

// Pixxi-style rich horizontal cards
/* ══════════════ الحالة الفاضية الموحّدة ══════════════
   أيقونات SVG جوّه الملف — مفيش طلب شبكة، وبتاخد لون الثيم من
   currentColor فبتشتغل في الفاتح والغامق من غير نسختين. */
const ES_ICONS = {
  leads:'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  campaign:'<path d="m3 11 18-5v12L3 14v-3z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
  building:'<rect width="16" height="20" x="4" y="2" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01M16 6h.01M8 10h.01M16 10h.01M8 14h.01M16 14h.01M12 6h.01M12 10h.01M12 14h.01"/>',
  team:'<path d="M18 21a8 8 0 0 0-12 0"/><circle cx="12" cy="11" r="4"/><circle cx="12" cy="12" r="10"/>',
  search:'<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="m14 8-6 6M8 8l6 6"/>',
  inbox:'<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
};

/* renderEmptyState({icon,title,desc,cta,cta2,small,muted}) → HTML
   cta = {label, emoji, onclick} أو {label, emoji, href}
   بيرجّع نص HTML عشان يتحط في innerHTML زي باقي دوال الرسم في الملف. */
function renderEmptyState(cfg) {
  cfg = cfg || {};
  const path = ES_ICONS[cfg.icon] || ES_ICONS.inbox;
  const btn = (c, cls) => {
    if (!c || !c.label) return '';
    const inner = `${c.emoji ? `<span>${c.emoji}</span>` : ''}<span>${esc(c.label)}</span>`;
    // href عشان اللينكات الخارجية، onclick عشان الأفعال جوّه الصفحة
    return c.href
      ? `<a href="${esc(c.href)}" class="btn ${cls}">${inner}</a>`
      : `<button type="button" class="btn ${cls}" ${__on('click', () => { (c.onclick || '') })}>${inner}</button>`;
  };
  return `
  <div class="es${cfg.small ? ' es-sm' : ''}">
    <div class="es-ico${cfg.muted ? ' es-muted' : ''}">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
           stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>
    </div>
    <div class="es-title">${esc(cfg.title || '')}</div>
    ${cfg.desc ? `<div class="es-desc">${esc(cfg.desc)}</div>` : ''}
    ${(cfg.cta || cfg.cta2) ? `<div class="es-actions">
      ${btn(cfg.cta, 'btn-primary')}${btn(cfg.cta2, 'btn-ghost')}
    </div>` : ''}
  </div>`;
}

/* زرار «إضافة موظف» الأصلي بينادي تعبير inline مش دالة مسمّاة.
   تكرار التعبير جوّه سترنج onclick بيحتاج هروب اقتباسات وبيتكسر بسهولة،
   فالأنضف دالة واحدة يستخدمها الاتنين. */
function openEmployeeModal() {
  document.getElementById('employee-modal')?.classList.remove('hidden');
}

/* نفس المكوّن بس جوّه صف جدول */
function emptyStateRow(colspan, cfg) {
  return `<tr><td colspan="${colspan}" style="padding:0;border:none;">${renderEmptyState(cfg)}</td></tr>`;
}

/* ⚠️ فرق مهم: «لسه مفيش داتا» غير «الفلتر مطلعش نتيجة».
   عميل عنده ٦٠٨ ليد وفلتر لحد الصفر، لو قلتله «استورد ليدزك» تبقى
   نصيحة غلط — هو محتاج يمسح الفلتر. الدالة دي بتفرّق بينهم. */
function esFiltersActive(scopeSel, skipIds) {
  const box = document.querySelector(scopeSel);
  if (!box) return false;
  const skip = skipIds || [];
  return [...box.querySelectorAll('select,input[type=text],input[type=number],input[type=date],input:not([type])')]
    .some(el => !skip.includes(el.id) && el.value && el.value !== '');
}

/* حالة الليدز الفاضية — الجدول والكروت بيستخدموا نفس الدالة عشان
   الاتنين يقولوا نفس الكلام. */
function esLeadsEmpty() {
  const filtered = esFiltersActive('#leads-toolbar');
  if (filtered) return {
    icon:'search', muted:true,
    title:'مفيش ليدز بالفلاتر دي',
    desc:'جرّب توسّع البحث أو تشيل شوية فلاتر.',
    cta:{ label:'امسح الفلاتر', emoji:'🧹', onclick:'resetLeadFilters()' },
  };
  return {
    icon:'leads',
    title:'لسه مفيش ليدز',
    desc:'الليدز هي العملاء المحتملين اللي فريقك بيشتغل عليهم. ابدأ باستيراد ملف إكسل، أو ضيف ليد بإيدك.',
    cta:{ label:'استورد ليدز من إكسل', emoji:'📤', onclick:'showLeadImportModal()' },
    cta2:{ label:'ضيف ليد', emoji:'➕', onclick:'showAddLeadModal()' },
  };
}

/* مسح الفلاتر — بيرجّع كل حاجة لأصلها وبيعيد التحميل.
   بيشتغل على العناصر الموجودة بس، فلو اتشال فلتر بعدين مش هيقع. */
function resetLeadFilters() {
  const box = document.getElementById('leads-toolbar');
  if (box) {
    box.querySelectorAll('select').forEach(s => { s.value = ''; });
    box.querySelectorAll('input[type=text],input[type=number],input[type=date],input:not([type])')
       .forEach(i => { i.value = ''; });
  }
  const s = document.getElementById('leads-search'); if (s) s.value = '';
  box?.querySelectorAll('.lead-quickchip').forEach((c, i) => c.classList.toggle('active', i === 0));
  if (typeof leadsSyncFilterDot === 'function') leadsSyncFilterDot();
  if (typeof toggleLeadsSheet === 'function') toggleLeadsSheet(false);
  if (typeof leadsPage !== 'undefined') leadsPage = 1;
  if (typeof loadLeads === 'function') loadLeads();
}

function renderLeadsCards(leads) {
  const wrap = $('#leads-cards');
  if (!wrap) return;
  if (!leads.length) {
    wrap.innerHTML = renderEmptyState(esLeadsEmpty());
    return;
  }
  const statusColors = {
    new: '#3B82F6', contacted: '#22d3ee', interested: '#2563EB', no_answer: '#a78bfa',
    meeting_set: '#2563EB', negotiation: '#fb923c', rejected: '#94a3b8',
    closed_won: '#4ade80', closed_lost: '#f87171',
  };
  const srcIcon = { facebook: '📘', instagram: '📸', google: '🔍', tiktok: '🎵', snapchat: '👻', website: '🌐', referral: '🤝', whatsapp: '💬', manual: '✍️', excel_import: '📊' };
  const _startRank = (leadsPage - 1) * LEADS_PER_PAGE;
  wrap.innerHTML = leads.map((l, _i) => {
    const rank = _startRank + _i + 1;
    const color = statusColors[l.status] || 'var(--color-primary)';
    const initial = (l.name || '?').trim().charAt(0).toUpperCase() || '؟';
    const score = l.lead_score;
    const sc = scoreColorFor(score);
    const scoreLabel = score == null ? '—' : score;
    const dateCell = l.created_at ? new Date(l.created_at).toLocaleDateString(LOC(), { year: 'numeric', month: '2-digit', day: '2-digit' }) : '';
    const src = l.source || '';
    const _t = leadTel(l.phone);
    const telHref = _t ? _t.tel : '';
    const waHref = _t ? _t.wa : '';
    const meta = [];
    if (l.projects?.name) meta.push(`<span class="lc-badge">📁 ${esc(l.projects.name)}</span>`);
    if (l.property_type) meta.push(`<span class="lc-badge">🏠 ${esc(l.property_type)}</span>`);
    if (l.bedrooms) meta.push(`<span class="lc-badge">🛏️ ${esc(String(l.bedrooms))}</span>`);
    if (l.budget) meta.push(`<span class="lc-badge">💰 ${Number(l.budget).toLocaleString()}</span>`);
    if (l.nationality) meta.push(`<span class="lc-badge">🌍 ${esc(l.nationality)}</span>`);
    if (src) meta.push(`<span class="lc-badge">${srcIcon[src] || '📥'} ${esc(src)}</span>`);
    return `
    <div class="lead-rowcard" style="--lc:${color};" ${__on('click', () => { openLeadDetail((l.id)) })}>
      <div style="flex-shrink:0;font-family:var(--font-heading);color:var(--color-text-dim);font-size:var(--fs-xs);min-width:26px;text-align:center;">${rank}</div>
      <div class="lc-avatar" style="background:${color};">${initial}</div>
      <div style="flex:1;min-width:0;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-weight:var(--fw-bold);color:var(--color-text);font-size:var(--fs-md);">${esc(l.name || '—')}</span>
          <span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status}</span>
        </div>
        <div class="lc-meta" style="margin-top:5px;">
          <span style="font-family:var(--font-mono);color:var(--color-text-muted);">${esc(l.phone || '—')}</span>
          ${meta.length ? '<span class="lc-hidemobile">·</span> ' + meta.join(' ') : ''}
        </div>
      </div>
      <div class="lc-hidemobile" style="text-align:center;flex-shrink:0;">
        <div style="font-size:10px;color:var(--color-text-dim);margin-bottom:3px;">التقييم</div>
        <span style="display:inline-block;min-width:34px;padding:3px 9px;border-radius:999px;font-weight:var(--fw-bold);font-family:var(--font-heading);color:${sc};border:1px solid ${sc};">${scoreLabel}</span>
      </div>
      <div class="lc-hidemobile" style="text-align:end;flex-shrink:0;min-width:120px;">
        <div style="font-size:var(--fs-xs);color:var(--color-text);font-weight:var(--fw-medium);">${empName(l.assigned_to)}</div>
        <div style="font-size:10px;color:var(--color-text-dim);margin-top:2px;">${dateCell}</div>
      </div>
      <div ${__on('click', (event) => { event.stopPropagation() })} style="flex-shrink:0;white-space:nowrap;display:flex;gap:6px;align-items:center;">
        ${telHref ? `<a href="tel:${telHref}" class="lc-act lc-act-tel" title="اتصال" aria-label="اتصال بـ${esc(l.name || '')}">📞</a>` : ''}
        ${telHref ? `<a href="https://wa.me/${waHref}" target="_blank" rel="noopener" class="lc-act lc-act-wa" title="واتساب" aria-label="واتساب لـ${esc(l.name || '')}">💬</a>` : ''}
        <button ${__on('click', () => { openEditLead((l.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
        <button ${__on('click', () => { openReassign((l.id)) })} class="btn btn-ghost btn-sm lc-hidemobile" title="تحويل لموظف">↪️</button>
      </div>
    </div>`;
  }).join('');
}

/* ــ تنضيف رقم الموبايل قبل ما يتحط في tel: أو wa.me ــ
   الأرقام في القاعدة جاية من استيراد إكسل ومن الپورتالز، فبتيجي بمسافات
   وشرطات و(٠٠) بدل (+). ولازم تتنضّف قبل ما تتحط في لينك.
   وبنفلتر أي حاجة مش رقم عشان ما يتحقنش حاجة في الـhref. */
function leadTel(raw){
  let s = String(raw || '').replace(/[^\d+]/g, '');
  if (s.startsWith('00')) s = '+' + s.slice(2);
  const digits = s.replace(/\D/g, '');
  return digits.length >= 7 ? { tel: s, wa: digits } : null;
}

/* ═══════════ وضع الموبايل لشاشة الليدز ═══════════
   كل ده مشروط بـ ≤767px. على الديسكتوب الدوال دي بترجع من غير ما
   تعمل حاجة، فالسلوك القديم زي ما هو بالحرف. */
function leadsIsMobile(){ return window.matchMedia('(max-width:767px)').matches; }

function toggleLeadsSheet(force){
  const open = (force === undefined) ? !document.body.classList.contains('leads-sheet-open') : !!force;
  document.body.classList.toggle('leads-sheet-open', open);
}

/* نقطة برتقالي على زرار الفلترة لو في فلتر شغّال — من غيرها المستخدم
   مش هيعرف إن في فلتر مخبّي جوّه الشيت وهيفتكر إن الداتا ناقصة. */
function leadsSyncFilterDot(){
  const btn = document.getElementById('leads-filter-btn');
  if (!btn) return;
  const box = document.getElementById('leads-toolbar');
  if (!box) return;
  const active = [...box.querySelectorAll('select, input[type=text], input[type=number], input[type=date]')]
    .some(el => el.id !== 'leads-search' && el.value && el.value !== '');
  const chip = box.querySelector('.lead-quickchip.active:not([onclick*="\'all\'"])');
  btn.classList.toggle('has-filters', active || !!chip);
}

function leadsMobileInit(){
  const sec = document.querySelector('section[data-view="leads"]');
  if (!sec || sec.dataset.mobileReady) return;

  // بننقل خانة البحث نفسها (مش نسخة) عشان كل المستمعين عليها يفضلوا شغالين
  const slot = document.getElementById('leads-search-slot');
  const search = document.getElementById('leads-search');
  if (slot && search && leadsIsMobile() && search.parentElement !== slot) {
    slot.appendChild(search);
  }
  // على الموبايل الجدول مالوش معنى — كروت افتراضياً
  if (leadsIsMobile() && typeof setLeadsView === 'function') {
    try { setLeadsView('cards'); } catch (e) {}
  }
  const box = document.getElementById('leads-toolbar');
  if (box) {
    box.addEventListener('change', leadsSyncFilterDot);
    box.addEventListener('click', () => setTimeout(leadsSyncFilterDot, 0));
  }
  // زرار الرجوع في الأندرويد يقفل الشيت بدل ما يخرج من الصفحة
  window.addEventListener('popstate', () => toggleLeadsSheet(false));
  document.addEventListener('keydown', e => { if (e.key === 'Escape') toggleLeadsSheet(false); });
  sec.dataset.mobileReady = '1';
}

document.addEventListener('DOMContentLoaded', leadsMobileInit);
if (document.readyState !== 'loading') leadsMobileInit();

function scoreColorFor(score) {
  if (score == null) return 'var(--color-text-dim)';
  if (score >= 80) return 'var(--color-success)';
  if (score >= 50) return 'var(--color-accent)';
  if (score >= 30) return 'var(--color-warning)';
  return 'var(--color-danger)';
}

let selectedLeadIds = new Set();

function updateLeadSelectionState() {
  const checkboxes = document.querySelectorAll('.lead-checkbox');
  checkboxes.forEach(cb => {
    const id = cb.getAttribute('data-id');
    if (cb.checked) {
      selectedLeadIds.add(id);
    } else {
      selectedLeadIds.delete(id);
    }
  });
  updateLeadSelectionUI();
}

function updateLeadSelectionUI() {
  const count = selectedLeadIds.size;
  const actionsDiv = document.getElementById('leads-selection-actions');
  const countSpan = document.getElementById('leads-selected-count');
  const selectAllCb = document.getElementById('leads-select-all-cb');

  if (count > 0) {
    actionsDiv.classList.remove('hidden');
    countSpan.textContent = count;
    // نملّي قايمة الموظفين أول ما شريط الإجراءات يظهر (مرة واحدة)
    const be = document.getElementById('leads-bulk-emp');
    if (be && be.options.length <= 1) fillEmployeeSelect(be, '— اختر موظف —');
  } else {
    actionsDiv.classList.add('hidden');
  }

  const checkboxes = document.querySelectorAll('.lead-checkbox');
  if (checkboxes.length > 0) {
    const allChecked = Array.from(checkboxes).every(cb => cb.checked);
    const noneChecked = Array.from(checkboxes).every(cb => !cb.checked);
    if (selectAllCb) {
      selectAllCb.checked = allChecked;
      selectAllCb.indeterminate = !allChecked && !noneChecked;
    }
  } else {
    if (selectAllCb) {
      selectAllCb.checked = false;
      selectAllCb.indeterminate = false;
    }
  }
}

function toggleSelectAllLeads() {
  const selectAllCb = document.getElementById('leads-select-all-cb');
  if (!selectAllCb) return;
  const targetState = selectAllCb.checked;

  const checkboxes = document.querySelectorAll('.lead-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = targetState;
    const id = cb.getAttribute('data-id');
    if (targetState) {
      selectedLeadIds.add(id);
    } else {
      selectedLeadIds.delete(id);
    }
  });
  updateLeadSelectionUI();
}

async function deleteLead(leadId) {
  if (!confirm('هل أنت متأكد من رغبتك في حذف هذا الليد وكل السجلات المرتبطة به؟')) return;
  try {
    await api(`/api/leads/${leadId}`, { method: 'DELETE' });
    toast('✅ تم الحذف بنجاح');
    selectedLeadIds.delete(leadId);
    loadLeads();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteSelectedLeads() {
  const count = selectedLeadIds.size;
  if (count === 0) return;
  if (!confirm(`هل أنت متأكد من رغبتك في حذف ${count} من الليدز المحددة؟`)) return;
  try {
    const ids = Array.from(selectedLeadIds);
    await api('/api/leads/delete-multiple', {
      method: 'POST',
      body: { ids }
    });
    toast(`✅ تم حذف ${count} من الليدز`);
    selectedLeadIds.clear();
    loadLeads();
  } catch (e) {
    toast(e.message, 'error');
  }
}

function leadsQuickFilter(kind, el){
  document.querySelectorAll('.lead-quickchip').forEach(c => c.classList.remove('active'));
  if (el) el.classList.add('active');
  const st = $('#leads-status'); if (st) st.value = '';
  const ql = $('#leads-filter-quality'); if (ql) ql.value = '';
  if (kind === 'hot') { if (ql) ql.value = 'hot'; }
  else if (kind !== 'all') { if (st) st.value = kind; }
  if (typeof leadsPage !== 'undefined') leadsPage = 1;
  loadLeads();
}
async function bulkAssignLeads(){
  const emp = $('#leads-bulk-emp')?.value;
  if (!emp) return toast('اختر موظف الأول', 'error');
  const ids = [...selectedLeadIds];
  if (!ids.length) return toast('محدّدش أي ليد', 'error');
  let ok = 0;
  for (const id of ids) { try { await api('/api/leads/' + id, { method: 'PATCH', body: { assigned_to: emp } }); ok++; } catch(e){} }
  toast(`✅ تم إسناد ${ok} ليد`);
  selectedLeadIds.clear(); if (typeof updateLeadSelectionState==='function') updateLeadSelectionState();
  loadLeads();
}
async function bulkStatusLeads(){
  const st = $('#leads-bulk-status')?.value;
  if (!st) return toast('اختر حالة الأول', 'error');
  const ids = [...selectedLeadIds];
  if (!ids.length) return toast('محدّدش أي ليد', 'error');
  let ok = 0;
  for (const id of ids) { try { await api('/api/leads/' + id + '/status', { method: 'PATCH', body: { status: st } }); ok++; } catch(e){} }
  toast(`✅ تم تغيير حالة ${ok} ليد`);
  selectedLeadIds.clear(); if (typeof updateLeadSelectionState==='function') updateLeadSelectionState();
  loadLeads();
}
function renderLeadsTable(leads) {
  const body = $('#leads-body');
  if (!leads.length) {
    body.innerHTML = emptyStateRow(14, esLeadsEmpty());
    return;
  }
  const _startRank = (leadsPage - 1) * LEADS_PER_PAGE;  // الأحدث = 1
  body.innerHTML = leads.map((l, _i) => {
    const score = l.lead_score;
    const color = scoreColorFor(score);
    const scoreLabel = score == null ? '—' : score;
    const nameCell = l.email
      ? `<div style="font-weight: var(--fw-semibold);">${esc(l.name || '—')}</div><div style="font-size: 11px; color: var(--color-text-dim);">${esc(l.email)}</div>`
      : `<div style="font-weight: var(--fw-medium);">${esc(l.name || '—')}</div>`;
    const isChecked = selectedLeadIds.has(l.id) ? 'checked' : '';
    const rank = _startRank + _i + 1;
    const dateCell = l.created_at
      ? new Date(l.created_at).toLocaleString(LOC(), { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
      : '—';
    const assignedAtCell = l.assigned_at
      ? new Date(l.assigned_at).toLocaleString(LOC(), { weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
      : '—';
    return `
    <tr ${__on('click', () => { openLeadDetail((l.id)) })} style="cursor: pointer;">
      <td ${__on('click', (event) => { event.stopPropagation() })}><input type="checkbox" data-id="${l.id}" class="lead-checkbox accent-amber-500 cursor-pointer" ${isChecked} ${__on('change', () => { updateLeadSelectionState() })} /></td>
      <td style="font-family: var(--font-heading); color: var(--color-text-dim); font-size: var(--fs-xs);">${rank}</td>
      <td>${nameCell}</td>
      <td style="font-family: var(--font-mono); font-size: var(--fs-xs); color: var(--color-text-muted);">${esc(l.phone || '—')}</td>
      <td style="color: var(--color-text-muted); font-size: var(--fs-sm);">${esc(l.projects?.name || '—')}</td>
      <td style="color: var(--color-text-muted); font-size: var(--fs-xs);">${l.utm_campaign || l.source_detail || l.source || '—'}</td>
      <td style="color: var(--color-text-muted); font-size: var(--fs-xs);">${l.developer || '—'}</td>
      <td><span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status}</span></td>
      <td style="text-align: center;"><span style="display:inline-block;min-width:36px;padding:3px 9px;border-radius:999px;font-weight:var(--fw-bold);font-family:var(--font-heading);color:${color};border:1px solid ${color};background:var(--color-surface);">${scoreLabel}</span></td>
      <td style="color: var(--color-text-muted); font-size: var(--fs-sm);">${empName(l.assigned_to)}</td>
      <td>${l.pinned_note ? `<span title="${esc(l.pinned_note)}" style="display:inline-block;max-width:170px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:middle;color:var(--color-text);font-size:var(--fs-xs);background:var(--color-surface);border:1px solid var(--color-divider);border-radius:6px;padding:2px 8px;">📌 ${esc(l.pinned_note)}</span>` : '<span style=\'color:var(--color-text-dim);\'>—</span>'}</td>
      <td style="color: var(--color-text-muted); font-size: var(--fs-xs); white-space: nowrap;">${dateCell}</td>
      <td style="color: ${l.assigned_at ? 'var(--color-primary, #2563EB)' : 'var(--color-text-dim)'}; font-size: var(--fs-xs); white-space: nowrap;">${assignedAtCell}</td>
      <td ${__on('click', (event) => { event.stopPropagation() })} style="white-space: nowrap;">
        <button ${__on('click', () => { openEditLead((l.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
        <button ${__on('click', () => { openReassign((l.id)) })} class="btn btn-ghost btn-sm" title="تحويل لموظف">↪️</button>
        <button ${__on('click', () => { deleteLead((l.id)) })} class="btn btn-danger-ghost btn-sm" style="padding: var(--space-1) var(--space-2);" title="حذف">🗑️</button>
      </td>
    </tr>`;
  }).join('');
}

function renderLeadsKanban(leads) {
  const wrap = $('#leads-kanban');
  const statuses = ['new', 'contacted', 'interested', 'meeting_set', 'negotiation', 'closed_won', 'closed_lost'];
  const grouped = statuses.reduce((acc, s) => { acc[s] = []; return acc; }, {});
  leads.forEach(l => { if (grouped[l.status]) grouped[l.status].push(l); });
  // Status colors aligned with .status-* chips
  const statusColors = {
    new: '#3B82F6', contacted: '#22d3ee', interested: '#2563EB',
    meeting_set: '#2563EB', negotiation: '#fb923c',
    closed_won: '#4ade80', closed_lost: '#f87171',
  };
  wrap.innerHTML = statuses.map(s => {
    const items = grouped[s];
    const color = statusColors[s];
    const cards = items.length
      ? items.map(l => {
          const score = l.lead_score;
          const sc = scoreColorFor(score);
          const scoreLabel = score == null ? '—' : score;
          return `
          <div class="kanban-card" ${__on('click', () => { openLeadDetail((l.id)) })}>
            <div style="display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); margin-bottom: var(--space-2);">
              <div style="flex: 1; min-width: 0;">
                <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${esc(l.name || '—')}</div>
                ${l.email ? `<div style="font-size: 10px; color: var(--color-text-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${esc(l.email)}</div>` : ''}
              </div>
              <div style="flex-shrink: 0; padding: 2px 8px; border-radius: var(--radius-full); background: ${sc}1a; color: ${sc}; font-size: 11px; font-weight: var(--fw-bold);">${scoreLabel}</div>
            </div>
            ${l.phone ? `<div style="font-family: var(--font-mono); font-size: var(--fs-xs); color: var(--color-text-muted); margin-bottom: var(--space-2);">${esc(l.phone)}</div>` : ''}
            ${l.projects?.name ? `<div style="font-size: 11px; color: var(--color-text-muted);">📁 ${esc(l.projects.name)}</div>` : ''}
          </div>`;
        }).join('')
      : `<div class="kanban-empty">لا يوجد ليدز</div>`;
    return `
    <div class="kanban-column">
      <div class="kanban-column-header" style="border-bottom-color: ${color}33;">
        <div class="kanban-column-title">
          <span style="width: 8px; height: 8px; background: ${color}; border-radius: 50%;"></span>
          <span>${STATUS_LABELS[s] || s}</span>
        </div>
        <span class="kanban-column-count">${items.length}</span>
      </div>
      <div class="kanban-column-body scrollbar-thin">${cards}</div>
    </div>`;
  }).join('');
}

// كاش أسماء الموظفين عشان نعرض الاسم بدل الـ ID في كل الجداول
let EMP_NAMES = null;
let _empNamesInFlight = null;
async function ensureEmpNames() {
  if (EMP_NAMES) return EMP_NAMES;
  // ⚠️ الكاش لوحده مابيمنعش الطلبات المتوازية: الكاش بيتحط **بعد**
  // الـawait، فأي نداء تاني بيجي في الوقت ده بيلاقيه لسه null ويبعت
  // طلب جديد. مشاركة نفس الوعد بتخلّي عشر نداءات = طلب واحد.
  if (_empNamesInFlight) return _empNamesInFlight;
  _empNamesInFlight = (async () => {
    try {
      // ⚠️ كان `/api/admin/employees` — وده `@check_role(['admin','manager'])`.
      //
      // `loadLeads()` بتنده الدالة دي، و`loadLeads` بتشتغل لكل مستخدم
      // بما فيهم المندوبين. النتيجة على الإنتاج: **٩٠٩ رد 403** لمندوب
      // واحد، بمعدل وصل ١٥٢ في الدقيقة. اللوج بتاعه كان كله
      // `/api/me/*` و`/api/quests` — مندوب مية في المية بيضرب في باب
      // الأدمن مية مرة في الساعة.
      //
      // `/api/employees/names` بيرجّع نفس اللي محتاجينه هنا بالظبط
      // (id + full_name) وهو `@require_auth` بس — متاح لكل الموظفين.
      // نفس السبب المكتوب فوق عند `getEmployeeOptions`.
      const r = await api('/api/employees/names');
      const map = {};
      (r.employees || []).forEach(e => { map[e.id] = e.full_name || e.email || e.id.slice(0, 8); });
      EMP_NAMES = map;
    } catch (e) { EMP_NAMES = {}; }   // الفشل بيتكاش برضه — مش هنعيد المحاولة
    finally { _empNamesInFlight = null; }
    return EMP_NAMES;
  })();
  return _empNamesInFlight;
}
function empName(id) { return id ? ((EMP_NAMES && EMP_NAMES[id]) || id.slice(0, 8)) : '—'; }

// ============================================================
// Pixxi agents side panel (صفحة الليدز)
// ============================================================
let AGENTS_PANEL = null;      // كاش قائمة الموظفين
let AGENTS_UNASSIGNED = 0;    // ليدز مش مخصّصة لحد
let selectedAgentId = '';     // '' = الكل
let _agentsPanelInFlight = null;
async function ensureAgentsPanel(force) {
  // ⚠️ الشريط ده أداة إدارية بحتة: بيعرض كل الموظفين وعدد ليدز كل
  // واحد عشان الأدمن يفلتر بيهم. المندوب لا بيشوفه ولا المفروض
  // يشوفه — ومسارَيه (`/api/admin/employees` و`.../report`) محميين
  // بـ`@check_role(['admin','manager'])`.
  //
  // بس `loadLeads()` كانت بتنده الدالة دي **قبل** أي فحص دور، فكل
  // مندوب بيفتح صفحة الليدز كان بيبعت طلبين مضمون فشلهما.
  //
  // الفحص هنا مش أمان — الأمان في الباك إند. ده بس عشان مانبعتش
  // طلب إحنا عارفين إنه هيترفض.
  if (currentRole() === 'sales_agent') return (AGENTS_PANEL = []);
  if (AGENTS_PANEL && !force) return AGENTS_PANEL;
  // نفس سبب `_empNamesInFlight`: `loadLeads()` بتنده الدالة دي، وكل
  // تغيير فلتر أو صفحة بيندهها تاني. من غير مشاركة الوعد، كل نداء
  // بيبعت طلبين (`employees` + `employees/report`) حتى لو اللي قبله
  // لسه شغّال.
  if (_agentsPanelInFlight && !force) return _agentsPanelInFlight;
  _agentsPanelInFlight = _loadAgentsPanel();
  try { return await _agentsPanelInFlight; }
  finally { _agentsPanelInFlight = null; }
}

async function _loadAgentsPanel() {
  try {
    // employees.total_leads عمود مهجور (بيفضل 0 دايماً — محدش بيحدّثه)،
    // فبناخد الأعداد الحقيقية من تقرير الموظفين اللي بيعدّ من جدول الليدز.
    const [r, rep] = await Promise.all([
      api('/api/admin/employees'),
      api('/api/admin/employees/report').catch(() => ({ report: [] })),
    ]);
    const counts = {};
    (rep.report || []).forEach(x => { counts[x.id] = x.total_leads || 0; });
    AGENTS_UNASSIGNED = rep.unassigned || 0;
    // الحسابات المقفولة مالهاش لازمة في شريط اختيار الموظفين — مش
    // هتاخد ليدز ومش بتشتغل. حساب `test` المقفول كان بيظهر هنا زي
    // أي مندوب. (`is_active === false` بالتحديد، عشان لو الخانة
    // مش موجودة في الرد مانخفيش الفريق كله.)
    AGENTS_PANEL = (r.employees || [])
      .filter(e => e.is_active !== false)
      .map(e => ({ ...e, leads_count: counts[e.id] ?? 0 }));
  } catch (e) { AGENTS_PANEL = []; }
  renderAgentsPanel();
  return AGENTS_PANEL;
}
// تحديث أرقام الموظفين شبه اللحظي.
//
// المشكلة: الأعداد كانت بتتحمّل مرة واحدة وتتكاش، فتفضل ثابتة لحد
// إعادة تحميل الصفحة — رغم إن الليدز بتتوزّع وتتنقل طول الوقت.
// الحل: نحدّثها دوريًا **وهي ظاهرة بس**. بتقف لما:
//   • التبويب مخفي (مانحمّلش السيرفر على الفاضي).
//   • الشريط مش ظاهر (مش في صفحة الليدز).
//   • المستخدم مش أدمن/مدير (المسار محمي أصلاً).
// ٥ ثواني (طلب حسين تحديث أسرع). آمن لأنه للأدمن/المدير بس وبيقف
// لما التبويب مخفي — بس كل نبضة بتعدّ الليدز لكل موظف على ١٠ آلاف
// صف، فلو الأداء اتأثّر بعدين نرجّعها أبطأ.
let _agentsPollTimer = null;
function _agentsPollTick() {
  try {
    const panel = document.getElementById('lead-agents-panel');
    if (!panel || panel.style.display === 'none' || document.hidden) return;
    const r = currentRole();
    if (r !== 'admin' && r !== 'owner' && r !== 'manager') return;
    refreshAgentCounts();   // تحديث الأرقام في مكانها — من غير رعشة
  } catch (e) { /* التحديث ما يكسرش الصفحة */ }
}

function renderAgentsPanel() {
  const panel = document.getElementById('lead-agents-panel');
  const wrap = document.getElementById('lead-agents-list');
  if (!wrap || !panel) return;
  if (!AGENTS_PANEL || !AGENTS_PANEL.length) { panel.style.display = 'none'; return; }
  panel.style.display = '';
  if (!_agentsPollTimer) _agentsPollTimer = setInterval(_agentsPollTick, 5000);
  const q = (document.getElementById('lead-agents-search')?.value || '').trim().toLowerCase();
  const list = AGENTS_PANEL.slice().sort((a, b) => (b.leads_count || 0) - (a.leads_count || 0))
    .filter(e => !q || (e.full_name || e.email || '').toLowerCase().includes(q));
  const cnt = document.getElementById('lead-agents-count'); if (cnt) cnt.textContent = AGENTS_PANEL.length + ' موظف';
  const totalAssigned = AGENTS_PANEL.reduce((s, e) => s + (e.leads_count || 0), 0);
  let html = `<div class="agent-item ${selectedAgentId === '' ? 'active' : ''}" data-agent-id="__all" ${__on('click', () => { selectAgent('') })}>
      <div class="ag-av" style="background:var(--color-primary);">∗</div>
      <div class="ag-name">👥 كل الموظفين</div>
      <div class="ag-count">${Number(totalAssigned).toLocaleString()}</div>
    </div>${AGENTS_UNASSIGNED ? `<div class="agent-item" data-agent-id="__unassigned" ${__on('click', () => { navigate('lead-pool') })} title="ليدز مش مخصّصة لحد — في أرشيف الليدز">
      <div class="ag-av" style="background:var(--color-warning);">📦</div>
      <div class="ag-name" style="color:var(--color-warning);">غير موزّعة</div>
      <div class="ag-count" style="color:var(--color-warning);border-color:var(--color-warning);">${Number(AGENTS_UNASSIGNED).toLocaleString()}</div>
    </div>` : ''}`;
  html += list.map(e => {
    const name = e.full_name || e.email || '—';
    const initial = (name.trim().charAt(0) || '؟').toUpperCase();
    const active = selectedAgentId === e.id ? 'active' : '';
    return `<div class="agent-item ${active}" data-agent-id="${esc(e.id)}" ${__on('click', () => { selectAgent((e.id)) })} title="${esc(name)}">
      <div class="ag-av" style="background:${e.avatar_color || '#D4A847'};">${esc(initial)}</div>
      <div class="ag-name">${esc(name)}</div>
      <div class="ag-count">${Number(e.leads_count || 0).toLocaleString()}</div>
    </div>`;
  }).join('');
  wrap.innerHTML = html;
}

// تحديث الأرقام **في مكانها** — من غير إعادة بناء ولا إعادة ترتيب.
//
// ⚠️ ده اللي بيمنع «رعشة» الصفحة: بدل ما نمسح الشريط ونرسمه من الأول
// كل ٥ ثواني (اللي كان بيخلّي الأرقام تنطّ والصفوف تختفي وترجع)،
// بنغيّر نص الرقم بس في كل صف موجود. الصفوف تفضل ثابتة في مكانها.
async function refreshAgentCounts() {
  if (!AGENTS_PANEL || !AGENTS_PANEL.length) return;
  let rep;
  try { rep = await api('/api/admin/employees/report'); } catch (e) { return; }
  const counts = {};
  (rep.report || []).forEach(x => { counts[x.id] = x.total_leads || 0; });
  AGENTS_UNASSIGNED = rep.unassigned || 0;
  AGENTS_PANEL.forEach(e => { e.leads_count = counts[e.id] ?? 0; });   // الكاش يفضل صح
  const wrap = document.getElementById('lead-agents-list');
  if (!wrap) return;
  const setCount = (id, val) => {
    const el = wrap.querySelector('[data-agent-id="' + id + '"] .ag-count');
    if (!el) return;
    const t = Number(val).toLocaleString();
    if (el.textContent !== t) el.textContent = t;   // نلمس الـDOM بس لو اتغيّر فعلاً
  };
  AGENTS_PANEL.forEach(e => setCount(e.id, e.leads_count));
  setCount('__all', AGENTS_PANEL.reduce((s, e) => s + (e.leads_count || 0), 0));
  setCount('__unassigned', AGENTS_UNASSIGNED);
}
function selectAgent(id) {
  selectedAgentId = id;
  const sel = document.getElementById('leads-filter-employee');
  if (sel) { try { sel.value = id; } catch (e) {} }
  renderAgentsPanel();
  leadsPage = 1; loadLeads();
}
// لو غيّر الموظف من القائمة المنسدلة المتقدمة، نظبّط تحديد البانل
(function(){
  const el = document.getElementById('leads-filter-employee');
  if (el) el.addEventListener('change', () => { selectedAgentId = el.value || ''; if (typeof renderAgentsPanel === 'function') renderAgentsPanel(); });
})();

let _mMode = 'leads', _mEmps = null, _mProjs = null;
function setMSearch(m) {
  _mMode = m;
  [['leads','msearch-btn-leads'],['emp','msearch-btn-emp'],['proj','msearch-btn-proj']].forEach(([k,id]) => {
    const b = document.getElementById(id); if (b) b.className = 'btn btn-sm ' + (k===m ? 'btn-primary' : 'btn-secondary');
  });
  const inp = document.getElementById('msearch-input');
  if (inp) inp.placeholder = m==='leads' ? '🔍 ابحث في الليدز…' : m==='emp' ? '🔍 اكتب اسم الموظف…' : '🔍 اكتب اسم المشروع…';
  const res = document.getElementById('msearch-results');
  const wrap = document.getElementById('leads-table-wrap');
  const pager = document.getElementById('leads-pager');
  if (m === 'leads') { if(res){res.classList.add('hidden');res.innerHTML='';} if(wrap) wrap.style.display=''; if(pager) pager.style.display=''; }
  else { if(res) res.classList.remove('hidden'); if(wrap) wrap.style.display='none'; if(pager) pager.style.display='none'; }
  runMSearch();
}
async function runMSearch() {
  const q = (document.getElementById('msearch-input')?.value || '').trim();
  const ql = q.toLowerCase();
  const res = document.getElementById('msearch-results');
  if (_mMode === 'leads') {
    const ls = document.getElementById('leads-search');
    if (ls) { ls.value = q; if (typeof leadsPage !== 'undefined') leadsPage = 1; loadLeads(); }
    return;
  }
  if (_mMode === 'emp') {
    if (!_mEmps) { res.innerHTML = '<div class="text-slate-500 py-3 text-center">⏳ جاري التحميل…</div>'; try { _mEmps = (await api('/api/admin/employees')).employees || []; } catch(e) { res.innerHTML = '<div class="text-crm-danger py-3">'+e.message+'</div>'; return; } }
    const list = _mEmps.filter(e => !q || ((e.full_name||'')+' '+(e.email||'')).toLowerCase().includes(ql));
    res.innerHTML = list.length ? `<div class="space-y-2">${list.map(e =>
      `<div ${__on('click', () => { openEmployeeProfile((e.id)) })} class="card rounded-xl p-3 flex items-center gap-3 cursor-pointer hover:bg-crm-surface/50">
        <div class="w-10 h-10 rounded-full flex items-center justify-center text-white font-bold" style="background:${e.avatar_color||'#2563EB'}">${esc((e.full_name||e.email||'?')[0].toUpperCase())}</div>
        <div class="flex-1 min-w-0"><div class="font-semibold text-slate-200">${esc(e.full_name||'—')}</div><div class="text-xs text-slate-500">${esc(e.email||'')} · ${esc(e.role||'agent')}</div></div>
        <div class="text-crm-primary text-sm font-bold">عرض الصفحة ←</div>
      </div>`).join('')}</div>` : '<div class="text-slate-500 text-center py-4">مفيش موظفين بالاسم ده</div>';
    return;
  }
  if (_mMode === 'proj') {
    if (!_mProjs) { res.innerHTML = '<div class="text-slate-500 py-3 text-center">⏳ جاري التحميل…</div>'; try { _mProjs = (await api('/api/projects')).projects || []; } catch(e) { res.innerHTML = '<div class="text-crm-danger py-3">'+e.message+'</div>'; return; } }
    const list = _mProjs.filter(p => !q || (p.name||'').toLowerCase().includes(ql));
    res.innerHTML = list.length ? '<div class="space-y-2">' + list.map(p =>
      `<div class="card rounded-xl p-3 flex items-center justify-between gap-3">
        <div class="font-semibold text-slate-200">🏗️ ${esc(p.name||'—')}</div>
        <div id="mproj-${p.id}" class="text-sm text-crm-primary font-bold">…</div>
      </div>`).join('') + '</div>' : '<div class="text-slate-500 text-center py-4">مفيش مشاريع بالاسم ده</div>';
    list.forEach(async p => { try { const s = await api('/api/projects/'+p.id+'/stats'); const el = document.getElementById('mproj-'+p.id); if (el) el.textContent = '📋 إجمالي الليدز: ' + (s.total_leads || 0); } catch(e) { const el = document.getElementById('mproj-'+p.id); if (el) el.textContent = '—'; } });
    return;
  }
}

function scrollLeadsTable(delta){ const el=document.getElementById('leads-table-wrap'); if(el) el.scrollLeft+=delta; }

async function loadLeads() {
  selectedLeadIds.clear();
  updateLeadSelectionUI();
  ensureLeadFormLists();
  ensureAgentsPanel();

  const status = $('#leads-status').value;
  const search = $('#leads-search').value.trim();
  { const _pp = document.getElementById('leads-per-page');
    if (_pp && _pp.value !== String(LEADS_PER_PAGE)) _pp.value = String(LEADS_PER_PAGE); }
  const qs = new URLSearchParams({ per_page: String(LEADS_PER_PAGE), page: String(leadsPage) });
  if (status) qs.set('status', status);
  if (search) qs.set('search', search);
  if (typeof leadGroup !== 'undefined' && leadGroup) qs.set('group', leadGroup);
  const advEmployee = ($('#leads-filter-employee')?.value) || ((typeof selectedAgentId !== 'undefined') ? selectedAgentId : '');
  const advProject = $('#leads-filter-project')?.value;
  const advCampaign = $('#leads-filter-campaign')?.value;
  const advSource = $('#leads-filter-source')?.value;
  const advQuality = $('#leads-filter-quality')?.value;
  const advDateFrom = $('#leads-filter-date-from')?.value;
  const advDateTo = $('#leads-filter-date-to')?.value;
  if (advEmployee) qs.set('assigned_to', advEmployee);
  if (advProject) qs.set('project_id', advProject);
  if (advCampaign) qs.set('ad_campaign_id', advCampaign);
  if (advSource) qs.set('source', advSource);
  if (advQuality) qs.set('quality', advQuality);
  if (advDateFrom) qs.set('date_from', advDateFrom);
  if (advDateTo) qs.set('date_to', advDateTo);
  const advDeveloper = $('#leads-filter-developer')?.value;
  if (advDeveloper) qs.set('developer', advDeveloper);
  const advOffplan = $('#leads-filter-offplan')?.value;
  if (advOffplan) qs.set('offplan_project_id', advOffplan);
  // Pixxi-style property filters
  const advPropType = $('#leads-filter-property-type')?.value;
  if (advPropType) qs.set('property_type', advPropType);
  const advRooms = $('#leads-filter-rooms')?.value;
  if (advRooms) qs.set('rooms', advRooms);
  const advNationality = $('#leads-filter-nationality')?.value.trim();
  if (advNationality) qs.set('nationality', advNationality);
  const advCommunity = $('#leads-filter-community')?.value.trim();
  if (advCommunity) qs.set('community', advCommunity);
  const advMetaForm = $('#leads-filter-meta-form')?.value.trim();
  if (advMetaForm) qs.set('meta_form', advMetaForm);
  const advBudgetMin = $('#leads-filter-budget-min')?.value;
  if (advBudgetMin) qs.set('budget_min', advBudgetMin);
  const advBudgetMax = $('#leads-filter-budget-max')?.value;
  if (advBudgetMax) qs.set('budget_max', advBudgetMax);

  const body = $('#leads-body');
  body.innerHTML = Array.from({length:8}).map(()=>`<tr>${Array.from({length:13}).map(()=>'<td><div class="skeleton" style="height:14px;border-radius:6px"></div></td>').join('')}</tr>`).join('');
  try {
    const [data] = await Promise.all([api('/api/leads?' + qs.toString()), ensureEmpNames()]);
    const leads = data.leads || [];

    // Pagination (numbered)
    const total = (typeof data.total === 'number') ? data.total : null;
    { const _b = document.getElementById('leads-total-badge'); if (_b) _b.textContent = '📋 إجمالي الليدز: ' + ((total != null) ? total.toLocaleString() : leads.length); }
    const hasMore = leads.length === LEADS_PER_PAGE;
    document.getElementById('leads-prev').disabled = leadsPage <= 1;
    document.getElementById('leads-next').disabled = total ? (leadsPage * LEADS_PER_PAGE >= total) : !hasMore;
    renderLeadsPager(total, hasMore);
    const from = (leadsPage - 1) * LEADS_PER_PAGE + 1;
    const to = from + leads.length - 1;
    document.getElementById('leads-info').textContent = leads.length
      ? (total ? `عرض ${from}–${to} من ${Number(total).toLocaleString()}` : `عرض ${from}–${to}`) : '';

    if (!leads.length) {
      drawLeads([]);
      document.getElementById('leads-info').textContent = leadsPage > 1 ? 'نهاية النتائج' : '';
      if (leadsPage > 1) { leadsPage--; }
      return;
    }
    drawLeads(leads);
  } catch (err) {
    body.innerHTML = `<tr><td colspan="7" style="padding: var(--space-6); text-align: center; color: var(--color-danger);">${esc(err.message)}</td></tr>`;
  }
}

// ============================================================
// Numbered pagination + lead-detail accordion helpers
// ============================================================
function gotoLeadsPage(p) { if (p && p !== leadsPage) { leadsPage = p; loadLeads(); } }

function _leadsPageBtn(p) {
  const active = p === leadsPage;
  return `<button ${__on('click', () => { gotoLeadsPage((p)) })} class="btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}" style="min-width: 38px;">${p}</button>`;
}

function renderLeadsPager(total, hasMore) {
  const wrap = document.getElementById('leads-pages');
  if (!wrap) return;
  let totalPages = (total && total > 0)
    ? Math.max(1, Math.ceil(total / LEADS_PER_PAGE))
    : leadsPage + (hasMore ? 1 : 0);
  const cur = leadsPage;
  let start = Math.max(1, cur - 2), end = Math.min(totalPages, cur + 2);
  if (end - start < 4) { start = Math.max(1, end - 4); end = Math.min(totalPages, start + 4); }
  const dots = '<span style="color: var(--color-text-dim); padding: 0 4px;">…</span>';
  let html = '';
  if (start > 1) { html += _leadsPageBtn(1) + (start > 2 ? dots : ''); }
  for (let p = start; p <= end; p++) html += _leadsPageBtn(p);
  if (end < totalPages) { html += (end < totalPages - 1 ? dots : '') + _leadsPageBtn(totalPages); }
  wrap.innerHTML = html;
}

function showLdTab(btn, panelId) {
  const card = btn.closest('.card-v2');
  if (!card) return;
  card.querySelectorAll('.ld-panel').forEach(p => { p.style.display = (p.id === panelId) ? 'block' : 'none'; });
  card.querySelectorAll('.ld-tab').forEach(t => t.classList.toggle('active', t === btn));
}

// مين فتح العميل ده وإمتى.
// ⚠️ الفتحة **مش متابعة**. النص تحت بيقول كده صراحةً عشان الرقم
// مايتقريش غلط: «٣ ناس فتحوه» مش معناها إن حد كلّمه.
function renderLeadViews(views) {
  const wrap = document.getElementById('ld-views');
  if (!wrap) return;
  if (!views || !views.length) {
    wrap.innerHTML = '<div style="color: var(--color-text-dim); font-size: var(--fs-sm);">🔒 لسه محدش فتح العميل ده.</div>';
    return;
  }
  wrap.innerHTML = '<div class="space-y-2">' + views.map(v => {
    const when = v.at ? new Date(v.at).toLocaleString(LOC()) : '—';
    return `<div style="display:flex; align-items:center; justify-content:space-between; gap:var(--space-3); padding:var(--space-3); border-radius:var(--radius-md); background:var(--color-bg); border:1px solid var(--color-divider);">
      <div style="display:flex; align-items:center; gap:var(--space-3); min-width:0;">
        <div class="avatar" style="width:34px;height:34px;font-size:var(--fs-sm);">${esc((v.name||'?').charAt(0))}</div>
        <div style="min-width:0;">
          <div style="font-weight:var(--fw-semibold); color:var(--color-text); font-size:var(--fs-sm);">${esc(v.name || '—')}</div>
          <div style="font-size:var(--fs-xs); color:var(--color-text-muted);">🕐 ${esc(when)}</div>
        </div>
      </div>
      ${v.times > 1 ? `<span class="badge badge-muted" style="font-size:var(--fs-xs); flex-shrink:0;">${v.times}×</span>` : ''}
    </div>`;
  }).join('') + '</div>'
    + '<div style="font-size:var(--fs-xs); color:var(--color-text-dim); margin-top:var(--space-2);">الفتح مش متابعة — ده بيقول مين شاف العميل بس.</div>';
}

function renderLeadHandlers(handlers) {
  const wrap = document.getElementById('ld-handlers');
  if (!wrap) return;
  if (!handlers.length) {
    wrap.innerHTML = '<div style="color: var(--color-text-dim); font-size: var(--fs-sm);">لسه محدش اتحوّل له العميل.</div>';
    return;
  }
  const statusLabel = {
    pending: '⏳ مستني', acknowledged: '✅ مستلم', closed: '🏁 مقفول',
    assigned: '📌 مسند', escalated_management: '🚨 تصعيد إدارة',
  };
  const viaColor = { 'تحويل': '#60a5fa', 'مسند': '#2563EB', 'تواصل': '#34d399' };
  wrap.innerHTML = '<div class="space-y-2">' + handlers.map(h => {
    const when = h.at ? new Date(h.at).toLocaleString(LOC()) : '';
    const col = viaColor[h.via] || 'var(--color-text-muted)';
    return `<div style="display:flex; align-items:center; justify-content:space-between; gap:var(--space-3); padding:var(--space-3); border-radius:var(--radius-md); background:var(--color-bg); border:1px solid var(--color-divider);">
      <div style="display:flex; align-items:center; gap:var(--space-3); min-width:0;">
        <div class="avatar" style="width:34px;height:34px;font-size:var(--fs-sm);">${esc((h.name||'?').charAt(0))}</div>
        <div style="min-width:0;">
          <div style="font-weight:var(--fw-semibold); color:var(--color-text); font-size:var(--fs-sm);">${esc(h.name || '—')}</div>
          <div style="font-size:var(--fs-xs); color:var(--color-text-muted);">${h.role || ''}${when ? ' · ' + when : ''}</div>
        </div>
      </div>
      <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
        ${h.status ? `<span class="badge badge-muted" style="font-size:var(--fs-xs);">${statusLabel[h.status] || h.status}</span>` : ''}
        <span style="font-size:var(--fs-xs); color:${col}; border:1px solid ${col}55; border-radius:999px; padding:2px 8px;">${h.via}</span>
      </div>
    </div>`;
  }).join('') + '</div>';
}

// ============================================================
// LEAD DETAIL (accordion profile view)
// ============================================================
let ldCurrentId = null;

function openLeadDetail(id) {
  if (!id) return;
  ldCurrentId = id;
  // Clear sidebar active state (lead-detail is not in sidebar)
  $$('[data-nav]').forEach(b => b.classList.remove('active'));
  // Show only the lead-detail view
  $$('.view').forEach(v => v.classList.toggle('hidden', v.dataset.view !== 'lead-detail'));
  try { history.pushState({ view: 'lead-detail', leadId: id }, '', '#lead-detail/' + id); } catch (e) {}
  // Close mobile sidebar
  if (window.innerWidth < 768) {
    document.getElementById('sidebar')?.classList.add('hidden');
    document.getElementById('sidebar-overlay')?.classList.add('hidden');
  }
  loadLeadDetail(id);
}

async function loadLeadDetail(id) {
  // Reset to loading state
  $('#ld-title').textContent = '...';
  $('#ld-subtitle').textContent = 'جاري التحميل...';
  $('#ld-timeline').innerHTML = '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">جاري التحميل...</div>';
  $('#ld-note-input').value = '';

  try {
    const data = await api('/api/leads/' + id);
    const lead = data.lead || {};
    const actions = data.actions || [];
    const messages = data.messages || [];
    const notes = data.notes || [];

    // 📋 اعرض الملاحظات تحت صندوق الإضافة مباشرةً
    const notesCountEl = $('#ld-notes-count');
    if (notesCountEl) notesCountEl.textContent = notes.length;
    const notesListEl = $('#ld-notes-list');
    if (notesListEl) {
      notesListEl.innerHTML = notes.length ? notes.map(n => `
        <div style="background: var(--color-surface); border: 1px solid var(--color-divider); border-radius: 8px; padding: var(--space-3);">
          <div class="flex items-start justify-between" style="gap: var(--space-2);">
            <div data-note-text="${n.id}" style="white-space: pre-wrap; color: var(--color-text); font-size: var(--fs-sm); flex: 1;">${n.is_pinned ? '📌 ' : ''}${esc(n.note_text || '')}</div>
            <div class="flex items-center" style="gap: 4px; flex-shrink: 0;">
              <button ${__on('click', () => { togglePinNote((n.id), (n.is_pinned ? 'true':'false')) })} title="${n.is_pinned ? 'إلغاء التثبيت':'تثبيت'}" style="background:none; border:none; cursor:pointer; font-size: var(--fs-sm); ${n.is_pinned ? '' : 'opacity:0.35;'}">📌</button>
              <button ${__on('click', function (event) { editLeadNote((n.id), this) })} title="تعديل" style="background:none; border:none; cursor:pointer; font-size: var(--fs-sm);">✏️</button>
              <button ${__on('click', () => { deleteLeadNote((n.id)) })} title="مسح" style="background:none; border:none; cursor:pointer; font-size: var(--fs-sm);">🗑️</button>
            </div>
          </div>
          <div style="font-size: var(--fs-xs); color: var(--color-text-dim); margin-top: var(--space-1);">${n.employees?.full_name ? esc(n.employees.full_name) + ' · ' : ''}${n.created_at ? new Date(n.created_at).toLocaleString(LOC()) : ''}</div>
        </div>`).join('') :
        '<div style="font-size: var(--fs-xs); color: var(--color-text-dim); text-align: center; padding: var(--space-3);">لا توجد ملاحظات بعد</div>';
    }

    // Header
    const name = lead.name || '—';
    $('#ld-title').textContent = name;
    $('#ld-fullname').textContent = name;
    $('#ld-subtitle').textContent = `Lead ID: ${id.slice(0, 8)}…  ·  ${lead.phone || 'بدون موبايل'}`;
    $('#ld-avatar').textContent = (name.charAt(0) || '?').toUpperCase();

    // Status chip
    const statusChip = $('#ld-status-chip');
    statusChip.className = 'chip status-' + (lead.status || 'new');
    statusChip.textContent = STATUS_LABELS[lead.status] || lead.status || '—';
    $('#ld-status-select').value = lead.status || 'new';

    // Contact details
    $('#ld-phone').textContent = lead.phone || '—';
    $('#ld-email').textContent = lead.email || '—';
    $('#ld-campaign').textContent = lead.projects?.name || '—';
    await ensureEmpNames();
    $('#ld-assigned').textContent = data.assigned_name || (lead.assigned_to ? empName(lead.assigned_to) : 'غير مسند');
    renderLeadHandlers(data.handlers || []);
    renderLeadViews(data.views || []);
    $('#ld-created').textContent = lead.created_at ? new Date(lead.created_at).toLocaleString(LOC()) : '—';
    $('#ld-source').textContent = lead.source || '—';

    // Score + sentiment
    const score = lead.lead_score;
    const scoreEl = $('#ld-score');
    scoreEl.textContent = score == null ? '—' : score;
    scoreEl.style.color = scoreColorFor(score);
    const sentimentMap = { positive: '😊 إيجابي', neutral: '😐 محايد', negative: '😞 سلبي' };
    $('#ld-sentiment').textContent = lead.sentiment ? sentimentMap[lead.sentiment] || lead.sentiment : 'في انتظار التحليل...';

    // AI suggestion
    $('#ld-ai-suggestion').textContent = lead.ai_summary || lead.ai_suggestion || 'لم يتم تحليل هذا الليد بالـ AI بعد. سيتم تحليله تلقائياً بعد أول تواصل.';

    // WhatsApp button
    if (lead.phone) {
      const wa = String(lead.phone).replace(/\D/g, '');
      $('#ld-wa-btn').onclick = () => window.open(`https://wa.me/${wa}`, '_blank');
      // الزرار كان بيفتح tel: وخلاص — من غير أي تسجيل. يعني كل
      // مكالمة اتعملت من الويب مالهاش أثر: لا XP، ولا سطر في
      // actions_log، ولا حتى إن حد اتصل بالليد ده أصلاً.
      $('#ld-call-btn').onclick = () => {
        window.open(`tel:${lead.phone}`, '_blank');
        setTimeout(() => askCallOutcome(id, lead.name || 'العميل'), 800);
      };
    } else {
      $('#ld-wa-btn').onclick = () => toast('لا يوجد رقم موبايل لهذا الليد', 'error');
      $('#ld-call-btn').onclick = () => toast('لا يوجد رقم موبايل لهذا الليد', 'error');
    }
    $('#ld-edit-btn').onclick = () => openEditLead(id);
    { const _k = $('#ld-kyc-btn');
      if (_k) {
        // ملف العميل الشخصي — الأدمن فقط
        _k.style.display = (currentRole() === 'admin') ? '' : 'none';
        _k.onclick = () => openPR('lead', id, (lead.name || 'العميل'));
      } }

    // Lock state
    if (lead.is_locked) {
      $('#ld-lock-card').style.display = '';
      const until = lead.lock_until ? new Date(lead.lock_until).toLocaleString(LOC()) : '—';
      $('#ld-lock-info').textContent = `الليد مقفول على موظف. ينتهي القفل: ${until}`;
    } else {
      $('#ld-lock-card').style.display = 'none';
    }

    // Build timeline (merge actions + messages + chronological)
    const timeline = [];
    // ⚠️ أي `action` مش في الجدولين دول بيتعرض بمفتاحه الإنجليزي الخام
    // في السجل. `status_changed` كان بيتكتب حرفيًا كده — والموظف
    // مايعرفش الحالة اتغيّرت من إيه لإيه أصلاً، رغم إن `details`
    // فيها `from`/`to` من الأول.
    const ACT_ICON = {
      call: '📞', whatsapp: '💬', meeting: '📅', note: '📝', email: '📧',
      lead_updated: '✏️', status_changed: '🔄', note_added: '📝',
      lead_created: '➕', lead_assigned: '👤', lead_transferred: '↪️',
    };
    const ACT_AR = {
      call: 'مكالمة', whatsapp: 'واتساب', meeting: 'اجتماع', note: 'ملاحظة',
      email: 'إيميل', status_changed: 'تغيير الحالة', note_added: 'ملاحظة',
      lead_created: 'إنشاء الليد', lead_assigned: 'تعيين الليد',
      lead_transferred: 'تحويل الليد',
    };
    const stAr = (v) => (v && (STATUS_LABELS[v] || v)) || '—';
    actions.forEach(a => {
      const d = a.details || {};
      let title;
      if (a.action === 'lead_updated' && d.summary) {
        title = d.summary;
      } else if (a.action === 'status_changed' && (d.from || d.to)) {
        title = `الحالة: ${stAr(d.from)} ← ${stAr(d.to)}`;   // الأيقونة في عمودها
      } else {
        title = ACT_AR[a.action] || a.action;
      }
      timeline.push({
        type: 'action',
        icon: ACT_ICON[a.action] || '⚡',
        title: title + (a.xp_earned ? ` · +${a.xp_earned} XP` : ''),
        text: d.note || d.message || d.reason || (a.action === 'status_changed' ? '' : d.summary) || '',
        at: a.created_at,
      });
    });
    messages.forEach(m => timeline.push({
      type: 'message',
      icon: m.direction === 'outbound' ? '↗️' : '↘️',
      title: m.direction === 'outbound' ? 'رسالة مرسلة' : 'رسالة واردة',
      text: m.body || m.content || '',
      at: m.created_at,
    }));
    notes.forEach(n => timeline.push({
      type: 'note',
      icon: n.is_pinned ? '📌' : '📝',
      title: 'ملاحظة' + (n.employees?.full_name ? ` · ${esc(n.employees.full_name)}` : ''),
      text: n.note_text || '',
      at: n.created_at,
    }));
    timeline.sort((a, b) => new Date(b.at) - new Date(a.at));

    $('#ld-timeline-count').textContent = timeline.length;
    $('#ld-timeline').innerHTML = timeline.length ? timeline.map(t => `
      <div class="timeline-item">
        <div class="timeline-icon">${t.icon}</div>
        <div class="timeline-body">
          <div class="timeline-title">${esc(t.title)}</div>
          <div class="timeline-meta">${new Date(t.at).toLocaleString(LOC())}</div>
          ${t.text ? `<div class="timeline-text">${esc(t.text)}</div>` : ''}
        </div>
      </div>`).join('') :
      '<div style="text-align: center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أنشطة بعد. ابدأ التواصل مع الليد!</div>';

  } catch (err) {
    $('#ld-subtitle').textContent = 'فشل التحميل: ' + err.message;
    $('#ld-timeline').innerHTML = `<div style="text-align:center; padding: var(--space-6); color: var(--color-danger);">${esc(err.message)}</div>`;
  }
}

async function submitLeadNote() {
  if (!ldCurrentId) return;
  const text = $('#ld-note-input').value.trim();
  if (!text) return toast('اكتب ملاحظة الأول', 'error');
  try {
    await api(`/api/leads/${ldCurrentId}/notes`, { method: 'POST', body: { note_text: text } });
    toast('✅ تم حفظ الملاحظة');
    $('#ld-note-input').value = '';
    loadLeadDetail(ldCurrentId);
  } catch (err) { toast(err.message, 'error'); }
}

async function togglePinNote(noteId, isPinned) {
  try {
    await api('/api/notes/' + noteId, { method: 'PATCH', body: { is_pinned: !isPinned } });
    if (typeof toast === 'function') toast(isPinned ? 'تم إلغاء التثبيت' : 'تم التثبيت 📌');
    if (typeof ldCurrentId !== 'undefined' && ldCurrentId) openLeadDetail(ldCurrentId);
    if (typeof loadLeads === 'function') loadLeads();
  } catch (e) { if (typeof toast === 'function') toast(e.message || 'فشل التثبيت', 'error'); }
}

async function editLeadNote(noteId, btn) {
  const box = document.querySelector(`[data-note-text="${noteId}"]`);
  if (!box || box.dataset.editing === '1') return;
  box.dataset.editing = '1';
  const cur = box.textContent.replace(/^📌\s*/, '');
  const ta = document.createElement('textarea');
  ta.className = 'textarea'; ta.style.width = '100%'; ta.style.minHeight = '60px'; ta.value = cur;
  const bar = document.createElement('div'); bar.style.cssText = 'margin-top:6px;display:flex;gap:6px';
  const save = document.createElement('button'); save.className = 'btn btn-primary btn-sm'; save.textContent = '💾 حفظ';
  const cancel = document.createElement('button'); cancel.className = 'btn btn-secondary btn-sm'; cancel.textContent = 'إلغاء';
  bar.appendChild(save); bar.appendChild(cancel);
  box.replaceChildren(ta, bar); ta.focus();
  cancel.onclick = () => loadLeadDetail(ldCurrentId);
  save.onclick = async () => {
    const v = ta.value.trim();
    if (!v) return toast('الملاحظة فاضية', 'error');
    try {
      await api(`/api/notes/${noteId}`, { method: 'PATCH', body: { note_text: v } });
      toast('✅ تم تعديل الملاحظة');
      loadLeadDetail(ldCurrentId);
    } catch (err) { toast(err.message, 'error'); }
  };
}

async function deleteLeadNote(noteId) {
  if (!confirm('متأكد إنك عايز تمسح الملاحظة دي؟')) return;
  try {
    await api(`/api/notes/${noteId}`, { method: 'DELETE' });
    toast('🗑️ تم مسح الملاحظة');
    loadLeadDetail(ldCurrentId);
  } catch (err) { toast(err.message, 'error'); }
}

async function changeLeadStatus() {
  if (!ldCurrentId) return;
  const status = $('#ld-status-select').value;
  const reason = $('#ld-status-reason').value.trim() || null;
  try {
    await api(`/api/leads/${ldCurrentId}/status`, { method: 'PATCH', body: { status, reason } });
    toast('✅ تم تحديث الحالة');
    $('#ld-status-reason').value = '';
    loadLeadDetail(ldCurrentId);
  } catch (err) { toast(err.message, 'error'); }
}

async function archiveLeadDetail() {
  if (!ldCurrentId) return;
  if (!confirm('هل تريد بالتأكيد أرشفة هذا الليد؟')) return;
  try {
    await api(`/api/admin/leads/${ldCurrentId}/archive`, { method: 'POST' });
    toast('✅ تمت الأرشفة');
    navigate('leads');
    loadLeads();
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// LEAD REASSIGN
// ============================================================
let reassignLeadId = null;
async function openReassign(leadId) {
  reassignLeadId = leadId;
  $('#ra-lead-id').textContent = leadId.slice(0, 8) + '…';
  await fillEmployeeSelect('#ra-employee', '— اختر موظف —');
  $('#reassign-modal').classList.remove('hidden');
}
function hideReassign() { $('#reassign-modal').classList.add('hidden'); reassignLeadId = null; }
async function confirmReassign() {
  const employee_id = $('#ra-employee').value;
  if (!employee_id || !reassignLeadId) return toast('اختر موظف', 'error');
  try {
    await api(`/api/leads/${reassignLeadId}/transfer`, { method: 'POST', body: { employee_id } });
    toast('✅ تم التعيين');
    hideReassign();
    loadLeads();
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// CSV EXPORT
// ============================================================
async function exportLeadsCsv() {
  const status = $('#leads-status').value;
  const qs = new URLSearchParams();
  if (status) qs.set('status', status);
  const ae = $('#leads-filter-employee')?.value; if (ae) qs.set('assigned_to', ae);
  const ap = $('#leads-filter-project')?.value; if (ap) qs.set('project_id', ap);
  const as2 = $('#leads-filter-source')?.value; if (as2) qs.set('source', as2);
  const aq = $('#leads-filter-quality')?.value; if (aq) qs.set('quality', aq);
  const adf = $('#leads-filter-date-from')?.value; if (adf) qs.set('date_from', adf);
  const adt = $('#leads-filter-date-to')?.value; if (adt) qs.set('date_to', adt);
  try {
    const res = await fetch('/api/admin/leads/export?' + qs.toString(), {
      headers: { 'Authorization': 'Bearer ' + accessToken },
    });
    if (!res.ok) throw new Error('Export failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `leads_${new Date().toISOString().slice(0,10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast('✅ تم التصدير');
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// AUDIT LOG
// ============================================================
async function loadAudit() {
  const body = $('#audit-body');
  body.innerHTML = '<tr><td colspan="5" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/admin/audit-log?limit=100');
    const entries = data.entries || [];
    if (!entries.length) {
      body.innerHTML = '<tr><td colspan="5" class="p-6 text-center text-slate-500/40">فاضي</td></tr>';
      return;
    }
    body.innerHTML = entries.map(e => `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40 cursor-pointer" ${__on('dblclick', () => { viewOwner(window._ownersCache.find(x=>x.id===(o.id))) })}>
        <td class="p-3 text-xs text-slate-500 whitespace-nowrap">${new Date(e.created_at).toLocaleString(LOC())}</td>
        <td class="p-3">${esc(e.admin?.full_name || '—')}</td>
        <td class="p-3"><span class="chip status-new">${e.action}</span></td>
        <td class="p-3 text-xs">${e.target_type || ''} ${e.target_id ? e.target_id.slice(0,8) : ''}</td>
        <td class="p-3 text-xs text-slate-500/40 font-mono">${e.ip_address || '—'}</td>
      </tr>`).join('');
  } catch (err) {
    body.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-crm-danger">${esc(err.message)}</td></tr>`;
  }
}

// ============================================================
// PROJECTS
// ============================================================
let selectedProjectIds = new Set();

function updateProjectSelectionState() {
  const checkboxes = document.querySelectorAll('.project-checkbox');
  checkboxes.forEach(cb => {
    const id = cb.getAttribute('data-id');
    if (cb.checked) {
      selectedProjectIds.add(id);
    } else {
      selectedProjectIds.delete(id);
    }
  });
  updateProjectSelectionUI();
}

function updateProjectSelectionUI() {
  const count = selectedProjectIds.size;
  const actionsDiv = document.getElementById('projects-selection-actions');
  const countSpan = document.getElementById('projects-selected-count');
  const selectAllCb = document.getElementById('projects-select-all-cb');

  if (count > 0) {
    actionsDiv.classList.remove('hidden');
    countSpan.textContent = count;
  } else {
    actionsDiv.classList.add('hidden');
  }

  const checkboxes = document.querySelectorAll('.project-checkbox');
  if (checkboxes.length > 0) {
    const allChecked = Array.from(checkboxes).every(cb => cb.checked);
    const noneChecked = Array.from(checkboxes).every(cb => !cb.checked);
    if (selectAllCb) {
      selectAllCb.checked = allChecked;
      selectAllCb.indeterminate = !allChecked && !noneChecked;
    }
  } else {
    if (selectAllCb) {
      selectAllCb.checked = false;
      selectAllCb.indeterminate = false;
    }
  }
}

function toggleSelectAllProjects() {
  const selectAllCb = document.getElementById('projects-select-all-cb');
  if (!selectAllCb) return;
  const targetState = selectAllCb.checked;

  const checkboxes = document.querySelectorAll('.project-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = targetState;
    const id = cb.getAttribute('data-id');
    if (targetState) {
      selectedProjectIds.add(id);
    } else {
      selectedProjectIds.delete(id);
    }
  });
  updateProjectSelectionUI();
}

async function deleteProject(projectId) {
  if (!confirm('هل أنت متأكد من رغبتك في حذف هذه الحملة؟ سيتم إزالة ارتباطها بجميع الليدز والإعلانات.')) return;
  try {
    await api(`/api/projects/${projectId}`, { method: 'DELETE' });
    toast('✅ تم الحذف بنجاح');
    selectedProjectIds.delete(projectId);
    loadProjects();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteSelectedProjects() {
  const count = selectedProjectIds.size;
  if (count === 0) return;
  if (!confirm(`هل أنت متأكد من رغبتك في حذف ${count} من الحملات المحددة؟`)) return;
  try {
    const ids = Array.from(selectedProjectIds);
    await api('/api/projects/delete-multiple', {
      method: 'POST',
      body: { ids }
    });
    toast(`✅ تم حذف ${count} من الحملات`);
    selectedProjectIds.clear();
    loadProjects();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function openEditProject(projectId, name, slug) {
  $('#project-modal-title').textContent = '✏️ تعديل الحملة';
  $('#project-submit-btn').textContent = '💾 حفظ التعديلات';
  $('#p-id').value = projectId;
  $('#p-name').value = name;
  $('#p-slug').value = slug;
  showProjectModal();
}

let _projectsCache = [];
async function loadProjects() {
  selectedProjectIds.clear();
  updateProjectSelectionUI();
  try {
    const data = await api('/api/projects');
    _projectsCache = data.projects || [];
    renderProjectsList();
  } catch (err) { toast(err.message, 'error'); }
}

function renderProjectsList() {
  const q = ($('#projects-search')?.value || '').trim().toLowerCase();
  const df = $('#projects-filter-date-from')?.value || '';
  const dt = $('#projects-filter-date-to')?.value || '';
  const list = (_projectsCache || []).filter(p => {
    if (q && !(`${esc(p.name || '')} ${p.slug || ''}`.toLowerCase().includes(q))) return false;
    if (df && p.created_at && new Date(p.created_at) < new Date(df)) return false;
    if (dt && p.created_at && new Date(p.created_at) > new Date(dt + 'T23:59:59')) return false;
    return true;
  });
  {
    $('#projects-list').innerHTML = list.length ? list.map(p => {
      const isChecked = selectedProjectIds.has(p.id) ? 'checked' : '';
      return `
      <div class="card rounded-xl p-4 relative">
        <div class="absolute top-4 left-4" ${__on('click', (event) => { event.stopPropagation() })}>
          <input type="checkbox" data-id="${p.id}" class="project-checkbox accent-amber-500 cursor-pointer" ${isChecked} ${__on('change', () => { updateProjectSelectionState() })} />
        </div>
        <div class="font-bold mb-1 pl-6">${esc(p.name)}</div>
        <div class="text-xs text-slate-500 font-mono mb-3 pl-6">${esc(p.slug)}</div>
        <div class="flex gap-2">
          <button ${__on('click', () => { viewProjectStats((p.id)) })}
                  class="text-xs bg-crm-surface border border-slate-700/40 hover:border-crm-primary/30 px-3 py-1.5 rounded text-crm-primary transition-all cursor-pointer">
            📊 إحصائيات
          </button>
          <button ${__on('click', () => { openEditProject((p.id), (jsArg(p.name)), (p.slug)) })}
                  class="text-xs bg-crm-surface border border-slate-700/40 hover:border-amber-500/30 px-3 py-1.5 rounded text-amber-400 transition-all cursor-pointer">
            ✏️ تعديل
          </button>
          <button ${__on('click', () => { deleteProject((p.id)) })}
                  class="text-xs bg-crm-surface border border-red-500/20 hover:border-red-500/50 px-2 py-1.5 rounded text-red-400 transition-all cursor-pointer">
            🗑️
          </button>
        </div>
      </div>`;
    }).join('') : `<div class="col-span-full">${renderEmptyState({
      icon:'campaign',
      title:'لسه مفيش حملات',
      desc:'الحملة بتجمّع ليدز مصدر واحد — إعلان فيسبوك، أو مشروع، أو معرض — عشان تعرف أنهي مصدر بيجيب صفقات فعلاً.',
      cta:{ label:'اعمل أول حملة', emoji:'➕', onclick:'showProjectModal()' },
    })}</div>`;
  }
}

function toggleProjectsAdvFilters() {
  const panel = document.getElementById('projects-advanced-filters');
  if (panel) panel.classList.toggle('hidden');
}

function clearProjectsAdvFilters() {
  ['projects-search', 'projects-filter-date-from', 'projects-filter-date-to'].forEach(id => {
    const el = document.getElementById(id); if (el) el.value = '';
  });
  renderProjectsList();
}

['projects-search', 'projects-filter-date-from', 'projects-filter-date-to'].forEach(id => {
  document.getElementById(id)?.addEventListener('input', renderProjectsList);
});

async function viewProjectStats(id) {
  try {
    const data = await api(`/api/projects/${id}/stats`);
    toast(`إجمالي: ${data.total_leads} ليد`);
    alert(`الإجمالي: ${data.total_leads}\n\n` +
          Object.entries(data.by_status || {}).map(([s,c]) => `${STATUS_LABELS[s]||s}: ${c}`).join('\n'));
  } catch (err) { toast(err.message, 'error'); }
}

function showProjectModal() {
  if (!$('#p-id').value) {
    $('#project-modal-title').textContent = 'حملة جديدة';
    $('#project-submit-btn').textContent = 'حفظ';
    $('#p-name').value = '';
    $('#p-slug').value = '';
  }
  $('#project-modal').classList.remove('hidden');
}

function hideProjectModal() {
  $('#project-modal').classList.add('hidden');
  $('#p-id').value = '';
  $('#p-name').value = '';
  $('#p-slug').value = '';
}

$('#project-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = $('#p-id').value;
  const payload = { name: $('#p-name').value.trim(), slug: $('#p-slug').value.trim().toLowerCase() };
  try {
    if (editId) {
      await api(`/api/projects/${editId}`, {
        method: 'PATCH',
        body: payload
      });
      toast('✅ تم تحديث الحملة بنجاح');
    } else {
      await api('/api/projects', {
        method: 'POST',
        body: payload
      });
      toast('✅ تم إنشاء الحملة بنجاح');
    }
    hideProjectModal();
    $('#project-form').reset();
    loadProjects();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// TEAM
// ============================================================
async function toggleEmpLeads(empId, rowEl) {
  const empName = (rowEl && rowEl.cells && rowEl.cells[0]) ? rowEl.cells[0].textContent.trim() : 'الموظف';
  const nxt = rowEl.nextElementSibling;
  if (nxt && nxt.classList.contains('emp-leads-row')) { nxt.remove(); return; }
  document.querySelectorAll('.emp-leads-row').forEach(r => r.remove());
  const tr = document.createElement('tr');
  tr.className = 'emp-leads-row';
  tr.innerHTML = `<td colspan="11" class="p-3"><div class="text-slate-400 text-sm">جاري تحميل عملاء ${empName}…</div></td>`;
  rowEl.after(tr);
  try {
    const data = await api('/api/leads?assigned_to=' + empId + '&per_page=200');
    const leads = data.leads || [];
    const cell = tr.querySelector('td');
    if (!leads.length) { cell.innerHTML = `<div class="text-slate-500 text-sm p-2">مفيش عملاء لـ ${empName}</div>`; return; }
    const lbl = (s) => (typeof STATUS_LABELS !== 'undefined' && STATUS_LABELS[s]) || s;
    const rows = leads.map((l, i) => `<tr class="border-t border-slate-700/20">
        <td class="p-2 text-slate-500">${i + 1}</td>
        <td class="p-2 text-slate-200 text-right">${esc(l.name || '—')}</td>
        <td class="p-2 font-mono text-xs">${esc(l.phone || '—')}</td>
        <td class="p-2">${lbl(l.status)}</td>
        <td class="p-2 text-xs">${l.developer || '—'}</td>
        <td class="p-2 text-xs">${l.source || '—'}</td>
        <td class="p-2 text-xs">${l.assigned_at ? new Date(l.assigned_at).toLocaleString(LOC()) : '—'}</td>
      </tr>`).join('');
    cell.innerHTML = `<div style="overflow-x:auto" class="bg-crm-bg/40 rounded-lg p-2">
        <div class="text-crm-primary font-bold mb-2">👥 عملاء ${empName} (${leads.length})</div>
        <table class="w-full text-xs"><thead><tr class="text-slate-500">
          <th class="p-2">#</th><th class="p-2 text-right">الاسم</th><th class="p-2">الموبايل</th>
          <th class="p-2">الحالة</th><th class="p-2">المطور</th><th class="p-2">المصدر</th><th class="p-2">تاريخ التوزيع</th>
        </tr></thead><tbody>${rows}</tbody></table></div>`;
  } catch (e) {
    tr.querySelector('td').innerHTML = `<div class="text-crm-danger p-2">${esc(e.message)}</div>`;
  }
}

async function loadEmployeesReport() {
  const body = document.getElementById('emp-report-body');
  body.innerHTML = '<tr><td colspan="11" class="p-6 text-center text-slate-500">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/admin/employees/report');
    const rep = data.report || [];
    const sumEl = document.getElementById('emp-report-summary');
    if (sumEl) sumEl.textContent = `${rep.length} موظف · ${data.unassigned || 0} ليد غير موزّع`;
    const st = (r, k) => (r.by_status && r.by_status[k]) || 0;
    if (!rep.length) { body.innerHTML = '<tr><td colspan="11" class="p-6 text-center text-slate-500">لا توجد بيانات</td></tr>'; return; }
    body.innerHTML = rep.map(r => `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40" style="cursor:pointer" ${__on('click', function (event) { toggleEmpLeads((r.id), this) })}>
        <td class="p-3 font-semibold text-slate-200 text-right">${esc(r.name)}</td>
        <td class="p-3 text-center font-bold text-crm-primary">${r.total_leads}</td>
        <td class="p-3 text-center">${st(r,'new')}</td>
        <td class="p-3 text-center">${st(r,'interested')}</td>
        <td class="p-3 text-center">${st(r,'meeting_set')}</td>
        <td class="p-3 text-center">${st(r,'negotiation')}</td>
        <td class="p-3 text-center text-green-400">${st(r,'closed_won')}</td>
        <td class="p-3 text-center text-red-400">${st(r,'closed_lost')}</td>
        <td class="p-3 text-center">${r.calls || 0}</td>
        <td class="p-3 text-center">${r.messages || 0}</td>
        <td class="p-3 text-center">${r.deals || 0}</td>
      </tr>`).join('');
  } catch (e) {
    body.innerHTML = `<tr><td colspan="11" class="p-6 text-center text-crm-danger">${esc(e.message)}</td></tr>`;
  }
}

function filterEmpReport() {
  const q = (document.getElementById('emp-report-search')?.value || '').trim().toLowerCase();
  document.querySelectorAll('#emp-report-body tr').forEach(tr => {
    const nameCell = tr.querySelector('td');
    if (!nameCell) return;
    const name = (nameCell.textContent || '').toLowerCase();
    tr.style.display = (!q || name.includes(q)) ? '' : 'none';
  });
}

async function returnEmpLeads(empId, empName) {
  if (!confirm(`متأكد إنك عايز ترجّع كل ليدز «${empName || 'الموظف'}» للمخزن؟ هيتشال الإسناد عنهم.`)) return;
  try {
    const res = await api(`/api/admin/employees/${empId}/return-leads`, { method: 'POST', body: {} });
    toast(`✅ تم إرجاع ${res.returned ?? res.data?.returned ?? 0} ليد`);
    if (typeof openEmployeeProfile === 'function') openEmployeeProfile(empId);
    if (typeof loadEmployeesReport === 'function') loadEmployeesReport();
  } catch (err) { toast(err.message, 'error'); }
}

async function loadTeam() {
  try {
    let members = [];
    try {
      const data = await api('/api/admin/employees');
      members = data.employees || [];
    } catch (e) {
      const fallback = await api('/api/manager/dashboard');
      members = fallback.members || [];
    }
    $('#team-list').innerHTML = members.length ? members.map(m => {
      const initial = (m.full_name || m.email || '?')[0].toUpperCase();
      const color = m.avatar_color || '#2563EB';
      const roleBadge = m.role === 'admin' ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/30">Admin</span>'
        : m.role === 'manager' ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-500/20 text-purple-400 border border-purple-500/30">مدير</span>'
        : '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-500/20 text-blue-400 border border-blue-500/30">Agent</span>';
      const statusDot = m.status === 'active' ? '🟢' : '🔴';
      return `
      <div class="card rounded-xl p-4 flex items-center gap-4 cursor-pointer" ${__on('click', (event) => { if(!event.target.closest('button')) openEmployeeProfile((m.id)) })}>
        <div class="w-11 h-11 rounded-full flex items-center justify-center text-white font-bold text-lg" style="background:${color}; box-shadow:0 0 12px ${color}44">${initial}</div>
        <div class="flex-1 min-w-0">
          <div class="font-semibold truncate text-slate-200">${statusDot} ${esc(m.full_name || '—')}</div>
          <div class="text-xs text-slate-500">${esc(m.email || '')} · ${esc(m.title || 'مبتدئ')} · Level ${m.level || 1}</div>
          <div class="mt-1">${roleBadge}</div>
        </div>
        <div class="grid grid-cols-3 gap-3 text-center text-sm">
          <div><div class="text-crm-primary font-bold font-heading">${(m.total_xp||0).toLocaleString()}</div><div class="text-[10px] text-slate-500">XP</div></div>
          <div><div class="text-crm-success font-bold font-heading">${m.total_deals||0}</div><div class="text-[10px] text-slate-500">صفقة</div></div>
          <div><div class="text-yellow-400 font-bold font-heading">${(m.syb_coins||0).toLocaleString()}</div><div class="text-[10px] text-slate-500">عملات</div></div>
        </div>
        <button ${__on('click', () => { toggleEmpMode((m.id), (!m.professional_mode)) })} class="p-2 rounded-lg hover:bg-crm-primary/20 text-slate-500 hover:text-crm-primary transition cursor-pointer" title="${m.professional_mode ? 'وضع احترافي — اضغط للتبديل للعب' : 'وضع لعب — اضغط للتبديل لاحترافي'}">${m.professional_mode ? '💼' : '🎮'}</button>
        <button ${__on('click', () => { toggleLockEmployee((m.id), (m.is_locked ? 'true' : 'false'), (jsArg(m.full_name))) })} class="p-2 rounded-lg ${m.is_locked ? 'bg-red-500/20 text-red-400' : 'hover:bg-amber-500/20 text-slate-500 hover:text-amber-400'} transition cursor-pointer" title="${m.is_locked ? 'مقفول — اضغط لفتح الموظف' : 'اقفل دخول الموظف'}">${m.is_locked ? '🔒' : '🔓'}</button>
        ${(currentRole()==='admin' || String(m.id)===String(currentUser?.employee?.id || currentUser?.id)) ? `<button ${__on('click', () => { openPR('employee',(m.id),(jsArg(m.full_name))) })} class="p-2 rounded-lg hover:bg-emerald-500/20 text-slate-500 hover:text-emerald-400 transition cursor-pointer" title="الملف الشخصي والمستندات">🗂️</button>` : ''}
        <button ${__on('click', () => { openEditEmployee(m) })} class="p-2 rounded-lg hover:bg-blue-500/20 text-slate-500 hover:text-blue-400 transition cursor-pointer" title="تعديل الموظف">✏️</button>
        <button ${__on('click', () => { deleteEmployee((m.id),(jsArg(m.full_name))) })} class="p-2 rounded-lg hover:bg-red-500/20 text-slate-500 hover:text-red-400 transition cursor-pointer" title="حذف الموظف">🗑️</button>
      </div>`;
    }).join('') : renderEmptyState({
      icon:'team',
      title:'لسه مفيش موظفين',
      desc:'ضيف فريق المبيعات عشان توزّع عليهم الليدز وتتابع أداء كل واحد وتقارن بينهم.',
      cta:{ label:'ضيف أول موظف', emoji:'➕', onclick:'openEmployeeModal()' },
    });
    loadExpiringDocs();
  } catch (err) { toast(err.message, 'error'); }
}

// تنبيه المستندات اللي قربت تنتهي (أدمن فقط)
async function loadExpiringDocs(){
  const box = document.getElementById('expiring-docs');
  if (!box) return;
  // المسار `@check_role(['admin'])` — المدير بيفتح قسم الفريق فبتتنده
  // الدالة وترجّع 403 في كونسوله. أدمن/مالك بس. (الأمان في الباك
  // إند؛ ده عشان مانبعتش طلب عارفينه هيترفض ويلخبط اللوج.)
  const _r = currentRoleRaw();
  if (_r !== 'admin' && _r !== 'owner') { box.classList.add('hidden'); return; }
  try {
    const d = await api('/api/personal-records/expiring?days=30');
    const list = d.expiring || [];
    if (!list.length) { box.classList.add('hidden'); return; }
    box.classList.remove('hidden');
    const rows = list.slice(0, 12).map(x => {
      const col = x.expired ? 'var(--color-danger)' : (x.days_left <= 7 ? 'var(--color-danger)' : 'var(--color-warning)');
      const txt = x.expired ? `منتهي من ${Math.abs(x.days_left)} يوم` : `باقي ${x.days_left} يوم`;
      return `<div style="display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;background:var(--color-surface);border:1px solid var(--color-divider);">
        <span style="font-size:17px;">${x.icon}</span>
        <div style="flex:1;min-width:0;">
          <span style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);">${esc(x.name)}</span>
          <span style="color:var(--color-text-muted);font-size:var(--fs-xs);"> — ${esc(x.doc)}</span>
        </div>
        <span style="font-size:var(--fs-xs);color:var(--color-text-muted);">${x.expiry}</span>
        <span style="color:${col};font-weight:var(--fw-bold);font-size:var(--fs-xs);white-space:nowrap;">${txt}</span>
        <button ${__on('click', () => { openPR((x.subject_type),(x.subject_id),(esc(x.name).replace(/'/g,""))) })} class="btn btn-ghost btn-sm">🗂️</button>
      </div>`;
    }).join('');
    box.innerHTML = `<div class="card-v2" style="padding:var(--space-4);border-color:var(--color-warning);">
      <h3 style="margin:0 0 var(--space-3);font-size:var(--fs-md);font-weight:var(--fw-bold);color:var(--color-warning);">
        ⚠️ مستندات قربت تنتهي (${d.count})${d.expired_count?` — منها ${d.expired_count} منتهي بالفعل`:''}</h3>
      <div class="space-y-2">${rows}</div></div>`;
  } catch(e){ box.classList.add('hidden'); }
}

// Employee form submit
$('#employee-form')?.addEventListener('submit', async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true; btn.textContent = '⏳ جاري الإنشاء...';
  try {
    await api('/api/admin/employees', {
      method: 'POST',
      body: {
        full_name: $('#emp-name').value.trim(),
        email: $('#emp-email').value.trim(),
        password: $('#emp-password').value,
        role: $('#emp-role').value,
        title: $('#emp-title').value.trim() || undefined
      }
    });
    toast('✅ تم إنشاء الموظف بنجاح!');
    document.getElementById('employee-modal').classList.add('hidden');
    e.target.reset();
    loadTeam();
  } catch (err) { toast(err.message, 'error'); }
  finally { btn.disabled = false; btn.textContent = '✅ إنشاء الحساب'; }
});

async function deleteEmployee(id, name) {
  if (!confirm(`هل أنت متأكد من حذف "${name}"؟ لا يمكن التراجع عن هذا الإجراء.`)) return;
  try {
    await api('/api/admin/employees/' + id, { method: 'DELETE' });
    toast('✅ تم حذف الموظف');
    loadTeam();
  } catch (err) { toast(err.message, 'error'); }
}

// ─── AI Bot Conversations ───
let selectedBotChatIds = new Set();

function updateBotChatSelectionState() {
  const checkboxes = document.querySelectorAll('.bot-chat-checkbox');
  checkboxes.forEach(cb => {
    const id = cb.getAttribute('data-id');
    if (cb.checked) {
      selectedBotChatIds.add(id);
    } else {
      selectedBotChatIds.delete(id);
    }
  });
  updateBotChatSelectionUI();
}

function updateBotChatSelectionUI() {
  const count = selectedBotChatIds.size;
  const actionsDiv = document.getElementById('bot-chats-selection-actions');
  const countSpan = document.getElementById('bot-chats-selected-count');
  const selectAllCb = document.getElementById('bot-chats-select-all-cb');

  if (count > 0) {
    actionsDiv?.classList.remove('hidden');
    if (countSpan) countSpan.textContent = count;
  } else {
    actionsDiv?.classList.add('hidden');
  }

  const checkboxes = document.querySelectorAll('.bot-chat-checkbox');
  if (checkboxes.length > 0) {
    const allChecked = Array.from(checkboxes).every(cb => cb.checked);
    const noneChecked = Array.from(checkboxes).every(cb => !cb.checked);
    if (selectAllCb) {
      selectAllCb.checked = allChecked;
      selectAllCb.indeterminate = !allChecked && !noneChecked;
    }
  } else {
    if (selectAllCb) {
      selectAllCb.checked = false;
      selectAllCb.indeterminate = false;
    }
  }
}

function toggleSelectAllBotChats() {
  const selectAllCb = document.getElementById('bot-chats-select-all-cb');
  if (!selectAllCb) return;
  const targetState = selectAllCb.checked;

  const checkboxes = document.querySelectorAll('.bot-chat-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = targetState;
    const id = cb.getAttribute('data-id');
    if (targetState) {
      selectedBotChatIds.add(id);
    } else {
      selectedBotChatIds.delete(id);
    }
  });
  updateBotChatSelectionUI();
}

async function resetBotChat(id) {
  if (!confirm('تصفير المحادثة هيمسح كل الرسائل والحالة ويرجّع العميل لخالد من البداية — تمام؟')) return;
  try {
    await api(`/api/admin/bot/conversations/${id}/reset`, { method: 'POST' });
    toast('✅ تم تصفير المحادثة — جاهزة لاختبار جديد');
    loadBotChats();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteBotChat(id) {
  if (!confirm('هل أنت متأكد من رغبتك في حذف هذه المحادثة وكل رسائلها المرتبطة؟')) return;
  try {
    await api(`/api/admin/bot/conversations/${id}`, { method: 'DELETE' });
    toast('✅ تم حذف المحادثة بنجاح');
    selectedBotChatIds.delete(id);
    loadBotChats();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteSelectedBotChats() {
  const count = selectedBotChatIds.size;
  if (count === 0) return;
  if (!confirm(`هل أنت متأكد من رغبتك في حذف ${count} من محادثات البوت المحددة؟`)) return;
  try {
    const ids = Array.from(selectedBotChatIds);
    await api('/api/admin/bot/conversations/delete-multiple', {
      method: 'POST',
      body: { ids }
    });
    toast(`✅ تم حذف ${count} من المحادثات`);
    selectedBotChatIds.clear();
    loadBotChats();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function loadBotChats() {
  selectedBotChatIds.clear();
  updateBotChatSelectionUI();
  const list = document.getElementById('bot-chats-list');
  list.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">⏳ جاري التحميل...</div>';
  try {
    const state = document.getElementById('bot-chats-filter').value;
    const qs = state ? '?state=' + state : '';
    const r = await api('/api/admin/bot/conversations' + qs);
    const convs = r.conversations || [];
    if (!convs.length) {
      list.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">لا توجد محادثات</div>';
      return;
    }
    const botInfo = {
      khaled: { name: 'خالد', icon: '👨‍💼', color: '#3B82F6' },
      yusuf:  { name: 'يوسف', icon: '👔', color: '#60a5fa' },
      sara:   { name: 'سارة', icon: '👩‍💼', color: '#ec4899' },
    };
    const stateLabel = {
      active: '🟢 نشطة', handed_off: '🔄 محولة', rejected: '❌ مرفوضة', closed: '⚫ مغلقة'
    };
    list.innerHTML = convs.map(c => {
      const bot = botInfo[c.current_bot] || botInfo.khaled;
      const data = c.customer_data || {};
      const last = c.last_message_at ? new Date(c.last_message_at).toLocaleString(LOC()) : '';
      const dataPreview = Object.entries(data).slice(0, 3).map(([k,v]) => `<b>${esc(k)}:</b> ${esc(String(v).substring(0,30))}`).join(' · ');
      const isChecked = selectedBotChatIds.has(c.id) ? 'checked' : '';
      return `<div class="card rounded-xl p-4 cursor-pointer hover:border-amber-500/40 relative" ${__on('click', () => { openBotChat((c.id), (esc(c.whatsapp_number)), (c.current_bot)) })}>
        <div class="flex items-center gap-3 mb-2">
          <div ${__on('click', (event) => { event.stopPropagation() })} style="margin-left: 4px;">
            <input type="checkbox" data-id="${c.id}" class="bot-chat-checkbox accent-amber-500 cursor-pointer" ${isChecked} ${__on('change', () => { updateBotChatSelectionState() })} />
          </div>
          <div style="width:36px;height:36px;border-radius:50%;background:${bot.color}22;border:1px solid ${bot.color}44;display:flex;align-items:center;justify-content:center;font-size:18px">${bot.icon}</div>
          <div class="flex-1 min-w-0">
            <div class="font-bold text-slate-100 truncate">${esc(c.customer_name || c.whatsapp_number)}</div>
            <div class="text-[10px] text-slate-500">${esc(c.whatsapp_number)} · مع ${esc(bot.name)}</div>
          </div>
          <span class="text-[10px] px-2 py-0.5 rounded-full" style="background:rgba(37,99,235,0.15);color:#2563EB">${stateLabel[c.state] || c.state}</span>
          <button ${__on('click', (event) => { event.stopPropagation(); resetBotChat((c.id)) })} class="text-amber-400 hover:text-amber-300 p-1 rounded transition-colors cursor-pointer" title="تصفير المحادثة (لاختبار جديد)">🔄</button>
          <button ${__on('click', (event) => { event.stopPropagation(); deleteBotChat((c.id)) })} class="text-red-400 hover:text-red-300 p-1 rounded transition-colors cursor-pointer" title="حذف">🗑️</button>
        </div>
        ${dataPreview ? `<div class="text-[11px] text-slate-400 mt-1">${dataPreview}</div>` : ''}
        ${c.handoff_summary ? `<div class="mt-2 text-[11px] text-green-400 bg-green-500/10 border border-green-500/20 rounded p-2"><b>📋 ملخص التحويل:</b> ${esc(c.handoff_summary)}</div>` : ''}
        <div class="text-[10px] text-slate-600 mt-2">${last}</div>
      </div>`;
    }).join('');
  } catch (e) {
    list.innerHTML = `<div class="text-center text-red-400 py-8 col-span-full">${esc(e.message)}</div>`;
  }
}

async function openBotChat(convId, phone, botName) {
  const modal = document.getElementById('bot-chat-modal');
  const msgs = document.getElementById('bot-modal-messages');
  document.getElementById('bot-modal-title').textContent = `💬 محادثة ${phone}`;
  msgs.innerHTML = '<div class="text-center text-slate-500">⏳ تحميل...</div>';
  modal.classList.remove('hidden');
  try {
    const r = await api('/api/admin/bot/conversations/' + convId + '/messages');
    const messages = r.messages || [];
    if (!messages.length) { msgs.innerHTML = '<div class="text-center text-slate-500">لا توجد رسائل</div>'; return; }
    const botEmoji = { khaled: '👨‍💼', yusuf: '👔', sara: '👩‍💼' };
    msgs.innerHTML = messages.map(m => {
      const isUser = m.role === 'user';
      const align = isUser ? 'mr-auto' : 'ml-auto';
      const bg = isUser
        ? 'bg-slate-700/30 border border-slate-600/40'
        : 'bg-amber-500/15 border border-amber-500/30';
      const label = isUser ? '👤 العميل' : `${botEmoji[m.bot_name] || '🤖'} ${m.bot_name || 'بوت'}`;
      return `<div class="${align} max-w-[80%] ${bg} rounded-2xl p-3">
        <div class="text-[10px] text-slate-500 mb-1">${label}</div>
        <div class="text-sm text-slate-100 whitespace-pre-wrap">${esc(m.content)}</div>
      </div>`;
    }).join('');
    msgs.scrollTop = msgs.scrollHeight;
  } catch (e) {
    msgs.innerHTML = `<div class="text-red-400 text-center">${esc(e.message)}</div>`;
  }
}

// ─── Job Applications (HR Bot Sara) ───
let selectedJobAppIds = new Set();

function updateJobAppSelectionState() {
  const checkboxes = document.querySelectorAll('.job-app-checkbox');
  checkboxes.forEach(cb => {
    const id = cb.getAttribute('data-id');
    if (cb.checked) {
      selectedJobAppIds.add(id);
    } else {
      selectedJobAppIds.delete(id);
    }
  });
  updateJobAppSelectionUI();
}

function updateJobAppSelectionUI() {
  const count = selectedJobAppIds.size;
  const actionsDiv = document.getElementById('job-apps-selection-actions');
  const countSpan = document.getElementById('selected-count');
  const selectAllCb = document.getElementById('job-apps-select-all-cb');

  if (count > 0) {
    actionsDiv.classList.remove('hidden');
    countSpan.textContent = count;
  } else {
    actionsDiv.classList.add('hidden');
  }

  const checkboxes = document.querySelectorAll('.job-app-checkbox');
  if (checkboxes.length > 0) {
    const allChecked = Array.from(checkboxes).every(cb => cb.checked);
    const noneChecked = Array.from(checkboxes).every(cb => !cb.checked);
    selectAllCb.checked = allChecked;
    selectAllCb.indeterminate = !allChecked && !noneChecked;
  } else {
    selectAllCb.checked = false;
    selectAllCb.indeterminate = false;
  }
}

function toggleSelectAllJobApps() {
  const selectAllCb = document.getElementById('job-apps-select-all-cb');
  const targetState = !selectAllCb.checked;
  selectAllCb.checked = targetState;

  const checkboxes = document.querySelectorAll('.job-app-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = targetState;
    const id = cb.getAttribute('data-id');
    if (targetState) {
      selectedJobAppIds.add(id);
    } else {
      selectedJobAppIds.delete(id);
    }
  });
  updateJobAppSelectionUI();
}

async function deleteJobApp(appId) {
  if (!confirm('هل أنت متأكد من رغبتك في حذف طلب التوظيف هذا؟')) return;
  try {
    await api(`/api/admin/job-applications/${appId}`, { method: 'DELETE' });
    toast('✅ تم الحذف بنجاح');
    selectedJobAppIds.delete(appId);
    loadJobApps();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteSelectedJobApps() {
  const count = selectedJobAppIds.size;
  if (count === 0) return;
  if (!confirm(`هل أنت متأكد من رغبتك في حذف ${count} من طلبات التوظيف المحددة؟`)) return;
  try {
    const ids = Array.from(selectedJobAppIds);
    await api('/api/admin/job-applications/delete-multiple', {
      method: 'POST',
      body: { ids }
    });
    toast(`✅ تم حذف ${count} من طلبات التوظيف`);
    selectedJobAppIds.clear();
    loadJobApps();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function loadJobApps() {
  // Clear selection on reload
  selectedJobAppIds.clear();
  updateJobAppSelectionUI();

  const list = document.getElementById('job-apps-list');
  list.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">⏳ جاري التحميل...</div>';
  try {
    const status = document.getElementById('job-apps-filter').value;
    const qs = status ? '?status=' + status : '';
    const r = await api('/api/admin/job-applications' + qs);
    const apps = r.applications || [];
    if (!apps.length) {
      list.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">لا توجد طلبات توظيف بعد</div>';
      return;
    }
    const statusColors = {
      qualified: 'bg-green-500/15 border-green-500/35 text-green-400',
      rejected:  'bg-red-500/15 border-red-500/35 text-red-400',
      hired:     'bg-amber-500/15 border-amber-500/35 text-amber-400',
      pending:   'bg-slate-500/15 border-slate-500/35 text-slate-400',
    };
    const statusLabels = {
      qualified: '✅ مؤهل', rejected: '❌ مرفوض', hired: '🎯 تم التعيين', pending: '⏳ معلق'
    };
    list.innerHTML = apps.map(a => {
      const stCls = statusColors[a.status] || statusColors.pending;
      const stLabel = statusLabels[a.status] || a.status;
      const scoreColor = (a.ai_score || 0) >= 70 ? '#22c55e' : (a.ai_score || 0) >= 40 ? '#2563EB' : '#ef4444';
      const date = a.created_at ? new Date(a.created_at).toLocaleDateString(LOC()) : '';
      return `<div class="card rounded-xl p-4">
        <div class="flex items-start justify-between mb-2">
          <div class="flex items-start gap-2 flex-1 min-w-0">
            <input type="checkbox" data-id="${a.id}" class="job-app-checkbox mt-1 accent-amber-500 cursor-pointer" ${__on('change', () => { updateJobAppSelectionState() })} />
            <div class="min-w-0">
              <div class="font-bold text-slate-100">${esc(a.applicant_name || 'متقدم')}</div>
              <div class="text-[10px] text-slate-500" dir="ltr">${esc(a.whatsapp_number || '')}</div>
            </div>
          </div>
          <span class="text-[10px] px-2 py-0.5 rounded-full border ${stCls}">${stLabel}</span>
        </div>
        <div class="grid grid-cols-3 gap-2 mt-3 text-center">
          <div class="bg-slate-800/40 rounded-lg p-2"><div class="text-sm font-bold text-amber-400">${a.experience_years || 0}</div><div class="text-[10px] text-slate-500">سنوات خبرة</div></div>
          <div class="bg-slate-800/40 rounded-lg p-2"><div class="text-sm font-bold text-blue-400">${a.expected_salary ? Number(a.expected_salary).toLocaleString() : '—'}</div><div class="text-[10px] text-slate-500">راتب متوقع</div></div>
          <div class="bg-slate-800/40 rounded-lg p-2"><div class="text-sm font-bold" style="color:${scoreColor}">${a.ai_score || 0}</div><div class="text-[10px] text-slate-500">تقييم AI</div></div>
        </div>
        ${a.ai_evaluation ? `<div class="mt-3 p-2 bg-amber-500/8 border border-amber-500/20 rounded text-[11px] text-slate-300"><b class="text-amber-400">📋 تقييم سارة:</b> ${esc(a.ai_evaluation)}</div>` : ''}
        <div class="flex gap-2 mt-3">
          <select ${__on('change', function (event) { changeJobAppStatus((a.id), this.value) })} class="flex-1 bg-crm-surface border border-slate-700/40 rounded-lg px-2 py-1.5 text-xs">
            <option value="">تغيير الحالة...</option>
            <option value="screening">📞 تحت الفحص</option>
            <option value="qualified">✅ مؤهل</option>
            <option value="rejected">❌ مرفوض</option>
            <option value="hired">🎯 تعيين</option>
            <option value="archived">📦 أرشفة</option>
          </select>
          <button ${__on('click', () => { deleteJobApp((a.id)) })} class="bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20 px-2 py-1.5 rounded-lg text-xs transition-all flex items-center justify-center cursor-pointer" title="حذف">
            <span>🗑️</span>
          </button>
        </div>
        <div class="text-[10px] text-slate-600 mt-2">${date}</div>
      </div>`;
    }).join('');
  } catch (e) {
    list.innerHTML = `<div class="text-center text-red-400 py-8 col-span-full">${esc(e.message)}</div>`;
  }
}

async function changeJobAppStatus(appId, status) {
  if (!status) return;
  try {
    await api(`/api/admin/job-applications/${appId}/status`, { method: 'PATCH', body: { status } });
    toast('✅ تم التحديث');
    loadJobApps();
  } catch (e) { toast(e.message, 'error'); }
}

// ─── Archive / Documents ───
async function loadArchive() {
  const grid = document.getElementById('archive-grid');
  grid.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">جاري التحميل...</div>';
  try {
    const et = document.getElementById('archive-filter-entity').value;
    const cat = document.getElementById('archive-filter-cat').value;
    const qs = new URLSearchParams();
    if (et) qs.set('entity_type', et);
    if (cat) qs.set('category', cat);
    const r = await api('/api/documents?' + qs.toString());
    _archiveDocs = r.documents || [];
    renderArchive();
  } catch (e) {
    grid.innerHTML = '<div class="text-center text-red-400 py-8 col-span-full">' + esc(e.message || 'فشل التحميل') + '</div>';
  }
}

// الملفات بتتجاب مرة واحدة، والبحث بيصفّي اللي في الإيد.
// البحث بينده الخادم مع كل حرف كان هيبعت طلب لكل ضغطة زرار.
let _archiveDocs = [];

function renderArchive() {
  const grid = document.getElementById('archive-grid');
  if (!grid) return;
  const term = (document.getElementById('archive-search')?.value || '').trim().toLowerCase();
  const docs = !term ? _archiveDocs : _archiveDocs.filter(d =>
    [d.title, d.file_name, d.owner_name].some(v => (v || '').toLowerCase().includes(term)));

  if (!docs.length) {
    grid.innerHTML = _archiveDocs.length
      ? '<div class="text-center text-slate-500 py-8 col-span-full">مفيش ملف مطابق لـ«' + esc(term) + '»</div>'
      : '<div class="text-center text-slate-500 py-8 col-span-full">لا توجد مستندات. ارفع أول مستند <b>📤 رفع مستند</b></div>';
    return;
  }
  try {
    grid.innerHTML = docs.map(d => {
      const isImage = (d.mime_type || '').startsWith('image/');
      const sizeKB = d.file_size ? Math.round(d.file_size / 1024) : 0;
      const dateStr = d.uploaded_at ? new Date(d.uploaded_at).toLocaleString(LOC()) : '';
      const entityLabels = { employee: '👤 موظف', lead: '🎯 ليد', transaction: '💰 عملية', property: '🏠 عقار', contract: '📜 عقد', general: '📋 عام' };
      return `<div class="card rounded-xl overflow-hidden border border-slate-700/40 hover:border-amber-500/40 transition-all">
        ${isImage
          ? `<a href="${esc(d.file_url)}" target="_blank" class="block aspect-video bg-slate-900 overflow-hidden"><img loading="lazy" decoding="async" src="${esc(d.file_url)}" class="w-full h-full object-cover" alt="${esc(d.title)}"/></a>`
          : `<a href="${esc(d.file_url)}" target="_blank" class="block aspect-video bg-slate-900 flex items-center justify-center text-5xl">📄</a>`
        }
        <div class="p-3">
          <div class="font-semibold text-slate-100 text-sm truncate mb-1" title="${esc(d.title)}">${esc(d.title)}</div>
          ${d.owner_name ? `<div class="text-[11px] text-amber-400/90 truncate mb-1" title="صاحب الملف">👤 ${esc(d.owner_name)}</div>` : ''}
          <div class="text-[10px] text-slate-500 mb-2">${esc(entityLabels[d.entity_type] || d.entity_type)} · ${esc(d.category || 'other')} · ${sizeKB}KB</div>
          <div class="text-[10px] text-slate-600 truncate">${esc(d.file_name)}</div>
          <div class="text-[10px] text-slate-600 mb-2">${dateStr}</div>
          <div class="flex gap-2">
            ${d.entity_type === 'employee' && d.entity_id
              ? `<button ${__on('click', () => { openPR('employee',(esc(d.entity_id)),(jsArg(d.owner_name || ''))) })} class="text-xs bg-slate-700/40 border border-slate-600/40 text-slate-300 rounded-lg px-3 py-1.5 hover:bg-slate-700/70" title="ملف الموظف الكامل — فيه المستندات الشخصية المحمية">🗂️</button>`
              : ''}
            <a href="${esc(d.file_url)}" target="_blank" class="flex-1 text-center text-xs bg-amber-500/15 border border-amber-500/30 text-amber-400 rounded-lg py-1.5 hover:bg-amber-500/25">📥 تحميل</a>
            <button ${__on('click', () => { deleteDocument((d.id)) })} class="text-xs bg-red-500/15 border border-red-500/30 text-red-400 rounded-lg px-3 py-1.5 hover:bg-red-500/25">🗑️</button>
          </div>
        </div>
      </div>`;
    }).join('');
  } catch (e) {
    // العرض هو اللي فشل، مش التحميل — الملفات وصلت خلاص.
    // رسالة غلط بتودّي اللي بيقراها يدوّر في المكان الغلط.
    grid.innerHTML = '<div class="text-center text-red-400 py-8 col-span-full">فشل عرض الملفات: ' + esc(e.message || '') + '</div>';
  }
}

function showUploadModal() {
  document.getElementById('upload-doc-modal').classList.remove('hidden');
}

async function deleteDocument(id) {
  if (!confirm('هل تريد حذف هذا المستند؟')) return;
  try {
    await api('/api/documents/' + id, { method: 'DELETE' });
    toast('✅ تم الحذف');
    loadArchive();
  } catch (e) { toast(e.message, 'error'); }
}

document.getElementById('upload-doc-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  const orig = btn.innerHTML; btn.disabled = true; btn.innerHTML = '⏳ جاري الرفع...';
  const progressEl = document.getElementById('up-progress');
  try {
    const fileInput = document.getElementById('up-file');
    const file = fileInput.files[0];
    if (!file) { toast('اختر ملف الأول', 'error'); btn.disabled = false; btn.innerHTML = orig; return; }
    if (file.size > 10 * 1024 * 1024) { toast('حجم الملف أكبر من 10MB', 'error'); btn.disabled = false; btn.innerHTML = orig; return; }
    // رفع الملف مباشرة للسيرفر (تخزين محلي على الـ VPS)
    progressEl.textContent = '⏳ جاري رفع الملف للسيرفر...';
    const fd = new FormData();
    fd.append('file', file);
    fd.append('title', document.getElementById('up-title').value.trim());
    fd.append('description', document.getElementById('up-desc').value.trim() || '');
    fd.append('entity_type', document.getElementById('up-entity-type').value);
    // خانة اختيارية بتتخزّن في عمود UUID. لو المستخدم كتب فيها كلام
    // عادي، PostgreSQL بيرجّع 22P02 وهو خطأ مالوش أي معنى ليه.
    const entityId = document.getElementById('up-entity-id').value.trim();
    if (entityId && !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(entityId)) {
      toast('خانة "ID المرتبط" لازم تكون UUID أو تسيبها فاضية', 'error');
      document.getElementById('up-entity-id').focus();
      return;
    }
    fd.append('entity_id', entityId);
    fd.append('category', document.getElementById('up-category').value);
    // كان مكتوب `token` وهو متغير مش موجود — فالرفع كان بيقع بـ
    // ReferenceError قبل ما يبعت أي حاجة. الاسم الصح accessToken.
    const upResp = await fetch('/api/documents', {
      method: 'POST', body: fd,
      headers: { 'Authorization': 'Bearer ' + accessToken },
    });
    if (!upResp.ok) { const e = await upResp.json().catch(()=>({})); throw new Error(e.message || 'فشل الرفع'); }
    progressEl.textContent = '✅ تم الرفع.';
    toast('✅ تم رفع المستند بنجاح');
    document.getElementById('upload-doc-modal').classList.add('hidden');
    e.target.reset();
    progressEl.textContent = '';
    loadArchive();
  } catch (err) {
    progressEl.textContent = '';
    toast(err.message || 'فشل الرفع', 'error');
  } finally {
    btn.disabled = false; btn.innerHTML = orig;
  }
});

// ─── Employee Profile ───
async function openEmployeeProfile(empId) {
  const modal = document.getElementById('emp-profile-modal');
  const content = document.getElementById('emp-profile-content');
  content.innerHTML = '<div class="text-center text-slate-500 py-10">⏳ جاري التحميل...</div>';
  modal.classList.remove('hidden');
  try {
    const data = await api('/api/admin/employees/' + empId + '/profile');
    const e = data.employee || {};
    const stats = data.stats_30d || {};
    const badges = data.badges || [];
    const recent = data.recent_leads || [];
    const rank = data.rank || {};
    const rating = data.rating || {};
    const notes = data.notes || [];
    const returns = data.returns || [];
    const color = e.avatar_color || '#2563EB';
    const initial = (e.full_name || e.email || '?').charAt(0).toUpperCase();
    const xpPct = Math.min(100, (e.current_xp || 0) / 10);
    const lvlNext = ((e.level || 1) * 1000);
    const statusLight = e.is_locked ? '🔒' : (e.is_active === false ? '⚫' : '🟢');

    const daily = data.daily_breakdown || {};
    const dayKeys = Object.keys(daily).sort();
    const maxDay = Math.max(1, ...dayKeys.map(d => daily[d].xp));
    const sparkBars = dayKeys.slice(-14).map(d => {
      const h = Math.max(2, (daily[d].xp / maxDay) * 40);
      return `<div title="${d}: ${daily[d].xp} XP" style="width:14px;height:${h}px;background:linear-gradient(180deg,#3B82F6,#2563EB);border-radius:3px"></div>`;
    }).join('');

    content.innerHTML = `
      <div class="flex justify-between items-start mb-4">
        <div class="flex items-center gap-4">
          <div class="w-20 h-20 rounded-2xl flex items-center justify-center text-white font-bold text-3xl" style="background:${color};box-shadow:0 0 24px ${color}66">${initial}</div>
          <div>
            <div class="flex items-center gap-2 mb-1">
              <h2 class="text-2xl font-bold text-slate-100">${esc(e.full_name || '—')}</h2>
              <span>${statusLight}</span>
            </div>
            <div class="text-sm text-amber-400 font-semibold">${esc(e.title || 'مبتدئ')}</div>
            <div class="text-xs text-slate-500">${esc(e.email || '')} · ${esc(e.role || 'agent')}</div>
          </div>
        </div>
        <button ${__on('click', () => { document.getElementById('emp-profile-modal').classList.add('hidden') })} class="text-slate-500 hover:text-red-400 text-2xl">✕</button>
      </div>

      <!-- Top stats row -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <div class="rounded-xl p-3 bg-amber-500/10 border border-amber-500/25 text-center">
          <div class="text-2xl font-bold text-amber-400">Lv ${e.level || 1}</div>
          <div class="text-[10px] text-slate-500 mt-1">المستوى</div>
        </div>
        <div class="rounded-xl p-3 bg-blue-500/10 border border-blue-500/25 text-center">
          <div class="text-2xl font-bold text-blue-400">${(e.total_xp || 0).toLocaleString()}</div>
          <div class="text-[10px] text-slate-500 mt-1">XP إجمالي</div>
        </div>
        <div class="rounded-xl p-3 bg-green-500/10 border border-green-500/25 text-center">
          <div class="text-2xl font-bold text-green-400">${e.total_deals || 0}</div>
          <div class="text-[10px] text-slate-500 mt-1">صفقات</div>
        </div>
        <div class="rounded-xl p-3 bg-purple-500/10 border border-purple-500/25 text-center">
          <div class="text-2xl font-bold text-purple-400">${(e.syb_coins || 0).toLocaleString()}</div>
          <div class="text-[10px] text-slate-500 mt-1">عملات</div>
        </div>
      </div>

      <!-- XP Progress -->
      <div class="mb-5">
        <div class="flex justify-between text-xs text-slate-500 mb-1">
          <span>تقدم المستوى</span>
          <span>${e.current_xp || 0} / ${lvlNext}</span>
        </div>
        <div class="h-3 bg-slate-800/50 rounded-full overflow-hidden">
          <div class="h-full" style="width:${xpPct}%;background:linear-gradient(90deg,#3B82F6,#2563EB,#1E3A8A)"></div>
        </div>
      </div>

      <!-- Rank + Streak + Active Leads -->
      <div class="grid grid-cols-3 gap-3 mb-5">
        <div class="card rounded-lg p-3 text-center">
          <div class="text-lg font-bold text-amber-400">${rank.rank ? '#' + rank.rank : '—'}</div>
          <div class="text-[10px] text-slate-500">الترتيب${rank.total_employees ? ` من ${rank.total_employees}` : ''}</div>
        </div>
        <div class="card rounded-lg p-3 text-center">
          <div class="text-lg font-bold text-orange-400">🔥 ${e.daily_streak || 0}</div>
          <div class="text-[10px] text-slate-500">يوم متواصل</div>
        </div>
        <div class="card rounded-lg p-3 text-center">
          <div class="text-lg font-bold text-cyan-400">${data.active_leads_count || 0}</div>
          <div class="text-[10px] text-slate-500">ليدز نشطة</div>
        </div>
      </div>

      <!-- 30-day stats -->
      <div class="card rounded-xl p-4 mb-5">
        <h3 class="font-bold text-amber-400 mb-3 text-sm">📊 أداء آخر 30 يوم</h3>
        <div class="grid grid-cols-4 gap-2 text-center mb-4">
          <div><div class="text-xl font-bold text-blue-400">${stats.messages_sent || 0}</div><div class="text-[10px] text-slate-500">رسالة</div></div>
          <div><div class="text-xl font-bold text-cyan-400">${stats.calls_made || 0}</div><div class="text-[10px] text-slate-500">مكالمة</div></div>
          <div><div class="text-xl font-bold text-green-400">${stats.deals_closed || 0}</div><div class="text-[10px] text-slate-500">صفقة</div></div>
          <div><div class="text-xl font-bold text-purple-400">${stats.meetings_booked || 0}</div><div class="text-[10px] text-slate-500">ميتنج</div></div>
        </div>
        ${dayKeys.length ? `
          <div class="text-[10px] text-slate-500 mb-1">XP اليومي (آخر 14 يوم)</div>
          <div class="flex items-end gap-1 h-12">${sparkBars}</div>
        ` : '<div class="text-xs text-slate-500 text-center py-2">لا توجد بيانات يومية</div>'}
      </div>

      <!-- Badges -->
      <div class="card rounded-xl p-4 mb-5">
        <h3 class="font-bold text-amber-400 mb-3 text-sm">🏆 الإنجازات (${badges.length})</h3>
        ${badges.length ? `
          <div class="grid grid-cols-3 md:grid-cols-6 gap-2">
            ${badges.map(b => {
              const info = b.badges || {};
              return `<div class="rounded-lg p-3 bg-amber-500/10 border border-amber-500/25 text-center" title="${esc(info.description || '')}">
                <div class="text-2xl mb-1">${esc(info.icon || '🏆')}</div>
                <div class="text-[10px] font-bold text-amber-400">${esc(info.name || 'إنجاز')}</div>
              </div>`;
            }).join('')}
          </div>
        ` : '<div class="text-xs text-slate-500 text-center py-3">لم يحصل على شارات بعد</div>'}
      </div>

      <!-- التقييم -->
      <div class="card rounded-xl p-4 mb-5">
        <div class="flex items-center justify-between">
          <h3 class="font-bold text-amber-400 text-sm">⭐ تقييم الأداء</h3>
          <div class="text-xl" style="color:#F4C962" title="${rating.label||''}">${'★'.repeat(rating.stars||0)}${'☆'.repeat(5-(rating.stars||0))}</div>
        </div>
        <div class="text-xs text-slate-400 mt-1">${rating.label||'—'} · ${returns.length} مرة إرجاع${returns.length>1?' ⚠️ (أكثر من مرة)':''}</div>
      </div>

      <!-- سجل الإرجاع -->
      <div class="card rounded-xl p-4 mb-5">
        <div class="flex items-center justify-between mb-3">
          <h3 class="font-bold text-amber-400 text-sm">↩️ سجل إرجاع الليدز (${returns.length})</h3>
          <button ${__on('click', () => { returnEmpLeads((e.id), (jsArg(e.full_name))) })} class="text-[11px] px-2 py-1 rounded bg-red-500/15 text-red-400 hover:bg-red-500/25">↩️ إرجاع كل ليدزه</button>
        </div>
        ${returns.length ? `<div class="space-y-1 max-h-40 overflow-y-auto">${returns.map(rt=>`
          <div class="text-xs bg-slate-800/30 rounded-lg p-2 flex justify-between">
            <span class="text-slate-400">${rt.reason?esc(rt.reason):'بدون سبب'}</span>
            <span class="text-slate-500">${new Date(rt.returned_at).toLocaleString(LOC())}</span>
          </div>`).join('')}</div>` : '<div class="text-xs text-slate-500 text-center py-2">لم يُرجَع منه أي ليد</div>'}
      </div>

      <!-- ملاحظات الموظف -->
      <div class="card rounded-xl p-4 mb-5">
        <h3 class="font-bold text-amber-400 mb-3 text-sm">📝 ملاحظاته (${notes.length})</h3>
        ${notes.length ? `<div class="space-y-2 max-h-60 overflow-y-auto">${notes.map(n=>`
          <div class="text-xs bg-slate-800/30 rounded-lg p-2">
            <div class="text-slate-200 whitespace-pre-wrap">${esc(n.note_text||'')}</div>
            <div class="text-[10px] text-slate-500 mt-1">${(n.leads&&(n.leads.name||n.leads.phone))?('👤 '+esc(n.leads.name||n.leads.phone)+' · '):''}${new Date(n.created_at).toLocaleString(LOC())}</div>
          </div>`).join('')}</div>` : '<div class="text-xs text-slate-500 text-center py-2">لا توجد ملاحظات</div>'}
      </div>

      <!-- Recent leads -->
      <div class="card rounded-xl p-4">
        <h3 class="font-bold text-amber-400 mb-3 text-sm">📞 آخر ليدز</h3>
        ${recent.length ? `
          <div class="space-y-2">
            ${recent.map(l => `
              <div class="flex items-center justify-between text-xs bg-slate-800/30 rounded-lg p-2">
                <div class="flex-1 min-w-0">
                  <div class="font-semibold text-slate-200 truncate">${esc(l.name || l.phone || '—')}</div>
                  <div class="text-[10px] text-slate-500">${esc(l.phone || '')}</div>
                </div>
                <span class="chip status-${l.status || 'new'}">${esc(l.status || 'new')}</span>
              </div>
            `).join('')}
          </div>
        ` : '<div class="text-xs text-slate-500 text-center py-3">لا توجد ليدز حديثة</div>'}
      </div>
    `;
  } catch (err) {
    content.innerHTML = `<div class="text-center text-red-400 py-10">فشل التحميل: ${esc(err.message || '')}</div>`;
  }
}

function esc(s) {
  const d = document.createElement('div'); d.textContent = s || ''; return d.innerHTML;
}

// نص آمن جوّه خاصية onclick في HTML مبني بالنص.
//
// النمط اللي كان مستخدم — '${name.replace(/'/g,"\\'")}' — بيهرّب
// الشرطة العليا بس. اسم موظف فيه علامة تنصيص مزدوجة (")
// بيقفل خاصية onclick="..." بدري ويخلّي باقي الاسم HTML، يعني
// أي حد يقدر يحط سكربت في اسمه.
//
// JSON.stringify بيعمل هروب لجافاسكربت (وبيحط التنصيص بنفسه)،
// وبعديها بنهرب HTML بإيدنا. المتصفح بيفك ترميز HTML الأول وبعدين
// يفسّر جافاسكربت، فالترتيب ده صح.
//
// ⚠️ **الدالة دي كانت مكسورة، وكسرت ٩ أزرار في النظام.**
//
// كانت `return esc(JSON.stringify(...))` — والتعليق القديم كان
// بيقول إن `esc` بتهرب علامة التنصيص. **وده غلط.** `esc` شغّالة
// بـ`textContent → innerHTML`، والمتصفح في التحويل ده بيهرب
// `&` و`<` و`>` **بس** — علامة التنصيص بتفضل زي ما هي، لأنها
// مش محتاجة هروب جوّه *نص* عادي (محتاجة جوّه *خاصية* بس).
//
// النتيجة كانت:
//     onclick="sendToAgent("حلّل الوضع")"
//                          ↑ الخاصية بتتقفل هنا
// فالـonclick بيبقى `sendToAgent(` — كود ناقص، والضغط مابيعملش
// **أي حاجة**. من غير خطأ في الكونسول كمان، فالبق فضل مخفي.
//
// الأزرار المتأثرة: الأسئلة السريعة بتاعة صائب · تعديل مشروع ·
// قفل/حذف موظف · إرجاع ليدز موظف · حضور موظف · ويب هوك · طلب PR.
//
// ⚠️ الاستعمال **من غير** علامات تنصيص حواليه:
//     onclick="fn(${jsArg(name)})"
// ولو بتحط القيمة بـsetAttribute استخدم JSON.stringify لوحده —
// القيمة ساعتها مابتعديش على مفسّر HTML أصلاً.
function jsArg(s) {
  // الترتيب مهم: `&` الأول وإلا هنهرب الهروب بتاعنا.
  return JSON.stringify(String(s ?? ''))
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

// ─── Manual Lead Entry ───
async function showAddLeadModal() {
  document.getElementById('add-lead-title').textContent = '➕ إضافة ليد جديد يدوياً';
  document.getElementById('add-lead-submit-btn').textContent = '✅ إنشاء الليد';
  document.getElementById('al-id').value = '';
  document.getElementById('add-lead-form').reset();

  const sel = document.getElementById('al-assigned');
  sel.innerHTML = '<option value="">— تلقائي (بالتناوب) —</option>';
  try {
    const r = await api('/api/admin/employees');
    const agents = (r.employees || []).filter(e => !e.is_locked);
    agents.forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = `${a.full_name} (${a.email})`;
      sel.appendChild(opt);
    });
  } catch (e) {}
  document.getElementById('add-lead-modal').classList.remove('hidden');
}

async function ensureLeadFormLists() {
  if (window._leadListsLoaded) return;
  try {
    const dd = await api('/api/developers?slim=1');
    const dl = document.getElementById('al-dev-list');
    if (dl) dl.innerHTML = (dd.developers || []).map(d => `<option value="${(d.name || '').replace(/"/g, '&quot;')}"></option>`).join('');
  } catch (e) {}
  try {
    const od = await api('/api/offplan');
    window._offplanNameToId = {}; window._offplanIdToName = {};
    let html = '';
    (od.projects || []).forEach(p => {
      window._offplanNameToId[p.name] = p.id;
      window._offplanIdToName[p.id] = p.name;
      html += `<option value="${(p.name || '').replace(/"/g, '&quot;')}"></option>`;
    });
    const ol = document.getElementById('al-offplan-list');
    if (ol) ol.innerHTML = html;
  } catch (e) {}
  window._leadListsLoaded = true;
}

async function openEditLead(leadId) {
  const form = document.getElementById('add-lead-form');
  form.reset();
  await ensureLeadFormLists();
  
  document.getElementById('add-lead-title').textContent = '✏️ تعديل بيانات الليد';
  document.getElementById('add-lead-submit-btn').textContent = '💾 حفظ التعديلات';
  document.getElementById('al-id').value = leadId;

  const sel = document.getElementById('al-assigned');
  sel.innerHTML = '<option value="">— تلقائي (بالتناوب) —</option>';
  try {
    const r = await api('/api/admin/employees');
    const agents = (r.employees || []).filter(e => !e.is_locked);
    agents.forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = `${a.full_name} (${a.email})`;
      sel.appendChild(opt);
    });
  } catch (e) {}

  try {
    const res = await api('/api/leads/' + leadId);
    const lead = res.lead || {};
    
    document.getElementById('al-name').value = lead.name || '';
    document.getElementById('al-phone').value = lead.phone || '';
    document.getElementById('al-email').value = lead.email || '';
    document.getElementById('al-source').value = lead.source || 'manual';
    document.getElementById('al-status').value = lead.status || 'new';
    document.getElementById('al-assigned').value = lead.assigned_to || '';
    document.getElementById('al-budget').value = lead.budget || '';
    document.getElementById('al-location').value = lead.preferred_location || '';
    document.getElementById('al-prop-type').value = lead.property_type || '';
    if(document.getElementById('al-developer')) document.getElementById('al-developer').value = lead.developer || '';
    if(document.getElementById('al-offplan')) document.getElementById('al-offplan').value = (window._offplanIdToName && lead.offplan_project_id) ? (window._offplanIdToName[lead.offplan_project_id]||'') : '';
    if(document.getElementById('al-campaign')) document.getElementById('al-campaign').value = lead.utm_campaign || '';
    document.getElementById('al-notes').value = lead.notes || '';
    
    document.getElementById('add-lead-modal').classList.remove('hidden');
  } catch (err) {
    toast('فشل تحميل بيانات الليد: ' + err.message, 'error');
  }
}

document.getElementById('add-lead-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = document.getElementById('al-id').value;
  const btn = document.getElementById('add-lead-submit-btn');
  btn.disabled = true;
  const orig = btn.innerHTML;
  btn.innerHTML = editId ? '⏳ جاري الحفظ...' : '⏳ جاري الإنشاء...';
  try {
    const body = {
      name: document.getElementById('al-name').value.trim(),
      phone: (function(){var p=document.getElementById('al-phone').value.trim();var c=(document.getElementById('al-ccode')||{}).value||'';if(p&&!p.startsWith('+')&&c)p=c+p.replace(/^0+/,'');return p;})(),
      email: document.getElementById('al-email').value.trim() || null,
      source: document.getElementById('al-source').value,
      status: document.getElementById('al-status').value,
      assigned_to: document.getElementById('al-assigned').value || null,
      budget: parseFloat(document.getElementById('al-budget').value) || null,
      preferred_location: document.getElementById('al-location').value.trim() || null,
      property_type: document.getElementById('al-prop-type').value || null,
      developer: (document.getElementById('al-developer')||{}).value ? document.getElementById('al-developer').value.trim() : null,
      offplan_project_id: (function(){var v=(document.getElementById('al-offplan')||{}).value;v=v?v.trim():'';return (window._offplanNameToId&&window._offplanNameToId[v])||null;})(),
      utm_campaign: (document.getElementById('al-campaign')||{}).value ? document.getElementById('al-campaign').value.trim() : null,
      utm_campaign: (document.getElementById('al-campaign')||{}).value ? document.getElementById('al-campaign').value.trim() : null,
      notes: document.getElementById('al-notes').value.trim() || null,
    };
    if (!body.name || !body.phone) {
      toast('الاسم والموبايل مطلوبين', 'error');
      btn.disabled = false; btn.innerHTML = orig;
      return;
    }
    
    if (editId) {
      await api('/api/leads/' + editId, { method: 'PATCH', body });
      toast('✅ تم تحديث الليد بنجاح');
      EMP_NAMES = null;
      if (typeof ldCurrentId !== 'undefined' && editId === ldCurrentId) loadLeadDetail(editId);
    } else {
      // ⚠️ الرقم المكرر بيرجع 200 (مش 201) والليد بيفضل عند صاحبه.
      // كنا بنقول «تم الإنشاء ✅» في الحالتين — فالمندوب يضيف رقم،
      // يشوف نجاح، وبعدين مايلاقيش الليد في قايمته ولا يقدر يعدّله
      // (مش بتاعه = 403). دلوقتي بنقول رسالة السيرفر زي ما هي.
      const r = await api('/api/leads', { method: 'POST', body, raw: true });
      const created = r._status === 201;
      const lead = r.data || {};
      if (created) {
        toast('✅ تم إنشاء الليد بنجاح');
      } else {
        const me = (currentUser && (currentUser.employee || currentUser)) || {};
        const mine = lead.assigned_to && lead.assigned_to === me.id;
        toast(r.message || 'الرقم ده موجود عندنا خلاص', 'warn');
        // ⚠️ الرقم المكرر بيحدّث **الليد القديم** — وترتيب القايمة
        // بالأحدث إنشاءً، يعني بيفضل مكانه القديم في آخر الصفحات
        // والمستخدم يفتكر إن الإضافة ضاعت. بنوديه على الليد على طول
        // بدل ما يدوّر عليه.
        if (lead.id && (mine || currentRole() === 'admin' || currentRole() === 'manager')) {
          document.getElementById('add-lead-modal').classList.add('hidden');
          e.target.reset();
          openLeadDetail(lead.id);
          btn.disabled = false; btn.innerHTML = orig;
          return;
        }
      }
    }
    
    document.getElementById('add-lead-modal').classList.add('hidden');
    e.target.reset();
    if (typeof loadLeads === 'function') loadLeads();
  } catch (err) {
    toast(err.message || 'فشل العملية', 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = orig;
  }
});

async function toggleLockEmployee(id, isCurrentlyLocked, name) {
  const willLock = !isCurrentlyLocked;
  // Optimistic UI — update the clicked button immediately
  const btn = event && event.currentTarget;
  if (btn) {
    btn.innerHTML = willLock ? '🔒' : '🔓';
    btn.title = willLock ? 'مقفول — اضغط لفتح الموظف' : 'اقفل دخول الموظف';
    btn.className = `p-2 rounded-lg ${willLock ? 'bg-red-500/20 text-red-400' : 'hover:bg-amber-500/20 text-slate-500 hover:text-amber-400'} transition cursor-pointer`;
    btn.disabled = true;
  }
  try {
    const path = `/api/admin/employees/${id}/${willLock ? 'lock' : 'unlock'}`;
    await api(path, { method: 'POST', body: {} });
    toast(willLock ? `🔒 تم قفل "${name}"` : `🔓 تم فتح "${name}"`);
    // Update the onclick to reflect new state (so next click does the reverse)
    if (btn) {
      btn.disabled = false;
      // ⚠️ كان `setAttribute('onclick', ...)` — والـCSP بيمنع أي
      // معالج inline على /admin، فالضغطة التانية على الزرار كانت
      // مابتعملش حاجة خالص. `__bind` بيسجّل الدالة في جدول التفويض.
      window.__bind(btn, 'click', function () {
        toggleLockEmployee(id, willLock, name);
      });
    }
  } catch (err) {
    // Revert on error
    if (btn) {
      btn.innerHTML = isCurrentlyLocked ? '🔒' : '🔓';
      btn.disabled = false;
    }
    toast(err.message || 'فشل التغيير', 'error');
  }
}

function openEditEmployee(emp) {
  $('#edit-emp-id').value = emp.id;
  $('#edit-emp-name').value = emp.full_name || '';
  $('#edit-emp-email').value = emp.email || '';
  // ⚠️ قايمة الرتب فيها sales_agent/manager/admin بس — مفيش «owner».
  // لو الحساب owner والقايمة مافيهاش الخيار، تعيين .value='owner'
  // بيفشل بصمت، فالحفظ بيبعت رتبة تانية و**بيخفّض المالك من غير قصد**
  // (حصل فعلاً لحساب حسين). الحل: نضيف الرتبة الحالية كخيار لو مش
  // موجودة، فتدوّر صح وماتتغيّرش إلا لو الأدمن غيّرها بإيده.
  const roleSel = $('#edit-emp-role');
  const r = emp.role || 'sales_agent';
  if (roleSel && ![...roleSel.options].some((o) => o.value === r)) {
    const opt = document.createElement('option');
    opt.value = r;
    opt.textContent = r === 'owner' ? 'مالك النظام (owner)' : r;
    roleSel.appendChild(opt);
  }
  roleSel.value = r;
  $('#edit-emp-title').value = emp.title || '';
  $('#edit-emp-password').value = '';
  $('#edit-employee-modal').classList.remove('hidden');
}

$('#edit-employee-form')?.addEventListener('submit', async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true; btn.textContent = '⏳ جاري الحفظ...';
  const id = $('#edit-emp-id').value;
  const body = {
    full_name: $('#edit-emp-name').value.trim(),
    email: $('#edit-emp-email').value.trim(),
    role: $('#edit-emp-role').value,
    title: $('#edit-emp-title').value.trim() || undefined,
  };
  const newPass = $('#edit-emp-password').value;
  if (newPass && newPass.length >= 6) body.password = newPass;
  try {
    await api('/api/admin/employees/' + id, { method: 'PATCH', body });
    toast('✅ تم تعديل بيانات الموظف');
    $('#edit-employee-modal').classList.add('hidden');
    loadTeam();
  } catch (err) { toast(err.message, 'error'); }
  finally { btn.disabled = false; btn.textContent = '💾 حفظ التعديلات'; }
});

async function toggleEmpMode(empId, toPro) {
  try {
    await api(`/api/admin/employees/${empId}`, {
      method: 'PATCH',
      body: { professional_mode: toPro },
    });
    toast(toPro ? '💼 تم التبديل للوضع الاحترافي' : '🎮 تم التبديل لوضع اللعب');
    loadTeam();
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// ATTENDANCE (Admin)
// ============================================================
// Set default date to today
(() => {
  const d = $('#att-date');
  if (d) d.value = new Date().toISOString().split('T')[0];
})();

async function loadAttendanceTab() {
  loadMyAttendance();
  const role = currentRole();
  const adminBlock = document.getElementById('att-admin-block');
  if (role === 'admin' || role === 'manager') {
    if (adminBlock) adminBlock.classList.remove('hidden');
    loadAdminAttendance();
  } else if (adminBlock) {
    adminBlock.classList.add('hidden');
  }
}

function _attFmt(iso) {
  if (!iso) return '\u2014';
  try { const d = new Date((iso.includes('Z') || iso.includes('+')) ? iso : iso + 'Z');
    return d.toLocaleTimeString(LOC(), { hour: '2-digit', minute: '2-digit' }); } catch (e) { return '\u2014'; }
}

async function loadMyAttendance() {
  const st = document.getElementById('my-att-status');
  const meta = document.getElementById('my-att-meta');
  const inBtn = document.getElementById('my-att-checkin');
  const outBtn = document.getElementById('my-att-checkout');
  if (!st) return;
  try {
    const data = await api('/api/attendance/status');
    const rec = data.record || {};
    if (data.status === 'checked_in') {
      st.textContent = '\ud83d\udfe2 حاضر';
      meta.textContent = 'سجّلت حضور ' + _attFmt(rec.check_in);
      inBtn && inBtn.classList.add('hidden');
      outBtn && outBtn.classList.remove('hidden');
    } else if (data.status === 'checked_out') {
      st.textContent = '\u2705 خلّصت النهاردة';
      meta.textContent = 'حضور ' + _attFmt(rec.check_in) + ' \u00b7 انصراف ' + _attFmt(rec.check_out) + (rec.hours_worked ? (' \u00b7 ' + rec.hours_worked + ' ساعة') : '');
      inBtn && inBtn.classList.add('hidden');
      outBtn && outBtn.classList.add('hidden');
    } else {
      st.textContent = '\u26aa لسه ماسجلتش حضور';
      meta.textContent = '';
      inBtn && inBtn.classList.remove('hidden');
      outBtn && outBtn.classList.add('hidden');
    }
  } catch (e) { st.textContent = '\u2014'; }
}

async function doCheckin() {
  const btn = document.getElementById('my-att-checkin');
  if (btn) btn.disabled = true;
  const send = async (coords) => {
    try { await api('/api/attendance/checkin', { method: 'POST', body: coords || {} }); toast('\u2705 تم تسجيل الحضور'); loadMyAttendance(); }
    catch (err) { toast(err.message, 'error'); }
    finally { if (btn) btn.disabled = false; }
  };
  // ⚠️ الموقع **مساعد مش شرط**. الكمبيوتر المكتبي مافيهوش GPS —
  // الموقع بييجي من الواي فاي أو الـIP ودقته بالكيلومترات، فالسيرفر
  // بيرفضه. بنبعته لو جه بسرعة، ولو مجاش بنسجّل من غيره.
  //
  // والمهلة نزلت من ٨ ثواني لـ٣: الموظف بيدوس «سجّل حضور» ويقعد
  // مستني ٨ ثواني على حاجة مش هتيجي أصلاً على الديسكتوب، فيفتكر
  // إن الزرار واقف ويدوس تاني.
  //
  // ⚠️ `sent` بيمنع الإرسال مرتين: لو المتصفح نده النجاح والفشل
  // مع بعض (بيحصل مع بعض النسخ)، الموظف كان هيسجّل حضورين.
  if (!navigator.geolocation) { send({}); return; }
  let sent = false;
  const once = (coords) => { if (!sent) { sent = true; send(coords); } };
  navigator.geolocation.getCurrentPosition(
    p => once({ latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy }),
    () => once({}),
    { enableHighAccuracy: true, timeout: 3000, maximumAge: 60000 });
}

async function doCheckout() {
  const btn = document.getElementById('my-att-checkout');
  if (btn) btn.disabled = true;
  try { await api('/api/attendance/checkout', { method: 'POST' }); toast('\ud83d\udc4b تم تسجيل الانصراف'); loadMyAttendance(); }
  catch (err) { toast(err.message, 'error'); }
  finally { if (btn) btn.disabled = false; }
}

async function loadAdminAttendance() {
  const date = $('#att-date')?.value || new Date().toISOString().split('T')[0];
  try {
    const data = await api('/api/admin/attendance?date=' + date);
    const records = data.records || [];
    window._attCache = records;
    const present = records.filter(r => r.check_in).length;
    const stillWorking = records.filter(r => r.check_in && !r.check_out).length;
    const checkedOut = records.filter(r => r.check_out).length;
    const lateCount = records.filter(r => r.status === 'late').length;
    const totalHours = records.reduce((sum, r) => sum + (parseFloat(r.hours_worked) || 0), 0);
    const avgHours = checkedOut > 0 ? (totalHours / checkedOut).toFixed(1) : '0';
    if ($('#att-present')) $('#att-present').textContent = present;
    if ($('#att-absent')) $('#att-absent').textContent = '—';
    if ($('#att-late')) $('#att-late').textContent = lateCount;
    if ($('#att-avg-hours')) $('#att-avg-hours').textContent = avgHours;
    const pct = present ? Math.round((lateCount / present) * 100) : 0;
    const summary = present ? `
      <div class="card rounded-xl p-3 mb-3 flex flex-wrap items-center gap-x-6 gap-y-1 text-sm">
        <span class="text-slate-300">📊 <b>${present}</b> حاضر</span>
        <span class="text-green-400">🟢 <b>${stillWorking}</b> في الشغل</span>
        <span class="text-slate-400">⏏️ <b>${checkedOut}</b> انصرف</span>
        <span class="text-red-400">⏰ <b>${lateCount}</b> متأخر (${pct}%)</span>
        <span class="text-crm-primary">⌀ <b>${avgHours}</b> ساعة متوسط</span>
      </div>` : '';
    $('#attendance-list').innerHTML = summary + (records.length ? records.map(r => {
      const emp = r.employees || {};
      const initial = (emp.full_name || '?')[0].toUpperCase();
      const color = emp.avatar_color || '#2563EB';
      const checkInTime = r.check_in ? new Date(r.check_in).toLocaleTimeString(LOC(), {hour:'2-digit', minute:'2-digit'}) : '—';
      const checkOutTime = r.check_out ? new Date(r.check_out).toLocaleTimeString(LOC(), {hour:'2-digit', minute:'2-digit'}) : '—';
      const hrsNum = parseFloat(r.hours_worked) || 0;
      const hours = r.hours_worked ? hrsNum.toFixed(1) + ' ساعة' : 'لا يزال في العمل';
      const working = r.check_in && !r.check_out;
      const isLate = r.status === 'late';
      const barPct = Math.min(100, Math.round((hrsNum / 8) * 100));
      const edge = isLate ? '#ef4444' : (working ? '#22c55e' : '#64748b');
      const statusBadge = r.check_out
        ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-500/20 text-slate-400 border border-slate-500/30">انصرف</span>'
        : '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-green-500/20 text-green-400 border border-green-500/30 animate-pulse">في الشغل</span>';
      const lateBadge = isLate ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/30">⏰ متأخر</span>' : '';
      const locStatus = r.location_status || (r.gps_verified ? 'in_office' : (r.gps_distance_m != null ? 'outside_office' : 'no_gps'));
      const locMap = {
        in_office:      { t: '✅ بالمكتب',      c: 'bg-green-500/20 text-green-400 border-green-500/30' },
        outside_office: { t: '🚩 خارج المكتب',  c: 'bg-red-500/20 text-red-400 border-red-500/30' },
        gps_weak:       { t: '⚠️ إشارة ضعيفة',  c: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/30' },
        no_gps:         { t: '📵 بدون GPS',      c: 'bg-slate-500/20 text-slate-400 border-slate-500/30' },
      };
      const loc = locMap[locStatus] || locMap.no_gps;
      const locBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold border ${loc.c}">${loc.t}</span>`;
      const dot = working ? '<span style="position:absolute;bottom:-1px;left:-1px;width:11px;height:11px;border-radius:50%;background:#22c55e;border:2px solid #0b1020"></span>' : '';
      return `
      <div ${__on('click', () => { viewEmployeeAttendance((r.employee_id),(jsArg(emp.full_name))) })} class="card rounded-xl p-4 flex items-center gap-4 cursor-pointer hover:bg-crm-surface/40 transition" style="border-right:4px solid ${edge}">
        <div style="position:relative" class="shrink-0">
          <div class="w-10 h-10 rounded-full flex items-center justify-center text-white font-bold" style="background:${color}; box-shadow:0 0 10px ${color}44">${initial}</div>${dot}
        </div>
        <div class="flex-1 min-w-0">
          <div class="font-semibold text-slate-200">${esc(emp.full_name || '—')} ${lateBadge}</div>
          <div class="text-xs text-slate-500">${esc(emp.email || '')} · ${emp.role || ''}</div>
          <div class="mt-1 flex items-center gap-2">${locBadge}</div>
          <div class="mt-2 h-1.5 rounded-full bg-slate-700/40 overflow-hidden" title="${hrsNum.toFixed(1)} / 8"><div style="width:${barPct}%;height:100%;background:${edge}"></div></div>
        </div>
        <div class="grid grid-cols-3 gap-4 text-center text-sm">
          <div><div class="text-green-400 font-bold font-heading">${checkInTime}</div><div class="text-[10px] text-slate-500">وصول</div></div>
          <div><div class="text-red-400 font-bold font-heading">${checkOutTime}</div><div class="text-[10px] text-slate-500">انصراف</div></div>
          <div><div class="text-crm-primary font-bold font-heading">${hours}</div><div class="text-[10px] text-slate-500">مدة العمل</div></div>
        </div>
        <div>${statusBadge}</div>
      </div>`;
    }).join('') : '<div class="text-center text-slate-500 py-8">مفيش تسجيلات حضور في التاريخ ده.</div>');
  } catch (err) { toast(err.message, 'error'); }
}

async function viewEmployeeAttendance(empId, empName) {
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  modal.innerHTML = `<div class="card rounded-xl max-w-2xl w-full mx-4" style="max-height:85vh;overflow-y:auto"><div style="padding:20px"><h3 style="font-size:18px;font-weight:700;margin-bottom:12px;color:var(--color-primary)">🗓️ سجل حضور: ${empName||''}</h3><div id="emp-att-body" style="font-size:13px">جاري التحميل…</div><div style="margin-top:16px;text-align:left"><button ${__on('click', function (event) { this.closest('.fixed').remove() })} class="btn btn-ghost btn-sm">إغلاق</button></div></div></div>`;
  document.body.appendChild(modal);
  try {
    const data = await api('/api/admin/attendance/employee/' + empId + '?limit=90');
    const hist = data.history || [];
    const body = modal.querySelector('#emp-att-body');
    if (!hist.length) { body.innerHTML = '<div class="text-slate-500 py-4 text-center">مفيش سجلات حضور.</div>'; return; }
    const fmt = t => t ? new Date(t).toLocaleTimeString(LOC(),{hour:'2-digit',minute:'2-digit'}) : '—';
    const rows = hist.map(h => {
      const late = h.status === 'late';
      const hrs = h.hours_worked ? parseFloat(h.hours_worked).toFixed(1) : '—';
      return '<tr style="border-top:1px solid rgba(100,116,139,.2)"><td style="padding:6px 8px">'+(h.date||'—')+'</td><td style="padding:6px 8px;color:#4ade80">'+fmt(h.check_in)+'</td><td style="padding:6px 8px;color:#f87171">'+fmt(h.check_out)+'</td><td style="padding:6px 8px;font-weight:700">'+hrs+'</td><td style="padding:6px 8px">'+(late?'<span style="color:#f87171">⏰ متأخر</span>':(h.check_out?'انصرف':'حاضر'))+'</td></tr>';
    }).join('');
    const totHrs = hist.reduce((s,h)=>s+(parseFloat(h.hours_worked)||0),0).toFixed(1);
    const lateN = hist.filter(h=>h.status==='late').length;
    body.innerHTML = '<div style="margin-bottom:10px;color:var(--color-text-muted)">إجمالي '+hist.length+' يوم · '+totHrs+' ساعة · '+lateN+' تأخير</div><table style="width:100%;border-collapse:collapse"><thead><tr style="text-align:right;color:var(--color-text-muted);font-size:12px"><th style="padding:6px 8px">التاريخ</th><th style="padding:6px 8px">وصول</th><th style="padding:6px 8px">انصراف</th><th style="padding:6px 8px">ساعات</th><th style="padding:6px 8px">الحالة</th></tr></thead><tbody>'+rows+'</tbody></table>';
  } catch (err) {
    const body = modal.querySelector('#emp-att-body');
    if (body) body.innerHTML = '<div style="color:var(--color-danger)">'+err.message+'</div>';
  }
}

// ============================================================
// LEADERBOARD
// ============================================================
$('#lb-period').addEventListener('change', loadLeaderboard);

// ============================================================
// PARTNERSHIPS (الشراكات بين الموظفين)
// ============================================================
async function loadPartnerships() {
  const host = document.getElementById('pt-content');
  const inviteBtn = document.getElementById('pt-invite-btn');
  if (!host) return;
  const role = currentRole();
  host.innerHTML = '<div class="text-slate-400 text-sm">جاري التحميل...</div>';
  try {
    const data = await api('/api/partnerships/my');
    const p = data.partnership, partner = data.partner, incoming = data.incoming || [], iAm = data.i_am;
    let html = '';

    if (incoming.length) {
      html += '<div class="card-v2 mb-4" style="padding:16px;"><div class="font-bold mb-2">📨 دعوات واردة</div>';
      incoming.forEach(inv => {
        const r = inv.requester || {};
        html += `<div class="flex items-center justify-between gap-2 py-2" style="border-bottom:1px solid var(--color-divider);">
          <div><div class="font-semibold">${esc(r.full_name || r.email || 'زميل')}</div>
          <div class="text-xs text-slate-400">نسبتك: ${inv.partner_share}% · نسبته: ${inv.requester_share}%${inv.share_all ? ' · مشاركة كل الليدز' : ''}</div></div>
          <div class="flex gap-2">
            <button ${__on('click', () => { ptAct((inv.id),'accept') })} class="btn btn-primary btn-sm">قبول</button>
            <button ${__on('click', () => { ptAct((inv.id),'reject') })} class="btn btn-ghost btn-sm">رفض</button>
          </div></div>`;
      });
      html += '</div>';
    }

    if (p && p.status === 'active') {
      inviteBtn && inviteBtn.classList.add('hidden');
      const myShare = iAm === 'requester' ? p.requester_share : p.partner_share;
      const theirShare = iAm === 'requester' ? p.partner_share : p.requester_share;
      html += `<div class="card-v2 mb-4" style="padding:18px;">
        <div class="flex items-center justify-between gap-3" style="flex-wrap:wrap;">
          <div><div class="text-xs text-slate-400">شريكك الحالي</div>
          <div class="text-lg font-bold">${esc((partner && (partner.full_name || partner.email)) || '—')}</div></div>
          <div style="text-align:center;"><div class="text-xs text-slate-400">تقسيم العمولة</div>
          <div class="font-bold">إنت ${myShare}% · هو ${theirShare}%</div></div>
          <button ${__on('click', () => { ptAct((p.id),'end') })} class="btn btn-danger btn-sm">فسخ الشراكة</button>
        </div>
        <div class="mt-3 text-xs text-slate-400">${p.share_all ? '✅ مشاركة كل الليدز مفعّلة' : 'مشاركة يدوية — تشارك الليدز اللي تختارها بس'}</div>
      </div>`;
      html += `<div class="card-v2" style="padding:16px;"><div class="flex items-center justify-between mb-2">
        <div class="font-bold">الليدز المشتركة (${data.shared_count || 0})</div>
        ${!p.share_all ? `<button ${__on('click', () => { ptShareLeadPrompt() })} class="btn btn-secondary btn-sm">+ شارك ليد</button>` : ''}</div>
        <div id="pt-sharebox"></div>
        <div id="pt-shared-list" class="text-sm text-slate-400">جاري...</div></div>`;
    } else if (p && p.status === 'pending') {
      inviteBtn && inviteBtn.classList.add('hidden');
      html += `<div class="card-v2 mb-4" style="padding:18px;">
        <div class="font-bold mb-1">⏳ دعوة معلّقة</div>
        <div class="text-sm text-slate-400 mb-3">في انتظار رد ${esc((partner && (partner.full_name || partner.email)) || 'الزميل')}.</div>
        <button ${__on('click', () => { ptAct((p.id),'end') })} class="btn btn-ghost btn-sm">إلغاء الدعوة</button>
      </div>`;
    } else {
      inviteBtn && inviteBtn.classList.remove('hidden');
      if (!incoming.length) html += `<div class="card-v2" style="padding:24px; text-align:center;"><div style="font-size:34px;" class="mb-2">🤝</div>
        <div class="font-bold mb-1">لسه مفيش شراكة</div>
        <div class="text-sm text-slate-400 mb-3">ادعُ زميل تشتغلوا سوا وتتقاسموا العمولة.</div>
        <button ${__on('click', () => { openPartnerInvite() })} class="btn btn-primary btn-sm">➕ دعوة شريك</button></div>`;
    }

    host.innerHTML = html || '';
    if (p && p.status === 'active') ptLoadShared(p);
    if (role === 'admin' || role === 'manager') ptLoadOversight(host);
  } catch (err) {
    host.innerHTML = `<div class="text-red-400 text-sm">خطأ: ${esc(err.message || '')}</div>`;
  }
}

async function openPartnerInvite() {
  const host = document.getElementById('pt-content');
  if (!host) return;
  let cols = [];
  try { cols = (await api('/api/partnerships/colleagues')).colleagues || []; } catch (e) {}
  const opts = cols.map(c => `<option value="${c.id}">${esc(c.full_name || c.email)}</option>`).join('');
  host.insertAdjacentHTML('afterbegin', `
    <div class="card-v2 mb-4" id="pt-invite-form" style="padding:18px;">
      <div class="font-bold mb-3">➕ دعوة شريك</div>
      <div class="mb-3"><label class="text-xs text-slate-400">الزميل</label>
        <select id="pt-partner" class="input w-full">${opts || '<option value="">مفيش زملاء متاحين</option>'}</select></div>
      <div class="flex gap-3 mb-3" style="flex-wrap:wrap;">
        <div><label class="text-xs text-slate-400">نسبتك %</label>
          <input id="pt-my-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ${__on('input', function (event) { document.getElementById('pt-his-share').value=100-(+this.value||0) })}></div>
        <div><label class="text-xs text-slate-400">نسبة الشريك %</label>
          <input id="pt-his-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ${__on('input', function (event) { document.getElementById('pt-my-share').value=100-(+this.value||0) })}></div>
      </div>
      <label class="flex items-center gap-2 mb-3 text-sm"><input id="pt-share-all" type="checkbox"> شارك كل الليدز أوتوماتيك (بدل اليدوي)</label>
      <div class="flex gap-2">
        <button ${__on('click', () => { ptInvite() })} class="btn btn-primary btn-sm">إرسال الدعوة</button>
        <button ${__on('click', () => { loadPartnerships() })} class="btn btn-ghost btn-sm">إلغاء</button>
      </div>
    </div>`);
}

async function ptInvite() {
  const partner_id = $('#pt-partner') && $('#pt-partner').value;
  if (!partner_id) return toast('اختر زميل', 'error');
  const requester_share = +($('#pt-my-share').value || 50);
  const partner_share = +($('#pt-his-share').value || 50);
  if (Math.round(requester_share + partner_share) !== 100) return toast('مجموع النسب لازم 100%', 'error');
  try {
    await api('/api/partnerships/invite', { method: 'POST', body: {
      partner_id, requester_share, partner_share, share_all: $('#pt-share-all').checked,
    }});
    toast('تم إرسال الدعوة 🤝');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptAct(id, action) {
  try {
    await api(`/api/partnerships/${id}/${action}`, { method: 'POST' });
    toast(action === 'accept' ? 'الشراكة بقت نشطة 🎉' : action === 'reject' ? 'تم الرفض' : 'تم');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptLoadShared(p) {
  const el = document.getElementById('pt-shared-list');
  if (!el) return;
  try {
    const data = await api('/api/partnerships/shared-leads');
    const leads = data.leads || [];
    if (!leads.length) { el.innerHTML = '<div class="text-slate-400 text-sm">مفيش ليدز مشتركة لسه.</div>'; return; }
    el.innerHTML = leads.map(l => `<div class="flex items-center justify-between gap-2 py-2" style="border-bottom:1px solid var(--color-divider);">
      <div><span class="font-semibold">${esc(l.name || 'بدون اسم')}</span>
      <span class="text-xs text-slate-400" dir="ltr">${esc(l.phone || '')}</span></div>
      ${!data.share_all ? `<button ${__on('click', () => { ptUnshare((l.id)) })} class="btn btn-ghost btn-sm">إلغاء</button>` : '<span class="text-xs text-slate-400">تلقائي</span>'}
    </div>`).join('');
  } catch (err) { el.innerHTML = `<div class="text-red-400 text-sm">${esc(err.message || '')}</div>`; }
}

async function ptShareLeadPrompt() {
  const box = document.getElementById('pt-sharebox');
  if (!box) return;
  let leads = [];
  try { leads = (await api('/api/leads?per_page=200')).leads || (await api('/api/leads?per_page=200')).data || []; } catch (e) {}
  // /api/leads returns {leads:[...]} or paginated — normalize
  if (!Array.isArray(leads)) leads = [];
  const opts = leads.map(l => `<option value="${l.id}">${esc((l.name || 'بدون اسم') + ' — ' + (l.phone || ''))}</option>`).join('');
  box.innerHTML = `<div class="flex gap-2 mb-3" style="flex-wrap:wrap; align-items:flex-end;">
    <div style="flex:1; min-width:200px;"><label class="text-xs text-slate-400">اختر ليد من ليدزك</label>
      <select id="pt-lead-sel" class="input w-full">${opts || '<option value="">مفيش ليدز</option>'}</select></div>
    <button ${__on('click', () => { ptDoShare() })} class="btn btn-primary btn-sm">شارك</button>
    <button ${__on('click', () => { document.getElementById('pt-sharebox').innerHTML='' })} class="btn btn-ghost btn-sm">إغلاق</button>
  </div>`;
}

async function ptDoShare() {
  const sel = document.getElementById('pt-lead-sel');
  if (!sel || !sel.value) return toast('اختر ليد', 'error');
  try {
    await api('/api/partnerships/share-lead', { method: 'POST', body: { lead_id: sel.value } });
    toast('تمت المشاركة ✅');
    const box = document.getElementById('pt-sharebox'); if (box) box.innerHTML = '';
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptUnshare(leadId) {
  try {
    await api('/api/partnerships/unshare-lead', { method: 'POST', body: { lead_id: leadId } });
    toast('تم الإلغاء');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptLoadOversight(host) {
  try {
    const data = await api('/api/partnerships/all');
    const rows = data.partnerships || [];
    const statusAr = { active: 'نشطة', pending: 'معلّقة', ended: 'منتهية', rejected: 'مرفوضة' };
    const body = rows.length ? rows.map(r => `<tr>
      <td>${esc((r.requester && (r.requester.full_name || r.requester.email)) || '—')}</td>
      <td>${esc((r.partner && (r.partner.full_name || r.partner.email)) || '—')}</td>
      <td>${r.requester_share}% / ${r.partner_share}%</td>
      <td>${r.share_all ? 'كل الليدز' : 'يدوي'}</td>
      <td>${statusAr[r.status] || r.status}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="text-slate-400">مفيش شراكات بعد.</td></tr>';
    host.insertAdjacentHTML('beforeend', `
      <div class="card-v2 mt-4" style="padding:16px;">
        <div class="font-bold mb-2">🛡️ كل الشراكات (عرض إداري)</div>
        <div style="overflow-x:auto;"><table class="table w-full text-sm">
          <thead><tr><th>الطرف الأول</th><th>الطرف الثاني</th><th>التقسيم</th><th>المشاركة</th><th>الحالة</th></tr></thead>
          <tbody>${body}</tbody></table></div>
      </div>`);
  } catch (e) { /* silent */ }
}

async function loadLeaderboard() {
  const period = $('#lb-period').value;
  try {
    const data = await api('/api/leaderboard?period=' + period);
    const list = data.leaderboard || [];
    $('#leaderboard-list').innerHTML = list.length ? list.map((row, i) => {
      const emp = row.employees || {};
      return `
      <div class="card rounded-xl p-4 flex items-center gap-4">
        <div class="text-2xl w-10 text-center font-heading">${['🥇','🥈','🥉'][i] || `#${i+1}`}</div>
        <div class="flex-1">
          <div class="font-semibold text-slate-200">${esc(emp.full_name || '—')}</div>
          <div class="text-xs text-slate-500">Level ${emp.level || 1} · ${emp.team || 'بدون فريق'}</div>
        </div>
        <div class="text-left">
          <div class="text-crm-primary font-bold font-heading">${(row.total_xp||0).toLocaleString()} XP</div>
          <div class="text-xs text-slate-500">${row.deals_closed||0} صفقة · ${row.messages_sent||0} رسالة</div>
        </div>
      </div>`;
    }).join('') : `<div class="text-slate-500/40">لا توجد بيانات. حاول <button class="underline" ${__on('click', () => { runAction('/api/admin/leaderboard/refresh','POST',{period:(period)}) })}>تحديث</button>.</div>`;
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// FEED
// ============================================================
let feedTimer = null;
async function loadFeed() {
  clearInterval(feedTimer);
  await fetchFeed();
  // ٨ ثواني كانت أسرع من اللزوم لسجل أحداث بيتقرا بالعين، و`navigate()`
  // دلوقتي هو اللي بيقفله بدل الاعتماد على كليك على `[data-nav]`.
  feedTimer = viewInterval(fetchFeed, 20000);
}
async function fetchFeed() {
  try {
    const data = await api('/api/feed?limit=30');
    const events = data.events || [];
    $('#feed-list').innerHTML = events.length ? events.map(e => `
      <div class="card rounded-lg p-3 flex items-start gap-3">
        <div class="text-2xl">${e.icon || '📌'}</div>
        <div class="flex-1">
          <div class="font-medium">${esc(e.title)}</div>
          <div class="text-xs text-slate-500">${esc(e.message || '')}</div>
        </div>
        <div class="text-xs text-slate-500/40 whitespace-nowrap">${new Date(e.created_at).toLocaleString(LOC())}</div>
      </div>`).join('') : '<div class="text-slate-500/40">لسه مفيش أحداث.</div>';
  } catch (err) { console.error(err); }
}

// الليسنر اللي كان هنا اتشال — كان بيلغي الـfeed بس لو المستخدم
// دوس على `[data-nav]`، فالرجوع بزرار المتصفح كان بيسيبه شغّال.
// `clearViewTimers()` جوّه `navigate()` بيغطّي كل الحالات.

// ============================================================
// LISTINGS
// ============================================================
let listingsDebounce = null;
document.getElementById('lst-type')?.addEventListener('change', loadListings);
document.getElementById('lst-status')?.addEventListener('change', loadListings);
document.getElementById('lst-search')?.addEventListener('input', () => {
  clearTimeout(listingsDebounce);
  listingsDebounce = setTimeout(loadListings, 300);
});

// View mode: 'grid' or 'table' (grid is default — Pixxi-style)
let listingsView = 'grid';
function setListingsView(mode) {
  listingsView = mode;
  $('#lst-view-grid-btn').classList.toggle('active', mode === 'grid');
  $('#lst-view-table-btn').classList.toggle('active', mode === 'table');
  $('#listings-grid-wrap').classList.toggle('hidden', mode !== 'grid');
  $('#listings-table-wrap').classList.toggle('hidden', mode !== 'table');
}

const LISTING_STATUS_LABELS = {
  get available() { return getLang() === 'en' ? 'Available' : 'متاح'; },
  get reserved() { return getLang() === 'en' ? 'Reserved' : 'محجوز'; },
  get sold() { return getLang() === 'en' ? 'Sold' : 'مباع'; },
  get rented() { return getLang() === 'en' ? 'Rented' : 'مؤجر'; },
  get off_market() { return getLang() === 'en' ? 'Off Market' : 'خارج السوق'; }
};
const LISTING_STATUS_BADGE = { available: 'badge-success', reserved: 'badge-warning', sold: 'badge-danger', rented: 'badge-primary', off_market: 'badge-muted' };
const PROPERTY_TYPE_ICON = { apartment: '🏢', villa: '🏡', townhouse: '🏘️', penthouse: '🏙️', studio: '🛋️', office: '🏬', commercial: '🏛️', warehouse: '🏭', land: '🟫' };

/* حالة العقارات — الجدول والشبكة بيستخدموا نفس الدالة */
function esListingsEmpty() {
  const filtered = esFiltersActive('section[data-view="listings"]');
  if (filtered) return {
    icon:'search', muted:true,
    title:'مفيش عقارات بالفلاتر دي',
    desc:'جرّب توسّع نطاق السعر أو تشيل فلتر المنطقة.',
  };
  return {
    icon:'building',
    title:'لسه مفيش عقارات',
    desc:'ضيف وحداتك المعروضة عشان تربطها بالليدز وتصدّرها لـProperty Finder و Bayut من مكان واحد.',
    cta:{ label:'ضيف أول عقار', emoji:'🏠', onclick:'showListingModal()' },
  };
}

function renderListingsTable(listings) {
  const body = $('#listings-body');
  if (!listings.length) { body.innerHTML = emptyStateRow(8, esListingsEmpty()); return; }
  body.innerHTML = listings.map(l => `
    <tr>
      <td><div style="font-weight: var(--fw-semibold);">${esc(l.title)}</div><div style="font-size: 11px; color: var(--color-text-dim); font-family: var(--font-mono);">${l.reference_number || ''}</div></td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${l.property_type || '—'} · ${l.listing_type === 'sale' ? 'بيع' : 'إيجار'}</td>
      <td style="font-family: var(--font-mono); color: var(--color-primary); font-weight: var(--fw-bold);">${money(l.price)}</td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${l.location || '—'}</td>
      <td style="font-size: var(--fs-xs);">${l.owner_id ? `<span ${__on('click', () => { openOwnerDetail((l.owner_id)) })} style="cursor:pointer;color:var(--color-primary);text-decoration:underline">${esc(l.owners?.name || 'المالك')}</span>` : '—'}</td>
      <td><span class="badge ${LISTING_STATUS_BADGE[l.status] || 'badge-muted'}">${LISTING_STATUS_LABELS[l.status] || l.status}</span></td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${esc(l.agents?.full_name || '—')}</td>
      <td><button ${__on('click', () => { editListing((l.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button><button ${__on('click', () => { deleteListing((l.id)) })} class="btn btn-ghost btn-sm" title="حذف" style="color:var(--color-danger)">🗑️</button></td>
    </tr>`).join('');
}

function renderListingsGrid(listings) {
  const grid = $('#listings-grid');
  if (!listings.length) {
    grid.innerHTML = `<div style="grid-column:1 / -1;">${renderEmptyState(esListingsEmpty())}</div>`;
    return;
  }
  $('#lst-detail')?.classList.add('bh-hidden');
  $('#listings-grid-wrap')?.classList.remove('bh-hidden');
  window._listingsCache = listings;
  const SC={available:'#16a34a',reserved:'#e08a3c',sold:'#dc2626',rented:'#7c3aed',off_market:'#6b7280'};
  grid.innerHTML = listings.map((l,idx) => {
    const img = bhImgs(l)[0] || '';
    const sl = (typeof LISTING_STATUS_LABELS!=='undefined' && LISTING_STATUS_LABELS[l.status]) || l.status || '—';
    const tp = l.listing_type === 'sale' ? 'بيع' : 'إيجار';
    const bd = l.bedrooms ? `<span>🛏️ ${l.bedrooms}</span>` : '';
    const ba = l.bathrooms ? `<span>🛁 ${l.bathrooms}</span>` : '';
    const ar = l.area_sqft ? `<span>📐 ${Number(l.area_sqft).toLocaleString()} sqft</span>` : '';
    const specs = [bd, ba, ar].filter(Boolean).join('');
    return `<div class="bh-card" data-i="${idx}">
      <div class="bh-media">
        ${img?`<img loading="lazy" decoding="async" src="${img}" alt="" ${__on('error', function (event) { this.style.display='none' })}>`:''}
        <span class="bh-ribbon" style="background:${SC[l.status]||'#6b7280'}">${sl}</span>
        <span class="bh-type">${tp}</span>
      </div>
      <div class="bh-body">
        <div class="bh-price">${(Number(l.price||0)/(AED_PER[curSel()]||1)).toLocaleString(undefined,{maximumFractionDigits:0})} <small>${curSel()}</small></div>
        <div class="bh-title">${esc(l.title||'—')}</div>
        <div class="bh-specs"><span>📍 ${l.location||'—'}</span>${specs}</div>
      </div>
    </div>`;
  }).join('');
  grid.onclick = function(e){ const c=e.target.closest('.bh-card'); if(c) openListingDetail(+c.dataset.i); };
}

let _lstGal=[], _lstGalIdx=0;
let _lstDetailMap = null;
function lstScrollSec(id){
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  document.querySelectorAll('#lst-detail .bh-dtab').forEach(t => t.classList.toggle('active', t.dataset.sec === id));
  if (id === 'lstsec-map' && _lstDetailMap) setTimeout(() => _lstDetailMap.invalidateSize(), 250);
}
async function lstInitDetailMap(l){
  await ensureLib('leaflet');   // Leaflet مابقاش متحمّل مقدماً
  const el = document.getElementById('lst-detail-map');
  if (!el) return;
  const lat = parseFloat(l.lat), lng = parseFloat(l.lng);
  if (_lstDetailMap) { try { _lstDetailMap.remove(); } catch(e){} _lstDetailMap = null; }
  if (isNaN(lat) || isNaN(lng)) {
    el.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--color-text-dim);font-size:13px;text-align:center;padding:16px">لا توجد إحداثيات (lat/lng) لهذا العقار — تقدر تضيفها من زر التعديل</div>';
    return;
  }
  _lstDetailMap = L.map(el, { scrollWheelZoom: false }).setView([lat, lng], 15);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { maxZoom: 19, attribution: '© OpenStreetMap · © CARTO' }).addTo(_lstDetailMap);
  L.marker([lat, lng]).addTo(_lstDetailMap).bindPopup('<b>' + (l.title || 'العقار') + '</b>' + (l.location ? '<br>' + l.location : '')).openPopup();
  setTimeout(() => _lstDetailMap.invalidateSize(), 250);
}
function openListingDetail(i){
  const l=(window._listingsCache||[])[i]; if(!l) return;
  _lstGal=bhImgs(l); _lstGalIdx=0;
  const sl=(typeof LISTING_STATUS_LABELS!=='undefined' && LISTING_STATUS_LABELS[l.status]) || l.status || '—';
  const SC={available:'#16a34a',reserved:'#e08a3c',sold:'#dc2626',rented:'#7c3aed',off_market:'#6b7280'};
  const rows=[
    ['السعر',`${Number(l.price||0).toLocaleString()} <small>${l.currency||'AED'}</small>`],
    ['النوع', l.listing_type==='sale'?'بيع':'إيجار'],
    ['الحالة', sl],
    ['نوع العقار', l.property_type||'—'],
    ['الموقع', `${l.location||'—'}${l.city?` <small>(${l.city})</small>`:''}`],
    ['غرف النوم', l.bedrooms||'—'],
    ['الحمامات', l.bathrooms||'—'],
    ['المساحة', l.area_sqft?Number(l.area_sqft).toLocaleString()+' sqft':'—'],
    ['المبنى', l.building_name||'—'],
    ['الطابق', l.floor_number||'—'],
    ['موقف سيارات', l.parking_spots||0],
    ['المرجع', l.reference_number||'—'],
    ['المالك', l.owners?.name||'—'],
    ['الوكيل', l.agents?.full_name||'غير مسند'],
  ];
  // المصغّرات دي **قابلة للضغط** — يعني عناصر تفاعلية، ولازم يبقى
  // ليها اسم مقروء. الصور المزخرفة تحتها بتاخد alt="" عشان القارئ
  // الصوتي يعدّيها بدل ما يقرا الرابط.
  const thumbs=_lstGal.map((g,k)=>`<img loading="lazy" decoding="async" src="${g}" alt="صورة العقار ${k+1}" class="${k===0?'active':''}" ${__on('click', () => { lstGalSet((k)) })} ${__on('error', function (event) { this.style.opacity=.4 })}>`).join('');
  const feats=bhArr(l.features);
  const featHtml=feats.length?feats.map(f=>`<div class="bh-amen-item"><span class="ai">✓</span>${f}</div>`).join(''):'<div class="bh-amen-item"><span class="ai">ℹ️</span>لا توجد سمات مضافة</div>';
  const media=(l.video_url?`<a href="${l.video_url}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm">🎬 فيديو العقار</a>`:'')+(_lstGal.length?`<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px">${_lstGal.map(g=>`<img loading="lazy" decoding="async" src="${g}" alt="" style="width:200px;height:140px;object-fit:cover;border-radius:10px;border:1px solid var(--color-border)" ${__on('error', function (event) { this.style.display='none' })}>`).join('')}</div>`:'');
  const mediaHtml=media||'<div class="bh-about">لا توجد وسائط.</div>';
  $('#lst-detail').innerHTML=`
    <div class="bh-back" ${__on('click', () => { closeListingDetail() })}>‹ رجوع للعقارات</div>
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap">
      <div><div class="bh-dtitle">${esc(l.title||'—')}</div>
        <div style="display:flex;gap:8px;margin-top:9px"><span class="bh-pill" style="background:var(--l-brand)">${l.listing_type==='sale'?'بيع':'إيجار'}</span><span class="bh-pill" style="background:${SC[l.status]||'#6b7280'}">${sl}</span></div>
      </div>
      <button class="bh-back" style="margin:0" ${__on('click', () => { editListing((l.id)) })}>✏️ تعديل</button>
    </div>
    <div class="bh-dtabs">
      <div class="bh-dtab active" data-sec="lstsec-info" ${__on('click', () => { lstScrollSec('lstsec-info') })}>المعلومات</div>
      <div class="bh-dtab" data-sec="lstsec-desc" ${__on('click', () => { lstScrollSec('lstsec-desc') })}>الوصف</div>
      <div class="bh-dtab" data-sec="lstsec-feat" ${__on('click', () => { lstScrollSec('lstsec-feat') })}>السمات</div>
      <div class="bh-dtab" data-sec="lstsec-map" ${__on('click', () => { lstScrollSec('lstsec-map') })}>الموقع</div>
      <div class="bh-dtab" data-sec="lstsec-media" ${__on('click', () => { lstScrollSec('lstsec-media') })}>الوسائط</div>
    </div>
    <div id="lstsec-info" class="bh-dmain">
      <div>${rows.map(r=>`<div class="bh-irow"><div class="k">${r[0]}</div><div class="v">${r[1]}</div></div>`).join('')}</div>
      <div>
        <div class="bh-gal">${_lstGal.length?`<img id="lst-galmain" alt="الصورة الرئيسية للعقار" src="${_lstGal[0]}" ${__on('error', function (event) { this.style.display='none' })}>`:''}
          ${_lstGal.length>1?`<div class="bh-gnav prev" ${__on('click', () => { lstGalStep(-1) })}>‹</div><div class="bh-gnav next" ${__on('click', () => { lstGalStep(1) })}>›</div>`:''}</div>
        ${_lstGal.length?`<div class="bh-thumbs">${thumbs}</div>`:''}
      </div>
    </div>
    <div id="lstsec-desc" class="bh-sec"><h2>الوصف</h2><div class="bh-about">${esc(l.description||'لا يوجد وصف.')}</div></div>
    <div id="lstsec-feat" class="bh-sec"><h2>السمات</h2><div class="bh-amen">${featHtml}</div></div>
    <div id="lstsec-map" class="bh-sec"><h2>📍 موقع العقار</h2><div id="lst-detail-map" style="height:380px;width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--color-border);background:var(--color-surface)"></div>${l.location?`<div class="bh-about" style="margin-top:8px">📍 ${l.location}${l.city?' · '+l.city:''}</div>`:''}</div>
    <div id="lstsec-media" class="bh-sec"><h2>الوسائط</h2>${mediaHtml}</div>`;
  $('#listings-grid-wrap').classList.add('bh-hidden');
  $('#listings-table-wrap')?.classList.add('hidden');
  $('#lst-detail').classList.remove('bh-hidden');
  $('#bh-listings').scrollIntoView({block:'start'});
  setTimeout(() => lstInitDetailMap(l), 80);
}
function lstGalSet(i){_lstGalIdx=i;const m=$('#lst-galmain');if(m){m.src=_lstGal[i];}document.querySelectorAll('#lst-detail .bh-thumbs img').forEach((t,k)=>t.classList.toggle('active',k===i));}
function lstGalStep(d){if(!_lstGal.length)return;lstGalSet((_lstGalIdx+d+_lstGal.length)%_lstGal.length);}
function closeListingDetail(){$('#lst-detail').classList.add('bh-hidden');$('#listings-grid-wrap').classList.remove('bh-hidden');}

const AED_PER = { AED:1, USD:3.6725, EUR:3.95, GBP:4.65, SAR:0.98, EGP:0.075, KWD:11.95, QAR:1.009, BHD:9.74, OMR:9.54, JOD:5.18, LBP:0.000041, IQD:0.0028, TRY:0.11, CHF:4.10, SEK:0.35, NOK:0.34, DKK:0.53, RUB:0.040, CAD:2.69, AUD:2.42, INR:0.044, CNY:0.51, JPY:0.024 };
const CUR_LABEL = { AED:'AED درهم', USD:'USD دولار', EUR:'EUR يورو', GBP:'GBP إسترليني', SAR:'SAR ريال سعودي', EGP:'EGP جنيه مصري', KWD:'KWD دينار كويتي', QAR:'QAR ريال قطري', BHD:'BHD دينار بحريني', OMR:'OMR ريال عماني', JOD:'JOD دينار أردني', LBP:'LBP ليرة لبنانية', IQD:'IQD دينار عراقي', TRY:'TRY ليرة تركية', CHF:'CHF فرنك سويسري', SEK:'SEK كرونة سويدية', NOK:'NOK كرونة نرويجية', DKK:'DKK كرونة دنماركية', RUB:'RUB روبل', CAD:'CAD دولار كندي', AUD:'AUD دولار أسترالي', INR:'INR روبية', CNY:'CNY يوان', JPY:'JPY ين' };
function curSel(){ return (document.getElementById('lst-currency')||{}).value || 'AED'; }
function money(aed){ const c=curSel(); const r=AED_PER[c]||1; const v=(Number(aed)||0)/r; return v.toLocaleString(undefined,{maximumFractionDigits:0})+' '+c; }
function toAED(amt){ const c=curSel(); const r=AED_PER[c]||1; return (Number(amt)||0)*r; }

function applyListingFilters() {
  let list = window._listingsAll || [];
  const pmin = parseFloat($('#lst-price-min')?.value);
  const pmax = parseFloat($('#lst-price-max')?.value);
  const beds = $('#lst-beds')?.value;
  const amin = parseFloat($('#lst-area-min')?.value);
  const amax = parseFloat($('#lst-area-max')?.value);
  const pminAed = isNaN(pmin) ? null : toAED(pmin);
  const pmaxAed = isNaN(pmax) ? null : toAED(pmax);
  list = list.filter(l => {
    const pr = Number(l.price) || 0;
    if (pminAed != null && pr < pminAed) return false;
    if (pmaxAed != null && pr > pmaxAed) return false;
    if (beds) { const b = (l.bedrooms == null ? -1 : l.bedrooms); if (beds === '4') { if (b < 4) return false; } else if (String(b) !== beds) return false; }
    const ar = Number(l.area_sqft) || 0;
    if (!isNaN(amin) && ar < amin) return false;
    if (!isNaN(amax) && ar > amax) return false;
    return true;
  });
  window._listingsCache = list;
  if (typeof renderListingsTable === 'function') renderListingsTable(list);
  if (typeof renderListingsGrid === 'function') renderListingsGrid(list);
}

(function(){
  const cs = document.getElementById('lst-currency');
  if (cs && !cs.options.length) { Object.keys(CUR_LABEL).forEach(c => cs.add(new Option(CUR_LABEL[c], c))); cs.value = 'AED'; }
  ['lst-currency','lst-beds'].forEach(id => document.getElementById(id)?.addEventListener('change', applyListingFilters));
  ['lst-price-min','lst-price-max','lst-area-min','lst-area-max'].forEach(id => document.getElementById(id)?.addEventListener('input', () => { clearTimeout(window._lf); window._lf = setTimeout(applyListingFilters, 250); }));
})();

async function loadListings() {
  const qs = new URLSearchParams({ per_page: '1000' });
  const type = $('#lst-type')?.value; if (type) qs.set('listing_type', type);
  const status = $('#lst-status')?.value; if (status) qs.set('status', status);
  const search = $('#lst-search')?.value?.trim(); if (search) qs.set('search', search);
  const body = $('#listings-body');
  body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/listings?' + qs.toString());
    window._listingsAll = data.listings || [];
    applyListingFilters();
  } catch (err) {
    body.innerHTML = `<tr><td colspan="9" style="padding: var(--space-6); text-align: center; color: var(--color-danger);">${esc(err.message)}</td></tr>`;
    $('#listings-grid').innerHTML = `<div style="grid-column: 1 / -1; text-align: center; padding: var(--space-6); color: var(--color-danger);">${esc(err.message)}</div>`;
  }
}

// Live-filter on filters/search change
['lst-type', 'lst-status'].forEach(id => document.getElementById(id)?.addEventListener('change', loadListings));
let _lstSearchTimer = null;
document.getElementById('lst-search')?.addEventListener('input', () => {
  clearTimeout(_lstSearchTimer);
  _lstSearchTimer = setTimeout(loadListings, 300);
});

let _editListingId = null;
let _lsImages = [], _lsVideo = null;
function _parseCoords(s){ if(!s) return {lat:null,lng:null}; var m=String(s).match(/(-?\d{1,3}\.\d+)[ ,/@]+(-?\d{1,3}\.\d+)/); return m?{lat:parseFloat(m[1]),lng:parseFloat(m[2])}:{lat:null,lng:null}; }
async function _uploadListingFile(file){
  var fd=new FormData(); fd.append('file',file); fd.append('title',file.name); fd.append('entity_type','property'); fd.append('category','listings');
  var res=await fetch('/api/documents',{method:'POST',headers:{'Authorization':'Bearer '+accessToken},body:fd});
  var b=await res.json().catch(function(){return {};});
  if(!res.ok) throw new Error(b.message||b.error||'فشل رفع الملف');
  var d=b.data||b; return d.file_url||d.url||(d.document&&d.document.file_url)||null;
}
function showListingModal() {
  _editListingId = null; _lsImages = []; _lsVideo = null;
  $('#listing-form').reset();
  const h = document.querySelector('#listing-modal h3'); if (h) h.textContent = 'عقار جديد';
  $('#listing-modal').classList.remove('hidden');
  loadOwnerOptions('ls-owner');
}
function hideListingModal() { _editListingId = null; $('#listing-modal').classList.add('hidden'); }
async function editListing(id) {
  const l = (window._listingsCache || []).find(x => String(x.id) === String(id));
  if (!l) { toast('تعذّر تحميل بيانات العقار', 'error'); return; }
  _editListingId = id;
  const h = document.querySelector('#listing-modal h3'); if (h) h.textContent = 'تعديل العقار';
  $('#listing-modal').classList.remove('hidden');
  await loadOwnerOptions('ls-owner');
  $('#ls-title').value = l.title || '';
  $('#ls-property-type').value = l.property_type || 'apartment';
  $('#ls-listing-type').value = l.listing_type || 'sale';
  $('#ls-price').value = l.price ?? '';
  $('#ls-area').value = l.area_sqft ?? '';
  $('#ls-bedrooms').value = l.bedrooms ?? '';
  $('#ls-bathrooms').value = l.bathrooms ?? '';
  $('#ls-location').value = l.location || '';
  $('#ls-building').value = l.building_name || '';
  $('#ls-owner').value = l.owner_id || '';
  $('#ls-permit').value = l.permit_number || '';
  $('#ls-desc').value = l.description || '';
  if($('#ls-coords')) $('#ls-coords').value = (l.lat && l.lng) ? (l.lat + ', ' + l.lng) : '';
  if($('#ls-city')) $('#ls-city').value = l.city || '';
  if($('#ls-status')) $('#ls-status').value = l.status || 'available';
  if($('#ls-reference')) $('#ls-reference').value = l.reference_number || '';
  if($('#ls-floor')) $('#ls-floor').value = l.floor_number || '';
  if($('#ls-parking')) $('#ls-parking').value = l.parking_spots || '';
  if($('#ls-features')) $('#ls-features').value = (Array.isArray(l.features) ? l.features.join(', ') : '');
  _lsImages = Array.isArray(l.images) ? l.images.slice() : [];
  _lsVideo = l.video_url || null;
}

async function importListingFromUrl() {
  const input = document.getElementById('lst-import-url');
  const btn = document.getElementById('btn-import-listing');
  const url = input?.value?.trim();

  if (!url) {
    toast('يرجى إدخال رابط العقار أولاً', 'error');
    return;
  }

  btn.disabled = true;
  const originalHtml = btn.innerHTML;
  btn.innerHTML = '<span>⏳</span><span>جاري الاستيراد...</span>';

  try {
    const data = await api('/api/listings/import-url', {
      method: 'POST',
      body: { url }
    });
    
    toast('تم استيراد العقار بنجاح وبدون إعلانات!', 'ok');
    input.value = '';
    loadListings(); // reload listings table/grid
  } catch (err) {
    toast('فشل استيراد العقار: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalHtml;
  }
}

async function loadOwnerOptions(selectId) {
  try {
    const data = await api('/api/owners');
    const owners = data.owners || [];
    const sel = document.getElementById(selectId);
    sel.innerHTML = '<option value="">— اختر المالك —</option>' + owners.map(o => `<option value="${o.id}">${esc(o.name)} - ${esc(o.phone||'')}</option>`).join('');
  } catch {}
}

$('#listing-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const _imgs = (_lsImages||[]).slice();
    const _if = document.getElementById('ls-images');
    if (_if && _if.files) { for (const f of _if.files) { const u = await _uploadListingFile(f); if (u) _imgs.push(u); } }
    let _vurl = _lsVideo;
    const _vf = document.getElementById('ls-video');
    if (_vf && _vf.files && _vf.files[0]) { const u = await _uploadListingFile(_vf.files[0]); if (u) _vurl = u; }
    const _co = _parseCoords(($('#ls-coords')||{}).value||'');
    const payload = {
      title: $('#ls-title').value.trim(),
      images: _imgs,
      video_url: _vurl || null,
      lat: _co.lat,
      lng: _co.lng,
      property_type: $('#ls-property-type').value,
      listing_type: $('#ls-listing-type').value,
      price: parseFloat($('#ls-price').value),
      area_sqft: parseFloat($('#ls-area').value) || null,
      bedrooms: parseInt($('#ls-bedrooms').value) || null,
      bathrooms: parseInt($('#ls-bathrooms').value) || null,
      location: $('#ls-location').value.trim(),
      building_name: $('#ls-building').value.trim(),
      owner_id: $('#ls-owner').value || null,
      permit_number: $('#ls-permit').value.trim(),
      description: $('#ls-desc').value.trim(),
      city: ($('#ls-city')?.value||'').trim() || null,
      status: $('#ls-status')?.value || 'available',
      features: ($('#ls-features')?.value||'').split(/[\n,]+/).map(s=>s.trim()).filter(Boolean),
      reference_number: ($('#ls-reference')?.value||'').trim() || null,
      floor_number: parseInt($('#ls-floor')?.value) || null,
      parking_spots: parseInt($('#ls-parking')?.value) || null,
    };
    if (_editListingId) {
      await api('/api/listings/' + _editListingId, { method: 'PATCH', body: payload });
      toast('✅ تم تعديل العقار');
    } else {
      await api('/api/listings', { method: 'POST', body: payload });
      toast('✅ تم إضافة العقار');
    }
    hideListingModal(); $('#listing-form').reset(); loadListings();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// OWNERS
// ============================================================
let ownersDebounce = null;
document.getElementById('own-search')?.addEventListener('input', () => {
  clearTimeout(ownersDebounce);
  ownersDebounce = setTimeout(loadOwners, 300);
});

async function loadOwners() {
  const search = $('#own-search')?.value?.trim();
  const qs = new URLSearchParams();
  if (search) qs.set('search', search);
  const body = $('#owners-body');
  body.innerHTML = '<tr><td colspan="6" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/owners?' + qs.toString());
    const owners = data.owners || [];
    window._ownersCache = owners;
    if (!owners.length) { body.innerHTML = '<tr><td colspan="6" class="p-6 text-center text-slate-500/40">لا يوجد ملاك</td></tr>'; return; }
    body.innerHTML = owners.map(o => `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40">
        <td class="p-3 font-medium"><span ${__on('click', () => { viewOwner((window._ownersCache||[]).find(x=>String(x.id)===String((o.id)))) })} class="cursor-pointer text-crm-primary hover:underline" title="عرض التفاصيل">${esc(o.name)}</span></td>
        <td class="p-3 font-mono text-xs">${esc(o.phone || '—')}</td>
        <td class="p-3 text-xs text-slate-500">${esc(o.email || '—')}</td>
        <td class="p-3"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${o.type === 'company' ? 'شركة' : 'فرد'}</span></td>
        <td class="p-3 text-center font-bold text-crm-primary">${o.listings_count || 0}</td>
        <td class="p-3 flex gap-1"><button ${__on('click', () => { editOwner((o.id)) })} class="text-xs text-crm-primary hover:text-indigo-300" title="تعديل">✏️</button><button ${__on('click', () => { deleteOwner((o.id)) })} class="text-xs text-red-400 hover:text-red-300" title="حذف">🗑️</button></td>
      </tr>`).join('');
  } catch (err) { body.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-crm-danger">${esc(err.message)}</td></tr>`; }
}

// ===== OWNERS PRO (leads-style) =====
let ownersState = { search:'', type:'', agent:'', page:1, per_page:50, total:0 };
let ownersData = [];
let selectedOwnerIds = new Set();
let ownersDebounce2 = null;
function ownersOnSearch(v){ ownersState.search=v; ownersState.page=1; clearTimeout(ownersDebounce2); ownersDebounce2=setTimeout(loadOwners,300); }
function ownersSetType(t){ ownersState.type=t||''; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ el.classList.toggle('active',(el.dataset.t||'')===(t||'')); });
  var ft=document.getElementById('own-filter-type'); if(ft) ft.value=t||'';
  loadOwners();
}
function ownersSetAgent(v){ ownersState.agent=v; ownersState.page=1; loadOwners(); }
function ownersPage(d){ ownersState.page=Math.max(1,ownersState.page+d); loadOwners(); }
async function loadOwners(){
  var body=$('#owners-body'); if(!body) return;
  var af=$('#own-agent-filter');
  if(af && af.options.length<=1 && window.EMP_NAMES){ Object.entries(EMP_NAMES).forEach(function(e){ var op=document.createElement('option'); op.value=e[0]; op.textContent=e[1]; af.appendChild(op); }); }
  var qs=new URLSearchParams();
  if(ownersState.search) qs.set('search',ownersState.search);
  if(ownersState.type) qs.set('type',ownersState.type);
  if(ownersState.agent) qs.set('agent_id',ownersState.agent);
  qs.set('page',ownersState.page); qs.set('per_page',ownersState.per_page);
  body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try{
    var data=await api('/api/owners?'+qs.toString());
    ownersData=data.owners||[]; ownersState.total=(data.total!=null?data.total:ownersData.length);
    window._ownersCache=ownersData;
    var tc=$('#own-total'); if(tc) tc.textContent=ownersState.total;
    renderOwnersCurrent();
  }catch(err){ body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-crm-danger">'+err.message+'</td></tr>'; }
}
function renderOwnersTable(){
  var body=$('#owners-body'); if(!body) return;
  if(!_ownersVisible().length){ body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-slate-500/40">لا يوجد ملاك</td></tr>'; updateOwnerSelBar(); return; }
  var start=(ownersState.page-1)*ownersState.per_page;
  body.innerHTML=_ownersVisible().map(function(o,i){
    var checked=selectedOwnerIds.has(o.id)?'checked':'';
    var wa=(o.phone||'').replace(/[^0-9]/g,'');
    return `<tr class="border-t border-slate-700/30 hover:bg-crm-surface/40 cursor-pointer" ${__on('click', () => { openOwnerDetail((o.id)) })}><td class="p-3" ${__on('click', (event) => { event.stopPropagation() })}><input type="checkbox" class="owner-cb accent-amber-500 cursor-pointer" ${checked} ${__on('change', () => { toggleOwnerSel((o.id)) })}></td><td class="p-3 text-xs text-slate-500">${start}${i}${1}</td><td class="p-3 font-medium"><span ${__on('click', () => { openOwnerDetail((o.id)) })} class="cursor-pointer text-crm-primary hover:underline">${esc(o.name||'—')}</span>${o.company_name?'<div class="text-[10px] text-slate-500">'+esc(o.company_name)+'</div>':''}</td><td class="p-3 font-mono text-xs">${o.phone||'—'}</td><td class="p-3 text-xs text-slate-500">${o.email||'—'}</td><td class="p-3"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${o.type==='company'?'شركة':'فرد'}</span></td><td class="p-3 text-xs text-slate-400">${empName(o.agent_id)}</td><td class="p-3 text-center font-bold text-crm-primary">${o.listings_count||0}</td><td class="p-3 whitespace-nowrap" ${__on('click', (event) => { event.stopPropagation() })}>${wa?'<a href="tel:'+o.phone+'" title="اتصال">📞</a> <a href="https://wa.me/'+wa+'" target="_blank" title="واتساب">💬</a> ':''}<button ${__on('click', () => { editOwner((o.id)) })} class="text-crm-primary" title="تعديل">✏️</button> <button ${__on('click', () => { deleteOwner((o.id)) })} class="text-red-400" title="حذف">🗑️</button></td></tr>`;
  }).join('');
  var pg=$('#own-pager');
  if(pg){ var pages=Math.max(1,Math.ceil(ownersState.total/ownersState.per_page));
    pg.innerHTML=`<button ${ownersState.page<=1?'disabled':''} ${__on('click', () => { ownersPage(-1) })} class="px-3 py-1 rounded bg-crm-surface disabled:opacity-30">‹</button> <span class="text-xs text-slate-400">صفحة ${ownersState.page} / ${pages}</span> <button ${ownersState.page>=pages?'disabled':''} ${__on('click', () => { ownersPage(1) })} class="px-3 py-1 rounded bg-crm-surface disabled:opacity-30">›</button>`;
  }
  updateOwnerSelBar();
}
function toggleOwnerSel(id){ if(selectedOwnerIds.has(id)) selectedOwnerIds.delete(id); else selectedOwnerIds.add(id); updateOwnerSelBar(); }
function toggleAllOwners(cb){ if(cb.checked) ownersData.forEach(function(o){ selectedOwnerIds.add(o.id); }); else selectedOwnerIds.clear(); renderOwnersTable(); }
function updateOwnerSelBar(){ var bar=$('#own-sel-bar'); if(!bar) return; var nn=selectedOwnerIds.size; if(nn>0){ bar.classList.remove('hidden'); var c=$('#own-sel-count'); if(c) c.textContent=nn; } else bar.classList.add('hidden'); }
async function bulkDeleteOwners(){ if(!selectedOwnerIds.size) return; if(!confirm('حذف '+selectedOwnerIds.size+' مالك؟')) return; var ok=0; for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'DELETE'}); ok++; }catch(e){} } toast('تم حذف '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners(); }
function _ownersRows(){ return (selectedOwnerIds.size? ownersData.filter(function(o){ return selectedOwnerIds.has(o.id); }) : ownersData); }
function exportOwnersCSV(){ var rows=_ownersRows(); var head=['الاسم','الموبايل','الإيميل','النوع','الموظف','عدد العقارات']; var lines=[head.join(',')]; rows.forEach(function(o){ lines.push([o.name,o.phone||'',o.email||'',o.type==='company'?'شركة':'فرد',empName(o.agent_id),o.listings_count||0].map(function(x){ return '"'+String(x==null?'':x).replace(/"/g,'""')+'"'; }).join(',')); }); var blob=new Blob(['\ufeff'+lines.join('\n')],{type:'text/csv;charset=utf-8'}); var aa=document.createElement('a'); aa.href=URL.createObjectURL(blob); aa.download='owners.csv'; aa.click(); toast('CSV جاهز 📄'); }
async function exportOwnersPDF(){ try{ await ensureLib('pdf'); var rows=_ownersRows(); var doc=createPDF('قائمة الملاك'); doc.autoTable({ startY:35, theme:'grid', head:[['الاسم','الموبايل','الإيميل','النوع','الموظف','العقارات']], body:rows.map(function(o){ return [o.name||'',o.phone||'',o.email||'',o.type==='company'?'شركة':'فرد',empName(o.agent_id),o.listings_count||0]; }), styles:{font:'helvetica',fontSize:9}, headStyles:{fillColor:[37,99,235]} }); doc.save('owners.pdf'); toast('PDF جاهز 📄'); }catch(e){ toast(e.message,'error'); } }
async function openOwnerDetail(id){
  var ov=$('#owner-detail'); if(!ov) return;
  ov.classList.remove('hidden');
  $('#od-body').innerHTML='<div class="p-10 text-center text-slate-500">جاري التحميل…</div>';
  try{
    var data=await api('/api/owners/'+id); var o=data.owner||{};
    var wa=(o.phone||'').replace(/[^0-9]/g,''); var props=o.properties||[]; var txns=o.transactions||[];
    var tt=$('#od-title'); if(tt) tt.textContent=o.name||'—';
    var h='';
    h+='<div class="flex flex-wrap items-center justify-between gap-3 mb-4">';
    h+='<div><div class="text-2xl font-bold text-crm-primary">'+esc(o.name||'—')+'</div><div class="text-xs text-slate-500">'+(o.type==='company'?'شركة':'فرد')+(o.company_name?' · '+esc(o.company_name):'')+' · مسؤول: '+empName(o.agent_id)+'</div></div>';
    h+=`<div class="flex gap-2">${wa?'<a href="tel:'+o.phone+'" class="chip bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">📞 اتصال</a> <a href="https://wa.me/'+wa+'" target="_blank" class="chip bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">💬 واتساب</a> ':''}<button ${__on('click', () => { closeOwnerDetail(); editOwner((o.id)) })} class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/30">✏️ تعديل</button></div>`;
    h+='</div>';
    h+='<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الموبايل</div><div class="font-mono text-sm">'+(o.phone||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الإيميل</div><div class="text-sm">'+(o.email||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الجنسية</div><div class="text-sm">'+(o.nationality||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">عدد العقارات</div><div class="text-sm font-bold text-crm-primary">'+(o.listings_count||0)+'</div></div>';
    h+='</div>';
    h+='<div class="mb-5"><div class="font-bold text-crm-primary mb-2">🏠 عقاراته ('+props.length+')</div>';
    h+= props.length ? '<div class="space-y-1">'+props.map(function(pr){ return '<div class="card p-2 rounded flex justify-between text-xs"><span>'+esc(pr.title||'عقار')+'</span><span class="text-slate-400">'+(pr.price?Number(pr.price).toLocaleString():'')+' '+(pr.currency||'')+' · '+(pr.city||'')+' · '+(pr.status||'')+'</span></div>'; }).join('')+'</div>' : '<div class="text-xs text-slate-500">لا توجد عقارات</div>';
    h+='</div>';
    h+='<div class="mb-5"><div class="font-bold text-crm-primary mb-2">💼 معاملاته ('+txns.length+')</div>';
    h+= txns.length ? '<div class="space-y-1">'+txns.map(function(x){ return '<div class="card p-2 rounded flex justify-between text-xs"><span>'+(x.created_at?new Date(x.created_at).toLocaleDateString(LOC()):'')+'</span><span class="text-slate-400">'+(x.amount?Number(x.amount).toLocaleString():(x.deal_value?Number(x.deal_value).toLocaleString():''))+' '+(x.currency||'')+' · '+(x.status||'')+'</span></div>'; }).join('')+'</div>' : '<div class="text-xs text-slate-500">لا توجد معاملات</div>';
    h+='</div>';
    h+=`<div><div class="font-bold text-crm-primary mb-2">📝 ملاحظات</div><textarea id="od-notes" rows="3" class="w-full bg-crm-bg border border-slate-700/40 rounded-lg px-3 py-2 text-slate-200 text-sm">${esc(o.notes||'')}</textarea><button ${__on('click', () => { saveOwnerNotes((o.id)) })} class="mt-2 bg-crm-primary/10 border border-crm-primary/30 text-crm-primary px-3 py-1.5 rounded-lg text-sm">حفظ الملاحظات</button></div>`;
    $('#od-body').innerHTML=h;
  }catch(e){ $('#od-body').innerHTML='<div class="p-10 text-center text-crm-danger">'+e.message+'</div>'; }
}
function closeOwnerDetail(){ var ov=$('#owner-detail'); if(ov) ov.classList.add('hidden'); }
async function saveOwnerNotes(id){ try{ var el=$('#od-notes'); await api('/api/owners/'+id,{method:'PATCH',body:{notes:el?el.value:''}}); toast('تم حفظ الملاحظات ✅'); }catch(e){ toast(e.message,'error'); } }
// ===== end OWNERS PRO =====

let _editOwnerId = null;
// ===== OWNERS: view toggle + kanban + advanced filters (leads-parity) =====
window.ownersViewMode = 'table';
window._ownFilters = { listings:'', dateFrom:'', dateTo:'' };
function setOwnersView(mode){
  window.ownersViewMode = mode;
  var t=document.getElementById('owners-view-table-btn'), k=document.getElementById('owners-view-kanban-btn');
  if(t) t.classList.toggle('active', mode==='table');
  if(k) k.classList.toggle('active', mode==='kanban');
  var tw=document.getElementById('owners-table-wrap'), kw=document.getElementById('owners-kanban-wrap'), pg=document.getElementById('own-pager');
  if(tw) tw.classList.toggle('hidden', mode!=='table');
  if(kw) kw.classList.toggle('hidden', mode!=='kanban');
  if(pg) pg.style.display = mode==='table' ? '' : 'none';
  renderOwnersCurrent();
}
function renderOwnersCurrent(){ if(window.ownersViewMode==='kanban') renderOwnersKanban(); else renderOwnersTable(); }
function _ownersVisible(){
  var arr=(ownersData||[]).slice(); var f=window._ownFilters||{};
  if(f.listings==='has') arr=arr.filter(function(o){return (o.listings_count||0)>0;});
  else if(f.listings==='none') arr=arr.filter(function(o){return !(o.listings_count||0);});
  if(f.dateFrom){ var df=new Date(f.dateFrom); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)>=df;}); }
  if(f.dateTo){ var dt=new Date(f.dateTo); dt.setHours(23,59,59,999); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)<=dt;}); }
  return arr;
}
function ownersApplyClient(){
  window._ownFilters={ listings:(document.getElementById('own-filter-listings')||{}).value||'', dateFrom:(document.getElementById('own-filter-date-from')||{}).value||'', dateTo:(document.getElementById('own-filter-date-to')||{}).value||'' };
  renderOwnersCurrent();
}
function toggleOwnersAdvanced(){ var p=document.getElementById('owners-advanced-filters'); if(p) p.classList.toggle('hidden'); }
function clearOwnersAdvanced(){
  ['own-filter-listings','own-filter-date-from','own-filter-date-to','own-filter-type','own-agent-filter'].forEach(function(id){ var el=document.getElementById(id); if(el) el.value=''; });
  window._ownFilters={ listings:'', dateFrom:'', dateTo:'' };
  ownersState.type=''; ownersState.agent=''; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ el.classList.toggle('active',(el.dataset.t||'')===''); });
  loadOwners();
}
function renderOwnersKanban(){
  var wrap=document.getElementById('owners-kanban'); if(!wrap) return;
  var data=_ownersVisible(); var groups={}, order=[];
  data.forEach(function(o){ var key=o.agent_id||'__none__'; if(!groups[key]){ groups[key]=[]; order.push(key); } groups[key].push(o); });
  if(!order.length){ wrap.innerHTML='<div class="kanban-empty" style="padding:var(--space-6);">لا يوجد ملاك</div>'; wrap.style.gridTemplateColumns='1fr'; return; }
  wrap.style.gridTemplateColumns='repeat('+order.length+', minmax(260px, 1fr))';
  wrap.innerHTML=order.map(function(key){
    var items=groups[key]; var title=key==='__none__'?'غير مُسند':empName(key);
    var cards=items.map(function(o){
      var badge=o.type==='company'?'🏢 شركة':'👤 فرد';
      return `<div class="kanban-card" ${__on('click', () => { openOwnerDetail((o.id)) })}><div style="display:flex;align-items:flex-start;justify-content:space-between;gap:var(--space-2);margin-bottom:var(--space-2);"><div style="flex:1;min-width:0;"><div style="font-weight:var(--fw-semibold);color:var(--color-text);font-size:var(--fs-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(o.name||'—')}</div>${o.email?'<div style="font-size:10px;color:var(--color-text-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">'+esc(o.email)+'</div>':''}</div><div style="flex-shrink:0;padding:2px 8px;border-radius:var(--radius-full);background:rgba(37,99,235,.1);color:var(--color-primary);font-size:11px;font-weight:var(--fw-bold);">${o.listings_count||0}</div></div>${o.phone?'<div style="font-family:var(--font-mono);font-size:var(--fs-xs);color:var(--color-text-muted);margin-bottom:var(--space-2);">'+o.phone+'</div>':''}<div style="font-size:11px;color:var(--color-text-muted);">${badge}</div></div>`;
    }).join('')||'<div class="kanban-empty">لا يوجد ملاك</div>';
    return '<div class="kanban-column"><div class="kanban-column-header"><div class="kanban-column-title"><span style="width:8px;height:8px;background:var(--color-primary);border-radius:50%;"></span><span>'+esc(title)+'</span></div><span class="kanban-column-count">'+items.length+'</span></div><div class="kanban-column-body scrollbar-thin">'+cards+'</div></div>';
  }).join('');
}
async function ownersBulkType(){
  var sel=document.getElementById('owners-bulk-type'); if(!sel||!sel.value){ toast('اختر النوع','error'); return; }
  if(!selectedOwnerIds.size){ toast('لم تحدد أي مالك','error'); return; }
  var t=sel.value, ok=0;
  for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'PATCH',body:{type:t}}); ok++; }catch(e){} }
  toast('تم تحديث '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners();
}
async function ownersBulkAssign(){
  var sel=document.getElementById('owners-bulk-emp'); if(!sel||!sel.value){ toast('اختر موظف','error'); return; }
  if(!selectedOwnerIds.size){ toast('لم تحدد أي مالك','error'); return; }
  var aid=sel.value, ok=0;
  for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'PATCH',body:{agent_id:aid}}); ok++; }catch(e){} }
  toast('تم إسناد '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners();
}
function showOwnerModal() {
  _editOwnerId = null;
  $('#owner-form').reset();
  const h = document.querySelector('#owner-modal h3'); if (h) h.textContent = 'مالك جديد';
  $('#owner-modal').classList.remove('hidden');
}
function hideOwnerModal() { _editOwnerId = null; $('#owner-modal').classList.add('hidden'); }
function editOwner(id) {
  const o = (window._ownersCache || []).find(x => String(x.id) === String(id));
  if (!o) { toast('تعذّر تحميل بيانات المالك', 'error'); return; }
  _editOwnerId = id;
  const h = document.querySelector('#owner-modal h3'); if (h) h.textContent = 'تعديل المالك';
  $('#ow-name').value = o.name || '';
  $('#ow-phone').value = o.phone || '';
  $('#ow-email').value = o.email || '';
  $('#ow-type').value = o.type || 'individual';
  $('#ow-company').value = o.company_name || '';
  $('#ow-notes').value = o.notes || '';
  $('#owner-modal').classList.remove('hidden');
}

function showOwnerImportModal() { $('#owner-import-modal').classList.remove('hidden'); $('#owner-import-result').classList.add('hidden'); $('#owner-import-file').value = ''; }
function hideOwnerImportModal() { $('#owner-import-modal').classList.add('hidden'); }

function showLeadImportModal() { $('#lead-import-modal').classList.remove('hidden'); $('#lead-import-result').classList.add('hidden'); $('#lead-import-file').value = ''; }
function hideLeadImportModal() { $('#lead-import-modal').classList.add('hidden'); }

async function uploadLeadExcel() {
  const fileInput = $('#lead-import-file');
  if (!fileInput.files.length) { toast('اختر ملف Excel أولاً', 'error'); return; }
  const file = fileInput.files[0];
  if (!file.name.match(/\.xlsx?$/i)) { toast('لازم يكون ملف Excel (.xlsx)', 'error'); return; }

  const btn = $('#lead-import-btn');
  btn.disabled = true; btn.textContent = '⏳ جاري الاستيراد...';
  const resultDiv = $('#lead-import-result');

  try {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/leads/import', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + accessToken },
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'خطأ في الاستيراد');

    let html = `<div class="text-crm-primary font-bold mb-1">✅ ${esc(data.message)}</div>`;
    html += `<div>تم إضافة: <span class="text-crm-primary font-bold">${data.data?.created || 0}</span> ليد</div>`;
    if (data.data?.duplicates) html += `<div>مكرر: <span class="text-amber-400">${data.data.duplicates}</span></div>`;
    if (data.data?.skipped) html += `<div>تم تخطي: <span class="text-slate-400">${data.data.skipped}</span> صف فاضي</div>`;
    if (data.data?.errors?.length) {
      html += `<div class="text-crm-danger mt-1">أخطاء:</div>`;
      data.data.errors.forEach(e => { html += `<div class="text-crm-danger text-[10px]">• ${e}</div>`; });
    }
    resultDiv.innerHTML = html;
    resultDiv.classList.remove('hidden');
    toast(`✅ تم استيراد ${data.data?.created || 0} ليد`);
    loadLeads();
  } catch (err) {
    resultDiv.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
    resultDiv.classList.remove('hidden');
    toast(err.message, 'error');
  } finally {
    btn.disabled = false; btn.textContent = '📤 استيراد';
  }
}

async function uploadOwnerExcel() {
  const fileInput = $('#owner-import-file');
  if (!fileInput.files.length) { toast('اختر ملف Excel أولاً', 'error'); return; }
  const file = fileInput.files[0];
  if (!file.name.match(/\.xlsx?$/i)) { toast('لازم يكون ملف Excel (.xlsx)', 'error'); return; }

  const btn = $('#owner-import-btn');
  btn.disabled = true; btn.textContent = '⏳ جاري الاستيراد...';
  const resultDiv = $('#owner-import-result');

  try {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/owners/import', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + accessToken },
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'خطأ في الاستيراد');

    let html = `<div class="text-emerald-400 font-bold mb-1">✅ ${esc(data.message)}</div>`;
    html += `<div>تم إضافة: <span class="text-emerald-400 font-bold">${data.data?.created || 0}</span></div>`;
    if (data.data?.skipped) html += `<div>تم تخطي: <span class="text-amber-400">${data.data.skipped}</span> صف فاضي</div>`;
    if (data.data?.errors?.length) {
      html += `<div class="text-crm-danger mt-1">أخطاء:</div>`;
      data.data.errors.forEach(e => { html += `<div class="text-crm-danger text-[10px]">• ${e}</div>`; });
    }
    resultDiv.innerHTML = html;
    resultDiv.classList.remove('hidden');
    toast(`✅ تم استيراد ${data.data?.created || 0} مالك`);
    loadOwners();
  } catch (err) {
    resultDiv.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
    resultDiv.classList.remove('hidden');
    toast(err.message, 'error');
  } finally {
    btn.disabled = false; btn.textContent = '📥 استيراد';
  }
}

$('#owner-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const ownerPayload = {
      name: $('#ow-name').value.trim(),
      phone: $('#ow-phone').value.trim(),
      email: $('#ow-email').value.trim(),
      type: $('#ow-type').value,
      company_name: $('#ow-company').value.trim(),
      notes: $('#ow-notes').value.trim(),
    };
    if (_editOwnerId) {
      await api('/api/owners/' + _editOwnerId, { method: 'PATCH', body: ownerPayload });
      toast('✅ تم تعديل المالك');
    } else {
      await api('/api/owners', { method: 'POST', body: ownerPayload });
      toast('✅ تم إضافة المالك');
    }
    hideOwnerModal(); $('#owner-form').reset(); loadOwners();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// OFF-PLAN PROJECTS
// ============================================================
async function loadDevelopers() {
  const c = document.getElementById('developers-list');
  c.innerHTML = '<div class="col-span-full text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/developers');
    window._devCache = data.developers || [];
    renderDevelopers();
  } catch (err) { c.innerHTML = `<div class="col-span-full text-center text-crm-danger">${esc(err.message)}</div>`; }
}

// ═══════════════════════════════════════════════════════════════
//  رسم مُرقَّم — الصفحة الحالية بس
// ═══════════════════════════════════════════════════════════════
//
// ⚠️ **المشكلة اللي الدالة دي اتعملت لها، بالأرقام:**
//
// `static/js/pagination.js` كان بيرقّم بطريقة «ارسم الكل وبعدين
// اخفي». يعني الرسم بيبني كروت **كل** السجلات، والمرقّم بيصحى
// بعدها ويحط `display:none` على اللي بعد الـ٢٠.
//
// على السيرفر كان فيه **١,٠١٥ مشروع** و**٣٩١ مطوّر**. المشاريع
// وحدها = ~١٥ ألف عنصر DOM بيتبنوا في لحظة واحدة عشان يتعرض ٢٠.
// القياس: `TBT = 3,370ms` والنتيجة ٤٩ من ١٠٠ — أسوأ شاشة في النظام.
//
// الدالة دي بترسم **الشريحة المطلوبة بس**. الفرق مش تحسين، ده
// اختلاف في الترتيب: ٢٠ كارت مهما كان حجم البيانات.
//
// الحاوية بتتعلّم بـ`data-paged` عشان `pagination.js` مايتدخّلش
// ويحط مرقّم تاني فوق ده.
function renderPaged(container, items, cardFn, emptyHtml, pageSize) {
  const c = (typeof container === 'string') ? document.getElementById(container) : container;
  if (!c) return;
  c.setAttribute('data-paged', '1');
  const SIZE = pageSize || 20;

  if (!items.length) {
    c.innerHTML = emptyHtml || '<div class="col-span-full text-center text-slate-500/40 py-8">لا توجد نتائج</div>';
    _pagedBar(c, 0, 1, SIZE, null);
    return;
  }
  const pages = Math.ceil(items.length / SIZE);
  // الصفحة المحفوظة ممكن تبقى بره النطاق بعد فلترة — بنردّها للأخيرة
  let cur = Math.min(Math.max(c._pgPage || 1, 1), pages);
  c._pgPage = cur;

  // ⚠️ `fromClick` مش تفصيلة. `scrollIntoView` لازم تجري **بس** لما
  // المستخدم يدوس رقم صفحة. لو جرت في أول رسمة كمان، فتح الشاشة كان
  // هيزقّ الصفحة لمكان تاني من غير ما حد يطلب — والمستخدم بيقرا ده
  // على إنه عطل مش ميزة.
  const draw = (p, fromClick) => {
    cur = Math.min(Math.max(p, 1), pages);
    c._pgPage = cur;
    c.innerHTML = items.slice((cur - 1) * SIZE, cur * SIZE).map(cardFn).join('');
    _pagedBar(c, items.length, cur, SIZE, (n) => draw(n, true));
    if (fromClick) { try { c.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {} }
  };
  draw(cur, false);
}

// شريط الأرقام. بيستخدم نفس كلاسات `pagination.js` (`rd-pager`) عشان
// الشكل يفضل واحد في كل الشاشات — الستايل متحقون من هناك.
function _pagedBar(c, total, cur, size, onGo) {
  let bar = c.nextElementSibling;
  if (!bar || !bar.classList || !bar.classList.contains('rd-pager')) {
    bar = document.createElement('div');
    bar.className = 'rd-pager';
    c.parentNode.insertBefore(bar, c.nextSibling);
  }
  const pages = Math.ceil(total / size);
  if (pages <= 1) { bar.style.display = 'none'; bar.innerHTML = ''; return; }
  bar.style.display = '';
  bar.innerHTML = '';
  const btn = (label, page, o) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'rd-pg-btn' + (o && o.active ? ' active' : '');
    b.textContent = label;
    if (o && o.disabled) b.disabled = true;
    else b.addEventListener('click', () => onGo(page));
    bar.appendChild(b);
  };
  btn('‹', cur - 1, { disabled: cur <= 1 });
  const win = [];
  [1, 2, cur - 1, cur, cur + 1, pages - 1, pages].forEach(p => {
    if (p >= 1 && p <= pages && win.indexOf(p) === -1) win.push(p);
  });
  win.sort((a, b) => a - b);
  let last = 0;
  win.forEach(p => {
    if (last && p - last > 1) {
      const e = document.createElement('span');
      e.className = 'rd-pg-ell'; e.textContent = '…'; bar.appendChild(e);
    }
    btn(String(p), p, { active: p === cur });
    last = p;
  });
  btn('›', cur + 1, { disabled: cur >= pages });
}

function renderDevelopers() {
  const c = document.getElementById('developers-list');
  const term = (document.getElementById('dev-search')?.value || '').trim().toLowerCase();
  const list = (window._devCache || []).filter(d => !term || (d.name || '').toLowerCase().includes(term));
  // البحث بيرجّعنا للصفحة الأولى — غير كده اللي بيدوّر بيلاقي
  // نتيجة فاضية وهو واقف على صفحة ٧ من نتيجة فيها صفحتين.
  if (c) c._pgPage = 1;
  renderPaged(c, list, d => {
    const nm = (d.name || '').replace(/'/g, "\\'");
    return `
    <div class="card rounded-xl p-4 flex flex-col" style="cursor:pointer" ${__on('click', () => { viewDeveloperProjects((nm)) })}>
      <div style="height:64px;display:flex;align-items:center;justify-content:center;background:#fff;border-radius:8px;margin-bottom:10px;padding:6px">
        ${d.logo_url ? `<img loading="lazy" decoding="async" src="${esc(d.logo_url)}" alt="شعار ${esc(d.name)}" style="max-height:52px;max-width:100%;object-fit:contain" ${__on('error', function (event) { this.style.display='none' })}/>` : `<span style="color:#888">${esc(d.name)}</span>`}
      </div>
      <div class="font-bold text-slate-200 text-center">${esc(d.name)}</div>
      <div class="text-xs text-slate-500 mt-2 space-y-1">
        ${d.phone ? `<div>📞 <span dir="ltr">${esc(d.phone)}</span></div>` : ''}
        ${d.email ? `<div>✉️ <span dir="ltr">${esc(d.email)}</span></div>` : ''}
        ${d.website ? `<div>🌐 <a href="${d.website}" target="_blank" ${__on('click', (event) => { event.stopPropagation() })} class="text-crm-primary hover:underline">الموقع</a></div>` : ''}
      </div>
      <button ${__on('click', (event) => { event.stopPropagation();viewDeveloperProjects((nm)) })} class="btn btn-secondary btn-sm mt-3">🏗️ مشاريعه</button>
    </div>`;
  }, '<div class="col-span-full text-center text-slate-500/40 py-8">لا يوجد مطوّرين بهذا الاسم</div>');
}

function viewDeveloperProjects(name) {
  navigate('offplan');
  let tries = 0;
  const t = setInterval(() => {
    const sel = document.getElementById('offplan-dev-filter');
    if (sel && sel.options.length > 1) {
      const opt = [...sel.options].find(o => o.value === name);
      sel.value = opt ? name : '';
      if (typeof renderOffplanCards === 'function') renderOffplanCards();
      clearInterval(t);
    }
    if (++tries > 40) clearInterval(t);
  }, 150);
}

async function loadOffplan() {
  const container = $('#offplan-list');
  container.innerHTML = '<div class="col-span-full text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/offplan');
    const projects = data.projects || [];
    window._offplanCache = projects;
    const devs = [...new Set(projects.map(p => p.developer).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
    const sel = document.getElementById('offplan-dev-filter');
    if (sel) {
      const cur = sel.value;
      sel.innerHTML = '<option value="">كل المطورين (' + projects.length + ')</option>' +
        devs.map(dv => {
          const c = projects.filter(p => p.developer === dv).length;
          return '<option value="' + dv.replace(/"/g,'&quot;') + '">' + dv + ' (' + c + ')</option>';
        }).join('');
      sel.value = cur;
    }
    renderOffplanCards();
  } catch (err) { container.innerHTML = `<div class="col-span-full text-center text-crm-danger">${esc(err.message)}</div>`; }
}

// ⚠️ **الصور هنا لازم تفضل `loading="lazy"` — متشيلهاش.**
//
// الدالة دي بتبني كروت **كل** المشاريع مرة واحدة، و`static/js/pagination.js`
// بيخفي اللي بعد الـ٢٠ بـ`display:none` **بعد** ما الـHTML يتحقن.
// و`display:none` مابيلغيش تحميل صورة بدأ فعلاً — فالمتصفح كان بيحمّل
// كل الصور الخارجية عشان يعرض ٢٠ كارت.
//
// النتيجة المقاسة (Lighthouse على الشاشة دي): `LCP = 112.4 ثانية`
// و`TBT = 3,330 مللي` والنتيجة ٣٥ من ١٠٠ — أسوأ شاشة في النظام كله.
//
// الصورة الكسلانة جوّه عنصر مخفي **مابتتحمّلش خالص** — ده صلّح الـLCP
// (١١٢ ثانية → ٢.٣). لكن الـTBT فضل زي ما هو، لأنه من بناء الـDOM مش
// من الصور. عشان كده الرسم بقى بيعدّي على `renderPaged` اللي بيرسم
// الصفحة المطلوبة بس. الاتنين لازمين: الكسل للشبكة والترقيم للمعالج.
function renderOffplanCards() {
  const container = $('#offplan-list');
  const projects = window._offplanCache || [];
  const dev = document.getElementById('offplan-dev-filter')?.value || '';
  const statusLabels = { upcoming: 'قادم', active: 'نشط', sold_out: 'نفد', handed_over: 'تم التسليم' };
  const statusColors = { upcoming: 'crm-secondary', active: 'crm-success', sold_out: 'crm-danger', handed_over: 'sky-400' };
  const items = projects.map((p, i) => ({ p, i })).filter(x => !dev || x.p.developer === dev);
  // تغيير فلتر المطوّر بيرجّعنا لأول صفحة — نفس منطق البحث في المطورين.
  if (container) container._pgPage = 1;
  renderPaged(container, items, ({ p, i }) => `
      <div class="card rounded-xl p-5" style="cursor:pointer" ${__on('click', () => { openOffplanDetail((i)) })}>
        ${(p.images && p.images.length) ? `<img loading="lazy" decoding="async" src="${p.images[0]}" alt="" style="width:100%;height:140px;object-fit:cover;border-radius:10px;margin-bottom:10px" />` : ''}
        <div class="flex items-center justify-between mb-3">
          <h3 class="font-bold text-slate-200">${esc(p.name)}</h3>
          <span class="chip bg-${statusColors[p.status]||'sky-500'}/12 text-${statusColors[p.status]||'sky-500'} border border-${statusColors[p.status]||'sky-500'}/25">${statusLabels[p.status]||p.status}</span>
        </div>
        <div class="text-xs text-slate-500 space-y-1">
          <div>🏗️ ${p.developer || '—'}</div>
          <div>📍 ${p.location || '—'}</div>
          <div>🏢 ${p.total_units || 0} وحدة — ${p.sold_units || 0} مباعة</div>
          ${p.handover_date ? `<div>📅 تسليم: ${p.handover_date}</div>` : ''}
          ${p.price_from ? `<div>💰 ${p.price_to ? ('من ' + Number(p.price_from).toLocaleString() + ' إلى ' + Number(p.price_to).toLocaleString()) : ('تبدأ من ' + Number(p.price_from).toLocaleString())} AED</div>` : ''}
        </div>
        <div class="flex gap-2 mt-3">
          <button ${__on('click', (event) => { event.stopPropagation();editOffplan((i)) })} class="btn btn-secondary btn-sm">✏️ تعديل</button>
          <button ${__on('click', (event) => { event.stopPropagation();openOffplanDetail((i)) })} class="btn btn-ghost btn-sm">👁️ التفاصيل</button>
        </div>
      </div>`, '<div class="col-span-full text-center text-slate-500/40 py-8">لا توجد مشاريع لهذا المطوّر</div>');
}

// ===== Off-plan (BeHomes-style) =====
function bhQuarter(d){ if(!d) return '—'; const dt=new Date(d); if(isNaN(dt)) return d; return 'Q'+(Math.floor(dt.getMonth()/3)+1)+' '+dt.getFullYear(); }
function bhImgs(p){ let a=p.images; if(typeof a==='string'){try{a=JSON.parse(a)}catch(e){a=[]}} return Array.isArray(a)?a.filter(Boolean):[]; }
function bhArr(v){ if(typeof v==='string'){try{v=JSON.parse(v)}catch(e){return []}} return Array.isArray(v)?v:[]; }
const BH_STATUS={upcoming:'قادم',active:'نشط',sold_out:'نفد',handed_over:'تم التسليم'};

async function loadOffplan(){
  closeOffplanDetail();
  const container = $('#offplan-list');
  container.innerHTML = '<div class="bh-empty">جاري التحميل…</div>';
  try{
    const data = await api('/api/offplan');
    const projects = data.projects || [];
    window._offplanCache = projects;
    bhFillFilters(projects);
    bhFilter();
  }catch(err){ container.innerHTML = `<div class="bh-empty">${esc(err.message)}</div>`; }
}

function bhFillFilters(projects){
  const cs=$('#bh-f-city'), ds=$('#bh-f-dev');
  if(cs){ const cities=[...new Set(projects.map(p=>p.city).filter(Boolean))].sort();
    cs.innerHTML='<option value="">كل المدن</option>'+cities.map(c=>`<option value="${c}">${c}</option>`).join(''); }
  if(ds){ const devs=[...new Set(projects.map(p=>p.developer).filter(Boolean))].sort();
    ds.innerHTML='<option value="">كل المطورين</option>'+devs.map(d=>`<option value="${d}">${d}</option>`).join(''); }
}

function bhFilter(){
  const all=window._offplanCache||[];
  const g=id=>{const e=$('#'+id);return e?e.value:'';};
  const q=(g('bh-q')||'').trim().toLowerCase();
  const city=g('bh-f-city'), dev=g('bh-f-dev'), st=g('bh-f-status'), pr=g('bh-f-price');
  let lo=0,hi=Infinity; if(pr){const a=pr.split('-');lo=+a[0];hi=+a[1];}
  const shown=all.filter(p=>{
    if(q && !(`${esc(p.name||'')} ${p.developer||''} ${p.location||''} ${p.city||''}`).toLowerCase().includes(q)) return false;
    if(city && p.city!==city) return false;
    if(dev && p.developer!==dev) return false;
    if(st && p.status!==st) return false;
    if(pr){const v=Number(p.price_from||0); if(v<lo||v>hi) return false;}
    return true;
  });
  window._offplanShown=shown;
  bhRenderCards(shown);
}

function bhRenderCards(projects){
  const container = $('#offplan-list');
  const total = (window._offplanCache||[]).length;
  if($('#bh-count')) $('#bh-count').textContent = total + ' مشروع';
  if($('#bh-results')) $('#bh-results').textContent = 'عدد النتائج: ' + projects.length;
  if(!projects.length){ container.innerHTML = '<div class="bh-empty">🏗️ لا توجد مشاريع مطابقة</div>'; return; }
  container.innerHTML = projects.map((p,idx)=>{
    const imgs=bhImgs(p); const img=imgs[0]||'';
    return `<div class="bh-card" data-i="${idx}">
      <div class="bh-media">
        ${img?`<img src="${img}" alt="" ${__on('error', function (event) { this.style.display='none' })}>`:''}
        <span class="bh-ribbon">${BH_STATUS[p.status]||'مشروع'}</span>
        <div class="bh-acts"><span class="bh-act">＋</span><span class="bh-act">♡</span><span class="bh-act">↗</span></div>
        ${p.handover_date?`<span class="bh-handover">${bhQuarter(p.handover_date)}</span>`:''}
      </div>
      <div class="bh-body">
        <div class="bh-title">${esc(p.name||'—')}</div>
        <div class="bh-loc"><span class="ic">📍</span> ${p.location||p.city||'—'}${p.developer?' · '+p.developer:''}</div>
        <div class="bh-price">${p.price_from?'من '+Number(p.price_from).toLocaleString()+' <small>AED</small>':'السعر عند الطلب'}</div>
      </div>
    </div>`;
  }).join('');
  container.onclick=function(e){ const c=e.target.closest('.bh-card'); if(c) openOffplanByIndex(+c.dataset.i); };
}

let _bhGal=[], _bhGalIdx=0;
function openOffplanByIndex(i){ const p=(window._offplanShown||window._offplanCache||[])[i]; if(p) bhShowDetail(p); }
function openOffplanDetail(id){ const p=(window._offplanCache||[]).find(x=>String(x.id)===String(id)); if(p) bhShowDetail(p); }
let _bhDetailMap = null;
function bhScrollSec(id){
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  document.querySelectorAll('#bh-detail .bh-dtab').forEach(t => t.classList.toggle('active', t.dataset.sec === id));
  if (id === 'bhsec-map' && _bhDetailMap) setTimeout(() => _bhDetailMap.invalidateSize(), 250);
}
async function bhInitDetailMap(p){
  await ensureLib('leaflet');   // Leaflet مابقاش متحمّل مقدماً
  const el = document.getElementById('bh-detail-map');
  if (!el) return;
  const lat = parseFloat(p.lat), lng = parseFloat(p.lng);
  if (_bhDetailMap) { try { _bhDetailMap.remove(); } catch(e){} _bhDetailMap = null; }
  if (isNaN(lat) || isNaN(lng)) {
    el.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--color-text-dim);font-size:13px;text-align:center;padding:16px">لا توجد إحداثيات (lat/lng) لهذا المشروع — تقدر تضيفها من زر التعديل</div>';
    return;
  }
  _bhDetailMap = L.map(el, { scrollWheelZoom: false }).setView([lat, lng], 14);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { maxZoom: 19, attribution: '© OpenStreetMap · © CARTO' }).addTo(_bhDetailMap);
  L.marker([lat, lng]).addTo(_bhDetailMap).bindPopup('<b>' + (p.name || 'المشروع') + '</b>' + (p.location ? '<br>' + p.location : '')).openPopup();
  setTimeout(() => _bhDetailMap.invalidateSize(), 250);
}
function bhShowDetail(p){
  _bhGal = bhImgs(p); _bhGalIdx = 0;
  const amen = bhArr(p.amenities);
  const rows = [
    ['سعر', p.price_from ? `من ${Number(p.price_from).toLocaleString()}${p.price_to ? ' إلى ' + Number(p.price_to).toLocaleString() : ''} <small>AED</small>` : 'عند الطلب'],
    ['مطوّر', p.developer || '—'],
    ['تاريخ التسليم', bhQuarter(p.handover_date)],
    ['موقع', `${p.location || '—'}${p.city ? ` <small>(${p.city})</small>` : ''}`],
    ['عدد الوحدات', `${p.total_units || 0} <small>(${p.sold_units || 0} مباعة)</small>`],
    ['الحالة', BH_STATUS[p.status] || p.status || '—'],
    ['ID', p.id]
  ];
  const thumbs = _bhGal.map((g, i) => `<img loading="lazy" decoding="async" src="${g}" alt="مخطط أو صورة ${i + 1}" class="${i === 0 ? 'active' : ''}" ${__on('click', () => { bhGalSet((i)) })} ${__on('error', function (event) { this.style.opacity=.4 })}>`).join('');
  const amenHtml = amen.length ? amen.map(a => `<div class="bh-amen-item"><span class="ai">✓</span>${a}</div>`).join('') : '<div class="bh-amen-item"><span class="ai">ℹ️</span>لا توجد سمات مضافة</div>';
  const brochure = p.brochure_url ? `<a href="${p.brochure_url}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm">📄 تحميل البروشور</a>` : '<div class="bh-about">لا يوجد بروشور مرفوع.</div>';
  const planImgs = _bhGal.length ? `<div style="display:flex;gap:10px;flex-wrap:wrap">${_bhGal.map(g => `<img loading="lazy" decoding="async" src="${g}" alt="" style="width:220px;height:150px;object-fit:cover;border-radius:10px;border:1px solid var(--color-border)" ${__on('error', function (event) { this.style.display='none' })}>`).join('')}</div>` : '<div class="bh-about">لا توجد مخططات/صور مرفوعة.</div>';
  $('#bh-detail').innerHTML = `
    <div class="bh-dtop">
      <div style="display:flex;gap:14px;align-items:flex-start">
        <div class="bh-back" ${__on('click', () => { closeOffplanDetail() })}>‹</div>
        <div><div class="bh-dtitle">${esc(p.name || '—')}</div>
          <div style="display:flex;gap:8px;margin-top:9px"><span class="bh-pill bh-pill-off">Off-plan</span><span class="bh-pill bh-pill-hot">${BH_STATUS[p.status] || 'مشروع'}</span></div>
        </div>
      </div>
      <button class="bh-add" ${__on('click', () => { editOffplan((p.id)) })}>✏️ تعديل</button>
    </div>
    <div class="bh-dtabs">
      <div class="bh-dtab active" data-sec="bhsec-info" ${__on('click', () => { bhScrollSec('bhsec-info') })}>معلومات المشروع</div>
      <div class="bh-dtab" data-sec="bhsec-about" ${__on('click', () => { bhScrollSec('bhsec-about') })}>عن</div>
      <div class="bh-dtab" data-sec="bhsec-amen" ${__on('click', () => { bhScrollSec('bhsec-amen') })}>سمات</div>
      <div class="bh-dtab" data-sec="bhsec-map" ${__on('click', () => { bhScrollSec('bhsec-map') })}>الموقع</div>
      <div class="bh-dtab" data-sec="bhsec-files" ${__on('click', () => { bhScrollSec('bhsec-files') })}>الملفات</div>
      <div class="bh-dtab" data-sec="bhsec-plans" ${__on('click', () => { bhScrollSec('bhsec-plans') })}>المخططات</div>
      <div class="bh-dtab" data-sec="bhsec-dev" ${__on('click', () => { bhScrollSec('bhsec-dev') })}>المطوّر</div>
    </div>
    <div id="bhsec-info" class="bh-dmain">
      <div>${rows.map(r => `<div class="bh-irow"><div class="k">${r[0]}</div><div class="v">${r[1]}</div></div>`).join('')}</div>
      <div>
        <div class="bh-gal">${_bhGal.length ? `<img id="bh-galmain" alt="الصورة الرئيسية للمشروع" src="${_bhGal[0]}" ${__on('error', function (event) { this.style.display='none' })}>` : ''}
          ${_bhGal.length > 1 ? `<div class="bh-gnav prev" ${__on('click', () => { bhGalStep(-1) })}>‹</div><div class="bh-gnav next" ${__on('click', () => { bhGalStep(1) })}>›</div>` : ''}
        </div>
        ${_bhGal.length ? `<div class="bh-thumbs">${thumbs}</div>` : ''}
      </div>
    </div>
    <div id="bhsec-about" class="bh-sec"><h2>عن</h2><div class="bh-about">${esc(p.description || 'لا يوجد وصف للمشروع.')}</div></div>
    <div id="bhsec-amen" class="bh-sec"><h2>سمات</h2><div class="bh-amen">${amenHtml}</div></div>
    <div id="bhsec-map" class="bh-sec"><h2>📍 موقع المشروع</h2><div id="bh-detail-map" style="height:380px;width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--color-border);background:var(--color-surface)"></div>${p.location ? `<div class="bh-about" style="margin-top:8px">📍 ${p.location}${p.city ? ' · ' + p.city : ''}</div>` : ''}</div>
    <div id="bhsec-files" class="bh-sec"><h2>الملفات</h2>${brochure}</div>
    <div id="bhsec-plans" class="bh-sec"><h2>المخططات والصور</h2>${planImgs}</div>
    <div id="bhsec-dev" class="bh-sec"><h2>المطوّر</h2><div class="bh-about">${p.developer || '—'}</div></div>`;
  $('#bh-listing').classList.add('bh-hidden');
  $('#bh-detail').classList.remove('bh-hidden');
  $('#bh-offplan').scrollIntoView({ block: 'start' });
  setTimeout(() => bhInitDetailMap(p), 80);
}
function bhGalSet(i){_bhGalIdx=i;const m=$('#bh-galmain');if(m){m.src=_bhGal[i];m.style.display='block';}document.querySelectorAll('#bh-detail .bh-thumbs img').forEach((t,k)=>t.classList.toggle('active',k===i));}
function bhGalStep(d){if(!_bhGal.length)return;bhGalSet((_bhGalIdx+d+_bhGal.length)%_bhGal.length);}
function closeOffplanDetail(){const d=$('#bh-detail');if(d)d.classList.add('bh-hidden');const l=$('#bh-listing');if(l)l.classList.remove('bh-hidden');}

function showOffplanModal() {
  const idEl=document.getElementById('op-id'); if(idEl) idEl.value=''; window._opEditImages=[]; window._opEditBrochure=null;
  const t=document.querySelector('#offplan-modal h3'); if(t) t.textContent='مشروع على الخريطة جديد';
  $('#offplan-form').reset(); $('#offplan-modal').classList.remove('hidden');
}
function hideOffplanModal() { $('#offplan-modal').classList.add('hidden'); }
function editOffplan(key){
  // key ممكن يكون id (string) أو index (number) — ندوّر بالاتنين
  const cache = window._offplanCache || [];
  const p = cache.find(x => String(x.id) === String(key)) || cache[key];
  if(!p) return;
  document.getElementById('op-id').value=p.id;
  window._opEditImages = Array.isArray(p.images)?p.images.slice():[];
  $('#op-name').value=p.name||''; $('#op-developer').value=p.developer||''; $('#op-location').value=p.location||'';
  $('#op-units').value=p.total_units||''; $('#op-handover').value=p.handover_date||'';
  $('#op-price-from').value=p.price_from||''; $('#op-price-to').value=p.price_to||'';
  $('#op-status').value=p.status||'upcoming'; $('#op-desc').value=p.description||'';
  window._opEditBrochure = p.brochure_url || null;
  if($('#op-city')) $('#op-city').value=p.city||'';
  if($('#op-sold')) $('#op-sold').value=p.sold_units||'';
  if($('#op-coords')) $('#op-coords').value=(p.lat&&p.lng)?(p.lat+', '+p.lng):'';
  if($('#op-amenities')) $('#op-amenities').value=(Array.isArray(p.amenities)?p.amenities.join(', '):'');
  const t=document.querySelector('#offplan-modal h3'); if(t) t.textContent='✏️ تعديل المشروع';
  $('#offplan-modal').classList.remove('hidden');
}
function openOffplanDetail(i){
  const p=(window._offplanCache||[])[i]; if(!p) return;
  const sl={upcoming:'قادم',active:'نشط',sold_out:'نفد',handed_over:'تم التسليم'};
  const imgs=(p.images&&p.images.length)?`<div style="display:flex;gap:8px;overflow-x:auto;margin-bottom:12px">${p.images.map(u=>`<img loading="lazy" decoding="async" src="${u}" alt="" style="height:160px;border-radius:10px;object-fit:cover" />`).join('')}</div>`:'';
  document.getElementById('offplan-detail-content').innerHTML=`
    <div class="flex items-center justify-between mb-3">
      <h3 class="text-xl font-bold text-crm-primary">${esc(p.name||'—')}</h3>
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden') })} class="text-slate-500 hover:text-red-400 text-2xl">✕</button>
    </div>
    ${imgs}
    <div class="space-y-2 text-sm text-slate-300">
      <div>🏗️ المطور: ${esc(p.developer||'—')}</div>
      <div>📍 الموقع: ${esc(p.location||'—')}</div>
      <div>🏢 الوحدات: ${p.total_units||0} — مباع: ${p.sold_units||0}</div>
      <div>📅 التسليم: ${p.handover_date||'—'}</div>
      <div>💰 السعر: ${p.price_from?Number(p.price_from).toLocaleString()+' إلى '+Number(p.price_to||0).toLocaleString()+' AED':'—'}</div>
      <div>🔖 الحالة: ${sl[p.status]||p.status||'—'}</div>
      ${p.description?`<div style="white-space:pre-wrap;margin-top:8px;padding-top:8px;border-top:1px solid rgba(148,163,184,.2)">${esc(p.description)}</div>`:''}
    </div>
    <div class="flex gap-2 mt-4">
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden');editOffplan((i)) })} class="btn btn-primary btn-sm">✏️ تعديل</button>
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden') })} class="btn btn-secondary btn-sm">إغلاق</button>
    </div>`;
  document.getElementById('offplan-detail-modal').classList.remove('hidden');
}
async function _opUpload(file){
  const fd=new FormData(); fd.append('file',file); fd.append('title',file.name); fd.append('entity_type','property'); fd.append('category','listings');
  const res=await fetch('/api/documents',{method:'POST',headers:{'Authorization':'Bearer '+accessToken},body:fd});
  const b=await res.json().catch(()=>({})); if(!res.ok) throw new Error(b.message||'فشل الرفع');
  const d=b.data||b; return d.file_url||d.url||(d.document&&d.document.file_url)||null;
}

$('#offplan-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    let images = Array.isArray(window._opEditImages) ? window._opEditImages.slice() : [];
    const fi = document.getElementById('op-images');
    if (fi && fi.files && fi.files.length) { for (const f of fi.files) { try { const u = await _opUpload(f); if (u) images.push(u); } catch(_e){} } }
    let brochure = window._opEditBrochure || null;
    const _opbf = document.getElementById('op-brochure');
    if (_opbf && _opbf.files && _opbf.files[0]) { try { const u = await _opUpload(_opbf.files[0]); if (u) brochure = u; } catch(_e){} }
    const _opco = _parseCoords(($('#op-coords')||{}).value||'');
    const _opAmen = ($('#op-amenities')?.value||'').split(/[\n,]+/).map(s=>s.trim()).filter(Boolean);
    const body = {
      name: $('#op-name').value.trim(),
      developer: $('#op-developer').value.trim(),
      location: $('#op-location').value.trim(),
      city: ($('#op-city')?.value||'').trim() || null,
      total_units: parseInt($('#op-units').value) || null,
      sold_units: parseInt($('#op-sold')?.value) || 0,
      handover_date: $('#op-handover').value || null,
      price_from: parseFloat($('#op-price-from').value) || null,
      price_to: parseFloat($('#op-price-to').value) || null,
      status: $('#op-status').value,
      description: $('#op-desc').value.trim(),
      amenities: _opAmen,
      lat: _opco.lat,
      lng: _opco.lng,
      brochure_url: brochure,
      images: images,
    };
    const _opId = document.getElementById('op-id').value;
    if (_opId) { await api('/api/offplan/' + _opId, { method: 'PATCH', body }); toast('✅ تم تعديل المشروع'); }
    else { await api('/api/offplan', { method: 'POST', body }); toast('✅ تم إضافة المشروع'); }
    hideOffplanModal(); $('#offplan-form').reset(); loadOffplan();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// TRANSACTIONS & COMMISSIONS
// ============================================================
// Filters
let txnTypeFilter = '';   // '' | 'sale' | 'rent'
let _txnSearchTimer = null;

document.getElementById('txn-status')?.addEventListener('change', loadTransactions);
document.getElementById('txn-search')?.addEventListener('input', () => {
  clearTimeout(_txnSearchTimer);
  _txnSearchTimer = setTimeout(loadTransactions, 300);
});

// Wire tab pills (Type filter)
document.querySelectorAll('#txn-type-tabs .view-toggle').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#txn-type-tabs .view-toggle').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    txnTypeFilter = btn.dataset.txnType || '';
    loadTransactions();
  });
});

const TXN_STATUS_LABELS = {
  get pending() { return getLang() === 'en' ? 'Pending' : 'قيد الانتظار'; },
  get approved() { return getLang() === 'en' ? 'Approved' : 'موافق'; },
  get completed() { return getLang() === 'en' ? 'Completed' : 'مكتمل'; },
  get cancelled() { return getLang() === 'en' ? 'Cancelled' : 'ملغي'; }
};
const TXN_STATUS_BADGE  = { pending: 'badge-warning', approved: 'badge-info', completed: 'badge-success', cancelled: 'badge-danger' };

function viewTransaction(id) {
  const t = (window._txnsCache || []).find(x => String(x.id) === String(id));
  if (!t) return;
  const typeLabel = t.type === 'sale' ? '🏠 بيع' : '🔑 إيجار';
  const statusLabel = (typeof TXN_STATUS_LABELS !== 'undefined' && TXN_STATUS_LABELS[t.status]) || t.status || '—';
  const html = '<div style="font-family:Cairo,sans-serif;padding:20px;min-width:300px">'+
    '<h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:var(--color-primary)">🧾 تفاصيل العملية</h3>'+
    '<div style="line-height:2.2;font-size:14px">'+
    '📅 <b>التاريخ:</b> '+(t.created_at ? new Date(t.created_at).toLocaleDateString(LOC()) : '—')+'<br>'+
    '🏠 <b>العقار:</b> '+((t.listings && t.listings.title) || '—')+'<br>'+
    '👤 <b>المشتري/المستأجر:</b> '+((t.leads && t.leads.name) || '—')+'<br>'+
    '🔖 <b>النوع:</b> '+typeLabel+'<br>'+
    '💰 <b>المبلغ:</b> '+Number(t.amount||0).toLocaleString()+' AED<br>'+
    '🟢 <b>العمولة:</b> '+Number(t.commission_amount||0).toLocaleString()+' AED<br>'+
    '📊 <b>الحالة:</b> '+statusLabel+'<br>'+
    (t.notes?'📝 <b>ملاحظات:</b> '+t.notes+'<br>':'')+
    '</div></div>';
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  modal.innerHTML = `<div class="card rounded-xl max-w-md w-full mx-4" style="max-height:80vh;overflow-y:auto">${html}<div style="padding:0 20px 20px;display:flex;gap:8px"><button ${__on('click', function (event) { editTransaction((t.id));this.closest('.fixed').remove() })} class="btn btn-primary btn-sm">✏️ تعديل</button><button ${__on('click', function (event) { deleteTransaction((t.id));this.closest('.fixed').remove() })} class="btn btn-sm" style="color:var(--color-danger)">🗑️ حذف</button><button ${__on('click', function (event) { this.closest('.fixed').remove() })} class="btn btn-ghost btn-sm">إغلاق</button></div></div>`;
  document.body.appendChild(modal);
}

async function loadTransactions() {
  const status = $('#txn-status')?.value;
  const search = $('#txn-search')?.value?.trim();
  const qs = new URLSearchParams();
  if (status) qs.set('status', status);
  if (txnTypeFilter) qs.set('type', txnTypeFilter);
  if (search) qs.set('search', search);

  const body = $('#txn-body');
  body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/transactions?' + qs.toString());
    const txns = data.transactions || [];
    window._txnsCache = txns;
    const summary = data.summary || {};

    // KPI cards
    $('#txn-summary').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">إجمالي العمليات</div>
        <div class="kpi-value" style="color: var(--color-primary);">${(summary.total_count || 0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">عبر كل الحالات</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">إجمالي المبالغ</div>
        <div class="kpi-value" style="color: var(--color-success); font-size: var(--fs-3xl);">${Number(summary.total_amount||0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">AED</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">إجمالي العمولات</div>
        <div class="kpi-value" style="color: var(--color-accent); font-size: var(--fs-3xl);">${Number(summary.total_commission||0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">AED</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">قيد الانتظار</div>
        <div class="kpi-value" style="color: var(--color-warning);">${summary.pending_count || 0}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">يحتاج موافقة</div>
      </div>`;

    // Table rows
    if (!txns.length) {
      body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">لا توجد عمليات بالفلاتر الحالية</td></tr>';
      return;
    }
    body.innerHTML = txns.map(t => {
      const statusBadge = TXN_STATUS_BADGE[t.status] || 'badge-muted';
      const statusLabel = TXN_STATUS_LABELS[t.status] || t.status;
      const typeBadge = t.type === 'sale' ? 'badge-info' : 'badge-primary';
      const typeLabel = t.type === 'sale' ? '🏠 بيع' : '🔑 إيجار';
      const payMap = { collected: ['badge-success','✅ محصّل'], partial: ['badge-warning','◐ جزئي'], overdue: ['badge-danger','⚠️ متأخر'], due: ['badge-muted','⏳ مستحق'], cancelled: ['badge-muted','ملغي'] };
      const pm = payMap[t.payment_status || 'due'] || payMap.due;
      const canCollect = (t.status === 'approved' || t.status === 'completed') && t.payment_status !== 'collected';
      return `
      <tr ${__on('click', () => { viewTransaction((t.id)) })} style="cursor:pointer">
        <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${new Date(t.created_at).toLocaleDateString(LOC())}</td>
        <td><div style="font-weight: var(--fw-semibold); font-size: var(--fs-sm);">${esc(t.listings?.title || '—')}</div></td>
        <td style="font-size: var(--fs-sm);" ${__on('click', (event) => { event.stopPropagation() })}>${t.owner_id ? `<span ${__on('click', () => { openOwnerDetail((t.owner_id)) })} style="cursor:pointer;color:var(--color-primary);text-decoration:underline">${esc(t.owners?.name || 'المالك')}</span>` : '—'}</td>
        <td style="font-size: var(--fs-sm);">${esc(t.leads?.name || '—')}</td>
        <td><span class="badge ${typeBadge}">${typeLabel}</span></td>
        <td style="text-align: end; font-family: var(--font-mono); font-weight: var(--fw-bold); color: var(--color-text);">${Number(t.amount||0).toLocaleString()}</td>
        <td style="text-align: end; font-family: var(--font-mono); color: var(--color-success); font-weight: var(--fw-semibold);">${Number(t.commission_amount||0).toLocaleString()}</td>
        <td><span class="badge ${statusBadge}">${statusLabel}</span><br><span class="badge ${pm[0]}" style="font-size:10px;margin-top:3px;display:inline-block;">${pm[1]}</span></td>
        <td style="display:flex;gap:4px;align-items:center;flex-wrap:wrap" ${__on('click', (event) => { event.stopPropagation() })}>
          <button ${__on('click', () => { editTransaction((t.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
          <button ${__on('click', () => { deleteTransaction((t.id)) })} class="btn btn-ghost btn-sm" title="حذف" style="color:var(--color-danger)">🗑️</button>
          ${t.status === 'pending' ? `<button ${__on('click', () => { approveTxn((t.id)) })} class="btn btn-success btn-sm" title="موافقة">✅</button>` : ''}
          ${canCollect ? `<button ${__on('click', () => { collectTxn((t.id), (Number(t.commission_amount||0)), (Number(t.collected_amount||0))) })} class="btn btn-secondary btn-sm" title="تسجيل تحصيل">💵</button>` : ''}
        </td>
      </tr>`;
    }).join('');
  } catch (err) {
    body.innerHTML = `<tr><td colspan="9" style="padding: var(--space-6); text-align: center; color: var(--color-danger);">${esc(err.message)}</td></tr>`;
  }
}

async function approveTxn(id) {
  try {
    await api(`/api/transactions/${id}/approve`, { method: 'POST' });
    toast('✅ تمت الموافقة');
    loadTransactions();
  } catch (err) { toast(err.message, 'error'); }
}

async function collectTxn(id, commission, collected) {
  const remaining = Math.max((commission || 0) - (collected || 0), 0);
  const input = prompt(`💵 تسجيل تحصيل\nالعمولة: ${Number(commission||0).toLocaleString()} AED\nمحصّل سابقًا: ${Number(collected||0).toLocaleString()} AED\nالمتبقي: ${remaining.toLocaleString()} AED\n\nاكتب المبلغ المُحصّل الآن (فاضي = المتبقي كامل):`, remaining ? String(remaining) : '');
  if (input === null) return;
  const amount = input.trim() === '' ? remaining : parseFloat(input);
  if (isNaN(amount) || amount <= 0) { toast('مبلغ غير صحيح', 'error'); return; }
  try {
    await api(`/api/transactions/${id}/collect`, { method: 'POST', body: { amount, add_to_previous: true } });
    toast('✅ اتسجّل التحصيل', 'success');
    loadTransactions();
    if (typeof loadSolAccounts === 'function' && document.querySelector('.sol-panel[data-sol="accounts"]')?.style.display !== 'none') loadSolAccounts();
  } catch (err) { toast(err.message, 'error'); }
}

async function editTransaction(id) {
  try {
    const data = await api('/api/transactions/' + id);
    const t = data.transaction || data.data || data;
    showTransactionModal();
    _editTxnId = id;
    const f = (sel, val) => { const e = document.querySelector(sel); if (e) e.value = val || ''; };
    f('#tx-type', t.type);
    f('#tx-listing', t.listing_id);
    f('#tx-lead', t.lead_id);
    f('#tx-amount', t.amount);
    f('#tx-commission-rate', t.commission_rate);
    f('#tx-commission-amount', t.commission_amount);
    f('#tx-status', t.status);
    f('#tx-notes', t.notes);
  } catch(e) { toast(e.message, 'error'); }
}
let _editTxnId = null;

function viewOwner(o) {
  const html = '<div style="font-family:Cairo,sans-serif;padding:20px;min-width:300px">'+
    '<h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:var(--color-primary)">👤 '+o.name+'</h3>'+
    '<div style="line-height:2.2;font-size:14px">'+
    '📱 <b>الموبايل:</b> '+(o.phone||'—')+'<br>'+
    '📧 <b>الإيميل:</b> '+(o.email||'—')+'<br>'+
    '🏢 <b>النوع:</b> '+(o.type==='company'?'شركة':'فرد')+'<br>'+
    (o.company_name?'🏢 <b>الشركة:</b> '+o.company_name+'<br>':'')+
    (o.nationality?'🌍 <b>الجنسية:</b> '+o.nationality+'<br>':'')+
    '🏠 <b>العقارات:</b> '+(o.listings_count||0)+'<br>'+
    (o.notes?'📝 <b>ملاحظات:</b> '+o.notes+'<br>':'')+
    '</div></div>';
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  modal.innerHTML = `<div class="card rounded-xl max-w-md w-full mx-4" style="max-height:80vh;overflow-y:auto">${html}<div style="padding:0 20px 20px;display:flex;gap:8px"><button ${__on('click', function (event) { editOwner((o.id));this.closest('.fixed').remove() })} class="btn btn-primary btn-sm">✏️ تعديل</button><button ${__on('click', function (event) { deleteOwner((o.id));this.closest('.fixed').remove() })} class="btn btn-sm" style="color:var(--color-danger)">🗑️ حذف</button><button ${__on('click', function (event) { this.closest('.fixed').remove() })} class="btn btn-ghost btn-sm">إغلاق</button></div></div>`;
  document.body.appendChild(modal);
}

// ===== EXTERNAL SALES =====
let esData = []; let _esEditId = null; let esDebounce = null;
function esOnSearch(v){ clearTimeout(esDebounce); esDebounce=setTimeout(function(){ loadExternalSales(v); },300); }
async function loadExternalSales(search){
  const body=document.getElementById('es-body'); if(!body) return;
  body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try{
    const q = search? ('?search='+encodeURIComponent(search)) : '';
    const d = await api('/api/external-sales'+q);
    esData = d.external_sales || (d.data&&d.data.external_sales) || [];
    window._extSalesCache = esData;
    const tc=document.getElementById('es-total'); if(tc) tc.textContent=esData.length;
    if(!esData.length){ body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-slate-500/40">لا يوجد سيلز خارجي</td></tr>'; return; }
    body.innerHTML=esData.map(function(x){
      var wa=(x.phone||'').replace(/[^0-9]/g,'');
      return `<tr class="border-t border-slate-700/30 hover:bg-crm-surface/40"><td class="p-3 font-medium">${esc(x.name||'—')}</td><td class="p-3 font-mono text-xs">${x.phone||'—'}</td><td class="p-3 text-xs text-slate-400">${esc(x.company_name||'—')}</td><td class="p-3 text-center text-crm-primary font-bold">${x.alsaeb_pct!=null?x.alsaeb_pct+'%':'—'}</td><td class="p-3 text-center text-emerald-400 font-bold">${x.sales_pct!=null?x.sales_pct+'%':'—'}</td><td class="p-3 whitespace-nowrap">${wa?'<a href="tel:'+x.phone+'" title="اتصال">📞</a> <a href="https://wa.me/'+wa+'" target="_blank" title="واتساب">💬</a> ':''}<button ${__on('click', () => { editES((x.id)) })} class="text-crm-primary" title="تعديل">✏️</button> <button ${__on('click', () => { deleteES((x.id)) })} class="text-red-400" title="حذف">🗑️</button></td></tr>`;
    }).join('');
  }catch(e){ body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-crm-danger">'+e.message+'</td></tr>'; }
}
function showESModal(){ _esEditId=null; var f=document.getElementById('es-form'); if(f) f.reset(); var a=document.getElementById('es-alsaeb'); if(a)a.value=50; var sp=document.getElementById('es-sales'); if(sp)sp.value=50; document.getElementById('es-modal-title').textContent='سيلز خارجي جديد'; document.getElementById('es-modal').classList.remove('hidden'); }
function hideESModal(){ document.getElementById('es-modal').classList.add('hidden'); }
function editES(id){ var x=esData.find(function(e){return String(e.id)===String(id);}); if(!x) return; _esEditId=id;
  var set=function(i,v){ var el=document.getElementById(i); if(el) el.value=(v==null?'':v); };
  set('es-name',x.name); set('es-phone',x.phone); set('es-email',x.email); set('es-nat',x.nationality); set('es-id',x.id_number); set('es-company',x.company_name); set('es-company-details',x.company_details); set('es-alsaeb',x.alsaeb_pct); set('es-sales',x.sales_pct); set('es-notes',x.notes);
  document.getElementById('es-modal-title').textContent='تعديل السيلز الخارجي'; document.getElementById('es-modal').classList.remove('hidden');
}
async function deleteES(id){ if(!confirm('حذف السيلز الخارجي ده؟')) return; try{ await api('/api/external-sales/'+id,{method:'DELETE'}); toast('تم الحذف'); loadExternalSales(); }catch(e){ toast(e.message,'error'); } }
document.addEventListener('submit', function(ev){
  if(!ev.target || ev.target.id!=='es-form') return;
  ev.preventDefault();
  var val=function(i){ var el=document.getElementById(i); return el?el.value.trim():''; };
  var num=function(i){ var x=parseFloat(val(i)); return isNaN(x)?null:x; };
  var payload={ name:val('es-name'), phone:val('es-phone')||null, email:val('es-email')||null, nationality:val('es-nat')||null, id_number:val('es-id')||null, company_name:val('es-company')||null, company_details:val('es-company-details')||null, alsaeb_pct:num('es-alsaeb'), sales_pct:num('es-sales'), notes:val('es-notes')||null };
  (async function(){ try{
    if(_esEditId){ await api('/api/external-sales/'+_esEditId,{method:'PATCH',body:payload}); toast('تم التعديل ✅'); }
    else { await api('/api/external-sales',{method:'POST',body:payload}); toast('تم الإضافة ✅'); }
    hideESModal(); loadExternalSales();
  }catch(err){ toast(err.message,'error'); } })();
});
// ===== end EXTERNAL SALES =====
window._txnDocs = [];
function txdCatLabel(c){ return {passport:'🛂 جواز', id:'🪪 هوية', contract:'📄 عقد', other:'📎 أخرى'}[c] || c; }
function txdPick(){ var fi=document.getElementById('txd-file'); if(!fi) return; fi.value=''; fi.click(); }
function txdOnFile(){
  var fi=document.getElementById('txd-file'); var f=fi.files[0]; if(!f) return;
  var cat=(document.getElementById('txd-cat')||{}).value||'other';
  var note=((document.getElementById('txd-note')||{}).value||'').trim();
  window._txnDocs.push({ file:f, name:f.name, category:cat, note:note });
  var ni=document.getElementById('txd-note'); if(ni) ni.value='';
  txdRender();
}
function txdRemove(i){ window._txnDocs.splice(i,1); txdRender(); }
function txdNoteEdit(i,val){ if(window._txnDocs[i]) window._txnDocs[i].note=val; }
function txdRender(){
  var l=document.getElementById('txd-list'); if(!l) return;
  if(!window._txnDocs.length){ l.innerHTML='<div class="text-xs text-slate-500 text-center py-2">لا توجد مستندات مرفقة</div>'; return; }
  l.innerHTML=window._txnDocs.map(function(d,i){
    return `<div class="card p-2 rounded mb-2" style="border:1px solid rgba(148,163,184,.2)"><div class="flex items-center justify-between gap-2"><div class="text-xs"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${txdCatLabel(d.category)}</span> ${esc(d.name)}</div><button type="button" ${__on('click', () => { txdRemove((i)) })} class="text-red-400 text-xs">🗑️</button></div><input value="${esc(d.note||'')}" ${__on('input', function (event) { txdNoteEdit((i),this.value) })} placeholder="ملاحظة على الملف..." class="w-full mt-1 bg-crm-bg border border-slate-700/40 rounded px-2 py-1 text-xs"/></div>`;
  }).join('');
}
async function txdUploadAll(txId){
  for(var k=0;k<(window._txnDocs||[]).length;k++){
    var d=window._txnDocs[k];
    try{
      var fd=new FormData();
      fd.append('file', d.file); fd.append('entity_type','transaction'); fd.append('entity_id', txId);
      fd.append('category', d.category); fd.append('title', d.name); fd.append('description', d.note||'');
      await fetch('/api/documents', { method:'POST', headers:{ 'Authorization':'Bearer '+accessToken, 'X-Requested-With':'1' }, body: fd });
    }catch(e){}
  }
  window._txnDocs=[];
}
function showTransactionModal() { _editTxnId = null; window._txnDocs=[]; document.getElementById('transaction-modal').classList.remove('hidden'); loadTxnOptions(); try{txdRender();}catch(e){} }
function hideTransactionModal() { $('#transaction-modal').classList.add('hidden'); }

window._extSalesCache = [];
async function loadTxnOptions() {
  try {
    const ext = await api('/api/external-sales');
    window._extSalesCache = ext.external_sales || (ext.data && ext.data.external_sales) || [];
    const sel = document.getElementById('tx-broker-external');
    if (sel) sel.innerHTML = '<option value="">— بدون / إدخال يدوي —</option>' + window._extSalesCache.map(function(x){ return '<option value="'+x.id+'">'+x.name+(x.company_name?' — '+x.company_name:'')+'</option>'; }).join('');
  } catch (e) {}
}
function fillBrokerFromExternal(id) {
  const set = function(i,val){ const el=document.getElementById(i); if(el) el.value=(val==null?'':val); };
  const x = (window._extSalesCache||[]).find(function(e){ return String(e.id)===String(id); });
  if (!x) { set('tx-broker-company',''); set('tx-broker-agent',''); set('tx-broker-phone',''); set('tx-broker-email',''); return; }
  set('tx-broker-company', x.company_name); set('tx-broker-agent', x.name);
  set('tx-broker-phone', x.phone); set('tx-broker-email', x.email);
  if (x.sales_pct != null) set('tx-broker-split', x.sales_pct);
}

// Switch between txn tabs (basic / property / party / broker)
function showTxnTab(name) {
  document.querySelectorAll('.txn-tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.txn-tab').forEach(t => t.classList.toggle('hidden', t.dataset.tab !== name));
}

$('#transaction-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const amount = parseFloat($('#tx-amount').value);
  const commRate = parseFloat($('#tx-commission').value) || 2;
  const v = (id) => { const _e = document.getElementById(id); return _e ? _e.value : ''; };
  const vn = (id) => { const x = parseFloat(v(id)); return isNaN(x) ? null : x; };
  try {
    const _txRes = await api(_editTxnId ? ('/api/transactions/'+_editTxnId) : '/api/transactions', { method: _editTxnId ? 'PATCH' : 'POST', body: {
      // Basic
      listing_id: v('tx-listing') || null,
      lead_id: v('tx-lead') || null,
      type: v('tx-type'),
      amount,
      commission_rate: commRate,
      commission_amount: amount * commRate / 100,
      contract_date: v('tx-contract-date') || null,
      notes: [v('tx-notes').trim(), v('txd-general').trim()].filter(Boolean).join(' - ') || null,
      // Property
      property_type:      v('tx-prop-type') || null,
      property_title:     v('tx-prop-title').trim() || null,
      property_address:   v('tx-prop-address').trim() || null,
      property_emirate:   v('tx-prop-emirate') || null,
      property_size:      vn('tx-prop-size'),
      property_bedrooms:  vn('tx-prop-bed'),
      property_bathrooms: vn('tx-prop-bath'),
      property_furnished: document.getElementById('tx-prop-furnished').checked,
      // Party
      party_role:        v('tx-party-role') || null,
      party_name:        v('tx-party-name').trim() || null,
      party_phone:       v('tx-party-phone').trim() || null,
      party_email:       v('tx-party-email').trim() || null,
      party_id_number:   v('tx-party-id').trim() || null,
      party_nationality: v('tx-party-nat').trim() || null,
      party2_role:        v('tx-party2-role') || null,
      party2_name:        v('tx-party2-name').trim() || null,
      party2_phone:       v('tx-party2-phone').trim() || null,
      party2_email:       v('tx-party2-email').trim() || null,
      party2_id_number:   v('tx-party2-id').trim() || null,
      party2_nationality: v('tx-party2-nat').trim() || null,
      external_sales_id:  v('tx-broker-external') || null,
      // Broker
      broker_company:           v('tx-broker-company').trim() || null,
      broker_agent_name:        v('tx-broker-agent').trim() || null,
      broker_phone:             v('tx-broker-phone').trim() || null,
      broker_email:             v('tx-broker-email').trim() || null,
      broker_license:           v('tx-broker-license').trim() || null,
      broker_commission_split:  vn('tx-broker-split'),
      agent_id:               v('tx-agent') || null,
      agent_commission_pct:   vn('tx-agent-comm'),
      company_commission_pct: vn('tx-company-comm'),
    }});
    toast(_editTxnId ? '✅ تم تعديل العملية' : '✅ تم إضافة العملية');
    const _txId=_editTxnId||(_txRes&&_txRes.transaction&&_txRes.transaction.id)||(_txRes&&_txRes.data&&_txRes.data.transaction&&_txRes.data.transaction.id);
    if(_txId&&window._txnDocs&&window._txnDocs.length){ try{ await txdUploadAll(_txId); }catch(e){} }
    hideTransactionModal(); $('#transaction-form').reset(); showTxnTab('basic'); loadTransactions();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// LEAD ROTATION
// ============================================================
async function loadRotation() {
  const container = $('#rotation-rules');
  container.innerHTML = '<div class="text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/rotation-rules');
    const rules = data.rules || [];
    const methodLabels = { round_robin: 'Round Robin', weighted: 'حسب الأداء', random: 'عشوائي' };
    container.innerHTML = rules.length ? rules.map(r => `
      <div class="card rounded-xl p-4 flex items-center gap-4">
        <div class="flex-1">
          <div class="font-bold text-slate-200">${esc(r.name)}</div>
          <div class="text-xs text-slate-500">${methodLabels[r.method]||r.method} · ${(r.agents||[]).length} وكيل</div>
        </div>
        <label class="flex items-center gap-2 cursor-pointer">
          <input type="checkbox" ${r.active ? 'checked' : ''} ${__on('change', function (event) { toggleRotation((r.id), this.checked) })} class="accent-blue-500" />
          <span class="text-xs text-slate-500">مفعّل</span>
        </label>
        <button ${__on('click', () => { deleteRotation((r.id)) })} class="text-xs text-crm-danger hover:text-pink-300">🗑️</button>
      </div>`).join('') : '<div class="text-center text-slate-500/40 py-8">لا توجد قواعد تدوير</div>';
  } catch (err) { container.innerHTML = `<div class="text-center text-crm-danger">${esc(err.message)}</div>`; }
}

function showRotationModal() {
  $('#rotation-modal').classList.remove('hidden');
  loadRotationAgents();
}
function hideRotationModal() { $('#rotation-modal').classList.add('hidden'); }

async function loadRotationAgents() {
  try {
    const data = await api('/api/manager/dashboard');
    const members = data.members || [];
    $('#rot-agents').innerHTML = members.map(m => `
      <label class="flex items-center gap-2 bg-crm-surface/50 rounded-lg p-2 cursor-pointer">
        <input type="checkbox" value="${m.id}" class="rot-agent-cb accent-blue-500" checked />
        <span class="text-sm text-slate-300">${esc(m.full_name)}</span>
      </label>`).join('');
  } catch {}
}

$('#rotation-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const agents = [...document.querySelectorAll('.rot-agent-cb:checked')].map(cb => cb.value);
  if (!agents.length) return toast('اختر وكيل واحد على الأقل', 'error');
  try {
    await api('/api/rotation-rules', { method: 'POST', body: {
      name: $('#rot-name').value.trim(),
      method: $('#rot-method').value,
      agents,
    }});
    toast('✅ تم إضافة القاعدة');
    hideRotationModal(); $('#rotation-form').reset(); loadRotation();
  } catch (err) { toast(err.message, 'error'); }
});

async function toggleRotation(id, active) {
  try { await api(`/api/rotation-rules/${id}`, { method: 'PATCH', body: { active } }); }
  catch (err) { toast(err.message, 'error'); }
}
async function deleteRotation(id) {
  if (!confirm('حذف قاعدة التدوير؟')) return;
  try { await api(`/api/rotation-rules/${id}`, { method: 'DELETE' }); toast('✅ تم الحذف'); loadRotation(); }
  catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// WORKFLOW & APPROVALS
// ============================================================
document.getElementById('wf-status')?.addEventListener('change', loadWorkflow);

async function loadWorkflow() {
  const status = $('#wf-status')?.value;
  const qs = new URLSearchParams();
  if (status) qs.set('status', status);
  const container = $('#workflow-list');
  container.innerHTML = '<div class="text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/workflows?' + qs.toString());
    const items = data.workflows || [];
    const typeLabels = { deal_approval: 'موافقة صفقة', listing_approval: 'موافقة عقار', discount_approval: 'موافقة خصم', general: 'عام' };
    const statusLabels = { pending: 'قيد الانتظار', approved: 'تمت الموافقة', rejected: 'مرفوض' };
    const statusColors = { pending: 'yellow-400', approved: 'crm-success', rejected: 'crm-danger' };
    container.innerHTML = items.length ? items.map(w => `
      <div class="card rounded-xl p-4">
        <div class="flex items-center justify-between mb-2">
          <div>
            <span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${typeLabels[w.type]||w.type}</span>
            <span class="chip bg-${statusColors[w.status]||'sky-500'}/12 text-${statusColors[w.status]||'sky-500'} border border-${statusColors[w.status]||'sky-500'}/25 mr-2">${statusLabels[w.status]||w.status}</span>
          </div>
          <span class="text-xs text-slate-500">${new Date(w.created_at).toLocaleString(LOC())}</span>
        </div>
        <div class="text-sm text-sky-300">${esc(w.notes || 'بدون ملاحظات')}</div>
        <div class="text-xs text-slate-500 mt-1">طلب: ${esc(w.requester?.full_name || '—')}</div>
        ${w.status === 'pending' ? `
          <div class="flex gap-2 mt-3">
            <button ${__on('click', () => { approveWorkflow((w.id)) })} class="text-xs bg-crm-success/15 border border-crm-success/30 text-crm-success px-3 py-1 rounded-lg hover:bg-crm-success/25">✅ موافقة</button>
            <button ${__on('click', () => { rejectWorkflow((w.id)) })} class="text-xs bg-crm-danger/10 border border-crm-danger/30 text-crm-danger px-3 py-1 rounded-lg hover:bg-crm-danger/20">❌ رفض</button>
          </div>` : ''}
      </div>`).join('') : '<div class="text-center text-slate-500/40 py-8">لا توجد طلبات موافقة</div>';
  } catch (err) { container.innerHTML = `<div class="text-center text-crm-danger">${esc(err.message)}</div>`; }
}

async function approveWorkflow(id) {
  try { await api(`/api/workflows/${id}/approve`, { method: 'POST' }); toast('✅ تمت الموافقة'); loadWorkflow(); }
  catch (err) { toast(err.message, 'error'); }
}
async function rejectWorkflow(id) {
  try { await api(`/api/workflows/${id}/reject`, { method: 'POST' }); toast('✅ تم الرفض'); loadWorkflow(); }
  catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// KPI INSIGHTS
// ============================================================
let kpiChart = null;

async function loadKPI() {
  try {
    const data = await api('/api/kpi');
    const kpis = data.kpis || {};
    $('#kpi-cards').innerHTML = `
      <div class="card rounded-xl p-4"><div class="text-xs text-slate-500 mb-1">إجمالي الصفقات (الشهر)</div><div class="text-2xl font-bold text-crm-success font-heading">${kpis.monthly_deals || 0}</div></div>
      <div class="card rounded-xl p-4"><div class="text-xs text-slate-500 mb-1">إجمالي الإيرادات</div><div class="text-2xl font-bold text-crm-primary font-heading">${Number(kpis.monthly_revenue||0).toLocaleString()}</div></div>
      <div class="card rounded-xl p-4"><div class="text-xs text-slate-500 mb-1">معدل التحويل</div><div class="text-2xl font-bold text-crm-accent font-heading">${kpis.conversion_rate || 0}%</div></div>
      <div class="card rounded-xl p-4"><div class="text-xs text-slate-500 mb-1">متوسط وقت الإغلاق</div><div class="text-2xl font-bold text-yellow-400 font-heading">${kpis.avg_close_days || 0} يوم</div></div>`;
    // Team performance chart
    const team = data.team_performance || [];
    if (team.length) {
      const ctx = document.getElementById('kpi-team-chart');
      if (kpiChart) kpiChart.destroy();
      kpiChart = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: team.map(t => t.name),
          datasets: [{
            label: 'صفقات',
            data: team.map(t => t.deals),
            backgroundColor: 'rgba(37,99,235,0.6)',
            borderColor: '#2563EB',
            borderWidth: 1,
          }],
        },
        options: {
          responsive: true, indexAxis: 'y',
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: 'rgba(37,99,235,0.4)' }, grid: { color: 'rgba(37,99,235,0.06)' } },
            y: { ticks: { color: 'rgba(37,99,235,0.6)' }, grid: { display: false } },
          },
        },
      });
    }
    // Targets
    const targets = data.targets || [];
    $('#kpi-targets').innerHTML = targets.length ? targets.map(t => {
      const pct = t.target_value > 0 ? Math.min(100, Math.round(t.current_value / t.target_value * 100)) : 0;
      return `
      <div>
        <div class="flex justify-between text-sm mb-1">
          <span class="text-sky-300">${t.metric}</span>
          <span class="text-crm-primary font-heading">${t.current_value}/${t.target_value}</span>
        </div>
        <div class="w-full h-2 bg-crm-surface rounded-full overflow-hidden">
          <div class="h-full rounded-full bg-gradient-to-r from-crm-secondary to-crm-primary" style="width:${pct}%"></div>
        </div>
      </div>`;
    }).join('') : '<div class="text-slate-500/40 text-sm">لا توجد أهداف محددة</div>';
  } catch (err) { toast(err.message, 'error'); }

  // Load Lead Score Distribution
  loadScoreDistribution();
}

async function runLeadScoring() {
  toast('⏳ جاري تقييم الليدز...');
  try {
    const data = await api('/api/admin/leads/score-batch', { method: 'POST' });
    toast(`✅ تم تقييم ${data.scored} ليد`);
    loadScoreDistribution();
  } catch (err) { toast(err.message, 'error'); }
}

let scoreChart = null;
async function loadScoreDistribution() {
  try {
    const data = await api('/api/analytics/lead-scores');
    const dist = data.distribution || {};
    const labels = Object.keys(dist);
    const values = Object.values(dist);
    const colors = ['#ef4444', '#fb923c', '#2563EB', '#2563EB', '#22c55e'];

    const ctx = document.getElementById('score-dist-chart');
    if (!ctx) return;
    if (scoreChart) scoreChart.destroy();
    scoreChart = new Chart(ctx, {
      type: 'doughnut',
      data: {
        labels: labels.map(l => l + ' نقطة'),
        datasets: [{
          data: values,
          backgroundColor: colors.map(c => c + '88'),
          borderColor: colors,
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { position: 'right', labels: { color: 'rgba(37,99,235,0.5)', font: { size: 11 }, padding: 12 } },
        },
      },
    });

    // Score summary
    const total = data.total_scored || 0;
    const hot = (dist['81-100'] || 0);
    const warm = (dist['61-80'] || 0);
    const cold = (dist['0-20'] || 0) + (dist['21-40'] || 0);
    $('#score-summary').innerHTML = `
      <div class="flex items-center justify-between p-3 bg-crm-surface/50 rounded-lg border border-slate-700/20">
        <span class="text-sky-300">إجمالي المقيمين</span>
        <span class="text-crm-primary font-bold font-heading">${total}</span>
      </div>
      <div class="flex items-center justify-between p-3 bg-crm-surface/50 rounded-lg border border-crm-success/15">
        <span class="text-sky-300">🔥 ليدز ساخنة (81-100)</span>
        <span class="text-crm-success font-bold font-heading">${hot}</span>
      </div>
      <div class="flex items-center justify-between p-3 bg-crm-surface/50 rounded-lg border border-slate-700/40">
        <span class="text-sky-300">🌤️ ليدز دافئة (61-80)</span>
        <span class="text-crm-primary font-bold font-heading">${warm}</span>
      </div>
      <div class="flex items-center justify-between p-3 bg-crm-surface/50 rounded-lg border border-crm-danger/15">
        <span class="text-sky-300">❄️ ليدز باردة (0-40)</span>
        <span class="text-crm-danger font-bold font-heading">${cold}</span>
      </div>
      <div class="text-xs text-sky-400/30 mt-2 text-center">اضغط "تقييم الليدز" لتقييم الليدز الغير مقيمة</div>`;
  } catch (err) {
    $('#score-summary').innerHTML = '<div class="text-slate-500/40 text-sm text-center py-4">اضغط "تقييم الليدز" للبدء</div>';
  }
}

// ============================================================
// MAP VIEW (Leaflet.js)
// ============================================================

// ============ DELETE FUNCTIONS ============
async function deleteListing(id) {
  if (!confirm('هل أنت متأكد من حذف هذا العقار؟')) return;
  try { await api('/api/listings/'+id, { method: 'DELETE' }); toast('تم حذف العقار', 'success'); loadListings(); } catch(e) { toast(e.message,'error'); }
}
async function deleteOwner(id) {
  if (!confirm('هل أنت متأكد من حذف هذا المالك؟')) return;
  try { await api('/api/owners/'+id, { method: 'DELETE' }); toast('تم حذف المالك', 'success'); loadOwners(); } catch(e) { toast(e.message,'error'); }
}
async function deleteTransaction(id) {
  if (!confirm('هل أنت متأكد من حذف هذه العملية؟')) return;
  try { await api('/api/transactions/'+id, { method: 'DELETE' }); toast('تم حذف العملية', 'success'); loadTransactions(); } catch(e) { toast(e.message,'error'); }
}
async function deleteOffplan(id) {
  if (!confirm('هل أنت متأكد من حذف هذا المشروع؟')) return;
  try { await api('/api/offplan/'+id, { method: 'DELETE' }); toast('تم حذف المشروع', 'success'); loadOffplan(); } catch(e) { toast(e.message,'error'); }
}
async function mapOpenListing(id){
  try { if (leafletMap) leafletMap.closePopup(); } catch(e){}
  navigate('listings');
  let cache = window._listingsCache || [];
  let idx = cache.findIndex(x => String(x.id) === String(id));
  if (idx < 0) { try { await loadListings(); } catch(e){} cache = window._listingsCache || []; idx = cache.findIndex(x => String(x.id) === String(id)); }
  if (idx >= 0) openListingDetail(idx); else toast('تعذّر فتح العقار', 'error');
}
async function mapOpenOffplan(id){
  try { if (leafletMap) leafletMap.closePopup(); } catch(e){}
  navigate('offplan');
  let cache = window._offplanCache || [];
  let p = cache.find(x => String(x.id) === String(id));
  if (!p) { try { await loadOffplan(); } catch(e){} cache = window._offplanCache || []; p = cache.find(x => String(x.id) === String(id)); }
  if (p) bhShowDetail(p); else toast('تعذّر فتح المشروع', 'error');
}

let leafletMap = null;
let mapMarkers = [];
let mapClusterGroup = null;
let allMapListings = [];
let allMapOffplan = [];
let adminMapStyle = 'street';
let mapDrawLayer = null;
let mapDrawControl = null;
let _mapFilterT = null;
const _mapDom = {};
function _md(id){ return _mapDom[id] || (_mapDom[id] = document.getElementById(id)); }
const ADMIN_MAP_TILES = {
  street: { url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', attr: '&copy; OpenStreetMap' },
  satellite: { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', attr: '&copy; Esri' }
};
function applyAdminMapTiles() {
  if (!leafletMap) return;
  leafletMap.eachLayer(l => { if (l instanceof L.TileLayer) leafletMap.removeLayer(l); });
  const t = ADMIN_MAP_TILES[adminMapStyle];
  L.tileLayer(t.url, { attribution: t.attr, maxZoom: 19 }).addTo(leafletMap);
  if (adminMapStyle === 'satellite') {
    L.tileLayer('https://{s}.basemaps.cartocdn.com/light_only_labels/{z}/{x}/{y}{r}.png', { maxZoom: 19, pane: 'overlayPane' }).addTo(leafletMap);
  }
}
function toggleMapStyle() {
  adminMapStyle = adminMapStyle === 'street' ? 'satellite' : 'street';
  applyAdminMapTiles();
  const btn = document.getElementById('map-style-btn');
  if (btn) btn.textContent = adminMapStyle === 'street' ? '🛰️ قمر صناعي' : '🗺️ خريطة عادية';
}

function filterMapMarkersDebounced(){ clearTimeout(_mapFilterT); _mapFilterT = setTimeout(filterMapMarkers, 120); }
document.getElementById('map-type-filter')?.addEventListener('change', filterMapMarkersDebounced);
document.getElementById('map-status-filter')?.addEventListener('change', filterMapMarkersDebounced);
document.getElementById('map-layer-filter')?.addEventListener('change', filterMapMarkersDebounced);
document.getElementById('map-region-filter')?.addEventListener('change', filterMapMarkersDebounced);

// ---- Open DETAILS (full page, عرض مش تعديل) ----
function mapOpenListing(id){
  try { navigate('listings'); } catch(e){}
  setTimeout(function(){
    try {
      window._listingsCache = allMapListings;
      var idx = allMapListings.findIndex(function(x){ return String(x.id)===String(id); });
      if (idx >= 0 && typeof openListingDetail==='function') { openListingDetail(idx); }
      else { toast('تعذّر فتح تفاصيل العقار','error'); }
    } catch(e){ try{ toast('تعذّر فتح التفاصيل','error'); }catch(_){} }
  }, 450);
}
function mapOpenOffplan(id){
  try { navigate('offplan'); } catch(e){}
  setTimeout(function(){
    try {
      window._offplanCache = allMapOffplan;
      var p = allMapOffplan.find(function(x){ return String(x.id)===String(id); });
      if (p && typeof bhShowDetail==='function') { bhShowDetail(p); }
      else { toast('تعذّر فتح تفاصيل المشروع','error'); }
    } catch(e){ try{ toast('تعذّر فتح التفاصيل','error'); }catch(_){} }
  }, 450);
}

function populateMapRegions(){
  const sel = document.getElementById('map-region-filter');
  if (!sel) return;
  const set = new Set();
  allMapListings.forEach(l => { [l.location, l.district, l.city].forEach(v => { if (v && String(v).trim()) set.add(String(v).trim()); }); });
  allMapOffplan.forEach(p => { [p.location, p.city].forEach(v => { if (v && String(v).trim()) set.add(String(v).trim()); }); });
  const cur = sel.value;
  const regions = Array.from(set).sort((a,b)=>a.localeCompare(b,'ar'));
  sel.innerHTML = '<option value="">كل المناطق</option>' + regions.map(r => `<option value="${r.replace(/"/g,'&quot;')}">${r}</option>`).join('');
  if (cur) sel.value = cur;
}

function showMapLoader(on){
  const card = document.getElementById('map-container')?.closest('.card');
  if (!card) return;
  card.style.position = 'relative';
  let ld = document.getElementById('map-loader');
  if (on){
    if (!ld){ ld = document.createElement('div'); ld.id='map-loader';
      ld.innerHTML = '<div class="ml-card"><span class="ml-spin"></span> جاري تحميل الخريطة…</div>';
      card.appendChild(ld);
    }
    ld.classList.remove('ml-hide');
  } else if (ld){ ld.classList.add('ml-hide'); setTimeout(()=>{ ld && ld.remove(); }, 320); }
}

function animateCount(el, to){
  if (!el) return; const from = 0, dur = 600, t0 = performance.now();
  function step(now){ const p = Math.min(1,(now-t0)/dur); el.textContent = Math.round(from+(to-from)*(1-Math.pow(1-p,3))); if (p<1) requestAnimationFrame(step); }
  requestAnimationFrame(step);
}

async function loadMap() {
  if (!leafletMap) {
    leafletMap = L.map('map-container', { center: [24.4539, 54.3773], zoom: 11, zoomControl: true, zoomAnimation: true, fadeAnimation: true, markerZoomAnimation: true });
    applyAdminMapTiles();
    mapClusterGroup = L.markerClusterGroup({ chunkedLoading: true, chunkInterval: 200, chunkDelay: 30, removeOutsideVisibleBounds: true, maxClusterRadius: 55, spiderfyOnMaxZoom: true, animate: true });
    leafletMap.addLayer(mapClusterGroup);
    initMapDraw();
    setTimeout(() => leafletMap.invalidateSize(), 200);
  } else {
    setTimeout(() => leafletMap.invalidateSize(), 100);
  }
  showMapLoader(true);
  try {
    const [listData, offData] = await Promise.all([
      api('/api/listings?per_page=2000'),
      api('/api/offplan')
    ]);
    allMapListings = listData.listings || listData.data || [];
    allMapOffplan = offData.projects || offData.data || [];
    populateMapRegions();
    filterMapMarkers();
  } catch (err) { toast(err.message, 'error'); }
  finally { showMapLoader(false); }
}

const _statusColors = { available: '#22c55e', reserved: '#2563EB', sold: '#ef4444', rented: '#1E3A8A', off_market: '#64748b' };
const _statusLabels = { available: 'متاح', reserved: 'محجوز', sold: 'مباع', rented: 'مؤجر', off_market: 'خارج السوق' };
const _typeIcons = { apartment: '🏢', villa: '🏡', office: '🏛️', shop: '🏪', land: '🏗️', studio: '🎯', penthouse: '✨', townhouse: '🏘️' };

function buildListingPopup(l, color, real){
  const lI = Array.isArray(l.images)?l.images:[];
  const lImg = lI[0]?`<img loading="lazy" decoding="async" src="${lI[0]}" alt="" style="width:100%;height:120px;object-fit:cover;border-radius:8px 8px 0 0;margin-bottom:8px" ${__on('error', function (event) { this.style.display='none' })}/>`:'';
  return `
    <div style="font-family:Cairo,sans-serif; min-width:240px; color:#e0e7ff">
      ${lImg}
      <span style="background:#D4A847;color:#000;padding:2px 8px;border-radius:6px;font-size:11px;font-weight:600">عقار</span>
      <div style="font-weight:700; font-size:15px; margin:6px 0 4px; color:#D4A847">${esc(l.title||'—')}</div>
      <div style="font-size:12px; color:#94a3b8; line-height:1.8">
        ${_typeIcons[l.property_type]||'🏠'} ${l.property_type} · ${l.listing_type === 'sale' ? 'بيع' : 'إيجار'}<br>
        💰 <strong style="color:#22c55e">${Number(l.price||0).toLocaleString()} AED</strong><br>
        📍 ${l.location || l.district || '—'}<br>
        ${l.bedrooms ? `🛏️ ${l.bedrooms} غرف` : ''} ${l.area_sqft ? `· 📏 ${Number(l.area_sqft).toLocaleString()} sqft` : ''}<br>
        <span style="color:${color}; font-weight:600">● ${_statusLabels[l.status]||l.status}</span>
        ${l.reference_number ? `<br>🔖 ${l.reference_number}` : ''}
        ${real ? '' : '<br><span style="color:#f59e0b">⚠️ موقع تقريبي (مفيش إحداثيات)</span>'}
      </div>
      <button ${__on('click', () => { mapOpenListing((l.id)) })} style="margin-top:8px;width:100%;background:#D4A847;color:#000;border:none;border-radius:8px;padding:7px;font-weight:700;cursor:pointer">فتح التفاصيل ›</button>
    </div>`;
}
function buildOffplanPopup(p){
  const stMap = {active:'🟢 نشط',upcoming:'🔵 قريباً',completed:'✅ مكتمل',sold_out:'🔴 نفذ'};
  const pI = Array.isArray(p.images)?p.images:[];
  const pImg = pI[0]?`<img loading="lazy" decoding="async" src="${pI[0]}" alt="" style="width:100%;height:120px;object-fit:cover;border-radius:8px 8px 0 0;margin-bottom:8px" ${__on('error', function (event) { this.style.display='none' })}/>`:'';
  return `<div style="font-family:Cairo,sans-serif;min-width:260px;color:#e0e7ff">${pImg}<span style="background:#8b5cf6;color:#fff;padding:2px 8px;border-radius:6px;font-size:11px;font-weight:600">مشروع</span><div style="font-weight:700;font-size:15px;margin:6px 0 4px;color:#c4b5fd">${p.name||'—'}</div><div style="font-size:12px;color:#94a3b8;line-height:1.8">🏢 ${p.developer||'—'}<br>📍 ${p.location||'—'}<br>${p.price_from?'💰 من <span style="color:#22c55e;font-weight:700">'+Number(p.price_from).toLocaleString()+' AED</span><br>':''}${p.total_units?'🏠 '+p.total_units+' وحدة<br>':''}${stMap[p.status]||p.status||''}</div><button ${__on('click', () => { mapOpenOffplan((p.id)) })} style="margin-top:8px;width:100%;background:#8b5cf6;color:#fff;border:none;border-radius:8px;padding:7px;font-weight:700;cursor:pointer">فتح التفاصيل ›</button></div>`;
}

function filterMapMarkers() {
  const fin = Number.isFinite;
  const typeFilter = _md('map-type-filter')?.value;
  const statusFilter = _md('map-status-filter')?.value;
  const regionFilter = (_md('map-region-filter')?.value || '').trim().toLowerCase();
  const inRegion = (...vals) => { if (!regionFilter) return true; return vals.some(v => v && String(v).toLowerCase().indexOf(regionFilter) !== -1); };

  if (mapClusterGroup) mapClusterGroup.clearLayers();
  mapMarkers = [];
  clearMapSelection();

  const layerFilter = _md('map-layer-filter')?.value || 'all';
  let filtered = allMapListings;
  if (layerFilter === 'offplan') filtered = [];
  if (typeFilter) filtered = filtered.filter(l => l.listing_type === typeFilter);
  if (statusFilter) filtered = filtered.filter(l => l.status === statusFilter);
  filtered = filtered.filter(l => inRegion(l.location, l.district, l.city));

  let withCoords = 0;
  const bounds = [];
  const batch = [];

  filtered.forEach(l => {
    let lat = parseFloat(l.lat), lng = parseFloat(l.lng), real = true;
    if (!lat || !lng) { real = false;
      const s = String(l.id || '0');
      const hash = (s.charCodeAt(0)||65) + (s.charCodeAt(1)||66) * 256;
      lat = 25.05 + (hash % 200) / 800; lng = 55.10 + ((hash * 7) % 300) / 800;
    } else { withCoords++; }
    if (!fin(lat) || !fin(lng)) return;
    const color = _statusColors[l.status] || '#2563EB';
    const icon = L.divIcon({ className: 'custom-marker',
      html: `<div style="background:${color}; width:28px; height:28px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:14px; box-shadow:0 0 10px ${color}88; border:2px solid #050510; cursor:pointer">${_typeIcons[l.property_type] || '🏠'}</div>`,
      iconSize: [28, 28], iconAnchor: [14, 14] });
    const marker = L.marker([lat, lng], { icon });
    marker._ssData = { kind: 'listing', id: l.id, title: l.title || '—', loc: l.location || l.district || '—', status: _statusLabels[l.status] || l.status, real };
    marker.bindPopup(() => buildListingPopup(l, color, real), { className: 'dark-popup' });
    batch.push(marker); mapMarkers.push(marker); bounds.push([lat, lng]);
  });

  let offplanCount = 0;
  if (layerFilter !== 'listings') {
    allMapOffplan.forEach(p => {
      let lat = parseFloat(p.lat), lng = parseFloat(p.lng);
      if (!fin(lat) || !fin(lng)) return;
      if (!inRegion(p.location, p.city)) return;
      withCoords++; offplanCount++;
      const oIcon = L.divIcon({ className: 'custom-marker',
        html: '<div style="background:#8b5cf6;width:32px;height:32px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:16px;box-shadow:0 0 12px #8b5cf688;border:2px solid #050510;cursor:pointer">🏗️</div>',
        iconSize: [32, 32], iconAnchor: [16, 16] });
      const om = L.marker([lat, lng], { icon: oIcon });
      om._ssData = { kind: 'offplan', id: p.id, title: p.name || '—', loc: p.location || '—', status: p.status, real: true };
      om.bindPopup(() => buildOffplanPopup(p), { className: 'dark-popup', maxWidth: 320 });
      batch.push(om); mapMarkers.push(om); bounds.push([lat, lng]);
    });
  }

  if (mapClusterGroup) mapClusterGroup.addLayers(batch); else batch.forEach(m => m.addTo(leafletMap));

  try {
    const vb = bounds.filter(b => fin(b[0]) && fin(b[1]));
    if (vb.length > 1) { leafletMap.flyToBounds(vb, { padding: [30, 30], duration: 0.8 }); }
    else if (vb.length === 1) { leafletMap.flyTo(vb[0], 14, { duration: 0.8 }); }
  } catch (e) { /* ignore camera errors */ }

  const cnt = _md('map-count'); if (cnt) cnt.textContent = filtered.length+' عقار · '+offplanCount+' مشروع · '+withCoords+' بموقع دقيق';

  const stats = { available: 0, reserved: 0, sold: 0, rented: 0 };
  filtered.forEach(l => { if (stats[l.status] !== undefined) stats[l.status]++; });
  const sc = _md('map-stats');
  if (sc) {
    sc.innerHTML = `
    <div class="card rounded-xl p-3 text-center"><div id="ms-available" class="text-crm-success text-xl font-bold font-heading">0</div><div class="text-xs text-slate-500">متاح</div></div>
    <div class="card rounded-xl p-3 text-center"><div id="ms-reserved" class="text-yellow-400 text-xl font-bold font-heading">0</div><div class="text-xs text-slate-500">محجوز</div></div>
    <div class="card rounded-xl p-3 text-center"><div id="ms-sold" class="text-crm-danger text-xl font-bold font-heading">0</div><div class="text-xs text-slate-500">مباع</div></div>
    <div class="card rounded-xl p-3 text-center"><div id="ms-rented" class="text-crm-accent text-xl font-bold font-heading">0</div><div class="text-xs text-slate-500">مؤجر</div></div>`;
    animateCount(document.getElementById('ms-available'), stats.available);
    animateCount(document.getElementById('ms-reserved'), stats.reserved);
    animateCount(document.getElementById('ms-sold'), stats.sold);
    animateCount(document.getElementById('ms-rented'), stats.rented);
  }
}

// ============ AREA SELECTION (Leaflet.draw) ============
function initMapDraw(){
  if (typeof L === 'undefined' || !L.Control || !L.Control.Draw) { return; }
  mapDrawLayer = new L.FeatureGroup();
  leafletMap.addLayer(mapDrawLayer);
  mapDrawControl = new L.Control.Draw({
    position: 'topright',
    draw: { polygon: { shapeOptions: { color: '#2563EB' } }, rectangle: { shapeOptions: { color: '#2563EB' } },
            polyline: false, circle: false, circlemarker: false, marker: false },
    edit: { featureGroup: mapDrawLayer, edit: false, remove: true }
  });
  leafletMap.addControl(mapDrawControl);
  leafletMap.on(L.Draw.Event.CREATED, e => { mapDrawLayer.clearLayers(); mapDrawLayer.addLayer(e.layer); selectInShape(e.layer); });
  leafletMap.on(L.Draw.Event.DELETED, () => clearMapSelection());
}
function pointInShape(layer, ll){
  let ring = layer.getLatLngs(); ring = Array.isArray(ring[0]) ? ring[0] : ring;
  let x = ll.lng, y = ll.lat, inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i].lng, yi = ring[i].lat, xj = ring[j].lng, yj = ring[j].lat;
    const hit = ((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
    if (hit) inside = !inside;
  }
  return inside;
}
function selectInShape(layer){
  const hits = [];
  mapMarkers.forEach(m => { try { if (pointInShape(layer, m.getLatLng())) hits.push(m._ssData); } catch(e){} });
  renderMapSelection(hits);
}
function clearMapSelection(){
  if (mapDrawLayer) mapDrawLayer.clearLayers();
  const p = document.getElementById('map-select-panel');
  if (p) { p.style.display = 'none'; p.innerHTML = ''; }
}
function renderMapSelection(items){
  let panel = document.getElementById('map-select-panel');
  if (!panel){
    panel = document.createElement('div'); panel.id = 'map-select-panel';
    const card = document.getElementById('map-container').closest('.card');
    if (card && card.parentNode) card.parentNode.insertBefore(panel, card.nextSibling);
  }
  if (!items || !items.length){ panel.style.display='block'; panel.className='card rounded-xl p-4 mt-4';
    panel.innerHTML = '<div class="text-sm text-slate-500">مفيش عقارات جوه المنطقة المرسومة. (ملاحظة: العقارات اللي من غير إحداثيات مش بتترسم في مكانها الحقيقي)</div>'; return; }
  panel.style.display='block'; panel.className='card rounded-xl p-4 mt-4';
  const rows = items.map(it => `
    <div class="flex items-center justify-between gap-3 py-2 border-b border-slate-700/30">
      <div class="min-w-0">
        <div class="font-semibold text-slate-200 truncate">${it.kind==='offplan'?'🏗️':'🏠'} ${esc(it.title)}</div>
        <div class="text-xs text-slate-500 truncate">📍 ${it.loc} · ${it.status||''}${it.real?'':' · <span style=\"color:#f59e0b\">موقع تقريبي</span>'}</div>
      </div>
      <button ${__on('click', () => { (it.kind==='offplan'?'mapOpenOffplan':'mapOpenListing')((it.id)) })} class="bg-crm-primary/15 text-crm-primary border border-crm-primary/30 rounded-lg px-3 py-1 text-xs font-semibold whitespace-nowrap cursor-pointer">فتح ›</button>
    </div>`).join('');
  panel.innerHTML = `
    <div class="flex items-center justify-between mb-2">
      <div class="font-bold text-crm-primary font-heading">📍 العقارات داخل المنطقة المحددة (${items.length})</div>
      <button ${__on('click', () => { clearMapSelection() })} class="text-xs text-slate-500 hover:text-crm-danger cursor-pointer">✕ مسح التحديد</button>
    </div>
    <div style="max-height:320px;overflow:auto">${rows}</div>`;
}
// ============================================================
// CUSTOM FIELDS
// ============================================================
let currentCFEntity = 'lead';

async function loadCustomFields(entity) {
  currentCFEntity = entity;
  document.querySelectorAll('.cf-tab').forEach(t => {
    const isActive = t.dataset.entity === entity;
    t.className = `cf-tab chip ${isActive ? 'bg-crm-primary/10 text-crm-primary border border-crm-primary/20' : 'bg-crm-surface text-slate-500 border border-transparent'} cursor-pointer`;
  });
  const container = $('#customfields-list');
  container.innerHTML = '<div class="text-center text-slate-500/40 py-4">جاري التحميل…</div>';
  try {
    const data = await api('/api/custom-fields?entity_type=' + entity);
    const fields = data.fields || [];
    const typeLabels = { text: 'نص', number: 'رقم', date: 'تاريخ', select: 'قائمة', checkbox: 'صح/خطأ' };
    container.innerHTML = fields.length ? fields.map(f => `
      <div class="card rounded-lg p-3 flex items-center gap-4">
        <div class="flex-1">
          <div class="font-medium text-slate-200">${f.field_label}</div>
          <div class="text-xs text-slate-500 font-mono">${f.field_name} · ${typeLabels[f.field_type]||f.field_type}${f.required ? ' · مطلوب' : ''}</div>
          ${f.options?.length ? `<div class="text-xs text-sky-400/30 mt-1">خيارات: ${f.options.join(', ')}</div>` : ''}
        </div>
        <button ${__on('click', () => { deleteCustomField((f.id)) })} class="text-xs text-crm-danger hover:text-pink-300">🗑️</button>
      </div>`).join('') : '<div class="text-center text-slate-500/40 py-4">لا توجد حقول مخصصة لهذا النوع</div>';
  } catch (err) { container.innerHTML = `<div class="text-center text-crm-danger">${esc(err.message)}</div>`; }
}

function showCustomFieldModal() { $('#customfield-modal').classList.remove('hidden'); $('#cf-entity').value = currentCFEntity; }
function hideCustomFieldModal() { $('#customfield-modal').classList.add('hidden'); }

$('#customfield-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const options = $('#cf-options').value.trim() ? $('#cf-options').value.split(',').map(s => s.trim()) : [];
  try {
    await api('/api/custom-fields', { method: 'POST', body: {
      field_label: $('#cf-label').value.trim(),
      field_name: $('#cf-name').value.trim(),
      entity_type: $('#cf-entity').value,
      field_type: $('#cf-type').value,
      options,
    }});
    toast('✅ تم إضافة الحقل');
    hideCustomFieldModal(); $('#customfield-form').reset(); loadCustomFields(currentCFEntity);
  } catch (err) { toast(err.message, 'error'); }
});

async function deleteCustomField(id) {
  if (!confirm('حذف الحقل المخصص؟')) return;
  try { await api(`/api/custom-fields/${id}`, { method: 'DELETE' }); toast('✅ تم الحذف'); loadCustomFields(currentCFEntity); }
  catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// DATABASE MANAGEMENT
// ============================================================
const TABLE_AR = {
  actions_log:'سجل الإجراءات', activities_feed:'آخر الأنشطة', ad_campaigns:'الحملات الإعلانية',
  admin_audit_log:'سجل الأمان', attendance:'الحضور والانصراف', badges:'الشارات',
  competitions:'المسابقات', competition_participants:'المشاركين بالمسابقات',
  contact_rules:'قواعد التواصل', custom_field_values:'القيم المخصصة',
  daily_highlights:'أبرز الأحداث اليومية', employee_purchases:'مشتريات الموظفين',
  employees:'الموظفين', high_fives:'الهاي فايف', hot_lead_events:'أحداث الليدز الساخنة',
  lead_notes:'ملاحظات الليدز', lead_rotation_rules:'قواعد توزيع الليدز',
  lead_status_history:'سجل حالات الليدز', leads:'الليدز', leaderboard:'لوحة الشرف',
  listings:'العقارات', message_templates:'قوالب الرسائل',
  nfk_health:'صحة النظام', offline_projects:'المشاريع أوفلاين',
  organizations:'المؤسسات', owners:'الملاك', permissions:'الصلاحيات',
  positions:'المواقع', power_hours:'ساعات القوة', projects:'المشاريع',
  quests:'المهمات', role_flash_log:'سجل الأدوار', rule_permissions:'صلاحيات القواعد',
  kpi_targets:'مستهدفات KPI', squads:'الفرق', store_items:'عناصر المتجر',
  stripe_events:'أحداث الدفع', subscriptions:'الاشتراكات', teams:'الفرق',
  team_members:'أعضاء الفرق', transactions:'المعاملات المالية',
  user_badges:'شارات المستخدمين', webhooks:'الويب هوكس',
  whatsapp_messages:'رسائل واتساب', worklogs:'سجل العمل'
};
async function loadDatabase() {
  const container = $('#db-tables');
  container.innerHTML = '<div class="col-span-full text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/admin/database/stats');
    const tables = data.tables || [];
    container.innerHTML = tables.length ? tables.map(t => `
      <div class="card rounded-xl p-4">
        <div class="font-bold text-crm-primary text-sm">${esc(TABLE_AR[t.name] || t.name)}</div>
        <div class="text-xs text-slate-500 font-mono mt-1">${esc(t.name)}</div>
        <div class="text-2xl font-bold text-crm-primary font-heading mt-2">${(t.count||0).toLocaleString()}</div>
        <div class="text-xs text-slate-500">سجل</div>
      </div>`).join('') : '<div class="col-span-full text-center text-slate-500/40 py-8">لا توجد بيانات</div>';
  } catch (err) { container.innerHTML = `<div class="col-span-full text-center text-crm-danger">${esc(err.message)}</div>`; }
}

async function dbAction(action) {
  try {
    if (action === 'stats') { loadDatabase(); return; }
    if (action === 'cleanup' && !confirm('هل أنت متأكد من تنظيف البيانات القديمة؟')) return;
    const data = await api(`/api/admin/database/${action}`, { method: 'POST' });
    toast(`✅ ${action} تم بنجاح`);
    if (action === 'backup' && data.download_url) {
      window.open(data.download_url, '_blank');
    }
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// GAME EVENTS
// ============================================================
// ===== WhatsApp via QR (Baileys) =====
const WA_STATUS = { qr: 'امسح QR', connecting: 'جاري الربط', connected: 'متصل ✅', disconnected: 'مفصول' };
const _waQrTimers = {};

// قائمة الموظفين — بتتجاب مرة واحدة عشان قايمة «صاحب الرقم».
let _waEmployees = [];

async function loadWhatsapp() {
  try {
    if (!_waEmployees.length) {
      try {
        const e = await api('/api/employees/names');
        _waEmployees = (e && e.employees) || [];
      } catch (err) { _waEmployees = []; }
    }
    const data = await api('/api/wa/accounts');
    const accounts = (data && data.accounts) || [];
    const grid = document.getElementById('wa-accounts');
    if (grid) grid.innerHTML = accounts.length ? accounts.map(renderWaAccount).join('')
      : '<div class="text-slate-500 text-sm">لا توجد حسابات. اضغط «ربط حساب».</div>';
    accounts.filter(a => a.status === 'connecting' || a.status === 'qr').forEach(a => pollAccountQr(a.id));
  } catch (e) { toast(e.message, 'error'); }
}

function renderWaAccount(a) {
  const safe = (a.label || '').replace(/'/g, '');
  const owned = !!a.owner_employee_id;
  // ⚠️ الوضع مكتوب بالبلدي عن قصد. «bot_enabled» كلمة مبرمجين،
  // واللي بيدوس هنا بيقرّر هل بوت هيكلّم عملاء حقيقيين ولا لأ —
  // ولازم يفهم اللي بيدوسه من غير ما حد يشرحله.
  const modeBadge = a.bot_enabled
    ? '<span class="badge badge-success">🤖 البوت بيرد</span>'
    : '<span class="badge badge-info">👁️ مراقبة بس</span>';
  const opts = ['<option value="">🏢 رقم الشركة (مفيش صاحب)</option>']
    .concat(_waEmployees.map(e =>
      `<option value="${e.id}"${e.id === a.owner_employee_id ? ' selected' : ''}>${esc(e.full_name || e.id)}</option>`))
    .join('');
  return `<div class="card rounded-xl p-4">
    <div class="flex items-center justify-between mb-2">
      <div class="font-bold text-slate-200">${esc(a.label || '—')}</div>
      <span class="badge ${a.status === 'connected' ? 'badge-success' : 'badge-info'}">${WA_STATUS[a.status] || a.status}</span>
    </div>
    <div class="text-xs text-slate-400 mb-2">${a.phone ? '📞 ' + esc(a.phone) : '—'}</div>
    <div class="mb-2">${modeBadge}</div>
    <label class="block text-xs text-slate-400 mb-1">صاحب الرقم</label>
    <select ${__on('change', function (event) { waSetOwner((a.id), this.value) })}
            class="w-full mb-2 text-sm rounded-lg p-2"
            style="background:var(--color-bg,#0a0a0a);border:1px solid var(--color-border,#333);color:var(--color-text,#eee)">${opts}</select>
    <div id="wa-qr-${a.id}" class="mb-2"></div>
    <div class="flex gap-2 flex-wrap">
      <button ${__on('click', () => { loadWaChats((a.id),(safe)) })} class="btn btn-secondary btn-sm">المحادثات</button>
      ${owned
        ? '<span class="text-xs text-slate-500 self-center">رقم موظف — البوت مايردش عليه</span>'
        : `<button ${__on('click', () => { waToggleBot((a.id), (a.bot_enabled ? 'false' : 'true')) })} class="btn ${a.bot_enabled ? 'btn-ghost' : 'btn-primary'} btn-sm">${a.bot_enabled ? '🔇 وقّف الرد' : '🤖 خلّيه يرد'}</button>`}
      ${a.status === 'connected'
        ? `<button ${__on('click', () => { waLogout((a.id)) })} class="btn btn-ghost btn-sm">فصل</button>`
        : `<button ${__on('click', () => { waReconnect((a.id)) })} class="btn btn-primary btn-sm">🔌 وصول</button>`}
      <button ${__on('click', () => { waDelete((a.id)) })} class="btn btn-ghost btn-sm" style="color:#f87171">حذف</button>
    </div></div>`;
}

async function waSetOwner(id, employeeId) {
  try {
    const r = await api('/api/wa/accounts/' + id + '/owner',
      { method: 'PUT', body: { employee_id: employeeId || null } });
    toast((r && r.message) || 'اتحفظ ✅');
  } catch (e) { toast(e.message, 'error'); }
  loadWhatsapp();
}

async function waToggleBot(id, enabled) {
  // تأكيد على التشغيل بس، مش على الإطفاء: التشغيل هو اللي بيخلّي
  // بوت يكلّم عملاء، والإطفاء دايماً آمن.
  if (enabled && !confirm('البوت هيبدأ يرد على العملاء على الرقم ده. متأكد؟')) return;
  try {
    const r = await api('/api/wa/accounts/' + id + '/bot',
      { method: 'POST', body: { enabled: enabled } });
    toast((r && r.message) || 'اتحفظ ✅');
  } catch (e) { toast(e.message, 'error'); }
  loadWhatsapp();
}

function uiPrompt(message, def){
  return new Promise(resolve=>{
    const ov=document.createElement('div');
    ov.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;z-index:9999';
    const card=document.createElement('div');
    card.style.cssText='background:var(--color-card,#1a1a1a);border:1px solid var(--color-border,#333);border-radius:12px;padding:18px;width:90%;max-width:360px;box-shadow:var(--shadow-xl,0 20px 40px rgba(0,0,0,.5))';
    const msg=document.createElement('div'); msg.textContent=message; msg.style.cssText='color:var(--color-text,#eee);font-size:14px;margin-bottom:10px';
    const inp=document.createElement('input'); inp.value=(def==null?'':def); inp.style.cssText='width:100%;margin-bottom:12px;background:var(--color-bg,#0a0a0a);border:1px solid var(--color-border,#333);border-radius:8px;padding:8px;color:var(--color-text,#eee)';
    const bar=document.createElement('div'); bar.style.cssText='display:flex;gap:8px;justify-content:flex-end';
    const ok=document.createElement('button'); ok.className='btn btn-primary btn-sm'; ok.textContent='تأكيد';
    const ca=document.createElement('button'); ca.className='btn btn-secondary btn-sm'; ca.textContent='إلغاء';
    bar.appendChild(ca); bar.appendChild(ok);
    card.appendChild(msg); card.appendChild(inp); card.appendChild(bar); ov.appendChild(card); document.body.appendChild(ov);
    // ⚠️ كان `setTimeout(...,30)` — يعني لو المستخدم كتب في أول ٣٠
    // مللي ثانية، الحروف بتضيع لأن مفيش حاجة عندها التركيز. حوار
    // بيتفتح ومايقبلش كتابة فوراً بيخلّي المستخدم يفتكر إنه واقف.
    inp.focus(); inp.select();
    requestAnimationFrame(()=>{ if(document.activeElement!==inp){ inp.focus(); inp.select(); } });
    const done=v=>{ ov.remove(); resolve(v); };
    ok.onclick=()=>done(inp.value);
    ca.onclick=()=>done(null);
    inp.onkeydown=e=>{ if(e.key==='Enter') done(inp.value); if(e.key==='Escape') done(null); };
    ov.onclick=e=>{ if(e.target===ov) done(null); };
  });
}
async function createWaAccount() {
  let label = await uiPrompt('اسم حساب الواتساب (مثلاً: مبيعات دبي):', 'واتساب ' + new Date().toLocaleDateString(LOC()));
  if (label === null) return;
  label = (label || '').trim();
  if (!label) label = 'واتساب ' + new Date().toLocaleString(LOC());
  try {
    const r = await api('/api/wa/accounts', { method: 'POST', body: { label } });
    // لو البوابة مش شغّالة، الحساب بيتعمل بس مفيش QR — لازم يعرف
    // بدل ما يفضل يبصّ على «جاري الربط» للأبد.
    if (r && r.gateway_error) {
      toast('البوابة مش شغّالة — مفيش QR هيطلع', 'error');
    } else {
      toast('تم الإنشاء — امسح الـ QR');
    }
    loadWhatsapp();
  } catch (e) { toast(e.message, 'error'); }
}

async function pollAccountQr(id) {
  if (_waQrTimers[id]) return;
  // ⚠️ الاستطلاع كان **بيفضل للأبد** ومابيقولش حاجة لو الـQR مش
  // بييجي. المستخدم بيقعد يبصّ على «جاري الربط» ومش عارف إن
  // البوابة أصلاً مش شغّالة. دلوقتي بيستسلم بعد دقيقة ويقول السبب.
  let tries = 0;
  const MAX = 20;            // 20 × 3ث = دقيقة
  const stop = () => { clearInterval(_waQrTimers[id]); delete _waQrTimers[id]; };
  const tick = async () => {
    const box = document.getElementById('wa-qr-' + id);
    if (!box) return stop();
    try {
      const r = await api('/api/wa/accounts/' + id + '/qr');
      if (r.qr) {
        tries = 0;   // جه QR — نصفّر العداد (بيتجدد كل شوية)
        box.innerHTML = `<img src="${r.qr}" alt="QR" style="width:180px;height:180px;border-radius:8px;background:#fff;padding:6px"/>`;
      } else if (++tries >= MAX) {
        stop();
        const why = r.reason === 'gateway_not_configured'
          ? 'بوابة الواتساب مش متظبطة على السيرفر'
          : (r.status === 'not_started'
              ? 'البوابة مابدأتش جلسة للحساب ده'
              : 'البوابة مش مستجيبة');
        box.innerHTML = `<div style="font-size:12px;color:var(--color-danger,#ef4444);
          border:1px solid var(--color-danger,#ef4444);border-radius:8px;padding:8px">
          ⚠️ مفيش QR — ${esc(why)}.<br>راجع الجيتواي وبعدين اضغط «إعادة اتصال».</div>`;
      }
      if (r.status === 'connected') { stop(); loadWhatsapp(); }
    } catch (e) {
      if (++tries >= MAX) {
        stop();
        box.innerHTML = `<div style="font-size:12px;color:var(--color-danger,#ef4444)">
          ⚠️ مقدرناش نوصل للبوابة.</div>`;
      }
    }
  };
  tick();
  _waQrTimers[id] = setInterval(tick, 3000);
}

async function waLogout(id) {
  try { await api('/api/wa/accounts/' + id + '/logout', { method: 'POST' }); toast('تم الفصل'); loadWhatsapp(); }
  catch (e) { toast(e.message, 'error'); }
}

async function waReconnect(id) {
  try {
    await api('/api/wa/accounts/' + id + '/reconnect', { method: 'POST' });
    toast('جاري إعادة الاتصال — امسح الـ QR');
    await loadWhatsapp();
    pollAccountQr(id);   // يبدأ يعرض الـ QR الجديد للمسح
  } catch (e) { toast(e.message, 'error'); }
}

async function waDelete(id) {
  if (!confirm('متأكد من حذف الحساب؟')) return;
  try { await api('/api/wa/accounts/' + id, { method: 'DELETE' }); toast('تم الحذف'); loadWhatsapp(); }
  catch (e) { toast(e.message, 'error'); }
}

function renderWaChat(c) {
  const score = (c.ai_score != null) ? `<span class="badge badge-info">${c.ai_score}</span>` : '';
  const when = (c.last_message_at || '').slice(0, 16).replace('T', ' ');
  return `<div class="bg-crm-surface border border-slate-700/40 rounded-lg p-3">
    <div class="flex items-center justify-between"><div class="font-medium text-slate-200">${esc(c.name || c.phone || '—')} ${score}</div>
    <div class="text-xs text-slate-500">${when}</div></div>
    ${c.ai_summary ? `<div class="text-xs text-slate-400 mt-1">🤖 ${c.ai_summary}</div>` : ''}</div>`;
}

async function loadWaChats(accountId, label) {
  try {
    const data = await api('/api/wa/accounts/' + accountId + '/chats');
    const chats = (data && data.chats) || [];
    document.getElementById('wa-detail').innerHTML = `<div class="card rounded-xl p-4">
      <h3 class="font-bold text-slate-200 mb-3">💬 محادثات: ${label || ''} (${chats.length})</h3>
      <div class="space-y-2">${chats.map(renderWaChat).join('') || '<div class="text-slate-500 text-sm">لا توجد محادثات</div>'}</div></div>`;
  } catch (e) { toast(e.message, 'error'); }
}

async function loadAllWaConversations() {
  try {
    const data = await api('/api/wa/conversations');
    const convs = (data && data.conversations) || [];
    document.getElementById('wa-detail').innerHTML = `<div class="card rounded-xl p-4">
      <h3 class="font-bold text-slate-200 mb-3">💬 كل المحادثات (${convs.length})</h3>
      <div class="space-y-2">${convs.map(c => {
        const acc = (c.wa_accounts && c.wa_accounts.label) || '';
        return `<div class="bg-crm-surface border border-slate-700/40 rounded-lg p-3">
          <div class="flex items-center justify-between"><div class="font-medium text-slate-200">${esc(c.name || c.phone || '—')}</div>
          <span class="text-xs text-crm-primary">${acc}</span></div>
          ${c.ai_summary ? `<div class="text-xs text-slate-400 mt-1">🤖 ${c.ai_summary}</div>` : ''}</div>`;
      }).join('') || '<div class="text-slate-500 text-sm">لا توجد محادثات</div>'}</div></div>`;
  } catch (e) { toast(e.message, 'error'); }
}

async function loadGameEvents() {
  const el = $('#active-events-list');
  loadSeasonsAdmin();
  try {
    const [hotRes, phRes, hlRes, ceoRes] = await Promise.all([
      api('/api/hot-leads/active').catch(() => ({ events: [] })),
      api('/api/power-hours/active').catch(() => ({ power_hour: null })),
      api('/api/daily-highlights/latest').catch(() => ({ highlights: null })),
      api('/api/ceo-visit/active').catch(() => ({ visit: null })),
    ]);
    const events = hotRes.events || [];
    const ph = phRes.power_hour;
    const hl = hlRes.highlights;
    const ceo = ceoRes.visit;

    let html = '';
    if (ceo) {
      const remaining = Math.max(0, Math.round((new Date(ceo.ends_at) - Date.now()) / 1000 / 60));
      html += `<div class="flex items-center gap-2 p-2 bg-purple-500/10 border border-purple-500/20 rounded-lg mb-2">
        <span>🕴️</span><span class="font-bold text-purple-400">CEO Visit (XP x3)</span>
        <span class="text-xs text-slate-500 mr-auto">${remaining} min remaining</span>
      </div>`;
    }
    if (ph) {
      const remaining = Math.max(0, Math.round((new Date(ph.ends_at) - Date.now()) / 1000 / 60));
      const names = { happy_hour: 'Happy Hour (XP x2)', lightning_round: 'Lightning Round', sniper_mode: 'Sniper Mode' };
      html += `<div class="flex items-center gap-2 p-2 bg-orange-500/10 border border-orange-500/20 rounded-lg mb-2">
        <span>⚡</span><span class="font-bold text-orange-400">${names[ph.type] || ph.type}</span>
        <span class="text-xs text-slate-500 mr-auto">${remaining} min remaining</span>
      </div>`;
    }
    if (events.length) {
      events.forEach(ev => {
        const remaining = Math.max(0, Math.round((new Date(ev.expires_at) - Date.now()) / 1000));
        html += `<div class="flex items-center gap-2 p-2 bg-amber-500/10 border border-amber-500/20 rounded-lg mb-2">
          <span>🔥</span><span class="font-bold text-amber-400">Hot Lead — Desk ${ev.desk_index + 1}</span>
          <span class="text-xs text-slate-500 mr-auto">${remaining}s left</span>
        </div>`;
      });
    }
    if (hl) {
      const mvp = hl.daily_mvp || {};
      html += `<div class="flex items-center gap-2 p-2 bg-blue-500/10 border border-blue-500/20 rounded-lg mb-2">
        <span>🏆</span><span class="text-blue-400">Last Highlights: ${hl.highlight_date}</span>
        <span class="text-xs text-slate-500 mr-auto">MVP: ${esc(mvp.name || '—')}</span>
      </div>`;
    }
    el.innerHTML = html || '<div class="text-slate-500">لا توجد أحداث نشطة</div>';
  } catch (err) { el.innerHTML = `<div class="text-red-400">${esc(err.message)}</div>`; }
}

async function spawnHotLead() {
  try {
    const xp = parseInt($('#hl-xp').value) || 100;
    const duration = parseInt($('#hl-duration').value) || 60;
    await api('/api/hot-leads/spawn', { method: 'POST', body: { xp_reward: xp, duration_secs: duration } });
    toast('🔥 Hot Lead spawned!');
    $('#hl-status').textContent = `Spawned! ${xp} XP reward, ${duration}s countdown`;
    loadGameEvents();
  } catch (err) { toast(err.message, 'error'); }
}

async function activatePowerHour() {
  try {
    const type = $('#ph-type-select').value;
    const duration = parseInt($('#ph-duration').value) || 60;
    await api('/api/power-hours/activate', { method: 'POST', body: { type, duration } });
    const names = { happy_hour: 'Happy Hour', lightning_round: 'Lightning Round', sniper_mode: 'Sniper Mode' };
    toast(`⚡ ${names[type]} activated for ${duration} minutes!`);
    $('#ph-status').textContent = `${names[type]} active for ${duration}min`;
    loadGameEvents();
  } catch (err) { toast(err.message, 'error'); }
}

// ===== Seasons (Gamification V3) =====
async function createSeason() {
  const g = id => (document.getElementById(id) || {}).value;
  const name = g('season-name'), slug = g('season-slug'), end = g('season-end'), start = g('season-start');
  if (!name || !slug || !end) return toast('املأ الاسم والـ slug وتاريخ النهاية', 'error');
  try {
    const body = { name, slug, ends_at: new Date(end).toISOString() };
    if (start) body.starts_at = new Date(start).toISOString();
    await api('/api/admin/seasons', { method: 'POST', body });
    toast('📅 تم إنشاء الموسم!');
    const st = document.getElementById('season-admin-status');
    if (st) st.textContent = 'تم إنشاء: ' + name;
    ['season-name', 'season-slug', 'season-start', 'season-end'].forEach(id => { const e = document.getElementById(id); if (e) e.value = ''; });
    loadSeasonsAdmin();
  } catch (err) { toast(err.message, 'error'); }
}

async function loadSeasonsAdmin() {
  try {
    const data = await api('/api/seasons');
    const rows = (data && data.seasons) || [];
    const list = document.getElementById('season-admin-list');
    if (list) list.innerHTML = rows.length
      ? rows.map(s => `<div>📅 ${esc(s.name)} — ${s.is_active ? 'نشِط ✅' : 'متوقف'} (ينتهي ${(s.ends_at || '').slice(0, 10)})</div>`).join('')
      : 'لا توجد مواسم بعد';
  } catch (e) { /* silent */ }
}

async function startCeoVisit() {
  try {
    const duration = parseInt($('#ceo-duration').value) || 30;
    await api('/api/ceo-visit/start', { method: 'POST', body: { duration } });
    toast('🕴️ CEO is in the building! XP x3 activated!');
    $('#ceo-status').textContent = `CEO Visit active for ${duration} minutes`;
    loadGameEvents();
  } catch (err) { toast(err.message, 'error'); }
}

async function generateHighlights() {
  try {
    const data = await api('/api/daily-highlights/generate', { method: 'POST' });
    const el = $('#highlights-result');
    const mvp = data.daily_mvp || {};
    const calls = data.most_calls || {};
    const dealer = data.best_dealer || {};
    const improved = data.most_improved || {};
    el.innerHTML = `
      <div class="p-2 bg-blue-500/10 border border-blue-500/20 rounded-lg">
        <div class="font-bold text-blue-400 mb-1">Today's Highlights</div>
        <div>🏆 نجم اليوم: <span class="text-white">${esc(mvp.name || '—')}</span></div>
        <div>💰 أفضل بائع: <span class="text-white">${esc(dealer.name || '—')}</span> (${dealer.value || 0})</div>
        <div>📞 أكثر المكالمات: <span class="text-white">${esc(calls.name || '—')}</span> (${calls.count || 0})</div>
        <div>📈 الأكثر تحسّناً: <span class="text-white">${esc(improved.name || '—')}</span> (+${improved.xp_gained || 0} XP)</div>
      </div>`;
    toast('🏆 Daily highlights generated!');
    loadGameEvents();
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// PDF EXPORT
// ============================================================
function createPDF(title) {
  if (!window.jspdf) { toast('تعذّر تحميل مكتبة PDF — جرّب تاني', 'error'); throw new Error('jsPDF not loaded'); }
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });
  // Use built-in helvetica (no Arabic support — but works for numbers/English + we add Arabic title as image)
  doc.setFontSize(18);
  doc.setTextColor(59, 130, 246);
  doc.text('AlSaeb CRM', 14, 15);
  doc.setFontSize(12);
  doc.setTextColor(100);
  doc.text(title, 14, 23);
  doc.setFontSize(9);
  doc.setTextColor(150);
  doc.text(new Date().toLocaleString('en-US'), 14, 29);
  doc.setDrawColor(59, 130, 246);
  doc.line(14, 32, 283, 32);
  return doc;
}

async function exportAttendancePDF() {
  await ensureLib('pdf');   // jsPDF مابقاش متحمّل مقدماً
  const date = $('#att-date')?.value || new Date().toISOString().split('T')[0];
  try {
    const data = await api('/api/admin/attendance?date=' + date);
    const records = data.records || [];
    if (!records.length) return;

    const doc = createPDF('Attendance Report — ' + date);
    const rows = records.map(r => {
      const emp = r.employees || {};
      const checkIn = r.check_in ? new Date(r.check_in).toLocaleTimeString('en-US', {hour:'2-digit', minute:'2-digit'}) : '—';
      const checkOut = r.check_out ? new Date(r.check_out).toLocaleTimeString('en-US', {hour:'2-digit', minute:'2-digit'}) : '—';
      const hours = r.hours_worked ? parseFloat(r.hours_worked).toFixed(1) + 'h' : 'Working';
      return [emp.full_name || '—', emp.email || '—', emp.role || '—', checkIn, checkOut, hours, r.status || 'present'];
    });

    doc.autoTable({
      startY: 36,
      head: [['Name', 'Email', 'Role', 'Check In', 'Check Out', 'Hours', 'Status']],
      body: rows,
      theme: 'grid',
      headStyles: { fillColor: [59, 130, 246], textColor: 255, fontSize: 10 },
      bodyStyles: { fontSize: 9, textColor: [50, 50, 50] },
      alternateRowStyles: { fillColor: [245, 247, 250] },
      styles: { cellPadding: 3, halign: 'center' },
    });

    // Summary
    const present = records.filter(r => r.check_in).length;
    const checkedOut = records.filter(r => r.check_out).length;
    const totalH = records.reduce((s, r) => s + (parseFloat(r.hours_worked) || 0), 0);
    const avgH = checkedOut > 0 ? (totalH / checkedOut).toFixed(1) : '0';
    const y = doc.lastAutoTable.finalY + 10;
    doc.setFontSize(10);
    doc.setTextColor(59, 130, 246);
    doc.text(`Present: ${present}  |  Checked Out: ${checkedOut}  |  Avg Hours: ${avgH}h  |  Total Hours: ${totalH.toFixed(1)}h`, 14, y);

    doc.save(`attendance_${date}.pdf`);
    toast('PDF downloaded!');
  } catch (err) { toast(err.message, 'error'); }
}

async function exportTeamPDF() {
  await ensureLib('pdf');   // jsPDF مابقاش متحمّل مقدماً
  try {
    let members = [];
    try { members = (await api('/api/admin/employees')).employees || []; }
    catch { members = (await api('/api/manager/dashboard')).members || []; }
    if (!members.length) return toast('No team members', 'error');

    const doc = createPDF('Team Performance Report');
    const rows = members.map(m => [
      m.full_name || '—',
      m.email || '—',
      m.role || 'agent',
      'Lv.' + (m.level || 1),
      (m.total_xp || 0).toLocaleString(),
      m.total_deals || 0,
      (m.syb_coins || 0).toLocaleString(),
      m.status || 'offline'
    ]);

    doc.autoTable({
      startY: 36,
      head: [['Name', 'Email', 'Role', 'Level', 'Total XP', 'Deals', 'Coins', 'Status']],
      body: rows,
      theme: 'grid',
      headStyles: { fillColor: [59, 130, 246], textColor: 255, fontSize: 10 },
      bodyStyles: { fontSize: 9, textColor: [50, 50, 50] },
      alternateRowStyles: { fillColor: [245, 247, 250] },
      styles: { cellPadding: 3, halign: 'center' },
    });

    doc.save(`team_report_${new Date().toISOString().split('T')[0]}.pdf`);
    toast('PDF downloaded!');
  } catch (err) { toast(err.message, 'error'); }
}

async function exportLeadsPDF() {
  await ensureLib('pdf');   // jsPDF مابقاش متحمّل مقدماً
  const status = $('#leads-status').value;
  const search = $('#leads-search').value.trim();
  const qs = new URLSearchParams({ per_page: '500' });
  if (status) qs.set('status', status);
  if (search) qs.set('search', search);

  try {
    const leads = (await api('/api/leads?' + qs.toString())).leads || [];
    if (!leads.length) return toast('No leads to export', 'error');

    const doc = createPDF('Leads Report' + (status ? ' — ' + status : ''));
    const rows = leads.map(l => [
      l.name || '—',
      l.phone || '—',
      l.projects?.name || '—',
      l.status || '—',
      l.lead_score != null ? l.lead_score : '—',
      l.contact_count || 0,
      l.created_at ? new Date(l.created_at).toLocaleDateString('en-US') : '—'
    ]);

    doc.autoTable({
      startY: 36,
      head: [['Name', 'Phone', 'Campaign', 'Status', 'Score', 'Contacts', 'Created']],
      body: rows,
      theme: 'grid',
      headStyles: { fillColor: [59, 130, 246], textColor: 255, fontSize: 10 },
      bodyStyles: { fontSize: 9, textColor: [50, 50, 50] },
      alternateRowStyles: { fillColor: [245, 247, 250] },
      styles: { cellPadding: 3, halign: 'center' },
    });

    const y = doc.lastAutoTable.finalY + 10;
    doc.setFontSize(10);
    doc.setTextColor(59, 130, 246);
    doc.text(`Total Leads: ${leads.length}`, 14, y);

    doc.save(`leads_report_${new Date().toISOString().split('T')[0]}.pdf`);
    toast('PDF downloaded!');
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// MONTHLY ATTENDANCE
// ============================================================
async function loadMonthlyAttendance() {
  const now = new Date();
  const yearEl = document.getElementById('att-m-year');
  const monthEl = document.getElementById('att-m-month');
  if (!yearEl.options.length) {
    for (let y = now.getFullYear(); y >= now.getFullYear() - 2; y--) {
      const o = document.createElement('option');
      o.value = y; o.textContent = y;
      if (y === now.getFullYear()) o.selected = true;
      yearEl.appendChild(o);
    }
  }
  if (!monthEl.value) monthEl.value = now.getMonth() + 1;
  const year = yearEl.value || now.getFullYear();
  const month = monthEl.value || (now.getMonth() + 1);
  const container = document.getElementById('att-monthly-table');
  container.innerHTML = '<div class="text-slate-500 text-sm text-center py-8">جاري التحميل...</div>';
  try {
    const res = await api(`/api/admin/attendance/monthly?year=${year}&month=${month}`);
    const rows = (res.summary || (res.data && res.data.summary) || []);
    if (!rows.length) { container.innerHTML = '<div class="text-slate-500 text-sm text-center py-8">لا توجد بيانات لهذا الشهر</div>'; return; }
    const months = ['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
    container.innerHTML = `
    <div class="text-sm text-slate-400 mb-3">تقرير ${months[month]} ${year} — ${rows.length} موظف</div>
    <table class="w-full text-sm border-collapse">
      <thead><tr class="text-xs text-slate-500 border-b border-slate-700/40">
        <th class="text-right py-2 pr-2">الموظف</th>
        <th class="text-center py-2">حاضر</th>
        <th class="text-center py-2">متأخر</th>
        <th class="text-center py-2">غائب</th>
        <th class="text-center py-2">إجمالي ساعات</th>
        <th class="text-center py-2">متوسط وقت الحضور</th>
        <th class="text-center py-2">متوسط الانصراف</th>
        <th class="text-center py-2">أيام انصراف</th>
        <th class="text-center py-2">GPS ✅</th>
      </tr></thead>
      <tbody>${rows.map(r => `
        <tr class="border-b border-slate-800/30 hover:bg-slate-800/20">
          <td class="py-2 pr-2">
            <div class="flex items-center gap-2">
              <div class="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style="background:${r.avatar_color}22;color:${r.avatar_color}">${esc((r.full_name||'?')[0])}</div>
              <div><div class="font-medium text-slate-200">${esc(r.full_name||'—')}</div><div class="text-xs text-slate-500">${r.role||''}</div></div>
            </div>
          </td>
          <td class="text-center py-2 text-green-400 font-bold">${r.days_present}</td>
          <td class="text-center py-2 text-yellow-400">${r.days_late}</td>
          <td class="text-center py-2 text-red-400">${r.days_absent}</td>
          <td class="text-center py-2 text-slate-300">${r.total_hours?.toFixed(1) || '0.0'}h</td>
          <td class="text-center py-2 text-slate-400 font-mono text-xs">${r.avg_checkin_time||'—'}</td>
          <td class="text-center py-2 text-slate-400 font-mono text-xs">${r.avg_checkout_time||'—'}</td>
          <td class="text-center py-2 ${(r.days_checked_out||0) < (r.days_present+r.days_late) ? 'text-orange-400':'text-slate-300'}">${r.days_checked_out||0}</td>
          <td class="text-center py-2 text-blue-400">${r.gps_verified_count||0}</td>
        </tr>`).join('')}
      </tbody>
    </table>`;
  } catch (e) { container.innerHTML = `<div class="text-crm-danger text-sm text-center py-8">${esc(e.message)}</div>`; }
}

async function exportMonthlyPDF() {
  await ensureLib('pdf');   // jsPDF مابقاش متحمّل مقدماً
  const year = document.getElementById('att-m-year')?.value || new Date().getFullYear();
  const month = document.getElementById('att-m-month')?.value || (new Date().getMonth() + 1);
  const months = ['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
  try {
    const res = await api(`/api/admin/attendance/monthly?year=${year}&month=${month}`);
    const rows = (res.summary || (res.data && res.data.summary) || []);
    const doc = createPDF(`تقرير حضور ${months[month]} ${year}`);
    doc.autoTable({
      startY: 35, theme: 'grid',
      head: [['الموظف','حاضر','متأخر','غائب','ساعات','أول حضور','الانصراف','GPS']],
      body: rows.map(r => [r.full_name||'—', r.days_present, r.days_late, r.days_absent, (r.total_hours||0).toFixed(1)+'h', r.avg_checkin_time||'—', r.avg_checkout_time||'—', r.gps_verified_count||0]),
      styles: { font: 'helvetica', fontSize: 9 }, headStyles: { fillColor: [37, 99, 235] },
    });
    doc.save(`attendance_${year}_${month}.pdf`);
    toast('PDF جاهز! 📄');
  } catch (e) { toast(e.message, 'error'); }
}

async function saveGPSSettings() {
  const lat = parseFloat(document.getElementById('gps-lat').value);
  const lng = parseFloat(document.getElementById('gps-lng').value);
  const radius = parseInt(document.getElementById('gps-radius').value);
  const require_gps = document.getElementById('gps-require').value === 'true';
  if (!lat || !lng) { toast('أدخل خط العرض والطول', 'error'); return; }
  try {
    await api('/api/admin/attendance/office', { method: 'POST', body: { lat, lng, radius_m: radius, require_gps } });
    document.getElementById('gps-save-status').textContent = '✅ تم الحفظ';
    toast('تم حفظ إعدادات GPS ✅');
  } catch (e) { toast(e.message, 'error'); }
}

// ============================================================
// WEBHOOKS
// ============================================================
async function loadWebhooks() {
  // Set WhatsApp webhook URL
  const waUrl = document.getElementById('wa-webhook-url');
  if (waUrl) waUrl.value = window.location.origin + '/api/webhooks/whatsapp';

  const container = document.getElementById('webhooks-list');
  // load current GPS settings too
  try {
    const gps = await api('/api/admin/attendance/office');
    if (gps.data?.configured) {
      document.getElementById('gps-lat').value = gps.data.lat || '';
      document.getElementById('gps-lng').value = gps.data.lng || '';
      document.getElementById('gps-radius').value = gps.data.radius_m || 200;
      document.getElementById('gps-require').value = gps.data.require_gps ? 'true' : 'false';
    }
  } catch {}
  try {
    const res = await api('/api/webhooks');
    const whs = res.data?.webhooks || [];
    if (!whs.length) { container.innerHTML = '<div class="text-slate-500 text-sm text-center py-8">لا توجد webhooks — أضف واحداً للتكامل مع Zapier/n8n</div>'; return; }
    container.innerHTML = whs.map(w => `
      <div class="card rounded-xl p-4 flex items-center justify-between gap-3 flex-wrap">
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 mb-1">
            <span class="w-2 h-2 rounded-full ${w.is_active ? 'bg-green-500' : 'bg-slate-500'}"></span>
            <span class="font-mono text-xs text-slate-300 truncate">${w.url}</span>
          </div>
          <div class="flex gap-1 flex-wrap">${(w.events||['*']).map(e => `<span class="text-[10px] bg-crm-primary/10 text-crm-primary rounded px-1.5 py-0.5">${e}</span>`).join('')}</div>
        </div>
        <div class="flex items-center gap-2">
          <button ${__on('click', () => { testWebhook((w.id)) })} class="text-[11px] bg-blue-500/10 text-blue-400 border border-blue-500/20 px-2 py-1 rounded hover:bg-blue-500/20 transition">اختبار</button>
          <button ${__on('click', () => { toggleWebhook((w.id),(!w.is_active)) })} class="text-[11px] bg-slate-700/60 text-slate-300 border border-slate-600/30 px-2 py-1 rounded hover:bg-slate-700 transition">${w.is_active ? 'تعطيل' : 'تفعيل'}</button>
          <button ${__on('click', () => { deleteWebhook((w.id)) })} class="text-[11px] bg-red-500/10 text-crm-danger border border-crm-danger/20 px-2 py-1 rounded hover:bg-red-500/20 transition">حذف</button>
        </div>
      </div>`).join('');
  } catch (e) { container.innerHTML = `<div class="text-crm-danger text-sm">${esc(e.message)}</div>`; }
}

function showWebhookForm() { document.getElementById('webhook-form').classList.toggle('hidden'); }

async function createWebhook() {
  const url = document.getElementById('outbound-wh-url').value.trim();
  const secret = document.getElementById('outbound-wh-secret').value.trim();
  const checked = [...document.querySelectorAll('#wh-events-grid input:checked')].map(i => i.value);
  if (!url) { toast('أدخل الـ URL', 'error'); return; }
  try {
    await api('/api/webhooks', { method: 'POST', body: { url, secret, events: checked.length ? checked : ['*'] } });
    toast('تم إضافة الـ webhook ✅');
    document.getElementById('webhook-form').classList.add('hidden');
    loadWebhooks();
  } catch (e) { toast(e.message, 'error'); }
}

async function testWebhook(id) {
  try { await api(`/api/webhooks/test/${id}`, { method: 'POST', body: {} }); toast('Ping تم الإرسال 🏓'); }
  catch (e) { toast(e.message, 'error'); }
}

async function toggleWebhook(id, active) {
  try { await api(`/api/webhooks/${id}`, { method: 'PATCH', body: { is_active: active } }); loadWebhooks(); }
  catch (e) { toast(e.message, 'error'); }
}

async function deleteWebhook(id) {
  if (!confirm('حذف الـ webhook؟')) return;
  try { await api(`/api/webhooks/${id}`, { method: 'DELETE' }); loadWebhooks(); }
  catch (e) { toast(e.message, 'error'); }
}

// ============================================================
// AD CAMPAIGNS (الإعلانات)
// ============================================================
let adsPage = 1;
const ADS_PER_PAGE = 20;
let adsDebounce = null;

const PLATFORM_LABELS = {
  facebook:'Facebook', google:'Google Ads', instagram:'Instagram',
  tiktok:'TikTok', snapchat:'Snapchat', twitter:'Twitter / X',
  linkedin:'LinkedIn', youtube:'YouTube', sms:'SMS', email:'Email',
  get other() { return getLang() === 'en' ? 'Other' : 'أخرى'; }
};
const PLATFORM_ICONS = {
  facebook:'📘', google:'🔍', instagram:'📷', tiktok:'🎵',
  snapchat:'👻', twitter:'🐦', linkedin:'💼', youtube:'▶️',
  sms:'📱', email:'📧', other:'📢'
};
const AD_STATUS_LABELS = {
  get active() { return getLang() === 'en' ? 'Active' : 'نشط'; },
  get paused() { return getLang() === 'en' ? 'Paused' : 'متوقف'; },
  get draft() { return getLang() === 'en' ? 'Draft' : 'مسودة'; },
  get ended() { return getLang() === 'en' ? 'Ended' : 'منتهي'; }
};
const AD_STATUS_COLORS = { active:'emerald', paused:'amber', draft:'slate', ended:'red' };

$('#ads-search')?.addEventListener('input', () => {
  clearTimeout(adsDebounce);
  adsDebounce = setTimeout(() => { adsPage = 1; loadAdCampaigns(); }, 300);
});

let selectedAdIds = new Set();

function updateAdSelectionState() {
  const checkboxes = document.querySelectorAll('.ad-checkbox');
  checkboxes.forEach(cb => {
    const id = cb.getAttribute('data-id');
    if (cb.checked) {
      selectedAdIds.add(id);
    } else {
      selectedAdIds.delete(id);
    }
  });
  updateAdSelectionUI();
}

function updateAdSelectionUI() {
  const count = selectedAdIds.size;
  const actionsDiv = document.getElementById('ads-selection-actions');
  const countSpan = document.getElementById('ads-selected-count');
  const selectAllCb = document.getElementById('ads-select-all-cb');

  if (count > 0) {
    actionsDiv?.classList.remove('hidden');
    if (countSpan) countSpan.textContent = count;
  } else {
    actionsDiv?.classList.add('hidden');
  }

  const checkboxes = document.querySelectorAll('.ad-checkbox');
  if (checkboxes.length > 0) {
    const allChecked = Array.from(checkboxes).every(cb => cb.checked);
    const noneChecked = Array.from(checkboxes).every(cb => !cb.checked);
    if (selectAllCb) {
      selectAllCb.checked = allChecked;
      selectAllCb.indeterminate = !allChecked && !noneChecked;
    }
  } else {
    if (selectAllCb) {
      selectAllCb.checked = false;
      selectAllCb.indeterminate = false;
    }
  }
}

function toggleSelectAllAds() {
  const selectAllCb = document.getElementById('ads-select-all-cb');
  if (!selectAllCb) return;
  const targetState = selectAllCb.checked;

  const checkboxes = document.querySelectorAll('.ad-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = targetState;
    const id = cb.getAttribute('data-id');
    if (targetState) {
      selectedAdIds.add(id);
    } else {
      selectedAdIds.delete(id);
    }
  });
  updateAdSelectionUI();
}

async function deleteSelectedAds() {
  const count = selectedAdIds.size;
  if (count === 0) return;
  if (!confirm(`هل أنت متأكد من رغبتك في حذف ${count} من الإعلانات المحددة؟`)) return;
  try {
    const ids = Array.from(selectedAdIds);
    await api('/api/admin/ads/delete-multiple', {
      method: 'POST',
      body: { ids }
    });
    toast(`✅ تم حذف ${count} من الإعلانات`);
    selectedAdIds.clear();
    loadAdCampaigns();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function loadAdCampaigns() {
  selectedAdIds.clear();
  updateAdSelectionUI();

  const platform = $('#ads-filter-platform')?.value || '';
  const status = $('#ads-filter-status')?.value || '';
  const search = $('#ads-search')?.value?.trim() || '';
  const qs = new URLSearchParams({ per_page: String(ADS_PER_PAGE), page: String(adsPage) });
  if (platform) qs.set('platform', platform);
  if (status) qs.set('status', status);
  if (search) qs.set('search', search);

  const body = $('#ads-body');
  body.innerHTML = '<tr><td colspan="10" class="p-6 text-center text-slate-500">جاري التحميل...</td></tr>';

  try {
    // تحميل المشاريع للفورم
    try {
      const projData = await api('/api/projects');
      const projects = projData.projects || [];
      const sel = $('#ad-project');
      if (sel) sel.innerHTML = '<option value="">— بدون —</option>' + projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
    } catch {}

    const data = await api('/api/admin/ads?' + qs.toString());
    const camps = data.campaigns || [];

    const hasMore = camps.length === ADS_PER_PAGE;
    document.getElementById('ads-prev').disabled = adsPage <= 1;
    document.getElementById('ads-next').disabled = !hasMore;
    document.getElementById('ads-page-num').textContent = adsPage;
    const from = (adsPage - 1) * ADS_PER_PAGE + 1;
    const to = from + camps.length - 1;
    document.getElementById('ads-info').textContent = camps.length ? `${from} - ${to}` : '';

    if (!camps.length) {
      body.innerHTML = '<tr><td colspan="10" class="p-6 text-center text-slate-500">لا توجد إعلانات</td></tr>';
      if (adsPage > 1) adsPage--;
      return;
    }

    body.innerHTML = camps.map(c => {
      const plat = PLATFORM_LABELS[c.platform] || c.platform;
      const icon = PLATFORM_ICONS[c.platform] || '📢';
      const stLabel = AD_STATUS_LABELS[c.status] || c.status;
      const stColor = AD_STATUS_COLORS[c.status] || 'slate';
      const budget = parseFloat(c.budget || 0).toLocaleString();
      const spent = parseFloat(c.spent || 0).toLocaleString();
      const cpl = c.cpl ? c.cpl.toLocaleString() : '—';
      const isChecked = selectedAdIds.has(c.id) ? 'checked' : '';
      return `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40">
        <td class="p-3" ${__on('click', (event) => { event.stopPropagation() })}><input type="checkbox" data-id="${c.id}" class="ad-checkbox accent-amber-500 cursor-pointer" ${isChecked} ${__on('change', () => { updateAdSelectionState() })} /></td>
        <td class="p-3">
          <div class="font-semibold text-slate-200">${esc(c.name)}</div>
          ${c.platform_campaign_id ? `<div class="text-[10px] text-slate-500 font-mono">${c.platform_campaign_id}</div>` : ''}
        </td>
        <td class="p-3"><span class="text-base">${icon}</span> <span class="text-xs text-slate-400">${plat}</span></td>
        <td class="p-3 text-slate-500 text-xs">${esc(c.projects?.name || '—')}</td>
        <td class="p-3"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-${stColor}-500/10 text-${stColor}-400 border border-${stColor}-500/20">${stLabel}</span></td>
        <td class="p-3 text-xs font-mono">${budget}</td>
        <td class="p-3 text-xs font-mono text-red-400">${spent}</td>
        <td class="p-3 text-center"><span class="font-bold text-emerald-400">${c.leads_count || 0}</span>${c.won_count ? `<span class="text-[10px] text-amber-400 mr-1">(${c.won_count} won)</span>` : ''}</td>
        <td class="p-3 text-center font-mono text-xs text-amber-400">${cpl}</td>
        <td class="p-3">
          <div class="flex gap-1 items-center">
            ${c.platform_campaign_id ? `<button ${__on('click', () => { toggleAdLive((jsArg(c.platform_campaign_id)),(jsArg(c.name)),true) })} class="text-[11px] text-emerald-400 hover:text-emerald-300 cursor-pointer" title="تشغيل الحملة على فيسبوك">▶️</button><button ${__on('click', () => { toggleAdLive((jsArg(c.platform_campaign_id)),(jsArg(c.name)),false) })} class="text-[11px] text-orange-400 hover:text-orange-300 cursor-pointer" title="إيقاف الحملة على فيسبوك">⏸️</button>` : ''}
            <button ${__on('click', () => { editAdCampaign((c.id)) })} class="text-[10px] text-crm-primary hover:text-indigo-300 cursor-pointer">تعديل</button>
            <button ${__on('click', () => { showWebhookModal((c.id),(jsArg(c.name))) })} class="text-[10px] text-cyan-400 hover:text-cyan-300 cursor-pointer">🔗</button>
            <button ${__on('click', () => { updateAdStats((c.id)) })} class="text-[10px] text-amber-400 hover:text-amber-300 cursor-pointer">📊</button>
            <button ${__on('click', () => { deleteAdCampaign((c.id)) })} class="text-[10px] text-red-400 hover:text-red-300 cursor-pointer">حذف</button>
          </div>
        </td>
      </tr>`;
    }).join('');
  } catch (err) {
    body.innerHTML = `<tr><td colspan="10" class="p-6 text-center text-red-400">${esc(err.message)}</td></tr>`;
  }
}

// ═══════════ حملات فيسبوك المباشرة (حقيقية من ميتا) ═══════════
let _liveAdsBound = false;
const LIVE_ST = {
  ACTIVE:   ['نشطة', 'emerald'],
  PAUSED:   ['موقوفة', 'slate'],
  DELETED:  ['محذوفة', 'red'],
  ARCHIVED: ['مؤرشفة', 'slate'],
};

async function loadLiveAds() {
  const box = document.getElementById('ads-live-list');
  if (!box) return;
  // ربط زر التحديث مرة واحدة (CSP: من غير onclick)
  if (!_liveAdsBound) {
    const btn = document.getElementById('ads-live-refresh');
    if (btn) btn.addEventListener('click', () => loadLiveAds());
    const pull = document.getElementById('ads-pull-leads');
    if (pull) pull.addEventListener('click', () => pullFacebookLeads());
    _liveAdsBound = true;
  }
  box.innerHTML = '<div class="p-6 text-center text-slate-500 text-sm">جاري تحميل الحملات من فيسبوك...</div>';
  loadLiveAdsSummary();
  let data;
  try {
    data = await api('/api/admin/ads/live');
  } catch (e) {
    box.innerHTML = `<div class="p-5 text-center text-red-400 text-sm">تعذّر الاتصال بفيسبوك: ${esc(e.message)}</div>`;
    return;
  }
  if (!data.ok) {
    box.innerHTML = `<div class="p-5 text-center text-amber-400/90 text-sm">⚠️ ${esc(data.error || 'ربط فيسبوك مش متظبّط')}</div>`;
    return;
  }
  const camps = data.campaigns || [];
  if (!camps.length) {
    box.innerHTML = '<div class="p-6 text-center text-slate-500 text-sm">لا توجد حملات على حساب فيسبوك المربوط.</div>';
    return;
  }
  box.innerHTML = camps.map(renderLiveAdCard).join('');
}

// شريط الإجماليات المجمّعة فوق (كل الحساب، آخر ٣٠ يوم)
async function loadLiveAdsSummary() {
  const box = document.getElementById('ads-live-summary');
  if (!box) return;
  const card = (label, val, color) => `<div class="rounded-lg p-3 text-center border border-slate-700/40 bg-crm-surface/40">
    <div class="text-[10px] text-slate-500 mb-1">${label}</div>
    <div class="text-base md:text-lg font-bold text-${color}-300 font-heading">${val}</div></div>`;
  box.innerHTML = card('...', '⏳', 'slate').repeat(5);
  try {
    const r = await api('/api/admin/ads/live-summary');
    const s = (r.data || r).summary || {};
    const fmt = (n) => (n == null ? '—' : Number(n).toLocaleString());
    box.innerHTML =
      card('المصروف (٣٠ يوم)', fmt(s.spend) + ' AED', 'red') +
      card('الليدز', fmt(s.leads), 'emerald') +
      card('متوسط تكلفة الليد', s.cost_per_lead != null ? fmt(s.cost_per_lead) + ' AED' : '—', 'amber') +
      card('الظهور', fmt(s.impressions), 'slate') +
      card('النقرات', fmt(s.clicks), 'cyan');
  } catch (e) {
    box.innerHTML = `<div class="col-span-2 md:col-span-5 text-[11px] text-slate-500 text-center py-2">تعذّر تحميل الإجماليات: ${esc(e.message)}</div>`;
  }
}

function renderLiveAdCard(c) {
  const eff = c.effective_status || c.status;
  const [stLabel, stColor] = LIVE_ST[c.status] || [c.status, 'slate'];
  const isActive = c.status === 'ACTIVE';
  const budget = c.budget ? `${Number(c.budget).toLocaleString()} AED` : '—';
  const btype = c.budget_type === 'daily' ? 'يومي' : (c.budget_type === 'lifetime' ? 'إجمالي' : '');
  // تحذير لو الحالة الفعلية مختلفة (مثلاً تحت المراجعة / الحساب موقوف)
  const effNote = (eff && eff !== c.status)
    ? `<span class="text-[10px] text-amber-400/80" title="الحالة الفعلية على فيسبوك">(${esc(eff)})</span>` : '';
  return `
  <div class="border border-slate-700/40 rounded-lg p-4 bg-crm-surface/40 flex flex-col md:flex-row md:items-center gap-3 cursor-pointer hover:border-crm-primary/40 hover:bg-crm-surface/70 transition-colors" title="اضغط لعرض التفاصيل" ${__on('click', () => { openLiveAdDetail(c.id); })}>
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 flex-wrap">
        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-${stColor}-500/10 text-${stColor}-400 border border-${stColor}-500/20">${stLabel}</span>
        ${effNote}
        <span class="font-semibold text-slate-200 truncate">${esc(c.name || '—')}</span>
      </div>
      <div class="text-[11px] text-slate-500 mt-1 flex flex-wrap gap-x-4 gap-y-0.5">
        <span>🎯 ${esc(c.objective || '—')}</span>
        <span>💰 ${budget}${btype ? ' · ' + btype : ''}</span>
        <span class="font-mono">${esc(c.id)}</span>
      </div>
    </div>
    <div class="flex items-center gap-2 shrink-0" ${__on('click', (event) => { event.stopPropagation(); })}>
      ${isActive
        ? `<button ${__on('click', () => { toggleAdLive(c.id, c.name, false); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-orange-500/10 text-orange-400 border border-orange-500/20 hover:bg-orange-500/20 cursor-pointer">⏸️ إيقاف</button>`
        : `<button ${__on('click', () => { toggleAdLive(c.id, c.name, true); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 cursor-pointer">▶️ تشغيل</button>`}
      <button ${__on('click', () => { duplicateLiveAd(c.id, c.name); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-crm-primary/10 text-crm-primary border border-crm-primary/20 hover:bg-crm-primary/20 cursor-pointer" title="اعمل حملة جديدة زي دي (موقوفة)">📄 نسخة</button>
      <button ${__on('click', () => { deleteLiveAd(c.id, c.name); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20 cursor-pointer">🗑️ حذف</button>
    </div>
  </div>`;
}

// تفاصيل الإعلان — مودال زي ما بتدوس على ليد أو عقار
async function openLiveAdDetail(campaignId) {
  const wrap = document.createElement('div');
  wrap.className = 'fixed inset-0 z-[9999] flex items-center justify-center p-4';
  wrap.style.background = 'rgba(0,0,0,.65)';
  wrap.innerHTML = `<div class="card-v2" style="max-width:640px;width:100%;max-height:88vh;overflow-y:auto;padding:22px">
    <div id="lad-body" class="text-center text-slate-400 py-10">جاري تحميل التفاصيل من فيسبوك...</div></div>`;
  document.body.appendChild(wrap);
  const close = () => wrap.remove();
  wrap.onclick = (e) => { if (e.target === wrap) close(); };

  let c;
  try {
    const r = await api(`/api/admin/ads/live/${campaignId}`);
    c = (r.data || r).campaign;
  } catch (e) {
    wrap.querySelector('#lad-body').innerHTML = `<div class="text-red-400 py-6 text-center">${esc(e.message)}</div>`;
    return;
  }
  const ins = c.insights || {};
  const [stLabel, stColor] = LIVE_ST[c.status] || [c.status, 'slate'];
  const budget = c.budget ? `${Number(c.budget).toLocaleString()} AED${c.budget_type === 'daily' ? ' / يومي' : (c.budget_type === 'lifetime' ? ' / إجمالي' : '')}` : '—';
  const fmt = (n) => (n == null ? '—' : Number(n).toLocaleString());
  const dt = (s) => s ? new Date(s).toLocaleDateString('ar-EG', { year: 'numeric', month: 'short', day: 'numeric' }) : '—';
  const isActive = c.status === 'ACTIVE';

  const stat = (label, val, color) => `<div class="rounded-lg p-3 text-center border border-slate-700/40 bg-crm-surface/40">
    <div class="text-[10px] text-slate-500 mb-1">${label}</div>
    <div class="text-lg font-bold text-${color || 'slate'}-300 font-heading">${val}</div></div>`;

  const hasInsights = Object.keys(ins).length > 0;
  const insHtml = hasInsights ? `
    <div class="grid grid-cols-3 gap-2 mt-4">
      ${stat('المصروف', fmt(ins.spend) + ' AED', 'red')}
      ${stat('الليدز', fmt(ins.leads), 'emerald')}
      ${stat('تكلفة الليد', ins.cost_per_lead != null ? fmt(ins.cost_per_lead) + ' AED' : '—', 'amber')}
      ${stat('الظهور', fmt(ins.impressions), 'slate')}
      ${stat('الوصول', fmt(ins.reach), 'slate')}
      ${stat('النقرات', fmt(ins.clicks), 'cyan')}
    </div>
    <div class="text-[11px] text-slate-500 mt-2 text-center">CTR ${ins.ctr ?? '—'}% · CPC ${ins.cpc ?? '—'} AED</div>`
    : '<div class="text-[12px] text-slate-500 mt-4 text-center bg-crm-surface/40 rounded-lg p-3">لا توجد إحصائيات أداء بعد لهذه الحملة.</div>';

  const rows = [
    ['الهدف', esc(c.objective || '—')],
    ['الميزانية', budget],
    ['تاريخ الإنشاء', dt(c.created_time)],
    ['بداية', dt(c.start_time)],
    ['نهاية', dt(c.stop_time)],
    ['رقم الحملة', `<span class="font-mono text-[11px]">${esc(c.id)}</span>`],
  ];
  const adsetsHtml = (c.adsets || []).length ? `
    <div class="mt-4">
      <div class="text-xs font-bold text-slate-400 mb-2">المجموعات الإعلانية (${c.adsets.length})</div>
      <div class="grid gap-1">
        ${c.adsets.map(a => {
          const [al, ac] = LIVE_ST[a.status] || [a.status, 'slate'];
          return `<div class="flex items-center justify-between text-[12px] border border-slate-700/30 rounded-lg px-3 py-2">
            <span class="text-slate-300 truncate">${esc(a.name || '—')}</span>
            <span class="flex items-center gap-2 shrink-0">
              ${a.budget ? `<span class="text-slate-500">${Number(a.budget).toLocaleString()} AED</span>` : ''}
              <span class="px-2 py-0.5 rounded-full text-[9px] font-bold bg-${ac}-500/10 text-${ac}-400">${al}</span>
            </span></div>`;
        }).join('')}
      </div>
    </div>` : '';

  wrap.querySelector('#lad-body').innerHTML = `
    <div class="flex items-start justify-between gap-3 mb-1">
      <div class="min-w-0">
        <div class="flex items-center gap-2 mb-1">
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-${stColor}-500/10 text-${stColor}-400 border border-${stColor}-500/20">${stLabel}</span>
          ${(c.effective_status && c.effective_status !== c.status) ? `<span class="text-[10px] text-amber-400/80">(${esc(c.effective_status)})</span>` : ''}
        </div>
        <h3 class="text-lg font-bold text-slate-100 font-heading break-words">${esc(c.name || '—')}</h3>
      </div>
      <button class="text-slate-400 hover:text-slate-200 text-xl leading-none shrink-0" id="lad-close">✕</button>
    </div>
    ${insHtml}
    <div class="mt-4 grid gap-1.5">
      ${rows.map(r => `<div class="flex justify-between items-center text-[13px] border-b border-slate-700/25 py-1.5"><span class="text-slate-500">${r[0]}</span><span class="text-slate-200 text-left">${r[1]}</span></div>`).join('')}
    </div>
    ${adsetsHtml}
    <div class="flex flex-wrap gap-2 mt-5 pt-4 border-t border-slate-700/40">
      ${isActive
        ? `<button id="lad-toggle" class="flex-1 min-w-[120px] px-3 py-2 rounded-lg text-xs font-semibold bg-orange-500/10 text-orange-400 border border-orange-500/20 hover:bg-orange-500/20 cursor-pointer">⏸️ إيقاف الحملة</button>`
        : `<button id="lad-toggle" class="flex-1 min-w-[120px] px-3 py-2 rounded-lg text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 cursor-pointer">▶️ تشغيل الحملة</button>`}
      <button id="lad-dup" class="flex-1 min-w-[120px] px-3 py-2 rounded-lg text-xs font-semibold bg-crm-primary/10 text-crm-primary border border-crm-primary/20 hover:bg-crm-primary/20 cursor-pointer">📄 نسخة</button>
      <button id="lad-del" class="flex-1 min-w-[120px] px-3 py-2 rounded-lg text-xs font-semibold bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20 cursor-pointer">🗑️ حذف</button>
    </div>`;

  wrap.querySelector('#lad-close').onclick = close;
  wrap.querySelector('#lad-toggle').onclick = async () => { close(); await toggleAdLive(c.id, c.name, !isActive); };
  wrap.querySelector('#lad-dup').onclick = () => { close(); duplicateLiveAd(c.id, c.name); };
  wrap.querySelector('#lad-del').onclick = () => { close(); deleteLiveAd(c.id, c.name); };
}

async function pullFacebookLeads() {
  const btn = document.getElementById('ads-pull-leads');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ جاري السحب...'; }
  try {
    const r = await api('/api/admin/ads/pull-leads', { method: 'POST', body: { days: 30 } });
    const d = r.data || r;
    toast(`✅ اتسحب ${d.created} ليد جديد من فيسبوك${d.updated ? ` (${d.updated} كانوا موجودين)` : ''}`);
    if (typeof loadLeads === 'function' && document.querySelector('[data-view="leads"]:not(.hidden)')) loadLeads();
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '⬇️ سحب ليدز فيسبوك'; }
  }
}

async function duplicateLiveAd(campaignId, name) {
  const newName = prompt(`اسم الحملة الجديدة (نسخة من «${name}»)؟\nهتتعمل موقوفة — تراجعها وتشغّلها بنفسك.`, `${name} - نسخة`);
  if (newName === null) return;
  try {
    toast('جاري إنشاء النسخة على فيسبوك...');
    const r = await api(`/api/admin/ads/live/${campaignId}/duplicate`, { method: 'POST', body: { name: newName.trim() } });
    const d = r.data || r;
    let msg = '✅ اتعملت نسخة موقوفة';
    if (d.adsets_failed) msg += ` — ${d.adsets_copied} مجموعة نجحت و${d.adsets_failed} فشلت (راجعها في مدير الإعلانات)`;
    toast(msg);
    loadLiveAds();
  } catch (e) { toast(e.message, 'error'); }
}

async function deleteLiveAd(campaignId, name) {
  if (!confirm(`⚠️ حذف حملة «${name}» من فيسبوك نهائيًا؟\nمفيش رجوع — الحملة وإعلاناتها هتتمسح.`)) return;
  try {
    await api(`/api/admin/ads/live/${campaignId}`, { method: 'DELETE' });
    toast('تم حذف الحملة من فيسبوك');
    loadLiveAds();
  } catch (e) { toast(e.message, 'error'); }
}

function showAdForm(clear = true) {
  const form = $('#ad-form');
  form.classList.remove('hidden');
  if (clear) {
    $('#ad-edit-id').value = '';
    $('#ad-name').value = '';
    $('#ad-platform').value = 'facebook';
    $('#ad-project').value = '';
    $('#ad-budget').value = '';
    $('#ad-spent').value = '';
    $('#ad-start').value = '';
    $('#ad-end').value = '';
    $('#ad-impressions').value = '0';
    $('#ad-clicks').value = '0';
    $('#ad-platform-id').value = '';
    $('#ad-status').value = 'active';
    $('#ad-utm-source').value = '';
    $('#ad-utm-medium').value = '';
    $('#ad-utm-campaign').value = '';
    $('#ad-notes').value = '';
    form.querySelector('h3').textContent = '📢 إعلان جديد';
  }
}

async function saveAdCampaign() {
  const editId = $('#ad-edit-id').value;
  const payload = {
    name: $('#ad-name').value.trim(),
    platform: $('#ad-platform').value,
    project_id: $('#ad-project').value || null,
    budget: parseFloat($('#ad-budget').value) || 0,
    spent: parseFloat($('#ad-spent').value) || 0,
    start_date: $('#ad-start').value || null,
    end_date: $('#ad-end').value || null,
    impressions: parseInt($('#ad-impressions').value) || 0,
    clicks: parseInt($('#ad-clicks').value) || 0,
    platform_campaign_id: $('#ad-platform-id').value.trim() || null,
    status: $('#ad-status').value,
    utm_source: $('#ad-utm-source').value.trim() || null,
    utm_medium: $('#ad-utm-medium').value.trim() || null,
    utm_campaign: $('#ad-utm-campaign').value.trim() || null,
    notes: $('#ad-notes').value.trim() || null,
  };
  if (!payload.name || !payload.platform) { toast('الاسم والمنصة مطلوبين', 'error'); return; }

  try {
    if (editId) {
      await api(`/api/admin/ads/${editId}`, { method: 'PATCH', body: payload });
      toast('تم تعديل الإعلان ✅');
    } else {
      await api('/api/admin/ads', { method: 'POST', body: payload });
      toast('تم إنشاء الإعلان ✅');
    }
    $('#ad-form').classList.add('hidden');
    loadAdCampaigns();
  } catch (e) { toast(e.message, 'error'); }
}

async function editAdCampaign(id) {
  try {
    const data = await api(`/api/admin/ads/${id}`);
    const c = data.campaign;
    if (!c) return;
    $('#ad-edit-id').value = c.id;
    $('#ad-name').value = c.name || '';
    $('#ad-platform').value = c.platform || 'facebook';
    $('#ad-project').value = c.project_id || '';
    $('#ad-budget').value = c.budget || '';
    $('#ad-spent').value = c.spent || '';
    $('#ad-start').value = c.start_date || '';
    $('#ad-end').value = c.end_date || '';
    $('#ad-impressions').value = c.impressions || 0;
    $('#ad-clicks').value = c.clicks || 0;
    $('#ad-platform-id').value = c.platform_campaign_id || '';
    $('#ad-status').value = c.status || 'active';
    $('#ad-utm-source').value = c.utm_source || '';
    $('#ad-utm-medium').value = c.utm_medium || '';
    $('#ad-utm-campaign').value = c.utm_campaign || '';
    $('#ad-notes').value = c.notes || '';
    showAdForm(false);
    $('#ad-form').querySelector('h3').textContent = '📢 تعديل الإعلان';
  } catch (e) { toast(e.message, 'error'); }
}

async function deleteAdCampaign(id) {
  if (!confirm('حذف الإعلان؟ هيتم فك ارتباط الليدز المرتبطة.')) return;
  try {
    await api(`/api/admin/ads/${id}`, { method: 'DELETE' });
    toast('تم حذف الإعلان');
    selectedAdIds.delete(id);
    loadAdCampaigns();
  } catch (e) { toast(e.message, 'error'); }
}

// تشغيل/إيقاف حملة فيسبوك الحيّة (المرحلة A). تأكيد صريح قبل الصرف.
async function toggleAdLive(campaignId, name, active) {
  const msg = active
    ? `⚠️ تشغيل حملة «${name}» على فيسبوك؟\nالإعلان هيبدأ يصرف فلوس فورًا.`
    : `إيقاف حملة «${name}» على فيسبوك؟\nالإعلان هيقف عن الصرف.`;
  if (!confirm(msg)) return;
  try {
    await api('/api/admin/ads/' + campaignId + '/status', { method: 'POST', body: { active } });
    toast(active ? '▶️ تم تشغيل الحملة على فيسبوك' : '⏸️ تم إيقاف الحملة على فيسبوك');
    loadAdCampaigns();
    if (document.getElementById('ads-live-list')) loadLiveAds();
  } catch (err) { toast(err.message, 'error'); }
}

async function updateAdStats(id) {
  const impressions = await uiPrompt('عدد المشاهدات (Impressions):', '');
  if (impressions === null) return;
  const clicks = await uiPrompt('عدد الضغطات (Clicks):', '');
  if (clicks === null) return;
  const spent = await uiPrompt('المصروف (Spent):', '');
  if (spent === null) return;

  const body = {};
  if (impressions) body.impressions = parseInt(impressions);
  if (clicks) body.clicks = parseInt(clicks);
  if (spent) body.spent = parseFloat(spent);

  if (!Object.keys(body).length) return;
  try {
    await api(`/api/admin/ads/${id}/update-stats`, { method: 'POST', body });
    toast('تم تحديث الإحصائيات ✅');
    loadAdCampaigns();
  } catch (e) { toast(e.message, 'error'); }
}

async function showAdsDashboard() {
  const dash = $('#ads-dashboard');
  dash.classList.toggle('hidden');
  if (!dash.classList.contains('hidden')) {
    try {
      const d = await api('/api/admin/ads/dashboard');
      $('#ad-total-camps').textContent = d.total_campaigns;
      $('#ad-total-spent').textContent = parseFloat(d.total_spent || 0).toLocaleString() + ' ' + 'AED';
      $('#ad-total-leads').textContent = d.total_leads;
      $('#ad-cpl').textContent = d.cpl ? d.cpl.toLocaleString() : '—';
      $('#ad-conv-rate').textContent = d.conversion_rate + '%';

      // حسب المنصة
      const bp = d.by_platform || {};
      $('#ads-by-platform').innerHTML = Object.keys(bp).length
        ? Object.entries(bp).map(([p, v]) =>
          `<div class="flex items-center justify-between py-1.5 border-b border-slate-700/20">
            <div class="flex items-center gap-2"><span>${PLATFORM_ICONS[p]||'📢'}</span><span class="text-sm text-slate-300">${PLATFORM_LABELS[p]||p}</span></div>
            <div class="flex gap-4 text-xs">
              <span class="text-slate-400">${v.count} حملة</span>
              <span class="text-red-400">${parseFloat(v.spent||0).toLocaleString()} AED</span>
              <span class="text-emerald-400">${v.clicks||0} click</span>
            </div>
          </div>`).join('')
        : '<div class="text-sm text-slate-500 text-center py-4">لا توجد بيانات</div>';

      // حسب الحالة
      const bs = d.by_status || {};
      $('#ads-by-status').innerHTML = Object.keys(bs).length
        ? Object.entries(bs).map(([s, cnt]) => {
          const col = AD_STATUS_COLORS[s] || 'slate';
          return `<div class="flex items-center justify-between py-1.5 border-b border-slate-700/20">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-${col}-500/10 text-${col}-400">${AD_STATUS_LABELS[s]||s}</span>
            <span class="font-bold text-sm text-slate-300">${cnt}</span>
          </div>`;
        }).join('')
        : '<div class="text-sm text-slate-500 text-center py-4">لا توجد بيانات</div>';
    } catch (e) { toast(e.message, 'error'); }
  }
}

// ============================================================
// WEBHOOK MANAGEMENT
// ============================================================
let whAutoAssign = false;

async function showWebhookModal(campaignId, campaignName) {
  $('#wh-campaign-id').value = campaignId;
  $('#wh-campaign-name').textContent = campaignName;
  const baseUrl = window.location.origin;
  $('#wh-fb-url').textContent = baseUrl + '/webhook/facebook';

  // تحميل بيانات الويب هوك
  try {
    const data = await api(`/api/admin/ads/${campaignId}/webhook`);
    const info = data.data || data;
    const key = info.webhook_key || '';
    const url = key
      ? `${baseUrl}/webhook/lead/${campaignId}?key=${key}`
      : 'اضغط "توليد المفتاح" أولاً';
    $('#wh-url').value = url;
    $('#wh-fb-page').value = info.facebook_page_id || '';
    $('#wh-fb-form').value = info.facebook_form_id || '';
    whAutoAssign = !!info.auto_assign;
    updateAutoAssignBtn();
    const cnt = info.webhook_leads_count || 0;
    $('#wh-leads-count').textContent = cnt ? `(${cnt} ليد من الويب هوك)` : '';
  } catch {
    $('#wh-url').value = 'خطأ في التحميل';
  }

  $('#webhook-modal').classList.remove('hidden');
}

function updateAutoAssignBtn() {
  const btn = $('#wh-auto-assign-btn');
  if (whAutoAssign) {
    btn.textContent = '✅ مفعل';
    btn.className = 'px-4 py-1.5 rounded-full text-xs font-bold cursor-pointer border transition-colors bg-emerald-500/10 text-emerald-400 border-emerald-500/30';
  } else {
    btn.textContent = '❌ معطل';
    btn.className = 'px-4 py-1.5 rounded-full text-xs font-bold cursor-pointer border transition-colors bg-slate-700/30 text-slate-500 border-slate-700/40';
  }
}

function toggleAutoAssign() {
  whAutoAssign = !whAutoAssign;
  updateAutoAssignBtn();
}

async function generateWebhookKey() {
  const id = $('#wh-campaign-id').value;
  if (!confirm('توليد مفتاح جديد؟ المفتاح القديم هيبطل يشتغل.')) return;
  try {
    const data = await api(`/api/admin/ads/${id}/webhook`, { method: 'POST' });
    const info = data.data || data;
    $('#wh-url').value = info.webhook_url || '';
    toast('تم توليد مفتاح الويب هوك ✅');
  } catch (e) { toast(e.message, 'error'); }
}

function copyWebhookUrl() {
  const url = $('#wh-url').value;
  if (!url || url.includes('أولاً')) { toast('ولّد المفتاح الأول', 'error'); return; }
  navigator.clipboard.writeText(url).then(() => toast('تم نسخ الرابط ✅'));
}

async function saveWebhookSettings() {
  const id = $('#wh-campaign-id').value;
  const payload = {
    facebook_page_id: $('#wh-fb-page').value.trim() || null,
    facebook_form_id: $('#wh-fb-form').value.trim() || null,
    auto_assign: whAutoAssign,
  };
  try {
    await api(`/api/admin/ads/${id}/webhook`, { method: 'PATCH', body: payload });
    toast('تم حفظ إعدادات الويب هوك ✅');
    $('#webhook-modal').classList.add('hidden');
  } catch (e) { toast(e.message, 'error'); }
}

// ============================================================
// AI REPORT
// ============================================================
// اسم الفترة للعنوان — "الأسبوعي" غلط لو المستخدم اختار آخر ٢٤ ساعة
const _AI_PERIOD_LABEL = {
  '1': 'اليومي', '3': 'لآخر ٣ أيام', '7': 'الأسبوعي',
  '14': 'لآخر أسبوعين', '30': 'الشهري',
};

async function generateAIReport() {
  const days = document.getElementById('ai-report-days').value;
  const _t = document.getElementById('ai-report-title');
  if (_t) _t.textContent = '🤖 تقرير AI ' + (_AI_PERIOD_LABEL[days] || `لآخر ${days} يوم`);
  const loading = document.getElementById('ai-report-loading');
  const content = document.getElementById('ai-report-content');
  loading.classList.remove('hidden');
  content.innerHTML = '';
  try {
    const res = await api(`/api/admin/reports/weekly?days=${days}`);
    // ⚠️ `api()` بترجّع `body.data ?? body` — يعني بتفك التغليف خلاص.
    // الكود كان بيفك تغليف تاني (`res.data`) فالنتيجة undefined ثم
    // «Cannot read properties of undefined (reading 'stats')». الباج
    // ده كان مستنّي أول مرة حد يدوس على «توليد التقرير».
    // `?? res` بيشيل الاعتماد على الشكل — بيشتغل مع الاتنين.
    const d = res?.data ?? res ?? {};
    const s = d.stats || {};
    loading.classList.add('hidden');
    content.innerHTML = `
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div class="card rounded-xl p-4 text-center"><div class="text-2xl font-bold text-crm-primary font-heading">${s.total_actions ?? 0}</div><div class="text-xs text-slate-500 mt-1">إجمالي الإجراءات</div></div>
        <div class="card rounded-xl p-4 text-center"><div class="text-2xl font-bold text-crm-success font-heading">${(s.total_xp_awarded ?? 0).toLocaleString()}</div><div class="text-xs text-slate-500 mt-1">XP تم منحه</div></div>
        <div class="card rounded-xl p-4 text-center"><div class="text-2xl font-bold text-amber-400 font-heading">${s.action_breakdown?.deal_closed||0}</div><div class="text-xs text-slate-500 mt-1">صفقة مغلقة</div></div>
        <div class="card rounded-xl p-4 text-center"><div class="text-2xl font-bold text-purple-400 font-heading">${s.action_breakdown?.whatsapp_sent||0}</div><div class="text-xs text-slate-500 mt-1">رسالة واتساب</div></div>
      </div>
      ${s.top_performers?.length ? `
      <div class="card rounded-xl p-5 mb-6">
        <h3 class="font-bold text-crm-primary mb-4 font-heading">🏆 أفضل ${s.top_performers.length} موظفين</h3>
        <div class="space-y-2">${s.top_performers.map((p,i) => `
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="text-lg">${['🥇','🥈','🥉','4️⃣','5️⃣'][i]||'•'}</span>
              <span class="text-sm text-slate-200">${esc(p.name||'—')}</span>
            </div>
            <span class="font-bold text-crm-primary text-sm">${(p.xp ?? 0).toLocaleString()} XP</span>
          </div>`).join('')}
        </div>
      </div>` : ''}
      ${d.ai_report ? `
      <div class="card rounded-xl p-5 border border-purple-500/20">
        <div class="flex items-center gap-2 mb-3"><span class="text-xl">🤖</span><h3 class="font-bold text-purple-400 font-heading">تحليل الـ AI</h3></div>
        <p class="text-sm text-slate-300 leading-relaxed whitespace-pre-line">${esc(d.ai_report)}</p>
        <div class="text-[10px] text-slate-600 mt-3">تم التوليد: ${d.generated_at ? new Date(d.generated_at).toLocaleString(LOC()) : '—'}</div>
      </div>` : '<div class="card rounded-xl p-4 text-slate-500 text-sm text-center">لا يوجد AI API Key — الـ fallback text فقط</div>'}`;
  } catch (e) {
    loading.classList.add('hidden');
    content.innerHTML = `<div class="text-crm-danger text-sm text-center py-8">${esc(e.message)}</div>`;
  }
}

// ============================================================
// MACHINE LEARNING LEAD SCORING SYSTEM (V4)
// ============================================================
// ============================================================
// شات الوكيل (صائب)
// ============================================================
// صائب بيشتغل بهوية اللي بيكلّمه — المسارات محميّة بنفس الديكوريترز،
// فالمندوب يشوف حركاته هو بس والأونر يشوف كل حاجة. مفيش صلاحيات
// خاصة للوكيل: لو كان عنده، أي حد يكلّمه كان بقى قادر على كل حاجة.

function _agentBubble(who, html, tone) {
  const mine = who === 'me';
  const bg = mine ? 'background:var(--color-primary-soft)'
                  : 'background:var(--color-surface)';
  const border = tone === 'urgent' ? 'border:1px solid rgba(239,68,68,.35)' : '';
  return `<div class="flex ${mine ? 'justify-end' : 'justify-start'}">
    <div class="rounded-xl px-3 py-2 text-sm leading-relaxed"
         style="max-width:85%;${bg};${border}">${html}</div>
  </div>`;
}

// تحويل مبسّط لـ**عريض** و\n — النص كله متغلّف بـesc() قبل كده
function _agentFmt(text) {
  return esc(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong class="text-crm-primary">$1</strong>')
    .replace(/\n/g, '<br>');
}

function _renderSuggestions(list) {
  if (!list || !list.length) return '';
  return list.map(s => {
    if (!s.action) return '';
    const urgent = s.urgency === 'عالية';
    return `<div class="card rounded-lg p-3 mt-2" style="${urgent ? 'border:1px solid rgba(239,68,68,.35)' : ''}">
      <div class="text-sm text-slate-300 mb-2">${_agentFmt(s.text)}</div>
      <button ${__on('click', function (event) { agentAct((esc(s.key)), this) })}
              class="text-xs font-bold px-3 py-1.5 rounded-lg cursor-pointer
                     ${urgent ? 'bg-red-500/20 text-red-300' : 'bg-crm-primary/20 text-crm-primary'}">
        ${esc(s.action)}
      </button>
    </div>`;
  }).join('');
}

function _agentSay(html, tone) {
  const box = document.getElementById('agent-messages');
  if (!box) return;
  box.insertAdjacentHTML('beforeend', _agentBubble('omar', html, tone));
  box.scrollTop = box.scrollHeight;
}

async function loadAgentChat() {
  const box = document.getElementById('agent-messages');
  if (!box) return;
  box.innerHTML = '<div class="text-slate-500 text-sm text-center py-6">🧠 صائب بيجهّز نفسه…</div>';
  // السياق بيتصفّر مع كل فتح للشاشة — محادثة إمبارح مالهاش لازمة
  // النهاردة، وسحبها في البرومبت تكلفة بلا فايدة.
  _agentHistory = [];
  try {
    const d = await api('/api/agent/briefing');
    const b = d?.data ?? d ?? {};
    box.innerHTML = '';
    _agentSay(_agentFmt(b.opener || 'أهلاً 👋') + _renderSuggestions(b.suggestions));

    const sub = document.getElementById('agent-sub');
    if (sub) sub.textContent = b.has_llm
      ? 'وكيل الصائب · موديل لغوي متاح'
      : 'وكيل الصائب · شغّال بقواعد ثابتة (مفيش موديل لغوي)';

    const q = document.getElementById('agent-quick');
    if (q) q.innerHTML = (b.quick_questions || []).map(t =>
      `<button ${__on('click', () => { sendToAgent((jsArg(t))) })}
        class="text-xs px-3 py-1.5 rounded-full bg-crm-surface border border-slate-700/40 text-slate-300 hover:border-crm-primary/40 cursor-pointer">${esc(t)}</button>`
    ).join('');
  } catch (e) {
    box.innerHTML = `<div class="text-crm-danger text-sm text-center py-6">${esc(e.message)}</div>`;
  }
  loadAgentFeed();
}

// ═══════════════════════════════════════════════════════════
//  سياق المحادثة
// ═══════════════════════════════════════════════════════════
//  من غيره كل سؤال بيبتدي من الصفر: تسأل «كام ليد؟» وبعدها
//  «وكام واحد ملوش صاحب؟» فيرد كإنه سمعها لأول مرة.
//  محدود بآخر ٨ رسايل — السيرفر بياخد آخر ٦ منهم، والباقي هنا
//  عشان لو المستخدم عمل تحديث مايفقدش السياق كله فجأة.
let _agentHistory = [];
const _AGENT_HISTORY_MAX = 8;

// ═══════════════════════════════════════════════════════════
//  الاقتراحات المحتاجة موافقة
// ═══════════════════════════════════════════════════════════
//  ⚠️ صائب **مابينفّذش** أفعال بيغيّر بيها بيانات. بيرجّع اقتراح
//  والزرار ده هو اللي بينفّذ — عن طريق `/api/agent/act` اللي
//  عليه check_role وaudit_log. الفعل بيتسجّل باسم اللي دوس.
function _renderConfirmations(list) {
  if (!list || !list.length) return '';
  return list.map(c => `
    <div class="card rounded-lg p-3 mt-2"
         style="border:1px solid rgba(37,99,235,.35)">
      <div class="text-sm font-bold text-crm-primary mb-1">${esc(c.title || 'إجراء')}</div>
      ${c.detail ? `<div class="text-xs text-slate-300 mb-1">${esc(c.detail)}</div>` : ''}
      ${c.impact ? `<div class="text-[11px] text-amber-300/90 mb-2">⚠️ ${esc(c.impact)}</div>` : ''}
      <button ${__on('click', function (event) { agentAct((jsArg(c.key)), this) })}
              class="text-xs font-bold px-3 py-1.5 rounded-lg cursor-pointer
                     bg-crm-primary/20 text-crm-primary hover:bg-crm-primary/30">
        نفّذ
      </button>
    </div>`).join('');
}

// شفافية: تعرف الرقم جه منين بدل ما تصدّق على عماك
function _renderToolsUsed(list) {
  if (!list || !list.length) return '';
  const names = {
    leads_overview: 'أرقام الليدز', search_leads: 'بحث الليدز',
    stale_leads: 'الليدز الخاملة', team_performance: 'أداء الفريق',
    attendance_today: 'حضور النهاردة', revenue_summary: 'الإيرادات',
    unanswered_customers: 'عملاء مستنيين', system_health: 'حالة النظام',
  };
  const shown = [...new Set(list.map(t => names[t.name] || t.name))];
  return `<div class="text-[10px] text-slate-500 mt-2">📊 قرا: ${esc(shown.join(' · '))}</div>`;
}

function _agentThinking(on) {
  const box = document.getElementById('agent-messages');
  if (!box) return;
  const old = document.getElementById('agent-typing');
  if (old) old.remove();
  if (!on) return;
  // نداء الأدوات بياخد ثواني — من غير المؤشر ده المستخدم مش عارف
  // لو الطلب ماشي ولا اتعلّق
  box.insertAdjacentHTML('beforeend',
    `<div id="agent-typing" class="flex justify-start">
       <div class="rounded-xl px-3 py-2 text-sm text-slate-400"
            style="background:var(--bg-card)">صائب بيراجع البيانات…</div>
     </div>`);
  box.scrollTop = box.scrollHeight;
}

async function sendToAgent(preset) {
  const input = document.getElementById('agent-input');
  const msg = (preset ?? input?.value ?? '').trim();
  if (!msg) return;
  if (input && !preset) input.value = '';

  const box = document.getElementById('agent-messages');
  box.insertAdjacentHTML('beforeend', _agentBubble('me', esc(msg)));
  box.scrollTop = box.scrollHeight;
  _agentThinking(true);

  try {
    // المسار الذكي: الموديل بينده أدوات حقيقية ويرد من بيانات فعلية
    const d = await api('/api/agent/ask', {
      method: 'POST',
      body: { message: msg, history: _agentHistory },
    });
    const r = d?.data ?? d ?? {};
    _agentThinking(false);
    _agentSay(_agentFmt(r.reply || '…')
              + _renderConfirmations(r.confirmations)
              + _renderToolsUsed(r.tools_used));

    _agentHistory.push({ role: 'user', content: msg });
    _agentHistory.push({ role: 'assistant', content: r.reply || '' });
    if (_agentHistory.length > _AGENT_HISTORY_MAX) {
      _agentHistory = _agentHistory.slice(-_AGENT_HISTORY_MAX);
    }
  } catch (e) {
    _agentThinking(false);
    // المسار الذكي للأدمن والمدير بس. المندوب بياخد 403 — بنرجع
    // للمسار القديم بدل ما نوريه رسالة رفض على سؤال عادي.
    const denied = /403|صلاح|مصرّح/.test(e.message || '');
    if (denied) {
      try {
        const d2 = await api('/api/agent/chat',
                             { method: 'POST', body: { message: msg } });
        const r2 = d2?.data ?? d2 ?? {};
        _agentSay(_agentFmt(r2.reply || '…') + _renderSuggestions(r2.suggestions));
        return;
      } catch (e2) {
        _agentSay(`<span class="text-crm-danger">${esc(e2.message)}</span>`);
        return;
      }
    }
    _agentSay(`<span class="text-crm-danger">${esc(e.message)}</span>`);
  }
}

async function agentAct(key, btn) {
  if (btn) { btn.disabled = true; btn.textContent = 'بنفّذ…'; }
  try {
    const d = await api('/api/agent/act', { method: 'POST', body: { key } });
    const r = d?.data ?? d ?? {};
    _agentSay(_agentFmt('✅ ' + (r.message || 'تم')));
    if (r.inactive?.length) {
      _agentSay(_agentFmt(r.inactive.map(x =>
        `• ${x.name || '—'} — ${x.open_leads} ليد مفتوح وصفر حركة`).join('\n')));
    }
    if (btn) btn.textContent = 'اتعمل ✓';
    loadAgentFeed();
  } catch (e) {
    _agentSay(`<span class="text-crm-danger">مانفّذش: ${esc(e.message)}</span>`);
    if (btn) { btn.disabled = false; btn.textContent = 'جرّب تاني'; }
  }
}

async function loadAgentFeed() {
  const box = document.getElementById('agent-feed');
  if (!box) return;
  try {
    const d = await api('/api/agent/feed?limit=40');
    const rows = (d?.data ?? d ?? {}).feed || [];
    box.innerHTML = rows.length ? rows.map(f => `
      <div class="pb-2 border-b border-slate-800/60 last:border-0">
        <div class="text-slate-300">${esc(f.text)}</div>
        <div class="text-[10px] text-slate-600 mt-0.5">${f.at ? new Date(f.at).toLocaleString(LOC()) : ''}</div>
      </div>`).join('')
      : '<div class="text-slate-500 text-center py-6">مفيش حركة لسه.</div>';
  } catch (e) {
    box.innerHTML = `<div class="text-crm-danger text-xs">${esc(e.message)}</div>`;
  }
}

async function loadAIReportTab() {
  const content = document.getElementById('ai-report-content');
  if (content) {
    content.innerHTML = `<div class="card p-6 text-slate-500 text-sm text-center py-12">اضغط "توليد التقرير" لتحليل أداء الفريق بالـ AI 🚀</div>`;
  }
  if (window.applyI18n) window.applyI18n();
  await loadMLModelStatus();
}

async function loadMLModelStatus() {
  const statusBadge = document.getElementById('ml-status-badge');
  if (!statusBadge) return;
  // `/api/admin/ml/status` أدمن بس. المدير بيشوف تبويب «تقرير AI»
  // فبتتنده وترجّع 403. نخفي شارة حالة الموديل للمدير بدل ما نبعت
  // طلب مرفوض. (تدريب/حالة الموديل قرار أدمن.)
  const _r = currentRoleRaw();
  if (_r !== 'admin' && _r !== 'owner') { statusBadge.classList.add('hidden'); return; }
  try {
    const data = await api('/api/admin/ml/status');
    if (data && data.trained_at) {
      statusBadge.textContent = window.t ? window.t('ml_status_trained') : 'نشِط ويعمل ✅';
      statusBadge.className = 'font-bold text-crm-success';
      const dt = new Date(data.trained_at);
      document.getElementById('ml-trained-at').textContent = dt.toLocaleString(window.getLang() === 'ar' ? LOC() : 'en-US');
      document.getElementById('ml-samples').textContent = (data.samples || 0) + ' ' + (window.getLang() === 'ar' ? 'عميل' : 'leads');
      document.getElementById('ml-accuracy').textContent = ((data.accuracy || 0) * 100).toFixed(1) + '%';
      document.getElementById('ml-precision').textContent = ((data.precision || 0) * 100).toFixed(1) + '%';
      document.getElementById('ml-recall').textContent = ((data.recall || 0) * 100).toFixed(1) + '%';
      document.getElementById('ml-f1-score').textContent = ((data.f1_score || 0) * 100).toFixed(1) + '%';
      renderFeatureWeights(data.feature_keys || [], data.weights || []);
    } else {
      statusBadge.textContent = window.t ? window.t('ml_status_not_trained') : 'الموديل لم يدرب بعد';
      statusBadge.className = 'font-bold text-slate-500';
      document.getElementById('ml-trained-at').textContent = '-';
      document.getElementById('ml-samples').textContent = '0';
      document.getElementById('ml-accuracy').textContent = '-';
      document.getElementById('ml-precision').textContent = '-';
      document.getElementById('ml-recall').textContent = '-';
      document.getElementById('ml-f1-score').textContent = '-';
      document.getElementById('ml-features-list').innerHTML = `<div class="text-slate-600 text-[11px] text-center py-4">لا توجد بيانات</div>`;
    }
    if (window.applyI18n) window.applyI18n();
  } catch (err) {
    statusBadge.textContent = 'خطأ في الاتصال';
    statusBadge.className = 'font-bold text-crm-danger';
    console.error('Error fetching ML status:', err);
  }
}

function renderFeatureWeights(keys, weights) {
  const container = document.getElementById('ml-features-list');
  if (!container) return;
  if (!keys.length || !weights.length) {
    container.innerHTML = `<div class="text-slate-600 text-[11px] text-center py-4">لا توجد بيانات</div>`;
    return;
  }
  const featureLabels = {
    contact_count: { ar: 'عدد مرات التواصل', en: 'Contact Count' },
    days_since_created: { ar: 'عمر العميل (بالأيام)', en: 'Lead Age (Days)' },
    inbound_messages_count: { ar: 'الرسائل الواردة', en: 'Inbound Messages' },
    outbound_messages_count: { ar: 'الرسائل المرسلة', en: 'Outbound Messages' },
    project_present: { ar: 'تعيين حملة/مشروع', en: 'Campaign Assigned' },
    phone_present: { ar: 'وجود رقم الهاتف', en: 'Phone Present' },
    email_present: { ar: 'وجود البريد الإلكتروني', en: 'Email Present' },
    source_present: { ar: 'وجود مصدر العميل', en: 'Source Present' }
  };
  const currentLang = window.getLang ? window.getLang() : 'ar';
  const items = keys.map((key, i) => ({
    key,
    label: (featureLabels[key] && featureLabels[key][currentLang]) || key,
    weight: weights[i] || 0.0
  })).sort((a, b) => Math.abs(b.weight) - Math.abs(a.weight));
  const maxAbsWeight = Math.max(...items.map(item => Math.abs(item.weight)), 1.0);
  container.innerHTML = items.map(item => {
    const absW = Math.abs(item.weight);
    const pct = Math.min(100, (absW / maxAbsWeight) * 100);
    const isPositive = item.weight >= 0;
    const barColor = isPositive ? 'bg-emerald-500' : 'bg-red-500';
    const sign = isPositive ? '+' : '';
    return `
      <div class="space-y-1">
        <div class="flex justify-between text-[10px]">
          <span class="text-slate-400 font-medium">${item.label}</span>
          <span class="${isPositive ? 'text-emerald-400' : 'text-red-400'} font-mono font-bold">${sign}${item.weight.toFixed(3)}</span>
        </div>
        <div class="h-1.5 bg-slate-800/60 rounded-full overflow-hidden border border-slate-800">
          <div class="h-full ${barColor} rounded-full transition-all duration-550" style="width: ${pct}%"></div>
        </div>
      </div>`;
  }).join('');
}

async function trainMLModelUI() {
  const btn = document.getElementById('ml-train-btn');
  const btnText = document.getElementById('ml-train-btn-text');
  const statusBadge = document.getElementById('ml-status-badge');
  if (!btn || !btnText || !statusBadge) return;
  btn.disabled = true;
  btnText.textContent = window.t ? window.t('ml_status_training') : 'جاري التدريب... ⏳';
  statusBadge.textContent = window.t ? window.t('ml_status_training') : 'جاري التدريب... ⏳';
  statusBadge.className = 'font-bold text-amber-400';
  try {
    await api('/api/admin/ml/train', { method: 'POST', body: { epochs: 1000, lr: 0.05 } });
    toast(window.t ? window.t('ml_training_success') : 'تم تدريب الموديل بنجاح ✅');
    await loadMLModelStatus();
  } catch (err) {
    toast((window.t ? window.t('ml_training_failed') : 'فشل التدريب: ') + err.message, 'error');
    await loadMLModelStatus();
  } finally {
    btn.disabled = false;
    btnText.textContent = window.t ? window.t('ml_train_btn') : 'إعادة تدريب الموديل';
  }
}

// ============================================================
// SOLUTIONS DASHBOARDS (Phase 4) — 6 role-based views
// Each pulls from existing endpoints and renders KPI cards + widgets
// ============================================================

function _kpiHtml(items) {
  return items.map(k => `
    <div class="kpi-card">
      <div class="kpi-label">${k.label}</div>
      <div class="kpi-value" style="color: ${k.color || 'var(--color-primary)'}; ${k.size ? 'font-size: var(--fs-3xl);' : ''}">${k.value}</div>
      ${k.sub ? `<div style="font-size: var(--fs-xs); color: var(--color-text-muted);">${k.sub}</div>` : ''}
    </div>`).join('');
}

function _emptyMsg(msg) {
  return `<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">${msg || 'لا توجد بيانات'}</div>`;
}

const SOL_LOADERS = {
  management: 'loadSolManagement', sales: 'loadSolSales', marketing: 'loadSolMarketing',
  admin: 'loadSolAdmin', accounts: 'loadSolAccounts', it: 'loadSolIT',
};
function selectSolTab(key) {
  document.querySelectorAll('.sol-panel').forEach(p => {
    p.style.display = (p.dataset.sol === key) ? 'block' : 'none';
  });
  document.querySelectorAll('[data-soltab]').forEach(t => t.classList.toggle('active', t.dataset.soltab === key));
  const fn = window[SOL_LOADERS[key]];
  if (typeof fn === 'function') fn();
}
function loadSolutionsPage() {
  selectSolTab(window._solDefaultTab || 'management');
  window._solDefaultTab = null;
}

async function loadSolManagement() {
  try {
    const data = await api('/api/admin/dashboard/stats');
    const pipeline = (data.pipeline || []).reduce((acc, r) => { acc[r.status] = r.count; return acc; }, {});
    const total = Object.values(pipeline).reduce((a, b) => a + b, 0);
    const won = pipeline.closed_won || 0;
    const conv = total > 0 ? Math.round(won / total * 100) : 0;
    const hunters = data.leaderboard_mini || [];

    $('#solm-kpis').innerHTML = _kpiHtml([
      { label: 'إجمالي الليدز', value: total.toLocaleString(), color: 'var(--color-primary)', sub: 'كل المراحل' },
      { label: 'صفقات مغلقة', value: won.toLocaleString(), color: 'var(--color-success)', sub: '🏆 ناجحة' },
      { label: 'معدل التحويل', value: conv + '%', color: 'var(--color-accent)', sub: 'من إجمالي الليدز' },
      { label: 'فريق نشط', value: (data.team_active ?? hunters.length).toLocaleString(), color: 'var(--color-warning)', sub: 'مندوب مبيعات نشط' },
    ]);

    $('#solm-top').innerHTML = hunters.length
      ? hunters.slice(0, 5).map((h, i) => `
        <div style="display:flex; align-items:center; justify-content:space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
          <div style="display:flex; align-items:center; gap: var(--space-3);">
            <div style="font-size: var(--fs-xl);">${['🥇','🥈','🥉'][i] || '🎖'}</div>
            <div>
              <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(h.full_name)}</div>
              <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">Level ${h.level} · ${h.total_deals || 0} صفقة</div>
            </div>
          </div>
          <div style="color: var(--color-primary); font-weight: var(--fw-bold); font-size: var(--fs-sm);">${(h.total_xp||0).toLocaleString()} XP</div>
        </div>`).join('')
      : _emptyMsg('لا يوجد ترتيب بعد');

    const statuses = ['new', 'contacted', 'interested', 'meeting_set', 'negotiation', 'closed_won', 'closed_lost'];
    const max = Math.max(1, ...statuses.map(s => pipeline[s] || 0));
    $('#solm-pipeline').innerHTML = statuses.map(s => {
      const cnt = pipeline[s] || 0;
      const pct = Math.max(3, cnt / max * 100);
      return `
      <div style="display:flex; align-items:center; gap: var(--space-3);">
        <div style="width: 80px; font-size: var(--fs-xs); color: var(--color-text-muted);">${STATUS_LABELS[s] || s}</div>
        <div style="flex: 1; height: 24px; background: var(--color-surface); border-radius: var(--radius-sm); overflow: hidden; position: relative;">
          <div style="height: 100%; width: ${pct}%; background: var(--color-primary-soft); border-inline-end: 2px solid var(--color-primary); border-radius: var(--radius-sm);"></div>
          <span style="position: absolute; inset: 0; display:flex; align-items:center; justify-content:center; font-size: var(--fs-xs); font-weight: var(--fw-bold); color: var(--color-text);">${cnt}</span>
        </div>
      </div>`;
    }).join('');
  } catch (e) {
    $('#solm-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

async function loadSolSales() {
  try {
    const data = await api('/api/admin/dashboard/stats');
    const pipeline = (data.pipeline || []).reduce((acc, r) => { acc[r.status] = r.count; return acc; }, {});
    $('#sols-kpis').innerHTML = _kpiHtml([
      { label: 'ليدز نشطة', value: ((pipeline.new||0) + (pipeline.contacted||0) + (pipeline.interested||0)).toLocaleString(), color: 'var(--color-primary)', sub: 'في انتظار التواصل' },
      { label: 'تفاوض', value: (pipeline.negotiation || 0), color: 'var(--color-warning)', sub: 'في طريقها للإغلاق' },
      { label: 'اجتماعات', value: (pipeline.meeting_set || 0), color: 'var(--color-info)', sub: 'محددة' },
      { label: 'مغلقة', value: (pipeline.closed_won || 0), color: 'var(--color-success)', sub: '🏆 صفقات ناجحة' },
    ]);
    const r = await api('/api/leads?per_page=10&status=interested');
    const leads = r.leads || [];
    $('#sols-active').innerHTML = leads.length
      ? leads.map(l => `
        <div ${__on('click', () => { openLeadDetail((l.id)) })} style="cursor:pointer; display:flex; align-items:center; justify-content:space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
          <div>
            <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(l.name || '—')}</div>
            <div style="font-size: var(--fs-xs); color: var(--color-text-muted); font-family: var(--font-mono);">${esc(l.phone || '—')}</div>
          </div>
          <span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status}</span>
        </div>`).join('')
      : _emptyMsg('لا توجد ليدز مهتمة حالياً');

    // Meetings — use leads with status=meeting_set
    const m = await api('/api/leads?per_page=10&status=meeting_set');
    const meetings = m.leads || [];
    $('#sols-meetings').innerHTML = meetings.length
      ? meetings.map(l => `
        <div ${__on('click', () => { openLeadDetail((l.id)) })} style="cursor:pointer; display:flex; align-items:center; gap: var(--space-3); padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
          <div style="font-size: var(--fs-xl);">📅</div>
          <div style="flex: 1;">
            <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(l.name || '—')}</div>
            <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">${esc(l.phone || '—')} · ${esc(l.projects?.name || '')}</div>
          </div>
        </div>`).join('')
      : _emptyMsg('لا توجد اجتماعات محددة');
  } catch (e) {
    $('#sols-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

async function loadSolMarketing() {
  try {
    const data = await api('/api/admin/dashboard/stats');
    const campaigns = data.campaigns || [];
    const totalLeads = campaigns.reduce((a, c) => a + (c.total || 0), 0);
    const totalWon = campaigns.reduce((a, c) => a + (c.won || 0), 0);
    const convRate = totalLeads > 0 ? Math.round(totalWon / totalLeads * 100) : 0;
    $('#solmk-kpis').innerHTML = _kpiHtml([
      { label: 'حملات نشطة', value: campaigns.length, color: 'var(--color-primary)', sub: 'تستقبل ليدز' },
      { label: 'ليدز هذا الشهر', value: totalLeads.toLocaleString(), color: 'var(--color-accent)', sub: 'من كل الحملات' },
      { label: 'معدل التحويل', value: convRate + '%', color: 'var(--color-success)', sub: 'ليد → صفقة' },
      { label: 'صفقات', value: totalWon.toLocaleString(), color: 'var(--color-warning)', sub: '🏆 من الحملات' },
    ]);
    // Chart
    if (campaigns.length && window.Chart) {
      const ctx = document.getElementById('solmk-chart');
      if (window._solmkChart) window._solmkChart.destroy();
      window._solmkChart = new Chart(ctx, {
        type: 'bar',
        data: { labels: campaigns.map(c => c.name),
          datasets: [
            { label: 'إجمالي', data: campaigns.map(c => c.total), backgroundColor: 'rgba(212,168,71,0.5)', borderColor: '#D4A847', borderWidth: 1 },
            { label: 'صفقات', data: campaigns.map(c => c.won), backgroundColor: 'rgba(34,197,94,0.5)', borderColor: '#22c55e', borderWidth: 1 },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false,
          plugins: { legend: { labels: { color: 'rgba(212,168,71,0.7)', font: { size: 11 } } } },
          scales: { x: { ticks: { color: 'rgba(212,168,71,0.4)', font: { size: 10 } }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: 'rgba(212,168,71,0.4)', precision: 0 }, grid: { color: 'rgba(212,168,71,0.06)' } } },
        },
      });
    }
    $('#solmk-list').innerHTML = campaigns.length
      ? campaigns.map(c => `
        <div style="display:flex; align-items:center; justify-content:space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
          <div>
            <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(c.name)}</div>
            <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">${c.total || 0} ليد · ${c.won || 0} صفقة</div>
          </div>
          <span class="badge badge-primary">${c.total > 0 ? Math.round((c.won||0) / c.total * 100) : 0}% تحويل</span>
        </div>`).join('')
      : _emptyMsg('لا توجد حملات بعد');
  } catch (e) {
    $('#solmk-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

async function loadSolAdmin() {
  try {
    const data = await api('/api/manager/dashboard');
    const members = data.members || [];
    const byRole = members.reduce((acc, m) => { acc[m.role || 'sales_agent'] = (acc[m.role || 'sales_agent'] || 0) + 1; return acc; }, {});
    $('#sola-kpis').innerHTML = _kpiHtml([
      { label: 'إجمالي المستخدمين', value: members.length, color: 'var(--color-primary)', sub: 'مفعّلين' },
      { label: 'أدمن', value: byRole.admin || 0, color: 'var(--color-danger)', sub: 'صلاحيات كاملة' },
      { label: 'مدراء', value: byRole.manager || 0, color: 'var(--color-warning)', sub: 'يديرون فرق' },
      { label: 'سيلز', value: byRole.sales_agent || 0, color: 'var(--color-success)', sub: 'يديرون ليدز' },
    ]);
    const roleLabels = { admin: 'أدمن', manager: 'مدير فريق', sales_agent: 'موظف مبيعات' };
    $('#sola-roles').innerHTML = Object.keys(byRole).length
      ? Object.entries(byRole).map(([role, count]) => `
        <div style="display:flex; align-items:center; justify-content:space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
          <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${roleLabels[role] || role}</div>
          <span class="badge badge-primary">${count} مستخدم</span>
        </div>`).join('')
      : _emptyMsg('لا يوجد أعضاء بعد');
  } catch (e) {
    $('#sola-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

const EXPENSE_CAT_LABELS = { rent:'إيجار', ads:'إعلانات', salary:'رواتب', utilities:'مرافق', marketing:'تسويق', office:'مكتب', other:'أخرى' };
const _fmtAED = (n) => Number(n||0).toLocaleString('en-US', { maximumFractionDigits: 0 });

async function loadSolAccounts() {
  try {
    const [ov, txData, expData] = await Promise.all([
      api('/api/accounts/overview'),
      api('/api/transactions').catch(() => ({ transactions: [] })),
      api('/api/expenses').catch(() => ({ expenses: [] })),
    ]);
    const k = ov.kpis || {};
    // ── KPIs ──
    $('#solacc-kpis').innerHTML = _kpiHtml([
      { label: 'إجمالي العمولات', value: _fmtAED(k.revenue), color: 'var(--color-accent)', sub: 'AED معتمدة' },
      { label: 'المحصّل', value: _fmtAED(k.collected), color: 'var(--color-success)', sub: 'AED فعليًا' },
      { label: 'مستحق (لم يُحصّل)', value: _fmtAED(k.outstanding), color: 'var(--color-warning)', sub: 'AED' },
      { label: 'متأخر', value: _fmtAED(k.overdue_amount), color: 'var(--color-danger)', sub: `${k.overdue_count||0} عملية` },
      { label: 'المصروفات', value: _fmtAED(k.expenses), color: 'var(--color-danger)', sub: 'AED' },
      { label: 'صافي الربح', value: _fmtAED(k.net_profit), color: (k.net_profit>=0?'var(--color-success)':'var(--color-danger)'), sub: 'محصّل − مصروفات' },
      { label: 'حجم الصفقات', value: _fmtAED(k.deal_volume), color: 'var(--color-primary)', sub: 'AED' },
      { label: 'العائد على الإعلانات', value: (k.roi==null?'—':k.roi+'%'), color: 'var(--color-primary)', sub: `إنفاق ${_fmtAED(k.ad_spend)}` },
    ]);
    // ── Monthly bars ──
    renderMonthlyBars(ov.monthly || []);
    // ── By agent ──
    const agents = (ov.by_agent || []).filter(a => a.deals > 0);
    $('#solacc-agents').innerHTML = agents.length ? agents.map(a => {
      const pct = a.commission > 0 ? Math.round(a.collected / a.commission * 100) : 0;
      return `<div style="padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <span style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(a.name)}</span>
          <span style="font-family: var(--font-mono); font-weight: var(--fw-bold); color: var(--color-accent);">${_fmtAED(a.commission)}</span>
        </div>
        <div style="display:flex; justify-content:space-between; font-size: var(--fs-xs); color: var(--color-text-muted); margin-top: 3px;">
          <span>${a.deals} صفقة · محصّل ${_fmtAED(a.collected)}</span><span>${pct}%</span>
        </div>
        <div style="height:5px; background: var(--color-divider); border-radius: 99px; margin-top: 5px; overflow:hidden;"><div style="height:100%; width:${pct}%; background: var(--color-success);"></div></div>
      </div>`;
    }).join('') : _emptyMsg('لا توجد عمولات بعد');
    // ── By source ROI ──
    const sources = ov.by_source || [];
    $('#solacc-sources').innerHTML = sources.length ? sources.map(s => `
      <div style="display:flex; justify-content:space-between; align-items:center; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
        <div><div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(s.source)}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">${s.deals} صفقة</div></div>
        <span style="font-family: var(--font-mono); font-weight: var(--fw-bold); color: var(--color-accent);">${_fmtAED(s.commission)}</span>
      </div>`).join('') : _emptyMsg('لا توجد بيانات');
    // ── Expenses ──
    const exps = (expData.expenses || []).slice(0, 8);
    $('#solacc-expenses').innerHTML = exps.length ? exps.map(e => `
      <div style="display:flex; justify-content:space-between; align-items:center; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
        <div><div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${EXPENSE_CAT_LABELS[e.category]||e.category||'أخرى'}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">${e.expense_date||''} ${e.note?('· '+esc(e.note)):''}</div></div>
        <div style="display:flex; align-items:center; gap:8px;">
          <span style="font-family: var(--font-mono); font-weight: var(--fw-bold); color: var(--color-danger);">-${_fmtAED(e.amount)}</span>
          <button ${__on('click', () => { deleteExpense((e.id)) })} class="btn btn-danger-ghost btn-sm" style="padding:2px 7px;" title="حذف">🗑️</button>
        </div>
      </div>`).join('') : _emptyMsg('لا توجد مصروفات — اضغط «مصروف» للإضافة');
    // ── Pending approvals ──
    const pending = (txData.transactions || []).filter(t => t.status === 'pending');
    $('#solacc-pending').innerHTML = pending.length
      ? pending.slice(0, 6).map(t => `
        <div style="padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-warning);">
          <div style="font-weight: var(--fw-semibold); color: var(--color-text); font-size: var(--fs-sm);">${esc(t.listings?.title || t.leads?.name || 'عملية')}</div>
          <div style="font-family: var(--font-mono); color: var(--color-warning); font-size: var(--fs-sm); margin-top: 2px;">${_fmtAED(t.amount)} AED</div>
          <button ${__on('click', () => { approveTxn((t.id)) })} class="btn btn-success btn-sm w-full" style="margin-top: var(--space-2);">✅ موافقة</button>
        </div>`).join('')
      : _emptyMsg('لا توجد موافقات معلقة 🎉');
  } catch (e) {
    $('#solacc-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

function renderMonthlyBars(monthly) {
  const wrap = document.getElementById('solacc-monthly');
  if (!wrap) return;
  if (!monthly.length) { wrap.innerHTML = _emptyMsg('لا توجد بيانات شهرية بعد'); return; }
  const max = Math.max(1, ...monthly.map(m => Math.max(m.revenue, m.collected, m.expenses)));
  const bar = (v, color) => `<div title="${_fmtAED(v)}" style="flex:1; height:${Math.round(v/max*100)}%; min-height:2px; background:${color}; border-radius:4px 4px 0 0;"></div>`;
  wrap.innerHTML = `
    <div style="display:flex; gap:16px; margin-bottom:10px; font-size: var(--fs-xs); color: var(--color-text-muted); flex-wrap:wrap;">
      <span>🟦 إيراد</span><span>🟩 محصّل</span><span>🟥 مصروفات</span>
    </div>
    <div style="display:flex; align-items:flex-end; gap:14px; height:180px;">
      ${monthly.map(m => `
        <div style="flex:1; display:flex; flex-direction:column; align-items:center; height:100%;">
          <div style="flex:1; display:flex; align-items:flex-end; gap:3px; width:100%;">
            ${bar(m.revenue, 'var(--color-primary)')}
            ${bar(m.collected, 'var(--color-success)')}
            ${bar(m.expenses, 'var(--color-danger)')}
          </div>
          <div style="font-size: 10px; color: var(--color-text-muted); margin-top:6px;">${m.month.slice(5)}/${m.month.slice(2,4)}</div>
        </div>`).join('')}
    </div>`;
}

// ── Expense modal ──
// ============================================================
// أرشيف الليدز (بنك ليدز مشترك)
// ============================================================
const LP_PER = 50;
const _lp = {
  tab:'pool', page:1, sel:new Set(), mineSel:new Set(), t:null,
  rows: [],                              // صفوف الصفحة الحالية
  // وضع العرض بيتفضّل ويتحفظ — الجدول للمسح السريع، الكروت للتفاصيل
  view: (() => { try { return localStorage.getItem('alsaeb_lp_view') || 'cards'; }
                 catch(e){ return 'cards'; } })(),
};

function loadLeadPool(){
  const btns = document.querySelectorAll('[data-view="lead-pool"] .acc-subtab');
  setLPTab(_lp.tab || 'pool', btns[_lp.tab === 'mine' ? 1 : 0]);
}
function setLPTab(tab, btn){
  _lp.tab = tab;
  document.querySelectorAll('[data-view="lead-pool"] .acc-subtab').forEach(b => b.classList.toggle('active', b === btn));
  document.getElementById('lp-pool')?.classList.toggle('hidden', tab !== 'pool');
  document.getElementById('lp-mine')?.classList.toggle('hidden', tab !== 'mine');
  if (tab === 'pool') loadLPPool(); else loadLPMine();
}

// وضع العرض بيتحفظ — المستخدم اللي بيفضّل الجدول مايختارهوش كل مرة
function setLPView(mode){
  _lp.view = mode;
  try { localStorage.setItem('alsaeb_lp_view', mode); } catch(e){}
  $('#lp-view-cards')?.classList.toggle('active', mode === 'cards');
  $('#lp-view-table')?.classList.toggle('active', mode === 'table');
  $('#lp-list')?.classList.toggle('hidden', mode === 'table');
  $('#lp-table-wrap')?.classList.toggle('hidden', mode !== 'table');
  loadLPPoolRepaintOnly();
}

async function loadLPPool(){
  const wrap = $('#lp-list'); if (!wrap) return;
  wrap.innerHTML = '<div style="padding:var(--space-5);text-align:center;color:var(--color-text-dim);">جاري التحميل…</div>';
  try {
    const per = parseInt($('#lp-per')?.value || LP_PER, 10) || LP_PER;
    const qs = new URLSearchParams({ page:String(_lp.page), per_page:String(per) });
    const s = $('#lp-search')?.value.trim(); if (s) qs.set('search', s);
    ['status','source','quality','named','sort'].forEach(k => {
      const v = $('#lp-'+k)?.value; if (v) qs.set(k, v);
    });
    const d = await api('/api/lead-pool?' + qs.toString());
    const leads = d.leads || [], total = d.total ?? leads.length;

    $('#lp-kpis').innerHTML = [
      ['ليدز متاحة للكل', total, 'var(--color-primary)'],
      ['🔥 ساخنة', leads.filter(l=>l.quality==='hot').length, 'var(--color-danger)'],
      ['🆕 جديدة', leads.filter(l=>l.status==='new').length, 'var(--color-success)'],
      ['في الصفحة', leads.length, 'var(--color-text-muted)'],
    ].map(([l,v,c]) => `<div class="kpi-card"><div class="kpi-label">${l}</div><div class="kpi-value" style="color:${c};">${Number(v).toLocaleString()}</div></div>`).join('');

    _lp.rows = leads;   // محفوظة عشان تبديل العرض مايعملش طلب جديد
    lpPaint();
    lpRenderPager(total);
    lpSyncBar();
  } catch(e){ wrap.innerHTML = `<div class="card-v2" style="padding:var(--space-5);color:var(--color-danger);text-align:center;">${esc(e.message)}</div>`; }
}

// ═══════════════════════════════════════════════════════════
//  الرسم — كروت أو جدول من نفس البيانات
// ═══════════════════════════════════════════════════════════
function lpPaint(){
  const leads = _lp.rows || [];
  const empty = '<div class="card-v2" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">مفيش ليدز مطابقة — جرّب تغيّر الفلاتر</div>';
  if (_lp.view === 'table') {
    const t = $('#lp-table-wrap');
    if (t) t.innerHTML = leads.length ? lpTable(leads) : empty;
    const l = $('#lp-list'); if (l) l.innerHTML = '';
  } else {
    const l = $('#lp-list');
    if (l) l.innerHTML = leads.length ? leads.map(x => lpCard(x)).join('') : empty;
  }
}

// ⚠️ الجدول هو الفرق الحقيقي في الكثافة: ٢٠+ ليد في الشاشة بدل ٥.
// إنت بتختار من ٩٨٠٠+ — الكروت شكلها أحلى، بس المسح بيها بطيء.
//
// ⚠️ فخّان في الدالة دي، الاتنين وقعوا فعلاً:
//
//   ١. الدولار-قوس ملزوق بقوس كائن جافاسكربت بينتج قوسين
//      متتاليين — وJinja بيفسّرهم كبداية تعبير قالب، فالصفحة
//      كلها بتقع. عشان كده فيه مسافة في سطر الجودة تحت.
//      وJinja مابيعرفش تعليقات HTML، فالشرح جوه تعليق بيقع برضه.
//
//   ٢. جسم الدالة كله نص محاط بعلامة تنصيص مائلة (template
//      literal). أي علامة زيها جوه الشرح بتقفل النص وتكسر
//      الجافاسكربت. عشان كده الشرح هنا فوق مش جوه.
//
// اللي مسكهم: اختبار رسم الصفحة، وفحص صياغة الـJS المستخرج.
function lpTable(leads){
  const head = ['', 'الاسم', 'الموبايل', 'الحالة', 'التقييم', 'الجودة', 'المصدر', 'إضافة', ''];
  const rows = leads.map(l => {
    const sel = _lp.sel.has(l.id);
    const sc = l.lead_score;
    return `<tr class="${sel ? 'lp-tr-sel' : ''}" ${__on('click', () => { lpToggle((l.id),false) })} style="cursor:pointer;">
      <td style="text-align:center;">${sel ? '✅' : '⬜'}</td>
      <td style="font-weight:var(--fw-bold);">${esc(l.name || '—')}</td>
      <td style="font-family:var(--font-mono);font-size:var(--fs-xs);white-space:nowrap;">${esc(l.phone || '')}</td>
      <td><span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status || ''}</span></td>
      <td style="text-align:center;">${sc != null
        ? `<span style="display:inline-block;min-width:32px;padding:2px 8px;border-radius:999px;font-weight:var(--fw-bold);font-size:var(--fs-xs);color:${scoreColorFor(sc)};border:1px solid ${scoreColorFor(sc)};">${sc}</span>`
        : '<span style="color:var(--color-text-dim);">—</span>'}</td>
      <td style="text-align:center;">${ {hot:'🔥',warm:'🌤️',cold:'❄️'}[l.quality] || '—' }</td>
      <td style="font-size:var(--fs-xs);color:var(--color-text-muted);">${esc(l.source || '—')}</td>
      <td style="font-size:10px;color:var(--color-text-dim);white-space:nowrap;">${l.created_at ? _ofAgo(l.created_at) : '—'}</td>
      <td ${__on('click', (event) => { event.stopPropagation() })}><button ${__on('click', () => { openLeadDetail((l.id)) })} class="btn btn-ghost btn-sm" title="تفاصيل" aria-label="تفاصيل الليد">👁️</button></td>
    </tr>`;
  }).join('');
  return `<table class="w-full" style="border-collapse:collapse;font-size:var(--fs-sm);">
    <thead><tr style="border-bottom:1px solid var(--color-divider);">
      ${head.map(h => `<th style="padding:10px 8px;text-align:start;font-size:var(--fs-xs);color:var(--color-text-muted);font-weight:var(--fw-semibold);white-space:nowrap;">${h}</th>`).join('')}
    </tr></thead><tbody>${rows}</tbody></table>`;
}

function lpCard(l, mine){
  const colors = { new:'#3B82F6', contacted:'#22d3ee', interested:'#2563EB', no_answer:'#a78bfa',
    meeting_set:'#2563EB', negotiation:'#fb923c', closed_won:'#4ade80', closed_lost:'#f87171' };
  const col = colors[l.status] || 'var(--color-primary)';
  const init = (l.name||'?').trim().charAt(0).toUpperCase() || '؟';
  const sel = (mine ? _lp.mineSel : _lp.sel).has(l.id);
  const tags = [];
  if (l.quality) tags.push({hot:'🔥 ساخن',warm:'🌤️ دافئ',cold:'❄️ بارد'}[l.quality] || l.quality);
  if (l.source) tags.push(l.source);
  if (l.property_type) tags.push(l.property_type);
  if (l.bedrooms) tags.push('🛏️ '+l.bedrooms);
  if (l.budget) tags.push('💰 '+Number(l.budget).toLocaleString());
  if (l.preferred_location) tags.push('📍 '+l.preferred_location);
  const when = mine ? (l.assigned_at ? 'استلمته '+_ofAgo(l.assigned_at) : '')
                    : (l.released_at ? 'رجع للأرشيف '+_ofAgo(l.released_at)
                       : (l.created_at ? 'اتضاف '+_ofAgo(l.created_at) : ''));
  return `<div class="lp-card ${sel?'sel':''}" style="--lpc:${col};" ${__on('click', () => { lpToggle((l.id),(mine?'true':'false')) })}>
    <div style="font-size:18px;flex-shrink:0;">${sel?'✅':'⬜'}</div>
    <div class="lp-av" style="background:${col};">${esc(init)}</div>
    <div style="flex:1;min-width:0;">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        <span style="font-weight:var(--fw-bold);color:var(--color-text);">${esc(l.name||'—')}</span>
        <span class="chip status-${l.status}">${STATUS_LABELS[l.status]||l.status||''}</span>
      </div>
      <div style="font-family:var(--font-mono);font-size:var(--fs-xs);color:var(--color-text-muted);margin-top:2px;">${esc(l.phone||'')}</div>
      ${tags.length?`<div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:6px;">${tags.map(t=>`<span class="lp-tag">${esc(String(t))}</span>`).join('')}</div>`:''}
    </div>
    <!-- ⚠️ التقييم كان رقم ملوّن عريان جنب الحالة — المستخدم شايف
         «90» ومش عارف 90 إيه. كارت صفحة الليدز بيحط فوقه كلمة
         «التقييم»، وده اللي مطبّق هنا: اللون لوحده مايكفيش لنقل
         المعنى (قاعدة color-not-decorative-only). -->
    ${l.lead_score != null ? `<div class="lc-hidemobile" style="text-align:center;flex-shrink:0;">
      <div style="font-size:10px;color:var(--color-text-dim);margin-bottom:3px;">التقييم</div>
      <span style="display:inline-block;min-width:34px;padding:3px 9px;border-radius:999px;font-weight:var(--fw-bold);font-size:var(--fs-xs);color:${scoreColorFor(l.lead_score)};border:1px solid ${scoreColorFor(l.lead_score)};">${l.lead_score}</span>
    </div>` : ''}
    <div style="text-align:end;flex-shrink:0;font-size:10px;color:var(--color-text-dim);white-space:nowrap;">${when}</div>
    <button ${__on('click', (event) => { event.stopPropagation();openLeadDetail((l.id)) })} class="btn btn-ghost btn-sm" title="تفاصيل" aria-label="تفاصيل الليد">👁️</button>
  </div>`;
}

function lpToggle(id, mine){
  const set = mine ? _lp.mineSel : _lp.sel;
  set.has(id) ? set.delete(id) : set.add(id);
  mine ? loadLPMineRender() : (lpSyncBar(), loadLPPoolRepaintOnly());
}
// ⚠️ النسخة القديمة كانت بتدوّر على `.lp-card` في الـDOM وتطلّع
// الـid بـregex من خاصية `onclick`. ده بيتكسر تماماً مع وضع الجدول
// (مفيش `.lp-card` أصلاً)، وبيربط منطق التحديد بشكل الـHTML.
//
// `lpPaint()` بترسم من `_lp.rows` المحفوظة — بتشتغل في العرضين،
// ومن غير أي طلب شبكة. الاسم القديم باقي عشان النداءات الموجودة.
function loadLPPoolRepaintOnly(){ lpPaint(); }
function lpSyncBar(){
  const n = _lp.sel.size;
  const info = $('#lp-selinfo');
  if (info) info.textContent = n ? `مختار ${n} ليد` : 'مفيش حاجة محددة';
  if (info) info.style.color = n ? 'var(--color-primary)' : 'var(--color-text-muted)';
  $('#lp-actions')?.classList.toggle('hidden', n === 0);
  $('#lp-bar')?.style.setProperty('--x', '');   // الشريط بقى ظاهر دايماً
}
function lpClear(){ _lp.sel.clear(); lpSyncBar(); lpPaint(); }

// تحديد الصفحة الحالية — من البيانات المحمّلة مش من الـDOM.
// ⚠️ النسخة القديمة كانت بتقرا `onclick` بتاع كل كارت بـregex عشان
// تطلّع الـid. ده بيتكسر مع وضع الجدول (مفيش `.lp-card`)، وبيربط
// المنطق بشكل الـHTML. الصفوف محفوظة في `_lp.rows` أصلاً.
function lpSelectPage(){
  (_lp.rows || []).forEach(l => _lp.sel.add(l.id));
  lpSyncBar(); lpPaint();
}

// تحديد **كل** نتايج الفلتر الحالي — مش الصفحة بس.
// بيجيب الـids من السيرفر عشان الاختيار يشمل الصفحات اللي
// المستخدم مشافهاش. بحد أقصى ٥٠٠ — استلام أكتر من كده دفعة
// واحدة قرار كبير مايتاخدش بضغطة.
const LP_SELECT_ALL_CAP = 500;
async function lpSelectAll(){
  const btn = event?.currentTarget;
  if (btn) { btn.disabled = true; btn.textContent = 'بيحمّل…'; }
  try {
    const qs = new URLSearchParams({ page:'1', per_page:String(LP_SELECT_ALL_CAP) });
    const s = $('#lp-search')?.value.trim(); if (s) qs.set('search', s);
    ['status','source','quality','named','sort'].forEach(k => {
      const v = $('#lp-'+k)?.value; if (v) qs.set(k, v);
    });
    const d = await api('/api/lead-pool?' + qs.toString());
    const ids = (d.leads || []).map(l => l.id);
    ids.forEach(id => _lp.sel.add(id));
    const total = d.total ?? ids.length;
    if (total > ids.length) {
      toast(`اتحدد ${ids.length} من ${total} — الحد الأقصى ${LP_SELECT_ALL_CAP} في المرة`, 'warn');
    } else {
      toast(`اتحدد ${ids.length} ليد`);
    }
    lpSyncBar(); lpPaint();
  } catch(e){
    toast('مقدرتش أحدد الكل: ' + e.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'تحديد الكل'; }
  }
}
function lpRenderPager(total){
  const wrap = $('#lp-pager'); if (!wrap) return;
  // ⚠️ كان بيقسم على `LP_PER` الثابت — ومع اختيار «في الصفحة»
  // بقى العدد متغيّر، فعدد الصفحات كان هيطلع غلط ويخلّي «التالي»
  // يوصل لصفحات فاضية.
  const per = parseInt($('#lp-per')?.value || LP_PER, 10) || LP_PER;
  const pages = Math.max(1, Math.ceil(total / per));
  if (pages <= 1) { wrap.innerHTML = ''; return; }
  let h = `<button ${__on('click', () => { lpGo((_lp.page-1)) })} class="btn btn-secondary btn-sm" ${_lp.page<=1?'disabled':''}>السابق</button>`;
  h += `<span style="align-self:center;font-size:var(--fs-sm);color:var(--color-text-muted);">صفحة ${_lp.page} من ${pages}</span>`;
  h += `<button ${__on('click', () => { lpGo((_lp.page+1)) })} class="btn btn-secondary btn-sm" ${_lp.page>=pages?'disabled':''}>التالي</button>`;
  wrap.innerHTML = h;
}
function lpGo(p){ if (p>=1) { _lp.page = p; _lp.sel.clear(); loadLPPool(); } }

async function lpClaim(){
  const ids = Array.from(_lp.sel);
  if (!ids.length) return;
  if (!confirm(`استلام ${ids.length} ليد؟ هيتشالوا من الأرشيف ويتحوّلوا لك.`)) return;
  try {
    const r = await api('/api/lead-pool/claim', { method:'POST', body:{ lead_ids: ids } });
    toast(`✅ استلمت ${r.claimed} ليد${r.skipped?` — ${r.skipped} حد سبقك عليهم`:''}`, r.claimed?'ok':'error');
    _lp.sel.clear();
    loadLPPool();
  } catch(e){ toast(e.message, 'error'); }
}

// ── اللي استلمته ──
let _lpMine = [];
async function loadLPMine(){
  const wrap = $('#lpm-list'); if (!wrap) return;
  wrap.innerHTML = '<div style="padding:var(--space-5);text-align:center;color:var(--color-text-dim);">جاري التحميل…</div>';
  try {
    const d = await api('/api/lead-pool/mine');
    _lpMine = d.leads || [];
    $('#lpm-total').textContent = d.total ?? _lpMine.length;
    _lp.mineSel.clear();
    loadLPMineRender();
  } catch(e){ wrap.innerHTML = `<div class="card-v2" style="padding:var(--space-5);color:var(--color-danger);text-align:center;">${esc(e.message)}</div>`; }
}
function loadLPMineRender(){
  const wrap = $('#lpm-list'); if (!wrap) return;
  wrap.innerHTML = _lpMine.length ? _lpMine.map(l => lpCard(l, true)).join('')
    : '<div class="card-v2" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">مفيش ليدز معاك — خد من الأرشيف</div>';
  const n = _lp.mineSel.size;
  $('#lpm-selinfo').textContent = n ? `مختار ${n}` : '';
}
async function lpRelease(){
  const ids = Array.from(_lp.mineSel);
  if (!ids.length) { toast('اختار ليدز الأول', 'error'); return; }
  if (!confirm(`إرجاع ${ids.length} ليد للأرشيف؟ هيبقوا متاحين لكل الموظفين.`)) return;
  try {
    const r = await api('/api/lead-pool/release', { method:'POST', body:{ lead_ids: ids } });
    toast(`↩️ رجّعت ${r.released} ليد للأرشيف`);
    loadLPMine();
  } catch(e){ toast(e.message, 'error'); }
}

// بحث/فلاتر/فرز الأرشيف — `named` و`sort` و`per` انضمّوا للقايمة،
// وكلهم بيرجّعوا لصفحة ١ لأن نتايجهم بتغيّر الترتيب كله.
['lp-search','lp-status','lp-source','lp-quality','lp-named','lp-sort','lp-per'].forEach(id => {
  const el = document.getElementById(id); if (!el) return;
  const ev = el.tagName === 'SELECT' ? 'change' : 'input';
  el.addEventListener(ev, () => {
    clearTimeout(_lp.t);
    _lp.t = setTimeout(() => { _lp.page = 1; _lp.sel.clear(); loadLPPool(); }, ev === 'input' ? 400 : 0);
  });
});

// الافتراضي «الأعلى تقييماً»: إنت بتختار من ٩٨٠٠+ ليد، فالسؤال
// الحقيقي «مين أحسن واحد؟» مش «مين آخر واحد اتضاف؟».
// ووضع العرض المحفوظ بيتطبّق على الشاشة قبل أول تحميل.
(function lpInitDefaults(){
  const sort = document.getElementById('lp-sort');
  if (sort) sort.value = 'score';
  const cards = document.getElementById('lp-view-cards');
  const table = document.getElementById('lp-view-table');
  if (cards && table) {
    cards.classList.toggle('active', _lp.view === 'cards');
    table.classList.toggle('active', _lp.view === 'table');
    document.getElementById('lp-list')?.classList.toggle('hidden', _lp.view === 'table');
    document.getElementById('lp-table-wrap')?.classList.toggle('hidden', _lp.view !== 'table');
  }
})();

// ============================================================
// الملف الشخصي والمستندات (موظفين + عملاء)
// ============================================================
const PR_FIELDS = ['date_of_birth','nationality','gender','marital_status','address','personal_email',
  'emergency_name','emergency_phone','emergency_relation',
  'passport_no','passport_country','passport_issue','passport_expiry',
  'emirates_id_no','emirates_id_expiry','visa_no','visa_type','visa_expiry',
  'labour_card_no','labour_card_expiry','hire_date','contract_type','contract_expiry',
  'basic_salary','allowances','commission_pct','bank_name','iban','account_holder',
  'monthly_income','employer_name','credit_note','notes'];
const PR_DOC_LABELS = { passport:'🛂 جواز سفر', emirates_id:'🪪 هوية إماراتية', visa:'📄 إقامة',
  contract:'📝 عقد', salary_cert:'💰 شهادة راتب', other:'📎 أخرى' };
const _pr = { type:null, id:null, isAdmin:false };

// initialTab اختياري — بيخلي زرار "مستنداتي" يفتح على تاب المستندات
// مباشرة بدل ما المستخدم يدوّر عليه.
async function openPR(subjectType, subjectId, name, initialTab){
  _pr.type = subjectType; _pr.id = subjectId;
  $('#pr-who').textContent = name || '—';
  $('#pr-lead-fin').classList.toggle('hidden', subjectType !== 'lead');
  $('#pr-emp-fin').classList.toggle('hidden', subjectType !== 'employee');
  PR_FIELDS.forEach(f => { const el = $('#pr-'+f); if (el) el.value = ''; });
  const tab = initialTab || 'info';
  const tabBtn = document.querySelector(`#pr-modal .acc-chip[onclick*="'${tab}'"]`)
              || document.querySelector('#pr-modal .acc-chip');
  setPRTab(tab, tabBtn);
  document.getElementById('pr-modal')?.classList.remove('hidden');
  try {
    const d = await api(`/api/personal-records/${subjectType}/${subjectId}`);
    _pr.isAdmin = !!d.is_admin;
    const rec = d.record || {};
    PR_FIELDS.forEach(f => {
      const el = $('#pr-'+f); if (!el) return;
      let v = rec[f];
      if (v == null) { el.value = ''; return; }
      if (el.type === 'date') v = String(v).slice(0,10);
      el.value = v;
    });
    // الأدمن أو صاحب الملف يشوف كل حاجة؛ التعديل للأدمن بس
    const seeAll = !!d.is_admin, canEdit = !!d.can_edit;
    _pr.canEdit = canEdit;
    $('#pr-locked').classList.toggle('hidden', seeAll);
    $('#pr-readonly').classList.toggle('hidden', !(seeAll && !canEdit));
    document.querySelectorAll('#pr-modal .pr-sens').forEach(el => {
      if (!seeAll) { el.value = '••••••'; el.closest('div').style.opacity = '.5'; }
      else el.closest('div').style.opacity = '';
    });
    $('#pr-tab-fin').style.display = seeAll ? '' : 'none';
    // كل الحقول للقراءة إلا لو أدمن
    document.querySelectorAll('#pr-modal input, #pr-modal select, #pr-modal textarea').forEach(el => {
      if (el.id && el.id.startsWith('pr-') && !['pr-doc-cat','pr-doc-file'].includes(el.id)) el.disabled = !canEdit;
    });
    $('#pr-actions').style.display = canEdit ? '' : 'none';
    { const u = $('#pr-upload-row'); if (u) u.style.display = canEdit ? '' : 'none'; }
    renderPRDocs(d.documents || []);
  } catch(e){ toast(e.message, 'error'); }
}
function hidePR(){ document.getElementById('pr-modal')?.classList.add('hidden'); }
function setPRTab(tab, btn){
  document.querySelectorAll('#pr-modal .acc-chip').forEach(b => b.classList.toggle('active', b === btn));
  document.querySelectorAll('#pr-modal .pr-panel').forEach(p => p.classList.toggle('hidden', p.dataset.pr !== tab));
}
async function savePR(ev){
  ev.preventDefault();
  const body = {};
  PR_FIELDS.forEach(f => {
    const el = $('#pr-'+f);
    if (el && !el.disabled) body[f] = el.value || null;
  });
  try {
    await api(`/api/personal-records/${_pr.type}/${_pr.id}`, { method:'PUT', body });
    toast('✅ اتحفظ الملف');
    hidePR();          // كانت ناقصة — النافذة كانت بتفضل مفتوحة بعد الحفظ
    // تحديث كارت "حسابي" فورًا لو انت بتعدّل ملفك انت
    if (_pr.type === 'employee' && _myEmp && _pr.id === _myEmp.id) {
      loadMyPersonalCard(_myEmp.id);
    }
  } catch(e){ toast(e.message, 'error'); }
}
function renderPRDocs(docs){
  const wrap = $('#pr-docs');
  if (!wrap) return;
  wrap.innerHTML = docs.length ? docs.map(d => `
    <div style="display:flex;align-items:center;gap:10px;padding:var(--space-3);border-radius:10px;background:var(--color-surface);border:1px solid var(--color-divider);">
      <span style="font-size:20px;">${(PR_DOC_LABELS[d.category]||'📎').split(' ')[0]}</span>
      <div style="flex:1;min-width:0;">
        <div style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(d.title||d.file_name)}</div>
        <div style="font-size:11px;color:var(--color-text-muted);">${PR_DOC_LABELS[d.category]||d.category||''} · ${d.uploaded_at?new Date(d.uploaded_at).toLocaleDateString(LOC()):''}</div>
      </div>
      <button type="button" title="عرض" class="btn btn-ghost btn-sm"
              ${__on('click', () => { viewFile((esc(d.file_url)),(esc(d.title||d.file_name||'مستند'))) })}>👁️</button>
      <a href="${esc(d.file_url)}" download title="تحميل" class="btn btn-ghost btn-sm">⬇️</a>
      ${_pr.canEdit?`<button type="button" ${__on('click', () => { deletePRDoc((d.id)) })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);">🗑️</button>`:''}
    </div>`).join('') : '<div style="padding:var(--space-4);text-align:center;color:var(--color-text-dim);font-size:var(--fs-sm);">لا توجد مستندات مرفوعة</div>';
}
async function uploadPRDoc(){
  const f = $('#pr-doc-file').files?.[0];
  if (!f) { toast('اختر ملف الأول', 'error'); return; }
  const cat = $('#pr-doc-cat').value;

  // من غير الفحص ده الرفع كان بيبعت entity_id فاضي، والملف بيتخزّن
  // من غير ما يترّبط بحد — فبيختفي ومحدش يعرف السبب.
  const owner = _pr.id || (_myEmp && _myEmp.id);
  const ownerType = _pr.type || 'employee';
  if (!owner) {
    toast('مش عارف الملف ده بتاع مين — اقفل النافذة وافتحها تاني', 'error');
    return;
  }

  const fd = new FormData();
  fd.append('file', f);
  fd.append('title', (PR_DOC_LABELS[cat]||'مستند').replace(/^\S+\s/,'') + ' — ' + f.name);
  fd.append('entity_type', ownerType);
  fd.append('entity_id', owner);
  fd.append('category', cat);
  try {
    if (!accessToken && window.supabase && supabase.auth) {
      const { data:{session} } = await supabase.auth.getSession(); if (session) accessToken = session.access_token;
    }
    const res = await fetch('/api/documents', { method:'POST', headers:{ 'Authorization':'Bearer '+accessToken }, body: fd });
    if (!res.ok) {
      // الرسالة العامة "فشل الرفع" كانت بتخفي السبب الحقيقي
      // (نوع ملف مرفوض، حجم كبير، جلسة منتهية...) فمحدش يعرف
      // يتصرف. بنطلّع اللي السيرفر بيقوله بالظبط.
      const txt = await res.text().catch(() => '');
      let msg = '';
      try { msg = (JSON.parse(txt).message) || ''; } catch (_) {}
      if (!msg) {
        msg = res.status === 401 ? 'الجلسة انتهت — اعمل تسجيل دخول تاني'
            : res.status === 403 ? 'مالكش صلاحية ترفع هنا'
            : res.status === 413 ? 'الملف كبير أوي (الحد ١٠ ميجا)'
            : `فشل الرفع (${res.status})`;
      }
      console.error('[upload] فشل', res.status, txt.slice(0, 300));
      throw new Error(msg);
    }
    toast('✅ اترفع المستند');
    $('#pr-doc-file').value = '';
    const d = await api(`/api/personal-records/${ownerType}/${owner}`);
    renderPRDocs(d.documents||[]);
    // تحديث كارت "حسابي" فورًا لو ده ملفك انت
    if (ownerType === 'employee' && _myEmp && owner === _myEmp.id) {
      loadMyPersonalCard(_myEmp.id);
    }
  } catch(e){ toast(e.message, 'error'); }
}
async function deletePRDoc(id){
  if (!confirm('حذف المستند؟')) return;
  try {
    await api('/api/documents/'+id, { method:'DELETE' });
    toast('اتحذف');
    const d = await api(`/api/personal-records/${_pr.type}/${_pr.id}`);
    renderPRDocs(d.documents||[]);
  } catch(e){ toast(e.message, 'error'); }
}

// ============================================================
// عروض العقارات (Sales Offers)
// ============================================================
const OFFER_STATUS = { draft:['مسودة','badge-muted'], sent:['مُرسل','badge-info'], viewed:['اتفتح 👀','badge-warning'], responded:['رد العميل ✅','badge-success'], expired:['منتهي','badge-muted'] };
const _of = { filter:'', list:[], listings:[], picked:new Set(), sendId:null };

async function loadOffers(){
  try {
    const qs = _of.filter ? ('?status=' + _of.filter) : '';
    const d = await api('/api/offers' + qs);
    _of.list = d.offers || [];
    const all = _of.list;
    const nSent = all.filter(o=>o.sent_at).length;
    const nOpen = all.filter(o=>(o.view_count||0)>0).length;
    const nResp = all.filter(o=>((o.interested_count||0)+(o.rejected_count||0))>0).length;
    const nInterest = all.reduce((s,o)=>s+(o.interested_count||0),0);
    const pct = (a,b) => b>0 ? Math.round(a/b*100)+'%' : '—';
    $('#of-kpis').innerHTML = [
      ['العروض المُرسلة', nSent, 'var(--color-primary)', `${all.length} إجمالي`],
      ['اتفتحت', nOpen, 'var(--color-warning)', `${pct(nOpen,nSent)} من المُرسل`],
      ['رد عليها العميل', nResp, 'var(--color-success)', `${pct(nResp,nOpen)} من اللي اتفتح`],
      ['عقارات مهتم بيها', nInterest, 'var(--color-success)', 'فرص ساخنة 🔥'],
    ].map(([l,v,c,sub]) => `<div class="kpi-card"><div class="kpi-label">${l}</div><div class="kpi-value" style="color:${c};">${v}</div><div style="font-size:var(--fs-xs);color:var(--color-text-muted);">${sub}</div></div>`).join('');

    $('#of-body').innerHTML = all.length ? all.map(o => `<tr>
        <td style="font-size:var(--fs-xs);color:var(--color-text-muted);white-space:nowrap;">${o.created_at?new Date(o.created_at).toLocaleDateString(LOC()):'—'}</td>
        <td style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);">${esc(o.title||'عرض')}</td>
        <td style="font-size:var(--fs-sm);">${esc(o.client_name || o.leads?.name || '—')}<div style="font-size:11px;color:var(--color-text-muted);font-family:var(--font-mono);">${esc(o.client_phone||'')}</div></td>
        <td style="text-align:center;">${o.items_count ?? '—'}</td>
        <td style="font-size:var(--fs-sm);">${esc(o.agents?.full_name || '—')}</td>
        <td style="min-width:230px;">${offerTracking(o)}</td>
        <td style="white-space:nowrap;">
          <button ${__on('click', () => { openOfferSend((o.id),(esc(o.public_url||''))) })} class="btn btn-primary btn-sm" title="إرسال">📨</button>
          <button ${__on('click', () => { openPublicUrl((esc(o.public_url||''))) })} class="btn btn-ghost btn-sm" title="معاينة">👁️</button>
          <button ${__on('click', () => { deleteOffer((o.id)) })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);" title="حذف">🗑️</button>
        </td></tr>`).join('') : `<tr><td colspan="7" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">لا توجد عروض — اضغط «عرض جديد»</td></tr>`;
  } catch(e){ $('#of-body').innerHTML = `<tr><td colspan="8" style="color:var(--color-danger);text-align:center;padding:var(--space-4);">${esc(e.message)}</td></tr>`; }
}
// مؤشر تتبع العرض: اتبعت ← اتفتح ← رد
function _ofAgo(iso){
  if (!iso) return '';
  const d = new Date(iso), m = Math.floor((Date.now()-d)/60000);
  if (m < 1) return 'دلوقتي';
  if (m < 60) return `من ${m} دقيقة`;
  const h = Math.floor(m/60); if (h < 24) return `من ${h} ساعة`;
  const dd = Math.floor(h/24); if (dd < 30) return `من ${dd} يوم`;
  return d.toLocaleDateString(LOC());
}
function offerTracking(o){
  const sent = !!o.sent_at, opened = (o.view_count||0) > 0, responded = (o.interested_count||0)+(o.rejected_count||0) > 0;
  const step = (on, icon, label, when, color) => `
    <div style="display:flex;flex-direction:column;align-items:center;gap:3px;min-width:56px;">
      <div style="width:26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;
        background:${on?color:'var(--color-surface)'};color:${on?'#fff':'var(--color-text-dim)'};
        border:1px solid ${on?color:'var(--color-divider)'};">${icon}</div>
      <div style="font-size:9px;color:${on?'var(--color-text)':'var(--color-text-dim)'};font-weight:${on?'700':'400'};">${label}</div>
      <div style="font-size:8px;color:var(--color-text-dim);white-space:nowrap;">${on?when:'—'}</div>
    </div>`;
  const bar = (on) => `<div style="flex:1;height:2px;background:${on?'var(--color-success)':'var(--color-divider)'};margin-top:13px;min-width:10px;"></div>`;

  let extra = '';
  if (responded) {
    const bits = [];
    if (o.interested_count) bits.push(`<span style="color:var(--color-success);font-weight:700;">✅ ${o.interested_count} مهتم</span>`);
    if (o.rejected_count) bits.push(`<span style="color:var(--color-danger);">❌ ${o.rejected_count}</span>`);
    extra = `<div style="font-size:11px;margin-top:5px;">${bits.join(' · ')}
      ${o.interested_titles?.length ? `<div style="color:var(--color-text-muted);font-size:10px;margin-top:2px;">${o.interested_titles.map(t=>esc(String(t).slice(0,28))).join('، ')}</div>` : ''}</div>`;
  } else if (opened) {
    extra = `<div style="font-size:11px;margin-top:5px;color:var(--color-warning);">👀 شاف العرض ${o.view_count} مرة — لسه مردّش</div>`;
  } else if (sent) {
    extra = `<div style="font-size:11px;margin-top:5px;color:var(--color-text-muted);">في انتظار فتح العميل${o.sent_via?` · ${esc(o.sent_via)}`:''}</div>`;
  } else {
    extra = `<div style="font-size:11px;margin-top:5px;color:var(--color-text-dim);">لسه متبعتش — اضغط 📨</div>`;
  }

  return `<div style="display:flex;align-items:flex-start;">
      ${step(sent,'📤','اتبعت',_ofAgo(o.sent_at),'var(--color-primary)')}
      ${bar(opened)}
      ${step(opened,'👀','اتفتح',_ofAgo(o.first_viewed_at),'var(--color-warning)')}
      ${bar(responded)}
      ${step(responded,'✅','رد',_ofAgo(o.updated_at),'var(--color-success)')}
    </div>${extra}`;
}

function setOfferFilter(f, btn){
  _of.filter = f;
  btn.parentElement.querySelectorAll('.acc-chip').forEach(b=>b.classList.toggle('active', b===btn));
  loadOffers();
}
async function deleteOffer(id){
  if (!confirm('حذف العرض؟')) return;
  try { await api('/api/offers/'+id, { method:'DELETE' }); toast('اتحذف'); loadOffers(); }
  catch(e){ toast(e.message,'error'); }
}

// ── Create modal ──
async function showOfferModal(){
  _of.picked.clear();
  ['of-title','of-cname','of-cphone','of-cemail','of-note','of-disc','of-discnote','of-valid','of-search'].forEach(id=>{ const el=$('#'+id); if(el) el.value=''; });
  $('#of-plan-rows').innerHTML = '';
  document.getElementById('offer-modal')?.classList.remove('hidden');
  // العقارات المتاحة
  try {
    const d = await api('/api/listings?per_page=200');
    _of.listings = (d.listings || d.data?.listings || []).filter(l => l.status==='available' || !l.status);
  } catch(e){ _of.listings = []; }
  renderOfferPicker();
  // قائمة الليدز
  try {
    const sel = $('#of-lead');
    if (sel && sel.options.length <= 1) {
      const d = await api('/api/leads?per_page=200');
      (d.leads||[]).forEach(l => sel.add(new Option(`${esc(l.name||'—')} · ${esc(l.phone||'')}`, l.id)));
      window._ofLeads = d.leads || [];
    }
  } catch(e){}
}
function hideOfferModal(){ document.getElementById('offer-modal')?.classList.add('hidden'); }
function offerLeadPicked(){
  const id = $('#of-lead').value;
  const l = (window._ofLeads||[]).find(x=>x.id===id);
  if (l) { $('#of-cname').value = l.name||''; $('#of-cphone').value = l.phone||''; $('#of-cemail').value = l.email||''; }
}
function renderOfferPicker(){
  const q = ($('#of-search')?.value||'').trim().toLowerCase();
  const list = _of.listings.filter(l => !q || `${esc(l.title||'')} ${l.location||''} ${l.district||''} ${l.reference_number||''}`.toLowerCase().includes(q));
  $('#of-count').textContent = _of.picked.size ? `(${_of.picked.size} مختار)` : '';
  $('#of-picker').innerHTML = list.length ? list.slice(0,80).map(l => {
    const img = Array.isArray(l.images)&&l.images.length ? (typeof l.images[0]==='string'?l.images[0]:l.images[0].url) : null;
    const sel = _of.picked.has(l.id);
    return `<div class="of-pick ${sel?'sel':''}" ${__on('click', () => { toggleOfferPick((l.id)) })}>
      ${img?`<img loading="lazy" decoding="async" src="${esc(img)}" alt="">`:'<div class="of-noimg">🏢</div>'}
      <div style="flex:1;min-width:0;">
        <div style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(l.title||'عقار')}</div>
        <div style="font-size:11px;color:var(--color-text-muted);">${esc([l.district,l.location,l.city].filter(Boolean).join('، '))}</div>
      </div>
      <div style="font-family:var(--font-mono);font-weight:bold;font-size:var(--fs-sm);white-space:nowrap;">${l.price?Number(l.price).toLocaleString():'—'}</div>
      <div style="font-size:18px;">${sel?'✅':'⬜'}</div>
    </div>`;
  }).join('') : `<div style="padding:var(--space-4);text-align:center;color:var(--color-text-dim);font-size:var(--fs-sm);">لا توجد عقارات</div>`;
}
function toggleOfferPick(id){
  _of.picked.has(id) ? _of.picked.delete(id) : _of.picked.add(id);
  renderOfferPicker();
}
function addPlanRow(){
  const wrap = $('#of-plan-rows');
  const div = document.createElement('div');
  div.className = 'grid grid-cols-4 gap-2';
  div.innerHTML = `<input class="input pl-label" placeholder="الدفعة (مقدم)" />
    <input class="input pl-pct" type="number" min="0" max="100" placeholder="%" />
    <input class="input pl-amt" type="number" min="0" placeholder="المبلغ" />
    <div style="display:flex;gap:4px;"><input class="input pl-due" placeholder="الموعد" style="flex:1;" />
    <button type="button" ${__on('click', function (event) { this.closest('.grid').remove() })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);">✕</button></div>`;
  wrap.appendChild(div);
}
async function submitOffer(ev){
  ev.preventDefault();
  if (!_of.picked.size) { toast('اختر عقار واحد على الأقل', 'error'); return; }
  const plan = Array.from(document.querySelectorAll('#of-plan-rows > .grid')).map(r => ({
    label: r.querySelector('.pl-label').value || '',
    pct: parseFloat(r.querySelector('.pl-pct').value) || null,
    amount: parseFloat(r.querySelector('.pl-amt').value) || null,
    due: r.querySelector('.pl-due').value || '',
  })).filter(p => p.label || p.pct || p.amount);
  const body = {
    title: $('#of-title').value || 'عرض عقاري',
    lead_id: $('#of-lead').value || null,
    client_name: $('#of-cname').value || null,
    client_phone: $('#of-cphone').value || null,
    client_email: $('#of-cemail').value || null,
    note: $('#of-note').value || null,
    discount_pct: parseFloat($('#of-disc').value) || 0,
    discount_note: $('#of-discnote').value || null,
    valid_until: $('#of-valid').value || null,
    payment_plan: plan,
    listing_ids: Array.from(_of.picked),
  };
  try {
    const r = await api('/api/offers', { method:'POST', body });
    toast('✅ اتعمل العرض');
    hideOfferModal(); loadOffers();
    const o = r.offer || {};
    if (o.id) openOfferSend(o.id, o.public_url || '');
  } catch(e){ toast(e.message, 'error'); }
}

// ── Send modal ──
function openOfferSend(id, url){
  _of.sendId = id;
  $('#of-link').value = url || '';
  document.getElementById('offer-send-modal')?.classList.remove('hidden');
}
function hideOfferSend(){ document.getElementById('offer-send-modal')?.classList.add('hidden'); }
function copyOfferLink(){
  const el = $('#of-link');
  el.select();
  navigator.clipboard.writeText(el.value).then(()=>toast('✅ اتنسخ اللينك')).catch(()=>{ document.execCommand('copy'); toast('✅ اتنسخ'); });
}
async function doSendOffer(){
  const ch = [];
  if ($('#of-ch-wa').checked) ch.push('whatsapp');
  if ($('#of-ch-email').checked) ch.push('email');
  if (!ch.length) { toast('اختر طريقة إرسال، أو انسخ اللينك', 'error'); return; }
  try {
    const r = await api(`/api/offers/${_of.sendId}/send`, { method:'POST', body:{ channels: ch } });
    toast(r.sent?.length ? ('✅ اتبعت عبر: ' + r.sent.join(', ')) : '⚠️ متبعتش — انسخ اللينك وابعته يدوي', r.sent?.length ? 'ok' : 'error');
    hideOfferSend(); loadOffers();
  } catch(e){ toast(e.message, 'error'); }
}

// ============================================================
// حسابي — الصفحة الشخصية (أدمن / مدير / موظف)
// ============================================================
const ROLE_LABELS_AR = { admin:'أدمن', manager:'مدير', sales_agent:'مندوب مبيعات', accountant:'محاسب', hr:'موارد بشرية' };
let _myTaskTab = 'pending';

// بيانات الملف الشخصي في كارت "حسابي".
// المصدر هو نفس /api/personal-records اللي بيفرض "لصاحبه وللأدمن بس"،
// فمفيش تسريب: لو حد فتح حسابه بيشوف بتاعه هو.
// الرواتب والحسابات البنكية مستبعدة عن قصد — مش لازمة في نظرة سريعة.
const MY_PERSONAL_VIEW = [
  ['personal_email',    '✉️', 'إيميل شخصي'],
  ['nationality',       '🌍', 'الجنسية'],
  ['date_of_birth',     '🎂', 'تاريخ الميلاد'],
  ['marital_status',    '💍', 'الحالة الاجتماعية'],
  ['address',           '📍', 'العنوان'],
  ['passport_no',       '🛂', 'رقم الجواز'],
  ['passport_expiry',   '📅', 'انتهاء الجواز'],
  ['emirates_id_no',    '🆔', 'الهوية الإماراتية'],
  ['emirates_id_expiry','📅', 'انتهاء الهوية'],
  ['visa_expiry',       '📅', 'انتهاء الإقامة'],
  ['emergency_name',    '🚨', 'جهة الطوارئ'],
  ['emergency_phone',   '📞', 'تليفون الطوارئ'],
];

const MY_PERSONAL_LABELS = {
  gender: { male:'ذكر', female:'أنثى' },
  marital_status: { single:'أعزب', married:'متزوج', divorced:'مطلق', widowed:'أرمل' },
};

// عارض الملفات جوّه النظام.
// الصور والـPDF بتتعرض هنا مباشرة بدل ما تتحمّل أو تفتح تاب فاضي.
function viewFile(url, title){
  if (!url) return;
  let host = document.getElementById('file-viewer');
  if (!host) {
    host = document.createElement('div');
    host.id = 'file-viewer';
    host.style.cssText =
      'position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.88);' +
      'display:flex;flex-direction:column;';
    host.onclick = (e) => { if (e.target === host) closeFileViewer(); };
    document.body.appendChild(host);
  }

  const isImg = /\.(jpe?g|png|gif|webp)(\?|$)/i.test(url);
  const body = isImg
    ? `<img src="${esc(url)}" alt="${esc(title)}"
            style="max-width:100%;max-height:100%;object-fit:contain;margin:auto;display:block;" />`
    // الـPDF بيتعرض في iframe — لو المتصفح رفض، فيه زرار فتح في تاب
    : `<iframe src="${esc(url)}" title="${esc(title)}"
               style="width:100%;height:100%;border:0;background:#fff;"></iframe>`;

  host.innerHTML = `
    <div style="display:flex;align-items:center;gap:12px;padding:12px 16px;background:var(--color-surface);">
      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
                   color:var(--color-text);font-weight:var(--fw-semibold);">${esc(title)}</span>
      <a href="${esc(url)}" target="_blank" rel="noopener" class="btn btn-ghost btn-sm">↗ تاب جديد</a>
      <a href="${esc(url)}" download class="btn btn-ghost btn-sm">⬇️ تحميل</a>
      <button type="button" ${__on('click', () => { closeFileViewer() })} class="btn btn-ghost btn-sm">✕</button>
    </div>
    <div style="flex:1;min-height:0;display:flex;padding:12px;">${body}</div>`;
  host.style.display = 'flex';
  document.addEventListener('keydown', _viewerEsc);
}

function _viewerEsc(e){ if (e.key === 'Escape') closeFileViewer(); }

function closeFileViewer(){
  const host = document.getElementById('file-viewer');
  if (host) { host.style.display = 'none'; host.innerHTML = ''; }
  document.removeEventListener('keydown', _viewerEsc);
}

async function loadMyPersonalCard(empId){
  const wrap = $('#ma-personal-wrap');
  const host = $('#ma-personal');
  if (!wrap || !host || !empId) return;
  try {
    const d = await api(`/api/personal-records/employee/${empId}`);
    const rec = d.record || {};
    const rows = MY_PERSONAL_VIEW
      .filter(([k]) => rec[k])
      .map(([k, icon, label]) => {
        const raw = rec[k];
        const val = (MY_PERSONAL_LABELS[k] && MY_PERSONAL_LABELS[k][raw]) || raw;
        return `<div style="display:flex;justify-content:space-between;gap:8px;">
          <span style="color:var(--color-text-muted);white-space:nowrap;">${icon} ${esc(label)}</span>
          <span style="color:var(--color-text);text-align:end;word-break:break-word;">${esc(String(val))}</span>
        </div>`;
      });

    host.innerHTML = rows.length
      ? rows.join('')
      : `<div style="color:var(--color-text-muted);">لسه مدخلتش بياناتك —
         دوس <b>🗂️ ملفي ومستنداتي</b> فوق.</div>`;

    // الملفات معروضة هنا مباشرة — الروابط موقّعة من السيرفر فبتفتح على طول
    const docs = d.documents || [];
    const dw = $('#ma-docs-wrap');
    const dh = $('#ma-docs');
    if (dw && dh) {
      if (docs.length) {
        dh.innerHTML = docs.map(doc => `
          <div style="display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:8px;
                      background:var(--color-surface);border:1px solid var(--color-divider);">
            <span>${(PR_DOC_LABELS[doc.category]||'📎').split(' ')[0]}</span>
            <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(doc.title||doc.file_name||'مستند')}</span>
            <button type="button" title="عرض" class="btn btn-ghost btn-sm" style="padding:2px 8px;"
                    ${__on('click', () => { viewFile((esc(doc.file_url)),(esc(doc.title||doc.file_name||'مستند'))) })}>👁️</button>
            <a href="${esc(doc.file_url)}" download title="تحميل" class="btn btn-ghost btn-sm" style="padding:2px 8px;">⬇️</a>
          </div>`).join('');
        dw.classList.remove('hidden');
      } else {
        dw.classList.add('hidden');
      }
    }
    wrap.classList.remove('hidden');
  } catch (e) {
    // الملف الشخصي مش متاح (صلاحيات أو مفيش سجل) — نخفي القسم بدل ما نطلّع خطأ
    wrap.classList.add('hidden');
  }
}

async function loadMyAccount(){
  try {
    const days = $('#ma-days')?.value || '7';
    const [me, st] = await Promise.all([
      api('/api/me'),
      api('/api/me/stats?days=' + days).catch(() => ({ stats:{} })),
    ]);
    const e = me.employee || {};
    _myEmp = e;
    const name = e.full_name || e.email || '—';
    $('#ma-name').textContent = name;
    $('#ma-email').textContent = e.email || '—';
    const ci = [];
    if (e.job_title) ci.push(esc(e.job_title));
    if (e.phone) ci.push('📱 ' + esc(e.phone));
    if (e.work_email) ci.push('✉️ ' + esc(e.work_email));
    if (e.brn_number) ci.push('BRN ' + esc(e.brn_number));
    const ciEl = $('#ma-contact');
    if (ciEl) ciEl.innerHTML = ci.length ? ci.join('<br>') : '<span style="color:var(--color-warning);">⚠️ اكمل بياناتك — بتظهر للعميل في العروض</span>';
    $('#ma-role').textContent = ROLE_LABELS_AR[e.role] || e.role || '—';
    $('#ma-level').textContent = 'المستوى ' + (e.level ?? 1) + (e.title ? ' · ' + e.title : '');
    $('#ma-xp').textContent = Number(e.total_xp||0).toLocaleString();
    $('#ma-coins').textContent = Number(e.syb_coins||0).toLocaleString();
    $('#ma-deals').textContent = Number(e.total_deals||0).toLocaleString();
    const av = $('#ma-avatar');
    if (e.avatar_url) av.innerHTML = `<img src="${esc(e.avatar_url)}" style="width:100%;height:100%;object-fit:cover;" alt="" />`;
    else { av.textContent = (name.trim().charAt(0)||'؟').toUpperCase(); if (e.avatar_color) av.style.background = e.avatar_color; }

    loadMyPersonalCard(e.id);

    const s = st.stats || {};
    $('#ma-stats').innerHTML = [
      ['💬', s.messages_sent||0, 'رسائل'],
      ['📞', s.calls_made||0, 'مكالمات'],
      ['🤝', s.meetings_booked||0, 'اجتماعات'],
      ['🏆', s.deals_closed||0, 'صفقات'],
    ].map(([i,v,l]) => `<div class="ma-stat"><div style="font-size:20px;">${i}</div><div class="v" style="color:var(--color-primary);">${Number(v).toLocaleString()}</div><div class="l">${l}</div></div>`).join('');

    loadMyTasks();
  } catch (err) {
    $('#ma-stats').innerHTML = `<div style="grid-column:1/-1;color:var(--color-danger);padding:var(--space-4);text-align:center;">${esc(err.message)}</div>`;
  }
}

function setMyTaskTab(tab, btn){
  _myTaskTab = tab;
  document.querySelectorAll('#ma-tab-pending,#ma-tab-completed').forEach(b=>b.classList.toggle('active', b===btn));
  loadMyTasks();
}

async function loadMyTasks(){
  const wrap = $('#ma-tasks'); if (!wrap) return;
  try {
    const d = await api('/api/quests?status=' + _myTaskTab);
    const tasks = d.quests || [];
    if (!tasks.length) { wrap.innerHTML = _emptyMsg(_myTaskTab==='pending' ? 'مفيش مهام حالية 🎉' : 'مفيش مهام مكتملة'); return; }
    wrap.innerHTML = tasks.map(t => {
      const done = t.status === 'completed';
      const due = t.due_at ? new Date(t.due_at) : null;
      const overdue = due && !done && due < new Date();
      const rewards = [];
      if (t.xp_reward) rewards.push(`+${t.xp_reward} XP`);
      if (t.coin_reward) rewards.push(`+${t.coin_reward} 🪙`);
      return `<div class="ma-task ${done?'done':''}">
        ${done ? '<span style="font-size:18px;">✅</span>'
               : `<button ${__on('click', () => { completeMyTask((t.id)) })} title="إنهاء" style="width:22px;height:22px;border-radius:50%;border:2px solid var(--color-primary);background:transparent;cursor:pointer;flex-shrink:0;"></button>`}
        <div style="flex:1;min-width:0;">
          <div class="t" style="font-weight:var(--fw-semibold);color:var(--color-text);font-size:var(--fs-sm);">${esc(t.title||'مهمة')}</div>
          <div style="font-size:var(--fs-xs);color:var(--color-text-muted);margin-top:2px;">
            ${t.leads?.name ? '👤 '+esc(t.leads.name)+' · ' : ''}
            ${due ? `<span style="color:${overdue?'var(--color-danger)':'inherit'};">📅 ${due.toLocaleDateString(LOC())}${overdue?' (متأخرة)':''}</span>` : ''}
            ${rewards.length ? ' · '+rewards.join(' ') : ''}
          </div>
        </div>
        <button ${__on('click', () => { deleteMyTask((t.id)) })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);" title="حذف">🗑️</button>
      </div>`;
    }).join('');
  } catch (e) { wrap.innerHTML = `<div style="color:var(--color-danger);padding:var(--space-3);">${esc(e.message)}</div>`; }
}

async function addMyTask(ev){
  ev.preventDefault();
  const title = $('#ma-task-title').value.trim(); if (!title) return;
  const due = $('#ma-task-due').value;
  try {
    await api('/api/quests', { method:'POST', body: { title, ...(due ? { due_at: due } : {}) } });
    $('#ma-task-title').value = ''; $('#ma-task-due').value = '';
    toast('✅ اتضافت المهمة'); if (_myTaskTab !== 'pending') { _myTaskTab='pending'; document.getElementById('ma-tab-pending')?.classList.add('active'); document.getElementById('ma-tab-completed')?.classList.remove('active'); }
    loadMyTasks();
  } catch (e) { toast(e.message, 'error'); }
}
async function completeMyTask(id){
  try { await api(`/api/quests/${id}/complete`, { method:'POST' }); toast('🎉 تمت المهمة'); loadMyAccount(); }
  catch (e) { toast(e.message, 'error'); }
}
async function deleteMyTask(id){
  if (!confirm('حذف المهمة؟')) return;
  try { await api('/api/quests/'+id, { method:'DELETE' }); toast('اتحذفت'); loadMyTasks(); }
  catch (e) { toast(e.message, 'error'); }
}

// ── Profile / password modals ──
let _myEmp = {};
function showMyProfileModal(){
  const e = _myEmp || {};
  $('#ma-edit-name').value = e.full_name || '';
  $('#ma-edit-job').value = e.job_title || '';
  $('#ma-edit-phone').value = e.phone || '';
  $('#ma-edit-wa').value = e.whatsapp || '';
  $('#ma-edit-wmail').value = e.work_email || '';
  $('#ma-edit-brn').value = e.brn_number || '';
  document.getElementById('my-profile-modal')?.classList.remove('hidden');
}
function hideMyProfileModal(){ document.getElementById('my-profile-modal')?.classList.add('hidden'); }

// نصغّر الصورة في المتصفح قبل الرفع (الـ API بيقبل data URL أقل من 400KB)
function _shrinkImage(file, max = 320){
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onerror = () => reject(new Error('تعذّر قراءة الصورة'));
    fr.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('صورة غير صالحة'));
      img.onload = () => {
        const scale = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement('canvas');
        c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        resolve(c.toDataURL('image/jpeg', 0.85));
      };
      img.src = fr.result;
    };
    fr.readAsDataURL(file);
  });
}

async function submitMyProfile(ev){
  ev.preventDefault();
  try {
    const body = {
      full_name: $('#ma-edit-name').value.trim(),
      job_title: $('#ma-edit-job').value.trim(),
      phone: $('#ma-edit-phone').value.trim(),
      whatsapp: $('#ma-edit-wa').value.trim(),
      work_email: $('#ma-edit-wmail').value.trim(),
      brn_number: $('#ma-edit-brn').value.trim(),
    };
    const f = $('#ma-edit-avatar').files && $('#ma-edit-avatar').files[0];
    if (f) body.avatar = await _shrinkImage(f);
    await api('/api/me/profile', { method:'PATCH', body });
    toast('✅ اتحدّثت بياناتك'); hideMyProfileModal();
    $('#ma-edit-avatar').value = '';
    loadMyAccount();
  } catch (e) { toast(e.message, 'error'); }
}
function showMyPasswordModal(){ document.getElementById('my-password-modal')?.classList.remove('hidden'); }
function hideMyPasswordModal(){ document.getElementById('my-password-modal')?.classList.add('hidden'); }
async function submitMyPassword(ev){
  ev.preventDefault();
  const p1 = $('#ma-pw1').value, p2 = $('#ma-pw2').value;
  if (p1 !== p2) { toast('كلمتا السر مش متطابقتين', 'error'); return; }
  if (p1.length < 8) { toast('كلمة السر لازم 8 حروف على الأقل', 'error'); return; }
  try {
    await api('/api/auth/password/update', { method:'POST', body:{ new_password: p1 } });
    toast('✅ اتغيّرت كلمة السر'); hideMyPasswordModal(); $('#ma-pw1').value=''; $('#ma-pw2').value='';
  } catch (e) { toast(e.message, 'error'); }
}

// ============================================================
// لوحة الحسابات الاحترافية (3 تابات)
// ============================================================
// [اسم, لون, أيقونة] — الأيقونات والفئات الناقصة اتنقلوا من وحدة الحسابات الديمو
const ACC_CAT = {
  // مصروفات
  salary:['رواتب','#3B82F6','👥'], rent:['إيجار','#8B5CF6','🏢'], marketing:['تسويق','#EC4899','📣'],
  ads:['إعلانات','#F59E0B','📢'], commissions:['عمولات','#F59E0B','💰'], subscriptions:['اشتراكات','#06B6D4','🖥️'],
  utilities:['فواتير','#EF4444','💡'], transport:['مواصلات','#10B981','🚗'], hospitality:['ضيافة','#A855F7','☕'],
  government:['رسوم حكومية','#64748B','🏛️'], office:['مكتب','#0EA5E9','🗄️'],
  maintenance:['صيانة','#F97316','🔧'], misc:['متنوع','#F43F5E','📦'], other:['أخرى','#94A3B8','➕'],
  // إيرادات
  sale_commission:['عمولة بيع','#22C55E','🏠'], rent_commission:['عمولة إيجار','#0D9488','🔑'],
  management_fee:['رسوم إدارة','#F59E0B','📋'],
};
const PAY_METHODS = { bank_transfer:'تحويل بنكي', card:'بطاقة', cash:'نقدي', cheque:'شيك', direct_debit:'خصم مباشر' };
const LEDGER_STATUS = { paid:['مدفوع','badge-success'], pending:['معلّق','badge-warning'], cancelled:['ملغي','badge-muted'] };
const catLabel = (c) => (ACC_CAT[c] ? ACC_CAT[c][0] : (c || 'أخرى'));
const catColor = (c) => (ACC_CAT[c] ? ACC_CAT[c][1] : '#94A3B8');
const catIcon  = (c) => (ACC_CAT[c] && ACC_CAT[c][2] ? ACC_CAT[c][2] : '•');
const ACC_PER_PAGE = 15;
// تاريخ بصيغة مقروءة: "8 يوليو 2026"
const _AR_MONTHS = ['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
function accDate(iso){
  if (!iso) return '—';
  const p = String(iso).slice(0,10).split('-');
  if (p.length < 3) return iso;
  return `${+p[2]} ${_AR_MONTHS[+p[1]-1] || p[1]} ${p[0]}`;
}
const _acc = { tab:'overview', expData:null, revData:null, expStatus:'', revStatus:'',
               editExp:null, editRev:null, expPage:1, revPage:1 };

function setAccTab(tab){
  _acc.tab = tab;
  document.querySelectorAll('.acc-subtab').forEach(b => b.classList.toggle('active', b.dataset.acctab === tab));
  ['overview','expenses','revenue'].forEach(p => document.getElementById('acc-'+p)?.classList.toggle('hidden', p !== tab));
  if (tab === 'overview') loadAccOverview();
  else if (tab === 'expenses') loadAccExpenses();
  else loadAccRevenue();
}
function loadAccounts(){ setAccTab(_acc.tab || 'overview'); }

// ── OVERVIEW ──
async function loadAccOverview(){
  try {
    const ov = await api('/api/accounts/ledger-overview');
    const k = ov.kpis || {};
    const momTxt = (v) => v==null ? '' : `<span style="color:${v>=0?'var(--color-success)':'var(--color-danger)'};font-size:var(--fs-xs);">▲ ${v>=0?'+':''}${v}% عن الشهر السابق</span>`;
    document.getElementById('acc-ov-banner').innerHTML = `
      <div style="padding:var(--space-4);border-radius:12px;background:${k.net_profit>=0?'rgba(34,197,94,.12)':'rgba(239,68,68,.12)'};border:1px solid ${k.net_profit>=0?'rgba(34,197,94,.4)':'rgba(239,68,68,.4)'};font-weight:var(--fw-bold);color:var(--color-text);">
        ${k.net_profit>=0?'✅ الشركة رابحة':'⚠️ الشركة خاسرة'} خلال الفترة المحددة — صافي الربح: ${_fmtAED(k.net_profit)} د.إ</div>`;
    document.getElementById('acc-ov-kpis').innerHTML = [
      `<div class="kpi-card"><div class="kpi-label">إجمالي الإيرادات ›</div><div class="kpi-value" style="color:var(--color-primary);">${_fmtAED(k.revenue_total)} <span style="font-size:var(--fs-md);">د.إ</span></div>${momTxt(k.revenue_mom)}</div>`,
      `<div class="kpi-card"><div class="kpi-label">إجمالي المصروفات ›</div><div class="kpi-value" style="color:var(--color-danger);">${_fmtAED(k.expense_total)} <span style="font-size:var(--fs-md);">د.إ</span></div>${momTxt(k.expense_mom)}</div>`,
      `<div class="kpi-card"><div class="kpi-label">صافي الربح</div><div class="kpi-value" style="color:${k.net_profit>=0?'var(--color-primary)':'var(--color-danger)'};">${_fmtAED(k.net_profit)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-success);">▲ ${k.net_profit>=0?'ربح':'خسارة'}</span></div>`,
      `<div class="kpi-card"><div class="kpi-label">مبالغ معلّقة</div><div class="kpi-value" style="color:var(--color-warning);">${_fmtAED(k.pending_total)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-text-muted);">وارد ${_fmtAED(k.revenue_pending)} · صادر ${_fmtAED(k.expense_pending)}</span></div>`,
    ].join('');
    renderAccDonut(ov.expense_by_category || {});
    renderAccLine(ov.monthly || []);
    const labelRow = (x, color, total) => {
      const pct = total>0 ? Math.round(x.amount/total*100) : 0;
      return `<div>
        <div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);"><span style="color:var(--color-text);">${esc(x.label)}</span><span style="font-family:var(--font-mono);color:${color};font-weight:var(--fw-bold);">${_fmtAED(x.amount)} د.إ · ${pct}%</span></div>
        <div style="height:6px;background:var(--color-divider);border-radius:99px;margin-top:4px;overflow:hidden;"><div style="height:100%;width:${pct}%;background:${color};"></div></div></div>`;
    };
    const revLabels = ov.revenue_by_label || [], expLabels = ov.expense_by_label || [];
    document.getElementById('acc-ov-rev-labels').innerHTML = revLabels.length ? revLabels.map(x => labelRow(x, 'var(--color-success)', k.revenue_total)).join('') : _emptyMsg('لا توجد إيرادات');
    document.getElementById('acc-ov-exp-labels').innerHTML = expLabels.length ? expLabels.map(x => labelRow(x, 'var(--color-danger)', k.expense_total)).join('') : _emptyMsg('لا توجد مصروفات');
  } catch (e) {
    document.getElementById('acc-ov-kpis').innerHTML = `<div style="grid-column:1/-1;color:var(--color-danger);padding:var(--space-4);text-align:center;">${esc(e.message)}</div>`;
  }
}
function renderAccDonut(byCat){
  const ctx = document.getElementById('acc-donut'); if (!ctx) return;
  const entries = Object.entries(byCat).sort((a,b)=>b[1]-a[1]);
  if (window._accDonut) window._accDonut.destroy();
  if (!entries.length) { ctx.getContext('2d').clearRect(0,0,ctx.width,ctx.height); return; }
  window._accDonut = new Chart(ctx, {
    type:'doughnut',
    data:{ labels: entries.map(e=>catLabel(e[0])), datasets:[{ data: entries.map(e=>e[1]), backgroundColor: entries.map(e=>catColor(e[0])), borderWidth:0 }] },
    options:{ responsive:true, maintainAspectRatio:false, cutout:'62%', plugins:{ legend:{ position:'bottom', labels:{ color:getComputedStyle(document.body).getPropertyValue('--color-text-muted'), font:{size:11}, boxWidth:12 } } } },
  });
}
function renderAccLine(monthly){
  const ctx = document.getElementById('acc-line'); if (!ctx) return;
  if (window._accLine) window._accLine.destroy();
  const labels = monthly.map(m => { const [y,mo]=m.month.split('-'); return ['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'][+mo]||m.month; });
  window._accLine = new Chart(ctx, {
    type:'line',
    data:{ labels, datasets:[
      { label:'إيرادات', data: monthly.map(m=>m.revenue), borderColor:'#22C55E', backgroundColor:'rgba(34,197,94,.12)', fill:true, tension:.4 },
      { label:'مصروفات', data: monthly.map(m=>m.expenses), borderColor:'#EF4444', backgroundColor:'rgba(239,68,68,.12)', fill:true, tension:.4 },
    ]},
    options:{ responsive:true, maintainAspectRatio:false, plugins:{ legend:{ labels:{ color:getComputedStyle(document.body).getPropertyValue('--color-text-muted') } } }, scales:{ y:{ ticks:{ color:'#94A3B8' } }, x:{ ticks:{ color:'#94A3B8' } } } },
  });
}

// ── LEDGER TABLES (expenses + revenue) ──
function setLedgerStatus(kind, st, btn){
  _acc[kind==='expense'?'expStatus':'revStatus'] = st;
  btn.parentElement.querySelectorAll('.acc-chip').forEach(b=>b.classList.toggle('active', b===btn));
  kind==='expense' ? loadAccExpenses() : loadAccRevenue();
}
async function loadAccExpenses(){
  try {
    const qs = new URLSearchParams();
    if (_acc.expStatus) qs.set('status', _acc.expStatus);
    const mo = $('#exp-month-filter')?.value; if (mo) qs.set('month', mo);
    const d = await api('/api/expenses?' + qs.toString());
    _acc.expData = d;
    $('#acc-exp-kpis').innerHTML = _ledgerKpis(d, 'مصروف');
    _fillCatFilter('#exp-cat-filter', d.by_category);
    renderExpensesTable();
  } catch(e){ $('#acc-exp-body').innerHTML = `<tr><td colspan="8" style="color:var(--color-danger);text-align:center;padding:var(--space-4);">${esc(e.message)}</td></tr>`; }
}
async function loadAccRevenue(){
  try {
    const qs = new URLSearchParams();
    if (_acc.revStatus) qs.set('status', _acc.revStatus);
    const mo = $('#rev-month-filter')?.value; if (mo) qs.set('month', mo);
    const d = await api('/api/revenues?' + qs.toString());
    _acc.revData = d;
    $('#acc-rev-kpis').innerHTML = _ledgerKpis(d, 'إيراد');
    _fillCatFilter('#rev-cat-filter', d.by_category);
    renderRevenueTable();
  } catch(e){ $('#acc-rev-body').innerHTML = `<tr><td colspan="8" style="color:var(--color-danger);text-align:center;padding:var(--space-4);">${esc(e.message)}</td></tr>`; }
}
function _ledgerKpis(d, word){
  return [
    `<div class="kpi-card"><div class="kpi-label">إجمالي ال${word=='إيراد'?'إيرادات':'مصروفات'}</div><div class="kpi-value" style="color:${word=='إيراد'?'var(--color-success)':'var(--color-danger)'};">${_fmtAED(d.total)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-text-muted);">${d.count||0} عملية</span></div>`,
    `<div class="kpi-card"><div class="kpi-label">مدفوع</div><div class="kpi-value" style="color:var(--color-success);">${_fmtAED(d.paid)} <span style="font-size:var(--fs-md);">د.إ</span></div></div>`,
    `<div class="kpi-card"><div class="kpi-label">معلّق</div><div class="kpi-value" style="color:var(--color-warning);">${_fmtAED(d.pending)} <span style="font-size:var(--fs-md);">د.إ</span></div></div>`,
    `<div class="kpi-card"><div class="kpi-label">عدد العمليات</div><div class="kpi-value" style="color:var(--color-primary);">${d.count||0}</div></div>`,
  ].join('');
}
function _fillCatFilter(sel, byCat){
  const el = $(sel); if (!el) return;
  const cur = el.value;
  el.innerHTML = '<option value="">كل الفئات</option>' + Object.keys(byCat||{}).map(c=>`<option value="${c}">${catLabel(c)}</option>`).join('');
  el.value = cur;
}
function _ledgerRows(rows, kind, dateKey){
  const q = ($('#'+(kind==='expense'?'exp':'rev')+'-search')?.value||'').trim().toLowerCase();
  const cat = $('#'+(kind==='expense'?'exp':'rev')+'-cat-filter')?.value || '';
  let list = rows.filter(r => !cat || r.category===cat);
  // البحث بيشمل البند والفئة والملاحظة واسم اللي أضافه
  if (q) list = list.filter(r => ((r.label||'')+' '+(catLabel(r.category))+' '+(r.note||'')
      +' '+((r.creators&&r.creators.full_name)||'')).toLowerCase().includes(q));
  const tone = kind==='expense' ? 'var(--color-danger)' : 'var(--color-success)';
  const sign = kind==='expense' ? '-' : '';

  // ترقيم الصفحات — 15 في الصفحة عشان القوايم الطويلة ما تتقلش
  const pageKey = kind==='expense' ? 'expPage' : 'revPage';
  const pages = Math.max(1, Math.ceil(list.length / ACC_PER_PAGE));
  if (_acc[pageKey] > pages) _acc[pageKey] = pages;
  const page = _acc[pageKey];
  const shown_rows = list.slice((page-1)*ACC_PER_PAGE, page*ACC_PER_PAGE);

  const body = shown_rows.length ? shown_rows.map(r => {
    const st = LEDGER_STATUS[r.status||'paid'] || LEDGER_STATUS.paid;
    const who = (r.creators && r.creators.full_name) || '—';
    return `<tr>
      <td style="font-size:var(--fs-xs);color:var(--color-text-muted);white-space:nowrap;">${accDate(r[dateKey])}</td>
      <td style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);">${esc(r.label||'—')}</td>
      <td style="font-size:var(--fs-sm);white-space:nowrap;"><span style="margin-inline-end:5px;">${catIcon(r.category)}</span><span class="acc-cat-dot" style="background:${catColor(r.category)};"></span>${catLabel(r.category)}</td>
      <td style="font-size:var(--fs-sm);color:var(--color-text-muted);">${PAY_METHODS[r.payment_method]||'—'}</td>
      <td style="font-size:var(--fs-sm);">${esc(who)}</td>
      <td><span class="badge ${st[1]}">${st[0]}</span></td>
      <td style="text-align:end;font-family:var(--font-mono);font-weight:var(--fw-bold);color:${tone};">${sign}${_fmtAED(r.amount)} د.إ</td>
      <td ${__on('click', (event) => { event.stopPropagation() })} style="white-space:nowrap;">
        <button ${__on('click', () => { (kind==='expense'?`editExpense('${r.id}')`:`editRevenue('${r.id}')`) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
        <button ${__on('click', () => { (kind==='expense'?`deleteExpense('${r.id}')`:`deleteRevenue('${r.id}')`) })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);" title="حذف">🗑️</button>
      </td></tr>`;
  }).join('') : `<tr><td colspan="8" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">لا توجد نتائج</td></tr>`;
  const shown = list.reduce((s,r)=> s + (r.status!=='cancelled'? Number(r.amount||0):0), 0);
  return { body, shown, count:list.length, page, pages };
}
function _accPager(kind, page, pages){
  if (pages <= 1) return '';
  const fn = kind==='expense' ? 'accGoExp' : 'accGoRev';
  return `<div style="display:flex;align-items:center;gap:8px;">
    <button ${__on('click', () => { (fn)((page-1)) })} class="btn btn-secondary btn-sm" ${page<=1?'disabled':''}>السابق</button>
    <span style="font-size:var(--fs-sm);color:var(--color-text-muted);">صفحة ${page} من ${pages}</span>
    <button ${__on('click', () => { (fn)((page+1)) })} class="btn btn-secondary btn-sm" ${page>=pages?'disabled':''}>التالي</button>
  </div>`;
}
function accGoExp(p){ if (p>=1) { _acc.expPage = p; renderExpensesTable(); } }
function accGoRev(p){ if (p>=1) { _acc.revPage = p; renderRevenueTable(); } }

function renderExpensesTable(){
  if (!_acc.expData) return;
  const r = _ledgerRows(_acc.expData.expenses||[], 'expense', 'expense_date');
  $('#acc-exp-body').innerHTML = r.body;
  $('#acc-exp-footer').innerHTML =
    `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <span>إجمالي المعروض: <span style="color:var(--color-danger);">${_fmtAED(r.shown)} د.إ</span> · ${r.count} عملية</span>
      ${_accPager('expense', r.page, r.pages)}
    </div>`;
}
function renderRevenueTable(){
  if (!_acc.revData) return;
  const r = _ledgerRows(_acc.revData.revenues||[], 'revenue', 'entry_date');
  $('#acc-rev-body').innerHTML = r.body;
  $('#acc-rev-footer').innerHTML =
    `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <span>إجمالي المعروض: <span style="color:var(--color-success);">${_fmtAED(r.shown)} د.إ</span> · ${r.count} عملية</span>
      ${_accPager('revenue', r.page, r.pages)}
    </div>`;
}

// ── Expense modal (add/edit) ──
function showExpenseModal(){
  _acc.editExp = null;
  $('#exp-modal-title').textContent = '➕ إضافة مصروف';
  $('#expense-form').reset();
  const d = $('#exp-date'); if (d) d.value = new Date().toISOString().slice(0,10);
  document.getElementById('expense-modal')?.classList.remove('hidden');
}
function editExpense(id){
  const r = (_acc.expData?.expenses||[]).find(x=>x.id===id); if (!r) return;
  _acc.editExp = id;
  $('#exp-modal-title').textContent = '✏️ تعديل مصروف';
  $('#exp-label').value = r.label||''; $('#exp-category').value = r.category||'other';
  $('#exp-amount').value = r.amount||''; $('#exp-method').value = r.payment_method||'bank_transfer';
  $('#exp-status').value = r.status||'paid'; $('#exp-date').value = (r.expense_date||'').slice(0,10);
  document.getElementById('expense-modal')?.classList.remove('hidden');
}
function hideExpenseModal(){ document.getElementById('expense-modal')?.classList.add('hidden'); }
async function submitExpense(ev){
  ev.preventDefault();
  const body = {
    label: $('#exp-label').value || null, category: $('#exp-category').value,
    amount: parseFloat($('#exp-amount').value||'0'), payment_method: $('#exp-method').value,
    status: $('#exp-status').value, expense_date: $('#exp-date').value || null,
  };
  try {
    if (_acc.editExp) await api('/api/expenses/'+_acc.editExp, { method:'PATCH', body });
    else await api('/api/expenses', { method:'POST', body });
    toast('✅ اتسجّل المصروف', 'success'); hideExpenseModal(); loadAccExpenses();
  } catch(e){ toast(e.message, 'error'); }
}
async function deleteExpense(id){
  if (!confirm('حذف المصروف؟')) return;
  try { await api('/api/expenses/'+id, { method:'DELETE' }); toast('اتحذف', 'success'); loadAccExpenses(); }
  catch(e){ toast(e.message, 'error'); }
}

// ── Revenue modal (add/edit) ──
function showRevenueModal(){
  _acc.editRev = null;
  $('#rev-modal-title').textContent = '➕ إضافة إيراد';
  $('#revenue-form').reset();
  const d = $('#rev-date'); if (d) d.value = new Date().toISOString().slice(0,10);
  document.getElementById('revenue-modal')?.classList.remove('hidden');
}
function editRevenue(id){
  const r = (_acc.revData?.revenues||[]).find(x=>x.id===id); if (!r) return;
  _acc.editRev = id;
  $('#rev-modal-title').textContent = '✏️ تعديل إيراد';
  $('#rev-label').value = r.label||''; $('#rev-category').value = r.category||'other';
  $('#rev-amount').value = r.amount||''; $('#rev-method').value = r.payment_method||'bank_transfer';
  $('#rev-status').value = r.status||'paid'; $('#rev-date').value = (r.entry_date||'').slice(0,10);
  document.getElementById('revenue-modal')?.classList.remove('hidden');
}
function hideRevenueModal(){ document.getElementById('revenue-modal')?.classList.add('hidden'); }
async function submitRevenue(ev){
  ev.preventDefault();
  const body = {
    label: $('#rev-label').value || null, category: $('#rev-category').value,
    amount: parseFloat($('#rev-amount').value||'0'), payment_method: $('#rev-method').value,
    status: $('#rev-status').value, entry_date: $('#rev-date').value || null,
  };
  try {
    if (_acc.editRev) await api('/api/revenues/'+_acc.editRev, { method:'PATCH', body });
    else await api('/api/revenues', { method:'POST', body });
    toast('✅ اتسجّل الإيراد', 'success'); hideRevenueModal(); loadAccRevenue();
  } catch(e){ toast(e.message, 'error'); }
}
async function deleteRevenue(id){
  if (!confirm('حذف الإيراد؟')) return;
  try { await api('/api/revenues/'+id, { method:'DELETE' }); toast('اتحذف', 'success'); loadAccRevenue(); }
  catch(e){ toast(e.message, 'error'); }
}

// ── التصدير: Excel و PDF حقيقيين عبر AlSaebXlsx / AlSaebPDF (exports-pro.js)
//    (كان CSV خام + طباعة المتصفح — اتنقل من وحدة الحسابات الديمو)
const ACC_HEADS = ['التاريخ','البند','الفئة','الدفع','أضيف بواسطة','الحالة','المبلغ'];

/** الصفوف بعد تطبيق نفس فلاتر الشاشة — نصدّر اللي المستخدم شايفه فعلاً */
function _ledgerExportRows(kind, forPdf){
  const d = kind==='expense' ? _acc.expData : _acc.revData;
  const all = kind==='expense' ? (d?.expenses||[]) : (d?.revenues||[]);
  const dk = kind==='expense' ? 'expense_date' : 'entry_date';
  const pre = kind==='expense' ? 'exp' : 'rev';
  const q = ($('#'+pre+'-search')?.value||'').trim().toLowerCase();
  const cat = $('#'+pre+'-cat-filter')?.value || '';
  let rows = all.filter(r => !cat || r.category===cat);
  if (q) rows = rows.filter(r => ((r.label||'')+' '+catLabel(r.category)+' '+(r.note||'')
      +' '+((r.creators&&r.creators.full_name)||'')).toLowerCase().includes(q));
  const out = rows.map(r => [
    accDate(r[dk]), r.label||'—', catLabel(r.category),
    PAY_METHODS[r.payment_method]||'—', (r.creators&&r.creators.full_name)||'—',
    (LEDGER_STATUS[r.status||'paid']||['',''])[0],
    forPdf ? (_fmtAED(r.amount)+' د.إ') : Number(r.amount||0),
  ]);
  const total = rows.reduce((s,r)=> s + (r.status!=='cancelled' ? Number(r.amount||0) : 0), 0);
  return { rows: out, total, count: rows.length };
}

function exportLedgerCsv(kind){   // Excel
  if (kind === 'overview') return _exportOverviewFile('xlsx');
  const { rows, total, count } = _ledgerExportRows(kind, false);
  if (!count) { toast('لا توجد بيانات للتصدير', 'error'); return; }
  const title = kind==='expense' ? 'المصروفات' : 'الإيرادات';
  if (window.AlSaebXlsx) {
    AlSaebXlsx(`accounts_${kind}.xlsx`, title, ACC_HEADS, rows, [16,30,16,14,16,10,14]);
  } else {
    const csv = '﻿' + [ACC_HEADS, ...rows].map(r=>r.map(c=>`"${String(c).replace(/"/g,'""')}"`).join(',')).join('\n');
    const b = new Blob([csv], {type:'text/csv;charset=utf-8;'});
    const a = document.createElement('a'); a.href=URL.createObjectURL(b); a.download=kind+'.csv'; a.click(); URL.revokeObjectURL(a.href);
  }
  toast(`✅ اتصدّر ${count} سجل — الإجمالي ${_fmtAED(total)} د.إ`);
}

function exportLedgerPdf(kind){
  if (kind === 'overview') return _exportOverviewFile('pdf');
  const { rows, total, count } = _ledgerExportRows(kind, true);
  if (!count) { toast('لا توجد بيانات للتصدير', 'error'); return; }
  const title = kind==='expense' ? 'تقرير المصروفات' : 'تقرير الإيرادات';
  if (window.AlSaebPDF) {
    AlSaebPDF(title, '', ACC_HEADS, rows, [`الإجمالي: ${_fmtAED(total)} د.إ`, `عدد السجلات: ${count}`]);
  } else { window.print(); }
}

/** ملخص النظرة العامة: إجماليات + تفصيل حسب البند للاتنين */
function _exportOverviewFile(kind){
  const E = _ledgerExportRows('expense', false), R = _ledgerExportRows('revenue', false);
  const net = R.total - E.total;
  const byCat = (which) => {
    const d = which==='expense' ? _acc.expData : _acc.revData;
    const m = (d && d.by_category) || {};
    return Object.entries(m).sort((a,b)=>b[1]-a[1]);
  };
  const H = ['البند','القيمة'];
  const rows = [
    ['إجمالي الإيرادات', _fmtAED(R.total)+' د.إ'],
    ['إجمالي المصروفات', _fmtAED(E.total)+' د.إ'],
    ['صافي الربح',       _fmtAED(net)+' د.إ'],
    ['', ''], ['الإيرادات حسب الفئة', ''],
    ...byCat('revenue').map(([c,v]) => ['   '+catLabel(c), _fmtAED(v)+' د.إ']),
    ['', ''], ['المصروفات حسب الفئة', ''],
    ...byCat('expense').map(([c,v]) => ['   '+catLabel(c), _fmtAED(v)+' د.إ']),
  ];
  const title = 'ملخص الحسابات';
  if (kind === 'xlsx' && window.AlSaebXlsx) AlSaebXlsx('accounts_summary.xlsx', title, H, rows, [34,22]);
  else if (window.AlSaebPDF) AlSaebPDF(title, '', H, rows, [`صافي الربح: ${_fmtAED(net)} د.إ`]);
  else window.print();
}

function exportAccountsCsv(){ exportLedgerCsv('overview'); }  // توافق مع اللوحة القديمة

async function loadSolIT() {
  // System health — most data is computed/mocked since no central health endpoint
  try {
    const onl = await api('/api/admin/online-users').catch(() => ({ count: 0, active_count: 0 }));
    $('#solit-kpis').innerHTML = _kpiHtml([
      { label: 'الموظفين أونلاين', value: onl.active_count || 0, color: 'var(--color-success)', sub: `${onl.count || 0} إجمالي` },
      { label: 'حالة الـ API', value: 'OK', color: 'var(--color-success)', sub: 'كل الـ endpoints شغالة' },
      { label: 'قاعدة البيانات', value: 'OK', color: 'var(--color-success)', sub: 'Supabase متصلة' },
      { label: 'WhatsApp', value: 'متصل', color: 'var(--color-success)', sub: 'Webhook نشط' },
    ]);
    $('#solit-services').innerHTML = [
      { name: '🌐 Flask Backend', status: 'تشغيل', ok: true },
      { name: '🗄️ Supabase PostgreSQL', status: 'متصل', ok: true },
      { name: '💬 WhatsApp Webhook', status: 'مستقبل', ok: true },
      { name: '🤖 OpenAI', status: 'يعمل', ok: true },
      { name: '🔔 Web Push (VAPID)', status: 'مفعل', ok: true },
      { name: '📡 القنوات اللحظية', status: 'مفتوحة', ok: true },
    ].map(s => `
      <div style="display:flex; align-items:center; justify-content:space-between; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider);">
        <span style="font-size: var(--fs-sm); color: var(--color-text);">${esc(s.name)}</span>
        <span class="badge ${s.ok ? 'badge-success' : 'badge-danger'}">${s.ok ? '●' : '○'} ${s.status}</span>
      </div>`).join('');
  } catch (e) {
    $('#solit-kpis').innerHTML = `<div style="grid-column: 1/-1; color: var(--color-danger); padding: var(--space-4); text-align: center;">${esc(e.message)}</div>`;
  }
}

// ============================================================
// INTEGRATIONS (Phase 5) — generic integration management page
// ============================================================

const INTEGRATIONS = {
  propertyfinder: {
    icon: '🏘️', name: 'Property Finder', color: '#EE2E24',
    desc: 'مزامنة الإعلانات وسحب الـ leads من منصة Property Finder تلقائياً.',
    fields: [
      { key: 'pf_xml_url', label: 'رابط الـ XML Feed الخاص بك (لإرسال العقارات)', value: 'PF_XML_URL_PLACEHOLDER', readonly: true },
      { key: 'pf_api_key', label: 'API Key', placeholder: 'أدخل الـ API Key' },
      { key: 'pf_account', label: 'Account ID', placeholder: 'pf-xxxxxx' }
    ],
    docs: 'https://www.propertyfinder.ae/en/pages/api', connected: false,
  },
  bayut: {
    icon: '🏢', name: 'Bayut', color: '#3F1D5A',
    desc: 'سحب الاستفسارات من إعلانات Bayut مباشرة للـ pipeline.',
    fields: [
      { key: 'by_xml_url', label: 'رابط الـ XML Feed الخاص بك (لإرسال العقارات)', value: 'BY_XML_URL_PLACEHOLDER', readonly: true },
      { key: 'by_api_key', label: 'Bayut API Key', placeholder: 'bk_xxxxx' },
      { key: 'by_listing_id', label: 'Listing ID', placeholder: 'اختياري' }
    ],
    docs: 'https://www.bayut.com/', connected: false,
  },
  dubizzle: {
    icon: '🏷️', name: 'Dubizzle', color: '#622D8C',
    desc: 'إدارة الإعلانات والاستفسارات من Dubizzle من مكان واحد.',
    fields: [{ key: 'dz_account_email', label: 'إيميل الحساب', placeholder: 'your@dubizzle.com' }, { key: 'dz_token', label: 'API Token', placeholder: 'token...' }],
    docs: 'https://www.dubizzle.com/', connected: false,
  },
  meta: {
    icon: '📘', name: 'Meta Ads (Facebook + Instagram)', color: '#1877F2',
    desc: 'ربط Lead Ads على Facebook و Instagram عشان الـ leads تيجي تلقائياً.',
    fields: [{ key: 'meta_page_id', label: 'Page ID', placeholder: '1234567890' }, { key: 'meta_token', label: 'Access Token', placeholder: 'EAAxxxxx' }],
    docs: 'https://developers.facebook.com/docs/marketing-api/guides/lead-ads', connected: false,
  },
  google: {
    icon: '🔍', name: 'Google Ads', color: '#4285F4',
    desc: 'ربط حملات Google Ads ومتابعة أداء الكلمات المفتاحية.',
    fields: [{ key: 'gads_customer_id', label: 'Customer ID', placeholder: '123-456-7890' }, { key: 'gads_token', label: 'OAuth Token', placeholder: 'ya29...' }],
    docs: 'https://developers.google.com/google-ads/api/docs/start', connected: false,
  },
  calendar: {
    icon: '📅', name: 'Google Calendar', color: '#34A853',
    desc: 'مزامنة المعاينات والاجتماعات مع Google Calendar.',
    fields: [{ key: 'gcal_account', label: 'حساب Google', placeholder: 'admin@yourdomain.com' }],
    docs: 'https://developers.google.com/calendar', connected: false,
  },
  zapier: {
    icon: '⚡', name: 'Zapier', color: '#FF4F00',
    desc: 'ربط AL SAEB بآلاف التطبيقات عبر Zapier triggers و actions.',
    fields: [{ key: 'zap_webhook_url', label: 'Webhook URL', placeholder: 'https://hooks.zapier.com/...' }],
    docs: 'https://zapier.com/apps', connected: false,
  },
  whatsapp: {
    icon: '💬', name: 'WhatsApp Business', color: '#25D366',
    desc: 'إرسال الرسائل، استلام الردود، وإدارة محادثات الـ leads عبر WhatsApp Business API.',
    fields: [{ key: 'wa_phone_id', label: 'Phone Number ID', placeholder: 'موجود في .env', readonly: true }, { key: 'wa_token', label: 'Access Token', placeholder: 'موجود في .env', readonly: true }],
    docs: 'https://developers.facebook.com/docs/whatsapp', connected: true,
  },
};

function selectIntTab(key) {
  document.querySelectorAll('.int-panel').forEach(p => {
    p.style.display = (p.id === `int-${key}-mount`) ? 'block' : 'none';
  });
  document.querySelectorAll('[data-inttab]').forEach(t => t.classList.toggle('active', t.dataset.inttab === key));
  renderIntegrationPage(key);
}

function loadIntegrationsPage() {
  const key = window._intDefaultTab || 'propertyfinder';
  window._intDefaultTab = null;
  selectIntTab(key);
}

function renderIntegrationPage(key) {
  const cfg = INTEGRATIONS[key];
  if (!cfg) return;
  const mount = document.getElementById(`int-${key}-mount`);
  if (!mount) return;
  const isWA = key === 'whatsapp';
  mount.innerHTML = `
    <!-- Header -->
    <div class="flex items-start justify-between gap-4 flex-wrap" style="margin-bottom: var(--space-5);">
      <div class="flex items-start gap-4">
        <div style="width: 64px; height: 64px; border-radius: var(--radius-xl); background: ${cfg.color}1a; color: ${cfg.color}; display:flex; align-items:center; justify-content:center; font-size: 36px; border: 1px solid ${cfg.color}33;">${cfg.icon}</div>
        <div>
          <h1 style="font-size: var(--fs-3xl); font-weight: var(--fw-extrabold); color: var(--color-text); margin: 0; font-family: var(--font-heading);">${esc(cfg.name)}</h1>
          <p style="font-size: var(--fs-sm); color: var(--color-text-muted); margin-top: var(--space-1); max-width: 560px;">${cfg.desc}</p>
        </div>
      </div>
      <span class="badge ${cfg.connected ? 'badge-success' : 'badge-muted'}" style="padding: 6px 12px; font-size: var(--fs-sm);">${cfg.connected ? '● متصل' : '○ غير متصل'}</span>
    </div>

    <!-- KPIs -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-4" style="margin-bottom: var(--space-5);">
      <div class="kpi-card"><div class="kpi-label">الحالة</div><div class="kpi-value" style="color: ${cfg.connected ? 'var(--color-success)' : 'var(--color-text-dim)'}; font-size: var(--fs-2xl);">${cfg.connected ? 'متصل' : 'غير متصل'}</div></div>
      <div class="kpi-card"><div class="kpi-label">Leads مستلمة</div><div class="kpi-value">—</div><div style="font-size: var(--fs-xs); color: var(--color-text-muted);">من هذه القناة</div></div>
      <div class="kpi-card"><div class="kpi-label">آخر مزامنة</div><div class="kpi-value" style="font-size: var(--fs-lg);">—</div><div style="font-size: var(--fs-xs); color: var(--color-text-muted);">لم تتم بعد</div></div>
      <div class="kpi-card"><div class="kpi-label">المعدل اليومي</div><div class="kpi-value">—</div><div style="font-size: var(--fs-xs); color: var(--color-text-muted);">ليد/يوم</div></div>
    </div>

    <div class="grid lg:grid-cols-3 gap-5">
      <!-- Config (left, 2 cols) -->
      <div class="card-v2" style="padding: var(--space-5); grid-column: span 2;">
        <h3 style="font-size: var(--fs-md); font-weight: var(--fw-semibold); margin: 0 0 var(--space-4) 0; color: var(--color-text);">⚙️ إعدادات الربط</h3>
        <div class="space-y-3">
          ${cfg.fields.map(f => {
            const val = f.value === 'PF_XML_URL_PLACEHOLDER' 
              ? window.location.origin + '/api/feeds/propertyfinder'
              : (f.value === 'BY_XML_URL_PLACEHOLDER' ? window.location.origin + '/api/feeds/bayut' : (f.value || ''));
            return `
            <div>
              <label class="field-label">${f.label}</label>
              <div class="flex gap-2">
                <input type="text" class="input flex-1" value="${val}" placeholder="${f.placeholder || ''}" ${f.readonly ? 'readonly style="background: var(--color-bg-alt); cursor: text;"' : ''} />
                ${f.readonly ? `<button ${__on('click', () => { navigator.clipboard.writeText((val)); toast('تم نسخ رابط الـ XML Feed بنجاح!') })} class="btn btn-secondary btn-sm" style="flex-shrink:0;">نسخ</button>` : ''}
              </div>
            </div>`;
          }).join('')}
        </div>
        <div class="flex items-center gap-2 flex-wrap" style="margin-top: var(--space-5);">
          <button ${__on('click', () => { toast('🚧 الـ Connect flow هيتفعّل لما يتعمل OAuth backend') })} class="btn btn-primary btn-sm">
            <span>🔌</span><span>${cfg.connected ? 'إعادة الاتصال' : 'ربط الحساب'}</span>
          </button>
          <button ${__on('click', () => { toast('🔍 الـ Test connection هيتفعّل بعد ضبط الـ credentials') })} class="btn btn-secondary btn-sm">
            <span>🧪</span><span>اختبار الاتصال</span>
          </button>
          ${cfg.connected ? `<button ${__on('click', () => { toast('⚠️ Disconnect غير مفعّل في هذه النسخة') })} class="btn btn-danger-ghost btn-sm"><span>🔓</span><span>قطع الاتصال</span></button>` : ''}
        </div>
      </div>

      <!-- Right column: docs + info -->
      <div class="space-y-4">
        <div class="card-v2" style="padding: var(--space-5);">
          <h3 style="font-size: var(--fs-md); font-weight: var(--fw-semibold); margin: 0 0 var(--space-3) 0;">📚 موارد</h3>
          <a href="${cfg.docs}" target="_blank" rel="noopener" class="btn btn-secondary w-full" style="justify-content: flex-start;">
            <span>📖</span><span>التوثيق الرسمي</span>
          </a>
          ${isWA ? `<button ${__on('click', () => { navigate('bot-chats') })} class="btn btn-secondary w-full" style="justify-content: flex-start; margin-top: var(--space-2);"><span>🤖</span><span>محادثات البوتات</span></button>` : ''}
        </div>
        <div class="card-v2" style="padding: var(--space-5);">
          <h3 style="font-size: var(--fs-md); font-weight: var(--fw-semibold); margin: 0 0 var(--space-3) 0; color: var(--color-warning);">⚠️ ملاحظة</h3>
          <p style="font-size: var(--fs-sm); color: var(--color-text-muted); margin: 0; line-height: var(--lh-relaxed);">
            ${isWA
              ? 'الـ webhook الخاص بـ WhatsApp Business شغال فعلاً من خلال متغيرات البيئة. الإعدادات التفصيلية (templates، broadcast lists) هتيجي قريبا.'
              : 'هذا الـ integration يحتاج تكامل backend (OAuth flow + token storage). الـ UI جاهز بس الـ connect logic لسه ما اتفعلش.'}
          </p>
        </div>
      </div>
    </div>`;
}

// ============================================================
// GO
// ============================================================
// الموقع بيتبعت بعد ما الشاشة تخلص تحميل — بتأخير عشان مايزاحمش
// النداءات اللي المستخدم مستنيها.
setTimeout(() => { try { sendDeviceLocation(); } catch (e) {} }, 4000);

bootstrap();

/* ══════════════════════════════════════════════════════════════════
 *  سجل النشاط — للمالك وحده
 * ══════════════════════════════════════════════════════════════════
 *
 *  اتعمل بعد ما حسين سأل «عمر دخل عمل إيه بالظبط؟» ومكانش فيه
 *  إجابة: النظام كان بيسجّل الأفعال اللي بتدّي XP بس، فاللي يفتح
 *  شاشة ويخرج مكانش بيسيب أي أثر.
 *
 *  ⚠️ الشاشة مخفية عن الأدمن (`OWNER_ONLY`)، والمنع الحقيقي على
 *  المسار (`@check_role(['owner'])`). الإخفاء لوحده ديكور.
 * ══════════════════════════════════════════════════════════════════ */

function _actDays() { return +(document.getElementById('act-days')?.value || 7); }

async function loadActivity() {
  document.getElementById('act-detail')?.classList.add('hidden');
  document.getElementById('act-main')?.classList.remove('hidden');
  const wrap = document.getElementById('act-cards');
  wrap.innerHTML = '<div class="text-slate-500 p-4">⏳ جاري التحميل…</div>';
  try {
    const d = await api(`/api/admin/activity/overview?days=${_actDays()}`);
    const list = d.employees || [];
    if (!list.length) { wrap.innerHTML = '<div class="text-slate-500 p-4">مفيش بيانات.</div>'; return; }

    wrap.innerHTML = list.map(e => {
      const mins = +e.total_minutes || 0;
      const sessions = +e.sessions || 0;
      const acts = +e.real_actions || 0;

      // ⚠️ تلات حالات مختلفة كانت بتتلخبط في واحدة.
      //
      // النسخة الأولى قالت «عمره ما دخل» على ١٥ موظف — وده كذب:
      // عمر دخل الصبح، بس التتبّع بدأ بعده بساعات. رقم غلط زي ده
      // أخطر من مفيش رقم، لأنه بيتقرا كأنه حقيقة ويتبني عليه قرار.
      //
      // `ever_seen` جاي من `employees.last_seen_at` اللي بيتحدّث من
      // يونيو — فهو اللي بيعرف مين دخل فعلاً ومين لأ.
      const never = !e.ever_seen;                    // عمره ما دخل حقًا
      const untracked = e.ever_seen && !sessions;    // دخل قبل التتبّع
      const idle = sessions > 0 && !acts;            // دخل من غير شغل

      const color = never ? 'var(--color-text-dim)'
        : untracked ? 'var(--color-text-muted)'
          : idle ? 'var(--color-warning)' : 'var(--color-success)';
      const badge = never ? 'عمره ما دخل'
        : untracked ? 'قبل بداية التتبّع'
          : idle ? '⚠️ دخل من غير شغل' : `${acts} فعل`;
      return `
      <div ${__on('click', () => openActivityDetail(e.employee_id, e.employee_name))}
           class="card-v2" style="padding:14px;cursor:pointer;border-right:3px solid ${color};">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
          <div>
            <div style="font-weight:700;color:var(--color-text);">${esc(e.employee_name)}</div>
            <div style="font-size:11px;color:var(--color-text-muted);">${esc(e.role)}</div>
          </div>
          <div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap;">
            <div style="text-align:center;">
              <div style="font-size:11px;color:var(--color-text-muted);">جلسات</div>
              <div style="font-weight:700;">${e.sessions || 0}</div>
            </div>
            <div style="text-align:center;">
              <div style="font-size:11px;color:var(--color-text-muted);">إجمالي الوقت</div>
              <div style="font-weight:700;">${mins} د</div>
            </div>
            <div style="text-align:center;">
              <div style="font-size:11px;color:var(--color-text-muted);">آخر ظهور</div>
              <div style="font-weight:700;font-size:12px;">${never ? '—' : esc(new Date(e.last_seen).toLocaleString(LOC()))}</div>
            </div>
            <span class="chip" style="color:${color};border-color:${color};">${badge}</span>
          </div>
        </div>
      </div>`;
    }).join('');
  } catch (e) {
    wrap.innerHTML = `<div class="text-crm-danger p-4">${esc(e.message)}</div>`;
  }
}

async function openActivityDetail(empId, empName) {
  const main = document.getElementById('act-main');
  const box = document.getElementById('act-detail');
  main.classList.add('hidden');
  box.classList.remove('hidden');
  box.innerHTML = '<div class="text-slate-500 p-4">⏳ جاري التحميل…</div>';

  const days = _actDays();
  try {
    const [sess, raw] = await Promise.all([
      api(`/api/admin/activity/sessions/${empId}?days=${days}`),
      api(`/api/admin/activity?employee_id=${empId}&since=${new Date(Date.now() - days * 864e5).toISOString()}&limit=200`),
    ]);
    const sessions = sess.sessions || [];
    const rows = raw.items || [];

    box.innerHTML = `
      <button ${__on('click', () => loadActivity())}
              class="mb-4 text-sm text-crm-primary cursor-pointer">← رجوع لكل الموظفين</button>
      <h2 class="text-2xl font-bold text-crm-primary font-heading mb-1">${esc(empName)}</h2>
      <p class="text-sm text-slate-400 mb-4">آخر ${days} يوم · ${sessions.length} جلسة · ${rows.length} حركة</p>

      <div class="card-v2 p-4 mb-4">
        <div class="text-sm font-semibold text-crm-primary mb-3">الجلسات — دخل امتى وقعد قد إيه</div>
        ${sessions.length ? `<div style="display:grid;gap:8px;">${sessions.map(x => `
          <div style="display:flex;justify-content:space-between;gap:12px;padding:8px 12px;background:var(--color-surface);border:1px solid var(--color-divider);border-radius:8px;flex-wrap:wrap;">
            <span>${esc(new Date(x['بداية']).toLocaleString(LOC()))}</span>
            <span style="color:var(--color-primary);font-weight:600;">${x['دقايق']} دقيقة</span>
            <span style="color:var(--color-text-muted);">${x['طلبات']} حركة</span>
          </div>`).join('')}</div>`
        : '<div class="text-sm text-slate-500">مفيش أي نشاط في الفترة دي.</div>'}
        <div class="text-xs text-slate-500 mt-3">
          ⚠️ المدة <b>نشاط</b> مش وقت فتح المتصفح — الويب مافيهوش «خروج».
          جلسة جديدة بتبدأ بعد فجوة ٣٠ دقيقة سكوت.
        </div>
      </div>

      <div class="card-v2" style="overflow-x:auto;">
        <table class="w-full text-sm">
          <thead><tr class="text-slate-400">
            <th class="p-3 text-right">الوقت</th>
            <th class="p-3 text-right">الطريقة</th>
            <th class="p-3 text-right">المسار</th>
            <th class="p-3 text-right">الحالة</th>
            <th class="p-3 text-right">المدة</th>
            <th class="p-3 text-right">الموقع</th>
          </tr></thead>
          <tbody>${rows.length ? rows.map(r => `
            <tr class="border-t border-slate-700/30"${r.method === '~' ? ' style="opacity:.55"' : ''}>
              <td class="p-3 whitespace-nowrap">${esc(new Date(r.created_at).toLocaleString(LOC()))}</td>
              <td class="p-3">${r.method === '~'
                ? '<span class="chip" title="صف مسترجع من سجل قديم — تقريبي">مسترجع</span>'
                : `<span class="chip">${esc(r.method)}</span>`}</td>
              <td class="p-3" style="font-family:monospace;direction:ltr;text-align:left;">${esc(r.path)}</td>
              <td class="p-3" style="color:${r.status >= 400 ? 'var(--color-danger)' : 'var(--color-success)'}">${r.status ?? '—'}</td>
              <td class="p-3 text-slate-500">${r.duration_ms != null ? r.duration_ms + ' ms' : '—'}</td>
              <td class="p-3">${_locCell(r)}</td>
            </tr>`).join('')
            : '<tr><td colspan="6" class="p-6 text-center text-slate-500">مفيش حركات</td></tr>'}
          </tbody>
        </table>
      </div>`;
  } catch (e) {
    box.innerHTML = `<div class="text-crm-danger p-4">${esc(e.message)}</div>`;
  }
}

/* ══════════════════════════════════════════════════════════════════
 *  إرسال موقع الجهاز — بصمت، لو الإذن ممنوح خلاص
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ **مابيسألش عن الإذن أبدًا.** بيفحص `navigator.permissions`
 *  الأول، ولو الحالة مش `granted` بيسيبها.
 *
 *  السبب عملي مش تجميلي: الواقع بيقول ١٣٧ سجل حضور و**٢ بس** فيهم
 *  إحداثيات — يعني الفريق بيرفض الإذن. ولو سألناهم تاني عند كل فتح
 *  للصفحة، المتصفح بيتعامل مع الرفض المتكرر كـ«رفض دائم» — وساعتها
 *  بنخسر حتى تسجيل الحضور بالموقع، وهو الاستخدام المشروع والمعلن.
 *
 *  يعني: اللي وافق قبل كده موقعه بيوصل بدقة الأمتار. واللي مرفضش،
 *  بنكتفي بالمدينة من الـIP — ومكتوب جنبها إنها تقريبية.
 * ══════════════════════════════════════════════════════════════════ */
async function sendDeviceLocation() {
  try {
    if (!navigator.geolocation || !navigator.permissions) return;
    const st = await navigator.permissions.query({ name: 'geolocation' });
    if (st.state !== 'granted') return;        // ماتسألش — سيبها
    navigator.geolocation.getCurrentPosition(
      p => api('/api/me/location', {
        method: 'POST',
        body: {
          latitude: p.coords.latitude,
          longitude: p.coords.longitude,
          accuracy: Math.round(p.coords.accuracy || 0),
        },
      }).catch(() => {}),
      () => {},
      // `maximumAge` كبير بقصد: قراءة من دقايق كفاية، ومش محتاجين
      // نشغّل الـGPS من جديد ونستهلك بطارية الموظف.
      { enableHighAccuracy: true, timeout: 5000, maximumAge: 300000 });
  } catch { /* الموقع تحسين، مش شرط */ }
}

/* خانة الموقع في سجل النشاط.
 *
 * ⚠️ **الدقتين مفصولتين بالعين مش بالكلام بس.** الـGPS بالأمتار
 * والـIP بالمدينة (٥–٥٠ كم، ومكانه مكان مزوّد الخدمة مش الشخص).
 * لو عرضناهم بنفس الشكل، حد هيبص على «دبي» ويفتكرها دقيقة وياخد
 * قرار على أساسها. عشان كده الـGPS ليه 🎯 ولون، والـIP رمادي
 * ومكتوب جنبه «تقريبي».
 */
function _locCell(r) {
  if (r.location_source === 'gps' && r.latitude != null) {
    const acc = r.accuracy_m ? ` ±${r.accuracy_m}م` : '';
    const url = `https://www.google.com/maps?q=${r.latitude},${r.longitude}`;
    return `<a href="${url}" target="_blank" rel="noopener"
              style="color:var(--color-success);font-weight:600;white-space:nowrap;"
              title="دقيق — من جهاز الموظف">🎯 ${r.latitude.toFixed(5)}, ${r.longitude.toFixed(5)}${acc}</a>`;
  }
  if (r.geo_city || r.geo_country) {
    const place = [r.geo_city, r.geo_country].filter(Boolean).join('، ');
    const isp = r.geo_isp ? ` · ${esc(r.geo_isp)}` : '';
    return `<span style="color:var(--color-text-muted);white-space:nowrap;"
              title="تقريبي من الشبكة — المدينة مش العنوان${isp}">📍 ${esc(place)}
              <span style="font-size:10px;opacity:.7;">(تقريبي)</span></span>`;
  }
  // ما فيش موقع. نفرّق بين سببين عشان اللي بيقرا مايفتكرش إنها عطلة:
  //
  //  • صف مسترجع (`~`): جِه من `rate_limit_log` القديم اللي عمود
  //    الـIP فيه فاضي بالكامل — فمفيش موقع نطلّعه، ومش هيبقى فيه أبدًا.
  //    الموقع الحقيقي بيبدأ يظهر من أول طلب فعلي للموظف بعد التتبّع.
  //  • صف حقيقي من غير IP: نادر (طلب داخلي/خدمة)، نورّي الـIP لو موجود.
  if (r.method === '~') {
    return `<span style="color:var(--color-text-dim);font-size:11px;"
              title="سجل قديم قبل بداية التتبّع — المصدر ماكانش بيخزّن الموقع">غير متاح (سجل قديم)</span>`;
  }
  return `<span class="text-slate-600" title="${esc(r.ip_address || '')}">${r.ip_address ? esc(r.ip_address) : '—'}</span>`;
}
