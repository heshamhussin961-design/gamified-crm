/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 1 من 6
 * ══════════════════════════════════════════════════════════════
 *  ⚠️ الترتيب **مهم**: الأجزاء دي كانت ملف واحد (١٠,٦٣٢ سطر)
 *  واتقسمت عند حدود عناصر أعلى الملف بالترتيب الأصلي. لصقهم
 *  ورا بعض بيرجّع الملف الأصلي بايت ببايت.
 *
 *  · متحرّكش جزء عن مكانه في admin.html.
 *  · متنقلش دالة من جزء لجزء من غير ما تتأكد إن مفيش كود
 *    بيتنفّذ وقت التحميل بينديها من جزء أبكر.
 *  · التقسيم اتعمل بـ tools/split_app_admin.js — شغّله بـ
 *    --check لو غيّرت حاجة في الترتيب.
 * ══════════════════════════════════════════════════════════════ */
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
// ══════════════════════════════════════════════════════════════
//  ختم نسخة البناء
// ══════════════════════════════════════════════════════════════
//
// ⚠️ **في أول الملف عن قصد** — مش جوّه دالة.
//
// النسخة الأولى كانت جوّه دالة تسجيل الإشعارات، واللي بتخرج
// بدري لو المتصفح مش داعم `PushManager`. فالختم كان بيفضل
// `dev` بالظبط على الأجهزة اللي محتاجين نشخّصها.
//
// الرقم هو نفسه رقم `asset()` بتاع الباك إند — بيتغيّر مع كل
// نشر. لو حد شايف سلوك قديم، ده بيقول فورًا إذا كان على نسخة
// قديمة ولا فيه عطل حقيقي.
window.__BUILD = (function () {
  try {
    var el = document.querySelector('script[src*="/static/js/app/01-"]');
    var m = (el && el.src || '').match(/[?&]v=(\d+)/);
    return m ? m[1] : 'dev';
  } catch (e) { return 'dev'; }
})();
console.info('AlSaeb build:', window.__BUILD);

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
// علامة مائية — الشرح في app.py.
// ضغطة زرار اللقطة — الحدود في app.py.
function _watchShotKeys() {
  const hit = (how) => {
    try {
      api('/api/security/screenshot', { method: 'POST',
        body: JSON.stringify({ how: how, page: window._currentView || '' }) });
    } catch (e) {}
  };
  addEventListener('keyup', e => { if (e.key === 'PrintScreen') hit('PrintScreen'); });
  addEventListener('keydown', e => {
    if (e.shiftKey && (e.metaKey || e.ctrlKey)) {
      if (e.key === 'S' || e.key === 's') hit('Win+Shift+S');
      else if ('345'.includes(e.key)) hit('Cmd+Shift+' + e.key);
    }
  });
}

function _paintWatermark(emp) {
  if (!emp || document.getElementById('wm-layer')) return;
  const t = ((emp.full_name || '') + ' · ' + (emp.email || '') + ' · '
    + new Date().toLocaleString('sv').slice(0, 16)).replace(/[<>&]/g, '');
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="440" height="200">'
    + '<text x="0" y="110" transform="rotate(-24 0 110)" font-size="13"'
    + ' fill="rgba(148,163,184,.13)">' + t + '</text></svg>';
  const d = document.createElement('div');
  d.id = 'wm-layer';
  d.style.cssText = 'position:fixed;inset:0;z-index:9998;pointer-events:none;'
    + 'background:url("data:image/svg+xml;utf8,' + encodeURIComponent(svg) + '")';
  document.body.appendChild(d);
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
    // ⚠️ `perms` أخت `employee` في الرد مش جواه، والسطر اللي فوق
    // بيرمي الغلاف ويمسك الموظف بس. من غير النقل ده `perms` بتضيع
    // و`canSeeMarketing()` بترجع للافتراضي (الأدمن بس) — فمحمد
    // العدل كان هيتقفل عليه القسم رغم إن السيرفر مسموح له.
    try {
      const _wrap = res.data || res;
      if (_wrap && _wrap.perms) currentUser.perms = _wrap.perms;
    } catch (e) { /* الافتراضي المقفول هيتصرّف */ }
    const emp = currentUser.employee || currentUser;
    // owner لازم يكون هنا. الباك إند بيعرفه (core.ROLE_ALIASES) بس
    // الواجهة كانت بتقارن بقايمة مكتوبة بالنص — فبتعمل signOut لأي
    // دور جديد وترمي المستخدم بره وهو مصرّح له فعلاً.
    if (!['owner', 'admin', 'manager', 'sales_agent',
         'telesales', 'accountant'].includes(emp.role)) {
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
    try { _paintWatermark(emp); } catch (e) {}
    try { _watchShotKeys(); } catch (e) {}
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

async function loadClientVersions() {
  const wrap = document.getElementById('cv-content');
  if (!wrap) return;
  if (!wrap.children.length) wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">جاري التحميل…</div>';
  try {
    const r = await api('/api/admin/client-versions');
    const emps = r.employees || [];
    const fmtAgo = (iso) => {
      if (!iso) return '—';
      const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
      return mins < 1 ? 'الآن' : (mins < 60 ? mins + ' د' : Math.floor(mins / 60) + ' س');
    };
    wrap.innerHTML = `
      <div class="grid grid-cols-3 gap-3 mb-4">
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">على آخر نسخة</div><div class="text-2xl font-bold" style="color:var(--color-success,#22c55e)">${r.up_to_date || 0}</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">على نسخة قديمة</div><div class="text-2xl font-bold" style="color:var(--color-danger,#ef4444)">${r.outdated || 0}</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">النسخة المنشورة</div><div class="text-sm font-bold" style="color:var(--color-primary)">${esc(r.current_build || '—')}</div></div>
      </div>
      <div class="space-y-2">
        ${emps.length ? emps.map(e => `
          <div class="card-v2" style="padding:12px;display:flex;align-items:center;gap:12px;">
            ${empAvatarHtml(e, 36)}
            <div style="flex:1;min-width:0;">
              <div class="font-semibold text-sm">${esc(e.full_name || '—')}</div>
              <div class="text-xs text-slate-500">آخر ظهور: ${fmtAgo(e.last_seen_at)} · نسخته: ${esc(e.client_build || 'مش معروفة')}</div>
            </div>
            <span class="chip" style="background:${e.up_to_date ? 'rgba(34,197,94,.15)' : 'rgba(239,68,68,.15)'};color:${e.up_to_date ? 'var(--color-success,#22c55e)' : 'var(--color-danger,#ef4444)'};">${e.up_to_date ? '✅ محدّث' : '⚠️ قديم'}</span>
          </div>`).join('') : '<div class="text-slate-500 text-sm p-4 text-center">مفيش حد فتح النظام في آخر ساعة</div>'}
      </div>`;
  } catch (e) {
    wrap.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(e.message || 'حصل خطأ')}</div>`;
  }
}

async function forceRefreshAll() {
  if (!confirm('كل الأجهزة المفتوحة هتعمل تحديث للصفحة خلال دقيقة. تمام؟')) return;
  try {
    await api('/api/admin/force-refresh', { method: 'POST' });
    toast('✅ الأمر اتبعت — الأجهزة هتحدّث خلال دقيقة');
    setTimeout(loadClientVersions, 2000);
  } catch (e) { toast(e.message || 'حصل خطأ', 'error'); }
}

const STATUS_LABELS_MR = { new:'جديد', contacted:'تواصل', interested:'مهتم', meeting_set:'ميتنج', negotiation:'تفاوض', closed_won:'فاز', closed_lost:'خسارة', no_answer:'مردّش', rejected:'مرفوض' };
// ── مركز التقارير ──────────────────────────────────────────────
//
// ⚠️ التصدير هنا بياخد البيانات من السيرفر مش من الجدول المعروض.
// التصديرات القديمة كانت بتقرا الصفحة اللي قدام المستخدم (٢٥ صف)
// وتسمّيها «تقرير» — فالملف بيطلع ناقص من غير ما حد ياخد باله.
let _rcSections = null;

async function loadReportsCenter() {
  const wrap = document.getElementById('rc-list');
  if (!wrap) return;
  if (!wrap.children.length) wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">جاري التحميل…</div>';
  try {
    if (!_rcSections) {
      const r = await api('/api/reports/sections');
      _rcSections = r.sections || [];
    }
    wrap.innerHTML = _rcSections.map(sec => `
      <div class="card-v2" style="padding:16px;display:flex;align-items:center;justify-content:space-between;gap:12px;">
        <div style="min-width:0;">
          <div class="font-bold text-sm">${esc(sec.label)}</div>
          <div class="text-xs text-slate-500" id="rc-c-${esc(sec.key)}">—</div>
        </div>
        <div class="flex gap-2 flex-shrink-0">
          <button class="btn btn-secondary btn-sm rc-pdf" data-k="${esc(sec.key)}" data-l="${esc(sec.label)}">PDF</button>
          <button class="btn btn-secondary btn-sm rc-xls" data-k="${esc(sec.key)}" data-l="${esc(sec.label)}">Excel</button>
        </div>
      </div>`).join('');
    wrap.querySelectorAll('.rc-pdf').forEach(b => b.addEventListener('click',
      () => exportSectionReport(b.dataset.k, b.dataset.l, 'pdf')));
    wrap.querySelectorAll('.rc-xls').forEach(b => b.addEventListener('click',
      () => exportSectionReport(b.dataset.k, b.dataset.l, 'xlsx')));
  } catch (e) {
    wrap.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(e.message || 'حصل خطأ')}</div>`;
  }
}

async function exportSectionReport(key, label, kind) {
  const days = document.getElementById('rc-days')?.value || 90;
  const info = document.getElementById('rc-c-' + key);
  if (info) info.textContent = 'بيجهّز…';
  try {
    const r = await api('/api/reports/section/' + key + '?days=' + days);
    if (!r.rows || !r.rows.length) {
      if (info) info.textContent = 'مفيش بيانات في الفترة دي';
      toast('مفيش بيانات في ' + label, 'warn');
      return;
    }
    if (info) info.textContent = r.count + ' صف';
    const title = 'تقرير ' + label;
    // التوزيعات بتتحط في نفس الملف تحت الجدول — تقرير من غير
    // تجميع بيسيب اللي بيقراه يعدّ بنفسه.
    const groups = r.groups || [];
    if (kind === 'pdf') {
      window.AlSaebPDF(title, 'آخر ' + days + ' يوم', r.headers, r.rows, r.summary || [], groups);
    } else {
      const fname = 'report_' + key + '_' + new Date().toISOString().slice(0, 10) + '.xlsx';
      const rows = r.rows.slice();
      groups.forEach(g => {
        rows.push([]);
        rows.push(['— ' + g.title + ' —']);
        rows.push(g.headers);
        g.rows.forEach(gr => rows.push(gr));
      });
      await window.AlSaebXlsx(fname, title, r.headers, rows);
    }
  } catch (e) {
    if (info) info.textContent = 'فشل';
    toast(e.message || 'حصل خطأ', 'error');
  }
}

async function loadMasterReport() {
  const wrap = document.getElementById('mr-content');
  if (!wrap) return;
  if (!wrap.children.length) wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">جاري التحميل…</div>';
  try {
    const r = await api('/api/reports/master');
    window._masterReportCache = r;
    const f = r.financial || {}, l = r.leads || {}, emps = r.employees || [];
    const profitColor = f.net_profit >= 0 ? 'var(--color-success)' : 'var(--color-danger)';
    wrap.innerHTML = `
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">الإيرادات</div><div class="text-2xl font-bold" style="color:var(--color-primary)">${(f.revenue_total||0).toLocaleString()} د.إ</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">المصروفات</div><div class="text-2xl font-bold" style="color:var(--color-danger)">${(f.expense_total||0).toLocaleString()} د.إ</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">صافي الربح</div><div class="text-2xl font-bold" style="color:${profitColor}">${(f.net_profit||0).toLocaleString()} د.إ</div></div>
        <div class="card-v2" style="padding:16px;"><div class="text-xs text-slate-400">إجمالي الليدز</div><div class="text-2xl font-bold">${(l.total||0).toLocaleString()}</div></div>
      </div>
      <div class="card-v2 mb-4" style="padding:16px;"><div class="font-bold mb-3">الليدز حسب الحالة</div>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-2">
        ${Object.entries(l.by_status || {}).map(([s, c]) => `<div style="padding:10px;border:1px solid var(--color-divider);border-radius:8px;text-align:center;"><div class="text-lg font-bold">${c}</div><div class="text-xs text-slate-400">${STATUS_LABELS_MR[s] || s}</div></div>`).join('')}
        </div>
      </div>
      <div class="card-v2 mb-4" style="padding:16px;"><div class="font-bold mb-3">أداء الموظفين (٣٠ يوم)</div>
        <div class="space-y-2">
        ${emps.map(e => `<div style="display:flex;justify-content:space-between;padding:10px;border:1px solid var(--color-divider);border-radius:8px;">
          <div class="font-semibold">${esc(e.name || '—')}</div>
          <div class="flex gap-4 text-sm flex-wrap"><span>⭐ ${e.xp}</span><span>🤝 ${e.deals} صفقة</span><span>💰 ${e.commission.toLocaleString()} د.إ</span></div>
        </div>`).join('') || '<div class="text-slate-500 text-sm">مفيش بيانات</div>'}
        </div>
      </div>`;
  } catch (e) {
    wrap.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(e.message || 'حصل خطأ')}</div>`;
  }
}

async function loadWeeklyReport() {
  const wrap = document.getElementById('wr-table');
  if (!wrap) return;
  if (!wrap.children.length) wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">جاري التحميل…</div>';
  try {
    const r = await api('/api/reports/weekly-performance');
    const agents = r.agents || [];
    const avg = r.average || {};
    if (!agents.length) { wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">مفيش مندوبين نشطين</div>'; return; }
    const cmp = (v, a) => v >= a ? 'color:var(--color-success)' : 'color:var(--color-danger)';
    wrap.innerHTML = `
      <div class="card-v2 mb-4" style="padding:16px">
        <div class="text-xs text-slate-500 mb-2">متوسط الفريق آخر ٧ أيام</div>
        <div class="flex gap-4 flex-wrap text-sm">
          <div>⭐ ${avg.xp || 0} XP</div>
          <div>🎯 ${avg.actions || 0} حركة</div>
          <div>🤝 ${avg.deals || 0} صفقة</div>
          <div>💰 ${_fmtAED ? _fmtAED(avg.commission || 0) : (avg.commission || 0)} د.إ عمولة</div>
        </div>
      </div>
      <div class="space-y-2">
        ${agents.map(a => `
          <div class="card-v2" style="padding:14px">
            <div class="flex items-center justify-between flex-wrap gap-2">
              <div class="font-bold">${esc(a.name || '—')}</div>
              <div class="flex gap-4 text-sm flex-wrap">
                <span style="${cmp(a.xp, avg.xp)}">⭐ ${a.xp} XP</span>
                <span style="${cmp(a.actions, avg.actions)}">🎯 ${a.actions} حركة</span>
                <span style="${cmp(a.deals, avg.deals)}">🤝 ${a.deals} صفقة</span>
                <span style="${cmp(a.commission, avg.commission)}">💰 ${a.commission.toLocaleString()} د.إ</span>
              </div>
            </div>
          </div>`).join('')}
      </div>`;
  } catch (e) {
    wrap.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(e.message || 'حصل خطأ')}</div>`;
  }
}

