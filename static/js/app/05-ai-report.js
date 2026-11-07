/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 5 من 6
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
        <div class="text-[10px] text-slate-600 mt-3">تم التوليد: ${d.generated_at ? fmtDateTime(d.generated_at) : '—'}</div>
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


// ═══════════════════════════════════════════════════════════
//  كارت وضع صائب — نشط / مراقبة
// ═══════════════════════════════════════════════════════════
//
//  ⚠️ الكارت ده مش زينة. التوزيع والسحب التلقائي بيغيّروا صاحب
//  الليد من غير ما حد يدوس حاجة — والموظف بيلاقي ليد كان شغّال
//  عليه اختفى من قايمته ومحدش يعرف يقوله ليه. الشكوى دي وصلت من
//  الفريق فعلاً، وده المفتاح اللي بيوقّفها.
//
//  في وضع المراقبة صائب بيفضل يقرا ويحلّل ويقترح **بالظبط زي ما
//  هو** — اللي بيقف هو التنفيذ التلقائي بس.
//
//  الأزرار بتتبني بـ__on عشان الـCSP الصارم على /admin.
async function renderAgentModeCard() {
  const host = document.getElementById('agent-mode-card');
  if (!host) return;

  // ⚠️ **بنفحص الدور قبل ما نبعت، مش بعد ما يترفض.**
  //
  // المسار محمي بـ`check_role(['admin','manager','owner'])`، فالمندوب
  // كان بياخد ٤٠٣ في كل مرة يفتح شاشة الوكيل. الـ`catch` كان بيخفي
  // الكارت فالمستخدم مايشوفش حاجة غلط — **بس المتصفح بيسجّل خطأ
  // ٤٠٣ في الكونسول في كل فتحة**.
  //
  // ده اتكشف أول ما شاشة الوكيل دخلت `smoke.js` (٩ سبتمبر) — كانت
  // بره كل فحوصات المتصفح، فالضجيج ده عاش من غير ما حد يشوفه.
  //
  // وضجيج الكونسول مش تفصيلة: هو اللي بيخلّي الخطأ الحقيقي يضيع
  // وسط أخطاء متوقعة، وبيفشّل أي حارس بيراقب الكونسول.
  const _r = currentRole();
  if (_r !== 'admin' && _r !== 'manager' && _r !== 'owner') {
    host.innerHTML = '';
    return;
  }
  let d;
  try {
    d = await api('/api/agent/mode');
  } catch (e) {
    host.innerHTML = '';
    return;
  }
  const observing = !!d.observing;
  const canSwitch = currentRole() === 'admin' || currentRole() === 'owner';
  host.innerHTML = `
    <div class="card rounded-xl p-3" style="border:1px solid ${observing ? 'rgba(245,158,11,.45)' : 'rgba(34,197,94,.40)'}">
      <div class="flex items-center justify-between gap-2 mb-2">
        <div class="font-bold text-sm">${observing ? '⏸️ صائب في وضع المراقبة' : '▶️ صائب نشط'}</div>
        <span class="text-[10px] px-2 py-0.5 rounded-full"
              style="background:${observing ? 'rgba(245,158,11,.15);color:#f59e0b' : 'rgba(34,197,94,.15);color:#22c55e'}">
          ${observing ? 'بيتفرّج ويتعلّم' : 'بينفّذ'}
        </span>
      </div>
      <div class="text-[11px] text-slate-400 leading-5 mb-2">
        ${observing
          ? '❌ مفيش توزيع تلقائي · ❌ مفيش سحب ليدز من الموظفين<br>✅ التحليل والاقتراحات والتنبيهات شغّالة عادي'
          : '⚠️ التوزيع التلقائي والسحب شغّالين — الليدز ممكن تتنقل من موظف لموظف من غير ما حد يدوس'}
      </div>
      ${canSwitch ? `
      <button id="agent-mode-btn" ${__on('click', function () { setAgentMode(observing ? 'active' : 'observe', this); })}
              class="w-full text-xs font-bold px-3 py-2 rounded-lg cursor-pointer"
              style="background:${observing ? 'rgba(34,197,94,.15);color:#22c55e' : 'rgba(245,158,11,.15);color:#f59e0b'}">
        ${observing ? '▶️ شغّل الوضع النشط' : '⏸️ أوقف التوزيع والسحب'}
      </button>` : '<div class="text-[10px] text-slate-500">التغيير للأدمن أو الأونر بس</div>'}
    </div>`;
}

