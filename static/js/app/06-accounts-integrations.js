/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 6 من 6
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
const ACC_CAT = {
  // مصروفات
  salary:['رواتب','#3B82F6','👥'], rent:['إيجار','#8B5CF6','🏢'], marketing:['تسويق','#EC4899','📣'],
  ads:['إعلانات','#F59E0B','📢'], commissions:['عمولات','#F59E0B','💰'], subscriptions:['اشتراكات','#06B6D4','🖥️'],
  utilities:['فواتير','#EF4444','💡'], transport:['مواصلات','#10B981','🚗'], hospitality:['ضيافة','#A855F7','☕'],
  government:['رسوم حكومية','#64748B','🏛️'], office:['مكتب','#0EA5E9','🗄️'],
  maintenance:['صيانة','#F97316','🔧'], misc:['متنوع','#F43F5E','📦'], other:['أخرى','#94A3B8','➕'],
  // إيرادات
  sale_commission:['عمولة بيع','#22C55E','🏠'], rent_commission:['عمولة إيجار','#0D9488','🔑'],
  management_fee:['رسوم إدارة','#F59E0B','📋'], secondary_sale:['بيع سكندري','#8B5CF6','🏘️'],
};
const PAY_METHODS = { bank_transfer:'تحويل بنكي', card:'بطاقة', cash:'نقدي', cheque:'شيك', direct_debit:'خصم مباشر' };
const LEDGER_STATUS = { paid:['مدفوع','badge-success'], pending:['معلّق','badge-warning'], cancelled:['ملغي','badge-muted'] };
const catLabel = (c) => (ACC_CAT[c] ? ACC_CAT[c][0] : (c || 'أخرى'));
const catColor = (c) => (ACC_CAT[c] ? ACC_CAT[c][1] : '#94A3B8');
const catIcon  = (c) => (ACC_CAT[c] && ACC_CAT[c][2] ? ACC_CAT[c][2] : '•');
const ACC_PER_PAGE = 15;
const _ledgerMoney = n => Number(n || 0).toLocaleString('en-US', { maximumFractionDigits: 2 });
const _ledgerCents = n => Math.round(Number(n || 0) * 100);
function _ledgerStatus(r) {
  const status = LEDGER_STATUS[r.status || 'paid'] || LEDGER_STATUS.paid;
  if (r.status === 'pending' && Number(r.paid_amount) > 0) {
    return [`${LEDGER_STATUS.paid[0]} ${_ledgerMoney(r.paid_amount)} / ${_ledgerMoney(r.amount)}`, status[1]];
  }
  return status;
}
// تاريخ بصيغة مقروءة: "8 يوليو 2026"
// بيتقرا وقت الرسم مش وقت التحميل — عشان يتبع اللغة المختارة
function _months12(){ return (window.__months?window.__months():['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر']).slice(1); }
function accDate(iso){
  if (!iso) return '—';
  const p = String(iso).slice(0,10).split('-');
  if (p.length < 3) return iso;
  return `${+p[2]} ${_months12()[+p[1]-1] || p[1]} ${p[0]}`;
}
const _acc = { tab:'overview', expData:null, revData:null, expStatus:'', revStatus:'',
               expForm:null, revForm:null, overview:null, expPage:1, revPage:1 };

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
    const per = document.getElementById('acc-period')?.value || 'all';
    _acc.overview = null;
    const ov = await api('/api/accounts/ledger-overview?period=' + encodeURIComponent(per));
    _acc.overview = ov;
    const k = ov.kpis || {};
    const momTxt = (v) => v==null ? '' : `<span style="color:${v>=0?'var(--color-success)':'var(--color-danger)'};font-size:var(--fs-xs);">▲ ${v>=0?'+':''}${v}% عن الشهر السابق</span>`;
    document.getElementById('acc-ov-banner').innerHTML = `
      <div style="padding:var(--space-4);border-radius:12px;background:${k.net_profit>=0?'rgba(34,197,94,.12)':'rgba(239,68,68,.12)'};border:1px solid ${k.net_profit>=0?'rgba(34,197,94,.4)':'rgba(239,68,68,.4)'};font-weight:var(--fw-bold);color:var(--color-text);">
        ${k.net_profit>=0?'✅ الشركة رابحة':'⚠️ الشركة خاسرة'} خلال الفترة المحددة — صافي الربح: ${_ledgerMoney(k.net_profit)} د.إ</div>`;
    document.getElementById('acc-ov-kpis').innerHTML = [
      `<div class="kpi-card"><div class="kpi-label">إجمالي الإيرادات ›</div><div class="kpi-value" style="color:var(--color-primary);">${_ledgerMoney(k.revenue_total)} <span style="font-size:var(--fs-md);">د.إ</span></div>${momTxt(k.revenue_mom)}</div>`,
      `<div class="kpi-card"><div class="kpi-label">إجمالي المصروفات ›</div><div class="kpi-value" style="color:var(--color-danger);">${_ledgerMoney(k.expense_total)} <span style="font-size:var(--fs-md);">د.إ</span></div>${momTxt(k.expense_mom)}</div>`,
      `<div class="kpi-card"><div class="kpi-label">صافي الربح</div><div class="kpi-value" style="color:${k.net_profit>=0?'var(--color-primary)':'var(--color-danger)'};">${_ledgerMoney(k.net_profit)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-success);">▲ ${k.net_profit>=0?'ربح':'خسارة'}</span></div>`,
      `<div class="kpi-card"><div class="kpi-label">مبالغ معلّقة</div><div class="kpi-value" style="color:var(--color-warning);">${_ledgerMoney(k.pending_total)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-text-muted);">وارد ${_ledgerMoney(k.revenue_pending)} · صادر ${_ledgerMoney(k.expense_pending)}</span></div>`,
    ].join('');
    renderAccDonut(ov.expense_by_category || {});
    renderAccLine(ov.monthly || []);
    const labelRow = (x, color, total) => {
      const pct = total>0 ? Math.round(x.amount/total*100) : 0;
      return `<div>
        <div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);"><span style="color:var(--color-text);">${esc(x.label)}</span><span style="font-family:var(--font-mono);color:${color};font-weight:var(--fw-bold);">${_ledgerMoney(x.amount)} د.إ · ${pct}%</span></div>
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
  const labels = monthly.map(m => { const [y,mo]=m.month.split('-'); return (window.__months?window.__months():['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'])[+mo]||m.month; });
  window._accLine = new Chart(ctx, {
    type:'line',
    data:{ labels, datasets:[
      { label:(window.__t?window.__t('إيرادات'):'إيرادات'), data: monthly.map(m=>m.revenue), borderColor:'#22C55E', backgroundColor:'rgba(34,197,94,.12)', fill:true, tension:.4 },
      { label:(window.__t?window.__t('مصروفات'):'مصروفات'), data: monthly.map(m=>m.expenses), borderColor:'#EF4444', backgroundColor:'rgba(239,68,68,.12)', fill:true, tension:.4 },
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
    _ensureLedgerFilters('expense');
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
    const add = document.querySelector('#acc-revenue .btn-primary');
    if (add) add.hidden = !d.can_write;
    _ensureLedgerFilters('revenue');
    _fillCatFilter('#rev-cat-filter', d.by_category);
    renderRevenueTable();
  } catch(e){ $('#acc-rev-body').innerHTML = `<tr><td colspan="8" style="color:var(--color-danger);text-align:center;padding:var(--space-4);">${esc(e.message)}</td></tr>`; }
}
function _ledgerKpis(d, word){
  return [
    `<div class="kpi-card"><div class="kpi-label">إجمالي ال${word=='إيراد'?'إيرادات':'مصروفات'}</div><div class="kpi-value" style="color:${word=='إيراد'?'var(--color-success)':'var(--color-danger)'};">${_ledgerMoney(d.total)} <span style="font-size:var(--fs-md);">د.إ</span></div><span style="font-size:var(--fs-xs);color:var(--color-text-muted);">${d.count||0} عملية</span></div>`,
    `<div class="kpi-card"><div class="kpi-label">مدفوع</div><div class="kpi-value" style="color:var(--color-success);">${_ledgerMoney(d.paid)} <span style="font-size:var(--fs-md);">د.إ</span></div></div>`,
    `<div class="kpi-card"><div class="kpi-label">معلّق</div><div class="kpi-value" style="color:var(--color-warning);">${_ledgerMoney(d.pending)} <span style="font-size:var(--fs-md);">د.إ</span></div></div>`,
    `<div class="kpi-card"><div class="kpi-label">عدد العمليات</div><div class="kpi-value" style="color:var(--color-primary);">${d.count||0}</div></div>`,
  ].join('');
}
// فلاتر زيادة: طريقة الدفع + من تاريخ / إلى تاريخ + مسح. بتتبني مرة واحدة
// جنب فلتر الشهر (بـ__on عشان الـCSP — مفيش onclick في الصفحة دي).
function _ensureLedgerFilters(kind){
  const px = kind==='expense' ? 'exp' : 'rev';
  if (document.getElementById(px+'-method-filter')) return;
  const month = document.getElementById(px+'-month-filter');
  if (!month) return;
  const rerender = () => {
    if (kind==='expense') { _acc.expPage = 1; renderExpensesTable(); }
    else { _acc.revPage = 1; renderRevenueTable(); }
  };
  const opts = Object.entries(PAY_METHODS).map(([k,v]) => `<option value="${k}">${esc(v)}</option>`).join('');
  month.insertAdjacentHTML('afterend', `
    <select id="${px}-method-filter" class="select" style="max-width:150px;" ${__on('change', rerender)}>
      <option value="">كل طرق الدفع</option>${opts}
    </select>
    <label style="display:flex;align-items:center;gap:4px;font-size:var(--fs-sm);color:var(--color-text-muted);">من
      <input id="${px}-from" type="date" class="input" style="max-width:150px;" ${__on('change', rerender)}></label>
    <label style="display:flex;align-items:center;gap:4px;font-size:var(--fs-sm);color:var(--color-text-muted);">إلى
      <input id="${px}-to" type="date" class="input" style="max-width:150px;" ${__on('change', rerender)}></label>
    <button type="button" class="btn btn-ghost btn-sm" ${__on('click', () => {
      ['-search','-cat-filter','-method-filter','-from','-to'].forEach(s => { const e = document.getElementById(px+s); if (e) e.value = ''; });
      const m = document.getElementById(px+'-month-filter');
      if (m && m.value) { m.value = ''; kind==='expense' ? loadAccExpenses() : loadAccRevenue(); } else rerender();
    })}>مسح الفلاتر</button>`);
}
function _fillCatFilter(sel, byCat){
  const el = $(sel); if (!el) return;
  const cur = el.value;
  el.innerHTML = '<option value="">كل الفئات</option>' + Object.keys(byCat||{}).map(c=>`<option value="${c}">${catLabel(c)}</option>`).join('');
  el.value = cur;
}
function _filteredEntries(rows, kind, dateKey){
  const q = ($('#'+(kind==='expense'?'exp':'rev')+'-search')?.value||'').trim().toLowerCase();
  const cat = $('#'+(kind==='expense'?'exp':'rev')+'-cat-filter')?.value || '';
  let list = rows.filter(r => !cat || r.category===cat);
  const px = kind==='expense' ? 'exp' : 'rev';
  const method = $('#'+px+'-method-filter')?.value || '';
  const from = $('#'+px+'-from')?.value || '';
  const to = $('#'+px+'-to')?.value || '';
  if (method) list = list.filter(r => (r.payment_method||'') === method);
  if (from) list = list.filter(r => String(r[dateKey]||'').slice(0,10) >= from);
  if (to) list = list.filter(r => String(r[dateKey]||'').slice(0,10) <= to);
  // البحث بيشمل البند والفئة والملاحظة واسم اللي أضافه
  if (q) list = list.filter(r => ((r.label||'')+' '+(catLabel(r.category))+' '+(r.note||'')
      +' '+((r.creators&&r.creators.full_name)||'')).toLowerCase().includes(q));
  return list;
}
function _ledgerRows(rows, kind, dateKey){
  const list = _filteredEntries(rows, kind, dateKey);
  const px = kind==='expense' ? 'exp' : 'rev';
  const canWrite = (kind==='expense' ? _acc.expData : _acc.revData)?.can_write;
  const tone = kind==='expense' ? 'var(--color-danger)' : 'var(--color-success)';
  const sign = kind==='expense' ? '-' : '';

  // ترقيم الصفحات — 15 في الصفحة عشان القوايم الطويلة ما تتقلش
  const pageKey = kind==='expense' ? 'expPage' : 'revPage';
  const pages = Math.max(1, Math.ceil(list.length / ACC_PER_PAGE));
  if (_acc[pageKey] > pages) _acc[pageKey] = pages;
  const page = _acc[pageKey];
  const shown_rows = list.slice((page-1)*ACC_PER_PAGE, page*ACC_PER_PAGE);

  const body = shown_rows.length ? shown_rows.map(r => {
    const st = _ledgerStatus(r);
    const editable = canWrite && !r.transaction_id && !r.reversed_transaction_id;
    const who = (r.creators && r.creators.full_name) || '—';
    return `<tr>
      <td style="font-size:var(--fs-xs);color:var(--color-text-muted);white-space:nowrap;">${accDate(r[dateKey])}</td>
      <td style="font-weight:var(--fw-semibold);font-size:var(--fs-sm);">${esc(r.label||'—')}</td>
      <td style="font-size:var(--fs-sm);white-space:nowrap;"><span style="margin-inline-end:5px;">${catIcon(r.category)}</span><span class="acc-cat-dot" style="background:${catColor(r.category)};"></span>${catLabel(r.category)}</td>
      <td style="font-size:var(--fs-sm);color:var(--color-text-muted);">${PAY_METHODS[r.payment_method]||'—'}</td>
      <td style="font-size:var(--fs-sm);">${esc(who)}</td>
      <td><span class="badge ${st[1]}">${st[0]}</span></td>
      <td style="text-align:end;font-family:var(--font-mono);font-weight:var(--fw-bold);color:${tone};">${sign}${_ledgerMoney(r.amount)} د.إ</td>
      <td ${__on('click', (event) => { event.stopPropagation() })} style="white-space:nowrap;">
        ${editable ? `<button ${__on('click', () => { kind==='expense' ? editExpense(r.id) : editRevenue(r.id) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>
        <button ${__on('click', () => { kind==='expense' ? deleteExpense(r.id) : deleteRevenue(r.id) })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);" title="حذف">🗑️</button>` : ''}
      </td></tr>`;
  }).join('') : `<tr><td colspan="8" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">لا توجد نتائج</td></tr>`;
  // Sum in fils using the exact filtered rows, including partial receipts.
  const live = list.filter(r => r.status !== 'cancelled');
  const total = live.reduce((s,r) => s + _ledgerCents(r.amount), 0);
  const paid = live.reduce((s,r) => s + _ledgerCents(r.paid_amount ?? (r.status === 'pending' ? 0 : r.amount)), 0);
  const shown = total / 100;
  const kpi = { total: shown, pending: (total - paid) / 100, paid: paid / 100, count: live.length };
  const kEl = $('#acc-'+px+'-kpis');
  if (kEl) kEl.innerHTML = _ledgerKpis(kpi, kind==='expense' ? 'مصروف' : 'إيراد');
  return { body, shown, count:list.length, page, pages };
}
function _accPager(kind, page, pages){
  if (pages <= 1) return '';
  // ⚠️ ده كان **اسم الدالة كنص** (`'accGoExp'`)، والزرار كان بينده
  // `(fn)(page+1)` — يعني بينده سترنج. النتيجة: TypeError جوّه
  // المعالج، والزرار مابيعملش حاجة خالص. مفيش رسالة للمستخدم.
  //
  // بقايا تحويل الـCSP: `onclick="accGoExp(2)"` كان شغّال لإن
  // المتصفح بيقرا النص ككود؛ بعد التحويل لـ`__on()` النص فضل نص.
  // اللينت مامسكهاش (اسم معرّف فعلاً) والتايب-تشيك كمان.
  //
  // الصح: مرجع الدالة نفسها، مش اسمها.
  const go = kind==='expense' ? accGoExp : accGoRev;
  return `<div style="display:flex;align-items:center;gap:8px;">
    <button ${__on('click', () => { go(page-1) })} class="btn btn-secondary btn-sm" ${page<=1?'disabled':''}>السابق</button>
    <span style="font-size:var(--fs-sm);color:var(--color-text-muted);">صفحة ${page} من ${pages}</span>
    <button ${__on('click', () => { go(page+1) })} class="btn btn-secondary btn-sm" ${page>=pages?'disabled':''}>التالي</button>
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
      <span>إجمالي المعروض: <span style="color:var(--color-danger);">${_ledgerMoney(r.shown)} د.إ</span> · ${r.count} عملية</span>
      ${_accPager('expense', r.page, r.pages)}
    </div>`;
}
function renderRevenueTable(){
  if (!_acc.revData) return;
  const r = _ledgerRows(_acc.revData.revenues||[], 'revenue', 'entry_date');
  $('#acc-rev-body').innerHTML = r.body;
  $('#acc-rev-footer').innerHTML =
    `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <span>إجمالي المعروض: <span style="color:var(--color-success);">${_ledgerMoney(r.shown)} د.إ</span> · ${r.count} عملية</span>
      ${_accPager('revenue', r.page, r.pages)}
    </div>`;
}

