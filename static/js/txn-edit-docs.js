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
    fetch('/api/documents?entity_type=transaction&entity_id=' + encodeURIComponent(id), { headers: { 'Authorization': 'Bearer ' + tok(), 'X-Requested-With': '1' } }).then(function (r) { return r.json(); }).then(function (d) { var docs = (d && d.data && d.data.documents) || (d && d.documents) || (d && Array.isArray(d.data) ? d.data : []) || []; var lb = { passport: '🛂 جواز', id: '🪪 هوية', contract: '📄 عقد' }; l.innerHTML = docs.length ? docs.map(function (x) { var lbl = (lb[x.category] || 'مستند') + (x.title ? ' — ' + x.title : ''); var note = x.description ? '<div style="font-size:11px;color:#94a3b8;margin-top:2px">📝 ' + x.description + '</div>' : ''; return '<div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid rgba(148,163,184,.12)"><div><a href="' + (x.file_url || '#') + '" target="_blank" style="color:var(--color-primary,#3B82F6);text-decoration:none">' + lbl + '</a>' + note + '</div><button type="button" ' + __on('click', (function (d, e) { return function () { deleteTxnDoc(d, e); }; })(x.id, id)) + ' title="حذف الملف" style="background:none;border:none;cursor:pointer;color:#ef4444;font-size:14px">🗑️</button></div>'; }).join('') : '<div style="color:#64748b;font-size:12px">لا توجد مستندات مرفقة</div>'; }).catch(function () {});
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
  window.deleteTxnDoc = function (docId, txnId) {
    if (!confirm('حذف الملف ده؟')) return;
    fetch('/api/documents/' + docId, { method: 'DELETE', headers: { 'Authorization': 'Bearer ' + tok(), 'X-Requested-With': '1' } })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) { if (!x.ok) throw new Error((x.j && x.j.message) || 'فشل'); if (window.toast) toast('تم حذف الملف ✅', 'success'); listDocs(txnId); })
      .catch(function (e) { if (window.toast) toast((e && e.message) || 'فشل الحذف', 'error'); });
  };
})();
