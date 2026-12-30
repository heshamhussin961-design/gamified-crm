/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء 3 من 6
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
(() => {
  const d = $('#att-date');
  if (d) d.value = new Date().toISOString().split('T')[0];
})();

async function loadAttendanceTab() {
  loadMyAttendance();
  const role = currentRole();
  const adminBlock = document.getElementById('att-admin-block');
  if (role === 'admin' || role === 'manager') {
    if (adminBlock) adminBlock.classList.remove('hidden');
    loadAdminAttendance();
  } else if (adminBlock) {
    adminBlock.classList.add('hidden');
  }
}

function _attFmt(iso) {
  if (!iso) return '\u2014';
  try { const d = new Date((iso.includes('Z') || iso.includes('+')) ? iso : iso + 'Z');
    return d.toLocaleTimeString(LOC(), { hour: '2-digit', minute: '2-digit' }); } catch (e) { return '\u2014'; }
}

async function loadMyAttendance() {
  const st = document.getElementById('my-att-status');
  const meta = document.getElementById('my-att-meta');
  const inBtn = document.getElementById('my-att-checkin');
  const outBtn = document.getElementById('my-att-checkout');
  if (!st) return;
  try {
    const data = await api('/api/attendance/status');
    const rec = data.record || {};
    if (data.status === 'checked_in') {
      st.textContent = '\ud83d\udfe2 حاضر';
      meta.textContent = 'سجّلت حضور ' + _attFmt(rec.check_in);
      inBtn && inBtn.classList.add('hidden');
      outBtn && outBtn.classList.remove('hidden');
    } else if (data.status === 'checked_out') {
      st.textContent = '\u2705 خلّصت النهاردة';
      meta.textContent = 'حضور ' + _attFmt(rec.check_in) + ' \u00b7 انصراف ' + _attFmt(rec.check_out) + (rec.hours_worked ? (' \u00b7 ' + rec.hours_worked + ' ساعة') : '');
      inBtn && inBtn.classList.add('hidden');
      outBtn && outBtn.classList.add('hidden');
    } else {
      st.textContent = '\u26aa لسه ماسجلتش حضور';
      meta.textContent = '';
      inBtn && inBtn.classList.remove('hidden');
      outBtn && outBtn.classList.add('hidden');
    }
  } catch (e) { st.textContent = '\u2014'; }
}

async function doCheckin() {
  const btn = document.getElementById('my-att-checkin');
  if (btn) btn.disabled = true;
  const send = async (coords) => {
    try { await api('/api/attendance/checkin', { method: 'POST', body: coords || {} }); toast('\u2705 تم تسجيل الحضور'); loadMyAttendance(); }
    catch (err) { toast(err.message, 'error'); }
    finally { if (btn) btn.disabled = false; }
  };
  // ⚠️ الموقع **مساعد مش شرط**. الكمبيوتر المكتبي مافيهوش GPS —
  // الموقع بييجي من الواي فاي أو الـIP ودقته بالكيلومترات، فالسيرفر
  // بيرفضه. بنبعته لو جه بسرعة، ولو مجاش بنسجّل من غيره.
  //
  // والمهلة نزلت من ٨ ثواني لـ٣: الموظف بيدوس «سجّل حضور» ويقعد
  // مستني ٨ ثواني على حاجة مش هتيجي أصلاً على الديسكتوب، فيفتكر
  // إن الزرار واقف ويدوس تاني.
  //
  // ⚠️ `sent` بيمنع الإرسال مرتين: لو المتصفح نده النجاح والفشل
  // مع بعض (بيحصل مع بعض النسخ)، الموظف كان هيسجّل حضورين.
  if (!navigator.geolocation) { send({}); return; }
  let sent = false;
  const once = (coords) => { if (!sent) { sent = true; send(coords); } };
  navigator.geolocation.getCurrentPosition(
    p => once({ latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy }),
    () => once({}),
    { enableHighAccuracy: true, timeout: 3000, maximumAge: 60000 });
}

async function doCheckout() {
  const btn = document.getElementById('my-att-checkout');
  if (btn) btn.disabled = true;
  try { await api('/api/attendance/checkout', { method: 'POST' }); toast('\ud83d\udc4b تم تسجيل الانصراف'); loadMyAttendance(); }
  catch (err) { toast(err.message, 'error'); }
  finally { if (btn) btn.disabled = false; }
}

