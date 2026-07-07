(function () {
  'use strict';
  var empMap = null;
  function tok() { return window.accessToken; }
  function getJSON(u) { return fetch(u, { headers: { 'Authorization': 'Bearer ' + tok(), 'X-Requested-With': '1' } }).then(function (r) { return r.json(); }); }
  function pickTxn(r) { return (r && r.data && r.data.transaction) || (r && r.transaction) || (r && r.data) || r; }
  function loadEmps(cb) { if (empMap) return cb(empMap); getJSON('/api/admin/employees').then(function (r) { var l = (r && r.employees) || (r && r.data && r.data.employees) || []; empMap = {}; l.forEach(function (e) { empMap[e.id] = e.full_name || e.email; }); cb(empMap); }).catch(function () { empMap = {}; cb(empMap); }); }
  function rowH(k, v) { if (v == null || v === '' || v === '—') return ''; return '<div class="txm-row"><span class="k">' + k + '</span><span class="v">' + v + '</span></div>'; }
  function catLabel(c) { return { passport: 'جواز السفر', id: 'الهوية', contract: 'العقد' }[c] || 'مستند'; }
  function ic(c) { return { passport: '🛂', id: '🪪', contract: '📄' }[c] || '📎'; }
  function isImg(x) { var u = ((x.file_url || '') + (x.file_name || '')).toLowerCase(); return /\.(jpe?g|png|gif|webp|bmp)/.test(u) || ((x.file_type || '').indexOf('image') !== -1); }
  var _docs = [];
  function openViewer(idx) {
    var ov = document.createElement('div'); ov.style.cssText = 'position:fixed;inset:0;z-index:200000;background:rgba(0,0,0,.9);display:flex;align-items:center;justify-content:center';
    var cur = idx;
    function render() { var x = _docs[cur]; var url = x.file_url || x.url || '';
      ov.innerHTML = '<div style="position:absolute;top:14px;left:0;right:0;text-align:center;color:#fff;font-weight:800">' + ic(x.category) + ' ' + catLabel(x.category) + ' (' + (cur + 1) + '/' + _docs.length + ')</div>' +
        '<button id="vc" style="position:absolute;top:12px;inset-inline-end:14px;background:rgba(255,255,255,.15);color:#fff;border:0;border-radius:8px;padding:6px 12px;font-size:16px;cursor:pointer">✕</button>' +
        (isImg(x) ? '<img src="' + url + '" style="max-width:92vw;max-height:80vh;object-fit:contain;border-radius:10px">' : '<div style="color:#fff;text-align:center"><div style="font-size:70px">' + ic(x.category) + '</div><a href="' + url + '" target="_blank" style="color:#7dd3fc;font-size:15px">فتح الملف ↗</a></div>') +
        (_docs.length > 1 ? '<button id="vp" style="position:absolute;inset-inline-start:14px;top:50%;transform:translateY(-50%);background:rgba(255,255,255,.15);color:#fff;border:0;border-radius:50%;width:46px;height:46px;font-size:24px;cursor:pointer">‹</button><button id="vn" style="position:absolute;inset-inline-end:14px;top:50%;transform:translateY(-50%);background:rgba(255,255,255,.15);color:#fff;border:0;border-radius:50%;width:46px;height:46px;font-size:24px;cursor:pointer">›</button>' : '');
      ov.querySelector('#vc').onclick = function () { ov.remove(); };
      var p = ov.querySelector('#vp'); if (p) p.onclick = function (e) { e.stopPropagation(); cur = (cur - 1 + _docs.length) % _docs.length; render(); };
      var nx = ov.querySelector('#vn'); if (nx) nx.onclick = function (e) { e.stopPropagation(); cur = (cur + 1) % _docs.length; render(); };
    }
    ov.addEventListener('click', function (e) { if (e.target === ov) ov.remove(); });
    document.body.appendChild(ov); render();
  }
  function buildGallery(docs) { _docs = docs;
    if (!docs.length) return '<div style="color:var(--color-text-muted,#94a3b8);font-size:12.5px">لا توجد مستندات — تتضاف من صفحة التعديل ✏️</div>';
    return '<div id="txm-gal" style="display:flex;gap:10px;flex-wrap:wrap">' + docs.map(function (x, i) { var url = x.file_url || x.url || '';
      var th = isImg(x) ? '<div style="width:84px;height:84px;border-radius:8px;background:#000;background-image:url(' + url + ');background-size:cover;background-position:center"></div>' : '<div style="width:84px;height:84px;border-radius:8px;background:var(--color-bg,#0b1220);display:flex;align-items:center;justify-content:center;font-size:28px">' + ic(x.category) + '</div>';
      return '<div class="txm-doc" data-i="' + i + '" style="cursor:pointer;text-align:center">' + th + '<div style="font-size:11px;margin-top:4px;font-weight:700">' + ic(x.category) + ' ' + catLabel(x.category) + '</div></div>'; }).join('') + '</div>';
  }
  function inject(id) {
    var box = document.querySelector('.txm-box'); if (!box || box.querySelector('#txm-more')) return;
    var _ov = document.querySelector('.txm-overlay');
    if (_ov) { _ov.style.padding = '0'; _ov.style.alignItems = 'flex-start'; _ov.style.justifyContent = 'center'; _ov.style.background = 'var(--color-bg,#0b1220)'; _ov.style.overflowY = 'auto'; }
    box.style.width = '880px'; box.style.maxWidth = '94vw'; box.style.minHeight = '100vh'; box.style.maxHeight = 'none'; box.style.height = 'auto'; box.style.borderRadius = '0'; box.style.margin = '0 auto'; box.style.boxShadow = 'none'; box.style.padding = '28px 30px';
    var anchor = box.querySelector('.txm-acts');
    var sec = document.createElement('div'); sec.id = 'txm-more';
    sec.innerHTML = '<div id="txm-extra"></div><div style="font-weight:800;margin:14px 0 8px;border-top:1px solid var(--color-divider,#334155);padding-top:12px">📎 المستندات</div><div id="txm-gallery">جاري التحميل...</div>';
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(sec, anchor); else box.appendChild(sec);
    getJSON('/api/transactions/' + encodeURIComponent(id)).then(function (r) { var t = pickTxn(r) || {}; loadEmps(function (m) {
      var pr = { owner: 'مالك', buyer: 'مشتري', tenant: 'مستأجر', seller: 'بائع', landlord: 'مؤجر' }[t.party_role] || t.party_role;
      var party = rowH('👤 الصفة', pr) + rowH('الاسم', t.party_name) + rowH('📞 الموبايل', t.party_phone) + rowH('✉️ الإيميل', t.party_email) + rowH('🆔 رقم الهوية', t.party_id_number) + rowH('🌍 الجنسية', t.party_nationality);
      var comm = Number(t.commission_amount || 0);
      var apct = (t.agent_commission_pct != null) ? Number(t.agent_commission_pct) : null;
      var cpct = (t.company_commission_pct != null) ? Number(t.company_commission_pct) : null;
      if (apct == null && cpct != null) apct = 100 - cpct;
      if (cpct == null && apct != null) cpct = 100 - apct;
      var agentAmt = (apct != null) ? Math.round(comm * apct / 100) : null;
      var compAmt = (cpct != null) ? Math.round(comm * cpct / 100) : null;
      var ag = rowH('🧑‍💼 الموظف اللي عمل البيعة', m[t.agent_id] || '—') +
        rowH('💰 إجمالي العمولة', comm ? (comm.toLocaleString() + ' AED') : '') +
        rowH('🧑‍💼 عمولة الموظف', agentAmt != null ? (agentAmt.toLocaleString() + ' AED' + (apct != null ? ' (' + apct + '%)' : '')) : '') +
        rowH('🏢 عمولة الشركة', compAmt != null ? (compAmt.toLocaleString() + ' AED' + (cpct != null ? ' (' + cpct + '%)' : '')) : '');
      var html = '';
      if (party) html += '<div style="font-weight:800;margin:12px 0 6px;border-top:1px solid var(--color-divider,#334155);padding-top:10px">تفاصيل الطرف الآخر</div>' + party;
      if (ag) html += '<div style="font-weight:800;margin:12px 0 6px;border-top:1px solid var(--color-divider,#334155);padding-top:10px">الموظف والعمولة</div>' + ag;
      var ex = document.getElementById('txm-extra'); if (ex) ex.innerHTML = html;
    }); }).catch(function () {});
    getJSON('/api/documents?entity_type=transaction&entity_id=' + encodeURIComponent(id)).then(function (d) { var docs = (d && d.data && d.data.documents) || (d && d.documents) || (d && Array.isArray(d.data) ? d.data : []) || []; var g = document.getElementById('txm-gallery'); if (g) { g.innerHTML = buildGallery(docs); var gg = document.getElementById('txm-gal'); if (gg) gg.querySelectorAll('.txm-doc').forEach(function (el) { el.onclick = function () { openViewer(parseInt(el.getAttribute('data-i'), 10)); }; }); } }).catch(function () { var g = document.getElementById('txm-gallery'); if (g) g.innerHTML = 'تعذّر تحميل المستندات'; });
  }
  function wrap() { if (window.viewTransaction && !window.viewTransaction._docs) { var o = window.viewTransaction; window.viewTransaction = function (id) { o(id); setTimeout(function () { try { inject(id); } catch (e) {} }, 70); }; window.viewTransaction._tx = true; window.viewTransaction._docs = true; } }
  var n = 0; var iv = setInterval(function () { wrap(); if (++n > 200) clearInterval(iv); }, 500);
})();
