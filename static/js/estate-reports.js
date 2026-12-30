const STATUS_LABELS_MR = { new:'جديد', contacted:'تواصل', interested:'مهتم', meeting_set:'ميتنج', negotiation:'تفاوض', closed_won:'فاز', closed_lost:'خسارة', no_answer:'مردّش', rejected:'مرفوض' };
// ── مركز التقارير ──────────────────────────────────────────────
//
// ⚠️ التصدير هنا بياخد البيانات من السيرفر مش من الجدول المعروض.
// التصديرات القديمة كانت بتقرا الصفحة اللي قدام المستخدم (٢٥ صف)
// وتسمّيها «تقرير» — فالملف بيطلع ناقص من غير ما حد ياخد باله.
async function loadReportsCenter() {
  const wrap = document.getElementById('rc-list');
  if (!wrap) return;
  if (!wrap.children.length) wrap.innerHTML = '<div class="text-slate-500 text-sm p-4">جاري التحميل…</div>';
  try {
    const r = await api('/api/reports/sections');
    wrap.innerHTML = (r.sections || []).map(sec => `
      <div class="card-v2" style="padding:16px;display:flex;align-items:center;justify-content:space-between;gap:12px;">
        <div style="min-width:0;">
          <div class="font-bold text-sm">${esc(sec.label)}</div>
          <div class="text-xs text-slate-500" id="rc-c-${esc(sec.key)}">—</div>
        </div>
        <div class="flex gap-2 flex-shrink-0">
          <button class="btn btn-secondary btn-sm rc-summary" data-k="${esc(sec.key)}" data-l="${esc(sec.label)}">ملخص</button>
          ${r.can_export === true ? `<button class="btn btn-secondary btn-sm rc-pdf" data-k="${esc(sec.key)}" data-l="${esc(sec.label)}">PDF</button>
          <button class="btn btn-secondary btn-sm rc-xls" data-k="${esc(sec.key)}" data-l="${esc(sec.label)}">Excel</button>` : ''}
        </div>
      </div>`).join('');
    wrap.querySelectorAll('.rc-summary').forEach(b => b.addEventListener('click',
      () => exportSectionReport(b.dataset.k, b.dataset.l, 'summary')));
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
    if (kind === 'summary' || !r.can_export || r.rows?.length !== r.count) {
      if (info) info.textContent = [r.period_start, r.period_end, ...(r.summary || []), r.count].join(' · ');
      return;
    }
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
    window._masterReportCache = null;
    const r = await api('/api/reports/master?days=30');
    window._masterReportCache = r;
    const f = r.financial || {}, l = r.leads || {}, emps = r.employees || [];
    const profitColor = f.net_profit >= 0 ? 'var(--color-success)' : 'var(--color-danger)';
    wrap.innerHTML = `
      <div class="text-sm mb-3"><bdi>${esc(r.period_start)} — ${esc(r.period_end)}</bdi> <span>بتوقيت دبي</span></div>
      <div class="card-v2 mb-3 p-3"><span>صفقات الفترة</span> ${Number(f.deals)} · <span>إجمالي المبيعات</span> ${Number(f.sales_total).toLocaleString()} · <span>إجمالي العمولات</span> ${Number(f.commission_total).toLocaleString()}</div>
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
      <div class="text-sm mb-3"><bdi>${esc(r.period_start)} — ${esc(r.period_end)}</bdi> <span>بتوقيت دبي</span></div>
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