async function loadAdminAttendance() {
  const date = $('#att-date')?.value || new Date().toISOString().split('T')[0];
  try {
    const data = await api('/api/admin/attendance?date=' + date);
    const records = data.records || [];
    window._attCache = records;
    const present = records.filter(r => r.check_in).length;
    const stillWorking = records.filter(r => r.check_in && !r.check_out).length;
    const checkedOut = records.filter(r => r.check_out).length;
    const lateCount = records.filter(r => r.status === 'late').length;
    const totalHours = records.reduce((sum, r) => sum + (parseFloat(r.hours_worked) || 0), 0);
    const avgHours = checkedOut > 0 ? (totalHours / checkedOut).toFixed(1) : '0';
    if ($('#att-present')) $('#att-present').textContent = present;
    if ($('#att-absent')) $('#att-absent').textContent = '—';
    if ($('#att-late')) $('#att-late').textContent = lateCount;
    if ($('#att-avg-hours')) $('#att-avg-hours').textContent = avgHours;
    const pct = present ? Math.round((lateCount / present) * 100) : 0;
    const summary = present ? `
      <div class="card rounded-xl p-3 mb-3 flex flex-wrap items-center gap-x-6 gap-y-1 text-sm">
        <span class="text-slate-300">📊 <b>${present}</b> حاضر</span>
        <span class="text-green-400">🟢 <b>${stillWorking}</b> في الشغل</span>
        <span class="text-slate-400">⏏️ <b>${checkedOut}</b> انصرف</span>
        <span class="text-red-400">⏰ <b>${lateCount}</b> متأخر (${pct}%)</span>
        <span class="text-crm-primary">⌀ <b>${avgHours}</b> ساعة متوسط</span>
      </div>` : '';
    $('#attendance-list').innerHTML = summary + (records.length ? records.map(r => {
      const emp = r.employees || {};
      const initial = (emp.full_name || '?')[0].toUpperCase();
      const color = emp.avatar_color || '#2563EB';
      const checkInTime = r.check_in ? new Date(r.check_in).toLocaleTimeString(LOC(), {hour:'2-digit', minute:'2-digit'}) : '—';
      const checkOutTime = r.check_out ? new Date(r.check_out).toLocaleTimeString(LOC(), {hour:'2-digit', minute:'2-digit'}) : '—';
      const hrsNum = parseFloat(r.hours_worked) || 0;
      const hours = r.hours_worked ? hrsNum.toFixed(1) + ' ساعة' : 'لا يزال في العمل';
      const working = r.check_in && !r.check_out;
      const isLate = r.status === 'late';
      const barPct = Math.min(100, Math.round((hrsNum / 8) * 100));
      const edge = isLate ? '#ef4444' : (working ? '#22c55e' : '#64748b');
      const statusBadge = r.check_out
        ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-500/20 text-slate-400 border border-slate-500/30">انصرف</span>'
        : '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-green-500/20 text-green-400 border border-green-500/30 animate-pulse">في الشغل</span>';
      const lateBadge = isLate ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/30">⏰ متأخر</span>' : '';
      const locStatus = r.location_status || (r.gps_verified ? 'in_office' : (r.gps_distance_m != null ? 'outside_office' : 'no_gps'));
      const locMap = {
        in_office:      { t: '✅ بالمكتب',      c: 'bg-green-500/20 text-green-400 border-green-500/30' },
        outside_office: { t: '🚩 خارج المكتب',  c: 'bg-red-500/20 text-red-400 border-red-500/30' },
        gps_weak:       { t: '⚠️ إشارة ضعيفة',  c: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/30' },
        no_gps:         { t: '📵 بدون GPS',      c: 'bg-slate-500/20 text-slate-400 border-slate-500/30' },
      };
      const loc = locMap[locStatus] || locMap.no_gps;
      const locBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold border ${loc.c}">${loc.t}</span>`;
      const dot = working ? '<span style="position:absolute;bottom:-1px;left:-1px;width:11px;height:11px;border-radius:50%;background:#22c55e;border:2px solid #0b1020"></span>' : '';
      return `
      <div ${__on('click', () => { viewEmployeeAttendance((r.employee_id),(jsArg(emp.full_name))) })} class="card rounded-xl p-4 flex items-center gap-4 cursor-pointer hover:bg-crm-surface/40 transition" style="border-right:4px solid ${edge}">
        <div style="position:relative" class="shrink-0">
          <div class="w-10 h-10 rounded-full flex items-center justify-center text-white font-bold" style="background:${color}; box-shadow:0 0 10px ${color}44">${initial}</div>${dot}
        </div>
        <div class="flex-1 min-w-0">
          <div class="font-semibold text-slate-200">${esc(emp.full_name || '—')} ${lateBadge}</div>
          <div class="text-xs text-slate-500">${esc(emp.email || '')} · ${emp.role || ''}</div>
          <div class="mt-1 flex items-center gap-2">${locBadge}</div>
          <div class="mt-2 h-1.5 rounded-full bg-slate-700/40 overflow-hidden" title="${hrsNum.toFixed(1)} / 8"><div style="width:${barPct}%;height:100%;background:${edge}"></div></div>
        </div>
        <div class="grid grid-cols-3 gap-4 text-center text-sm">
          <div><div class="text-green-400 font-bold font-heading">${checkInTime}</div><div class="text-[10px] text-slate-500">وصول</div></div>
          <div><div class="text-red-400 font-bold font-heading">${checkOutTime}</div><div class="text-[10px] text-slate-500">انصراف</div></div>
          <div><div class="text-crm-primary font-bold font-heading">${hours}</div><div class="text-[10px] text-slate-500">مدة العمل</div></div>
        </div>
        <div>${statusBadge}</div>
      </div>`;
    }).join('') : '<div class="text-center text-slate-500 py-8">مفيش تسجيلات حضور في التاريخ ده.</div>');
  } catch (err) { toast(err.message, 'error'); }
}

async function viewEmployeeAttendance(empId, empName) {
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  modal.innerHTML = `<div class="card rounded-xl max-w-2xl w-full mx-4" style="max-height:85vh;overflow-y:auto"><div style="padding:20px"><h3 style="font-size:18px;font-weight:700;margin-bottom:12px;color:var(--color-primary)">🗓️ سجل حضور: ${empName||''}</h3><div id="emp-att-body" style="font-size:13px">جاري التحميل…</div><div style="margin-top:16px;text-align:left"><button ${__on('click', function (event) { this.closest('.fixed').remove() })} class="btn btn-ghost btn-sm">إغلاق</button></div></div></div>`;
  document.body.appendChild(modal);
  try {
    const data = await api('/api/admin/attendance/employee/' + empId + '?limit=90');
    const hist = data.history || [];
    const body = modal.querySelector('#emp-att-body');
    if (!hist.length) { body.innerHTML = '<div class="text-slate-500 py-4 text-center">مفيش سجلات حضور.</div>'; return; }
    const fmt = t => t ? new Date(t).toLocaleTimeString(LOC(),{hour:'2-digit',minute:'2-digit'}) : '—';
    const rows = hist.map(h => {
      const late = h.status === 'late';
      const hrs = h.hours_worked ? parseFloat(h.hours_worked).toFixed(1) : '—';
      return '<tr style="border-top:1px solid rgba(100,116,139,.2)"><td style="padding:6px 8px">'+(h.date||'—')+'</td><td style="padding:6px 8px;color:#4ade80">'+fmt(h.check_in)+'</td><td style="padding:6px 8px;color:#f87171">'+fmt(h.check_out)+'</td><td style="padding:6px 8px;font-weight:700">'+hrs+'</td><td style="padding:6px 8px">'+(late?'<span style="color:#f87171">⏰ متأخر</span>':(h.check_out?'انصرف':'حاضر'))+'</td></tr>';
    }).join('');
    const totHrs = hist.reduce((s,h)=>s+(parseFloat(h.hours_worked)||0),0).toFixed(1);
    const lateN = hist.filter(h=>h.status==='late').length;
    body.innerHTML = '<div style="margin-bottom:10px;color:var(--color-text-muted)">إجمالي '+hist.length+' يوم · '+totHrs+' ساعة · '+lateN+' تأخير</div><table style="width:100%;border-collapse:collapse"><thead><tr style="text-align:right;color:var(--color-text-muted);font-size:12px"><th style="padding:6px 8px">التاريخ</th><th style="padding:6px 8px">وصول</th><th style="padding:6px 8px">انصراف</th><th style="padding:6px 8px">ساعات</th><th style="padding:6px 8px">الحالة</th></tr></thead><tbody>'+rows+'</tbody></table>';
  } catch (err) {
    const body = modal.querySelector('#emp-att-body');
    if (body) body.innerHTML = '<div style="color:var(--color-danger)">'+esc(err.message)+'</div>';
  }
}

// ============================================================
// LEADERBOARD
// ============================================================
$('#lb-period').addEventListener('change', loadLeaderboard);

// ============================================================
// PARTNERSHIPS (الشراكات بين الموظفين)
// ============================================================
async function loadPartnerships() {
  const host = document.getElementById('pt-content');
  const inviteBtn = document.getElementById('pt-invite-btn');
  if (!host) return;
  const role = currentRole();
  host.innerHTML = '<div class="text-slate-400 text-sm">جاري التحميل...</div>';
  try {
    const data = await api('/api/partnerships/my');
    const p = data.partnership, partner = data.partner, incoming = data.incoming || [], iAm = data.i_am;
    let html = '';

    if (incoming.length) {
      html += '<div class="card-v2 mb-4" style="padding:16px;"><div class="font-bold mb-2">📨 دعوات واردة</div>';
      incoming.forEach(inv => {
        const r = inv.requester || {};
        html += `<div class="flex items-center justify-between gap-2 py-2" style="border-bottom:1px solid var(--color-divider);">
          <div><div class="font-semibold">${esc(r.full_name || r.email || 'زميل')}</div>
          <div class="text-xs text-slate-400">نسبتك: ${inv.partner_share}% · نسبته: ${inv.requester_share}%${inv.share_all ? ' · مشاركة كل الليدز' : ''}</div></div>
          <div class="flex gap-2">
            <button ${__on('click', () => { ptAct((inv.id),'accept') })} class="btn btn-primary btn-sm">قبول</button>
            <button ${__on('click', () => { ptAct((inv.id),'reject') })} class="btn btn-ghost btn-sm">رفض</button>
          </div></div>`;
      });
      html += '</div>';
    }

    if (p && p.status === 'active') {
      inviteBtn && inviteBtn.classList.add('hidden');
      const myShare = iAm === 'requester' ? p.requester_share : p.partner_share;
      const theirShare = iAm === 'requester' ? p.partner_share : p.requester_share;
      html += `<div class="card-v2 mb-4" style="padding:18px;">
        <div class="flex items-center justify-between gap-3" style="flex-wrap:wrap;">
          <div><div class="text-xs text-slate-400">شريكك الحالي</div>
          <div class="text-lg font-bold">${esc((partner && (partner.full_name || partner.email)) || '—')}</div></div>
          <div style="text-align:center;"><div class="text-xs text-slate-400">تقسيم العمولة</div>
          <div class="font-bold">إنت ${myShare}% · هو ${theirShare}%</div></div>
          <button ${__on('click', () => { ptAct((p.id),'end') })} class="btn btn-danger btn-sm">فسخ الشراكة</button>
        </div>
        <div class="mt-3 text-xs text-slate-400">${p.share_all ? '✅ مشاركة كل الليدز مفعّلة' : 'مشاركة يدوية — تشارك الليدز اللي تختارها بس'}</div>
      </div>`;
      html += `<div class="card-v2" style="padding:16px;"><div class="flex items-center justify-between mb-2">
        <div class="font-bold">الليدز المشتركة (${data.shared_count || 0})</div>
        ${!p.share_all ? `<button ${__on('click', () => { ptShareLeadPrompt() })} class="btn btn-secondary btn-sm">+ شارك ليد</button>` : ''}</div>
        <div id="pt-sharebox"></div>
        <div id="pt-shared-list" class="text-sm text-slate-400">جاري...</div></div>`;
    } else if (p && p.status === 'pending') {
      inviteBtn && inviteBtn.classList.add('hidden');
      html += `<div class="card-v2 mb-4" style="padding:18px;">
        <div class="font-bold mb-1">⏳ دعوة معلّقة</div>
        <div class="text-sm text-slate-400 mb-3">في انتظار رد ${esc((partner && (partner.full_name || partner.email)) || 'الزميل')}.</div>
        <button ${__on('click', () => { ptAct((p.id),'end') })} class="btn btn-ghost btn-sm">إلغاء الدعوة</button>
      </div>`;
    } else {
      inviteBtn && inviteBtn.classList.remove('hidden');
      if (!incoming.length) html += `<div class="card-v2" style="padding:24px; text-align:center;"><div style="font-size:34px;" class="mb-2">🤝</div>
        <div class="font-bold mb-1">لسه مفيش شراكة</div>
        <div class="text-sm text-slate-400 mb-3">ادعُ زميل تشتغلوا سوا وتتقاسموا العمولة.</div>
        <button ${__on('click', () => { openPartnerInvite() })} class="btn btn-primary btn-sm">➕ دعوة شريك</button></div>`;
    }

    host.innerHTML = html || '';
    if (p && p.status === 'active') ptLoadShared(p);
    if (role === 'admin' || role === 'manager') ptLoadOversight(host);
  } catch (err) {
    host.innerHTML = `<div class="text-red-400 text-sm">خطأ: ${esc(err.message || '')}</div>`;
  }
}

async function openPartnerInvite() {
  const host = document.getElementById('pt-content');
  if (!host) return;
  let cols = [];
  try { cols = (await api('/api/partnerships/colleagues')).colleagues || []; } catch (e) {}
  const opts = cols.map(c => `<option value="${c.id}">${esc(c.full_name || c.email)}</option>`).join('');
  host.insertAdjacentHTML('afterbegin', `
    <div class="card-v2 mb-4" id="pt-invite-form" style="padding:18px;">
      <div class="font-bold mb-3">➕ دعوة شريك</div>
      <div class="mb-3"><label class="text-xs text-slate-400">الزميل</label>
        <select id="pt-partner" class="input w-full">${opts || '<option value="">مفيش زملاء متاحين</option>'}</select></div>
      <div class="flex gap-3 mb-3" style="flex-wrap:wrap;">
        <div><label class="text-xs text-slate-400">نسبتك %</label>
          <input id="pt-my-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ${__on('input', function (event) { document.getElementById('pt-his-share').value=100-(+this.value||0) })}></div>
        <div><label class="text-xs text-slate-400">نسبة الشريك %</label>
          <input id="pt-his-share" type="number" min="0" max="100" value="50" class="input" style="width:110px;" ${__on('input', function (event) { document.getElementById('pt-my-share').value=100-(+this.value||0) })}></div>
      </div>
      <label class="flex items-center gap-2 mb-3 text-sm"><input id="pt-share-all" type="checkbox"> شارك كل الليدز أوتوماتيك (بدل اليدوي)</label>
      <div class="flex gap-2">
        <button ${__on('click', () => { ptInvite() })} class="btn btn-primary btn-sm">إرسال الدعوة</button>
        <button ${__on('click', () => { loadPartnerships() })} class="btn btn-ghost btn-sm">إلغاء</button>
      </div>
    </div>`);
}

async function ptInvite() {
  const partner_id = $('#pt-partner') && $('#pt-partner').value;
  if (!partner_id) return toast('اختر زميل', 'error');
  const requester_share = +($('#pt-my-share').value || 50);
  const partner_share = +($('#pt-his-share').value || 50);
  if (Math.round(requester_share + partner_share) !== 100) return toast('مجموع النسب لازم 100%', 'error');
  try {
    await api('/api/partnerships/invite', { method: 'POST', body: {
      partner_id, requester_share, partner_share, share_all: $('#pt-share-all').checked,
    }});
    toast('تم إرسال الدعوة 🤝');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptAct(id, action) {
  try {
    await api(`/api/partnerships/${id}/${action}`, { method: 'POST' });
    toast(action === 'accept' ? 'الشراكة بقت نشطة 🎉' : action === 'reject' ? 'تم الرفض' : 'تم');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptLoadShared(p) {
  const el = document.getElementById('pt-shared-list');
  if (!el) return;
  try {
    const data = await api('/api/partnerships/shared-leads');
    const leads = data.leads || [];
    if (!leads.length) { el.innerHTML = '<div class="text-slate-400 text-sm">مفيش ليدز مشتركة لسه.</div>'; return; }
    el.innerHTML = leads.map(l => `<div class="flex items-center justify-between gap-2 py-2" style="border-bottom:1px solid var(--color-divider);">
      <div><span class="font-semibold">${esc(l.name || 'بدون اسم')}</span>
      <span class="text-xs text-slate-400" dir="ltr">${esc(l.phone || '')}</span></div>
      ${!data.share_all ? `<button ${__on('click', () => { ptUnshare((l.id)) })} class="btn btn-ghost btn-sm">إلغاء</button>` : '<span class="text-xs text-slate-400">تلقائي</span>'}
    </div>`).join('');
  } catch (err) { el.innerHTML = `<div class="text-red-400 text-sm">${esc(err.message || '')}</div>`; }
}

async function ptShareLeadPrompt() {
  const box = document.getElementById('pt-sharebox');
  if (!box) return;
  let leads = [];
  try { leads = (await api('/api/leads?per_page=200')).leads || (await api('/api/leads?per_page=200')).data || []; } catch (e) {}
  // /api/leads returns {leads:[...]} or paginated — normalize
  if (!Array.isArray(leads)) leads = [];
  const opts = leads.map(l => `<option value="${l.id}">${esc((l.name || 'بدون اسم') + ' — ' + (l.phone || ''))}</option>`).join('');
  box.innerHTML = `<div class="flex gap-2 mb-3" style="flex-wrap:wrap; align-items:flex-end;">
    <div style="flex:1; min-width:200px;"><label class="text-xs text-slate-400">اختر ليد من ليدزك</label>
      <select id="pt-lead-sel" class="input w-full">${opts || '<option value="">مفيش ليدز</option>'}</select></div>
    <button ${__on('click', () => { ptDoShare() })} class="btn btn-primary btn-sm">شارك</button>
    <button ${__on('click', () => { document.getElementById('pt-sharebox').innerHTML='' })} class="btn btn-ghost btn-sm">إغلاق</button>
  </div>`;
}

async function ptDoShare() {
  const sel = document.getElementById('pt-lead-sel');
  if (!sel || !sel.value) return toast('اختر ليد', 'error');
  try {
    await api('/api/partnerships/share-lead', { method: 'POST', body: { lead_id: sel.value } });
    toast('تمت المشاركة ✅');
    const box = document.getElementById('pt-sharebox'); if (box) box.innerHTML = '';
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptUnshare(leadId) {
  try {
    await api('/api/partnerships/unshare-lead', { method: 'POST', body: { lead_id: leadId } });
    toast('تم الإلغاء');
    loadPartnerships();
  } catch (err) { toast(err.message, 'error'); }
}

async function ptLoadOversight(host) {
  try {
    const data = await api('/api/partnerships/all');
    const rows = data.partnerships || [];
    const statusAr = { active: 'نشطة', pending: 'معلّقة', ended: 'منتهية', rejected: 'مرفوضة' };
    const body = rows.length ? rows.map(r => `<tr>
      <td>${esc((r.requester && (r.requester.full_name || r.requester.email)) || '—')}</td>
      <td>${esc((r.partner && (r.partner.full_name || r.partner.email)) || '—')}</td>
      <td>${r.requester_share}% / ${r.partner_share}%</td>
      <td>${r.share_all ? 'كل الليدز' : 'يدوي'}</td>
      <td>${statusAr[r.status] || r.status}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="text-slate-400">مفيش شراكات بعد.</td></tr>';
    host.insertAdjacentHTML('beforeend', `
      <div class="card-v2 mt-4" style="padding:16px;">
        <div class="font-bold mb-2">🛡️ كل الشراكات (عرض إداري)</div>
        <div style="overflow-x:auto;"><table class="table w-full text-sm">
          <thead><tr><th>الطرف الأول</th><th>الطرف الثاني</th><th>التقسيم</th><th>المشاركة</th><th>الحالة</th></tr></thead>
          <tbody>${body}</tbody></table></div>
      </div>`);
  } catch (e) { /* silent */ }
}

async function loadLeaderboard() {
  const period = $('#lb-period').value;
  try {
    const data = await api('/api/leaderboard?period=' + period);
    const list = data.leaderboard || [];
    $('#leaderboard-list').innerHTML = list.length ? list.map((row, i) => {
      const emp = row.employees || {};
      return `
      <div class="card rounded-xl p-4 flex items-center gap-4">
        <div class="text-2xl w-10 text-center font-heading">${['🥇','🥈','🥉'][i] || `#${i+1}`}</div>
        <div class="flex-1">
          <div class="font-semibold text-slate-200">${esc(emp.full_name || '—')}</div>
          <div class="text-xs text-slate-500">Level ${emp.level || 1} · ${emp.team || 'بدون فريق'}</div>
        </div>
        <div class="text-left">
          <div class="text-crm-primary font-bold font-heading">${(row.total_xp||0).toLocaleString()} XP</div>
          <div class="text-xs text-slate-500">${row.deals_closed||0} صفقة · ${row.messages_sent||0} رسالة</div>
        </div>
      </div>`;
    }).join('') : `<div class="text-slate-500/40">لا توجد بيانات. حاول <button class="underline" ${__on('click', () => { runAction('/api/admin/leaderboard/refresh','POST',{period:(period)}) })}>تحديث</button>.</div>`;
  } catch (err) { toast(err.message, 'error'); }
}

// ============================================================
// FEED
// ============================================================
let feedTimer = null;
async function loadFeed() {
  clearInterval(feedTimer);
  await fetchFeed();
  // ٨ ثواني كانت أسرع من اللزوم لسجل أحداث بيتقرا بالعين، و`navigate()`
  // دلوقتي هو اللي بيقفله بدل الاعتماد على كليك على `[data-nav]`.
  feedTimer = viewInterval(fetchFeed, 20000);
}
async function fetchFeed() {
  try {
    const data = await api('/api/feed?limit=30');
    const events = data.events || [];
    $('#feed-list').innerHTML = events.length ? events.map(e => `
      <div class="card rounded-lg p-3 flex items-start gap-3">
        <div class="text-2xl">${e.icon || '📌'}</div>
        <div class="flex-1">
          <div class="font-medium">${esc(e.title)}</div>
          <div class="text-xs text-slate-500">${esc(e.message || '')}</div>
        </div>
        <div class="text-xs text-slate-500/40 whitespace-nowrap">${fmtDateTime(e.created_at)}</div>
      </div>`).join('') : '<div class="text-slate-500/40">لسه مفيش أحداث.</div>';
  } catch (err) { console.error(err); }
}

// الليسنر اللي كان هنا اتشال — كان بيلغي الـfeed بس لو المستخدم
// دوس على `[data-nav]`، فالرجوع بزرار المتصفح كان بيسيبه شغّال.
// `clearViewTimers()` جوّه `navigate()` بيغطّي كل الحالات.

// ============================================================
// LISTINGS
// ============================================================
let listingsDebounce = null;
document.getElementById('lst-type')?.addEventListener('change', loadListings);
document.getElementById('lst-status')?.addEventListener('change', loadListings);
document.getElementById('lst-search')?.addEventListener('input', () => {
  clearTimeout(listingsDebounce);
  listingsDebounce = setTimeout(loadListings, 300);
});

// View mode: 'grid' or 'table' (grid هو الافتراضي)
let listingsView = 'grid';
function setListingsView(mode) {
  listingsView = mode;
  $('#lst-view-grid-btn').classList.toggle('active', mode === 'grid');
  $('#lst-view-table-btn').classList.toggle('active', mode === 'table');
  $('#listings-grid-wrap').classList.toggle('hidden', mode !== 'grid');
  $('#listings-table-wrap').classList.toggle('hidden', mode !== 'table');
}

const LISTING_STATUS_LABELS = {
  get available() { return getLang() === 'en' ? 'Available' : 'متاح'; },
  get reserved() { return getLang() === 'en' ? 'Reserved' : 'محجوز'; },
  get sold() { return getLang() === 'en' ? 'Sold' : 'مباع'; },
  get rented() { return getLang() === 'en' ? 'Rented' : 'مؤجر'; },
  get off_market() { return getLang() === 'en' ? 'Off Market' : 'خارج السوق'; }
};
const LISTING_STATUS_BADGE = { available: 'badge-success', reserved: 'badge-warning', sold: 'badge-danger', rented: 'badge-primary', off_market: 'badge-muted' };
const PROPERTY_TYPE_ICON = { apartment: '🏢', villa: '🏡', townhouse: '🏘️', penthouse: '🏙️', studio: '🛋️', office: '🏬', commercial: '🏛️', warehouse: '🏭', land: '🟫' };

/* نص العقار باللغة المعروضة.
 *
 * ⚠️ العربي جاي من Property Finder نفسه (`features.title_ar` …) — ترجمتهم
 * الرسمية، مش ترجمة آلية عندنا. الأعمدة الأساسية بتفضل إنجليزي لأن البوت
 * ومطابقة اللينكات شغّالين عليها.
 *
 * ⚠️ **للعرض بس.** فورم التعديل بيقرا `l.title` مباشرة — لو قرا من هنا،
 * أي حفظ كان هيكتب العنوان العربي فوق الإنجليزي من غير ما حد ياخد باله. */
function lstText(l, k) {
  const f = (l && l.features) || {};
  if (getLang() !== 'en' && f[k + '_ar']) return f[k + '_ar'];
  return (l && l[k]) || '';
}
window.lstText = lstText;

/* حالة العقارات — الجدول والشبكة بيستخدموا نفس الدالة */
function esListingsEmpty() {
  const filtered = esFiltersActive('section[data-view="listings"]');
  if (filtered) return {
    icon:'search', muted:true,
    title:'مفيش عقارات بالفلاتر دي',
    desc:'جرّب توسّع نطاق السعر أو تشيل فلتر المنطقة.',
  };
  return {
    icon:'building',
    title:'لسه مفيش عقارات',
    desc:'ضيف وحداتك المعروضة عشان تربطها بالليدز وتصدّرها لـProperty Finder و Bayut من مكان واحد.',
    cta:{ label:'ضيف أول عقار', emoji:'🏠', onclick:'showListingModal()' },
  };
}

function renderListingsTable(listings) {
  const body = $('#listings-body');
  if (!listings.length) { body.innerHTML = emptyStateRow(8, esListingsEmpty()); return; }
  body.innerHTML = listings.map(l => `
    <tr>
      <td><div style="font-weight: var(--fw-semibold);">${esc(lstText(l,'title'))}</div><div style="font-size: 11px; color: var(--color-text-dim); font-family: var(--font-mono);">${l.reference_number || ''}</div></td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${l.property_type || '—'} · ${l.listing_type === 'sale' ? 'بيع' : 'إيجار'}</td>
      <td style="font-family: var(--font-mono); color: var(--color-primary); font-weight: var(--fw-bold);">${money(l.price)}</td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${esc(lstText(l,'location')) || '—'}</td>
      <td style="font-size: var(--fs-xs);">${l.owner_id ? `<span ${__on('click', () => { openOwnerDetail((l.owner_id)) })} style="cursor:pointer;color:var(--color-primary);text-decoration:underline">${esc(l.owners?.name || 'المالك')}</span>` : '—'}</td>
      <td><span class="badge ${LISTING_STATUS_BADGE[l.status] || 'badge-muted'}">${LISTING_STATUS_LABELS[l.status] || l.status}</span></td>
      <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${esc(l.agents?.full_name || '—')}</td>
      <td><button ${__on('click', () => { editListing((l.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button><button ${__on('click', () => { deleteListing((l.id)) })} class="btn btn-ghost btn-sm" title="حذف" style="color:var(--color-danger)">🗑️</button></td>
    </tr>`).join('');
}

function renderListingsGrid(listings) {
  const grid = $('#listings-grid');
  if (!listings.length) {
    setHtmlIfChanged(grid, `<div style="grid-column:1 / -1;">${renderEmptyState(esListingsEmpty())}</div>`);
    return;
  }
  // ⚠️ الرسم ده بيتنفّذ كمان من التحديث الخلفي ومن البحث/الفلاتر.
  // لو المستخدم فاتح عقار دلوقتي، ممنوع نقفله في وشّه —
  // ده كان بيدي شاشة سودا: التفاصيل بتتقفل والشبكة وراها
  // لسه مخفية بـ`style="display:none"` اللي شيل الـclass مابيشيلهوش.
  const _det = $('#lst-detail');
  const _detOpen = _det && !_det.classList.contains('bh-hidden');
  window._listingsCache = listings;
  if (!_detOpen) {
    _det?.classList.add('bh-hidden');
    const _gw = $('#listings-grid-wrap');
    if (_gw) { _gw.classList.remove('bh-hidden'); _gw.style.display = ''; }
  }
  // ═══ رسم بمفاتيح: الكارت اللي ماتغيّرش مابيتلمسش ═══
  //
  // ⚠️ كان `grid.innerHTML = كل الكروت` في كل مرة — حتى في التحديث
  // الخلفي كل ٤٥ ثانية ومن غير ما حاجة تتغيّر. كل الصور كانت بتتمسح
  // وتتحمّل من الأول، فالعقارات «بتختفي وترجع» (بلاغ حسين ١٨ سبتمبر).
  //
  // وحارس «متكتبش نفس الـHTML» في silent-refresh.js ماكانش بيلحقها:
  // `__on()` بيولّد معرّف جديد في كل نداء، فالنص عمره ما بيطلع زي اللي
  // قبله حتى لو الداتا زي ما هي.
  //
  // دلوقتي كل كارت ليه مفتاح (رقم العقار) وبصمة (اللي بيتعرض فيه).
  // البصمة زي ما هي → **نفس العنصر** بيفضل، صورته ماتتحمّلش تاني.
  // عقار جديد → كارت واحد بيتضاف. عقار اتشال → كارته بس بيتشال.
  const SC={available:'#16a34a',reserved:'#e08a3c',sold:'#dc2626',rented:'#7c3aed',off_market:'#6b7280'};
  const cur = curSel(), lang = getLang();
  const cardHtml = (l) => {
    const img = bhImgs(l)[0] || '';
    const sl = (typeof LISTING_STATUS_LABELS!=='undefined' && LISTING_STATUS_LABELS[l.status]) || l.status || '—';
    const tp = l.listing_type === 'sale' ? 'بيع' : 'إيجار';
    const bd = l.bedrooms ? `<span>🛏️ ${l.bedrooms}</span>` : '';
    const ba = l.bathrooms ? `<span>🛁 ${l.bathrooms}</span>` : '';
    const ar = l.area_sqft ? `<span>📐 ${Number(l.area_sqft).toLocaleString()} sqft</span>` : '';
    const specs = [bd, ba, ar].filter(Boolean).join('');
    // ⚠️ من غير `__on` على الصورة: معرّف جديد في كل رسم = بصمة مختلفة
    // دايمًا. خطأ تحميل الصورة بيتمسك مرة واحدة على الشبكة كلها تحت.
    return `<div class="bh-card">
      <div class="bh-media">
        ${img?`<img loading="lazy" decoding="async" src="${img}" alt="">`:''}
        <span class="bh-ribbon" style="background:${SC[l.status]||'#6b7280'}">${sl}</span>
        <span class="bh-type">${tp}</span>
      </div>
      <div class="bh-body">
        <div class="bh-price">${(Number(l.price||0)/(AED_PER[cur]||1)).toLocaleString(undefined,{maximumFractionDigits:0})} <small>${cur}</small></div>
        <div class="bh-title">${esc(lstText(l,'title')||'—')}</div>
        <div class="bh-specs"><span>📍 ${esc(lstText(l,'location'))||'—'}</span>${specs}</div>
      </div>
    </div>`;
  };
  const sigOf = (l) => [l.id, l.status, l.price, l.listing_type, l.bedrooms, l.bathrooms,
    l.area_sqft, lstText(l,'title'), lstText(l,'location'), bhImgs(l)[0] || '', cur, lang].join('\u241f');

  // التحديث الخلفي مايرجّعش المستخدم لصفحة ١ (شوف pagination.js)
  grid._rdKeepPage = !!window.__silentRefresh;

  const old = new Map();
  Array.prototype.forEach.call(grid.children, (el) => {
    if (el.classList && el.classList.contains('bh-card') && el.dataset.key) old.set(el.dataset.key, el);
  });
  const tpl = document.createElement('template');
  const nodes = listings.map((l, idx) => {
    const key = String(l.id), sig = sigOf(l);
    let el = old.get(key);
    if (!el || el.dataset.sig !== sig) {
      tpl.innerHTML = cardHtml(l).trim();
      el = tpl.content.firstElementChild;
      el.dataset.key = key;
      el.dataset.sig = sig;
    }
    old.delete(key);
    if (el.dataset.i !== String(idx)) {
      el.dataset.i = String(idx);
      // رقم الكارت (#N) بيتحط مرة واحدة من realestate.js — لو الكارت
      // اتحرك مكانه لازم الرقم يتحرك معاه، وإلا يفضل الرقم القديم.
      const num = el.querySelector('.bh-card-num');
      if (num) num.textContent = '#' + (idx + 1);
    }
    return el;
  });
  // أي حاجة مش كارت (الحالة الفاضية مثلاً) أو كارت عقار اتشال
  Array.prototype.slice.call(grid.children).forEach((el) => {
    if (!(el.classList && el.classList.contains('bh-card') && el.dataset.key) || old.has(el.dataset.key)) el.remove();
  });
  // الترتيب: بنحرّك بس اللي مش في مكانه. تحريك عنصر موجود مابيعيدش
  // تحميل صورته — الحذف وإعادة الإنشاء هو اللي كان بيعمل كده.
  nodes.forEach((el, i) => {
    if (grid.children[i] !== el) grid.insertBefore(el, grid.children[i] || null);
  });

  // ⚠️ بصمة الحالة الفاضية (`setHtmlIfChanged`) لازم تتمسح لما الكروت
  // ترسم: من غيرها، لو الليستة فضيت تاني والبصمة القديمة هي هي، الحالة
  // الفاضية ماكانتش هتتكتب — والكروت القديمة تفضل ظاهرة.
  delete grid.dataset.htmlSig;

  if (!grid._rdImgErr) {
    grid._rdImgErr = true;
    // `error` مابيطلعش لفوق — بس بيتمسك في مرحلة الـcapture
    grid.addEventListener('error', (e) => {
      if (e.target && e.target.tagName === 'IMG') e.target.style.display = 'none';
    }, true);
  }
  grid.onclick = function(e){ const c=e.target.closest('.bh-card'); if(c) openListingDetail(+c.dataset.i); };
}

let _lstGal=[], _lstGalIdx=0;
let _lstDetailMap = null;
function lstScrollSec(id){
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  document.querySelectorAll('#lst-detail .bh-dtab').forEach(t => t.classList.toggle('active', t.dataset.sec === id));
  if (id === 'lstsec-map' && _lstDetailMap) setTimeout(() => _lstDetailMap.invalidateSize(), 250);
}
async function lstInitDetailMap(l){
  await ensureLib('leaflet');   // Leaflet مابقاش متحمّل مقدماً
  const el = document.getElementById('lst-detail-map');
  if (!el) return;
  const lat = parseFloat(l.lat), lng = parseFloat(l.lng);
  if (_lstDetailMap) { try { _lstDetailMap.remove(); } catch(e){} _lstDetailMap = null; }
  if (isNaN(lat) || isNaN(lng)) {
    el.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--color-text-dim);font-size:13px;text-align:center;padding:16px">لا توجد إحداثيات (lat/lng) لهذا العقار — تقدر تضيفها من زر التعديل</div>';
    return;
  }
  _lstDetailMap = L.map(el, { scrollWheelZoom: false }).setView([lat, lng], 15);
  // ⚠️ كانت CARTO (basemaps.cartocdn.com) — من سبتمبر ٢٠٢٦ بترجّع مربع مكتوب
  // عليه «API KEY REQUIRED» لأي طلب من غير مفتاح، فالخريطة كانت بتظهر كده.
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(_lstDetailMap);
  L.marker([lat, lng]).addTo(_lstDetailMap).bindPopup('<b>' + esc(lstText(l,'title') || 'العقار') + '</b>' + (l.location ? '<br>' + esc(lstText(l,'location')) : '')).openPopup();
  setTimeout(() => _lstDetailMap.invalidateSize(), 250);
}
function openListingDetail(i){
  const l=(window._listingsCache||[])[i]; if(!l) return;
  _lstGal=bhImgs(l); _lstGalIdx=0;
  const sl=(typeof LISTING_STATUS_LABELS!=='undefined' && LISTING_STATUS_LABELS[l.status]) || l.status || '—';
  const SC={available:'#16a34a',reserved:'#e08a3c',sold:'#dc2626',rented:'#7c3aed',off_market:'#6b7280'};
  const rows=[
    ['السعر',`${Number(l.price||0).toLocaleString()} <small>${l.currency||'AED'}</small>`],
    ['النوع', l.listing_type==='sale'?'بيع':'إيجار'],
    ['الحالة', sl],
    ['نوع العقار', l.property_type||'—'],
    ['الموقع', `${esc(lstText(l,'location'))||'—'}${l.city?` <small>(${l.city})</small>`:''}`],
    ['غرف النوم', l.bedrooms||'—'],
    ['الحمامات', l.bathrooms||'—'],
    ['المساحة', l.area_sqft?Number(l.area_sqft).toLocaleString()+' sqft':'—'],
    ['المبنى', l.building_name||'—'],
    ['الطابق', l.floor_number||'—'],
    ['موقف سيارات', l.parking_spots||0],
    ['المرجع', l.reference_number||'—'],
    ['المالك', l.owners?.name||'—'],
    ['الوكيل', l.agents?.full_name||'غير مسند'],
  ];
  // المصغّرات دي **قابلة للضغط** — يعني عناصر تفاعلية، ولازم يبقى
  // ليها اسم مقروء. الصور المزخرفة تحتها بتاخد alt="" عشان القارئ
  // الصوتي يعدّيها بدل ما يقرا الرابط.
  const thumbs=_lstGal.map((g,k)=>`<img loading="lazy" decoding="async" src="${g}" alt="صورة العقار ${k+1}" class="${k===0?'active':''}" ${__on('click', () => { lstGalSet((k)) })} ${__on('error', function (event) { this.style.opacity=.4 })}>`).join('');
  const feats=bhArr(l.features);
  const featHtml=feats.length?feats.map(f=>`<div class="bh-amen-item"><span class="ai">✓</span>${f}</div>`).join(''):'<div class="bh-amen-item"><span class="ai">ℹ️</span>لا توجد سمات مضافة</div>';
  const media=(l.video_url?`<a href="${l.video_url}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm">🎬 فيديو العقار</a>`:'')+(_lstGal.length?`<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px">${_lstGal.map(g=>`<img loading="lazy" decoding="async" src="${g}" alt="" style="width:200px;height:140px;object-fit:cover;border-radius:10px;border:1px solid var(--color-border)" ${__on('error', function (event) { this.style.display='none' })}>`).join('')}</div>`:'');
  const mediaHtml=media||'<div class="bh-about">لا توجد وسائط.</div>';
  $('#lst-detail').innerHTML=`
    <div class="bh-back" ${__on('click', () => { closeListingDetail() })}>‹ رجوع للعقارات</div>
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap">
      <div><div class="bh-dtitle">${esc(lstText(l,'title')||'—')}</div>
        <div style="display:flex;gap:8px;margin-top:9px"><span class="bh-pill" style="background:var(--l-brand)">${l.listing_type==='sale'?'بيع':'إيجار'}</span><span class="bh-pill" style="background:${SC[l.status]||'#6b7280'}">${sl}</span></div>
      </div>
      <button class="bh-back" style="margin:0" ${__on('click', () => { editListing((l.id)) })}>✏️ تعديل</button>
    </div>
    <div class="bh-dtabs">
      <div class="bh-dtab active" data-sec="lstsec-info" ${__on('click', () => { lstScrollSec('lstsec-info') })}>المعلومات</div>
      <div class="bh-dtab" data-sec="lstsec-desc" ${__on('click', () => { lstScrollSec('lstsec-desc') })}>الوصف</div>
      <div class="bh-dtab" data-sec="lstsec-feat" ${__on('click', () => { lstScrollSec('lstsec-feat') })}>السمات</div>
      <div class="bh-dtab" data-sec="lstsec-map" ${__on('click', () => { lstScrollSec('lstsec-map') })}>الموقع</div>
      <div class="bh-dtab" data-sec="lstsec-media" ${__on('click', () => { lstScrollSec('lstsec-media') })}>الوسائط</div>
    </div>
    <div id="lstsec-info" class="bh-dmain">
      <div>${rows.map(r=>`<div class="bh-irow"><div class="k">${r[0]}</div><div class="v">${r[1]}</div></div>`).join('')}</div>
      <div>
        <div class="bh-gal">${_lstGal.length?`<img id="lst-galmain" alt="الصورة الرئيسية للعقار" src="${_lstGal[0]}" ${__on('error', function (event) { this.style.display='none' })}>`:''}
          ${_lstGal.length>1?`<div class="bh-gnav prev" ${__on('click', () => { lstGalStep(-1) })}>‹</div><div class="bh-gnav next" ${__on('click', () => { lstGalStep(1) })}>›</div>`:''}</div>
        ${_lstGal.length?`<div class="bh-thumbs">${thumbs}</div>`:''}
      </div>
    </div>
    <div id="lstsec-desc" class="bh-sec"><h2>الوصف</h2><div class="bh-about">${esc(lstText(l,'description')||'لا يوجد وصف.')}</div></div>
    <div id="lstsec-feat" class="bh-sec"><h2>السمات</h2><div class="bh-amen">${featHtml}</div></div>
    <div id="lstsec-map" class="bh-sec"><h2>📍 موقع العقار</h2><div id="lst-detail-map" style="height:380px;width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--color-border);background:var(--color-surface)"></div>${l.location?`<div class="bh-about" style="margin-top:8px">📍 ${esc(lstText(l,'location'))}${l.city?' · '+l.city:''}</div>`:''}</div>
    <div id="lstsec-media" class="bh-sec"><h2>الوسائط</h2>${mediaHtml}</div>`;
  $('#listings-grid-wrap').classList.add('bh-hidden');
  $('#listings-table-wrap')?.classList.add('hidden');
  $('#lst-detail').classList.remove('bh-hidden');
  $('#bh-listings').scrollIntoView({block:'start'});
  setTimeout(() => lstInitDetailMap(l), 80);
}
function lstGalSet(i){_lstGalIdx=i;const m=$('#lst-galmain');if(m){m.src=_lstGal[i];}document.querySelectorAll('#lst-detail .bh-thumbs img').forEach((t,k)=>t.classList.toggle('active',k===i));}
function lstGalStep(d){if(!_lstGal.length)return;lstGalSet((_lstGalIdx+d+_lstGal.length)%_lstGal.length);}
function closeListingDetail(){$('#lst-detail').classList.add('bh-hidden');$('#listings-grid-wrap').classList.remove('bh-hidden');}

const AED_PER = { AED:1, USD:3.6725, EUR:3.95, GBP:4.65, SAR:0.98, EGP:0.075, KWD:11.95, QAR:1.009, BHD:9.74, OMR:9.54, JOD:5.18, LBP:0.000041, IQD:0.0028, TRY:0.11, CHF:4.10, SEK:0.35, NOK:0.34, DKK:0.53, RUB:0.040, CAD:2.69, AUD:2.42, INR:0.044, CNY:0.51, JPY:0.024 };
const CUR_LABEL = { AED:'AED درهم', USD:'USD دولار', EUR:'EUR يورو', GBP:'GBP إسترليني', SAR:'SAR ريال سعودي', EGP:'EGP جنيه مصري', KWD:'KWD دينار كويتي', QAR:'QAR ريال قطري', BHD:'BHD دينار بحريني', OMR:'OMR ريال عماني', JOD:'JOD دينار أردني', LBP:'LBP ليرة لبنانية', IQD:'IQD دينار عراقي', TRY:'TRY ليرة تركية', CHF:'CHF فرنك سويسري', SEK:'SEK كرونة سويدية', NOK:'NOK كرونة نرويجية', DKK:'DKK كرونة دنماركية', RUB:'RUB روبل', CAD:'CAD دولار كندي', AUD:'AUD دولار أسترالي', INR:'INR روبية', CNY:'CNY يوان', JPY:'JPY ين' };
function curSel(){ return (document.getElementById('lst-currency')||{}).value || 'AED'; }
function money(aed){ const c=curSel(); const r=AED_PER[c]||1; const v=(Number(aed)||0)/r; return v.toLocaleString(undefined,{maximumFractionDigits:0})+' '+c; }
function toAED(amt){ const c=curSel(); const r=AED_PER[c]||1; return (Number(amt)||0)*r; }

function applyListingFilters() {
  let list = window._listingsAll || [];
  const pmin = parseFloat($('#lst-price-min')?.value);
  const pmax = parseFloat($('#lst-price-max')?.value);
  const beds = $('#lst-beds')?.value;
  const amin = parseFloat($('#lst-area-min')?.value);
  const amax = parseFloat($('#lst-area-max')?.value);
  const pminAed = isNaN(pmin) ? null : toAED(pmin);
  const pmaxAed = isNaN(pmax) ? null : toAED(pmax);
  list = list.filter(l => {
    const pr = Number(l.price) || 0;
    if (pminAed != null && pr < pminAed) return false;
    if (pmaxAed != null && pr > pmaxAed) return false;
    if (beds) { const b = (l.bedrooms == null ? -1 : l.bedrooms); if (beds === '4') { if (b < 4) return false; } else if (String(b) !== beds) return false; }
    const ar = Number(l.area_sqft) || 0;
    if (!isNaN(amin) && ar < amin) return false;
    if (!isNaN(amax) && ar > amax) return false;
    return true;
  });
  window._listingsCache = list;
  // ⚠️ أي استثناء جوه الرسم كان بيسيب الشاشة **فاضية من غير أي رسالة** —
  // المستخدم بيشوف صفحة فاضية ومش عارف إن فيه عطل أصلاً. الشاشة الفاضية
  // الصامتة هي أوحش حالة في الواجهة دي (شوف CLAUDE.md).
  try {
    if (typeof renderListingsTable === 'function') renderListingsTable(list);
    if (typeof renderListingsGrid === 'function') renderListingsGrid(list);
  } catch (err) {
    const g = document.getElementById('listings-grid');
    if (g) {
      g.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:var(--space-6);color:var(--color-danger)">'
        + 'حصل عطل وإحنا بنعرض العقارات — حدّث الصفحة (Ctrl+Shift+R)، ولو فضل ابعت اللقطة للدعم.<br><small>'
        + esc(String((err && err.message) || err)) + '</small></div>';
    }
    throw err;   // يفضل يوصل لمُبلّغ الأخطاء (static/js/error-reporter.js)
  }
}

(function(){
  const cs = document.getElementById('lst-currency');
  if (cs && !cs.options.length) { Object.keys(CUR_LABEL).forEach(c => cs.add(new Option(CUR_LABEL[c], c))); cs.value = 'AED'; }
  ['lst-currency','lst-beds'].forEach(id => document.getElementById(id)?.addEventListener('change', applyListingFilters));
  ['lst-price-min','lst-price-max','lst-area-min','lst-area-max'].forEach(id => document.getElementById(id)?.addEventListener('input', () => { clearTimeout(window._lf); window._lf = setTimeout(applyListingFilters, 250); }));
})();

async function loadListings() {
  const qs = new URLSearchParams({ per_page: '1000' });
  const type = $('#lst-type')?.value; if (type) qs.set('listing_type', type);
  const status = $('#lst-status')?.value; if (status) qs.set('status', status);
  const search = $('#lst-search')?.value?.trim(); if (search) qs.set('search', search);
  // ⚠️ `body` ممكن تكون null لو الشاشة لسه مااتبنتش — النداء عليها كان
  // بيرمي قبل ما الطلب يتبعت أصلاً، والنتيجة شاشة فاضية صامتة.
  const body = $('#listings-body');
  if (body && !body.children.length) body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/listings?' + qs.toString());
    window._listingsAll = data.listings || [];
    applyListingFilters();
  } catch (err) {
    if (body) body.innerHTML = `<tr><td colspan="9" style="padding: var(--space-6); text-align: center; color: var(--color-danger);">${esc(err.message)}</td></tr>`;
    const _g = document.getElementById('listings-grid');
    if (_g) _g.innerHTML = `<div style="grid-column: 1 / -1; text-align: center; padding: var(--space-6); color: var(--color-danger);">${esc(err.message)}</div>`;
  }
}

// Live-filter on filters/search change
['lst-type', 'lst-status'].forEach(id => document.getElementById(id)?.addEventListener('change', loadListings));
let _lstSearchTimer = null;
document.getElementById('lst-search')?.addEventListener('input', () => {
  clearTimeout(_lstSearchTimer);
  _lstSearchTimer = setTimeout(loadListings, 300);
});

let _editListingId = null;
let _lsImages = [], _lsVideo = null;
function _parseCoords(s){ if(!s) return {lat:null,lng:null}; var m=String(s).match(/(-?\d{1,3}\.\d+)[ ,/@]+(-?\d{1,3}\.\d+)/); return m?{lat:parseFloat(m[1]),lng:parseFloat(m[2])}:{lat:null,lng:null}; }
async function _uploadListingFile(file){
  var fd=new FormData(); fd.append('file',file); fd.append('title',file.name); fd.append('entity_type','property'); fd.append('category','listings');
  var res=await fetch('/api/documents',{method:'POST',headers:{'Authorization':'Bearer '+accessToken},body:fd});
  var b=await res.json().catch(function(){return {};});
  if(!res.ok) throw new Error(b.message||b.error||'فشل رفع الملف');
  var d=b.data||b; return d.file_url||d.url||(d.document&&d.document.file_url)||null;
}
function showListingModal() {
  _editListingId = null; _lsImages = []; _lsVideo = null;
  $('#listing-form').reset();
  const h = document.querySelector('#listing-modal h3'); if (h) h.textContent = 'عقار جديد';
  $('#listing-modal').classList.remove('hidden');
  loadOwnerOptions('ls-owner');
}
function hideListingModal() { _editListingId = null; $('#listing-modal').classList.add('hidden'); }
async function editListing(id) {
  const l = (window._listingsCache || []).find(x => String(x.id) === String(id));
  if (!l) { toast('تعذّر تحميل بيانات العقار', 'error'); return; }
  _editListingId = id;
  const h = document.querySelector('#listing-modal h3'); if (h) h.textContent = 'تعديل العقار';
  $('#listing-modal').classList.remove('hidden');
  await loadOwnerOptions('ls-owner');
  $('#ls-title').value = l.title || '';
  $('#ls-property-type').value = l.property_type || 'apartment';
  $('#ls-listing-type').value = l.listing_type || 'sale';
  $('#ls-price').value = l.price ?? '';
  $('#ls-area').value = l.area_sqft ?? '';
  $('#ls-bedrooms').value = l.bedrooms ?? '';
  $('#ls-bathrooms').value = l.bathrooms ?? '';
  $('#ls-location').value = l.location || '';
  $('#ls-building').value = l.building_name || '';
  $('#ls-owner').value = l.owner_id || '';
  $('#ls-permit').value = l.permit_number || '';
  $('#ls-desc').value = l.description || '';
  if($('#ls-coords')) $('#ls-coords').value = (l.lat && l.lng) ? (l.lat + ', ' + l.lng) : '';
  if($('#ls-city')) $('#ls-city').value = l.city || '';
  if($('#ls-status')) $('#ls-status').value = l.status || 'available';
  if($('#ls-reference')) $('#ls-reference').value = l.reference_number || '';
  if($('#ls-floor')) $('#ls-floor').value = l.floor_number || '';
  if($('#ls-parking')) $('#ls-parking').value = l.parking_spots || '';
  if($('#ls-features')) $('#ls-features').value = (Array.isArray(l.features) ? l.features.join(', ') : '');
  _lsImages = Array.isArray(l.images) ? l.images.slice() : [];
  _lsVideo = l.video_url || null;
}

async function importListingFromUrl() {
  const input = document.getElementById('lst-import-url');
  const btn = document.getElementById('btn-import-listing');
  const url = input?.value?.trim();

  if (!url) {
    toast('يرجى إدخال رابط العقار أولاً', 'error');
    return;
  }

  btn.disabled = true;
  const originalHtml = btn.innerHTML;
  btn.innerHTML = '<span>⏳</span><span>جاري الاستيراد...</span>';

  try {
    const data = await api('/api/listings/import-url', {
      method: 'POST',
      body: { url }
    });
    
    // إعلان متزامن من Property Finder أصلاً — مابيتكرّرش، والرسالة لازم تقول كده
    toast(data && data.already
      ? 'العقار ده موجود بالفعل في النظام (متزامن من Property Finder) ✅'
      : 'تم استيراد العقار بنجاح وبدون إعلانات!', 'ok');
    input.value = '';
    loadListings(); // reload listings table/grid
  } catch (err) {
    toast('فشل استيراد العقار: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalHtml;
  }
}

async function loadOwnerOptions(selectId) {
  try {
    const data = await api('/api/owners');
    const owners = data.owners || [];
    const sel = document.getElementById(selectId);
    sel.innerHTML = '<option value="">— اختر المالك —</option>' + owners.map(o => `<option value="${o.id}">${esc(o.name)} - ${esc(o.phone||'')}</option>`).join('');
  } catch {}
}

$('#listing-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const _imgs = (_lsImages||[]).slice();
    const _if = document.getElementById('ls-images');
    if (_if && _if.files) { for (const f of _if.files) { const u = await _uploadListingFile(f); if (u) _imgs.push(u); } }
    let _vurl = _lsVideo;
    const _vf = document.getElementById('ls-video');
    if (_vf && _vf.files && _vf.files[0]) { const u = await _uploadListingFile(_vf.files[0]); if (u) _vurl = u; }
    const _co = _parseCoords(($('#ls-coords')||{}).value||'');
    const payload = {
      title: $('#ls-title').value.trim(),
      images: _imgs,
      video_url: _vurl || null,
      lat: _co.lat,
      lng: _co.lng,
      property_type: $('#ls-property-type').value,
      listing_type: $('#ls-listing-type').value,
      price: parseFloat($('#ls-price').value),
      area_sqft: parseFloat($('#ls-area').value) || null,
      bedrooms: parseInt($('#ls-bedrooms').value) || null,
      bathrooms: parseInt($('#ls-bathrooms').value) || null,
      location: $('#ls-location').value.trim(),
      building_name: $('#ls-building').value.trim(),
      owner_id: $('#ls-owner').value || null,
      permit_number: $('#ls-permit').value.trim(),
      description: $('#ls-desc').value.trim(),
      city: ($('#ls-city')?.value||'').trim() || null,
      status: $('#ls-status')?.value || 'available',
      features: ($('#ls-features')?.value||'').split(/[\n,]+/).map(s=>s.trim()).filter(Boolean),
      reference_number: ($('#ls-reference')?.value||'').trim() || null,
      floor_number: parseInt($('#ls-floor')?.value) || null,
      parking_spots: parseInt($('#ls-parking')?.value) || null,
    };
    if (_editListingId) {
      await api('/api/listings/' + _editListingId, { method: 'PATCH', body: payload });
      toast('✅ تم تعديل العقار');
    } else {
      await api('/api/listings', { method: 'POST', body: payload });
      toast('✅ تم إضافة العقار');
    }
    hideListingModal(); $('#listing-form').reset(); loadListings();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// OWNERS
// ============================================================
let ownersDebounce = null;
document.getElementById('own-search')?.addEventListener('input', () => {
  clearTimeout(ownersDebounce);
  ownersDebounce = setTimeout(loadOwners, 300);
});

async function loadOwners() {
  const search = $('#own-search')?.value?.trim();
  const qs = new URLSearchParams();
  if (search) qs.set('search', search);
  const body = $('#owners-body');
  body.innerHTML = '<tr><td colspan="6" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/owners?' + qs.toString());
    const owners = data.owners || [];
    window._ownersCache = owners;
    if (!owners.length) { body.innerHTML = '<tr><td colspan="6" class="p-6 text-center text-slate-500/40">لا يوجد ملاك</td></tr>'; return; }
    body.innerHTML = owners.map(o => `
      <tr class="border-t border-slate-700/30 hover:bg-crm-surface/40">
        <td class="p-3 font-medium"><span ${__on('click', () => { viewOwner((window._ownersCache||[]).find(x=>String(x.id)===String((o.id)))) })} class="cursor-pointer text-crm-primary hover:underline" title="عرض التفاصيل">${esc(o.name)}</span></td>
        <td class="p-3 font-mono text-xs">${esc(o.phone || '—')}</td>
        <td class="p-3 text-xs text-slate-500">${esc(o.email || '—')}</td>
        <td class="p-3"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${o.type === 'company' ? 'شركة' : 'فرد'}</span></td>
        <td class="p-3 text-center font-bold text-crm-primary">${o.listings_count || 0}</td>
        <td class="p-3 flex gap-1"><button ${__on('click', () => { editOwner((o.id)) })} class="text-xs text-crm-primary hover:text-indigo-300" title="تعديل">✏️</button><button ${__on('click', () => { deleteOwner((o.id)) })} class="text-xs text-red-400 hover:text-red-300" title="حذف">🗑️</button></td>
      </tr>`).join('');
  } catch (err) { body.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-crm-danger">${esc(err.message)}</td></tr>`; }
}

// ===== OWNERS PRO (leads-style) =====
let ownersState = { search:'', type:'', agent:'', page:1, per_page:50, total:0 };
let ownersData = [];
let selectedOwnerIds = new Set();
let ownersDebounce2 = null;
function ownersOnSearch(v){ ownersState.search=v; ownersState.page=1; clearTimeout(ownersDebounce2); ownersDebounce2=setTimeout(loadOwners,300); }
function ownersSetType(t){ ownersState.type=t||''; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ el.classList.toggle('active',(el.dataset.t||'')===(t||'')); });
  var ft=document.getElementById('own-filter-type'); if(ft) ft.value=t||'';
  loadOwners();
}
function ownersSetAgent(v){ ownersState.agent=v; ownersState.page=1; loadOwners(); }
function ownersPage(d){ ownersState.page=Math.max(1,ownersState.page+d); loadOwners(); }
async function loadOwners(){
  var body=$('#owners-body'); if(!body) return;
  var af=$('#own-agent-filter');
  if(af && af.options.length<=1 && window.EMP_NAMES){ Object.entries(EMP_NAMES).forEach(function(e){ var op=document.createElement('option'); op.value=e[0]; op.textContent=e[1]; af.appendChild(op); }); }
  var qs=new URLSearchParams();
  if(ownersState.search) qs.set('search',ownersState.search);
  if(ownersState.type) qs.set('type',ownersState.type);
  if(ownersState.agent) qs.set('agent_id',ownersState.agent);
  qs.set('page',ownersState.page); qs.set('per_page',ownersState.per_page);
  body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try{
    var data=await api('/api/owners?'+qs.toString());
    ownersData=data.owners||[]; ownersState.total=(data.total!=null?data.total:ownersData.length);
    window._ownersCache=ownersData;
    var tc=$('#own-total'); if(tc) tc.textContent=ownersState.total;
    renderOwnersCurrent();
  }catch(err){ body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-crm-danger">'+esc(err.message)+'</td></tr>'; }
}
function renderOwnersTable(){
  var body=$('#owners-body'); if(!body) return;
  if(!_ownersVisible().length){ body.innerHTML='<tr><td colspan="9" class="p-6 text-center text-slate-500/40">لا يوجد ملاك</td></tr>'; updateOwnerSelBar(); return; }
  var start=(ownersState.page-1)*ownersState.per_page;
  body.innerHTML=_ownersVisible().map(function(o,i){
    var checked=selectedOwnerIds.has(o.id)?'checked':'';
    var wa=(o.phone||'').replace(/[^0-9]/g,'');
    return `<tr class="border-t border-slate-700/30 hover:bg-crm-surface/40 cursor-pointer" ${__on('click', () => { openOwnerDetail((o.id)) })}><td class="p-3" ${__on('click', (event) => { event.stopPropagation() })}><input type="checkbox" class="owner-cb accent-amber-500 cursor-pointer" ${checked} ${__on('change', () => { toggleOwnerSel((o.id)) })}></td><td class="p-3 text-xs text-slate-500">${start}${i}${1}</td><td class="p-3 font-medium"><span ${__on('click', () => { openOwnerDetail((o.id)) })} class="cursor-pointer text-crm-primary hover:underline">${esc(o.name||'—')}</span>${o.company_name?'<div class="text-[10px] text-slate-500">'+esc(o.company_name)+'</div>':''}</td><td class="p-3 font-mono text-xs">${o.phone||'—'}</td><td class="p-3 text-xs text-slate-500">${o.email||'—'}</td><td class="p-3"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${o.type==='company'?'شركة':'فرد'}</span></td><td class="p-3 text-xs text-slate-400">${empName(o.agent_id)}</td><td class="p-3 text-center font-bold text-crm-primary">${o.listings_count||0}</td><td class="p-3 whitespace-nowrap" ${__on('click', (event) => { event.stopPropagation() })}>${wa?'<a href="tel:'+esc(o.phone)+'" title="اتصال">📞</a> <a href="https://wa.me/'+wa+'" target="_blank" title="واتساب">💬</a> ':''}<button ${__on('click', () => { editOwner((o.id)) })} class="text-crm-primary" title="تعديل">✏️</button> <button ${__on('click', () => { deleteOwner((o.id)) })} class="text-red-400" title="حذف">🗑️</button></td></tr>`;
  }).join('');
  var pg=$('#own-pager');
  if(pg){ var pages=Math.max(1,Math.ceil(ownersState.total/ownersState.per_page));
    pg.innerHTML=`<button ${ownersState.page<=1?'disabled':''} ${__on('click', () => { ownersPage(-1) })} class="px-3 py-1 rounded bg-crm-surface disabled:opacity-30">‹</button> <span class="text-xs text-slate-400">صفحة ${ownersState.page} / ${pages}</span> <button ${ownersState.page>=pages?'disabled':''} ${__on('click', () => { ownersPage(1) })} class="px-3 py-1 rounded bg-crm-surface disabled:opacity-30">›</button>`;
  }
  updateOwnerSelBar();
}
function toggleOwnerSel(id){ if(selectedOwnerIds.has(id)) selectedOwnerIds.delete(id); else selectedOwnerIds.add(id); updateOwnerSelBar(); }
function toggleAllOwners(cb){ if(cb.checked) ownersData.forEach(function(o){ selectedOwnerIds.add(o.id); }); else selectedOwnerIds.clear(); renderOwnersTable(); }
function updateOwnerSelBar(){ var bar=$('#own-sel-bar'); if(!bar) return; var nn=selectedOwnerIds.size; if(nn>0){ bar.classList.remove('hidden'); var c=$('#own-sel-count'); if(c) c.textContent=nn; } else bar.classList.add('hidden'); }
async function bulkDeleteOwners(){ if(!selectedOwnerIds.size) return; if(!confirm('حذف '+selectedOwnerIds.size+' مالك؟')) return; var ok=0; for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'DELETE'}); ok++; }catch(e){} } toast('تم حذف '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners(); }
function _ownersRows(){ return (selectedOwnerIds.size? ownersData.filter(function(o){ return selectedOwnerIds.has(o.id); }) : ownersData); }
function exportOwnersCSV(){ var rows=_ownersRows(); var head=['الاسم','الموبايل','الإيميل','النوع','الموظف','عدد العقارات']; var lines=[head.join(',')]; rows.forEach(function(o){ lines.push([o.name,o.phone||'',o.email||'',o.type==='company'?'شركة':'فرد',empName(o.agent_id),o.listings_count||0].map(function(x){ return '"'+String(x==null?'':x).replace(/"/g,'""')+'"'; }).join(',')); }); var blob=new Blob(['\ufeff'+lines.join('\n')],{type:'text/csv;charset=utf-8'}); var aa=document.createElement('a'); aa.href=URL.createObjectURL(blob); aa.download='owners.csv'; aa.click(); toast('CSV جاهز 📄'); }
async function exportOwnersPDF(){ try{ await ensureLib('pdf'); var rows=_ownersRows(); var doc=createPDF('قائمة الملاك'); doc.autoTable({ startY:35, theme:'grid', head:[['الاسم','الموبايل','الإيميل','النوع','الموظف','العقارات']], body:rows.map(function(o){ return [o.name||'',o.phone||'',o.email||'',o.type==='company'?'شركة':'فرد',empName(o.agent_id),o.listings_count||0]; }), styles:{font:'helvetica',fontSize:9}, headStyles:{fillColor:[37,99,235]} }); doc.save('owners.pdf'); toast('PDF جاهز 📄'); }catch(e){ toast(e.message,'error'); } }
async function openOwnerDetail(id){
  var ov=$('#owner-detail'); if(!ov) return;
  ov.classList.remove('hidden');
  $('#od-body').innerHTML='<div class="p-10 text-center text-slate-500">جاري التحميل…</div>';
  try{
    var data=await api('/api/owners/'+id); var o=data.owner||{};
    var wa=(o.phone||'').replace(/[^0-9]/g,''); var props=o.properties||[]; var txns=o.transactions||[];
    var tt=$('#od-title'); if(tt) tt.textContent=o.name||'—';
    var h='';
    h+='<div class="flex flex-wrap items-center justify-between gap-3 mb-4">';
    h+='<div><div class="text-2xl font-bold text-crm-primary">'+esc(o.name||'—')+'</div><div class="text-xs text-slate-500">'+(o.type==='company'?'شركة':'فرد')+(o.company_name?' · '+esc(o.company_name):'')+' · مسؤول: '+empName(o.agent_id)+'</div></div>';
    h+=`<div class="flex gap-2">${wa?'<a href="tel:'+esc(o.phone)+'" class="chip bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">📞 اتصال</a> <a href="https://wa.me/'+wa+'" target="_blank" class="chip bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">💬 واتساب</a> ':''}<button ${__on('click', () => { closeOwnerDetail(); editOwner((o.id)) })} class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/30">✏️ تعديل</button></div>`;
    h+='</div>';
    h+='<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الموبايل</div><div class="font-mono text-sm">'+esc(o.phone||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الإيميل</div><div class="text-sm">'+esc(o.email||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">الجنسية</div><div class="text-sm">'+(o.nationality||'—')+'</div></div>';
    h+='<div class="card p-3 rounded-lg"><div class="text-[10px] text-slate-500">عدد العقارات</div><div class="text-sm font-bold text-crm-primary">'+(o.listings_count||0)+'</div></div>';
    h+='</div>';
    h+='<div class="mb-5"><div class="font-bold text-crm-primary mb-2">🏠 عقاراته ('+props.length+')</div>';
    h+= props.length ? '<div class="space-y-1">'+props.map(function(pr){ return '<div class="card p-2 rounded flex justify-between text-xs"><span>'+esc(pr.title||'عقار')+'</span><span class="text-slate-400">'+(pr.price?Number(pr.price).toLocaleString():'')+' '+(pr.currency||'')+' · '+(pr.city||'')+' · '+(pr.status||'')+'</span></div>'; }).join('')+'</div>' : '<div class="text-xs text-slate-500">لا توجد عقارات</div>';
    h+='</div>';
    h+='<div class="mb-5"><div class="font-bold text-crm-primary mb-2">💼 معاملاته ('+txns.length+')</div>';
    h+= txns.length ? '<div class="space-y-1">'+txns.map(function(x){ return '<div class="card p-2 rounded flex justify-between text-xs"><span>'+(x.created_at?fmtDate(x.created_at):'')+'</span><span class="text-slate-400">'+(x.amount?Number(x.amount).toLocaleString():(x.deal_value?Number(x.deal_value).toLocaleString():''))+' '+(x.currency||'')+' · '+(x.status||'')+'</span></div>'; }).join('')+'</div>' : '<div class="text-xs text-slate-500">لا توجد معاملات</div>';
    h+='</div>';
    h+=`<div><div class="font-bold text-crm-primary mb-2">📝 ملاحظات</div><textarea id="od-notes" rows="3" class="w-full bg-crm-bg border border-slate-700/40 rounded-lg px-3 py-2 text-slate-200 text-sm">${esc(o.notes||'')}</textarea><button ${__on('click', () => { saveOwnerNotes((o.id)) })} class="mt-2 bg-crm-primary/10 border border-crm-primary/30 text-crm-primary px-3 py-1.5 rounded-lg text-sm">حفظ الملاحظات</button></div>`;
    $('#od-body').innerHTML=h;
  }catch(e){ $('#od-body').innerHTML='<div class="p-10 text-center text-crm-danger">'+esc(e.message)+'</div>'; }
}
function closeOwnerDetail(){ var ov=$('#owner-detail'); if(ov) ov.classList.add('hidden'); }
async function saveOwnerNotes(id){ try{ var el=$('#od-notes'); await api('/api/owners/'+id,{method:'PATCH',body:{notes:el?el.value:''}}); toast('تم حفظ الملاحظات ✅'); }catch(e){ toast(e.message,'error'); } }
// ===== end OWNERS PRO =====

let _editOwnerId = null;
// ===== OWNERS: view toggle + kanban + advanced filters (leads-parity) =====
window.ownersViewMode = 'table';
window._ownFilters = { listings:'', dateFrom:'', dateTo:'' };
function setOwnersView(mode){
  window.ownersViewMode = mode;
  var t=document.getElementById('owners-view-table-btn'), k=document.getElementById('owners-view-kanban-btn');
  if(t) t.classList.toggle('active', mode==='table');
  if(k) k.classList.toggle('active', mode==='kanban');
  var tw=document.getElementById('owners-table-wrap'), kw=document.getElementById('owners-kanban-wrap'), pg=document.getElementById('own-pager');
  if(tw) tw.classList.toggle('hidden', mode!=='table');
  if(kw) kw.classList.toggle('hidden', mode!=='kanban');
  if(pg) pg.style.display = mode==='table' ? '' : 'none';
  renderOwnersCurrent();
}
function renderOwnersCurrent(){ if(window.ownersViewMode==='kanban') renderOwnersKanban(); else renderOwnersTable(); }
function _ownersVisible(){
  var arr=(ownersData||[]).slice(); var f=window._ownFilters||{};
  if(f.listings==='has') arr=arr.filter(function(o){return (o.listings_count||0)>0;});
  else if(f.listings==='none') arr=arr.filter(function(o){return !(o.listings_count||0);});
  if(f.dateFrom){ var df=new Date(f.dateFrom); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)>=df;}); }
  if(f.dateTo){ var dt=new Date(f.dateTo); dt.setHours(23,59,59,999); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)<=dt;}); }
  return arr;
}
function ownersApplyClient(){
  window._ownFilters={ listings:(document.getElementById('own-filter-listings')||{}).value||'', dateFrom:(document.getElementById('own-filter-date-from')||{}).value||'', dateTo:(document.getElementById('own-filter-date-to')||{}).value||'' };
  renderOwnersCurrent();
}
function toggleOwnersAdvanced(){ var p=document.getElementById('owners-advanced-filters'); if(p) p.classList.toggle('hidden'); }
function clearOwnersAdvanced(){
  ['own-filter-listings','own-filter-date-from','own-filter-date-to','own-filter-type','own-agent-filter'].forEach(function(id){ var el=document.getElementById(id); if(el) el.value=''; });
  window._ownFilters={ listings:'', dateFrom:'', dateTo:'' };
  ownersState.type=''; ownersState.agent=''; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ el.classList.toggle('active',(el.dataset.t||'')===''); });
  loadOwners();
}
function renderOwnersKanban(){
  var wrap=document.getElementById('owners-kanban'); if(!wrap) return;
  var data=_ownersVisible(); var groups={}, order=[];
  data.forEach(function(o){ var key=o.agent_id||'__none__'; if(!groups[key]){ groups[key]=[]; order.push(key); } groups[key].push(o); });
  if(!order.length){ wrap.innerHTML='<div class="kanban-empty" style="padding:var(--space-6);">لا يوجد ملاك</div>'; wrap.style.gridTemplateColumns='1fr'; return; }
  wrap.style.gridTemplateColumns='repeat('+order.length+', minmax(260px, 1fr))';
  wrap.innerHTML=order.map(function(key){
    var items=groups[key]; var title=key==='__none__'?'غير مُسند':empName(key);
    var cards=items.map(function(o){
      var badge=o.type==='company'?'🏢 شركة':'👤 فرد';
      return `<div class="kanban-card" ${__on('click', () => { openOwnerDetail((o.id)) })}><div style="display:flex;align-items:flex-start;justify-content:space-between;gap:var(--space-2);margin-bottom:var(--space-2);"><div style="flex:1;min-width:0;"><div style="font-weight:var(--fw-semibold);color:var(--color-text);font-size:var(--fs-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(o.name||'—')}</div>${o.email?'<div style="font-size:10px;color:var(--color-text-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">'+esc(o.email)+'</div>':''}</div><div style="flex-shrink:0;padding:2px 8px;border-radius:var(--radius-full);background:rgba(37,99,235,.1);color:var(--color-primary);font-size:11px;font-weight:var(--fw-bold);">${o.listings_count||0}</div></div>${o.phone?'<div style="font-family:var(--font-mono);font-size:var(--fs-xs);color:var(--color-text-muted);margin-bottom:var(--space-2);">'+esc(o.phone)+'</div>':''}<div style="font-size:11px;color:var(--color-text-muted);">${badge}</div></div>`;
    }).join('')||'<div class="kanban-empty">لا يوجد ملاك</div>';
    return '<div class="kanban-column"><div class="kanban-column-header"><div class="kanban-column-title"><span style="width:8px;height:8px;background:var(--color-primary);border-radius:50%;"></span><span>'+esc(title)+'</span></div><span class="kanban-column-count">'+items.length+'</span></div><div class="kanban-column-body scrollbar-thin">'+cards+'</div></div>';
  }).join('');
}
async function ownersBulkType(){
  var sel=document.getElementById('owners-bulk-type'); if(!sel||!sel.value){ toast('اختر النوع','error'); return; }
  if(!selectedOwnerIds.size){ toast('لم تحدد أي مالك','error'); return; }
  var t=sel.value, ok=0;
  for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'PATCH',body:{type:t}}); ok++; }catch(e){} }
  toast('تم تحديث '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners();
}
async function ownersBulkAssign(){
  var sel=document.getElementById('owners-bulk-emp'); if(!sel||!sel.value){ toast('اختر موظف','error'); return; }
  if(!selectedOwnerIds.size){ toast('لم تحدد أي مالك','error'); return; }
  var aid=sel.value, ok=0;
  for(const id of Array.from(selectedOwnerIds)){ try{ await api('/api/owners/'+id,{method:'PATCH',body:{agent_id:aid}}); ok++; }catch(e){} }
  toast('تم إسناد '+ok+' مالك'); selectedOwnerIds.clear(); loadOwners();
}
function showOwnerModal() {
  _editOwnerId = null;
  $('#owner-form').reset();
  const h = document.querySelector('#owner-modal h3'); if (h) h.textContent = 'مالك جديد';
  $('#owner-modal').classList.remove('hidden');
}
function hideOwnerModal() { _editOwnerId = null; $('#owner-modal').classList.add('hidden'); }
function editOwner(id) {
  const o = (window._ownersCache || []).find(x => String(x.id) === String(id));
  if (!o) { toast('تعذّر تحميل بيانات المالك', 'error'); return; }
  _editOwnerId = id;
  const h = document.querySelector('#owner-modal h3'); if (h) h.textContent = 'تعديل المالك';
  $('#ow-name').value = o.name || '';
  $('#ow-phone').value = o.phone || '';
  $('#ow-email').value = o.email || '';
  $('#ow-type').value = o.type || 'individual';
  $('#ow-company').value = o.company_name || '';
  $('#ow-notes').value = o.notes || '';
  $('#owner-modal').classList.remove('hidden');
}

function showOwnerImportModal() { $('#owner-import-modal').classList.remove('hidden'); $('#owner-import-result').classList.add('hidden'); $('#owner-import-file').value = ''; }
function hideOwnerImportModal() { $('#owner-import-modal').classList.add('hidden'); }

function showLeadImportModal() { $('#lead-import-modal').classList.remove('hidden'); $('#lead-import-result').classList.add('hidden'); $('#lead-import-file').value = ''; }
function hideLeadImportModal() { $('#lead-import-modal').classList.add('hidden'); }

async function uploadLeadExcel() {
  const fileInput = $('#lead-import-file');
  if (!fileInput.files.length) { toast('اختر ملف Excel أولاً', 'error'); return; }
  const file = fileInput.files[0];
  if (!file.name.match(/\.xlsx?$/i)) { toast('لازم يكون ملف Excel (.xlsx)', 'error'); return; }

  const btn = $('#lead-import-btn');
  btn.disabled = true; btn.textContent = '⏳ جاري الاستيراد...';
  const resultDiv = $('#lead-import-result');

  try {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/leads/import', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + accessToken },
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'خطأ في الاستيراد');

    let html = `<div class="text-crm-primary font-bold mb-1">✅ ${esc(data.message)}</div>`;
    html += `<div>تم إضافة: <span class="text-crm-primary font-bold">${data.data?.created || 0}</span> ليد</div>`;
    if (data.data?.duplicates) html += `<div>مكرر: <span class="text-amber-400">${data.data.duplicates}</span></div>`;
    if (data.data?.skipped) html += `<div>تم تخطي: <span class="text-slate-400">${data.data.skipped}</span> صف فاضي</div>`;
    if (data.data?.errors?.length) {
      html += `<div class="text-crm-danger mt-1">أخطاء:</div>`;
      data.data.errors.forEach(e => { html += `<div class="text-crm-danger text-[10px]">• ${e}</div>`; });
    }
    resultDiv.innerHTML = html;
    resultDiv.classList.remove('hidden');
    toast(`✅ تم استيراد ${data.data?.created || 0} ليد`);
    loadLeads();
  } catch (err) {
    resultDiv.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
    resultDiv.classList.remove('hidden');
    toast(err.message, 'error');
  } finally {
    btn.disabled = false; btn.textContent = '📤 استيراد';
  }
}

async function uploadOwnerExcel() {
  const fileInput = $('#owner-import-file');
  if (!fileInput.files.length) { toast('اختر ملف Excel أولاً', 'error'); return; }
  const file = fileInput.files[0];
  if (!file.name.match(/\.xlsx?$/i)) { toast('لازم يكون ملف Excel (.xlsx)', 'error'); return; }

  const btn = $('#owner-import-btn');
  btn.disabled = true; btn.textContent = '⏳ جاري الاستيراد...';
  const resultDiv = $('#owner-import-result');

  try {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/owners/import', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + accessToken },
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'خطأ في الاستيراد');

    let html = `<div class="text-emerald-400 font-bold mb-1">✅ ${esc(data.message)}</div>`;
    html += `<div>تم إضافة: <span class="text-emerald-400 font-bold">${data.data?.created || 0}</span></div>`;
    if (data.data?.skipped) html += `<div>تم تخطي: <span class="text-amber-400">${data.data.skipped}</span> صف فاضي</div>`;
    if (data.data?.errors?.length) {
      html += `<div class="text-crm-danger mt-1">أخطاء:</div>`;
      data.data.errors.forEach(e => { html += `<div class="text-crm-danger text-[10px]">• ${e}</div>`; });
    }
    resultDiv.innerHTML = html;
    resultDiv.classList.remove('hidden');
    toast(`✅ تم استيراد ${data.data?.created || 0} مالك`);
    loadOwners();
  } catch (err) {
    resultDiv.innerHTML = `<div class="text-crm-danger">❌ ${esc(err.message)}</div>`;
    resultDiv.classList.remove('hidden');
    toast(err.message, 'error');
  } finally {
    btn.disabled = false; btn.textContent = '📥 استيراد';
  }
}

$('#owner-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const ownerPayload = {
      name: $('#ow-name').value.trim(),
      phone: $('#ow-phone').value.trim(),
      email: $('#ow-email').value.trim(),
      type: $('#ow-type').value,
      company_name: $('#ow-company').value.trim(),
      notes: $('#ow-notes').value.trim(),
    };
    if (_editOwnerId) {
      await api('/api/owners/' + _editOwnerId, { method: 'PATCH', body: ownerPayload });
      toast('✅ تم تعديل المالك');
    } else {
      await api('/api/owners', { method: 'POST', body: ownerPayload });
      toast('✅ تم إضافة المالك');
    }
    hideOwnerModal(); $('#owner-form').reset(); loadOwners();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// OFF-PLAN PROJECTS
// ============================================================
async function loadDevelopers() {
  const c = document.getElementById('developers-list');
  c.innerHTML = '<div class="col-span-full text-center text-slate-500/40 py-8">جاري التحميل…</div>';
  try {
    const data = await api('/api/developers');
    window._devCache = data.developers || [];
    renderDevelopers();
  } catch (err) { c.innerHTML = `<div class="col-span-full text-center text-crm-danger">${esc(err.message)}</div>`; }
}

// ═══════════════════════════════════════════════════════════════
//  رسم مُرقَّم — الصفحة الحالية بس
// ═══════════════════════════════════════════════════════════════
//
// ⚠️ **المشكلة اللي الدالة دي اتعملت لها، بالأرقام:**
//
// `static/js/pagination.js` كان بيرقّم بطريقة «ارسم الكل وبعدين
// اخفي». يعني الرسم بيبني كروت **كل** السجلات، والمرقّم بيصحى
// بعدها ويحط `display:none` على اللي بعد الـ٢٠.
//
// على السيرفر كان فيه **١,٠١٥ مشروع** و**٣٩١ مطوّر**. المشاريع
// وحدها = ~١٥ ألف عنصر DOM بيتبنوا في لحظة واحدة عشان يتعرض ٢٠.
// القياس: `TBT = 3,370ms` والنتيجة ٤٩ من ١٠٠ — أسوأ شاشة في النظام.
//
// الدالة دي بترسم **الشريحة المطلوبة بس**. الفرق مش تحسين، ده
// اختلاف في الترتيب: ٢٠ كارت مهما كان حجم البيانات.
//
// الحاوية بتتعلّم بـ`data-paged` عشان `pagination.js` مايتدخّلش
// ويحط مرقّم تاني فوق ده.
function renderPaged(container, items, cardFn, emptyHtml, pageSize) {
  const c = (typeof container === 'string') ? document.getElementById(container) : container;
  if (!c) return;
  c.setAttribute('data-paged', '1');
  const SIZE = pageSize || 20;

  if (!items.length) {
    c.innerHTML = emptyHtml || '<div class="col-span-full text-center text-slate-500/40 py-8">لا توجد نتائج</div>';
    _pagedBar(c, 0, 1, SIZE, null);
    return;
  }
  const pages = Math.ceil(items.length / SIZE);
  // الصفحة المحفوظة ممكن تبقى بره النطاق بعد فلترة — بنردّها للأخيرة
  let cur = Math.min(Math.max(c._pgPage || 1, 1), pages);
  c._pgPage = cur;

  // ⚠️ `fromClick` مش تفصيلة. `scrollIntoView` لازم تجري **بس** لما
  // المستخدم يدوس رقم صفحة. لو جرت في أول رسمة كمان، فتح الشاشة كان
  // هيزقّ الصفحة لمكان تاني من غير ما حد يطلب — والمستخدم بيقرا ده
  // على إنه عطل مش ميزة.
  const draw = (p, fromClick) => {
    cur = Math.min(Math.max(p, 1), pages);
    c._pgPage = cur;
    c.innerHTML = items.slice((cur - 1) * SIZE, cur * SIZE).map(cardFn).join('');
    _pagedBar(c, items.length, cur, SIZE, (n) => draw(n, true));
    if (fromClick) { try { c.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {} }
  };
  draw(cur, false);
}

// شريط الأرقام. بيستخدم نفس كلاسات `pagination.js` (`rd-pager`) عشان
// الشكل يفضل واحد في كل الشاشات — الستايل متحقون من هناك.
function _pagedBar(c, total, cur, size, onGo) {
  let bar = c.nextElementSibling;
  if (!bar || !bar.classList || !bar.classList.contains('rd-pager')) {
    bar = document.createElement('div');
    bar.className = 'rd-pager';
    c.parentNode.insertBefore(bar, c.nextSibling);
  }
  const pages = Math.ceil(total / size);
  if (pages <= 1) { bar.style.display = 'none'; bar.innerHTML = ''; return; }
  bar.style.display = '';
  bar.innerHTML = '';
  const btn = (label, page, o) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'rd-pg-btn' + (o && o.active ? ' active' : '');
    b.textContent = label;
    if (o && o.disabled) b.disabled = true;
    else b.addEventListener('click', () => onGo(page));
    bar.appendChild(b);
  };
  btn('‹', cur - 1, { disabled: cur <= 1 });
  const win = [];
  [1, 2, cur - 1, cur, cur + 1, pages - 1, pages].forEach(p => {
    if (p >= 1 && p <= pages && win.indexOf(p) === -1) win.push(p);
  });
  win.sort((a, b) => a - b);
  let last = 0;
  win.forEach(p => {
    if (last && p - last > 1) {
      const e = document.createElement('span');
      e.className = 'rd-pg-ell'; e.textContent = '…'; bar.appendChild(e);
    }
    btn(String(p), p, { active: p === cur });
    last = p;
  });
  btn('›', cur + 1, { disabled: cur >= pages });
}

function renderDevelopers() {
  const c = document.getElementById('developers-list');
  const term = (document.getElementById('dev-search')?.value || '').trim().toLowerCase();
  const list = (window._devCache || []).filter(d => !term || (d.name || '').toLowerCase().includes(term));
  // البحث بيرجّعنا للصفحة الأولى — غير كده اللي بيدوّر بيلاقي
  // نتيجة فاضية وهو واقف على صفحة ٧ من نتيجة فيها صفحتين.
  if (c) c._pgPage = 1;
  renderPaged(c, list, d => {
    const nm = (d.name || '').replace(/'/g, "\\'");
    return `
    <div class="card rounded-xl p-4 flex flex-col" style="cursor:pointer;content-visibility:auto;contain-intrinsic-size:auto 250px" ${__on('click', () => { viewDeveloperProjects((nm)) })}>
      <div style="height:64px;display:flex;align-items:center;justify-content:center;background:#fff;border-radius:8px;margin-bottom:10px;padding:6px">
        ${d.logo_url ? `<img loading="lazy" decoding="async" src="${esc(d.logo_url)}" alt="شعار ${esc(d.name)}" style="max-height:52px;max-width:100%;object-fit:contain" ${__on('error', function (event) { this.style.display='none' })}/>` : `<span style="color:#888">${esc(d.name)}</span>`}
      </div>
      <div class="font-bold text-slate-200 text-center">${esc(d.name)}</div>
      <div class="text-xs text-slate-500 mt-2 space-y-1">
        ${d.phone ? `<div>📞 <span dir="ltr">${esc(d.phone)}</span></div>` : ''}
        ${d.email ? `<div>✉️ <span dir="ltr">${esc(d.email)}</span></div>` : ''}
        ${d.website ? `<div>🌐 <a href="${d.website}" target="_blank" ${__on('click', (event) => { event.stopPropagation() })} class="text-crm-primary hover:underline">الموقع</a></div>` : ''}
      </div>
      ${_devCommissionHtml(d)}
      <button ${__on('click', (event) => { event.stopPropagation();viewDeveloperProjects((nm)) })} class="btn btn-secondary btn-sm mt-3">🏗️ مشاريعه</button>
    </div>`;
  }, term
    ? '<div class="col-span-full text-center text-slate-500/40 py-8">لا يوجد مطوّرين بهذا الاسم</div>'
    // نسخة جديدة مافيهاش مطورين لسه — «بهذا الاسم» من غير بحث كانت بتلخبط
    : '<div class="col-span-full text-center text-slate-500 py-10">لسه مفيش مطوّرين مضافين. المطوّرين بيتضافوا تلقائيًا مع مشاريع الأوف بلان، أو من زرار الإضافة.</div>');
}

// نسبة العمولة المتفق عليها مع المطوّر — الأدمن/المدير بس يقدروا
// يعدّلوها (نفس تقييد السيرفر في set_developer_commission_rate).
function _devCommissionHtml(d) {
  const canEdit = ['admin', 'manager'].includes(typeof currentRole === 'function' ? currentRole() : '');
  const rate = d.default_commission_rate;
  if (!canEdit) {
    return rate != null ? `<div class="text-xs mt-2" style="color:var(--color-primary);">💰 عمولة متفق عليها: ${rate}%</div>` : '';
  }
  return `<div class="flex items-center gap-1 mt-2" ${__on('click', (event) => { event.stopPropagation() })}>
    <span class="text-xs" style="color:var(--color-text-muted);">💰 عمولة:</span>
    <input type="number" min="0" max="100" step="0.1" value="${rate != null ? rate : ''}" placeholder="—"
           style="width:60px;padding:2px 4px;border-radius:6px;background:var(--color-surface);border:1px solid var(--color-divider);color:var(--color-text);font-size:12px;"
           ${__on('change', (event) => { setDevCommissionRate((d.id), (event.target.value)) })}/>
    <span class="text-xs" style="color:var(--color-text-muted);">%</span>
  </div>`;
}
async function setDevCommissionRate(devId, value) {
  const rate = parseFloat(value);
  if (isNaN(rate) || rate < 0 || rate > 100) { toast('النسبة لازم تكون رقم بين 0 و100', 'error'); return; }
  try {
    await api('/api/developers/' + devId + '/commission-rate', { method: 'PATCH', body: { rate } });
    const d = (window._devCache || []).find(x => x.id === devId);
    if (d) d.default_commission_rate = rate;
    toast('✅ اتحفظت النسبة');
  } catch (e) { toast(e.message || 'حصل خطأ', 'error'); }
}

function viewDeveloperProjects(name) {
  navigate('offplan');
  let tries = 0;
  const t = setInterval(() => {
    const sel = document.getElementById('offplan-dev-filter');
    if (sel && sel.options.length > 1) {
      const opt = [...sel.options].find(o => o.value === name);
      sel.value = opt ? name : '';
      if (typeof renderOffplanCards === 'function') renderOffplanCards();
      clearInterval(t);
    }
    if (++tries > 40) clearInterval(t);
  }, 150);
}

// ⚠️ **الصور هنا لازم تفضل `loading="lazy"` — متشيلهاش.**
//
// الدالة دي بتبني كروت **كل** المشاريع مرة واحدة، و`static/js/pagination.js`
// بيخفي اللي بعد الـ٢٠ بـ`display:none` **بعد** ما الـHTML يتحقن.
// و`display:none` مابيلغيش تحميل صورة بدأ فعلاً — فالمتصفح كان بيحمّل
// كل الصور الخارجية عشان يعرض ٢٠ كارت.
//
// النتيجة المقاسة (Lighthouse على الشاشة دي): `LCP = 112.4 ثانية`
// و`TBT = 3,330 مللي` والنتيجة ٣٥ من ١٠٠ — أسوأ شاشة في النظام كله.
//
// الصورة الكسلانة جوّه عنصر مخفي **مابتتحمّلش خالص** — ده صلّح الـLCP
// (١١٢ ثانية → ٢.٣). لكن الـTBT فضل زي ما هو، لأنه من بناء الـDOM مش
// من الصور. عشان كده الرسم بقى بيعدّي على `renderPaged` اللي بيرسم
// الصفحة المطلوبة بس. الاتنين لازمين: الكسل للشبكة والترقيم للمعالج.
function renderOffplanCards() {
  const container = $('#offplan-list');
  const projects = window._offplanCache || [];
  const dev = document.getElementById('offplan-dev-filter')?.value || '';
  const statusLabels = { upcoming: 'قادم', active: 'نشط', sold_out: 'نفد', handed_over: 'تم التسليم' };
  const statusColors = { upcoming: 'crm-secondary', active: 'crm-success', sold_out: 'crm-danger', handed_over: 'sky-400' };
  const items = projects.map((p, i) => ({ p, i })).filter(x => !dev || x.p.developer === dev);
  // تغيير فلتر المطوّر بيرجّعنا لأول صفحة — نفس منطق البحث في المطورين.
  if (container) container._pgPage = 1;
  renderPaged(container, items, ({ p, i }) => `
      <div class="card rounded-xl p-5" style="cursor:pointer" ${__on('click', () => { openOffplanDetail((i)) })}>
        ${(p.images && p.images.length) ? `<img loading="lazy" decoding="async" src="${p.images[0]}" alt="" style="width:100%;height:140px;object-fit:cover;border-radius:10px;margin-bottom:10px" />` : ''}
        <div class="flex items-center justify-between mb-3">
          <h3 class="font-bold text-slate-200">${esc(p.name)}</h3>
          <span class="chip bg-${statusColors[p.status]||'sky-500'}/12 text-${statusColors[p.status]||'sky-500'} border border-${statusColors[p.status]||'sky-500'}/25">${statusLabels[p.status]||p.status}</span>
        </div>
        <div class="text-xs text-slate-500 space-y-1">
          <div>🏗️ ${p.developer || '—'}</div>
          <div>📍 ${p.location || '—'}</div>
          <div>🏢 ${p.total_units || 0} وحدة — ${p.sold_units || 0} مباعة</div>
          ${p.handover_date ? `<div>📅 تسليم: ${p.handover_date}</div>` : ''}
          ${p.price_from ? `<div>💰 ${p.price_to ? ('من ' + Number(p.price_from).toLocaleString() + ' إلى ' + Number(p.price_to).toLocaleString()) : ('تبدأ من ' + Number(p.price_from).toLocaleString())} AED</div>` : ''}
        </div>
        <div class="flex gap-2 mt-3">
          <button ${__on('click', (event) => { event.stopPropagation();editOffplan((i)) })} class="btn btn-secondary btn-sm">✏️ تعديل</button>
          <button ${__on('click', (event) => { event.stopPropagation();openOffplanDetail((i)) })} class="btn btn-ghost btn-sm">👁️ التفاصيل</button>
        </div>
      </div>`, '<div class="col-span-full text-center text-slate-500/40 py-8">لا توجد مشاريع لهذا المطوّر</div>');
}

// ===== Off-plan (BeHomes-style) =====
async function fetchOffplanList(){
  if(window._offplanListRequest)return window._offplanListRequest;
  if(window._offplanListResponse && Date.now()-(window._offplanListFetchedAt||0)<30000)return window._offplanListResponse;
  window._offplanListRequest=api('/api/offplan').then(data=>{
    window._offplanListResponse=data;window._offplanListFetchedAt=Date.now();return data;
  }).finally(()=>{window._offplanListRequest=null;});
  return window._offplanListRequest;
}
async function completeOffplanProject(project){
  if(!project._list_summary)return project;
  window._offplanDetailRequests=window._offplanDetailRequests||new Map();
  let pending=window._offplanDetailRequests.get(project.id);
  if(!pending){
    pending=api('/api/offplan/'+encodeURIComponent(project.id)).then(data=>{
      if(!data.project || String(data.project.id)!==String(project.id))throw new Error('تعذر تحميل تفاصيل المشروع');
      return {...data.project,_list_summary:false};
    }).finally(()=>window._offplanDetailRequests.delete(project.id));
    window._offplanDetailRequests.set(project.id,pending);
  }
  Object.assign(project,await pending);return project;
}
function bhQuarter(d){ if(!d) return '—'; const dt=new Date(d); if(isNaN(dt)) return d; return 'Q'+(Math.floor(dt.getMonth()/3)+1)+' '+dt.getFullYear(); }
function bhImgs(p){ let a=p.images; if(typeof a==='string'){try{a=JSON.parse(a)}catch(e){a=[]}} return Array.isArray(a)?a.filter(Boolean):[]; }
function bhArr(v){ if(typeof v==='string'){try{v=JSON.parse(v)}catch(e){return []}} return Array.isArray(v)?v:[]; }
const BH_STATUS={upcoming:'قادم',active:'نشط',sold_out:'نفد',handed_over:'تم التسليم'};

async function loadOffplan(){
  closeOffplanDetail();
  const container = $('#offplan-list');
  container.innerHTML = '<div class="bh-empty">جاري التحميل…</div>';
  try{
    const data = await fetchOffplanList();
    const projects = data.projects || [];
    window._offplanCache = projects;
    bhFillFilters(projects);
    bhFilter();
  }catch(err){ container.innerHTML = `<div class="bh-empty">${esc(err.message)}</div>`; }
}

function bhFillFilters(projects){
  const cs=$('#bh-f-city'), ds=$('#bh-f-dev');
  if(cs){ const cities=[...new Set(projects.map(p=>p.city).filter(Boolean))].sort();
    cs.innerHTML='<option value="">كل المدن</option>'+cities.map(c=>`<option value="${c}">${c}</option>`).join(''); }
  if(ds){ const devs=[...new Set(projects.map(p=>p.developer).filter(Boolean))].sort();
    ds.innerHTML='<option value="">كل المطورين</option>'+devs.map(d=>`<option value="${d}">${d}</option>`).join(''); }
}

function bhFilter(){
  const all=window._offplanCache||[];
  const g=id=>{const e=$('#'+id);return e?e.value:'';};
  const q=(g('bh-q')||'').trim().toLowerCase();
  const city=g('bh-f-city'), dev=g('bh-f-dev'), st=g('bh-f-status'), pr=g('bh-f-price');
  let lo=0,hi=Infinity; if(pr){const a=pr.split('-');lo=+a[0];hi=+a[1];}
  const shown=all.filter(p=>{
    if(q && !(`${esc(p.name||'')} ${p.developer||''} ${p.location||''} ${p.city||''}`).toLowerCase().includes(q)) return false;
    if(city && p.city!==city) return false;
    if(dev && p.developer!==dev) return false;
    if(st && p.status!==st) return false;
    if(pr){const v=Number(p.price_from||0); if(v<lo||v>hi) return false;}
    return true;
  });
  window._offplanShown=shown;
  const container = $('#offplan-list');
  if (container) container._pgPage = 1;
  bhRenderCards(shown);
}

function bhRenderCards(projects){
  const container = $('#offplan-list');
  const total = (window._offplanCache||[]).length;
  if($('#bh-count')) $('#bh-count').textContent = total + ' مشروع';
  if($('#bh-results')) $('#bh-results').textContent = 'عدد النتائج: ' + projects.length;
  // Render only the visible page; hiding thousands of already-created cards still blocks input.
  renderPaged(container, projects.map((p,idx)=>({p,idx})), ({p,idx})=>{
    const imgs=bhImgs(p); const img=imgs[0]||'';
    return `<div class="bh-card" data-i="${idx}">
      <div class="bh-media">
        ${img?`<img loading="lazy" decoding="async" src="${img}" alt="" ${__on('error', function (event) { this.style.display='none' })}>`:''}
        <span class="bh-ribbon">${BH_STATUS[p.status]||'مشروع'}</span>
        <div class="bh-acts"><span class="bh-act">＋</span><span class="bh-act">♡</span><span class="bh-act">↗</span></div>
        ${p.handover_date?`<span class="bh-handover">${bhQuarter(p.handover_date)}</span>`:''}
      </div>
      <div class="bh-body">
        <div class="bh-title">${esc(p.name||'—')}</div>
        <div class="bh-loc"><span class="ic">📍</span> ${p.location||p.city||'—'}${p.developer?' · '+p.developer:''}</div>
        <div class="bh-price">${p.price_from?'من '+Number(p.price_from).toLocaleString()+' <small>AED</small>':'السعر عند الطلب'}</div>
      </div>
    </div>`;
  }, '<div class="bh-empty">🏗️ لا توجد مشاريع مطابقة</div>');
  container.onclick=function(e){ const c=e.target.closest('.bh-card'); if(c) openOffplanByIndex(+c.dataset.i); };
}

let _bhGal=[], _bhGalIdx=0;
function openOffplanByIndex(i){ const p=(window._offplanShown||window._offplanCache||[])[i]; if(p) bhShowDetail(p); }
function openOffplanDetail(id){ const p=(window._offplanCache||[]).find(x=>String(x.id)===String(id)); if(p) bhShowDetail(p); }
let _bhDetailMap = null;
function bhScrollSec(id){
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  document.querySelectorAll('#bh-detail .bh-dtab').forEach(t => t.classList.toggle('active', t.dataset.sec === id));
  if (id === 'bhsec-map' && _bhDetailMap) setTimeout(() => _bhDetailMap.invalidateSize(), 250);
}
async function bhInitDetailMap(p){
  await ensureLib('leaflet');   // Leaflet مابقاش متحمّل مقدماً
  const el = document.getElementById('bh-detail-map');
  if (!el) return;
  const lat = parseFloat(p.lat), lng = parseFloat(p.lng);
  if (_bhDetailMap) { try { _bhDetailMap.remove(); } catch(e){} _bhDetailMap = null; }
  if (isNaN(lat) || isNaN(lng)) {
    el.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--color-text-dim);font-size:13px;text-align:center;padding:16px">لا توجد إحداثيات (lat/lng) لهذا المشروع — تقدر تضيفها من زر التعديل</div>';
    return;
  }
  _bhDetailMap = L.map(el, { scrollWheelZoom: false }).setView([lat, lng], 14);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(_bhDetailMap);
  L.marker([lat, lng]).addTo(_bhDetailMap).bindPopup('<b>' + esc(p.name || 'المشروع') + '</b>' + (p.location ? '<br>' + esc(p.location) : '')).openPopup();
  setTimeout(() => _bhDetailMap.invalidateSize(), 250);
}
async function bhShowDetail(p){
  try{p=await completeOffplanProject(p);}catch(error){toast(error.message,'error');return;}
  _bhGal = bhImgs(p); _bhGalIdx = 0;
  const amen = bhArr(p.amenities);
  const rows = [
    ['سعر', p.price_from ? `من ${Number(p.price_from).toLocaleString()}${p.price_to ? ' إلى ' + Number(p.price_to).toLocaleString() : ''} <small>AED</small>` : 'عند الطلب'],
    ['مطوّر', p.developer || '—'],
    ['تاريخ التسليم', bhQuarter(p.handover_date)],
    ['موقع', `${p.location || '—'}${p.city ? ` <small>(${p.city})</small>` : ''}`],
    ['عدد الوحدات', `${p.total_units || 0} <small>(${p.sold_units || 0} مباعة)</small>`],
    ['الحالة', BH_STATUS[p.status] || p.status || '—'],
    ['ID', p.id]
  ];
  const thumbs = _bhGal.map((g, i) => `<img loading="lazy" decoding="async" src="${g}" alt="مخطط أو صورة ${i + 1}" class="${i === 0 ? 'active' : ''}" ${__on('click', () => { bhGalSet((i)) })} ${__on('error', function (event) { this.style.opacity=.4 })}>`).join('');
  const amenHtml = amen.length ? amen.map(a => `<div class="bh-amen-item"><span class="ai">✓</span>${a}</div>`).join('') : '<div class="bh-amen-item"><span class="ai">ℹ️</span>لا توجد سمات مضافة</div>';
  const brochure = p.brochure_url ? `<a href="${p.brochure_url}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm">📄 تحميل البروشور</a>` : '<div class="bh-about">لا يوجد بروشور مرفوع.</div>';
  const planImgs = _bhGal.length ? `<div style="display:flex;gap:10px;flex-wrap:wrap">${_bhGal.map(g => `<img loading="lazy" decoding="async" src="${g}" alt="" style="width:220px;height:150px;object-fit:cover;border-radius:10px;border:1px solid var(--color-border)" ${__on('error', function (event) { this.style.display='none' })}>`).join('')}</div>` : '<div class="bh-about">لا توجد مخططات/صور مرفوعة.</div>';
  $('#bh-detail').innerHTML = `
    <div class="bh-dtop">
      <div style="display:flex;gap:14px;align-items:flex-start">
        <div class="bh-back" ${__on('click', () => { closeOffplanDetail() })}>‹</div>
        <div><div class="bh-dtitle">${esc(p.name || '—')}</div>
          <div style="display:flex;gap:8px;margin-top:9px"><span class="bh-pill bh-pill-off">Off-plan</span><span class="bh-pill bh-pill-hot">${BH_STATUS[p.status] || 'مشروع'}</span></div>
        </div>
      </div>
      <button class="bh-add" ${__on('click', () => { editOffplan((p.id)) })}>✏️ تعديل</button>
    </div>
    <div class="bh-dtabs">
      <div class="bh-dtab active" data-sec="bhsec-info" ${__on('click', () => { bhScrollSec('bhsec-info') })}>معلومات المشروع</div>
      <div class="bh-dtab" data-sec="bhsec-about" ${__on('click', () => { bhScrollSec('bhsec-about') })}>عن</div>
      <div class="bh-dtab" data-sec="bhsec-amen" ${__on('click', () => { bhScrollSec('bhsec-amen') })}>سمات</div>
      <div class="bh-dtab" data-sec="bhsec-map" ${__on('click', () => { bhScrollSec('bhsec-map') })}>الموقع</div>
      <div class="bh-dtab" data-sec="bhsec-files" ${__on('click', () => { bhScrollSec('bhsec-files') })}>الملفات</div>
      <div class="bh-dtab" data-sec="bhsec-plans" ${__on('click', () => { bhScrollSec('bhsec-plans') })}>المخططات</div>
      <div class="bh-dtab" data-sec="bhsec-dev" ${__on('click', () => { bhScrollSec('bhsec-dev') })}>المطوّر</div>
    </div>
    <div id="bhsec-info" class="bh-dmain">
      <div>${rows.map(r => `<div class="bh-irow"><div class="k">${r[0]}</div><div class="v">${r[1]}</div></div>`).join('')}</div>
      <div>
        <div class="bh-gal">${_bhGal.length ? `<img id="bh-galmain" alt="الصورة الرئيسية للمشروع" src="${_bhGal[0]}" ${__on('error', function (event) { this.style.display='none' })}>` : ''}
          ${_bhGal.length > 1 ? `<div class="bh-gnav prev" ${__on('click', () => { bhGalStep(-1) })}>‹</div><div class="bh-gnav next" ${__on('click', () => { bhGalStep(1) })}>›</div>` : ''}
        </div>
        ${_bhGal.length ? `<div class="bh-thumbs">${thumbs}</div>` : ''}
      </div>
    </div>
    <div id="bhsec-about" class="bh-sec"><h2>عن</h2><div class="bh-about">${esc(p.description || 'لا يوجد وصف للمشروع.')}</div></div>
    <div id="bhsec-amen" class="bh-sec"><h2>سمات</h2><div class="bh-amen">${amenHtml}</div></div>
    <div id="bhsec-map" class="bh-sec"><h2>📍 موقع المشروع</h2><div id="bh-detail-map" style="height:380px;width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--color-border);background:var(--color-surface)"></div>${p.location ? `<div class="bh-about" style="margin-top:8px">📍 ${p.location}${p.city ? ' · ' + p.city : ''}</div>` : ''}</div>
    <div id="bhsec-files" class="bh-sec"><h2>الملفات</h2>${brochure}</div>
    <div id="bhsec-plans" class="bh-sec"><h2>المخططات والصور</h2>${planImgs}</div>
    <div id="bhsec-dev" class="bh-sec"><h2>المطوّر</h2><div class="bh-about">${p.developer || '—'}</div></div>`;
  $('#bh-listing').classList.add('bh-hidden');
  $('#bh-detail').classList.remove('bh-hidden');
  $('#bh-offplan').scrollIntoView({ block: 'start' });
  setTimeout(() => bhInitDetailMap(p), 80);
}
function bhGalSet(i){_bhGalIdx=i;const m=$('#bh-galmain');if(m){m.src=_bhGal[i];m.style.display='block';}document.querySelectorAll('#bh-detail .bh-thumbs img').forEach((t,k)=>t.classList.toggle('active',k===i));}
function bhGalStep(d){if(!_bhGal.length)return;bhGalSet((_bhGalIdx+d+_bhGal.length)%_bhGal.length);}
function closeOffplanDetail(){const d=$('#bh-detail');if(d)d.classList.add('bh-hidden');const l=$('#bh-listing');if(l)l.classList.remove('bh-hidden');}

function showOffplanModal() {
  const idEl=document.getElementById('op-id'); if(idEl) idEl.value=''; window._opEditImages=[]; window._opEditBrochure=null;
  const t=document.querySelector('#offplan-modal h3'); if(t) t.textContent='مشروع على الخريطة جديد';
  $('#offplan-form').reset(); $('#offplan-modal').classList.remove('hidden');
}
function hideOffplanModal() { $('#offplan-modal').classList.add('hidden'); }
async function editOffplan(key){
  // key ممكن يكون id (string) أو index (number) — ندوّر بالاتنين
  const cache = window._offplanCache || [];
  const p = cache.find(x => String(x.id) === String(key)) || cache[key];
  if(!p) return;
  try{await completeOffplanProject(p);}catch(error){toast(error.message,'error');return;}
  document.getElementById('op-id').value=p.id;
  window._opEditImages = Array.isArray(p.images)?p.images.slice():[];
  $('#op-name').value=p.name||''; $('#op-developer').value=p.developer||''; $('#op-location').value=p.location||'';
  $('#op-units').value=p.total_units||''; $('#op-handover').value=p.handover_date||'';
  $('#op-price-from').value=p.price_from||''; $('#op-price-to').value=p.price_to||'';
  $('#op-status').value=p.status||'upcoming'; $('#op-desc').value=p.description||'';
  window._opEditBrochure = p.brochure_url || null;
  if($('#op-city')) $('#op-city').value=p.city||'';
  if($('#op-sold')) $('#op-sold').value=p.sold_units||'';
  if($('#op-coords')) $('#op-coords').value=(p.lat&&p.lng)?(p.lat+', '+p.lng):'';
  if($('#op-amenities')) $('#op-amenities').value=(Array.isArray(p.amenities)?p.amenities.join(', '):'');
  const t=document.querySelector('#offplan-modal h3'); if(t) t.textContent='✏️ تعديل المشروع';
  $('#offplan-modal').classList.remove('hidden');
}
async function openOffplanDetail(i){
  const p=(window._offplanCache||[])[i]; if(!p) return;
  try{await completeOffplanProject(p);}catch(error){toast(error.message,'error');return;}
  const sl={upcoming:'قادم',active:'نشط',sold_out:'نفد',handed_over:'تم التسليم'};
  const imgs=(p.images&&p.images.length)?`<div style="display:flex;gap:8px;overflow-x:auto;margin-bottom:12px">${p.images.map(u=>`<img loading="lazy" decoding="async" src="${u}" alt="" style="height:160px;border-radius:10px;object-fit:cover" />`).join('')}</div>`:'';
  document.getElementById('offplan-detail-content').innerHTML=`
    <div class="flex items-center justify-between mb-3">
      <h3 class="text-xl font-bold text-crm-primary">${esc(p.name||'—')}</h3>
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden') })} class="text-slate-500 hover:text-red-400 text-2xl">✕</button>
    </div>
    ${imgs}
    <div class="space-y-2 text-sm text-slate-300">
      <div>🏗️ المطور: ${esc(p.developer||'—')}</div>
      <div>📍 الموقع: ${esc(p.location||'—')}</div>
      <div>🏢 الوحدات: ${p.total_units||0} — مباع: ${p.sold_units||0}</div>
      <div>📅 التسليم: ${p.handover_date||'—'}</div>
      <div>💰 السعر: ${p.price_from?Number(p.price_from).toLocaleString()+' إلى '+Number(p.price_to||0).toLocaleString()+' AED':'—'}</div>
      <div>🔖 الحالة: ${sl[p.status]||p.status||'—'}</div>
      ${p.description?`<div style="white-space:pre-wrap;margin-top:8px;padding-top:8px;border-top:1px solid rgba(148,163,184,.2)">${esc(p.description)}</div>`:''}
    </div>
    <div class="flex gap-2 mt-4">
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden');editOffplan((i)) })} class="btn btn-primary btn-sm">✏️ تعديل</button>
      <button ${__on('click', () => { document.getElementById('offplan-detail-modal').classList.add('hidden') })} class="btn btn-secondary btn-sm">إغلاق</button>
    </div>`;
  document.getElementById('offplan-detail-modal').classList.remove('hidden');
}
async function _opUpload(file){
  const fd=new FormData(); fd.append('file',file); fd.append('title',file.name); fd.append('entity_type','property'); fd.append('category','listings');
  const res=await fetch('/api/documents',{method:'POST',headers:{'Authorization':'Bearer '+accessToken},body:fd});
  const b=await res.json().catch(()=>({})); if(!res.ok) throw new Error(b.message||'فشل الرفع');
  const d=b.data||b; return d.file_url||d.url||(d.document&&d.document.file_url)||null;
}

$('#offplan-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    let images = Array.isArray(window._opEditImages) ? window._opEditImages.slice() : [];
    const fi = document.getElementById('op-images');
    if (fi && fi.files && fi.files.length) { for (const f of fi.files) { try { const u = await _opUpload(f); if (u) images.push(u); } catch(_e){} } }
    let brochure = window._opEditBrochure || null;
    const _opbf = document.getElementById('op-brochure');
    if (_opbf && _opbf.files && _opbf.files[0]) { try { const u = await _opUpload(_opbf.files[0]); if (u) brochure = u; } catch(_e){} }
    const _opco = _parseCoords(($('#op-coords')||{}).value||'');
    const _opAmen = ($('#op-amenities')?.value||'').split(/[\n,]+/).map(s=>s.trim()).filter(Boolean);
    const body = {
      name: $('#op-name').value.trim(),
      developer: $('#op-developer').value.trim(),
      location: $('#op-location').value.trim(),
      city: ($('#op-city')?.value||'').trim() || null,
      total_units: parseInt($('#op-units').value) || null,
      sold_units: parseInt($('#op-sold')?.value) || 0,
      handover_date: $('#op-handover').value || null,
      price_from: parseFloat($('#op-price-from').value) || null,
      price_to: parseFloat($('#op-price-to').value) || null,
      status: $('#op-status').value,
      description: $('#op-desc').value.trim(),
      amenities: _opAmen,
      lat: _opco.lat,
      lng: _opco.lng,
      brochure_url: brochure,
      images: images,
    };
    const _opId = document.getElementById('op-id').value;
    if (_opId) { await api('/api/offplan/' + _opId, { method: 'PATCH', body }); toast('✅ تم تعديل المشروع'); }
    else { await api('/api/offplan', { method: 'POST', body }); toast('✅ تم إضافة المشروع'); }
    window._offplanListFetchedAt=0;
    hideOffplanModal(); $('#offplan-form').reset(); loadOffplan();
  } catch (err) { toast(err.message, 'error'); }
});

// ============================================================
// TRANSACTIONS & COMMISSIONS
// ============================================================
// Filters
let txnTypeFilter = '';   // '' | 'sale' | 'rent'
let _txnSearchTimer = null;

document.getElementById('txn-status')?.addEventListener('change', loadTransactions);
document.getElementById('txn-search')?.addEventListener('input', () => {
  clearTimeout(_txnSearchTimer);
  _txnSearchTimer = setTimeout(loadTransactions, 300);
});

// Wire tab pills (Type filter)
document.querySelectorAll('#txn-type-tabs .view-toggle').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#txn-type-tabs .view-toggle').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    txnTypeFilter = btn.dataset.txnType || '';
    loadTransactions();
  });
});

