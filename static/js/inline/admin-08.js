/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 8 من 9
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
// ptInviteLeads — قايمة الليدز جوه فورم دعوة الشريك
window.openPartnerInvite = async function () {
  var host = document.getElementById('pt-content');
  if (!host) return;
  var cols = [], leads = [];
  try { cols = (await api('/api/partnerships/colleagues')).colleagues || []; } catch (e) {}
  try { var r = await api('/api/leads?per_page=300'); leads = r.leads || (r.data && r.data.leads) || []; } catch (e) {}
  var opts = cols.map(function (c) { return '<option value="' + c.id + '">' + esc(c.full_name || c.email) + '</option>'; }).join('');
  var leadRows = leads.length ? leads.map(function (l) {
    return '<label style="display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid var(--color-divider);cursor:pointer;">' +
      '<input type="checkbox" class="pt-inv-lead" value="' + l.id + '">' +
      '<span style="flex:1;">' + esc(l.name || 'بدون اسم') + ' <span class="text-xs text-slate-400" dir="ltr">' + esc(l.phone || '') + '</span></span></label>';
  }).join('') : '<div class="text-slate-400 text-sm" style="padding:12px;">مفيش ليدز عندك</div>';
  var h =
    '<div class="card-v2 mb-4" id="pt-invite-form" style="padding:18px;">' +
      '<div class="font-bold mb-3">➕ دعوة شريك</div>' +
      '<div class="mb-3"><label class="text-xs text-slate-400">الزميل</label>' +
        '<select id="pt-partner" class="input w-full">' + (opts || '<option value="">مفيش زملاء متاحين</option>') + '</select></div>' +
      '<div class="flex gap-3 mb-3" style="flex-wrap:wrap;">' +
        '<div><label class="text-xs text-slate-400">نسبتك %</label>' +
          '<input id="pt-my-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ' + __on('input', function (e) { document.getElementById('pt-his-share').value = 100 - (+e.target.value || 0); }) + '></div>' +
        '<div><label class="text-xs text-slate-400">نسبة الشريك %</label>' +
          '<input id="pt-his-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ' + __on('input', function (e) { document.getElementById('pt-my-share').value = 100 - (+e.target.value || 0); }) + '></div>' +
      '</div>' +
      '<label class="flex items-center gap-2 mb-3 text-sm"><input id="pt-share-all" type="checkbox" ' + __on('change', function (e) { document.getElementById('pt-inv-leads-wrap').style.display = e.target.checked ? 'none' : 'block'; }) + '> شارك كل الليدز أوتوماتيك (بدل اليدوي)</label>' +
      '<div id="pt-inv-leads-wrap">' +
        '<div class="text-xs text-slate-400" style="margin-bottom:6px;">اختار الليدز اللي هتشاركها معاه (علّم ✓):</div>' +
        '<div style="border:1px solid var(--color-divider);border-radius:10px;max-height:240px;overflow:auto;margin-bottom:10px;">' + leadRows + '</div>' +
      '</div>' +
      '<div class="flex gap-2">' +
        '<button ' + __on('click', function () { ptInvite(); }) + ' class="btn btn-primary btn-sm">إرسال الدعوة</button>' +
        '<button ' + __on('click', function () { loadPartnerships(); }) + ' class="btn btn-ghost btn-sm">إلغاء</button>' +
      '</div>' +
    '</div>';
  host.insertAdjacentHTML('afterbegin', h);
};
window.ptInvite = async function () {
  var pe = document.getElementById('pt-partner');
  var partner_id = pe && pe.value;
  if (!partner_id) return toast('اختر زميل', 'error');
  var requester_share = +(document.getElementById('pt-my-share').value || 50);
  var partner_share = +(document.getElementById('pt-his-share').value || 50);
  if (Math.round(requester_share + partner_share) !== 100) return toast('مجموع النسب لازم 100%', 'error');
  var shareAll = document.getElementById('pt-share-all').checked;
  var leadIds = Array.prototype.slice.call(document.querySelectorAll('.pt-inv-lead:checked')).map(function (c) { return c.value; });
  try {
    await api('/api/partnerships/invite', { method: 'POST', body: { partner_id: partner_id, requester_share: requester_share, partner_share: partner_share, share_all: shareAll } });
    if (!shareAll && leadIds.length) {
      for (var i = 0; i < leadIds.length; i++) { try { await api('/api/partnerships/share-lead', { method: 'POST', body: { lead_id: leadIds[i] } }); } catch (e) {} }
    }
    toast('تم إرسال الدعوة 🤝' + (leadIds.length ? ' + شاركت ' + leadIds.length + ' ليد' : ''));
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
};
