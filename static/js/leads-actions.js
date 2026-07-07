(function () {
  'use strict';
  function api(p, o) { return window.api ? window.api(p, o) : Promise.reject(); }
  function selectedIds() { var a = []; document.querySelectorAll('.lead-checkbox').forEach(function (cb) { if (cb.checked) { var id = cb.getAttribute('data-id'); if (id) a.push(id); } }); return a; }
  function loadColleagues(cb) { api('/api/partnerships/colleagues').then(function (r) { cb((r && r.colleagues) || (r && r.data && r.data.colleagues) || []); }).catch(function () { cb([]); }); }
  function ensureButtons() {
    var bar = document.getElementById('leads-selection-actions'); if (!bar || document.getElementById('la-transfer')) return;
    var wrap = document.createElement('span'); wrap.style.cssText = 'display:inline-flex;gap:6px;margin-inline-start:6px';
    wrap.innerHTML = '<button id="la-transfer" class="btn btn-secondary btn-sm" type="button"><span>🔄</span><span>تحويل لزميل</span></button>' +
      '<button id="la-return" class="btn btn-sm" type="button" style="color:var(--color-danger,#dc2626)"><span>↩️</span><span>إرجاع للسيستم</span></button>';
    bar.appendChild(wrap);
    var menu = document.createElement('div'); menu.id = 'la-menu';
    menu.style.cssText = 'display:none;position:fixed;z-index:100000;width:250px;background:var(--color-card,#0f172a);border:1px solid var(--color-divider,#334155);border-radius:10px;box-shadow:0 16px 40px rgba(0,0,0,.4);padding:8px';
    menu.innerHTML = '<input id="la-search" type="text" placeholder="🔎 ابحث عن زميل..." style="width:100%;box-sizing:border-box;padding:8px 10px;border-radius:8px;border:1px solid var(--color-divider,#334155);background:var(--color-bg,#0b1220);color:var(--color-text,#e2e8f0);font-family:inherit;font-size:13px;margin-bottom:6px"><div id="la-list" style="max-height:320px;overflow:auto"></div>';
    document.body.appendChild(menu);
    document.getElementById('la-transfer').addEventListener('click', function (e) { e.stopPropagation(); openMenu(); });
    document.getElementById('la-return').addEventListener('click', returnToPool);
    document.addEventListener('click', function (e) { if (!menu.contains(e.target) && e.target.id !== 'la-transfer' && !(e.target.closest && e.target.closest('#la-transfer'))) menu.style.display = 'none'; });
    window.addEventListener('resize', function () { if (menu.style.display === 'block') positionMenu(); });
  }
  function positionMenu() {
    var btn = document.getElementById('la-transfer'), m = document.getElementById('la-menu'); if (!btn || !m) return;
    var r = btn.getBoundingClientRect();
    m.style.top = (r.bottom + 6) + 'px';
    m.style.left = Math.max(8, Math.min(window.innerWidth - 258, r.right - 250)) + 'px';
  }
  var _list = [];
  function renderList(filter) {
    var box = document.getElementById('la-list'); if (!box) return;
    var f = (filter || '').trim().toLowerCase();
    var arr = f ? _list.filter(function (c) { return ((c.full_name || '') + ' ' + (c.email || '')).toLowerCase().indexOf(f) !== -1; }) : _list;
    if (!arr.length) { box.innerHTML = '<div style="padding:10px;font-size:13px;color:var(--color-text-muted,#94a3b8)">مفيش نتائج</div>'; return; }
    box.innerHTML = arr.map(function (c) { return '<div class="la-opt" data-id="' + c.id + '" style="padding:9px 10px;border-radius:8px;cursor:pointer;font-size:13.5px;color:var(--color-text,#e2e8f0)" onmouseover="this.style.background=\'rgba(148,163,184,.15)\'" onmouseout="this.style.background=\'transparent\'">' + (c.full_name || c.email || c.id) + '</div>'; }).join('');
    box.querySelectorAll('.la-opt').forEach(function (o) { o.addEventListener('click', function () { document.getElementById('la-menu').style.display = 'none'; doTransfer(o.getAttribute('data-id')); }); });
  }
  function openMenu() {
    var ids = selectedIds(); if (!ids.length) { if (window.toast) toast('محدّدش أي ليد', 'error'); return; }
    var m = document.getElementById('la-menu'); m.style.display = 'block'; positionMenu();
    document.getElementById('la-list').innerHTML = '<div style="padding:10px;font-size:12px;color:var(--color-text-muted,#94a3b8)">تحميل...</div>';
    var s = document.getElementById('la-search'); s.value = ''; s.oninput = function () { renderList(s.value); };
    loadColleagues(function (list) { _list = list || []; renderList(''); setTimeout(function () { s.focus(); }, 50); });
  }
  function doTransfer(target) {
    var ids = selectedIds(); if (!ids.length) return;
    api('/api/leads/my-transfer', { method: 'POST', body: { lead_ids: ids, target: target } }).then(function (r) { if (window.toast) toast((r && r.message) || 'تم التحويل ✅', 'success'); afterAction(); }).catch(function (e) { if (window.toast) toast((e && e.message) || 'فشل التحويل', 'error'); });
  }
  function returnToPool() {
    var ids = selectedIds(); if (!ids.length) { if (window.toast) toast('محدّدش أي ليد', 'error'); return; }
    if (!confirm('ترجّع ' + ids.length + ' ليد للسيستم؟ هيتشالوا من عندك.')) return;
    api('/api/leads/my-transfer', { method: 'POST', body: { lead_ids: ids, target: null } }).then(function (r) { if (window.toast) toast((r && r.message) || 'تم الإرجاع ✅', 'success'); afterAction(); }).catch(function (e) { if (window.toast) toast((e && e.message) || 'فشل الإرجاع', 'error'); });
  }
  function afterAction() {
    document.querySelectorAll('.lead-checkbox').forEach(function (cb) { cb.checked = false; });
    var sa = document.getElementById('leads-select-all-cb'); if (sa) sa.checked = false;
    if (window.updateLeadSelectionState) try { updateLeadSelectionState(); } catch (e) {}
    if (window.loadLeads) try { loadLeads(); } catch (e) {}
  }
  function init() { var n = 0; var iv = setInterval(function () { ensureButtons(); if (++n > 80) clearInterval(iv); }, 700); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