const TXN_STATUS_LABELS = {
  get pending() { return getLang() === 'en' ? 'Pending' : 'قيد الانتظار'; },
  get approved() { return getLang() === 'en' ? 'Approved' : 'موافق'; },
  get completed() { return getLang() === 'en' ? 'Completed' : 'مكتمل'; },
  get cancelled() { return getLang() === 'en' ? 'Cancelled' : 'ملغي'; }
};
const TXN_STATUS_BADGE  = { pending: 'badge-warning', approved: 'badge-info', completed: 'badge-success', cancelled: 'badge-danger' };

function transactionActions(t) {
  const role = typeof currentRole === 'function' ? currentRole() : '';
  const manage = ['owner', 'admin', 'manager'].includes(role);
  const earned = t.status === 'approved' || t.status === 'completed';
  const paid = Number(t.collected_amount || 0) || (t.payment_status === 'collected' ? Number(t.commission_amount || 0) : 0);
  return {
    edit: t.status !== 'cancelled' && (manage || (t.status === 'pending' && ['sales_agent', 'telesales'].includes(role))),
    remove: manage && !paid,
    cancel: manage && t.status !== 'cancelled',
    approve: manage && t.status === 'pending',
    collect: (manage || role === 'accountant') && earned && paid < Number(t.commission_amount || 0),
  };
}

