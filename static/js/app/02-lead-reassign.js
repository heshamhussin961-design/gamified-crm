/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 2 من 6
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
  // ⚠️ الشريط ده للأدمن والمانيجر بس، والمسارين اللي بيغذّوه
  // محميين. من غير الفحص ده المندوب كان بياخد 403 على الاتنين في
  // كل مرة يفتح شاشة الليدز.
  const _r = (typeof currentRole === 'function') ? currentRole() : '';
  if (_r !== 'admin' && _r !== 'manager') {
    AGENTS_PANEL = [];
    const _p = document.getElementById('lead-agents-panel');
    if (_p) _p.style.display = 'none';
    return;
  }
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
// ⚠️ **الحتة دي كانت أكبر مصدر بطء في النظام كله — التفصيلة مهمة.**
//
// كانت `setInterval` خام كل **٥ ثواني**، وفحص الظهور بتاعها كان
// `panel.style.display === 'none'` — والقيمة دي بتفضل `''` بعد ما
// المستخدم يسيب شاشة الليدز، لأن اللي بيتخفي هو الـ`section` مش
// الشريط. يعني النبضة كانت شغّالة **على كل شاشة، للأبد**، ومحدش
// بيوقّفها لا `navigate()` ولا حاجة.
//
// وكل نبضة بتنده `/api/admin/employees/report` — اللي كان بيسحب كل
// صفوف `leads` (٢٠ ألف صف) ويعدّهم في بايثون. يعني لكل أدمن/مدير
// فاتح النظام: ٢٠ ألف صف من القاعدة كل ٥ ثواني، طول اليوم، على كل
// الشاشات. ده كان بيبطّئ كل طلب تاني في النظام — وده اللي كل الفريق
// كان بيحسّه «تهنيج».
//
// اتصلّح بتلاتة مع بعض:
//   ١. `offsetParent` — الفحص الحقيقي للظهور. بيرجّع null لو أي أب
//      مخفي، مش الشريط نفسه بس.
//   ٢. `viewInterval` — `navigate()` بيلغيها لما تسيب الشاشة.
//   ٣. ٢٠ ثانية بدل ٥. الأرقام دي عدّاد جانبي، مش شاشة تداول.
//
// ومع الكاش على المسار نفسه (٢٠ ثانية)، النداءات من أجهزة/تبويبات
// نفس المستخدم بتتجمّع في استعلام واحد.
let _agentsPollTimer = null;
const AGENTS_POLL_MS = 20000;
function _agentsPollTick() {
  try {
    const panel = document.getElementById('lead-agents-panel');
    if (!panel || !panel.offsetParent || document.hidden) return;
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
  // `viewInterval` بيسجّلها في سجل تايمرات الشاشة، و`navigate()`
  // بيلغي السجل كله قبل ما يحمّل شاشة تانية. المتغيّر بيتصفّر عشان
  // الرجوع لشاشة الليدز يسجّل واحدة جديدة بدل ما تفضل ميتة.
  if (!_agentsPollTimer && typeof viewInterval === 'function') {
    _agentsPollTimer = viewInterval(_agentsPollTick, AGENTS_POLL_MS);
    _viewTimersHook(() => { _agentsPollTimer = null; });
  }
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
    if (!_mEmps) { res.innerHTML = '<div class="text-slate-500 py-3 text-center">⏳ جاري التحميل…</div>'; try { _mEmps = (await api('/api/admin/employees')).employees || []; } catch(e) { res.innerHTML = '<div class="text-crm-danger py-3">'+esc(e.message)+'</div>'; return; } }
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
    if (!_mProjs) { res.innerHTML = '<div class="text-slate-500 py-3 text-center">⏳ جاري التحميل…</div>'; try { _mProjs = (await api('/api/projects')).projects || []; } catch(e) { res.innerHTML = '<div class="text-crm-danger py-3">'+esc(e.message)+'</div>'; return; } }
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
  // ⚠️ الترتيب اللي المستخدم اختاره بالضغط على رأس العمود.
  // من غيره القايمة دايمًا بتاريخ الإنشاء، وعمود «تاريخ التوزيع»
  // بيبان مبعثر — مستحيل عمودين يبقوا مرتّبين في نفس الوقت.
  if (typeof leadsSort !== 'undefined' && leadsSort) {
    qs.set('sort', leadsSort);
    qs.set('dir', leadsSortDir || 'desc');
  }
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
  // فلاتر العقار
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
    const when = v.at ? fmtDateTime(v.at) : '—';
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
    const when = h.at ? fmtDateTime(h.at) : '';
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

// ============================================================
// ⏰ مؤقّت المتابعة
// ============================================================
//
//  ⚠️ الميزة دي كانت شغّالة في السيرفر و**مخفية تمامًا** عن الموظف.
//
//  `PATCH /api/leads/<id>/followup` موجود من زمان، و`followup-sweep`
//  بيلف كل ساعة: أي ليد مؤقّته خلص من غير أكشن **بيتسحب** من
//  الموظف ويتعيّن لواحد تاني. والتعليق في `app.py` بيقول بالنص إن
//  السبب بيتسجّل في سجل التدقيق بس ومش بيظهر للموظف.
//
//  يعني كان فيه نظام بيسحب الشغل من تحت إيد الناس، ومفيش في
//  الواجهة أي طريقة يحددوا بيها المدة، ولا يشوفوا الوقت الفاضل،
//  ولا حتى يعرفوا إن الحكاية دي موجودة. كلمة `followup` مكانتش
//  موجودة ولا مرة في `static/js/` كلها.
//
//  ده مش نقص ميزة — ده نظام بيعاقب على حاجة مش معلن عنها.

const FOLLOWUP_PRESETS = [1, 3, 7, 14];

// اللون بيتغيّر مع قرب الموعد، **ومعاه نص** — الرسالة ماتتنقلش
// باللون لوحده (ناس بتعمي ألوان، والشاشة بتتبص عليها بسرعة).
function followupTone(hoursLeft) {
  if (hoursLeft == null) return { key: 'none', color: 'var(--color-text-dim)' };
  if (hoursLeft <= 0)    return { key: 'over', color: '#ff2d78' };
  if (hoursLeft <= 24)   return { key: 'soon', color: '#ffb703' };
  return { key: 'ok', color: '#39ff14' };
}

// ⚠️ النص هنا متبني بالجمع (`+`) مش بقوالب نصية، والأرقام مفصولة
// عن الكلمات. السبب مش تفضيل شكلي: `tools/i18n_extract.js` بيقسّم
// على `${...}`، فقالب زي `فاضل ${d} يوم` بيطلّع شظية «يوم${h ?»
// كأنها نص للمستخدم — ثغرة ترجمة وهمية بتفضل في التقرير للأبد.
//
// والترجمة نفسها بتتم بقواعد في `static/js/i18n.js` مش بمدخل
// قاموس، لأن «فاضل ٣ يوم» و«فاضل ٤ يوم» مدخلين مختلفين — نفس
// المنطق المكتوب هناك لـ«٥ رسائل».
function followupLabel(deadlineIso) {
  if (!deadlineIso) return { text: 'مفيش مؤقّت', hours: null };
  const ms = new Date(deadlineIso).getTime() - Date.now();
  const hours = ms / 3600000;
  if (hours <= 0) return { text: 'المدة خلصت', hours };
  const d = Math.floor(hours / 24);
  const h = Math.floor(hours % 24);
  if (d >= 1) return { text: 'فاضل ' + d + ' يوم', hours };
  const m = Math.max(1, Math.floor(hours * 60));
  return { text: hours >= 1 ? 'فاضل ' + (h || 1) + ' ساعة'
                            : 'فاضل ' + m + ' دقيقة', hours };
}

// شارة مختصرة للجدول والكروت — عشان الموظف يشوف اللي قرب يتسحب
// من غير ما يفتح كل ليد لوحده. بترجّع نص فاضي لو مفيش مؤقّت، فمش
// بتزحم الصفوف العادية.
//
// ⚠️ بتتنادى من `01-config-supabase.js` (ملف بيتحمّل **قبل** ده).
// ده آمن لأن النداء وقت الرسم مش وقت التحميل — الرفع بين الملفات
// مابيشتغلش، بس الدالة بتبقى معرّفة خلاص لما المستخدم يفتح الشاشة.
function followupChip(lead) {
  const dl = lead && lead.followup_deadline;
  if (!dl) return '';
  const info = followupLabel(dl);
  const tone = followupTone(info.hours);
  if (tone.key === 'ok') return '';   // بعيد — مالوش لازمة يزحم
  const short = info.hours <= 0 ? 'المدة خلصت' : info.text;
  return `<span title="مؤقّت المتابعة: ${esc(info.text)}"
    style="display:inline-block;margin-inline-start:6px;padding:2px 7px;border-radius:999px;
           font-size:11px;font-weight:var(--fw-bold);white-space:nowrap;
           color:${tone.color};border:1px solid ${tone.color};background:var(--color-surface);">
    ⏰ ${esc(short)}</span>`;
}

function renderFollowupTimer(lead) {
  const box = document.getElementById('ld-followup');
  if (!box) return;

  const info = followupLabel(lead && lead.followup_deadline);
  const tone = followupTone(info.hours);
  const id = lead && lead.id ? lead.id : ldCurrentId;

  // ⚠️ `function () {}` مش سهم. السهم `=>` فيه `>`، و
  // `tools/i18n_extract.js` بيقصّ الوسوم بـ`<[^>]*>` — فالوسم
  // بيتقفل عند السهم، وأي `title="عربي"` بعده بيتحسب نص
  // للمستخدم ويطلع كثغرة ترجمة وهمية.
  const btns = FOLLOWUP_PRESETS.map(d => `
      <button ${__on('click', function () { setLeadFollowup(id, d); })}
              class="btn btn-secondary btn-sm"
              style="min-height:44px; min-width:56px;"
              title="اضبط مؤقّت المتابعة">${d} يوم</button>`).join('');

  const cancelBtn = lead && lead.followup_deadline ? `
      <button ${__on('click', function () { setLeadFollowup(id, null); })}
              class="btn btn-danger-ghost btn-sm"
              style="min-height:44px;"
              title="إلغاء مؤقّت المتابعة">إلغاء المؤقّت</button>` : '';

  box.innerHTML = `
    <div class="flex items-center justify-between flex-wrap" style="gap: var(--space-3); margin-bottom: var(--space-2);">
      <div style="font-size: var(--fs-sm); font-weight: var(--fw-semibold); color: var(--color-text);">⏰ مؤقّت المتابعة</div>
      <div id="ld-followup-state" aria-live="polite"
           style="font-size: var(--fs-sm); font-weight: var(--fw-semibold); color: ${tone.color};">
        ${esc(info.text)}
      </div>
    </div>
    <div style="font-size: var(--fs-xs); color: var(--color-text-muted); margin-bottom: var(--space-3); line-height: var(--lh-relaxed);">
      لو المدة خلصت من غير أي أكشن على الليد، النظام بيسحبه منك ويعيّنه لموظف تاني.
      أي مكالمة أو رسالة أو تغيير حالة بيلغي المؤقّت.
    </div>
    <div class="flex items-center flex-wrap" style="gap: var(--space-2);">
      ${btns}
      ${cancelBtn}
    </div>`;
}

async function setLeadFollowup(id, days) {
  if (!id) return;
  try {
    const r = await api('/api/leads/' + id + '/followup', {
      method: 'PATCH', body: { days: days },
    });
    // بنحدّث من رد السيرفر مباشرة — من غير إعادة تحميل الصفحة كلها.
    renderFollowupTimer({ id: id, followup_deadline: (r && r.followup_deadline) || null });
    toast(days ? '⏰ المؤقّت اتظبط' : '⏰ المؤقّت اتلغى');
  } catch (e) {
    toast((e && e.message) || 'فشل ضبط المؤقّت', 'error');
  }
}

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
  // هيكل بدل جملة — الجدول الزمني بياخد مساحة كبيرة، والانهيار
  // لسطر واحد وبعدين الفرد بيقفّز الصفحة كلها.
  $('#ld-timeline').innerHTML =
    '<div role="status" style="height:0;overflow:hidden;">جاري التحميل</div>'
    + '<div class="skeleton" style="height:52px;margin-bottom:8px;"></div>'
    + '<div class="skeleton" style="height:52px;margin-bottom:8px;"></div>'
    + '<div class="skeleton" style="height:52px;"></div>';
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
          <div style="font-size: var(--fs-xs); color: var(--color-text-dim); margin-top: var(--space-1);">${n.employees?.full_name ? esc(n.employees.full_name) + ' · ' : ''}${n.created_at ? fmtDateTime(n.created_at) : ''}</div>
        </div>`).join('') :
        '<div style="font-size: var(--fs-xs); color: var(--color-text-dim); text-align: center; padding: var(--space-3);">لا توجد ملاحظات بعد</div>';
    }

    // Header
    const name = lead.name || '—';
    $('#ld-title').textContent = name;
    $('#ld-fullname').textContent = name;
    // «أضافه» غير «الموظف المسؤول»: التاني بيتغيّر مع كل تحويل،
    // والأول تاريخ مابيتغيّرش. الليدز القديمة (قبل أغسطس ٢٠٢٦)
    // و‌اللي جاية من استيراد أو ويبهوك أو بوت مالهاش `created_by` —
    // بنسيب السطر من غير الجزء ده بدل ما نكتب اسم غلط.
    // ⚠️ ليد البوت مالوش `created_by` — مفيش موظف عمله. كان السطر
    // بيختفي خالص، فالمندوب مايعرفش إن اللي قدامه جاي من محادثة
    // بوت مش من زميل. الاسم بيتقال صريح بدل ما يتساب فاضي.
    const _addedBy = lead.created_by
      ? empName(lead.created_by)
      : (String(lead.source || '').indexOf('bot') !== -1
          ? `🤖 ${lead.source_detail || 'البوت'}` : null);
    $('#ld-subtitle').textContent =
      `Lead ID: ${id.slice(0, 8)}…  ·  ${lead.phone || 'بدون موبايل'}`
      + (_addedBy ? `  ·  ➕ أضافه: ${_addedBy}` : '');
    $('#ld-avatar').textContent = (name.charAt(0) || '?').toUpperCase();

    // Status chip
    const statusChip = $('#ld-status-chip');
    statusChip.className = 'chip status-' + (lead.status || 'new');
    statusChip.textContent = STATUS_LABELS[lead.status] || lead.status || '—';
    $('#ld-status-select').value = lead.status || 'new';
    // ⏰ مؤقّت المتابعة — بيتبني وقت التشغيل (أزرار تحت CSP صارمة)
    renderFollowupTimer(lead);

    // Contact details
    // ⚠️ مفتاح الدولة لوحده مايقولش حاجة لحد بيبص بسرعة —
    // `+8617729920083` رقم طويل، ومحدش بيفتكر إن ٨٦ الصين. اسم
    // الدولة جنبه بيوفّر بحث، ومهم مع ليدز الواتساب اللي بتيجي من
    // بره من غير ما حد يختارها.
    const _pc = (typeof phoneCountry === 'function') ? phoneCountry(lead.phone) : null;
    $('#ld-phone').textContent = (lead.phone || '—') + (_pc ? `  ·  ${_pc}` : '');
    $('#ld-email').textContent = lead.email || '—';
    $('#ld-campaign').textContent = lead.projects?.name || '—';
    await ensureEmpNames();
    $('#ld-assigned').textContent = data.assigned_name || (lead.assigned_to ? empName(lead.assigned_to) : 'غير مسند');
    renderLeadHandlers(data.handlers || []);
    renderLeadViews(data.views || []);
    $('#ld-created').textContent = lead.created_at ? fmtDateTime(lead.created_at) : '—';
    // اسم المصدر مش مفتاحه — SOURCE_LABELS مكان واحد لكل الشاشات
    $('#ld-source').textContent = sourceLabel(lead.source) || '—';

    // Score + sentiment
    const score = lead.lead_score;
    const scoreEl = $('#ld-score');
    scoreEl.textContent = score == null ? '—' : score;
    scoreEl.style.color = scoreColorFor(score);
    const sentimentMap = { positive: '😊 إيجابي', neutral: '😐 محايد', negative: '😞 سلبي' };
    $('#ld-sentiment').textContent = lead.sentiment ? sentimentMap[lead.sentiment] || lead.sentiment : 'في انتظار التحليل...';

    // AI suggestion
    $('#ld-ai-suggestion').textContent = lead.ai_summary || lead.ai_suggestion || 'لم يتم تحليل هذا الليد بالـ AI بعد. سيتم تحليله تلقائياً بعد أول تواصل.';

    // ⚠️ الرقم بيبقى **متخفي** لغير مالك النظام (`contact_masked`)،
    // فالزرار مايقدرش يبنيه من `lead.phone`. بنجيبه وقت الضغط من
    // `/api/leads/<id>/contact` — ليد واحد، وبيتسجّل مين فتحه.
    // الشغل زي ما هو من ناحية الموظف: دوسة واحدة وبيفتح.
    async function _phoneFor(l) {
      if (!l.contact_masked) return String(l.phone || '');
      try {
        const r = await api(`/api/leads/${id}/contact`);
        return String((r && (r.data || r)).phone || '');
      } catch (e) {
        toast(e.message || 'تعذّر جلب الرقم', 'error');
        return '';
      }
    }

    // WhatsApp button
    if (lead.phone) {
      $('#ld-wa-btn').onclick = async () => {
        const p = await _phoneFor(lead);
        if (p) window.open(`https://wa.me/${p.replace(/\D/g, '')}`, '_blank');
      };
      // الزرار كان بيفتح tel: وخلاص — من غير أي تسجيل. يعني كل
      // مكالمة اتعملت من الويب مالهاش أثر: لا XP، ولا سطر في
      // actions_log، ولا حتى إن حد اتصل بالليد ده أصلاً.
      $('#ld-call-btn').onclick = async () => {
        const p = await _phoneFor(lead);
        if (!p) return;
        window.open(`tel:${p}`, '_blank');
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
      const until = lead.lock_until ? fmtDateTime(lead.lock_until) : '—';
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
          <div class="timeline-meta">${fmtDateTime(t.at)}</div>
          ${t.text ? `<div class="timeline-text">${esc(t.text)}</div>` : ''}
        </div>
      </div>`).join('') :
      '<div style="text-align: center; padding: var(--space-6); color: var(--color-text-dim); font-size: var(--fs-sm);">لا توجد أنشطة بعد. ابدأ التواصل مع الليد!</div>';

  } catch (err) {
    // الإشعارات القديمة بتفضل مأشّرة على ليدز اتمسحت. من غير الحالة
    // دي المستخدم بيشوف عنوان «...» ورسالة خام، وفاكر إن الشاشة عطلت.
    const gone = /404|not found|غير موجود/i.test(err.message || '');
    $('#ld-title').textContent = gone ? 'الليد ده مابقاش موجود' : 'تعذّر الفتح';
    $('#ld-subtitle').textContent = gone
      ? 'يبدو إنه اتمسح بعد ما جالك الإشعار'
      : 'فشل التحميل: ' + err.message;
    $('#ld-timeline').innerHTML = `<div style="text-align:center; padding: var(--space-6); color: var(--color-text-dim);">${esc(gone ? 'مفيش تفاصيل تتعرض' : err.message)}</div>`;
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

// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteLeadNote(noteId) {
  const _id = ldCurrentId;
  undoAction({
    text: '🗑️ الملاحظة اتمسحت',
    run: async function () {
      try {
        await api(`/api/notes/${noteId}`, { method: 'DELETE' });
      } catch (err) { toast(err.message, 'error'); }
      loadLeadDetail(_id);
    },
    onUndo: function () { loadLeadDetail(_id); },
  });
}

async function changeLeadStatus() {
  if (!ldCurrentId) return;
  const status = $('#ld-status-select').value;
  const reason = $('#ld-status-reason').value.trim() || null;
  try {
    // ══════════════════════════════════════════════════════════════
    //  ⚠️ قفل الصفقة كان **مابيدّيش ولا XP واحد**
    // ══════════════════════════════════════════════════════════════
    //
    //  في نظام كل فكرته إن الشغل بيتحوّل لنقاط، أهم فعل في اليوم —
    //  قفل الصفقة — كان بيعدّي من غير أي مكافأة:
    //
    //    • `/api/leads/<id>/status` بيكتب في `actions_log` بـ
    //      `xp_earned: 0` و`coins_earned: 0`، ومابينديش
    //      `award_xp_and_coins`، ومابيزوّدش `total_deals`.
    //    • ودالة `change_lead_status` في القاعدة كمان مابتدّيش حاجة.
    //
    //  المسار اللي بيدّي المكافأة (`/api/actions/close-deal`) موجود
    //  ومتظبط — بمضاعف قيمة الصفقة و«ساعة الطاقة» ومهارات الموظف —
    //  بس **مكانش ليه أي مستهلك في أي واجهة**. اتكشف بـ
    //  `tools/audit_wiring.py`.
    //
    //  النتيجة العملية: المندوب يقفل صفقة بمليون جنيه، عدّاد صفقاته
    //  مايتحركش، ولوحة الشرف مابتشوفهوش.
    //
    //  ⚠️ `close-deal` بيغيّر حالة الليد لـ`closed_won` بنفسه، فمفيش
    //  داعي نندهه مع مسار الحالة — نداء واحد بيعمل الاتنين.
    if (status === 'closed_won') {
      const raw = prompt('قيمة الصفقة (اكتب 0 لو مش عارفها دلوقتي):', '0');
      if (raw === null) return;                 // اتراجع — مانغيّرش حاجة
      const dealValue = Math.max(0, Number(String(raw).replace(/[^\d.]/g, '')) || 0);
      const r = await api('/api/actions/close-deal', {
        method: 'POST',
        body: { lead_id: ldCurrentId, deal_value: dealValue, notes: reason },
      });
      const xp = (r && (r.xp_earned || (r.data && r.data.xp_earned))) || 0;
      toast(xp ? `🎉 صفقة مقفولة · +${xp} XP` : '🎉 تم قفل الصفقة');
      $('#ld-status-reason').value = '';
      loadLeadDetail(ldCurrentId);
      return;
    }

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
  body.innerHTML = skeletonRows(5, 5);
  try {
    const data = await api('/api/admin/audit-log?limit=100');
    const entries = data.entries || [];
    if (!entries.length) {
      body.innerHTML = '<tr><td colspan="5" class="p-6 text-center text-slate-500/40">فاضي</td></tr>';
      return;
    }
    body.innerHTML = entries.map(e => `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40">
        <td class="p-3 text-xs text-slate-500 whitespace-nowrap">${fmtDateTime(e.created_at)}</td>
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
        <td class="p-2 text-xs">${esc(sourceLabel(l.source) || '—')}</td>
        <td class="p-2 text-xs">${l.assigned_at ? fmtDateTime(l.assigned_at) : '—'}</td>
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
  if (!body.children.length) body.innerHTML = skeletonRows(11, 6);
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

// ══════════════════════════════════════════════════════════
//  منشور «كمّل بياناتك»
// ══════════════════════════════════════════════════════════
//
// ⚠️ الزرار بيتربط **مرة واحدة**. `loadTeam` بتتنده كل مرة
// الشاشة تتفتح، ولو الربط جوّاها كان كل فتحة هتزوّد مستمع —
// افتح الشاشة ٥ مرات، الضغطة الواحدة تبعت المنشور ٥ مرات.
let _announceBound = false;
function bindAnnounceProfile() {
  if (_announceBound) return;
  const btn = document.getElementById('btn-announce-profile');
  if (!btn) return;
  _announceBound = true;
  __bind(btn, 'click', async () => {
    // بيبعت إشعار لناس حقيقيين — التأكيد مش رفاهية
    if (!confirm('هيتبعت إشعار لكل موظف بياناته ناقصة. تمام؟')) return;
    btn.disabled = true;
    const old = btn.textContent;
    btn.textContent = '⏳ بيتبعت...';
    try {
      const r = await api('/api/admin/announce-profile', { method: 'POST' });
      toast(r.message || `اتبعت لـ${r.sent} موظف ✅`);
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  });
}

// زرار «+ إضافة موظف» في هيدر الشاشة — بيتخفي زي زراير الصف
function _syncAddEmployeeBtn(){
  const b = document.getElementById('btn-add-employee');
  if (b) b.classList.toggle('hidden', !canManageAccounts());
}

// ═══════ الفرق الخاصة — للمالك بس ═══════
// ليدز أعضاء الفريق الخاص مايشوفهاش ولا يوزّع عليها غير المالك.
// ⚠️ الإخفاء هنا راحة بس — المنع الحقيقي في السيرفر (core.py).
async function renderPrivateTeams(members) {
  const box = document.getElementById('private-teams-box');
  if (!box) return;
  const isOwner = !!((currentUser && currentUser.perms) || {}).downloads;
  if (!isOwner) { box.classList.add('hidden'); return; }
  let teams = [];
  try { teams = (await api('/api/private-teams')).teams || []; }
  catch (e) { box.innerHTML = `<div style="color:var(--color-danger)">${esc(e.message)}</div>`; box.classList.remove('hidden'); return; }
  const inTeam = new Set();
  teams.forEach((t) => (t.members || []).forEach((m) => inTeam.add(m.id)));
  const free = (members || []).filter((m) => !inTeam.has(m.id) && m.role !== 'owner');
  const reload = () => renderPrivateTeams(members);
  const act = async (fn, okMsg) => {
    try { await fn(); toast(okMsg, 'success'); reload(); }
    catch (e) { toast(e.message, 'error'); }
  };
  const teamHtml = (t) => `
    <div style="padding:var(--space-3);border:1px solid var(--color-divider);border-radius:10px;margin-top:var(--space-3);">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <b>🔒 ${esc(t.name)}</b>
        <button class="btn btn-ghost" style="color:var(--color-danger);" ${__on('click', () => {
          if (!confirm(`حذف فريق «${t.name}»؟ الأعضاء هيرجعوا موظفين عاديين وليدزهم تبان للإدارة.`)) return;
          act(() => api(`/api/private-teams/${t.id}`, { method: 'DELETE' }), 'اتحذف الفريق');
        })}>حذف الفريق</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:var(--space-2);">
        ${(t.members || []).map((m) => `<span class="chip" style="display:inline-flex;gap:6px;align-items:center;">${esc(m.full_name || '—')}
          <button title="شيل من الفريق" ${__on('click', () => act(() => api(`/api/private-teams/${t.id}/members/${m.id}`, { method: 'DELETE' }), 'اتشال من الفريق'))}>✕</button></span>`).join('')
          || '<span style="color:var(--color-text-muted);font-size:var(--fs-sm);">لسه مفيش أعضاء</span>'}
      </div>
      ${(t.members || []).length ? `
      <div style="margin-top:var(--space-3);padding:var(--space-3);border-radius:10px;background:var(--color-bg, rgba(0,0,0,.15));">
        <div style="font-weight:700;margin-bottom:6px;">🎯 توزيع ليدز من المخزن</div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;">
          <input id="pt-n-${esc(t.id)}" type="number" min="1" max="2000" value="10" class="input" style="width:110px;" aria-label="عدد الليدز">
          <select id="pt-to-${esc(t.id)}" class="input" style="flex:1;min-width:160px;">
            <option value="">الفريق كله بالتساوي</option>
            ${(t.members || []).map((m) => `<option value="${esc(m.id)}">${esc(m.full_name || '—')} بس</option>`).join('')}
          </select>
          <button class="btn btn-primary" ${__on('click', () => {
            const n = parseInt(document.getElementById(`pt-n-${t.id}`).value, 10);
            const to = document.getElementById(`pt-to-${t.id}`).value;
            if (!n || n < 1) return toast('اكتب عدد الليدز', 'error');
            act(() => api(`/api/private-teams/${t.id}/distribute`, { method: 'POST', body: { count: n, employee_id: to || null } }), 'اتوزّعت الليدز ✅');
          })}>وزّع</button>
        </div>
      </div>` : ''}
      <div style="display:flex;gap:8px;margin-top:var(--space-2);">
        <select id="pt-add-${esc(t.id)}" class="input" style="flex:1;">
          <option value="">+ ضيف موظف…</option>
          ${free.map((m) => `<option value="${esc(m.id)}">${esc(m.full_name || m.email || '—')}</option>`).join('')}
        </select>
        <button class="btn btn-primary" ${__on('click', () => {
          const v = document.getElementById(`pt-add-${t.id}`).value;
          if (!v) return toast('اختار موظف', 'error');
          act(() => api(`/api/private-teams/${t.id}/members`, { method: 'POST', body: { employee_id: v } }), 'اتضاف للفريق');
        })}>إضافة</button>
      </div>
    </div>`;
  box.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
      <div><div style="font-weight:700;">🔒 الفرق الخاصة</div>
        <div style="color:var(--color-text-muted);font-size:var(--fs-sm);">ليدز أعضاء الفريق مايشوفهاش ولا يوزّع عليها غيرك.</div></div>
      <button class="btn btn-primary" ${__on('click', () => {
        const name = (prompt('اسم الفريق؟') || '').trim();
        if (name) act(() => api('/api/private-teams', { method: 'POST', body: { name } }), 'اتعمل الفريق');
      })}>+ فريق جديد</button>
    </div>
    ${teams.map(teamHtml).join('')}`;
  box.classList.remove('hidden');
}

async function loadTeam() {
  bindAnnounceProfile();
  try {
    let members = [];
    try {
      const data = await api('/api/admin/employees');
      members = data.employees || [];
    } catch (e) {
      const fallback = await api('/api/manager/dashboard');
      members = fallback.members || [];
    }
    renderPrivateTeams(members);

    // تاريخ التعيين والتارجت والإنجاز — من مسار تاني.
    //
    // ⚠️ الفشل هنا **مايمنعش** عرض الفريق. الكارت من غير تارجت
    // أفيد من شاشة فاضية: البيانات الأساسية (الأسماء والأدوار)
    // موجودة خلاص ومحدش يستفيد إن نخبّيها عشان رقم إضافي فشل.
    let extra = {};
    try {
      const st = await getStaffTargets();
      (st.staff || []).forEach((p) => { extra[p.id] = p; });
    } catch (e) {
      console.warn('التارجتات ماوصلتش:', e.message);
    }
    // ملخّص: كام واحد عبّى بياناته — عشان تعرف من نظرة واحدة
    // من غير ما تعدّ الكروت بعينك.
    const sumBox = document.getElementById('profile-summary');
    if (sumBox) {
      const withProf = members.filter((m) => (extra[m.id] || {}).profile);
      if (!withProf.length) {
        sumBox.classList.add('hidden');
      } else {
        const done = withProf.filter((m) => extra[m.id].profile.complete);
        const late = withProf.filter((m) => !extra[m.id].profile.complete);
        sumBox.innerHTML =
          `<div style="font-weight:700;margin-bottom:6px;">🗂️ البيانات الشخصية: `
          + `<span style="color:var(--color-success)">${done.length} مكمّل</span> · `
          + `<span style="color:var(--color-warning)">${late.length} ناقص</span>`
          + ` من ${withProf.length}</div>`
          + (late.length
            ? `<div style="color:var(--color-text-muted);">اللي لسه: ${late
                .map((m) => esc(m.full_name || m.email || '—')).join(' · ')}</div>`
            : '<div style="color:var(--color-success);">الكل كمّل بياناته ✅</div>');
        sumBox.classList.remove('hidden');
      }
    }

    $('#team-list').innerHTML = members.length ? members.map(m => {
      const initial = (m.full_name || m.email || '?')[0].toUpperCase();
      const color = m.avatar_color || '#2563EB';
      // ⚠️ الشارة كانت `admin`/`manager` وأي حاجة تانية «Agent».
      // يعني المحاسب والتيلي سيلز كانوا هيبانوا «Agent» — والشاشة
      // اللي بتسمّي الدور غلط أسوأ من اللي مابتسمّيهوش.
      // ⚠️ الألوان **مكتوبة كاملة** مش مركّبة بمتغيّر.
      //
      // Tailwind هنا **مترجَم مسبقًا** لملف CSS ثابت (مش CDN)،
      // يعني الكلاس اللي مش مكتوب حرفيًا في السورس مايتولّدش.
      // `bg-${'${'}c}-500/20` كان هيطلع كلاس مش موجود في الملف —
      // الشارة تظهر بلا لون ولا خطأ في الكونسول. اتأكدت إن كل
      // كلاس تحت موجود فعلاً في static/css/tailwind.min.css.
      const BADGE = {
        owner:       ['مالك', 'bg-red-500/20 text-red-400 border-red-500/30'],
        admin:       ['Admin', 'bg-red-500/20 text-red-400 border-red-500/30'],
        manager:     ['مدير', 'bg-purple-500/20 text-purple-400 border-purple-500/30'],
        telesales:   ['تيلي سيلز', 'bg-green-500/20 text-green-400 border-green-500/30'],
        accountant:  ['محاسب', 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30'],
        sales_agent: ['مندوب', 'bg-blue-500/20 text-blue-400 border-blue-500/30'],
      };
      const [bLabel, bCls] = BADGE[m.role]
        || [m.role || 'مندوب', 'bg-blue-500/20 text-blue-400 border-blue-500/30'];
      const roleBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold border ${bCls}">${esc(bLabel)}</span>`;

      // ── تاريخ التعيين + الميتنجز + التارجت ──
      const ex = extra[m.id] || {};
      const ach = ex.achieved || {}, tgt = ex.targets || {};
      const hire = ex.hire_date
        ? `📅 تعيين ${fmtDate(ex.hire_date)}`
        : '';
      // بيبان بس لو فيه تارجت أو إنجاز — كارت مليان أصفار مش معلومة
      const parts = [];
      [['meetings', 'ميتنج'], ['deals', 'صفقة'], ['calls', 'مكالمة'],
       ['commission', 'عمولة']].forEach(([k, ar]) => {
        const got = Math.round(ach[k] || 0), want = Math.round(tgt[k] || 0);
        if (!got && !want) return;
        const ok = want && got >= want;
        parts.push(`<span class="${ok ? 'text-crm-success' : 'text-slate-400'}">`
          + `${ar} ${got}${want ? '/' + want : ''}</span>`);
      });
      // ── بياناته الشخصية: عبّاها ولا لأ ──
      //
      // ⚠️ اللي مالوش صف في الجدول أصلاً بيبان **ناقص** مش
      // «مكتمل». الفرق مهم: صف فاضي معناه إنه مابدأش، ولو
      // اتعرض كأنه تمام، الشاشة بتقول إن الكل مكمّل والحقيقة
      // إن محدش فتح الصفحة أصلاً.
      const pf = ex.profile || {};
      const profBadge = pf.complete
        ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold border bg-green-500/20 text-green-400 border-green-500/30">🗂️ بياناته كاملة</span>'
        : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold border bg-yellow-500/20 text-yellow-400 border-yellow-500/30">🗂️ ناقص ${(pf.missing || []).length || '?'}</span>`;

      const progress = parts.length
        ? `<div class="text-[11px] mt-1 flex flex-wrap gap-x-3">${parts.join('')}</div>`
        : '';
      const statusDot = m.status === 'active' ? '🟢' : '🔴';
      return `
      <div class="card rounded-xl p-4 flex items-center gap-4 cursor-pointer" ${__on('click', (event) => { if(!event.target.closest('button')) openEmployeeProfile((m.id)) })}>
        ${empAvatarHtml(m, 44, `box-shadow:0 0 12px ${color}44;`)}
        <div class="flex-1 min-w-0">
          <div class="font-semibold truncate text-slate-200">${statusDot} ${esc(m.full_name || '—')}</div>
          <div class="text-xs text-slate-500">${esc(m.email || '')} · ${esc(m.title || 'مبتدئ')} · Level ${m.level || 1}</div>
          <div class="mt-1 flex items-center gap-2 flex-wrap">${roleBadge}${profBadge}<span class="text-[10px] text-slate-500">${hire}</span></div>
          ${progress}
        </div>
        <div class="grid grid-cols-3 gap-3 text-center text-sm">
          <div><div class="text-crm-primary font-bold font-heading">${(m.total_xp||0).toLocaleString()}</div><div class="text-[10px] text-slate-500">XP</div></div>
          <div><div class="text-crm-success font-bold font-heading">${m.total_deals||0}</div><div class="text-[10px] text-slate-500">صفقة</div></div>
          <div><div class="text-yellow-400 font-bold font-heading">${(m.syb_coins||0).toLocaleString()}</div><div class="text-[10px] text-slate-500">عملات</div></div>
        </div>
        <button ${__on('click', () => { toggleEmpMode((m.id), (!m.professional_mode)) })} class="p-2 rounded-lg hover:bg-crm-primary/20 text-slate-500 hover:text-crm-primary transition cursor-pointer" title="${m.professional_mode ? 'وضع احترافي — اضغط للتبديل للعب' : 'وضع لعب — اضغط للتبديل لاحترافي'}">${m.professional_mode ? '💼' : '🎮'}</button>
        ${canManageAccounts() ? `<button ${__on('click', function () { toggleLockEmployee((m.id), !!m.is_locked, (jsArg(m.full_name)), this) })} class="p-2 rounded-lg ${m.is_locked ? 'bg-red-500/20 text-red-400' : 'hover:bg-amber-500/20 text-slate-500 hover:text-amber-400'} transition cursor-pointer" title="${m.is_locked ? 'مقفول — اضغط لفتح الموظف' : 'اقفل دخول الموظف'}">${m.is_locked ? '🔒' : '🔓'}</button>` : ''}
        ${(currentRole()==='admin' || String(m.id)===String(currentUser?.employee?.id || currentUser?.id)) ? `<button ${__on('click', () => { openPR('employee',(m.id),(jsArg(m.full_name))) })} class="p-2 rounded-lg hover:bg-emerald-500/20 text-slate-500 hover:text-emerald-400 transition cursor-pointer" title="الملف الشخصي والمستندات">🗂️</button>` : ''}
        ${canManageAccounts() ? `<button ${__on('click', () => { openEditEmployee(m) })} class="p-2 rounded-lg hover:bg-blue-500/20 text-slate-500 hover:text-blue-400 transition cursor-pointer" title="تعديل الموظف">✏️</button>` : ''}
        ${canManageAccounts() ? `<button ${__on('click', () => { deleteEmployee((m.id),(jsArg(m.full_name))) })} class="p-2 rounded-lg hover:bg-red-500/20 text-slate-500 hover:text-red-400 transition cursor-pointer" title="حذف الموظف">🗑️</button>` : ''}
      </div>`;
    }).join('') : renderEmptyState({
      icon:'team',
      title:'لسه مفيش موظفين',
      desc:'ضيف فريق المبيعات عشان توزّع عليهم الليدز وتتابع أداء كل واحد وتقارن بينهم.',
      cta:{ label:'ضيف أول موظف', emoji:'➕', onclick:'openEmployeeModal()' },
    });
    _syncAddEmployeeBtn();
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
  if (!confirm('تصفير المحادثة هيمسح كل الرسائل والحالة ويرجّع العميل ليوسف من البداية — تمام؟')) return;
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
  if (!list.children.length) list.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">⏳ جاري التحميل...</div>';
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
      khaled: { name: 'خالد — سجل قديم', icon: '👨‍💼', color: '#3B82F6' },
      yusuf:  { name: 'يوسف', icon: '👔', color: '#60a5fa' },
      sara:   { name: 'سارة — سجل قديم', icon: '👩‍💼', color: '#ec4899' },
    };
    const stateLabel = {
      active: '🟢 نشطة', handed_off: '🔄 محولة', rejected: '❌ مرفوضة', closed: '⚫ مغلقة'
    };
    list.innerHTML = convs.map(c => {
      const bot = botInfo[c.current_bot] || botInfo.khaled;
      const data = c.customer_data || {};
      const last = c.last_message_at ? fmtDateTime(c.last_message_at) : '';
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
      const date = a.created_at ? fmtDate(a.created_at) : '';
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
  if (!grid.children.length) grid.innerHTML = '<div class="text-center text-slate-500 py-8 col-span-full">جاري التحميل...</div>';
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
      const dateStr = d.uploaded_at ? fmtDateTime(d.uploaded_at) : '';
      const entityLabels = { employee: '👤 موظف', lead: '🎯 ليد', transaction: '💰 عملية', property: '🏠 عقار', contract: '📜 عقد', general: '📋 عام' };
      const _locked = docDownloadLocked(d);
      return `<div class="card rounded-xl overflow-hidden border border-slate-700/40 hover:border-amber-500/40 transition-all">
        ${d.file_url
          ? (isImage
              ? `<a href="${esc(d.file_url)}" target="_blank" class="block aspect-video bg-slate-900 overflow-hidden"><img loading="lazy" decoding="async" src="${esc(d.file_url)}" class="w-full h-full object-cover" alt="${esc(d.title)}"/></a>`
              : `<a href="${esc(d.file_url)}" target="_blank" class="block aspect-video bg-slate-900 flex items-center justify-center text-5xl">📄</a>`)
          : `<div class="block aspect-video bg-slate-900 flex items-center justify-center text-5xl opacity-30">🔒</div>`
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
            ${d.file_url
              ? `<a href="${esc(d.file_url)}" target="_blank" class="flex-1 text-center text-xs bg-amber-500/15 border border-amber-500/30 text-amber-400 rounded-lg py-1.5 hover:bg-amber-500/25">📥 تحميل</a>`
              : _locked
                ? `<button ${__on('click', () => { requestDocDownload((d.id)) })} class="flex-1 text-center text-xs bg-blue-500/15 border border-blue-500/30 text-blue-400 rounded-lg py-1.5 hover:bg-blue-500/25">🔒 اطلب موافقة</button>`
                : `<span class="flex-1 text-center text-xs text-slate-600 py-1.5">🔒 للأدمن/الأونر بس</span>`}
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

// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteDocument(id) {
  undoAction({
    text: '🗑️ المستند اتمسح',
    run: async function () {
      try { await api('/api/documents/' + id, { method: 'DELETE' }); }
      catch (e) { toast(e.message, 'error'); }
      loadArchive();
    },
    onUndo: function () { loadArchive(); },
  });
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
  const head = document.getElementById('emp-profile-head');
  if (head) head.innerHTML = '';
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
    const lvlNext = ((e.level || 1) * 1000);
    // ⚠️ كان `current_xp / 10` — يعني أي حد عدّى ١٠٠٠ نقطة شريطه
    // مليان ١٠٠٪ دايمًا مهما كان مستواه. `test` عنده ١٧٥٥ من ٢٠٠٠
    // (٨٨٪) وكان بيبان مكمّل — يعني الشريط مابيقولش أي معلومة.
    const xpPct = lvlNext > 0
      ? Math.max(0, Math.min(100, Math.round(((e.current_xp || 0) / lvlNext) * 100)))
      : 0;
    const statusLight = e.is_locked ? '🔒' : (e.is_active === false ? '⚫' : '🟢');

    const daily = data.daily_breakdown || {};
    const dayKeys = Object.keys(daily).sort();
    const maxDay = Math.max(1, ...dayKeys.map(d => daily[d].xp));
    // ⚠️ الرسم كان بيرسم الأيام اللي فيها نشاط بس — يعني عمودين
    // في نص مساحة فاضية، والشكل يبان مكسور مش «مفيش نشاط».
    //
    // بنرسم **آخر ١٤ يوم كاملة**: اليوم الفاضي بيبقى عمود خافت
    // بدل ما يختفي. الفراغ اللي ليه شكل بيقول معلومة؛ الفراغ
    // اللي من غير شكل بيبان عطل.
    const last14 = [];
    for (let i = 13; i >= 0; i--) {
      const dt = new Date(Date.now() - i * 864e5);
      const key = dt.toISOString().slice(0, 10);
      last14.push({ key, xp: (daily[key] || {}).xp || 0 });
    }
    const maxXp = Math.max(1, ...last14.map(d => d.xp));
    const hasXp = last14.some(d => d.xp > 0);
    const sparkBars = last14.map(d => {
      const h = d.xp > 0 ? Math.max(4, Math.round((d.xp / maxXp) * 48)) : 3;
      const bg = d.xp > 0
        ? 'linear-gradient(180deg,#60A5FA,#2563EB)'
        : 'rgba(148,163,184,.18)';
      return `<div title="${d.key}: ${d.xp} XP" style="flex:1;min-width:6px;max-width:20px;height:${h}px;background:${bg};border-radius:3px"></div>`;
    }).join('');

    // ── الشريط الثابت: مين ده وإزاي تقفله ──
    //
    // الحاجتين دول لازم يفضلوا ظاهرين وانت بتنزل. كانوا جوّه
    // المحتوى المتزحلق فبيختفوا من أول تمريرة، والمستخدم يفضل
    // ينزل في أرقام مش فاكر ملف مين اللي فاتحه.
    if (head) {
      head.innerHTML = `
        <div class="flex justify-between items-start gap-3 p-4 sm:p-6 pb-4 border-b border-slate-700/40">
          <div class="flex items-center gap-3 sm:gap-4 min-w-0">
            ${empAvatarHtml(e, 64, `box-shadow:0 0 20px ${color}55;border-radius:16px;`)}
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <h2 class="text-lg sm:text-xl font-bold text-slate-100 truncate">${esc(e.full_name || '—')}</h2>
                <span class="flex-none">${statusLight}</span>
              </div>
              <div class="text-xs sm:text-sm text-amber-400 font-semibold truncate">${esc(e.title || 'مبتدئ')}</div>
              <div class="text-[11px] text-slate-500 truncate">${esc(e.email || '')} · ${esc(ROLE_LABELS_AR[e.role] || e.role || 'مندوب')}</div>
            </div>
          </div>
          <button ${__on('click', () => { document.getElementById('emp-profile-modal').classList.add('hidden') })}
                  title="إغلاق" aria-label="إغلاق"
                  class="flex-none w-9 h-9 rounded-lg flex items-center justify-center text-slate-400 hover:text-red-400 hover:bg-red-500/10 transition-colors text-xl">✕</button>
        </div>`;
    }

    content.innerHTML = `
      <div class="pt-4"></div>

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
          <!-- ⚠️ اتجاه LTR ضروري: «1755 / 2000» جوّه فقرة عربية
               بيتقلب بصريًا لـ«2000 / 1755»، فالمستخدم يقرا إنه
               محتاج ١٧٥٥ وهو عنده ١٧٥٥ خلاص. الأرقام صح والعرض
               هو اللي كان بيكدب. -->
          <span dir="ltr">${(e.current_xp || 0).toLocaleString()} / ${lvlNext.toLocaleString()} <span class="text-slate-600">(${xpPct}%)</span></span>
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
        <div class="text-[10px] text-slate-500 mb-1.5 flex items-center justify-between">
          <span>XP اليومي (آخر ١٤ يوم)</span>
          ${hasXp ? '' : '<span class="text-slate-600">مفيش نشاط في الفترة دي</span>'}
        </div>
        <!-- ⚠️ max-width على العمود ضروري: من غيره flex:1 بيفرد كل
             عمود لـ٧٠ بكسل على الشاشة العريضة، فالعمود يبقى **أعرض
             من طوله** ويبان مربع مش رسم بياني. -->
        <div class="flex items-end justify-center gap-1.5 h-14" dir="ltr">${sparkBars}</div>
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
            <span class="text-slate-500">${fmtDateTime(rt.returned_at)}</span>
          </div>`).join('')}</div>` : '<div class="text-xs text-slate-500 text-center py-2">لم يُرجَع منه أي ليد</div>'}
      </div>

      <!-- ملاحظات الموظف -->
      <div class="card rounded-xl p-4 mb-5">
        <h3 class="font-bold text-amber-400 mb-3 text-sm">📝 ملاحظاته (${notes.length})</h3>
        ${notes.length ? `<div class="space-y-2 max-h-60 overflow-y-auto">${notes.map(n=>`
          <div class="text-xs bg-slate-800/30 rounded-lg p-2">
            <div class="text-slate-200 whitespace-pre-wrap">${esc(n.note_text||'')}</div>
            <div class="text-[10px] text-slate-500 mt-1">${(n.leads&&(n.leads.name||n.leads.phone))?('👤 '+esc(n.leads.name||n.leads.phone)+' · '):''}${fmtDateTime(n.created_at)}</div>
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
  // ⚠️ **مانندهش مسار الأدمن أصلاً لو المستخدم مش أدمن/مانيجر.**
  //
  // `/api/admin/employees` كان بيتنده في كل فتحة للفورم من أي حد،
  // والمندوب مالوش صلاحية عليه. النتيجة في لوج nginx: **٢٬٨٥٧ رد
  // 403** — أكبر رقم أخطاء في النظام كله، وكله على الفاضي.
  //
  // والخانة نفسها مالهاش أي معنى للمندوب: الليد بيتعيّنله هو
  // بالإجبار على السيرفر مهما بعت. فبنخفيها بدل ما نسيبها فاضية
  // وهو مستني تتملى.
  const _canAssign = (typeof currentRole === 'function')
    && (currentRole() === 'admin' || currentRole() === 'manager');
  const _selRow = sel.closest('div');
  if (_selRow) _selRow.style.display = _canAssign ? '' : 'none';
  try {
    if (!_canAssign) throw new Error('skip');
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
  // ⚠️ **مانندهش مسار الأدمن أصلاً لو المستخدم مش أدمن/مانيجر.**
  //
  // `/api/admin/employees` كان بيتنده في كل فتحة للفورم من أي حد،
  // والمندوب مالوش صلاحية عليه. النتيجة في لوج nginx: **٢٬٨٥٧ رد
  // 403** — أكبر رقم أخطاء في النظام كله، وكله على الفاضي.
  //
  // والخانة نفسها مالهاش أي معنى للمندوب: الليد بيتعيّنله هو
  // بالإجبار على السيرفر مهما بعت. فبنخفيها بدل ما نسيبها فاضية
  // وهو مستني تتملى.
  const _canAssign = (typeof currentRole === 'function')
    && (currentRole() === 'admin' || currentRole() === 'manager');
  const _selRow = sel.closest('div');
  if (_selRow) _selRow.style.display = _canAssign ? '' : 'none';
  try {
    if (!_canAssign) throw new Error('skip');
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
      // ⚠️ `assigned_to` بيتبعت **بس** لو المستخدم مصرّح له وفعلاً
      // اختار حد. المندوب مالوش صلاحية على /api/admin/employees،
      // فالقايمة عنده فاضية والقيمة بتخرج فاضية — وبعتها كانت معناها
      // «شيل الليد من صاحبه»، والسيرفر كان بيرد 403 على كل تعديل
      // اسم. الحارس على السيرفر كمان (شوف admin_update_lead).
      ...((function () {
        const v = (document.getElementById('al-assigned') || {}).value || '';
        const r = (typeof currentRole === 'function') ? currentRole() : '';
        return (v && (r === 'admin' || r === 'manager')) ? { assigned_to: v } : {};
      })()),
      budget: parseFloat(document.getElementById('al-budget').value) || null,
      preferred_location: document.getElementById('al-location').value.trim() || null,
      property_type: document.getElementById('al-prop-type').value || null,
      developer: (document.getElementById('al-developer')||{}).value ? document.getElementById('al-developer').value.trim() : null,
      offplan_project_id: (function(){var v=(document.getElementById('al-offplan')||{}).value;v=v?v.trim():'';return (window._offplanNameToId&&window._offplanNameToId[v])||null;})(),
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

/* ⚠️ `isCurrentlyLocked` لازم تبقى **قيمة منطقية** — مش نص.
 *
 * الصف كان بيبعت `m.is_locked ? 'true' : 'false'` — نص. و`!'false'`
 * في الجافاسكريبت بتساوي **false** (أي نص مش فاضي بيتحسب صح)، يعني
 * `willLock` كانت بتطلع false مهما كانت الحالة، والزرار كان بينده
 * `/unlock` على موظف مش مقفول أصلاً. النتيجة: القفل **عمره ما اشتغل**،
 * والسيرفر بيرد 200 فمفيش ولا رسالة خطأ تدل على حاجة.
 * اتأكد بضغط حقيقي في متصفح: `false → false`. */
async function toggleLockEmployee(id, isCurrentlyLocked, name, btnEl) {
  const willLock = !isCurrentlyLocked;
  // ⚠️ الزرار بييجي كوسيط من `this` بتاع المعالج.
  //
  // كان `event.currentTarget` — والمعالجات كلها متفوّضة على
  // `document` (شوف handlers.js)، يعني `currentTarget` كان بيرجّع
  // **الـdocument** مش الزرار. فالتحديث المتفائل كان بيكتب على
  // الصفحة نفسها، و`__bind` كان بيربط معالج جديد على الـdocument
  // مع كل ضغطة — معالج بيشتغل مع أي كليك في أي مكان في الصفحة.
  const btn = btnEl || null;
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
        toggleLockEmployee(id, willLock, name, this);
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
  // القايمة بتتبني من `fillRoleOptions` — نفس مصدر فورم الإضافة،
  // وبتحترم `ROLE_GRANTS` وبتحافظ على الدور الحالي حتى لو مش
  // ضمن اللي بتقدر تمنحه (كان بيخفّض المالك من غير قصد).
  const roleSel = $('#edit-emp-role');
  const r = emp.role || 'sales_agent';
  fillRoleOptions(roleSel, r);
  if (roleSel && ![...roleSel.options].some((o) => o.value === r)) {
    const opt = document.createElement('option');
    opt.value = r;
    opt.textContent = r === 'owner' ? 'مالك النظام (owner)' : r;
    roleSel.appendChild(opt);
  }
  roleSel.value = r;
  $('#edit-emp-title').value = emp.title || '';
  $('#edit-emp-hire-date').value = (emp.hire_date || '').slice(0, 10);

  // ── التارجت الشهري ──
  //
  // ⚠️ التارجت مش على صف الموظف — هو في `kpi_targets`، لأن الموظف
  // ليه أربع تارجتات مش واحد. فبنجيبه من `/api/staff/targets`.
  //
  // والحقول بتتفضّى **الأول**: من غير كده لو النداء فشل أو الموظف
  // مالوش تارجت، بتفضل أرقام الموظف اللي فتحته قبله ظاهرة — وأي
  // ضغطة حفظ بتنقلها له. الفضا أأمن من رقم قديم.
  ['meetings', 'deals', 'calls', 'commission'].forEach((k) => {
    const el = $('#edit-emp-t-' + k);
    if (el) el.value = '';
  });
  const achEl = $('#edit-emp-achieved');
  if (achEl) achEl.textContent = '';
  loadEmpTargets(emp.id);
  $('#edit-emp-password').value = '';
  $('#edit-employee-modal').classList.remove('hidden');
}

// ══════════════════════════════════════════════════════════
//  كاش قصير لبيانات الفريق
// ══════════════════════════════════════════════════════════
//
// ⚠️ `/api/staff/targets` بيرجّع **الفريق كله** مع إنجاز كل
// واحد — ٣ استعلامات على السيرفر و١٧٨ مللي.
//
// وكان بيتنده مرتين ورا بعض: مرة من `loadTeam` ومرة تانية من
// `loadEmpTargets` أول ما تفتح مودال التعديل — عشان ٤ خانات
// لموظف واحد. يعني ضغطة «تعديل» = نداء تقيل مالوش لازمة، لأن
// نفس البيانات كانت جات من ثانيتين.
//
// المهلة قصيرة (١٥ ثانية) عن قصد: التارجت بيتغيّر من نفس
// الشاشة، وكاش طويل معناه إنك تحفظ رقم وتفتح تاني تلاقي
// القديم. والحفظ بيبطّل الكاش على طول برضه.
let _staffCache = null;
const STAFF_CACHE_MS = 15000;

async function getStaffTargets(force) {
  if (!force && _staffCache && Date.now() - _staffCache.at < STAFF_CACHE_MS) {
    return _staffCache.data;
  }
  const data = await api('/api/staff/targets');
  _staffCache = { at: Date.now(), data };
  return data;
}

function invalidateStaffCache() { _staffCache = null; }

const TARGET_KEYS = [
  ['meetings', 'ميتنجز'], ['deals', 'صفقات'],
  ['calls', 'مكالمات'], ['commission', 'عمولة'],
];

async function loadEmpTargets(empId) {
  try {
    const res = await getStaffTargets();
    const me = (res.staff || []).find((x) => x.id === empId);
    if (!me) return;
    const t = me.targets || {}, a = me.achieved || {};
    TARGET_KEYS.forEach(([k]) => {
      const el = $('#edit-emp-t-' + k);
      if (el && t[k] != null) el.value = t[k];
    });
    // الإنجاز الفعلي جنب التارجت — رقم من غير سياق مايتحكمش بيه
    const box = $('#edit-emp-achieved');
    if (box) {
      box.textContent = 'الشهر ده لحد دلوقتي: ' + TARGET_KEYS
        .map(([k, ar]) => ar + ' ' + Math.round(a[k] || 0)).join(' · ');
    }
  } catch (err) {
    // فشل جلب التارجت مايمنعش تعديل باقي البيانات
    const box = $('#edit-emp-achieved');
    if (box) box.textContent = 'تعذّر جلب التارجت: ' + err.message;
  }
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
    hire_date: $('#edit-emp-hire-date').value || null,
  };
  const newPass = $('#edit-emp-password').value;
  if (newPass && newPass.length >= 6) body.password = newPass;
  try {
    await api('/api/admin/employees/' + id, { method: 'PATCH', body });

    // ⚠️ التارجت بيتبعت لمسار تاني (جدول تاني)، وبيتبعت **بعد**
    // نجاح حفظ الموظف. لو اتبعت الأول وحفظ الموظف فشل، كان
    // هيبقى عندك تارجت اتغيّر ورسالة بتقول إن الحفظ فشل.
    const targets = {};
    TARGET_KEYS.forEach(([k]) => {
      const raw = ($('#edit-emp-t-' + k)?.value ?? '').trim();
      if (raw !== '') targets[k] = Number(raw);
    });
    if (Object.keys(targets).length) {
      try {
        await api('/api/staff/' + id + '/targets', { method: 'PUT', body: targets });
        // الرقم اتغيّر — الكاش بقى كذب
        invalidateStaffCache();
      } catch (te) {
        // بيانات الموظف اتحفظت خلاص — الرسالة لازم تقول ده بالظبط
        toast('البيانات اتحفظت بس التارجت فشل: ' + te.message, 'error');
        $('#edit-employee-modal').classList.add('hidden');
        loadTeam();
        return;
      }
    }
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
