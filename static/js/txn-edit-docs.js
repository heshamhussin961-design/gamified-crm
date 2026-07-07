(function () {
  'use strict';
  function tok() { return window.accessToken; }
  function up(id, cat, lbl, f) {
    var fd = new FormData(); fd.append('file', f); fd.append('entity_type', 'transaction'); fd.append('entity_id', id); fd.append('category', cat); fd.append('title', lbl);
    if (window.toast) toast('جاري رفع ' + lbl + '...', 'info');
    fetch('/api/documents', { method: 'POST', headers: { 'Authorization': 'Bearer ' + tok(), 'X-Requested-With': '1' }, body: fd })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) { if (!x.ok) throw new Error((x.j && x.j.message) || 'فشل'); if (window.toast) toast('تم رفع ' + lbl + ' ✅', 'success'); listDocs(id); })
      .catch(function (e) { if (window.toast) toast((e && e.message) || 'فشل الرفع', 'error'); });
  }
  function listDocs(id) {
    var l = document.getElementById('txde-list'); if (!l) return;
    fetch('/api/documents?entity_type=transaction&entity_id=' + encodeURIComponent(id), { headers: { 'Authorization': 'Bearer ' + tok(), 'X-Requested-With': '1' } }).then(function (r) { return r.json(); }).then(function (d) { var docs = (d && d.data && d.data.documents) || (d && d.documents) || (d && Array.isArray(d.data) ? d.data : []) || []; var lb = { passport: '🛂 جواز', id: '🪪 هوية', contract: '📄 عقد' }; l.innerHTML = docs.length ? docs.map(function (x) { return '<div style="color:var(--color-text-muted,#94a3b8)">' + (lb[x.category] || x.title || 'مستند') + ' ✓</div>'; }).join('') : ''; }).catch(function () {});
  }
  function inject(id) {
    var basic = document.querySelector('.txn-tab[data-tab="basic"]'); if (!basic) return;
    var ex = document.getElementById('tx-docs-edit'); if (ex) ex.remove();
    var d = document.createElement('div'); d.id = 'tx-docs-edit'; d.style.cssText = 'margin-top:14px;border-top:1px solid rgba(148,163,184,.25);padding-top:10px';
    d.innerHTML = '<label class="block text-xs mb-1 text-slate-400">📎 مستندات العملية (جواز / هوية / عقد)</label><div style="display:flex;gap:6px;flex-wrap:wrap"><button type="button" class="txde btn btn-sm" data-cat="passport" data-lbl="جواز السفر">🛂 جواز</button><button type="button" class="txde btn btn-sm" data-cat="id" data-lbl="الهوية">🪪 هوية</button><button type="button" class="txde btn btn-sm" data-cat="contract" data-lbl="العقد">📄 عقد</button></div><div id="txde-list" style="margin-top:8px;display:flex;flex-direction:column;gap:4px;font-size:12.5px"></div><input type="file" id="txde-file" accept="image/*,application/pdf" style="display:none">';
    basic.appendChild(d);
    var fi = d.querySelector('#txde-file'); var pend = {};
    d.querySelectorAll('.txde').forEach(function (b) { b.onclick = function () { pend = { cat: b.getAttribute('data-cat'), lbl: b.getAttribute('data-lbl') }; fi.value = ''; fi.click(); }; });
    fi.onchange = function () { var f = fi.files[0]; if (!f) return; up(id, pend.cat, pend.lbl, f); };
    listDocs(id);
  }
  function wrap() { if (window.editTransaction && !window.editTransaction._docs) { var o = window.editTransaction; window.editTransaction = function (id) { o(id); setTimeout(function () { try { inject(id); } catch (e) {} }, 90); }; window.editTransaction._docs = true; } }
  var n = 0; var iv = setInterval(function () { wrap(); if (++n > 200) clearInterval(iv); }, 500);
})();
