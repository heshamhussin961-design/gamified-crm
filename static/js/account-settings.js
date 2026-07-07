(function () {
  'use strict';
  function callApi(p, o) { return window.api ? window.api(p, o) : Promise.reject(); }
  function T(m, t) { if (window.toast) try { window.toast(m, t); } catch (e) {} }
  var modal = null, avatarData = null;
  function compress(file, cb) {
    var fr = new FileReader();
    fr.onload = function () { var img = new Image(); img.onload = function () {
      var max = 256, w = img.width, h = img.height, sc = Math.min(1, max / Math.max(w, h)); w = Math.round(w * sc); h = Math.round(h * sc);
      var c = document.createElement('canvas'); c.width = w; c.height = h; c.getContext('2d').drawImage(img, 0, 0, w, h);
      var q = 0.85, data = c.toDataURL('image/jpeg', q);
      while (data.length > 380000 && q > 0.4) { q -= 0.1; data = c.toDataURL('image/jpeg', q); }
      cb(data);
    }; img.src = fr.result; };
    fr.readAsDataURL(file);
  }
  function buildModal() {
    var ov = document.createElement('div'); ov.id = 'acct-modal';
    ov.style.cssText = 'position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.5);display:flex;align-items:center;justify-content:center;backdrop-filter:blur(2px)';
    var inp = 'width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid var(--color-divider,#334155);background:var(--color-bg,#0b1220);color:var(--color-text,#e2e8f0);font-family:inherit;font-size:14px';
    ov.innerHTML = '<div style="width:380px;max-width:92vw;background:var(--color-card,#0f172a);border:1px solid var(--color-divider,#334155);border-radius:16px;box-shadow:0 24px 60px rgba(0,0,0,.5);padding:22px;font-family:inherit">' +
      '<div style="font-size:17px;font-weight:800;margin-bottom:16px;color:var(--color-text,#e2e8f0)">⚙️ حسابي</div>' +
      '<div style="display:flex;justify-content:center;margin-bottom:16px"><div id="acct-av" title="غيّر الصورة" style="width:88px;height:88px;border-radius:50%;background:#2563eb;background-size:cover;background-position:center;display:flex;align-items:center;justify-content:center;color:#fff;font-size:34px;font-weight:800;cursor:pointer;position:relative;border:3px solid var(--color-divider,#334155)"><span id="acct-av-txt">A</span><div style="position:absolute;bottom:-2px;inset-inline-end:-2px;width:28px;height:28px;border-radius:50%;background:#16a34a;display:flex;align-items:center;justify-content:center;font-size:14px;border:2px solid var(--color-card,#0f172a)">📷</div></div></div>' +
      '<input type="file" id="acct-file" accept="image/*" style="display:none">' +
      '<label style="font-size:12.5px;color:var(--color-text-muted,#94a3b8);font-weight:600">الاسم</label>' +
      '<input id="acct-name" type="text" style="' + inp + ';margin:5px 0 14px">' +
      '<label style="font-size:12.5px;color:var(--color-text-muted,#94a3b8);font-weight:600">كلمة سر جديدة <span style="opacity:.6">(اختياري)</span></label>' +
      '<input id="acct-pw" type="password" autocomplete="new-password" placeholder="••••••" style="' + inp + ';margin:5px 0 10px">' +
      '<input id="acct-pw2" type="password" autocomplete="new-password" placeholder="تأكيد كلمة السر" style="' + inp + ';margin:0 0 16px">' +
      '<div style="display:flex;gap:8px;justify-content:flex-end"><button id="acct-cancel" style="padding:9px 16px;border-radius:10px;border:1px solid var(--color-divider,#334155);background:transparent;color:var(--color-text-muted,#94a3b8);font-weight:700;cursor:pointer">إلغاء</button><button id="acct-save" style="padding:9px 18px;border-radius:10px;border:none;background:#2563eb;color:#fff;font-weight:800;cursor:pointer">حفظ</button></div>' +
      '</div>';
    document.body.appendChild(ov);
    ov.addEventListener('click', function (e) { if (e.target === ov) close(); });
    ov.querySelector('#acct-cancel').addEventListener('click', close);
    ov.querySelector('#acct-av').addEventListener('click', function () { ov.querySelector('#acct-file').click(); });
    ov.querySelector('#acct-file').addEventListener('change', function (e) { var f = e.target.files[0]; if (!f) return; compress(f, function (d) { avatarData = d; var av = ov.querySelector('#acct-av'); av.style.backgroundImage = 'url(' + d + ')'; var t = ov.querySelector('#acct-av-txt'); if (t) t.style.display = 'none'; }); });
    ov.querySelector('#acct-save').addEventListener('click', save);
    return ov;
  }
  function close() { if (modal) modal.style.display = 'none'; }
  function open() {
    if (!modal) modal = buildModal();
    modal.style.display = 'flex'; avatarData = null;
    callApi('/api/me').then(function (res) {
      var emp = (res && res.employee) || (res && res.data && res.data.employee) || res || {}; if (emp.employee) emp = emp.employee;
      var ni = modal.querySelector('#acct-name'); if (ni) ni.value = emp.full_name || '';
      var av = modal.querySelector('#acct-av'), t = modal.querySelector('#acct-av-txt');
      if (emp.avatar_url) { av.style.backgroundImage = 'url(' + emp.avatar_url + ')'; if (t) t.style.display = 'none'; }
      else { av.style.backgroundImage = ''; if (t) { t.style.display = ''; t.textContent = (emp.full_name || 'A').charAt(0).toUpperCase(); } }
      modal.querySelector('#acct-pw').value = ''; modal.querySelector('#acct-pw2').value = '';
    }).catch(function () {});
  }
  function save() {
    var name = (modal.querySelector('#acct-name').value || '').trim();
    var pw = modal.querySelector('#acct-pw').value || '', pw2 = modal.querySelector('#acct-pw2').value || '';
    var body = {};
    if (name) body.full_name = name;
    if (avatarData) body.avatar = avatarData;
    if (pw) { if (pw.length < 6) { T('كلمة السر لازم 6 أحرف على الأقل', 'error'); return; } if (pw !== pw2) { T('كلمتا السر غير متطابقتين', 'error'); return; } body.password = pw; }
    if (!Object.keys(body).length) { T('مفيش تغييرات للحفظ', 'info'); return; }
    var btn = modal.querySelector('#acct-save'); btn.disabled = true; btn.textContent = 'جاري الحفظ...';
    callApi('/api/me/profile', { method: 'PATCH', body: body }).then(function () {
      T('تم حفظ بياناتك بنجاح ✅', 'success');
      if (name) { var mn = document.getElementById('me-name'); if (mn) mn.textContent = name; }
      if (avatarData) { var ma = document.getElementById('me-avatar'); if (ma) { ma.style.backgroundImage = 'url(' + avatarData + ')'; ma.style.backgroundSize = 'cover'; ma.style.backgroundPosition = 'center'; ma.textContent = ''; } }
      avatarData = null; close();
    }).catch(function (err) { T((err && err.message) || 'فشل الحفظ', 'error'); }).then(function () { btn.disabled = false; btn.textContent = 'حفظ'; });
  }
  function ensureTeamTab() {
    var strip = document.getElementById('tab-strip'); if (!strip || strip.classList.contains('hidden')) { var x = document.getElementById('acct-tab'); if (x) x.remove(); return; }
    var isTeam = strip.querySelector('.tab-btn[data-go="attendance"],.tab-btn[data-go="leaderboard"],.tab-btn[data-go="partnerships"]');
    if (!isTeam) { var ex = document.getElementById('acct-tab'); if (ex) ex.remove(); return; }
    if (document.getElementById('acct-tab')) return;
    var b = document.createElement('button'); b.type = 'button'; b.className = 'tab-btn'; b.id = 'acct-tab';
    b.innerHTML = '<i class="ti ti-user-cog"></i><span>حسابي</span>';
    b.addEventListener('click', open); strip.appendChild(b);
  }
  function init() {
    var n = 0; var iv = setInterval(function () {
      var a = document.getElementById('me-avatar'), nm = document.getElementById('me-name');
      if (a && !a._acct) { a._acct = 1; a.style.cursor = 'pointer'; a.addEventListener('click', open); }
      if (nm && !nm._acct) { nm._acct = 1; nm.style.cursor = 'pointer'; nm.addEventListener('click', open); }
      if ((a && nm) || ++n > 30) clearInterval(iv);
    }, 400);
    var sObs = setInterval(function () { var s = document.getElementById('tab-strip'); if (s) { try { new MutationObserver(ensureTeamTab).observe(s, { childList: true }); } catch (e) {} ensureTeamTab(); clearInterval(sObs); } }, 500);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