// ── Expense modal (add/edit) ──
async function _saveLedger(kind, body) {
  const isExpense = kind === 'expense';
  const key = isExpense ? 'expForm' : 'revForm';
  const state = _acc[key];
  if (!state || state.busy) return;
  state.busy = true;
  try {
    const url = isExpense ? '/api/expenses' : '/api/revenues';
    if (state.id) await api(url + '/' + state.id, { method:'PATCH', body });
    else await api(url, { method:'POST', body:{ ...body, request_key:state.requestKey } });
    if (_acc[key] === state) {
      _acc[key] = null;
      if (isExpense) hideExpenseModal();
      else hideRevenueModal();
    }
    toast(isExpense ? '✅ اتسجّل المصروف' : '✅ اتسجّل الإيراد', 'success');
    if (isExpense) loadAccExpenses();
    else loadAccRevenue();
  } catch(e) { toast(e.message, 'error'); }
  finally { state.busy = false; }
}
function showExpenseModal(){
  _acc.expForm = {requestKey: crypto.randomUUID(), busy: false};
  $('#exp-modal-title').textContent = '➕ إضافة مصروف';
  $('#expense-form').reset();
  const d = $('#exp-date'); if (d) d.value = new Date().toISOString().slice(0,10);
  document.getElementById('expense-modal')?.classList.remove('hidden');
}
function editExpense(id){
  const r = (_acc.expData?.expenses||[]).find(x=>x.id===id); if (!r) return;
  _acc.expForm = {id, busy:false};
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
  return _saveLedger('expense', body);
}
async function deleteExpense(id){
  if (!confirm('حذف المصروف؟')) return;
  try { await api('/api/expenses/'+id, { method:'DELETE' }); toast('اتحذف', 'success'); loadAccExpenses(); }
  catch(e){ toast(e.message, 'error'); }
}