function viewTransaction(id) {
  const t = (window._txnsCache || []).find(x => String(x.id) === String(id));
  if (!t) return;
  const typeLabel = t.type === 'sale' ? '🏠 بيع' : '🔑 إيجار';
  const statusLabel = (typeof TXN_STATUS_LABELS !== 'undefined' && TXN_STATUS_LABELS[t.status]) || t.status || '—';
  const html = '<div style="font-family:Cairo,sans-serif;padding:20px;min-width:300px">'+
    '<h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:var(--color-primary)">🧾 تفاصيل العملية</h3>'+
    '<div style="line-height:2.2;font-size:14px">'+
    '📅 <b>التاريخ:</b> '+(t.contract_date || t.created_at ? fmtDate(t.contract_date || t.created_at) : '—')+'<br>'+
    '🏠 <b>العقار:</b> '+esc(t.listings?.title || t.property_title || '—')+'<br>'+
    '👤 <b>المشتري/المستأجر:</b> '+esc(t.leads?.name || '—')+'<br>'+
    '🔖 <b>النوع:</b> '+typeLabel+'<br>'+
    '💰 <b>المبلغ:</b> '+Number(t.amount||0).toLocaleString()+' AED<br>'+
    '🟢 <b>العمولة:</b> '+Number(t.commission_amount||0).toLocaleString()+' AED<br>'+
    '📊 <b>الحالة:</b> '+statusLabel+'<br>'+
    (t.notes?'📝 <b>ملاحظات:</b> '+esc(t.notes)+'<br>':'')+
    '</div></div>';
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  const actions = transactionActions(t);
  modal.innerHTML = `<div class="card rounded-xl max-w-md w-full mx-4" style="max-height:80vh;overflow-y:auto">
    ${html}
    <div style="padding:0 20px 20px;display:flex;gap:8px;flex-wrap:wrap">
      ${actions.edit ? `<button ${__on('click', () => { editTransaction(t.id); modal.remove(); })} class="btn btn-primary btn-sm">✏️ تعديل</button>` : ''}
      ${actions.cancel ? `<button ${__on('click', async () => {
        if (!confirm('إلغاء الصفقة يستبعدها من الحسابات ويحفظ سجل التحصيل. هل تستمر؟')) return;
        try {
          await api('/api/transactions/' + t.id, {method:'PATCH', body:{status:'cancelled',finance_revision:t.finance_revision}});
          modal.remove();
          loadTransactions();
        } catch (e) { toast(e.message, 'error'); }
      })} class="btn btn-sm" style="color:var(--color-danger)">إلغاء الصفقة</button>` : ''}
      ${actions.remove ? `<button ${__on('click', () => { deleteTransaction(t.id); modal.remove(); })} class="btn btn-sm" style="color:var(--color-danger)">🗑️ حذف</button>` : ''}
      <button ${__on('click', () => { modal.remove(); })} class="btn btn-ghost btn-sm">إغلاق</button>
    </div></div>`;
  document.body.appendChild(modal);
}