async function setAgentMode(mode, btn) {
  if (btn) { btn.disabled = true; btn.textContent = 'بنغيّر…'; }
  try {
    const d = await api('/api/agent/mode', { method: 'POST', body: { mode }, raw: true });
    toast(d.message || 'اتغيّر ✅');
  } catch (e) {
    toast(e.message || 'التغيير مانفّذش', 'error');
  }
  renderAgentModeCard();
}

// ══════════════════════════════════════════════════════════════
//  قياس الوكيل — الأرقام قدام عين اللي مسؤول عنه
// ══════════════════════════════════════════════════════════════
//
//  فحص ٩ سبتمبر طلّع إن الوكيل اتندهش **صفر مرة في ٤٨ ساعة**
//  ومحدش كان يعرف — مفيش مقياس يقول «الاستخدام نزل» لأن مفيش
//  مقياس أصلاً.
//
//  الشريط ده بيخلّي الرقم يبان لأول واحد بيفتح الشاشة. جدول
//  بيتملّى ومحدش بيبصله مابيغيّرش أي قرار.
//
//  للأدمن والمدير بس — المندوب مالوش لازمة بالأرقام دي.
async function renderAgentTelemetry() {
  const host = document.getElementById('agent-telemetry');
  if (!host) return;
  const r = currentRole();
  if (r !== 'admin' && r !== 'manager') { host.innerHTML = ''; return; }
  try {
    const d = await api('/api/agent/telemetry?days=7');
    const t = (d && d.data) || d || {};
    if (!t.runs) {
      // ⚠️ صفر استخدام **مش** حالة فاضية — دي أهم رسالة ممكن
      // الشاشة تقولها. الميزة مبنية ومحدش بيستخدمها.
      host.innerHTML = '<span style="color:var(--color-warning);">'
        + '⚠️ صفر استخدام آخر ٧ أيام</span>';
      return;
    }
    const lat = (t.latency_ms && t.latency_ms.p50) || 0;
    host.innerHTML =
      '<span style="color:var(--color-text-muted);">'
      + esc(String(t.runs)) + ' سؤال · '
      + esc(String(t.users)) + ' مستخدم · '
      + esc(String(t.success_rate == null ? '—' : t.success_rate)) + '% نجاح · '
      + esc(String(Math.round(lat / 100) / 10)) + 'ث وسيط'
      + '</span>';
  } catch (e) {
    host.innerHTML = '';   // القياس مايكسرش الشاشة
  }
}

async function loadAgentChat() {
  const box = document.getElementById('agent-messages');
  if (!box) return;
  box.innerHTML = '<div class="text-slate-500 text-sm text-center py-6">🧠 صائب بيجهّز نفسه…</div>';
  // السياق بيتصفّر مع كل فتح للشاشة — محادثة إمبارح مالهاش لازمة
  // النهاردة، وسحبها في البرومبت تكلفة بلا فايدة.
  _agentHistory = [];
  renderAgentTelemetry();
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
  _bindNewChat();
  loadAgentFeed();
  renderAgentModeCard();
}

