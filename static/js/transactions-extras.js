(function () {
  'use strict';
  function api(p) { return window.api ? window.api(p) : Promise.reject(); }
  function fillAgents() {
    var sel = document.getElementById('tx-agent'); if (!sel || sel.options.length > 1) return;
    var src = document.getElementById('leads-filter-employee');
    if (src && src.options.length > 1) { for (var i = 1; i < src.options.length; i++) { var o = src.options[i]; if (o.value) sel.add(new Option(o.text, o.value)); } return; }
    // ⚠️ `/api/employees/names` مش `/api/admin/employees`: التاني محمي
    // بـ check_role(['admin','manager']) فبيرجّع 403 للمندوب كل ٧٠٠ مللي
    // (الـinterval تحت) ويملأ الكونسول. الأول متاح لكل موظف وبنفس
    // الشكل {employees:[{id,full_name,email}]}. نفس النمط اللي اتصلح
    // بيه طوفان الـ١٥٢ طلب في app-admin.
    api('/api/employees/names').then(function (r) { var list = (r && r.employees) || (r && r.data && r.data.employees) || []; list.forEach(function (e) { sel.add(new Option(e.full_name || e.email, e.id)); }); }).catch(function () {});
  }
  function inject() {
    var basic = document.querySelector('.txn-tab[data-tab="basic"]'); if (!basic || document.getElementById('tx-agent')) { fillAgents(); return; }
    var box = document.createElement('div'); box.style.cssText = 'margin-top:12px;display:grid;grid-template-columns:1fr 1fr;gap:10px';
    box.innerHTML =
      '<div style="grid-column:1/-1"><label class="block text-xs mb-1 text-slate-400">👤 الموظف اللي عمل البيعة</label><select id="tx-agent" class="w-full bg-crm-surface border border-slate-700/40 rounded-lg px-3 py-2 text-sm"><option value="">— اختر الموظف —</option></select></div>' +
      '<div><label class="block text-xs mb-1 text-slate-400">نسبة عمولة الموظف %</label><input id="tx-agent-comm" type="number" step="0.01" min="0" max="100" class="w-full bg-crm-surface border border-slate-700/40 rounded-lg px-3 py-2 text-sm" placeholder="50"/></div>' +
      '<div><label class="block text-xs mb-1 text-slate-400">نسبة عمولة الشركة %</label><input id="tx-company-comm" type="number" step="0.01" min="0" max="100" class="w-full bg-crm-surface border border-slate-700/40 rounded-lg px-3 py-2 text-sm" placeholder="50"/></div>';
    basic.appendChild(box); fillAgents();
  }
  var n = 0; var iv = setInterval(function () { try { inject(); } catch (e) {} if (++n > 150) clearInterval(iv); }, 700);
})();
