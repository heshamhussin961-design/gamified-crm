/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 4 من 6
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
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteRotation(id) {
  undoAction({
    text: '🗑️ قاعدة التدوير اتمسحت',
    run: async function () {
      try { await api(`/api/rotation-rules/${id}`, { method: 'DELETE' }); }
      catch (err) { toast(err.message, 'error'); }
      loadRotation();
    },
    onUndo: function () { loadRotation(); },
  });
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
    const typeLabels = { deal_approval: 'موافقة صفقة', listing_approval: 'موافقة عقار', discount_approval: 'موافقة خصم', general: 'عام', document_download: '📄 طلب تنزيل مستند' };
    const statusLabels = { pending: 'قيد الانتظار', approved: 'تمت الموافقة', rejected: 'مرفوض' };
    const statusColors = { pending: 'yellow-400', approved: 'crm-success', rejected: 'crm-danger' };
    // ⚠️ طلبات تنزيل المستندات موافقتها للأونر بس (السيرفر بيرفض أي حد
    // تاني برضه — شوف approve_workflow) — لو عرضنا زرار موافقة/رفض
    // لمدير أو أدمن عادي هيدوس عليه ويفشل بـ403 من غير ما يفهم ليه.
    // بنخفي الزرار نفسه بدل ما نسيبه يفشل بصمت.
    const isOwner = (typeof currentRoleRaw === 'function' ? currentRoleRaw() : '') === 'owner';
    container.innerHTML = items.length ? items.map(w => `
      <div class="card rounded-xl p-4">
        <div class="flex items-center justify-between mb-2">
          <div>
            <span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${typeLabels[w.type]||w.type}</span>
            <span class="chip bg-${statusColors[w.status]||'sky-500'}/12 text-${statusColors[w.status]||'sky-500'} border border-${statusColors[w.status]||'sky-500'}/25 mr-2">${statusLabels[w.status]||w.status}</span>
          </div>
          <span class="text-xs text-slate-500">${fmtDateTime(w.created_at)}</span>
        </div>
        <div class="text-sm text-sky-300">${esc(w.notes || 'بدون ملاحظات')}</div>
        <div class="text-xs text-slate-500 mt-1">طلب: ${esc(w.requester?.full_name || '—')}</div>
        ${w.status === 'pending' && (w.type !== 'document_download' || isOwner) ? `
          <div class="flex gap-2 mt-3">
            <button ${__on('click', () => { approveWorkflow((w.id)) })} class="text-xs bg-crm-success/15 border border-crm-success/30 text-crm-success px-3 py-1 rounded-lg hover:bg-crm-success/25">✅ موافقة</button>
            <button ${__on('click', () => { rejectWorkflow((w.id)) })} class="text-xs bg-crm-danger/10 border border-crm-danger/30 text-crm-danger px-3 py-1 rounded-lg hover:bg-crm-danger/20">❌ رفض</button>
          </div>` : (w.status === 'pending' && w.type === 'document_download' ? '<div class="text-xs text-slate-600 mt-2">🔒 الأونر بس يقدر يوافق على ده</div>' : '')}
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
    // ⚠️ لو كل المندوبين صفقاتهم صفر، Chart.js بيرسم محور من 0 لـ1
    // من غير أعمدة ظاهرة — بتبان كأن الرسم باظ، مش إن الفريق
    // فعلاً صفر صفقات النهارده. لازم حالة فاضية واضحة تفرّق بين
    // الاتنين.
    const team = data.team_performance || [];
    const teamHasData = team.some(t => Number(t.deals) > 0);
    const kpiTeamWrap = document.getElementById('kpi-team-chart')?.parentElement;
    if (team.length && !teamHasData && kpiTeamWrap) {
      if (kpiChart) { kpiChart.destroy(); kpiChart = null; }
      const empty = kpiTeamWrap.querySelector('.kpi-team-empty') || document.createElement('div');
      empty.className = 'kpi-team-empty text-center text-slate-500 text-sm py-10';
      empty.textContent = window.__t ? window.__t('مفيش صفقات مسجّلة للفريق في الفترة دي') : 'مفيش صفقات مسجّلة للفريق في الفترة دي';
      if (!empty.isConnected) kpiTeamWrap.appendChild(empty);
      document.getElementById('kpi-team-chart').style.display = 'none';
    } else if (team.length) {
      const oldEmpty = kpiTeamWrap?.querySelector('.kpi-team-empty');
      if (oldEmpty) oldEmpty.remove();
      const canvas = document.getElementById('kpi-team-chart');
      canvas.style.display = '';
      const ctx = canvas;
      if (kpiChart) kpiChart.destroy();
      kpiChart = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: team.map(t => t.name),
          datasets: [{
            label: (window.__t?window.__t('صفقات'):'صفقات'),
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
        labels: labels.map(l => l + ' ' + (window.__t ? window.__t('نقطة') : 'نقطة')),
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
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteListing(id) {
  undoAction({
    text: 'تم حذف العقار',
    run: async function () {
      try { await api('/api/listings/'+id, { method: 'DELETE' }); } catch (e) { toast(e.message, 'error'); }
      loadListings();
    },
    onUndo: function () { loadListings(); },
  });
}
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteOwner(id) {
  undoAction({
    text: 'تم حذف المالك',
    run: async function () {
      try { await api('/api/owners/'+id, { method: 'DELETE' }); } catch (e) { toast(e.message, 'error'); }
      loadOwners();
    },
    onUndo: function () { loadOwners(); },
  });
}
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteTransaction(id) {
  undoAction({
    text: 'تم حذف العملية',
    run: async function () {
      try { await api('/api/transactions/'+id, { method: 'DELETE' }); } catch (e) { toast(e.message, 'error'); }
      loadTransactions();
    },
    onUndo: function () { loadTransactions(); },
  });
}
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteOffplan(id) {
  undoAction({
    text: 'تم حذف المشروع',
    run: async function () {
      try { await api('/api/offplan/'+id, { method: 'DELETE' }); } catch (e) { toast(e.message, 'error'); }
      window._offplanListFetchedAt=0;
      loadOffplan();
    },
    onUndo: function () { loadOffplan(); },
  });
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
    // أسماء الأماكن فوق القمر الصناعي — من Esri نفس مزوّد الصورة. ⚠️ كانت
    // CARTO، وبقت بترسم «API KEY REQUIRED» فوق الصورة الجوية كلها.
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, pane: 'overlayPane' }).addTo(leafletMap);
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

// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteCustomField(id) {
  const _ent = currentCFEntity;
  undoAction({
    text: '🗑️ الحقل المخصص اتمسح',
    run: async function () {
      try { await api(`/api/custom-fields/${id}`, { method: 'DELETE' }); }
      catch (err) { toast(err.message, 'error'); }
      loadCustomFields(_ent);
    },
    onUndo: function () { loadCustomFields(_ent); },
  });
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
  let label = await uiPrompt('اسم حساب الواتساب (مثلاً: مبيعات دبي):', 'واتساب ' + fmtDate());
  if (label === null) return;
  label = (label || '').trim();
  if (!label) label = 'واتساب ' + fmtDateTime();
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
    const months = (window.__months?window.__months():['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر']);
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
  const months = (window.__months?window.__months():['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر']);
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
  const box = document.getElementById("ads-live-list");
  if (!box) return;

  // ⚠️ /api/admin/ads/live محمي بـcheck_role([admin]) — بس شاشة
  // الإعلانات نفسها ظاهرة للمندوب والمانيجر. النتيجة اللي شفتها
  // بعيني وأنا داخل بحساب مندوب: لوحة «حملات فيسبوك المباشرة»
  // بتقول «تعذّر الاتصال بفيسبوك: HTTP 403» — رسالة **مضلّلة**،
  // بتوحي إن فيسبوك واقع والمشكلة أصلاً صلاحية.
  //
  // «ظاهر ومحظور» أسوأ من «مخفي»: الموظف بيفتكر السيستم بايظ
  // ويبلّغ عن عطل مش موجود. بنخفي اللوحة كلها بدل كده.
  const _panel = document.getElementById("ads-live-panel");
  if (currentRole() !== "admin") {
    if (_panel) _panel.classList.add("hidden");
    return;
  }
  if (_panel) _panel.classList.remove("hidden");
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
  // عدّاد صريح فوق القايمة. من غيره مفيش طريقة يعرف بيها المستخدم
  // إن القايمة كاملة — وده بالظبط اللي خلّى اختفاء حملة يعدّي من
  // غير ما حد ياخد باله.
  const nArch = camps.filter(c => c.archived).length;
  const nAct = camps.filter(c => c.status === 'ACTIVE' && !c.archived).length;
  box.innerHTML =
    `<div class="text-[11px] text-slate-500 mb-2">${camps.length} حملة · `
    + `${nAct} نشطة · ${camps.length - nAct - nArch} موقوفة`
    + (nArch ? ` · ${nArch} مؤرشفة` : '') + `</div><div class="space-y-2" id="ads-live-page"></div>`;
  renderPaged(document.getElementById('ads-live-page'), camps, renderLiveAdCard, '', 20);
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
      // ⚠️ حملات الشركة كلها Click-to-WhatsApp — مفيش فورمات
      // خالص. عرض «الليدز» (اللي بيعدّ الفورمات) كان بيقول ٢
      // بينما فيه ٥٠٥ محادثة واتساب، وتكلفة الليد تطلع ١٢ ألف
      // درهم بدل ٤٨. الرقم بقى بيتبع نوع الحملة نفسها.
      card(s.result_kind === 'conversation' ? 'محادثات واتساب' : 'الليدز',
           fmt(s.results != null ? s.results : s.leads), 'emerald') +
      card(s.result_kind === 'conversation' ? 'تكلفة المحادثة' : 'متوسط تكلفة الليد',
           s.cost_per_result != null ? fmt(s.cost_per_result) + ' AED' : '—', 'amber') +
      card('الظهور', fmt(s.impressions), 'slate') +
      card('النقرات', fmt(s.clicks), 'cyan');
  } catch (e) {
    box.innerHTML = `<div class="col-span-2 md:col-span-5 text-[11px] text-slate-500 text-center py-2">تعذّر تحميل الإجماليات: ${esc(e.message)}</div>`;
  }
}

function renderLiveAdCard(c) {
  const eff = c.effective_status || c.status;
  // المؤرشفة/المحذوفة بتتعرض بحالتها الفعلية — `status` بيفضل
  // PAUSED عليها، فلو اتفرجنا على `status` بس هتبان «موقوفة»
  // وكإنها قابلة للتشغيل، وهي مش كده.
  const [stLabel, stColor] = (c.archived ? LIVE_ST[eff] : LIVE_ST[c.status])
    || [c.status, 'slate'];
  const isActive = c.status === 'ACTIVE';
  const budget = c.budget ? `${Number(c.budget).toLocaleString()} AED` : '—';
  const btype = c.budget_type === 'daily' ? 'يومي' : (c.budget_type === 'lifetime' ? 'إجمالي' : '');
  // تحذير لو الحالة الفعلية مختلفة (مثلاً تحت المراجعة / الحساب موقوف)
  const effNote = (eff && eff !== c.status)
    ? `<span class="text-[10px] text-amber-400/80" title="الحالة الفعلية على فيسبوك">(${esc(eff)})</span>` : '';
  return `
  <div class="border border-slate-700/40 rounded-lg p-4 bg-crm-surface/40 flex flex-col md:flex-row md:items-center gap-3 cursor-pointer hover:border-crm-primary/40 hover:bg-crm-surface/70 transition-colors" style="${c.archived ? 'opacity:.62;' : ''}" title="اضغط لعرض التفاصيل" ${__on('click', () => { openLiveAdDetail(c.id); })}>
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 flex-wrap">
        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-${stColor}-500/10 text-${stColor}-400 border border-${stColor}-500/20">${stLabel}</span>
        ${effNote}
        <span class="font-semibold text-slate-200 truncate">${esc(c.name || '—')}</span>
      </div>
      <!-- ⚠️ ولا "gap-x-4" ولا "mx-1.5" بيطلعوا مسافة فعلية هنا —
           الظاهر إن الماركب الديناميكي ده برّه نطاق مسح Tailwind،
           فأي كلاس تباعد جديد بيتكتب في السترنج بيتجاهله المتصفح
           تمامًا (مش موجود في حزمة الـCSS المبنية). الحل الوحيد
           المضمون: مسافة حقيقية جوّه النص نفسه (سمة style)، مش كلاس. -->
      <div class="text-[11px] text-slate-500 mt-1" style="display:flex;flex-wrap:wrap;align-items:center;">
        <span>🎯 ${esc(c.objective || '—')}</span>
        <span style="margin:0 8px;color:#475569;">·</span>
        <span>💰 ${budget}${btype ? ' · ' + btype : ''}</span>
        <span style="margin:0 8px;color:#475569;">·</span>
        <span dir="ltr">#<span class="font-mono">${esc(c.id)}</span></span>
      </div>
    </div>
    <div class="flex items-center gap-2 shrink-0" ${__on('click', (event) => { event.stopPropagation(); })}>
      ${c.archived ? `<span class="text-[11px] text-slate-500" title="مؤرشفة على فيسبوك — بتتعرض للتاريخ والمصروف، ومش بتصرف فلوس">📦 مؤرشفة</span>` : (isActive
        ? `<button ${__on('click', () => { toggleAdLive(c.id, c.name, false); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-orange-500/10 text-orange-400 border border-orange-500/20 hover:bg-orange-500/20 cursor-pointer">⏸️ إيقاف</button>`
        : `<button ${__on('click', () => { toggleAdLive(c.id, c.name, true); })} class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 cursor-pointer">▶️ تشغيل</button>`)}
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
  // ⚠️ 'ar-EG' من غير الامتداد بترجّع أرقام هندية — استخدم LOC()
  const dt = (s) => s ? new Date(s).toLocaleDateString(window.LOC ? window.LOC() : 'ar-EG-u-nu-latn', { year: 'numeric', month: 'short', day: 'numeric' }) : '—';
  const isActive = c.status === 'ACTIVE';

  const stat = (label, val, color) => `<div class="rounded-lg p-3 text-center border border-slate-700/40 bg-crm-surface/40">
    <div class="text-[10px] text-slate-500 mb-1">${label}</div>
    <div class="text-lg font-bold text-${color || 'slate'}-300 font-heading">${val}</div></div>`;

  const hasInsights = Object.keys(ins).length > 0;
  const insHtml = hasInsights ? `
    <div class="grid grid-cols-3 gap-2 mt-4">
      ${stat('المصروف', fmt(ins.spend) + ' AED', 'red')}
      ${stat(ins.result_kind === 'conversation' ? 'محادثات' : 'الليدز',
             fmt(ins.results != null ? ins.results : ins.leads), 'emerald')}
      ${stat(ins.result_kind === 'conversation' ? 'تكلفة المحادثة' : 'تكلفة الليد',
             ins.cost_per_result != null ? fmt(ins.cost_per_result) + ' AED' : '—', 'amber')}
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