// زرار «محادثة جديدة»: بيمسح ذاكرة الوكيل على السيرفر كمان، مش بس
// هنا. الذاكرة المتراكمة كانت بتحرف الإجابة — سؤال عن عدد الليدز
// رجع اقتراح توزيع لإن آخر كلام في الذاكرة كان عن التوزيع.
// ⚠️ addEventListener عادي مش data-h-click: ده بيعتمد على ملف
// الهاندلرز المولّد، واللي كان سبب موت ٣١٧ زرار في ٨ سبتمبر.
function _bindNewChat() {
  const b = document.getElementById('agent-new-chat');
  if (!b || b.dataset.bound) return;
  b.dataset.bound = '1';
  b.addEventListener('click', async () => {
    b.disabled = true;
    try { await api('/api/agent/memory', { method: 'DELETE' }); } catch (e) {}
    b.disabled = false;
    loadAgentChat();
  });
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
//  المرفقات — صائب بقى يشوف
// ═══════════════════════════════════════════════════════════
//  الصورة بتتبعت base64 جوه نفس الطلب. السيرفر بيقراها بموديل
//  رؤية وبيحط الوصف مع السؤال كبيانات.
let _agentFile = null;              // { name, mime, b64 }
const _AGENT_FILE_MAX = 5 * 1024 * 1024;

function agentPickFile() {
  document.getElementById('agent-file')?.click();
}

function agentFilePicked() {
  const inp = document.getElementById('agent-file');
  const label = document.getElementById('agent-attach-name');
  const f = inp?.files?.[0];
  if (!f) { _agentClearFile(); return; }
  if (f.size > _AGENT_FILE_MAX) {
    toast('الملف كبير — أقصى حجم ٥ ميجا', 'error');
    _agentClearFile();
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    // النتيجة data URL: "data:image/png;base64,AAAA"
    _agentFile = { name: f.name, mime: f.type || 'image/jpeg', b64: String(reader.result || '') };
    if (label) {
      label.textContent = `📎 ${f.name} — هيتبعت مع سؤالك الجاي`;
      label.classList.remove('hidden');
    }
  };
  reader.onerror = () => {
    toast('مقدرتش أقرا الملف', 'error');
    _agentClearFile();
  };
  reader.readAsDataURL(f);
}

function _agentClearFile() {
  _agentFile = null;
  const inp = document.getElementById('agent-file');
  const label = document.getElementById('agent-attach-name');
  if (inp) inp.value = '';
  if (label) { label.textContent = ''; label.classList.add('hidden'); }
}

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
  // مرفق من غير سؤال مقبول — «شوف ده وقوللي رأيك»
  if (!msg && !_agentFile) return;
  if (input && !preset) input.value = '';

  const box = document.getElementById('agent-messages');
  const sentFile = _agentFile;
  box.insertAdjacentHTML('beforeend', _agentBubble(
    'me', esc(msg) + (sentFile ? `<div class="text-xs opacity-70 mt-1">📎 ${esc(sentFile.name)}</div>` : '')));
  box.scrollTop = box.scrollHeight;
  _agentThinking(true);
  _agentClearFile();

  try {
    // المسار الذكي: الموديل بينده أدوات حقيقية ويرد من بيانات فعلية
    const body = { message: msg, history: _agentHistory };
    if (sentFile) { body.image = sentFile.b64; body.mime_type = sentFile.mime; }
    const d = await api('/api/agent/ask', { method: 'POST', body });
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
        <div class="text-[10px] text-slate-600 mt-0.5">${f.at ? fmtDateTime(f.at) : ''}</div>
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
      // ⚠️ «نشِط ويعمل ✅» كانت بتتكتب طول ما فيه أوزان محفوظة —
      // حتى لو اتدرّبت على خصائص قديمة والنظام بقى بيحسب غيرها.
      // ساعتها كل ليد تقييمه ٥٠ بالظبط والشاشة مطمّنة.
      if (data.is_stale) {
        statusBadge.textContent = '⚠️ محتاج إعادة تدريب';
        statusBadge.className = 'font-bold text-crm-warning';
      } else {
        statusBadge.textContent = window.t ? window.t('ml_status_trained') : 'نشِط ويعمل ✅';
        statusBadge.className = 'font-bold text-crm-success';
      }
      const staleBox = document.getElementById('ml-stale-note');
      if (staleBox) {
        staleBox.textContent = data.is_stale ? (data.stale_reason || '') : '';
        staleBox.style.display = data.is_stale ? '' : 'none';
      }
      const dt = new Date(data.trained_at);
      document.getElementById('ml-trained-at').textContent = dt.toLocaleString(window.getLang() === 'ar' ? LOC() : 'en-US');
      document.getElementById('ml-samples').textContent = (data.samples || 0) + ' ' + (window.getLang() === 'ar' ? 'عميل' : 'leads');
      // ⚠️ رقم واحد بيخفي إنه متوسط. المدى بيقول للي بيقرا إن
      // ٨٠٪ دي بين ٧٤ و٨٩ — مش رقم دقيق يتاخد عليه قرار حاسم.
      const accTxt = ((data.accuracy || 0) * 100).toFixed(1) + '%';
      const accEl = document.getElementById('ml-accuracy');
      if (data.accuracy_min != null && data.accuracy_max != null) {
        accEl.textContent = accTxt + ' (' + (data.accuracy_min * 100).toFixed(0)
          + '–' + (data.accuracy_max * 100).toFixed(0) + ')';
      } else {
        accEl.textContent = accTxt;
      }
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
    source_present: { ar: 'وجود مصدر العميل', en: 'Source Present' },
    has_real_name: { ar: 'اسم حقيقي (مش «عميل»)', en: 'Has Real Name' },
    fresh_week: { ar: 'عمره أسبوع أو أقل', en: 'Under 1 Week' },
    fresh_month: { ar: 'عمره شهر أو أقل', en: 'Under 1 Month' },
    stale_60d: { ar: 'عدّى شهرين', en: 'Over 60 Days' },
    src_whatsapp: { ar: 'مصدره واتساب', en: 'From WhatsApp' },
    src_import: { ar: 'مصدره استيراد إكسل', en: 'From Excel Import' },
    src_ads: { ar: 'مصدره إعلانات', en: 'From Ads' }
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
            { label: (window.__t?window.__t('إجمالي'):'إجمالي'), data: campaigns.map(c => c.total), backgroundColor: 'rgba(212,168,71,0.5)', borderColor: '#D4A847', borderWidth: 1 },
            { label: (window.__t?window.__t('صفقات'):'صفقات'), data: campaigns.map(c => c.won), backgroundColor: 'rgba(34,197,94,0.5)', borderColor: '#22c55e', borderWidth: 1 },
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
    const roleLabels = { owner: 'مالك النظام', admin: 'أدمن', manager: 'مدير فريق', sales_agent: 'موظف مبيعات', telesales: 'تيلي سيلز', accountant: 'محاسب' };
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
  // كان جدول محلي ناقص منه unknown و invalid_phone — والاتنين
  // موجودين فعلاً في القاعدة (١٠,٤٨٣ و١٨ ليد)، فكانوا بيظهروا خام.
  if (l.quality) tags.push(qualityLabel(l.quality));
  if (l.source) tags.push(sourceLabel(l.source));
  if (l.property_type) tags.push(l.property_type);
  if (l.bedrooms) tags.push('🛏️ '+l.bedrooms);
  if (l.budget) tags.push('💰 '+Number(l.budget).toLocaleString());
  if (l.preferred_location) tags.push('📍 '+l.preferred_location);
  const when = mine ? (l.assigned_at ? 'استلمته '+_ofAgo(l.assigned_at) : '')
                    : (l.released_at ? 'رجع للأرشيف '+_ofAgo(l.released_at)
                       : (l.created_at ? 'اتضاف '+_ofAgo(l.created_at) : ''));
  return `<div class="lp-card ${sel?'sel':''}" style="--lpc:${col};content-visibility:auto;contain-intrinsic-size:auto 120px;" ${__on('click', () => { lpToggle((l.id),(mine?'true':'false')) })}>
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
    // ⚠️ التعطيل بقى **لكل خانة على حدة** مش بوليان واحد.
    //
    // الموظف بيعدّل بياناته الشخصية ومايعدّلش مرتبه ولا حسابه
    // البنكي. لو فتحنا الكل بناءً على `canEdit`، الخانة تقبل
    // الكتابة والسيرفر يرفضها بعدين — والمستخدم يفتكر إنه غلط
    // في حاجة. الخانة المقفولة من الأول بتقول الحقيقة.
    //
    // السيرفر هو اللي بيقرر (`editable_fields`) — الواجهة بتعرض
    // قراره مش بتاخده.
    const editable = new Set(d.editable_fields || []);
    document.querySelectorAll('#pr-modal input, #pr-modal select, #pr-modal textarea').forEach(el => {
      if (!el.id || !el.id.startsWith('pr-')) return;
      if (['pr-doc-cat', 'pr-doc-file'].includes(el.id)) return;
      const field = el.id.slice(3);
      el.disabled = !editable.has(field);
    });
    // إشارة للموظف إن فيه خانات مش بتاعته — من غيرها بيفتكرها عطل
    const adminOnly = $('#pr-admin-only-note');
    if (adminOnly) {
      const hidden = canEdit && !seeAllEditable(editable);
      adminOnly.textContent = hidden
        ? 'الخانات المالية والتعاقدية بتتظبط من الإدارة'
        : '';
    }
    $('#pr-actions').style.display = canEdit ? '' : 'none';
    { const u = $('#pr-upload-row'); if (u) u.style.display = canEdit ? '' : 'none'; }
    renderPRDocs(d.documents || []);
  } catch(e){ toast(e.message, 'error'); }
}
// الموظف بيعدّل جزء من الحقول بس — دي بتفرّق بينه وبين الأدمن
// اللي بيعدّل الكل.
function seeAllEditable(editable) {
  return PR_FIELDS.every((f) => editable.has(f));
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
    // الخانة المعطّلة مش بتتبعت — السيرفر هيرفضها برضه، بس
    // إرسالها بيخلّي رسالة الرفض تظهر على حفظ ناجح تمامًا.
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
        <div style="font-size:11px;color:var(--color-text-muted);">${PR_DOC_LABELS[d.category]||d.category||''} · ${d.uploaded_at?fmtDate(d.uploaded_at):''}</div>
      </div>
      ${d.file_url ? `<button type="button" title="عرض" class="btn btn-ghost btn-sm"
              ${__on('click', () => { viewFile((d.file_url),(d.title||d.file_name||'مستند')) })}>👁️</button>
      <a href="${esc(d.file_url)}" download title="تحميل" class="btn btn-ghost btn-sm">⬇️</a>`
      : docDownloadLocked(d)
        ? `<button type="button" title="اطلب موافقة التنزيل من الأونر" class="btn btn-ghost btn-sm" ${__on('click', () => { requestDocDownload((d.id)) })}>🔒</button>`
        : `<span class="btn btn-ghost btn-sm" title="التنزيل للأدمن/الأونر بس" style="opacity:.5;cursor:default;">🔒</span>`}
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
        <td style="font-size:var(--fs-xs);color:var(--color-text-muted);white-space:nowrap;">${o.created_at?fmtDate(o.created_at):'—'}</td>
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
  // ⚠️ `new Date(iso)` على وقت عاري (من غير Z) بتقراه **محلي**
  // مش UTC — والسيرفر بيكتب عاري. الفرق بيخلّي «من ٥ دقايق»
  // تطلع «من ٤ ساعات» أو بالسالب، والرقم يبان معقول فمحدش يشك.
  const d = (window.toDubai ? window.toDubai(iso) : new Date(iso));
  const m = Math.floor((Date.now() - d.getTime()) / 60000);
  if (m < 1) return 'دلوقتي';
  if (m < 60) return `من ${m} دقيقة`;
  const h = Math.floor(m/60); if (h < 24) return `من ${h} ساعة`;
  const dd = Math.floor(h/24); if (dd < 30) return `من ${dd} يوم`;
  return fmtDate(d);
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
const ROLE_LABELS_AR = { owner:'مالك النظام', admin:'أدمن', manager:'مدير', sales_agent:'مندوب مبيعات', telesales:'تيلي سيلز', accountant:'محاسب', hr:'موارد بشرية' };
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

// أسماء الحقول الناقصة بالعربي — «date_of_birth» مش رسالة لمستخدم.
const PR_MISSING_LABELS = {
  date_of_birth: 'تاريخ الميلاد', nationality: 'الجنسية',
  address: 'العنوان', personal_email: 'إيميلك الشخصي',
  emergency_name: 'اسم شخص للطوارئ', emergency_phone: 'رقم الطوارئ',
};

async function loadProfileNudge(empId) {
  const box = $('#ma-profile-nudge');
  if (!box) return;
  try {
    const st = await api('/api/me/profile-status');
    // ⚠️ اللافتة بتتخفي **دايمًا** الأول. من غير كده، لو الموظف
    // كمّل بياناته وفتح الشاشة تاني، اللافتة القديمة تفضل ظاهرة
    // وهو مكمّل — وبعدها بيتجاهل كل اللافتات.
    box.classList.add('hidden');
    if (st.complete) return;
    const names = (st.missing || []).map((k) => PR_MISSING_LABELS[k] || k);
    $('#ma-nudge-missing').textContent =
      `ناقص ${names.length} من ${st.total}: ${names.join(' · ')}`;
    box.classList.remove('hidden');
    __bind($('#ma-nudge-btn'), 'click', () => {
      openPR('employee', empId, ($('#ma-name')?.textContent) || 'ملفي', 'info');
    });
  } catch (e) {
    // فشل الفحص = مفيش لافتة. لافتة غلط أسوأ من مفيش لافتة.
    box.classList.add('hidden');
  }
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

    loadProfileNudge(empId);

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
            ${doc.file_url ? `<button type="button" title="عرض" class="btn btn-ghost btn-sm" style="padding:2px 8px;"
                    ${__on('click', () => { viewFile((doc.file_url),(doc.title||doc.file_name||'مستند')) })}>👁️</button>
            <a href="${esc(doc.file_url)}" download title="تحميل" class="btn btn-ghost btn-sm" style="padding:2px 8px;">⬇️</a>`
            : docDownloadLocked(doc)
              ? `<button type="button" title="اطلب موافقة التنزيل" class="btn btn-ghost btn-sm" style="padding:2px 8px;" ${__on('click', () => { requestDocDownload((doc.id)) })}>🔒</button>`
              : `<span class="btn btn-ghost btn-sm" style="padding:2px 8px;opacity:.5;">🔒</span>`}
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

async function loadMySalary(){
  const host = $('#ma-salary');
  if (!host) return;
  try {
    const d = await api('/api/me/salary');
    const paid = !!d.paid_this_month;
    const basic = d.basic_salary != null ? Number(d.basic_salary).toLocaleString() + ' د.إ' : '—';
    const rows = (d.payments || []).slice(0, 6).map(p => `
      <div style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid var(--color-divider);">
        <span style="color:var(--color-text-muted);">${esc(p.expense_date || '—')}</span>
        <span style="color:var(--color-text);">${Number(p.amount||0).toLocaleString()} د.إ</span>
        <span style="color:${p.status === 'pending' ? 'var(--color-warning)' : 'var(--color-success)'};">${p.status === 'pending' ? 'معلّق' : 'مدفوع'}</span>
      </div>`).join('');
    host.innerHTML = `
      <div class="flex items-center justify-between" style="margin-bottom:var(--space-3);">
        <span style="color:var(--color-text-muted);">الراتب الأساسي: <b style="color:var(--color-text);">${basic}</b></span>
        <span class="badge" style="background:${paid ? 'var(--color-success)' : 'var(--color-warning)'};color:#fff;padding:4px 10px;border-radius:999px;font-size:12px;">
          ${paid ? '✅ اتحصّل الشهر ده' : '⏳ لسه ما اتحصّلش الشهر ده'}
        </span>
      </div>
      ${rows || '<div style="color:var(--color-text-muted);">مفيش دفعات مسجّلة لسه.</div>'}`;
  } catch (e) {
    host.innerHTML = '';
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
    loadMySalary();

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
            ${due ? `<span style="color:${overdue?'var(--color-danger)':'inherit'};">📅 ${fmtDate(due)}${overdue?' (متأخرة)':''}</span>` : ''}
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