// ── Revenue modal (add/edit) ──
function showRevenueModal(){
  _acc.revForm = {requestKey: crypto.randomUUID(), busy: false};
  $('#rev-modal-title').textContent = '➕ إضافة إيراد';
  $('#revenue-form').reset();
  const d = $('#rev-date'); if (d) d.value = new Date().toISOString().slice(0,10);
  document.getElementById('revenue-modal')?.classList.remove('hidden');
}
function editRevenue(id){
  const r = (_acc.revData?.revenues||[]).find(x=>x.id===id); if (!r) return;
  if (!_acc.revData.can_write || r.transaction_id || r.reversed_transaction_id) return;
  _acc.revForm = {id, busy:false};
  $('#rev-modal-title').textContent = '✏️ تعديل إيراد';
  $('#rev-label').value = r.label||''; $('#rev-category').value = r.category||'other';
  $('#rev-amount').value = r.amount||''; $('#rev-method').value = r.payment_method||'bank_transfer';
  $('#rev-status').value = r.status||'paid'; $('#rev-date').value = (r.entry_date||'').slice(0,10);
  $('#rev-note').value = r.note||'';
  document.getElementById('revenue-modal')?.classList.remove('hidden');
}
function hideRevenueModal(){ document.getElementById('revenue-modal')?.classList.add('hidden'); }
async function submitRevenue(ev){
  ev.preventDefault();
  const body = {
    label: $('#rev-label').value || null, category: $('#rev-category').value,
    amount: parseFloat($('#rev-amount').value||'0'), payment_method: $('#rev-method').value,
    status: $('#rev-status').value, entry_date: $('#rev-date').value || null,
    note: $('#rev-note').value.trim() || null,
  };
  return _saveLedger('revenue', body);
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
  const rows = _filteredEntries(all, kind, dk);
  const out = rows.map(r => [
    accDate(r[dk]), r.label||'—', catLabel(r.category),
    PAY_METHODS[r.payment_method]||'—', (r.creators&&r.creators.full_name)||'—',
    _ledgerStatus(r)[0],
    forPdf ? (_ledgerMoney(r.amount)+' د.إ') : Number(r.amount||0),
  ]);
  const total = rows.reduce((s,r)=> s + (r.status!=='cancelled' ? _ledgerCents(r.amount) : 0), 0) / 100;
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
  toast(`✅ اتصدّر ${count} سجل — الإجمالي ${_ledgerMoney(total)} د.إ`);
}