async function loadStaffReport() {
  const list = document.getElementById('staff-list');
  const sum = document.getElementById('staff-summary');
  if (!list) return;
  if (!list.children.length) list.innerHTML = '<div class="text-slate-500 text-sm">بحمّل…</div>';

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
                    ${f.at ? fmtDateTime(f.at) : ''}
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
        // ⚠️ **من غير `JSON.stringify` هنا — ده كان الباگ.**
        //
        // `api()` بتعمل `JSON.stringify(opts.body)` بنفسها. لما بعتنا
        // نص متحوّل خلاص، التحويل اتعمل **مرتين**: السيرفر كان بيستلم
        // سترنج جوّه سترنج، فـ`request.json` بترجّع `str` مش `dict`،
        // و`data.get('lead_id')` بترمي AttributeError → 500.
        //
        // النتيجة: **كل** مكالمة المندوب بيسجّلها كانت بتضيع. الرسالة
        // اللي بتطلع «ماتسجّلتش — جرّب تاني»، والمحاولة التانية بتفشل
        // بنفس الطريقة لأن العطل في شكل الطلب مش في الشبكة.
        //
        // ده كان المسار الوحيد في النظام كله اللي بيعمل كده (اتفحصت
        // كل نداءات `api()`) — الباقي بيبعت الكائن زي ما هو.
        await api('/api/actions/call', {
          method: 'POST',
          body: {
            lead_id: leadId,
            outcome: o.value,
            follow_up_at: wrap.querySelector('#co-follow').value || null,
            notes: wrap.querySelector('#co-notes').value || null,
          },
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

  // ⚠️ النسخة **لازم** تبقى في العنوان.
  //
  // من غيرها المتصفح بيشوف نفس الملف للأبد ومابيعملش install
  // جديد، فالكاش القديم عمره ما بيتمسح. بناخد الرقم من وسم
  // `<script>` بتاع الصفحة — نفس رقم `asset()` بتاع الباك إند،
  // يعني بيتغيّر مع كل نشر لوحده.

  const _swv = (document.querySelector('script[src*="/static/js/app/01-"]')
    || {}).src || '';
  const _v = (_swv.match(/[?&]v=(\d+)/) || [])[1] || Date.now();
  const reg = await navigator.serviceWorker.register('/static/sw.js?v=' + _v);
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

// ⚠️ الهامش ١٢٠ ثانية مش ٦٠.
//
// الشكوى كانت «التوكن مش بيتجدد على طول» — والسبب إن ٦٠ ثانية مش
// كفاية على تليفون بشبكة ضعيفة: التوكن بيعدّي الفحص وهو فاضلّه ٥٥
// ثانية، وبعدين الطلب نفسه ياخد ٨ ثواني في الشبكة، ويوصل السيرفر
// وهو على وشك الانتهاء — أو منتهي لو الساعة في التليفون مضبوطة
// بفرق بسيط. الهامش الأوسع بيشيل الحالتين.
const _TOKEN_MARGIN_MS = 120000;

async function _ensureFreshToken() {
  const exp = accessToken ? _tokenExpMs(accessToken) : 0;
  const needs = !accessToken || (exp && exp - Date.now() < _TOKEN_MARGIN_MS);
  if (!needs) return accessToken;
  if (!_refreshing) {
    _refreshing = (async () => {
      try {
        // `getSession` بتجدّد لوحدها لو التوكن منتهي. بننده
        // `refreshSession` بس لو رجعت بتوكن لسه قرّب — يعني المؤقّت
        // كان واقف فعلاً.
        let t = await _freshToken();
        // ⚠️ `!t` مضافة للشرط عن قصد. `getSession` بترجّع `null` لو
        // التخزين اتقفل أو الجلسة اتفكّت — والكود القديم كان بيسيبها
        // كده ويكمّل من غير توكن، فالطلب بيرمي NO_SESSION والمستخدم
        // بيتقفل بره وهو مسجّل دخول فعلاً. `refreshSession` بتشتغل من
        // الـrefresh token اللي لسه في التخزين، فبتنقذ الحالة دي.
        if (supabase?.auth?.refreshSession
            && (!t || _tokenExpMs(t) - Date.now() < _TOKEN_MARGIN_MS)) {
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

// ═══════════════════════════════════════════════════════════════
//  رقم الجهاز — بيتبعت مع كل طلب
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ ليه ده مهم: حدود المعدّل على السيرفر كانت **لكل حساب**. الموظف
//  اللي فاتح النظام على الموبايل والكمبيوتر كان الجهازين بياكلوا حصة
//  بعض، والنتيجة 429 على واحد منهم — والشاشة بتقف من غير أي رسالة.
//  ده اللي كان شكله «الحساب مش بيفتح على أكتر من جهاز».
//
//  الرقم عشوائي وبيتخزّن مرة واحدة، ومالوش أي علاقة بهوية المستخدم —
//  هو مجرد مفتاح لتفرقة الأجهزة عن بعض. السيرفر بيحتفظ بآخر ٤ أجهزة
//  لكل حساب، والخامس بيزقّ أقدم واحد بره (مش بيتمنع من الدخول).
const DEVICE_ID = (function () {
  try {
    let d = localStorage.getItem('rd_device_id');
    if (!d) {
      d = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random())
        .replace(/[^A-Za-z0-9_-]/g, '').slice(0, 64);
      localStorage.setItem('rd_device_id', d);
    }
    return d;
  } catch (e) {
    // متصفح رافض التخزين (نافذة خاصة) — رقم للجلسة دي بس. أحسن من
    // إن كل الأجهزة تتحسب واحد.
    return 'tmp' + String(Date.now());
  }
})();
window.DEVICE_ID = DEVICE_ID;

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
      'X-Device-Id': DEVICE_ID,
      // نسخة الواجهة اللي التبويب ده محمّل بيها — السيرفر بيسجّلها
      // عشان الأدمن يعرف مين لسه على نسخة قديمة (شاشة «نسخ الأجهزة»).
      ...(_myBuild ? { 'X-App-Build': _myBuild } : {}),
      ...(opts.headers || {}),
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });

  let res = await send(accessToken);

  // ⚠️ 401 بكود `mfa_required` **مش جلسة منتهية** — دي جلسة صحيحة
  // ناقصها خطوة التحقق التانية. من غير الفرع ده `boot()` بيفهمها
  // إن المستخدم مش داخل ويرجّعه لشاشة الدخول، فيسجّل دخول تاني،
  // فياخد نفس الرد — لوب مقفول على نفسه.
  if (res.status === 401) {
    const peek = await res.clone().json().catch(() => null);
    if (peek && peek.code === 'mfa_required') {
      if (typeof window.promptMfaCode === 'function') await window.promptMfaCode();
      const err = new Error(peek.message || 'محتاج كود التحقق بخطوتين');
      err.status = 401; err.code = 'mfa_required';
      throw err;
    }
  }

  // 401 = التوكن باظ أو انتهى. نجدّده ونجرّب **مرة واحدة** بس.
  // من غير الحد ده بيبقى لوب لا نهائي على السيرفر.
  if (res.status === 401 && !opts._retried) {
    // ⚠️ `refreshSession` مش `_freshToken`.
    //
    // `_freshToken` بتنده `getSession` — واللي بترجّع **نفس التوكن
    // المخزّن** لو Supabase فاكراه صالح. يعني لما السيرفر يقول
    // «التوكن ده منتهي» كنا بنجيبه تاني ونبعته تاني، فالمحاولة
    // التانية مضمون فشلها والمستخدم بيتقفل بره.
    //
    // ساعة التليفون المتقدّمة شوية بتعمل الحالة دي بالظبط: العميل
    // شايف التوكن صالح، والسيرفر شايفه منتهي. الحل الوحيد إننا
    // نطلب توكن **جديد** فعلاً من الـrefresh token.
    accessToken = null;
    let fresh = null;
    try {
      if (supabase?.auth?.refreshSession) {
        const { data } = await supabase.auth.refreshSession();
        fresh = data?.session?.access_token || null;
        if (fresh) accessToken = fresh;
      }
    } catch (e) { /* نجرّب الطريق التاني تحت */ }
    if (!fresh) fresh = await _freshToken();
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

// ⚠️ التنزيل مقفول على الأدمن/الأونر بس في السيرفر (شوف
// `_gate_document_download` في app.py). الواجهة هنا بس بتعكس نفس
// القرار — لو `file_url` فاضي والسيرفر حاطط `download_locked`،
// الأدمن يقدر يطلب موافقة الأونر، وأي حد تاني بيشوف قفل من غير زرار.
function docDownloadLocked(d) {
  return !d?.file_url && d?.download_locked === 'needs_owner_approval';
}
async function requestDocDownload(id) {
  try {
    const r = await api('/api/documents/' + id + '/request-download', { method: 'POST' });
    if (r && r.file_url) { window.open(r.file_url, '_blank'); toast('✅ اتوافق عليه قبل كده'); return; }
    toast('⏳ الطلب اتبعت لصاحب النظام للموافقة', 'warn');
  } catch (e) { toast(e.message || 'حصل خطأ', 'error'); }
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
  accounts:   { label:'المحاسبات', tabs:[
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
    { v:'weekly-report', t:'الأداء الأسبوعي',  i:'ti-calendar-stats' },
    { v:'master-report', t:'التقرير الشامل',   i:'ti-report' },
    { v:'reports-center', t:'مركز التقارير',   i:'ti-file-export' },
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
    { v:'client-versions', t:'نسخ الأجهزة',    i:'ti-devices' },
    { v:'audit',        t:'سجل الأدمن',        i:'ti-shield-check' },
  ]},
};

// أول قسم يحتوي كل view (للحالات غير المكررة)
const VIEW_SECTION = {};
Object.keys(NAV_TABS).forEach(sec => NAV_TABS[sec].tabs.forEach(t => { if (!(t.v in VIEW_SECTION)) VIEW_SECTION[t.v] = sec; }));
VIEW_SECTION['lead-detail'] = 'sales';
VIEW_SECTION['att-monthly'] = 'team';

// صلاحيات الأدوار — null = مفيش قيود (أدمن)
// ⚠️ **أي دور مش مكتوب هنا بياخد «مفيش قيود».**
//
// `roleAllows` بتعمل `!s` — يعني الدور اللي مالوش مفتاح هنا بيشوف
// **كل** الشاشات، بما فيها قاعدة البيانات وسجل الأدمن ووصلات الربط.
// الافتراضي مفتوح مش مقفول.
//
// وده كان حاصل فعلاً: `telesales` و`accountant` موجودين في
// `VALID_ROLES` من زمان ومكانش لهم مفتاح هنا. اتقاس على الإنتاج:
//
//     الدور        قاعدة البيانات   سجل الأدمن   وصلات الربط
//     sales_agent        ✗              ✗            ✗
//     telesales          ✓              ✓            ✓     ← غلط
//     accountant         ✓              ✓            ✓     ← غلط
//
// مش تسريب بيانات — السيرفر بيرد 403 على كلهم. لكنه بالظبط العطل
// اللي الملف ده بيحذّر منه: «منع من غير إخفاء = إحباط». الموظف
// بيشوف الزرار، يدوس، ياخد رفض، ويسأل ليه.
const ROLE_ALLOW = {
  admin: null,
  manager: new Set(['dashboard','my-account','leads','offers','lead-pool','distribute','workflow','lead-detail','listings','owners','offplan','developers','transactions','accounts','external-sales','map','ads','projects','whatsapp','integrations','bot-chats','team','attendance','att-monthly','leaderboard','partnerships','kpi','weekly-report','master-report','reports-center','ai-report','emp-report','staff-report','agent-chat']),
  // ⚠️ `ads` و`projects` (الإعلانات والحملات) **اتشالوا** — قسم
  // التسويق فيه أرقام الإنفاق وتكلفة المحادثة، ومالوش لازمة عند
  // المندوب. الوصول بقى عن طريق `MARKETING_VIEWS` تحت.
  sales_agent: new Set(['dashboard','my-account','leads','offers','lead-detail','listings','owners','offplan','developers','transactions','external-sales','map','attendance','leaderboard','partnerships','agent-chat']),
  // ⚠️ كان `accountant` بياخد نفس مجموعة المندوب بالظبط — من غير
  // وصول لشاشة الحسابات نفسها، رغم إن `modules/accounting.py`
  // (`_is_accountant`) بيدّي دور `accountant` صلاحية مصروفات/عمولات
  // فعلية في السيرفر من زمان. يعني الدور كان فعّال في الباك إند
  // ومقفول في الواجهة — محاسب حقيقي كان يدخل يلاقي مفيش تاب حسابات
  // خالص. دلوقتي بتاخد شاشتها الحقيقية: لوحة الحسابات + العمليات.
  accountant: new Set(['dashboard','my-account','accounts','transactions']),
};
// ⚠️ `telesales` بياخد نفس مجموعة المندوب — والسبب من السيرفر مش من
// التخمين: بيرث `sales_agent` في `ROLE_ALIASES` (core.py)، فصلاحياته
// الفعلية هي هي.
ROLE_ALLOW.telesales = ROLE_ALLOW.sales_agent;

// الأدوار اللي بتشتغل على الليدز فعلاً — بتاخد داشبورد المندوب
// (قايمة شغل النهاردة) مش داشبورد الأدمن. نفس `SELLING_ROLES`
// في `core.py`، والاتنين لازم يفضلوا متطابقين.
const SELLING_ROLES = new Set(['sales_agent', 'telesales']);
// ⚠️ الافتراضي كان **`'admin'`**:
//
//     return e.role || 'admin';
//
// يعني أي لحظة `currentUser` مش متحمّل فيها — وهي كل اللحظات من
// أول رسم الصفحة لحد ما `/api/me` يرد — النظام بيفتكر إن اللي
// قدامه أدمن. النتيجة إن المندوب بيشوف قايمة الأدمن كاملة ترمش
// قدامه وبعدين تختفي.
//
// مش ثغرة أمنية (السيرفر بيرفض كل طلب مش من حقه)، بس شكلها إن
// البرنامج بايظ — والموظف بيسأل «أنا كنت شايف حاجات دلوقتي راحت
// فين؟». وده بالظبط شكل الباج اللي بياخد وقت في التشخيص.
//
// دلوقتي فيه تفرقة بين حالتين مختلفتين كانوا مدموجين:
//   • `currentUser` فاضي  → **لسه ماعرفناش** → '' (وبنخفي لحد ما نعرف)
//   • محمّل من غير `role` → أقل صلاحية، مش أعلاها
function currentRoleRaw(){
  if (!currentUser) return '';
  const e = (currentUser.employee || currentUser) || {};
  // ⚠️ الاحتياطي بقى `sales_agent` مش `admin`. لو سجل الموظف وصل
  // من غير دور، السيرفر كمان مش هيديله صلاحيات إدارية — فإظهارها
  // في الواجهة كذب على المستخدم مش تسهيل.
  return e.role || 'sales_agent';
}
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
// ═══════════════════════════════════════════════════════════════
//  قسم التسويق — صلاحية بالشخص مش بالدور
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ ده **مش** فحص دور، وده مقصود:
//
//  المطلوب إن التسويق يبان لمحمد العدل ويتقفل عن أميرة — والاتنين
//  `manager`. فأي فحص بالدور هيدّي الاتنين نفس النتيجة.
//
//  القرار بيتاخد في السيرفر (`can_see_marketing` في core.py) وبيوصل
//  في `/api/me` كـ`perms.marketing`. الواجهة **مابتحسبهوش** —
//  عندها الدور بس، فحسابه محليًا كان هيقفل التسويق على العدل رغم
//  إنه مسموح له.
//
//  والمسارات نفسها متقفلة بـ`@require_marketing` — الإخفاء هنا
//  للراحة، والمنع الحقيقي هناك.
// ═══════════════════════════════════════════════════════════════
//  إضافة/تعديل/قفل/حذف الحسابات — لمالك النظام وحده
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ **الإخفاء هنا مش هو المنع.** المنع في السيرفر
//  (`require_accounts_owner` في core.py). الاتنين مطلوبين: من غير
//  المنع الإخفاء ديكور، ومن غير الإخفاء الأدمن بيشوف زرار بيرمي
//  ٤٠٣ ويفتكر إن الحساب باظ.
//
//  القيمة جاية من السيرفر في `/api/me` لأن الشرط إيميل **أو** دور،
//  والواجهة عندها الدور بس.
function canManageAccounts(){
  try {
    const p = (currentUser && currentUser.perms) || {};
    if (typeof p.accounts === 'boolean') return p.accounts;
  } catch (e) { /* تحت */ }
  // سيرفر قديم مكاشش: الدور هو الاحتياطي، والافتراضي مقفول.
  return currentRoleRaw() === 'owner';
}

const MARKETING_VIEWS = new Set(['ads', 'projects']);
function canSeeMarketing(){
  try {
    const p = (currentUser && currentUser.perms) || {};
    if (typeof p.marketing === 'boolean') return p.marketing;
  } catch (e) { /* تحت */ }
  // السيرفر ماردّش بالصلاحية (نسخة قديمة مكاشة) → الأدمن والمالك بس.
  // الافتراضي **مقفول**: قسم فيه أرقام فلوس، والغلط في اتجاه الفتح
  // أوحش من الغلط في اتجاه القفل.
  const r = currentRoleRaw();
  return r === 'admin' || r === 'owner';
}

function roleAllows(view){
  // ⚠️ لسه ماعرفناش الدور — بنخفي بدل ما نخمّن. التخمين في الاتجاه
  // ده كان بيوري المندوب قايمة الأدمن لجزء من الثانية.
  if (!currentRoleRaw()) return false;
  if (OWNER_ONLY.has(view)) return currentRoleRaw() === 'owner';
  if (MARKETING_VIEWS.has(view)) return canSeeMarketing();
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
// كولباكات بتتنده لما تايمرات الشاشة تتلغي — عشان اللي مسجّل
// تايمر يقدر يصفّر المتغيّر بتاعه ويسجّل من جديد لما يرجع للشاشة.
// من غير ده، متغيّر زي `_agentsPollTimer` بيفضل شايل رقم تايمر
// **متلغي**، فالشرط `if (!_agentsPollTimer)` مابيسمحش بتسجيل
// جديد — والعدّاد بيقف خالص بعد أول خروج من الشاشة.
const _viewTimerHooks = [];
function _viewTimersHook(fn) {
  if (typeof fn === 'function' && !_viewTimerHooks.includes(fn)) _viewTimerHooks.push(fn);
}
function clearViewTimers() {
  while (_viewTimers.length) clearInterval(_viewTimers.pop());
  _viewTimerHooks.forEach(fn => { try { fn(); } catch (e) {} });
}
// تبويب مخفي = مفيش حد بيتفرج. بنوقف كل تايمرات الشاشة، وأول ما
// يرجع بنعيد تحميل الشاشة الحالية مرة واحدة (أدق من إننا نكمّل على
// بيانات قديمة).
// ⚠️ **التجديد قبل إعادة التحميل، مش بعده.**
//
// مؤقّت التجديد بتاع Supabase بيقف لما التبويب يتخفي أو التليفون
// ينام. المندوب اللي قافل الشاشة نص ساعة وراجع، أول حاجة كانت
// بتحصل هي `navigate()` اللي بتطلق ٥–٧ طلبات مرة واحدة **بتوكن
// ميت** — كلهم 401، وكلهم بيحاولوا يجدّدوا في نفس اللحظة.
//
// دلوقتي بنجدّد الأول (نداء واحد، single-flight)، وبعدين نحمّل.
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { clearViewTimers(); return; }
  const go = () => { if (window._currentView) { try { navigate(window._currentView, true); } catch (e) {} } };
  _ensureFreshToken().then(go, go);   // التجديد فشل؟ نكمّل برضه — 401 هيتصرّف
});

// رجوع النت بعد انقطاع — نفس القصة: التوكن غالبًا بايظ خلاص.
window.addEventListener('online', () => { _ensureFreshToken().catch(() => {}); });
window.addEventListener('beforeunload', clearViewTimers);

// ═══════════════════════════════════════════════════════════════
//  التحديث التلقائي — البيانات تتحدّث لوحدها
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ **اقرا ده قبل ما تزوّد التردد أو تفتح شاشات جديدة.**
//
//  آخر مرة كان فيه تحديث تلقائي غير محسوب (الشريط الجانبي كل ٥
//  ثواني، وفحص ظهور مكسور) النظام كله وقف: نبضة واحدة كانت بتسحب
//  ٢٠ ألف صف من القاعدة، وكانت شغّالة على كل شاشة للأبد لكل
//  أدمن/مدير. الفريق كله حسّها «تهنيج».
//
//  عشان كده التحديث هنا مقيّد بأربع طبقات:
//    ١. قايمة شاشات مسموحة بس — شاشات عرض. مافيش فورمات ولا إعدادات.
//    ٢. ٤٥ ثانية، ومن خلال `viewInterval` (يعني `navigate` بيلغيه).
//    ٣. التبويب لازم يكون ظاهر.
//    ٤. `_safeToAutoRefresh()` — مابنقاطعش المستخدم وهو شغّال.
//
//  الطبقة الرابعة هي الفرق بين تحديث مفيد وتحديث بيوجع: إعادة رسم
//  الجدول والمستخدم كاتب في خانة بحث أو محدّد صفوف = شغله ضاع.

// الشاشات اللي التحديث التلقائي يشتغل عليها. **قايمة سماح** مش منع:
// الشاشة الجديدة مابتاخدش تحديث تلقائي غير لما حد يضيفها هنا عن قصد.
// العكس (قايمة منع) معناه إن أي شاشة فورم جديدة تتحدّث تحت إيد
// المستخدم لحد ما حد يلاحظ ويستثنيها.
const AUTO_REFRESH_VIEWS = new Set([
  'dashboard', 'leads', 'lead-pool', 'archive', 'transactions',
  'team', 'attendance', 'att-monthly', 'leaderboard', 'activity',
  'feed', 'whatsapp', 'bot-chats', 'offers', 'listings', 'owners',
  'accounts', 'ads', 'kpi', 'staff-report', 'emp-report',
]);
const AUTO_REFRESH_MS = 45000;

// إمتى **مانحدّثش**: المستخدم بيشتغل دلوقتي.
function _safeToAutoRefresh() {
  if (document.hidden) return false;
  // مودال مفتوح — إعادة الرسم بتقفله أو بتفضّي اللي جواه
  if (document.querySelector('.fixed.inset-0:not(.hidden)')) return false;
  // بيكتب دلوقتي
  const ae = document.activeElement;
  if (ae && /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName) && ae.type !== 'checkbox') return false;
  // كاتب حاجة في أي خانة بحث/فلتر وسايبها — التحديث بيمسحها
  const view = document.querySelector('.view:not(.hidden)');
  if (view) {
    for (const el of view.querySelectorAll('input[type=text], input[type=search], textarea')) {
      if ((el.value || '').trim()) return false;
    }
    // محدّد صفوف لعملية جماعية
    if (view.querySelector('input[type=checkbox]:checked')) return false;
  }
  // محدّد نص (بينسخ رقم عميل مثلاً)
  try { if (String(window.getSelection() || '').trim()) return false; } catch (e) {}
  return true;
}

// ═══════════════════════════════════════════════════════════════
//  التحديث الصامت — الداتا تتحرّك والشاشة ثابتة
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ التحديث التلقائي كان بينده نفس دالة التحميل بتاعة أول فتحة:
//  الجدول بيتمسح ويتحط مكانه **هيكل تحميل** (٨ صفوف رمادية)، وبعد
//  الرد بيترسم من الأول. النتيجة إن الشاشة «بتتقطع» كل ٤٥ ثانية
//  والمستخدم اللي بيقرا سطر بيلاقيه اتحرك تحت إيده. اتشاف على نسخة
//  عميل يوم ١٨ سبتمبر ٢٠٢٦.
//
//  دلوقتي: العَلَم ده بيقول للدوال «ده تحديث خلفي» — فمفيش هيكل
//  تحميل، والكتابة في الـDOM بتحصل **بس لو الناتج اتغيّر فعلاً**
//  (`setHtmlIfChanged`). مفيش تغيير = مفيش لمسة = مفيش رعشة ولا
//  قفزة في التمرير.
window.__silentRefresh = false;

function setHtmlIfChanged(el, html) {
  if (!el) return false;
  // بصمة رخيصة: الطول + مجموع تجزئة بسيط. المقارنة بالنص كامل على
  // جدول ٢٠٠ صف بتتكلف أكتر من اللازم كل ٤٥ ثانية.
  let h = 0;
  for (let i = 0; i < html.length; i++) { h = ((h << 5) - h + html.charCodeAt(i)) | 0; }
  const sig = html.length + ':' + h;
  if (el.dataset.htmlSig === sig) return false;     // مفيش جديد — سيب الشاشة
  el.innerHTML = html;
  el.dataset.htmlSig = sig;
  return true;
}

function _startAutoRefresh(name, loader) {
  if (!AUTO_REFRESH_VIEWS.has(name) || typeof loader !== 'function') return;
  viewInterval(() => {
    if (window._currentView !== name) return;
    if (!_safeToAutoRefresh()) return;
    window.__silentRefresh = true;
    let done;
    try { done = loader(); } catch (e) { /* التحديث التلقائي ما يكسرش الشاشة */ }
    // الدوال دي غالبًا async — العَلَم لازم يفضل مرفوع لحد ما الرسم يخلص
    Promise.resolve(done).catch(() => {}).then(() => { window.__silentRefresh = false; });
  }, AUTO_REFRESH_MS);
}

// ═══════════════════════════════════════════════════════════════
//  ختم النسخة — الصفحة المفتوحة تعرف إن فيه نشر جديد
// ═══════════════════════════════════════════════════════════════
//
//  الـservice worker بقى network-first على الـHTML، فأي **فتحة
//  جديدة** بتجيب آخر نسخة. بس الفريق مابيفتحش الصفحة من أول وجديد —
//  بيسيب التبويب مفتوح اليوم كله. فالإصلاح اللي بننشره الصبح
//  مايوصلش اللي محتاجه غير بكرة.
//
//  ⚠️ **مافيش إعادة تحميل إجبارية.** المندوب ممكن يكون كاتب ملاحظة
//  أو نص إضافة ليد. الصفحة بتعيد تحميل نفسها **بس** لو مفيش أي شغل
//  مفتوح (نفس فحص التحديث التلقائي)، وغير كده بتسيب شريط والمستخدم
//  يدوس لما يخلص.
let _myBuild = null;
// ⚠️ كانت ٥ دقايق. نزلت لدقيقة عشان «حدّث الكل» يوصل في وقت معقول —
// أدمن بيصلّح عطل ومستني الفريق يشوف الإصلاح مايستناش ٥ دقايق. الرد
// نفسه سطرين JSON، فالتكلفة مهملة مقارنة بأي نداء بيانات في الصفحة.
const _BUILD_CHECK_MS = 60000;

function _readMyBuild() {
  // ⚠️ كان بيقرا `?v=` بتاع ملف واحد، والسيرفر بقى بيحسب من كل
  // الملفات — رقمين من مصدرين، مستحيل يتساووا، وشريط «فيه نسخة
  // جديدة» فضل يطلع كل ٥ دقايق حتى بعد التحديث. (حصل فعلاً.)
  //
  // دلوقتي الاتنين من نفس الدالة: القالب بيكتبها في
  // `<html data-build>` و`/api/build` بيرجّع نفس القيمة.
  // السمة ناقصة (صفحة من الكاش) → null → `_watchBuild` بيسكت.
  return document.documentElement.getAttribute('data-build') || null;
}

function _showUpdateBar() {
  if (document.getElementById('rd-update-bar')) return;
  const bar = document.createElement('div');
  bar.id = 'rd-update-bar';
  bar.style.cssText = 'position:fixed;z-index:2147483000;inset-block-end:16px;inset-inline-start:16px;' +
    'display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:12px;' +
    'background:var(--color-primary,#2563EB);color:#fff;font-size:13px;font-weight:700;' +
    'box-shadow:0 6px 24px rgba(0,0,0,.3)';
  const txt = document.createElement('span');
  txt.textContent = '🔄 فيه نسخة جديدة من النظام';
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = 'حدّث دلوقتي';
  btn.style.cssText = 'background:#fff;color:var(--color-primary,#2563EB);border:none;' +
    'border-radius:8px;padding:5px 12px;font-weight:800;cursor:pointer';
  // ⚠️ addEventListener مش onclick — الصفحة تحت CSP صارم.
  btn.addEventListener('click', () => location.reload());
  bar.appendChild(txt); bar.appendChild(btn);
  document.body.appendChild(bar);
}

// وقت تحميل التبويب ده — أي `force_at` أحدث منه معناه إن الأدمن ضغط
// «حدّث الكل» بعد ما الصفحة اتفتحت، يعني الأمر موجّه لينا.
const _pageLoadedAt = Date.now();

async function _checkBuild() {
  if (document.hidden) return;
  try {
    const r = await fetch('/api/build', { cache: 'no-store' });
    if (!r.ok) return;
    const j = await r.json();
    const b = j.build || null;

    // ⚠️ التحديث الإجباري بيتخطّى شريط «حدّث لما تحب» **عن قصد**.
    // ده مش التحديث الروتيني — ده الأدمن بيقول «الكل على نسخة واحدة
    // دلوقتي»، وغالبًا بيتعمل بعد إصلاح عطل. سيبان القرار للمستخدم
    // هنا معناه إن اللي مش فاتح باله يفضل على النسخة المكسورة.
    if (j.force_at) {
      const forcedAt = Date.parse(j.force_at + (/[Zz+]|\d{2}:\d{2}$/.test(j.force_at) ? '' : 'Z'));
      if (isFinite(forcedAt) && forcedAt > _pageLoadedAt) { location.reload(); return; }
    }

    if (!b || !_myBuild) { _myBuild = _myBuild || b; return; }
    if (b === _myBuild) return;
    // نسخة جديدة عادية — مانعملش reload لوحدنا. أي reload بيهدّم
    // الصفحة ويبنيها من الأول (فلاش/اختفاء)، فبنسيب القرار للمستخدم
    // عبر الشريط.
    _showUpdateBar();
  } catch (e) { /* الشبكة واقعة — الفحص الجاي هيتصرّف */ }
}

function _watchBuild() {
  _myBuild = _readMyBuild();
  if (!_myBuild) return;   // ماعرفناش نسخة الصفحة → مانخمّنش
  setInterval(_checkBuild, _BUILD_CHECK_MS);
  // الرجوع للتبويب أكتر لحظة المستخدم مستعد فيها لإعادة تحميل
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) _checkBuild();
  });
}

function navigate(name, fromPopState) {
  // ⚠️ **«لسه مش جاهز» مش «ممنوع».**
  //
  // `roleAllows()` بترجّع false لو `currentUser` لسه ماوصلش — وده
  // مقصود (بنخفي بدل ما نخمّن). بس `navigate()` كانت بتترجم ده
  // لرسالة حمرا **«مالكش صلاحية للصفحة دي»**.
  //
  // الأونر نفسه شاف الرسالة دي (١١ سبتمبر ٢٠٢٦). السبب إن رجوع
  // التبويب بينده `navigate()` بعد تجديد التوكن، وممكن يسبق
  // `loadMe()` — فالدور لسه مش معروف والمستخدم ياخد اتهام إنه
  // مالوش صلاحية على شاشة هو مالك النظام كله.
  //
  // ودي مش رسالة غلط وبس: المستخدم بيصدّقها ويبلّغ عن عطل صلاحيات
  // مش موجود، والوقت بيروح في تشخيص حاجة مالهاش وجود.
  //
  // الفرق دلوقتي:
  //   الدور مش معروف → نروح للرئيسية **في صمت** (نفس الأمان، من
  //                     غير اتهام)، وأول ما المستخدم يوصل
  //                     `loadMe()` بتنده `navigate()` تاني.
  //   الدور معروف وممنوع → الرسالة زي ما هي.
  if (!currentRoleRaw()) {
    name = 'dashboard';
  } else if (!roleAllows(name)) {
    toast('🔒 مالكش صلاحية للصفحة دي', 'error');
    name = 'dashboard';
  }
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
    leads: () => { try { _bindLeadSortHeaders(); } catch (e) {} return loadLeads(); },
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
    'weekly-report': loadWeeklyReport,
    'master-report': loadMasterReport,
    'reports-center': loadReportsCenter,
    'client-versions': loadClientVersions,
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
    // ⚠️ **بعد** اللودر مش قبله: `clearViewTimers()` فوق بيمسح سجل
    // التايمرات، فأي تسجيل قبل كده بيتمسح مع القديم.
    _startAutoRefresh(name, loader);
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
  // ⚠️ **قبل الـreturn المبكّر تحت.** لو اتحط بعده، أي حد بيفتح
  // رابط مباشر لليد (وده أكتر رابط بيتبعت في الشات) مايتراقبش
  // عليه إصدار جديد أبدًا — وهي بالظبط الحالة اللي بيفضل فيها
  // التبويب مفتوح ساعات.
  try { _watchBuild(); } catch (e) {}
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

// ⚠️ الجدولين دول موجودين لأن نفس العطل حصل **تلات مرات**:
// جدول أسماء محلي ناقص قيمة، فالقيمة الخام بتظهر للمستخدم
// بالإنجليزي جنب كلام عربي. (hot في شيبس المسار، unknown في
// كروت الأرشيف، والمصادر في كل مكان.)
//
// أي كود بيعرض جودة أو مصدر لازم يعدّي من هنا. القيمة اللي
// مالهاش اسم بترجع زي ما هي — الأسماء بتتضاف هنا، مكان واحد.
const QUALITY_LABELS = {
  hot: '🔥 ساخن', warm: '🌤️ دافئ', cold: '❄️ بارد',
  unknown: '❓ غير محدد', invalid_phone: '📵 رقم غلط',
};

// المصادر نص حر (فيه «Meta - Samana Europe Ad» مثلاً)، فالجدول
// بيغطّي المعروف وبس والباقي بيتعرض زي ما هو.
const SOURCE_LABELS = {
  manual: 'يدوي', excel_import: 'استيراد Excel', referral: 'إحالة',
  website: 'الموقع', facebook: 'Facebook', instagram: 'Instagram',
  google: 'Google', tiktok: 'TikTok', snapchat: 'Snapchat',
  whatsapp: 'واتساب', whatsapp_qr: 'واتساب (QR)',
  whatsapp_qualform: 'تأهيل واتساب', facebook_lead_ad: 'إعلان فيسبوك',
};
function qualityLabel(q) { return (q && (QUALITY_LABELS[q] || q)) || ''; }
function sourceLabel(s2) { return (s2 && (SOURCE_LABELS[s2] || s2)) || ''; }

let dealsChart = null;
let realtimeChannel = null;

async function loadOnlineUsers() {
  try {
    const r = await api('/api/admin/online-users');
    const users = r.users || [];
    const total = r.count || 0;
    const active = r.active_count || 0;
    const isEn = getLang() === 'en';
    // ⚠️ العنصرين دول ممكن يكونوا **مش موجودين** لما الرد يوصل.
    //
    // `loadMyDashboard` بيستبدل `innerHTML` بتاع الشاشة كلها، فأي
    // نداء شبكة كان طاير وقت الاستبدال بيرجع يلاقي العناصر اتشالت.
    // ده بيحصل لأي حد بيسيب الداشبورد خلال ثانية من فتحه — وهي
    // حاجة عادية جدًا.
    //
    // كان بيرمي `Cannot set properties of null` من غير أي حماية،
    // و`catch` تحت كان بيرمي نفس الرمية تاني (بيكتب في نفس العنصر
    // الناقص) — فالخطأ كان بيهرب كاستثناء غير ممسوك ويوقّف باقي
    // الكود اللي بعده في نفس الدورة.
    const countEl = document.getElementById('online-count');
    const list = document.getElementById('online-users-list');
    if (!countEl || !list) return;   // الشاشة اتقفلت — مفيش حاجة نعملها
    countEl.textContent = isEn
      ? `${active} Active / ${total} Present`
      : `${active} نشط / ${total} موجود`;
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
        ${empAvatarHtml(u, 20)}
        <span style="color:var(--color-text); font-weight:var(--fw-medium);">${esc(u.full_name || u.email || '—')}</span>
        ${lockBadge}
        <span style="color:var(--color-text-dim); font-size:var(--fs-xs);">· ${ago}</span>
      </div>`;
    }).join('');
  } catch (e) {
    // ⚠️ الـcatch نفسه كان بيرمي: بيكتب في نفس العنصر اللي ممكن
    // يكون اتشال، فالاستثناء بيهرب بدل ما يتمسك. أي معالج خطأ
    // بيلمس الـDOM لازم يفحص إن العنصر لسه موجود.
    const el = document.getElementById('online-users-list');
    if (el) el.innerHTML = '<div class="text-xs text-slate-500">تعذر التحميل</div>';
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

// ============================================================
// 📌 قايمة شغل النهاردة
// ============================================================
//
//  الداشبورد كان بيرد على سؤال «إيه اللي حصل؟» (عدّادات) وسايب
//  سؤال «أعمل إيه دلوقتي؟» للمندوب يجاوبه بنفسه كل صباح. القايمة
//  دي بترد على التاني، مرتّبة بالإلحاح مش بالتاريخ.
//
//  البيانات من `/api/me/today` — تلات دلاء متبنيّة من أعمدة موجودة
//  أصلاً، من غير أي جدول جديد.

const TODAY_BUCKETS = [
  { key: 'urgent',    icon: '🔥', title: 'قرب يتسحب منك',
    hint: 'مؤقّت المتابعة خلص أو باقي أقل من ٢٤ ساعة',
    color: '#ff2d78' },
  { key: 'untouched', icon: '📞', title: 'لسه ماتكلمتش معاهم',
    hint: 'اتعيّنوا ليك ومفيش أي تواصل',
    color: '#ffb703' },
  { key: 'stale',     icon: '💤', title: 'راكدة من ٣ أيام',
    hint: 'شغّالة بس مفيش أي تحديث',
    color: '#8b95a5' },
];

function todayRow(lead) {
  const name = esc(lead.name || 'بدون اسم');
  const phone = esc(lead.phone || '');
  return `
    <button ${__on('click', () => openLeadDetail(lead.id))}
            class="w-full text-start"
            style="display:flex;align-items:center;justify-content:space-between;gap:var(--space-3);
                   min-height:44px;padding:10px 12px;border:1px solid var(--color-divider);
                   border-radius:8px;background:var(--color-surface);cursor:pointer;
                   transition:border-color 180ms ease-out;">
      <span style="min-width:0;">
        <span style="display:block;font-weight:var(--fw-semibold);font-size:var(--fs-sm);
                     color:var(--color-text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${name}</span>
        <span style="display:block;font-family:var(--font-mono);font-size:11px;
                     color:var(--color-text-dim);">${phone}</span>
      </span>
      <span style="flex-shrink:0;font-size:11px;color:var(--color-text-muted);">
        ${esc(STATUS_LABELS[lead.status] || lead.status || '')}
      </span>
    </button>`;
}

// ══════════════════════════════════════════════════════════════
//  صائب بيقول — اقتراح واحد في أول شاشة الصبح
// ══════════════════════════════════════════════════════════════
//
//  اقتراح **واحد** مش قايمة: الغرض إن الموظف يعرف إن صائب موجود
//  وبيفهم في شغله، مش إننا نزحم أول شاشة بيشوفها.
function renderAgentNudge(data) {
  const host = document.getElementById('agent-nudge');
  if (!host) return;
  const b = (data && (data.data || data)) || {};
  const list = b.suggestions || [];
  const first = list[0];
  if (!first) { host.innerHTML = ''; return; }
  const text = (typeof first === 'string') ? first
             : (first.text || first.title || first.label || '');
  if (!text) { host.innerHTML = ''; return; }

  host.innerHTML = `
    <div class="card-v2" style="padding:12px 14px;display:flex;align-items:center;
                                gap:var(--space-3);flex-wrap:wrap;">
      <span style="width:30px;height:30px;border-radius:50%;flex-shrink:0;
                   display:flex;align-items:center;justify-content:center;
                   background:linear-gradient(135deg,#7c3aed,#2563EB);">🧠</span>
      <span style="flex:1;min-width:0;font-size:var(--fs-sm);color:var(--color-text);">
        ${esc(text)}
      </span>
      <button ${__on('click', function () { navigate('agent-chat'); })}
              class="btn btn-secondary btn-sm" style="min-height:44px;flex-shrink:0;">
        اسأل صائب
      </button>
    </div>`;
}

function renderTodayPanel(data) {
  const host = document.getElementById('today-panel');
  if (!host) return;

  // ⚠️ الفشل بيتقال، مابيتخفيش. لو القايمة مش متاحة والمكان فضل
  // فاضي، المندوب بيفتكر إن مفيش شغل عليه — وده أسوأ من رسالة خطأ.
  if (!data) {
    host.innerHTML = `
      <div class="card-v2" style="padding:16px;">
        <div style="font-size:var(--fs-sm);color:var(--color-text-muted);">
          ⚠️ مقدرناش نحمّل قايمة النهاردة. جرّب تعمل تحديث للصفحة.
        </div>
      </div>`;
    return;
  }

  const groups = TODAY_BUCKETS
    .map(b => ({ b: b, rows: (data[b.key] || []) }))
    .filter(g => g.rows.length);

  if (!groups.length) {
    host.innerHTML = `
      <div class="card-v2" style="padding:20px;text-align:center;">
        <div style="font-size:28px;line-height:1;margin-bottom:8px;">✅</div>
        <div style="font-weight:var(--fw-bold);color:var(--color-text);">مفيش حاجة متأخرة عليك</div>
        <div style="font-size:var(--fs-sm);color:var(--color-text-muted);margin-top:4px;">
          كل ليدزك متابَعة. تقدر تبدأ من الليدز الجديدة.
        </div>
      </div>`;
    return;
  }

  host.innerHTML = `
    <div class="card-v2" style="padding:16px;">
      <div class="flex items-center justify-between flex-wrap" style="gap:var(--space-2);margin-bottom:var(--space-3);">
        <div style="font-weight:var(--fw-bold);color:var(--color-text);">📌 شغل النهاردة</div>
        <span class="badge badge-muted">${data.total || 0}</span>
      </div>
      <div class="space-y-4">
        ${groups.map(g => `
          <div>
            <div class="flex items-center" style="gap:6px;margin-bottom:6px;">
              <span>${g.b.icon}</span>
              <span style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);color:${g.b.color};">${g.b.title}</span>
              <span class="badge badge-muted">${g.rows.length}</span>
            </div>
            <div style="font-size:11px;color:var(--color-text-dim);margin-bottom:8px;">${g.b.hint}</div>
            <div class="space-y-2">${g.rows.map(todayRow).join('')}</div>
          </div>`).join('')}
      </div>
    </div>`;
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
  // هيكل بدل جملة — شوف `skeletonRows`. الداشبورد بيتمسح بالكامل
  // ويترسم تاني، فالانهيار لسطر واحد بيقفّز الصفحة في كل فتحة.
  host.innerHTML =
    '<div role="status" style="height:0;overflow:hidden;">جاري التحميل</div>'
    + '<div class="skeleton" style="height:28px;width:220px;margin-bottom:16px;"></div>'
    + '<div class="skeleton" style="height:120px;margin-bottom:12px;"></div>'
    + '<div class="skeleton" style="height:90px;"></div>';
  try {
    // ⚠️ النداءين **متوازيين** عن قصد. لو اتعملوا بالتتابع
    // المندوب بيستنى مجموعهم، والاتنين بيتحطوا في نفس الرسمة.
    // `.catch` مش زيادة: من غيره فشل قايمة النهاردة بيمنع
    // الداشبورد كله من الظهور — وهي الجزء الأقل أهمية.
    const todayPromise = api('/api/me/today').catch(() => null);
    // ⚠️ صائب بييجي للموظف بدل ما يستناه.
    //
    // فحص ٩ سبتمبر: الوكيل اتندهش **صفر مرة في ٤٨ ساعة**.
    // مش لأنه ضعيف — الشاشة موجودة في القايمة ومحدش بيدخلها.
    // ميزة محدش عارفها = ميزة مش موجودة.
    //
    // الاقتراح بيتحسب من حالة النظام الفعلية (`suggestions`
    // في `agent_brain.py`)، فهو مرتبط بشغل النهاردة مش كلام عام.
    const briefPromise = api('/api/agent/briefing').catch(() => null);
    const d = await api('/api/me/summary');
    const me = d.me || {}, pl = d.pipeline || {};
    const labels = { new:'جديد', contacted:'تواصل', interested:'مهتم', meeting_set:'ميتنج', negotiation:'تفاوض', closed_won:'فاز', closed_lost:'خسارة', no_answer:'مردّش', rejected:'مرفوض' };
    const order = ['new','contacted','interested','meeting_set','negotiation','closed_won','closed_lost'];
    const att = d.attendance;
    const attTxt = !att ? '\u26aa لسه ماسجلتش حضور' : att.check_out ? '\u2705 سجّلت انصراف' : (att.status === 'late' ? '\u23f0 حاضر (متأخر)' : '\ud83d\udfe2 حاضر');
    host.innerHTML = `
      <div class="mb-4"><h2 class="text-xl font-bold font-heading">أهلاً ${esc(me.full_name || '')} \ud83d\udc4b</h2>
        <p class="text-sm text-slate-400">دي قايمة شغلك النهاردة</p></div>

      <!-- ⚠️ قايمة الشغل **فوق** العدّادات عن قصد.
           العدّادات بتقول «إيه اللي حصل»، والقايمة بتقول «اعمل إيه» —
           والتانية هي سبب فتح البرنامج الصبح. -->
      <div id="agent-nudge" class="mb-4"></div>
      <div id="today-panel" class="mb-5" aria-live="polite">
        <div class="card-v2" style="padding:16px;">
          <div class="skeleton" style="height:18px;width:160px;margin-bottom:12px;"></div>
          <div class="skeleton" style="height:44px;width:100%;margin-bottom:8px;"></div>
          <div class="skeleton" style="height:44px;width:100%;"></div>
        </div>
      </div>

      <!-- ⚠️ نفس الشريط اللي في داشبورد الأدمن، بنفس المعرّفات
           (#online-count, #online-users-list) — كان مقصور على
           الأدمن/المدير لأن الداشبورد ده كان بيستبدل الـHTML كله من
           غيره. مطلوب صراحةً إنه يبان لكل موظف. -->
      <div class="card-v2 mb-4" style="padding: var(--space-3) var(--space-4); display: flex; align-items: center; gap: var(--space-3); flex-wrap: wrap;">
        <div class="flex items-center gap-2" style="flex-shrink: 0;">
          <span style="width: 8px; height: 8px; background: var(--color-success); border-radius: 50%; box-shadow: 0 0 8px rgba(34,197,94,0.6);" class="animate-pulse"></span>
          <span style="font-weight: var(--fw-semibold); font-size: var(--fs-sm);">الموظفين أونلاين</span>
          <span id="online-count" class="badge badge-success">0 / 0</span>
        </div>
        <div id="online-users-list" class="flex flex-wrap gap-2" style="flex: 1;">
          <span class="skeleton" style="height: 24px; width: 100px;"></span>
        </div>
      </div>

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
    startOnlineUsersPolling();
    // بيتملّى لما يوصل — الهيكل فوق ماسك المكان، فمفيش قفزة.
    todayPromise.then(renderTodayPanel);
    briefPromise.then(renderAgentNudge);
  } catch (err) { host.innerHTML = `<div class="text-red-400 text-sm p-4">${esc(err.message || '')}</div>`; }
}

async function loadDashboard() {
  // ⚠️ `telesales` كان بيقع في الفرع الغلط.
  //
  // الدور بيرث `sales_agent` في `ROLE_ALIASES` (core.py) و
  // `ROLE_ALLOW.telesales = ROLE_ALLOW.sales_agent` هنا — بس الفحص
  // ده كان بالمساواة، فالتيلي سيلز كان بياخد داشبورد الأدمن،
  // وبينده `/api/admin/dashboard/stats` اللي بيرجّعله 403. النتيجة
  // شاشة أولى فاضية بالنسبة له، وقايمة شغل النهاردة مابتوصلهوش
  // خالص رغم إنه بيشتغل على ليدز زي المندوب بالظبط.
  if (SELLING_ROLES.has(currentRole())) { loadMyDashboard(); return; }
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
    // ⚠️ الاسم كان بيتكتب **مرتين** في كل بطاقة: عنوان فوق، وشارة
    // تحت بنفس النص بالظبط. عشر بطاقات × تكرار = ضوضاء بصرية خالصة.
    //
    // دلوقتي الاسم مرة واحدة، ولون الحالة بيتنقل لشريط رفيع على
    // الحافة — نفس المعلومة اللونية من غير كلمة مكررة.
    //
    // ⚠️ الترجمة وقت الرسم (مش مراقب DOM بعدين): المراقب القديم
    // كان جدوله ناقص، فحالة `hot` كانت بتظهر للمستخدم حرفيًا
    // «hot» جنب تسع شيبس عربي.
    const cards = Object.keys(STATUS_LABELS).map(s => {
      const n = pipeline[s] || 0;
      // الصفر مايتلوّنش. رقم رمادي بيقول «مفيش هنا»؛ رقم ملوّن
      // بيقول «بُص هنا» — ولو كل الأصفار ملوّنة، الشاشة بتنادي
      // على حاجة مش موجودة.
      const tone = n > 0 ? 'var(--color-text)' : 'var(--color-text-dim)';
      return `
      <div class="pipe-card status-${s}" style="padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface); border: 1px solid var(--color-divider); transition: border-color var(--t-fast);"
           ${__on('mouseover', function (event) { this.style.borderColor='var(--color-primary-ring)' })} ${__on('mouseout', function (event) { this.style.borderColor='var(--color-divider)' })}>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted); margin-bottom: 6px; letter-spacing: 0.01em;">${STATUS_LABELS[s] || s}</div>
        <div style="font-size: var(--fs-2xl); font-weight: var(--fw-extrabold); color: ${tone}; font-family: var(--font-heading); line-height: 1;">${n.toLocaleString()}</div>
      </div>`;
    }).join('');
    $('#pipeline-cards').innerHTML = cards;

    // التقسيمة جنب عنوان المسار — الكل / مسحوب / أرشيف.
    // `assigned_count` و `pool_count` جايين من get_assigned_count/get_pool_count.
    const _split = $('#pipeline-split');
    if (_split) {
      const _all = Object.values(pipeline).reduce((a, b) => a + (b || 0), 0);
      const _asg = data.assigned_count, _pool = data.pool_count;
      const _cell = (lbl, val, color) =>
        `<div style="text-align:center;">
           <div style="color:var(--color-text-muted); font-size:var(--fs-xs); text-transform:uppercase; letter-spacing:.04em;">${lbl}</div>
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
    const funnelColors = { new: '#60A5FA', no_answer: '#A78BFA', contacted: '#2DD4BF', interested: '#38BDF8', meeting_set: '#818CF8', negotiation: '#FB923C', hot: '#F87171', closed_won: '#4ADE80', closed_lost: '#94A3B8', rejected: '#94A3B8' };
    const funnelLabels = { new: 'جديد', no_answer: 'لا رد', contacted: 'تم التواصل', interested: 'مهتم', meeting_set: 'ميتنج', negotiation: 'تفاوض', hot: 'ساخن', closed_won: 'فاز', closed_lost: 'خسارة', rejected: 'رافض' };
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
    // ═══ لون دلالي مش لون زينة ═══
    //
    // ⚠️ العيب اللي اتصلّح: «٠ صفقات» كانت **خضرا** و«٠ خسارة»
    // كانت **حمرا** — يعني الشاشة بتقول إن صفر صفقات إنجاز وصفر
    // خسائر خطر. المدير بيقرا الألوان بسرعة قبل الأرقام، فكان
    // بيقرا العكس.
    //
    // القاعدة دلوقتي: الصفر **محايد دايمًا**. اللون بيظهر بس لما
    // يكون فيه رقم فعلاً، وباتجاهه الصح.
    const tone = (v, good) => (!v ? 'var(--color-text-dim)'
      : good ? 'var(--color-success)' : 'var(--color-danger)');
    const _teamActive = data.team_active ?? hunters.length;

    $('#dash-quick-stats').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">إجمالي الليدز</div>
        <div class="kpi-value" style="color: ${pipeTotal ? 'var(--color-text)' : 'var(--color-text-dim)'};">${pipeTotal.toLocaleString()}</div>
        <div class="kpi-sub">عبر كل المراحل</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">صفقات مغلقة</div>
        <div class="kpi-value" style="color: ${tone(wonCount, true)};">${wonCount.toLocaleString()}</div>
        <div class="kpi-sub">${wonCount ? 'صفقة ناجحة' : 'لسه مفيش صفقة مقفولة'}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">معدل التحويل</div>
        <div class="kpi-value" style="color: ${convRate ? 'var(--color-text)' : 'var(--color-text-dim)'};">${convRate}<span style="font-size: var(--fs-xl); color: var(--color-text-muted); margin-inline-start: 2px;">%</span></div>
        <div class="kpi-sub">${convRate ? 'من إجمالي الليدز' : 'يظهر بعد أول صفقة'}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">فريق نشط</div>
        <div class="kpi-value" style="color: ${_teamActive ? 'var(--color-text)' : 'var(--color-text-dim)'};">${_teamActive.toLocaleString()}</div>
        <div class="kpi-sub">${_teamActive ? 'مندوب مبيعات نشط' : 'مفيش مندوب نشط دلوقتي'}</div>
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
            <div style="font-size:var(--fs-xs); color: var(--color-text-dim); margin-top: 2px;">${fmtDateTime(e.created_at)}</div>
          </div>
        </div>`).join('') : '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أحداث</div>';
    } catch { $('#dash-recent-feed').innerHTML = '<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أحداث</div>'; }

    // Activity Doughnut Chart
    renderActivityDoughnut(data.action_breakdown || {});

    // Team Radar Chart
    renderTeamRadar(hunters);

  } catch (err) {
    toast(err.message, 'error');
  }
}

function renderActivityDoughnut(breakdown) {
  const counts = { whatsapp_sent: 0, call_made: 0, deal_closed: 0, meeting_booked: 0, note_added: 0 };
  Object.keys(counts).forEach(k => { counts[k] = Number((breakdown || {})[k]) || 0; });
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
                    <div class="text-[10px] text-sky-400/30">${fmtDateTime(e.created_at)}</div>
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

// ترتيب الجدول بالضغط — السبب في modules/leads.py.
let leadsSort = '', leadsSortDir = 'desc';

function _paintSortIndicators() {
  document.querySelectorAll('th.lt-sortable').forEach(th => {
    const i = th.querySelector('.lt-sort-ind');
    if (i) i.textContent = th.dataset.sort === leadsSort
      ? (leadsSortDir === 'desc' ? '▼' : '▲') : '';
  });
}

function _bindLeadSortHeaders() {
  document.querySelectorAll('th.lt-sortable').forEach(th => {
    if (th.dataset.bound || !th.dataset.sort) return;
    th.dataset.bound = '1';
    th.style.cursor = 'pointer';
    th.addEventListener('click', () => {
      if (leadsSort === th.dataset.sort) {
        leadsSortDir = leadsSortDir === 'desc' ? 'asc' : 'desc';
      } else { leadsSort = th.dataset.sort; leadsSortDir = 'desc'; }
      leadsPage = 1;
      _paintSortIndicators();
      loadLeads();
    });
  });
  _paintSortIndicators();
}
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
    // ⚠️ **`per_page` لازم يتبعت صريح.**
    //
    // `/api/admin/ads` افتراضيه **٢٠ حملة** (صفحة واحدة). والنداء
    // ده كان من غير أي بارامتر، فقايمة الفلتر كانت بتعرض أول ٢٠
    // بس — والباقي **مختفي من غير أي رسالة**.
    //
    // اتشاف على الإنتاج (٢٢ سبتمبر) وفيه ٢١ حملة: واحدة ناقصة.
    // والمشكلة بتكبر مع كل حملة جديدة، وهي من النوع اللي محدش
    // بيلاحظه — الفلتر شغّال، بس الحملة اللي بتدوّر عليها مش
    // موجودة فيه.
    //
    // الفلتر محتاج **كل** الحملات مش صفحة منها.
    if (campSel.options.length <= 1) { try { const cd = await api('/api/admin/ads?per_page=500'); (cd.campaigns || cd.ads || []).forEach(c => campSel.add(new Option(c.name || c.campaign_name || c.id, c.id))); } catch (e) {} }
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
// فلاتر النص والأرقام: debounce so we don't hammer the server on every keystroke
(function(){
  let _leadFilterT;
  ['leads-filter-nationality','leads-filter-community','leads-filter-meta-form','leads-filter-budget-min','leads-filter-budget-max'].forEach(id => {
    const el = $('#' + id);
    if (el) el.addEventListener('input', () => { clearTimeout(_leadFilterT); _leadFilterT = setTimeout(() => { leadsPage = 1; loadLeads(); }, 450); });
  });
})();

// التبويبات: '', 'active', 'deal', 'pool'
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

// كروت أفقية غنية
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
      // كان `() => { (c.onclick || '') }` — بيقيّم الستّرنج وبيرميها من غير ما
      // ينادي حاجة. الزرار كان شكله شغّال بس مايعملش أي فعل. `c.onclick` هنا
      // دايمًا اسم دالة عامة زي 'showProjectModal()' — بنستخرج الاسم وننادي
      // window[name] فعليًا، من غير eval/Function عشان الـCSP.
      : `<button type="button" class="btn ${cls}" ${__on('click', () => { const fn = (c.onclick || '').replace(/\(\)\s*$/, ''); if (fn && typeof window[fn] === 'function') window[fn](); })}>${inner}</button>`;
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
// ═══════════════════════════════════════════════════════════════
//  قايمة الأدوار — مصدر واحد، بيطابق ROLE_GRANTS في السيرفر
// ═══════════════════════════════════════════════════════════════
//
//  ⚠️ **ليه دالة بدل خيارات مكتوبة في القالب:**
//
//  كانت مكتوبة بالإيد في مكانين، والاتنين اختلفوا:
//    · فورم **الإضافة**  → ٣ أدوار (مندوب، مدير، أدمن)
//    · فورم **التعديل**  → ٥ أدوار (زيادة تيلي سيلز ومحاسب)
//
//  يعني ماكانش ينفع تعمل حساب «تيلي سيلز» من الأول — لازم تعمله
//  مندوب وبعدين تفتح التعديل وتغيّره. ومحدش لاحظ لأن الفورمين مش
//  بيتفتحوا ورا بعض.
//
//  والقايمة كمان لازم تحترم **مين يقدر يمنح مين**: `ROLE_GRANTS`
//  في core.py بيقول الأدمن مايقدرش يعمل owner (تصعيد صلاحية).
//  عرض خيار السيرفر هيرفضه = 403 في وش المستخدم.
//
//  ⚠️ `currentRoleRaw()` مش `currentRole()` — التانية بتطبّع
//  `owner` لـ`admin`، فالمالك كان هيخسر قدرته إنه يعيّن مالك تاني.
const ROLE_LABELS = {
  sales_agent: 'موظف مبيعات',
  telesales: 'تيلي سيلز',
  accountant: 'محاسب',
  manager: 'مدير فريق',
  admin: 'أدمن',
  owner: 'مالك',
};
// مرآة لـ`ROLE_GRANTS` في core.py — أي تعديل هناك لازم يتعمل هنا.
const ROLE_GRANTS_UI = {
  owner: ['sales_agent', 'telesales', 'accountant', 'manager', 'admin', 'owner'],
  admin: ['sales_agent', 'telesales', 'accountant', 'manager', 'admin'],
  manager: ['sales_agent', 'telesales', 'accountant'],
};

function fillRoleOptions(sel, current) {
  if (!sel) return;
  const mine = (typeof currentRoleRaw === 'function') ? currentRoleRaw() : 'admin';
  const allowed = ROLE_GRANTS_UI[mine] || ROLE_GRANTS_UI.admin;
  sel.innerHTML = allowed
    .map(r => `<option value="${r}">${ROLE_LABELS[r] || r}</option>`).join('');
  // ⚠️ الدور الحالي بيتضاف حتى لو مش في قايمة المنح.
  // من غيره، فتح ملف موظف `owner` بحساب أدمن كان بيسيب القايمة على
  // أول خيار، والحفظ **بيخفّض المالك من غير ما حد يقصد** (حصل فعلاً).
  if (current && !allowed.includes(current)) {
    const o = document.createElement('option');
    o.value = current;
    o.textContent = (ROLE_LABELS[current] || current) + ' (الدور الحالي)';
    sel.appendChild(o);
  }
  if (current) sel.value = current;
}

function openEmployeeModal() {
  fillRoleOptions(document.getElementById('emp-role'), 'sales_agent');
  document.getElementById('employee-modal')?.classList.remove('hidden');
}

/* نفس المكوّن بس جوّه صف جدول */
function emptyStateRow(colspan, cfg) {
  return `<tr><td colspan="${colspan}" style="padding:0;border:none;">${renderEmptyState(cfg)}</td></tr>`;
}

/* ══════════════════════════════════════════════════════════════════
   هيكل التحميل للجداول
   ══════════════════════════════════════════════════════════════════

   ⚠️ الجداول كانت بتعرض سطر واحد مكتوب فيه «جاري التحميل…» في
   ٣٧ مكان. المشكلة مش الجمالية:

   السطر الواحد بيخلّي الجدول ينكمش لارتفاع صف واحد، وبعدين يفرد
   لعشرين صف لما الداتا توصل. يعني الصفحة بتقفز في كل تحميل — واللي
   بيدوس على حاجة في اللحظة دي بيلاقي إيده وقعت على حاجة تانية.

   الهيكل بياخد نفس مساحة الداتا الحقيقية تقريبًا، فالقفزة بتختفي،
   والمستخدم بيشوف شكل اللي جاي بدل جملة.

   `class="skeleton"` معرّف في `static/css/components.css` وبيحترم
   `prefers-reduced-motion` من هناك. */
function skeletonRows(colspan, rows) {
  const n = rows || 6;
  let out = '';
  for (let i = 0; i < n; i++) {
    out += `<tr aria-hidden="true"><td colspan="${colspan}" style="padding:10px 12px;">`
        + `<div class="skeleton" style="height:16px;width:${72 + (i % 3) * 9}%;"></div>`
        + '</td></tr>';
  }
  // ⚠️ قارئ الشاشة لازم يعرف إن فيه تحميل شغّال. الصفوف نفسها
  // `aria-hidden` (زخرفة)، والرسالة دي هي اللي بتتقري.
  return '<tr class="sr-only-row"><td colspan="' + colspan + '" '
       + 'style="padding:0;border:none;height:0;overflow:hidden;">'
       + '<span role="status">جاري التحميل</span></td></tr>' + out;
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
          <span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status}</span>${followupChip(l)}
        </div>
        <div class="lc-meta" style="margin-top:5px;">
          <span style="font-family:var(--font-mono);color:var(--color-text-muted);">${esc(l.phone || '—')}</span>
          ${meta.length ? '<span class="lc-hidemobile">·</span> ' + meta.join(' ') : ''}
        </div>
      </div>
      <div class="lc-hidemobile" style="text-align:center;flex-shrink:0;">
        <div style="font-size:var(--fs-xs);color:var(--color-text-dim);margin-bottom:3px;">التقييم</div>
        <span style="display:inline-block;min-width:34px;padding:3px 9px;border-radius:999px;font-weight:var(--fw-bold);font-family:var(--font-heading);color:${sc};border:1px solid ${sc};">${scoreLabel}</span>
      </div>
      <div class="lc-hidemobile" style="text-align:end;flex-shrink:0;min-width:120px;">
        <!-- الاسم لوحده من غير عنوان بيتقري «اللي ضاف الليد». وهو
             assigned_to — المسؤول الحالي. نفس اللبس اللي كان في
             عنوان عمود الجدول.
             ملحوظة: ممنوع باك-تيك في التعليق ده — إحنا جوّه
             template literal، والباك-تيك بيقفله ويكسر الملف. -->
        <div style="font-size:var(--fs-xs);color:var(--color-text-dim);">المسؤول</div>
        <div style="font-size:var(--fs-xs);color:var(--color-text);font-weight:var(--fw-medium);">${empName(l.assigned_to)}</div>
        <div style="font-size:var(--fs-xs);color:var(--color-text-dim);margin-top:2px;">${dateCell}</div>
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

// ⚠️ كان `confirm()` — نافذة نظام بتقفل الصفحة وبتطلب ضغطة زيادة
// على **كل** عملية صح عشان تحمي من الغلط النادر. الموظف بيدوس
// «تمام» من غير ما يقرا، فأول ما يغلط بجد بيدوس بنفس السرعة.
//
// دلوقتي: الحذف بيحصل في الواجهة على طول، والنداء الحقيقي بيتأجّل
// ٦ ثواني. «تراجع» بيلغي النداء **قبل** ما يحصل — مش بيرجّع حاجة
// اتمسحت، فمش محتاجين أي مسار استرجاع في السيرفر.
async function deleteLead(leadId) {
  undoAction({
    text: '🗑️ الليد اتمسح',
    run: async function () {
      try {
        await api(`/api/leads/${leadId}`, { method: 'DELETE' });
        selectedLeadIds.delete(leadId);
        loadLeads();
      } catch (e) {
        toast(e.message, 'error');
        loadLeads();   // رجّع الصف — الحذف مانجحش
      }
    },
    onUndo: function () { loadLeads(); },
  });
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
    setHtmlIfChanged(body, emptyStateRow(14, esLeadsEmpty()));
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
    <tr ${__on('click', () => { openLeadDetail((l.id)) })} class="lt-row">
      <td ${__on('click', (event) => { event.stopPropagation() })}><input type="checkbox" data-id="${l.id}" class="lead-checkbox accent-amber-500 cursor-pointer" ${isChecked} ${__on('change', () => { updateLeadSelectionState() })} /></td>
      <td class="lt-rank">${rank}</td>
      <td>${nameCell}</td>
      <td class="lt-phone">${esc(l.phone || '—')}</td>
      <!-- ⚠️ العمودين دول كانوا **متبادلين** بالنسبة لترويستهم:
           «الحملة» كانت بتعرض المشروع (فاضي في أغلب الليدز)،
           و«المصدر» بتعرض اسم الحملة. يعني الفريق بيشوف «فيردانا»
           و«Verdana ad» تحت خانة المصدر — وهي حملات مش مصادر،
           والمصدر الحقيقي (يدوي/واتساب/إعلان) مكانش بيظهر خالص. -->
      <td class="lt-muted-sm">${esc(l.utm_campaign || l.source_detail || l.projects?.name || '—')}</td>
      <td class="lt-muted-xs">${esc(sourceLabel(l.source) || '—')}</td>
      <td class="lt-muted-xs">${l.developer || '—'}</td>
      <td><span class="chip status-${l.status}">${STATUS_LABELS[l.status] || l.status}</span>${followupChip(l)}</td>
      <td class="lt-score"><span class="lt-score-pill" style="color:${color};border-color:${color};">${scoreLabel}</span></td>
      <td class="lt-muted-sm">${empName(l.assigned_to)}</td>
      <td>${l.pinned_note ? `<span class="lt-note" title="${esc(l.pinned_note)}">📌 ${esc(l.pinned_note)}</span>` : '<span class="lt-dash">—</span>'}</td>
      <td class="lt-date">${dateCell}</td>
      <td class="lt-date${l.assigned_at ? ' is-set' : ''}">${assignedAtCell}</td>
      <td ${__on('click', (event) => { event.stopPropagation() })} class="lt-actions">
        <button ${__on('click', () => { openEditLead((l.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
        <button ${__on('click', () => { openReassign((l.id)) })} class="btn btn-ghost btn-sm" title="تحويل لموظف">↪️</button>
        <button ${__on('click', () => { deleteLead((l.id)) })} class="btn btn-danger-ghost btn-sm lt-del" title="حذف">🗑️</button>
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
                ${l.email ? `<div style="font-size:var(--fs-xs); color: var(--color-text-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${esc(l.email)}</div>` : ''}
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

// ⚠️ صورة الموظف الحقيقية لو رافع واحدة، وإلا أول حرف على لون حسابه.
// الصور بتتخزّن في `employees.avatar_url` كـdata URL من صفحة «حسابي»،
// لكن معظم الشاشات كانت بترسم الحرف الأول بس وتتجاهلها — فالموظف
// يرفع صورته ومايشوفهاش هو ولا زمايله في أي مكان. مقاس واحد للاتنين
// عشان الصفوف ماتترجّعش لما بعض الناس عندهم صور والباقي لأ.
// لون نص مقروء فوق أي خلفية — إضاءة نسبية (WCAG) وبعدين اختيار
// الأبيض أو الغامق حسب أيهم أعلى تباينًا.
//
// ⚠️ ليه محسوب مش ثابت: لون الأفاتار جاي من الداتا (`avatar_color`)
// وممكن يكون أي لون. الحرف كان أبيض **دايمًا**، فعلى خلفية فاتحة
// (سماوي مثلًا) التباين بيوصل 1.5:1 والحرف بيختفي. CSS ماتقدرش
// تحسب ده لأنها ماتعرفش قيمة اللون وقت الكتابة.
function readableOn(hex) {
  try {
    let h = String(hex || '').replace('#', '').trim();
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    if (h.length !== 6) return '#fff';
    const ch = [0, 2, 4].map((i) => {
      const v = parseInt(h.substr(i, 2), 16) / 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    const L = 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
    // تباين الأبيض فوقه  مقابل  تباين الغامق (#0F172A، إضاءته 0.0080)
    return (1.05 / (L + 0.05)) >= ((L + 0.05) / 0.0580) ? '#fff' : '#0F172A';
  } catch (e) {
    console.warn('readableOn failed, defaulting to white:', e);
    return '#fff';
  }
}

function empAvatarHtml(person, size, extraStyle) {
  const s = size || 40;
  const base = `width:${s}px;height:${s}px;border-radius:50%;flex-shrink:0;object-fit:cover;${extraStyle || ''}`;
  if (person && person.avatar_url) {
    return `<img src="${esc(person.avatar_url)}" alt="${esc(person.full_name || '')}" style="${base}display:block;"/>`;
  }
  const letter = esc(((person && (person.full_name || person.email)) || '?').charAt(0).toUpperCase());
  const color = (person && person.avatar_color) || '#2563EB';
  return `<div style="${base}display:flex;align-items:center;justify-content:center;color:${readableOn(color)};font-weight:800;font-size:${Math.round(s * 0.4)}px;background:${color};">${letter}</div>`;
}

// ============================================================
// لوحة المندوبين الجانبية (صفحة الليدز)
// ============================================================