async function loadTransactions() {
  const status = $('#txn-status')?.value;
  const search = $('#txn-search')?.value?.trim();
  const qs = new URLSearchParams();
  if (status) qs.set('status', status);
  if (txnTypeFilter) qs.set('type', txnTypeFilter);
  if (search) qs.set('search', search);

  const body = $('#txn-body');
  if (!body.children.length) body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">جاري التحميل…</td></tr>';
  try {
    const data = await api('/api/transactions?' + qs.toString());
    const txns = data.transactions || [];
    window._txnsCache = txns;
    const summary = data.summary || {};

    // KPI cards
    $('#txn-summary').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">إجمالي العمليات</div>
        <div class="kpi-value" style="color: var(--color-primary);">${(summary.total_count || 0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">موافق عليها / مكتملة</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">إجمالي المبالغ</div>
        <div class="kpi-value" style="color: var(--color-success); font-size: var(--fs-3xl);">${Number(summary.total_amount||0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">AED</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">إجمالي العمولات</div>
        <div class="kpi-value" style="color: var(--color-accent); font-size: var(--fs-3xl);">${Number(summary.total_commission||0).toLocaleString()}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">AED</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">قيد الانتظار</div>
        <div class="kpi-value" style="color: var(--color-warning);">${summary.pending_count || 0}</div>
        <div style="font-size: var(--fs-xs); color: var(--color-text-muted);">يحتاج موافقة</div>
      </div>`;

    // Table rows
    if (!txns.length) {
      body.innerHTML = '<tr><td colspan="8" style="padding: var(--space-6); text-align: center; color: var(--color-text-dim);">لا توجد عمليات بالفلاتر الحالية</td></tr>';
      return;
    }
    body.innerHTML = txns.map(t => {
      const statusBadge = TXN_STATUS_BADGE[t.status] || 'badge-muted';
      const statusLabel = TXN_STATUS_LABELS[t.status] || t.status;
      const typeBadge = t.type === 'sale' ? 'badge-info' : 'badge-primary';
      const typeLabel = t.type === 'sale' ? '🏠 بيع' : '🔑 إيجار';
      const payMap = { collected: ['badge-success','✅ محصّل'], partial: ['badge-warning','◐ جزئي'], overdue: ['badge-danger','⚠️ متأخر'], due: ['badge-muted','⏳ مستحق'], cancelled: ['badge-muted','ملغي'] };
      const pm = payMap[t.status === 'cancelled' ? 'cancelled' : t.payment_status] || payMap.due;
      // ⚠️ المحاسب يقدر يسجّل تحصيل بس — مايقدرش يعدّل/يحذف/يوافق
      // على صفقة (ده قرار تجاري، لسه مقصور على أدمن/مدير في
      // الباك إند). من غير الإخفاء هنا كان هيشوف الأزرار وتفشل
      // بـ403 لما يدوس — منع من غير إخفاء بيبقى إحباط، مش أمان.
      const { edit: canEdit, remove: canDelete, approve: canApprove, collect: canCollect } = transactionActions(t);
      return `
      <tr ${__on('click', () => { viewTransaction((t.id)) })} style="cursor:pointer">
        <td style="font-size: var(--fs-xs); color: var(--color-text-muted);">${fmtDate(t.contract_date || t.created_at)}</td>
        <td><div style="font-weight: var(--fw-semibold); font-size: var(--fs-sm);">${esc(t.listings?.title || '—')}</div></td>
        <td style="font-size: var(--fs-sm);" ${__on('click', (event) => { event.stopPropagation() })}>${t.owner_id ? `<span ${__on('click', () => { openOwnerDetail((t.owner_id)) })} style="cursor:pointer;color:var(--color-primary);text-decoration:underline">${esc(t.owners?.name || 'المالك')}</span>` : '—'}</td>
        <td style="font-size: var(--fs-sm);">${esc(t.leads?.name || '—')}</td>
        <td><span class="badge ${typeBadge}">${typeLabel}</span></td>
        <td style="text-align: end; font-family: var(--font-mono); font-weight: var(--fw-bold); color: var(--color-text);">${Number(t.amount||0).toLocaleString()}</td>
        <td style="text-align: end; font-family: var(--font-mono); color: var(--color-success); font-weight: var(--fw-semibold);">${Number(t.commission_amount||0).toLocaleString()}<br><small>${txnCollectedLabel(t.collected_amount)}</small></td>
        <td><span class="badge ${statusBadge}">${statusLabel}</span><br><span class="badge ${pm[0]}" style="font-size:10px;margin-top:3px;display:inline-block;">${pm[1]}</span></td>
        <td style="display:flex;gap:4px;align-items:center;flex-wrap:wrap" ${__on('click', (event) => { event.stopPropagation() })}>
          ${canEdit ? `<button ${__on('click', () => { editTransaction((t.id)) })} class="btn btn-ghost btn-sm" title="تعديل">✏️</button>` : ''}
          ${canDelete ? `<button ${__on('click', () => { deleteTransaction((t.id)) })} class="btn btn-ghost btn-sm" title="حذف" style="color:var(--color-danger)">🗑️</button>` : ''}
          ${(canApprove && t.status === 'pending') ? `<button ${__on('click', () => { approveTxn((t.id)) })} class="btn btn-success btn-sm" title="موافقة">✅</button>` : ''}
          ${canCollect ? `<button ${__on('click', () => collectTxn(t.id, t.commission_amount, t.collected_amount))} class="btn btn-secondary btn-sm" title="${getLang() === 'en' ? 'Record payment' : 'تسجيل تحصيل'}">💵</button>` : ''}
        </td>
      </tr>`;
    }).join('');
  } catch (err) {
    body.innerHTML = `<tr><td colspan="9" style="padding: var(--space-6); text-align: center; color: var(--color-danger);">${esc(err.message)}</td></tr>`;
  }
}

async function approveTxn(id) {
  try {
    await api(`/api/transactions/${id}/approve`, { method: 'POST' });
    toast('✅ تمت الموافقة');
    loadTransactions();
  } catch (err) { toast(err.message, 'error'); }
}

const collectingTxnIds = new Set();

// Parse the entered decimal exactly in fils; never round a third decimal into a payment.
function txnFils(raw) {
  if (typeof raw !== 'number' && typeof raw !== 'string') return null;
  const text = String(raw).trim().replace(/[٠-٩]/g, d => String(d.charCodeAt(0) - 1632))
    .replace(/[۰-۹]/g, d => String(d.charCodeAt(0) - 1776)).replace('٫', '.');
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(text);
  if (!match) return null;
  const value = Number(match[1] + (match[2] || '').padEnd(2, '0'));
  return Number.isSafeInteger(value) && value < 1e15 ? value : null;
}

function txnCollectedLabel(value) {
  const previous = txnFils(value === null ? 0 : value);
  const label = getLang() === 'en' ? 'Collected' : 'المحصّل';
  return label + ' ' + (previous === null ? '—' : (previous / 100).toFixed(2));
}

async function collectTxn(id, commission, collected) {
  if (collectingTxnIds.has(id)) return;
  const en = getLang() === 'en';
  const total = txnFils(commission);
  const previous = txnFils(collected === null ? 0 : collected);
  if (total === null || previous === null || previous >= total) {
    toast(en ? 'No valid outstanding balance. Review the transaction.' : 'لا يوجد رصيد مستحق صالح للتحصيل. راجع العملية.', 'error');
    return;
  }
  const remaining = total - previous;
  const balance = (remaining / 100).toFixed(2);
  const amountLabel = en ? 'Enter this payment' : 'اكتب مبلغ الدفعة الحالية';
  const input = prompt([
    (en ? 'Commission ' : 'العمولة ') + (total / 100).toFixed(2) + ' AED',
    txnCollectedLabel(collected) + ' AED',
    (en ? 'Remaining ' : 'المتبقي ') + balance + ' AED',
    amountLabel,
  ].join('\n'), balance);
  if (input === null) return;
  const payment = txnFils(input);
  if (payment === null || payment <= 0 || payment > remaining) {
    toast(en ? `Enter 0.01 to ${balance} AED with at most two decimals.`
      : `اكتب مبلغًا من 0.01 إلى ${balance} درهم بحد أقصى منزلتين عشريتين.`, 'error');
    return;
  }
  const entered = prompt(en
    ? 'Enter the bank or receipt reference for this payment. Use the same reference if retrying.'
    : 'اكتب مرجع التحويل البنكي أو رقم الإيصال لهذه الدفعة. استخدم نفس المرجع عند إعادة المحاولة.', '');
  if (entered === null) return;
  const raw = entered.trim();
  // Check ASCII first. Uppercasing some non-ASCII letters would silently change an external ID.
  if (!/^[A-Za-z0-9][A-Za-z0-9._/-]{2,63}$/.test(raw)) {
    toast(en ? 'Use 3–64 English letters or digits. Start with a letter or digit. You can also use . _ / -'
      : 'اكتب من ٣ إلى ٦٤ حرفًا أو رقمًا إنجليزيًا. ابدأ بحرف أو رقم، ويمكن إضافة . _ / -', 'error');
    return;
  }
  const reference = raw.toUpperCase();
  const uncertain = en
    ? `Could not confirm receipt ${reference}. Review the balance and keep the same reference if retrying.`
    : `تعذّر تأكيد الإيصال ${reference}. راجع الرصيد واستخدم نفس المرجع عند إعادة المحاولة.`;
  collectingTxnIds.add(id);
  try {
    let data;
    try {
      data = await api(`/api/transactions/${id}/collect`, {
        method: 'POST',
        body: {
          amount: payment / 100, add_to_previous: true,
          expected_collected_amount: previous / 100, receipt_reference: reference,
        },
      });
    } catch (err) {
      if (err.status === 409) {
        await loadTransactions();
        toast(en ? `Payment conflict for ${reference}. Review the receipt and updated balance before proceeding.`
          : `تعارض في التحصيل للمرجع ${reference}. راجع الإيصال والرصيد المحدّث قبل المتابعة.`, 'warn');
      } else if (!err.status || err.status >= 500) {
        await loadTransactions();
        toast(uncertain, 'warn');
      } else {
        toast(err.message, 'error');
      }
      return;
    }
    const receipt = data?.receipt;
    if (data?.transaction?.id !== id || receipt?.reference !== reference ||
        typeof receipt.duplicate !== 'boolean' || typeof receipt.revenue_synced !== 'boolean') {
      await loadTransactions();
      toast(uncertain, 'warn');
      return;
    }
    let message = receipt.duplicate
      ? (en ? `Receipt ${reference} already recorded. No new payment added.` : `الإيصال ${reference} مسجّل من قبل. لم تُضَف دفعة جديدة.`)
      : (en ? `Payment recorded. Receipt ${reference}.` : `تم تسجيل الدفعة بالإيصال ${reference}.`);
    if (!receipt.revenue_synced) {
      message += en ? ' Revenue sync pending. Do not resubmit.' : ' مزامنة الإيراد معلّقة. لا تُعِد تسجيل الدفعة.';
    }
    toast(message, receipt.duplicate || !receipt.revenue_synced ? 'warn' : 'success');
    await loadTransactions();
    if (typeof loadSolAccounts === 'function' && document.querySelector('.sol-panel[data-sol="accounts"]')?.style.display !== 'none') loadSolAccounts();
  } finally {
    collectingTxnIds.delete(id);
  }
}

async function editTransaction(id) {
  try {
    const data = await api('/api/transactions/' + id);
    const t = data.transaction || data.data || data;
    const ready = showTransactionModal();
    _editTxnId = id;
    _txnRevision = t.finance_revision;
    const fields = {
      type: 'type', amount: 'amount', commission: 'commission_rate', 'contract-date': 'contract_date', notes: 'notes',
      'prop-type': 'property_type', 'prop-title': 'property_title', 'prop-address': 'property_address',
      'prop-emirate': 'property_emirate', 'prop-size': 'property_size', 'prop-bed': 'property_bedrooms',
      'prop-bath': 'property_bathrooms', 'broker-split': 'broker_commission_split',
      'agent-comm': 'agent_commission_pct', 'company-comm': 'company_commission_pct',
      'broker-company': 'broker_company', 'broker-agent': 'broker_agent_name',
      'broker-phone': 'broker_phone', 'broker-email': 'broker_email', 'broker-license': 'broker_license',
    };
    for (const party of ['party', 'party2']) {
      for (const key of ['role', 'name', 'phone', 'email', 'id', 'nat']) {
        fields[party + '-' + key] = party + '_' + (key === 'id' ? 'id_number' : key === 'nat' ? 'nationality' : key);
      }
    }
    for (const [name, field] of Object.entries(fields)) {
      const el = document.getElementById('tx-' + name);
      if (el) el.value = t[field] ?? '';
    }
    document.getElementById('tx-prop-furnished').checked = !!t.property_furnished;
    await ready;
    if (_editTxnId === id) {
      const broker = document.getElementById('tx-broker-external');
      if (t.external_sales_id && !Array.from(broker.options).some(o => o.value === t.external_sales_id)) {
        broker.add(new Option(t.broker_agent_name || t.broker_company || '—', t.external_sales_id));
      }
      broker.value = t.external_sales_id || '';
      broker.disabled = false;
    }
  } catch(e) { toast(e.message, 'error'); }
}
let _editTxnId = null, _txnRequestKey = null, _txnRevision, _txnBusy = false;

function viewOwner(o) {
  const html = '<div style="font-family:Cairo,sans-serif;padding:20px;min-width:300px">'+
    '<h3 style="font-size:18px;font-weight:700;margin-bottom:16px;color:var(--color-primary)">👤 '+o.name+'</h3>'+
    '<div style="line-height:2.2;font-size:14px">'+
    '📱 <b>الموبايل:</b> '+(o.phone||'—')+'<br>'+
    '📧 <b>الإيميل:</b> '+(o.email||'—')+'<br>'+
    '🏢 <b>النوع:</b> '+(o.type==='company'?'شركة':'فرد')+'<br>'+
    (o.company_name?'🏢 <b>الشركة:</b> '+o.company_name+'<br>':'')+
    (o.nationality?'🌍 <b>الجنسية:</b> '+o.nationality+'<br>':'')+
    '🏠 <b>العقارات:</b> '+(o.listings_count||0)+'<br>'+
    (o.notes?'📝 <b>ملاحظات:</b> '+o.notes+'<br>':'')+
    '</div></div>';
  const modal = document.createElement('div');
  modal.className = 'fixed inset-0 bg-black/60 flex items-center justify-center z-[999]';
  modal.onclick = e => { if (e.target === modal) modal.remove(); };
  modal.innerHTML = `<div class="card rounded-xl max-w-md w-full mx-4" style="max-height:80vh;overflow-y:auto">${html}<div style="padding:0 20px 20px;display:flex;gap:8px"><button ${__on('click', function (event) { editOwner((o.id));this.closest('.fixed').remove() })} class="btn btn-primary btn-sm">✏️ تعديل</button><button ${__on('click', function (event) { deleteOwner((o.id));this.closest('.fixed').remove() })} class="btn btn-sm" style="color:var(--color-danger)">🗑️ حذف</button><button ${__on('click', function (event) { this.closest('.fixed').remove() })} class="btn btn-ghost btn-sm">إغلاق</button></div></div>`;
  document.body.appendChild(modal);
}

// ===== EXTERNAL SALES =====
let esData = []; let _esEditId = null; let esDebounce = null;
function esOnSearch(v){ clearTimeout(esDebounce); esDebounce=setTimeout(function(){ loadExternalSales(v); },300); }
async function loadExternalSales(search){
  const body=document.getElementById('es-body'); if(!body) return;
  body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-slate-500/40">جاري التحميل…</td></tr>';
  try{
    const q = search? ('?search='+encodeURIComponent(search)) : '';
    const d = await api('/api/external-sales'+q);
    esData = d.external_sales || (d.data&&d.data.external_sales) || [];
    window._extSalesCache = esData;
    const tc=document.getElementById('es-total'); if(tc) tc.textContent=esData.length;
    if(!esData.length){ body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-slate-500/40">لا يوجد سيلز خارجي</td></tr>'; return; }
    body.innerHTML=esData.map(function(x){
      var wa=(x.phone||'').replace(/[^0-9]/g,'');
      return `<tr class="border-t border-slate-700/30 hover:bg-crm-surface/40"><td class="p-3 font-medium">${esc(x.name||'—')}</td><td class="p-3 font-mono text-xs">${x.phone||'—'}</td><td class="p-3 text-xs text-slate-400">${esc(x.company_name||'—')}</td><td class="p-3 text-center text-crm-primary font-bold">${x.alsaeb_pct!=null?x.alsaeb_pct+'%':'—'}</td><td class="p-3 text-center text-emerald-400 font-bold">${x.sales_pct!=null?x.sales_pct+'%':'—'}</td><td class="p-3 whitespace-nowrap">${wa?'<a href="tel:'+esc(x.phone)+'" title="اتصال">📞</a> <a href="https://wa.me/'+wa+'" target="_blank" title="واتساب">💬</a> ':''}<button ${__on('click', () => { editES((x.id)) })} class="text-crm-primary" title="تعديل">✏️</button> <button ${__on('click', () => { deleteES((x.id)) })} class="text-red-400" title="حذف">🗑️</button></td></tr>`;
    }).join('');
  }catch(e){ body.innerHTML='<tr><td colspan="6" class="p-6 text-center text-crm-danger">'+esc(e.message)+'</td></tr>'; }
}
function showESModal(){ _esEditId=null; var f=document.getElementById('es-form'); if(f) f.reset(); var a=document.getElementById('es-alsaeb'); if(a)a.value=50; var sp=document.getElementById('es-sales'); if(sp)sp.value=50; document.getElementById('es-modal-title').textContent='سيلز خارجي جديد'; document.getElementById('es-modal').classList.remove('hidden'); }
function hideESModal(){ document.getElementById('es-modal').classList.add('hidden'); }
function editES(id){ var x=esData.find(function(e){return String(e.id)===String(id);}); if(!x) return; _esEditId=id;
  var set=function(i,v){ var el=document.getElementById(i); if(el) el.value=(v==null?'':v); };
  set('es-name',x.name); set('es-phone',x.phone); set('es-email',x.email); set('es-nat',x.nationality); set('es-id',x.id_number); set('es-company',x.company_name); set('es-company-details',x.company_details); set('es-alsaeb',x.alsaeb_pct); set('es-sales',x.sales_pct); set('es-notes',x.notes);
  document.getElementById('es-modal-title').textContent='تعديل السيلز الخارجي'; document.getElementById('es-modal').classList.remove('hidden');
}
// تراجع بدل تأكيد — شوف التعليق على `deleteLead`.
async function deleteES(id){
  undoAction({
    text: '🗑️ السيلز الخارجي اتمسح',
    run: async function(){
      try{ await api('/api/external-sales/'+id,{method:'DELETE'}); }
      catch(e){ toast(e.message,'error'); }
      loadExternalSales();
    },
    onUndo: function(){ loadExternalSales(); },
  });
}
document.addEventListener('submit', function(ev){
  if(!ev.target || ev.target.id!=='es-form') return;
  ev.preventDefault();
  var val=function(i){ var el=document.getElementById(i); return el?el.value.trim():''; };
  var num=function(i){ var x=parseFloat(val(i)); return isNaN(x)?null:x; };
  var payload={ name:val('es-name'), phone:val('es-phone')||null, email:val('es-email')||null, nationality:val('es-nat')||null, id_number:val('es-id')||null, company_name:val('es-company')||null, company_details:val('es-company-details')||null, alsaeb_pct:num('es-alsaeb'), sales_pct:num('es-sales'), notes:val('es-notes')||null };
  (async function(){ try{
    if(_esEditId){ await api('/api/external-sales/'+_esEditId,{method:'PATCH',body:payload}); toast('تم التعديل ✅'); }
    else { await api('/api/external-sales',{method:'POST',body:payload}); toast('تم الإضافة ✅'); }
    hideESModal(); loadExternalSales();
  }catch(err){ toast(err.message,'error'); } })();
});
// ===== end EXTERNAL SALES =====
window._txnDocs = [];
function txdCatLabel(c){ return {passport:'🛂 جواز', id:'🪪 هوية', contract:'📄 عقد', other:'📎 أخرى'}[c] || c; }
function txdPick(){ var fi=document.getElementById('txd-file'); if(!fi) return; fi.value=''; fi.click(); }
function txdOnFile(){
  var fi=document.getElementById('txd-file'); var f=fi.files[0]; if(!f) return;
  var cat=(document.getElementById('txd-cat')||{}).value||'other';
  var note=((document.getElementById('txd-note')||{}).value||'').trim();
  window._txnDocs.push({ file:f, name:f.name, category:cat, note:note });
  var ni=document.getElementById('txd-note'); if(ni) ni.value='';
  txdRender();
}
function txdRemove(i){ window._txnDocs.splice(i,1); txdRender(); }
function txdNoteEdit(i,val){ if(window._txnDocs[i]) window._txnDocs[i].note=val; }
function txdRender(){
  var l=document.getElementById('txd-list'); if(!l) return;
  if(!window._txnDocs.length){ l.innerHTML='<div class="text-xs text-slate-500 text-center py-2">لا توجد مستندات مرفقة</div>'; return; }
  l.innerHTML=window._txnDocs.map(function(d,i){
    return `<div class="card p-2 rounded mb-2" style="border:1px solid rgba(148,163,184,.2)"><div class="flex items-center justify-between gap-2"><div class="text-xs"><span class="chip bg-crm-primary/10 text-crm-primary border border-crm-primary/20">${txdCatLabel(d.category)}</span> ${esc(d.name)}</div><button type="button" ${__on('click', () => { txdRemove((i)) })} class="text-red-400 text-xs">🗑️</button></div><input value="${esc(d.note||'')}" ${__on('input', function (event) { txdNoteEdit((i),this.value) })} placeholder="ملاحظة على الملف..." class="w-full mt-1 bg-crm-bg border border-slate-700/40 rounded px-2 py-1 text-xs"/></div>`;
  }).join('');
}
async function txdUploadAll(txId){
  for(var k=0;k<(window._txnDocs||[]).length;k++){
    var d=window._txnDocs[k];
    try{
      var fd=new FormData();
      fd.append('file', d.file); fd.append('entity_type','transaction'); fd.append('entity_id', txId);
      fd.append('category', d.category); fd.append('title', d.name); fd.append('description', d.note||'');
      await fetch('/api/documents', { method:'POST', headers:{ 'Authorization':'Bearer '+accessToken, 'X-Requested-With':'1' }, body: fd });
    }catch(e){}
  }
  window._txnDocs=[];
}
function showTransactionModal() {
  _editTxnId = null;
  _txnRequestKey = crypto.randomUUID();
  _txnRevision = undefined;
  window._txnDocs = [];
  $('#transaction-form').reset();
  document.getElementById('tx-amount').step = '0.01';
  document.getElementById('transaction-modal').classList.remove('hidden');
  try { txdRender(); } catch (e) {}
  document.getElementById('tx-broker-external').disabled = true;
  $('#transaction-form button[type="submit"]').disabled = true;
  return loadTxnOptions(_txnRequestKey);
}
function hideTransactionModal() { $('#transaction-modal').classList.add('hidden'); }

window._extSalesCache = [];
async function loadTxnOptions(key) {
  try {
    const ext = await api('/api/external-sales');
    if (key !== _txnRequestKey) return;
    window._extSalesCache = ext.external_sales || (ext.data && ext.data.external_sales) || [];
    const sel = document.getElementById('tx-broker-external');
    if (sel) {
      sel.replaceChildren(new Option('— بدون / إدخال يدوي —',''));
      window._extSalesCache.forEach(x => sel.add(new Option(x.name + (x.company_name ? ' — ' + x.company_name : ''), x.id)));
    }
  } catch (e) { toast(e.message, 'error'); }
  finally {
    if (key === _txnRequestKey) {
      document.getElementById('tx-broker-external').disabled = false;
      $('#transaction-form button[type="submit"]').disabled = _txnBusy;
    }
  }
}
function fillBrokerFromExternal(id) {
  const set = function(i,val){ const el=document.getElementById(i); if(el) el.value=(val==null?'':val); };
  const x = (window._extSalesCache||[]).find(function(e){ return String(e.id)===String(id); });
  if (!x) { set('tx-broker-company',''); set('tx-broker-agent',''); set('tx-broker-phone',''); set('tx-broker-email',''); return; }
  set('tx-broker-company', x.company_name); set('tx-broker-agent', x.name);
  set('tx-broker-phone', x.phone); set('tx-broker-email', x.email);
  if (x.sales_pct != null) set('tx-broker-split', x.sales_pct);
}

// Switch between txn tabs (basic / property / party / broker)
function showTxnTab(name) {
  document.querySelectorAll('.txn-tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.txn-tab').forEach(t => t.classList.toggle('hidden', t.dataset.tab !== name));
}

$('#transaction-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (_txnBusy || document.getElementById('tx-broker-external').disabled) return;
  const requestKey = _txnRequestKey;
  const amount = parseFloat($('#tx-amount').value);
  const commRate = $('#tx-commission').value === '' ? 2 : Number($('#tx-commission').value);
  const v = (id) => { const _e = document.getElementById(id); return _e ? _e.value : ''; };
  const vn = (id) => { const x = parseFloat(v(id)); return isNaN(x) ? null : x; };
  try {
    _txnBusy = true;
    $('#transaction-form button[type="submit"]').disabled = true;
    const _txRes = await api(_editTxnId ? ('/api/transactions/'+_editTxnId) : '/api/transactions', { method: _editTxnId ? 'PATCH' : 'POST', body: {
      // Basic
      listing_id: v('tx-listing') || null,
      lead_id: v('tx-lead') || null,
      type: v('tx-type'),
      amount,
      commission_rate: commRate,
      request_key: _editTxnId ? undefined : requestKey,
      finance_revision: _txnRevision,
      contract_date: v('tx-contract-date') || null,
      notes: [v('tx-notes').trim(), v('txd-general').trim()].filter(Boolean).join(' - ') || null,
      // Property
      property_type:      v('tx-prop-type') || null,
      property_title:     v('tx-prop-title').trim() || null,
      property_address:   v('tx-prop-address').trim() || null,
      property_emirate:   v('tx-prop-emirate') || null,
      property_size:      vn('tx-prop-size'),
      property_bedrooms:  vn('tx-prop-bed'),
      property_bathrooms: vn('tx-prop-bath'),
      property_furnished: document.getElementById('tx-prop-furnished').checked,
      // Party
      party_role:        v('tx-party-role') || null,
      party_name:        v('tx-party-name').trim() || null,
      party_phone:       v('tx-party-phone').trim() || null,
      party_email:       v('tx-party-email').trim() || null,
      party_id_number:   v('tx-party-id').trim() || null,
      party_nationality: v('tx-party-nat').trim() || null,
      party2_role:        v('tx-party2-role') || null,
      party2_name:        v('tx-party2-name').trim() || null,
      party2_phone:       v('tx-party2-phone').trim() || null,
      party2_email:       v('tx-party2-email').trim() || null,
      party2_id_number:   v('tx-party2-id').trim() || null,
      party2_nationality: v('tx-party2-nat').trim() || null,
      external_sales_id:  v('tx-broker-external') || null,
      // Broker
      broker_company:           v('tx-broker-company').trim() || null,
      broker_agent_name:        v('tx-broker-agent').trim() || null,
      broker_phone:             v('tx-broker-phone').trim() || null,
      broker_email:             v('tx-broker-email').trim() || null,
      broker_license:           v('tx-broker-license').trim() || null,
      broker_commission_split:  vn('tx-broker-split'),
      agent_id:               v('tx-agent') || null,
      agent_commission_pct:   $('#tx-agent-comm') ? vn('tx-agent-comm') : undefined,
      company_commission_pct: $('#tx-company-comm') ? vn('tx-company-comm') : undefined,
    }});
    if (_txnRequestKey !== requestKey) { loadTransactions(); return; }
    toast(_editTxnId ? '✅ تم تعديل العملية' : '✅ تم إضافة العملية');
    const _txId=_editTxnId||(_txRes&&_txRes.transaction&&_txRes.transaction.id)||(_txRes&&_txRes.data&&_txRes.data.transaction&&_txRes.data.transaction.id);
    if(_txId&&window._txnDocs&&window._txnDocs.length){ try{ await txdUploadAll(_txId); }catch(e){} }
    hideTransactionModal(); $('#transaction-form').reset(); showTxnTab('basic'); loadTransactions();
  } catch (err) { toast(err.message, 'error'); }
  finally {
    _txnBusy = false;
    $('#transaction-form button[type="submit"]').disabled = document.getElementById('tx-broker-external').disabled;
  }
});

// ============================================================
// LEAD ROTATION
// ============================================================
