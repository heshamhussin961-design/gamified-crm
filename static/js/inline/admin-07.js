/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 7 من 9
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ الترتيب والمكان **مهمّين**: الملف ده بيتحمّل من غير `defer`
 *  وفي نفس مكانه القديم بالظبط في القالب. البلوك IIFE بيشتغل
 *  فورًا وممكن يلمس عناصر فوقه في الصفحة — أي نقل أو دمج مع
 *  بلوك تاني بيغيّر حالة الـDOM وقت التشغيل.
 *
 *  السبب: `script-src-elem` كان بيتخالف على /admin، وده بيمنع
 *  شيل `unsafe-inline` من الـCSP. المحتوى اتنقل حرفيًا.
 * ══════════════════════════════════════════════════════════════ */
// ptAutoChecklist — قايمة الليدز تظهر تلقائيًا في صفحة الشراكات
window.ptShareLeadPrompt = async function () {
  var box = document.getElementById('pt-sharebox');
  if (!box) return;
  var sl = document.getElementById('pt-shared-list'); if (sl) sl.style.display = 'none';
  box.innerHTML = '<div class="text-slate-400 text-sm" style="padding:8px;">جاري تحميل ليدزك...</div>';
  var leads = [], shared = [];
  try {
    var r = await api('/api/leads?per_page=300'); leads = r.leads || (r.data && r.data.leads) || [];
    var sr = await api('/api/partnerships/shared-leads'); shared = (sr.leads || []).map(function (l) { return l.id; });
  } catch (e) {}
  if (!Array.isArray(leads)) leads = [];
  var sharedSet = new Set(shared);
  var rows = leads.length ? leads.map(function (l) {
    return '<label style="display:flex;align-items:center;gap:8px;padding:9px 12px;border-bottom:1px solid var(--color-divider);cursor:pointer;">' +
      '<input type="checkbox" ' + (sharedSet.has(l.id) ? 'checked' : '') + ' ' +
        __on('change', (function (lid) { return function (e) { ptToggleShare(lid, e.target.checked); }; })(l.id)) + '>' +
      '<span style="flex:1;">' + esc(l.name || 'بدون اسم') + ' <span class="text-xs text-slate-400" dir="ltr">' + esc(l.phone || '') + '</span></span>' +
      '</label>';
  }).join('') : '<div class="text-slate-400 text-sm" style="padding:12px;">مفيش ليدز عندك</div>';
  box.innerHTML =
    '<div class="text-xs text-slate-400" style="margin-bottom:6px;">اختار الليدز اللي عايز تشاركها مع شريكك (علّم ✓):</div>' +
    '<div style="border:1px solid var(--color-divider);border-radius:10px;max-height:320px;overflow:auto;">' + rows + '</div>';
};
window.ptToggleShare = async function (leadId, checked) {
  try {
    if (checked) await api('/api/partnerships/share-lead', { method: 'POST', body: { lead_id: leadId } });
    else await api('/api/partnerships/unshare-lead', { method: 'POST', body: { lead_id: leadId } });
    toast(checked ? 'تمت المشاركة \u2705' : 'تم إلغاء المشاركة');
  } catch (err) { toast(err.message, 'error'); }
};
(function () {
  var _orig = window.loadPartnerships;
  if (_orig && _orig._autochk) return;
  window.loadPartnerships = async function () {
    var r; try { r = _orig ? await _orig.apply(this, arguments) : undefined; } catch (e) {}
    setTimeout(function () {
      var box = document.getElementById('pt-sharebox');
      var manual = document.querySelector('[onclick*=\"ptShareLeadPrompt\"]');
      if (box && manual && !box.querySelector('label') && typeof window.ptShareLeadPrompt === 'function') {
        try { window.ptShareLeadPrompt(); } catch (e) {}
      }
    }, 300);
    return r;
  };
  window.loadPartnerships._autochk = true;
})();