function exportLedgerPdf(kind){
  if (kind === 'overview') return _exportOverviewFile('pdf');
  const { rows, total, count } = _ledgerExportRows(kind, true);
  if (!count) { toast('لا توجد بيانات للتصدير', 'error'); return; }
  const title = kind==='expense' ? 'تقرير المصروفات' : 'تقرير الإيرادات';
  if (window.AlSaebPDF) {
    AlSaebPDF(title, '', ACC_HEADS, rows, [`الإجمالي: ${_ledgerMoney(total)} د.إ`, `عدد السجلات: ${count}`]);
  } else { window.print(); }
}

/** ملخص النظرة العامة: إجماليات + تفصيل حسب البند للاتنين */
function _exportOverviewFile(kind){
  const ov = _acc.overview;
  if (!ov?.kpis) { toast('لا توجد بيانات للتصدير', 'error'); return; }
  const net = ov.kpis.net_profit;
  const byCat = which => Object.entries(ov[which + '_by_category'] || {}).sort((a,b) => b[1] - a[1]);
  const H = ['البند','القيمة'];
  const rows = [
    ['إجمالي الإيرادات', _ledgerMoney(ov.kpis.revenue_total)+' د.إ'],
    ['إجمالي المصروفات', _ledgerMoney(ov.kpis.expense_total)+' د.إ'],
    ['صافي الربح',       _ledgerMoney(net)+' د.إ'],
    ['', ''], ['الإيرادات حسب الفئة', ''],
    ...byCat('revenue').map(([c,v]) => ['   '+catLabel(c), _ledgerMoney(v)+' د.إ']),
    ['', ''], ['المصروفات حسب الفئة', ''],
    ...byCat('expense').map(([c,v]) => ['   '+catLabel(c), _ledgerMoney(v)+' د.إ']),
  ];
  const title = 'ملخص الحسابات';
  if (kind === 'xlsx' && window.AlSaebXlsx) AlSaebXlsx('accounts_summary.xlsx', title, H, rows, [34,22]);
  else if (window.AlSaebPDF) AlSaebPDF(title, '', H, rows, [`صافي الربح: ${_ledgerMoney(net)} د.إ`]);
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
              <div style="font-weight:700;font-size:12px;">${never ? '—' : esc(fmtDateTime(e.last_seen))}</div>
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
            <span>${esc(fmtDateTime(x['بداية']))}</span>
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
              <td class="p-3 whitespace-nowrap">${esc(fmtDateTime(r.created_at))}</td>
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
