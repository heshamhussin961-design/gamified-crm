/* إدارة البوت — /admin/bot (شوف modules/bot_admin.py)
 * نفس جلسة لوحة الأدمن (storageKey: alsaeb-auth). */
(function () {
  'use strict';

  var supabase = null;
  var byId = function (id) { return document.getElementById(id); };
  var DAYS = ['الاتنين', 'التلات', 'الأربع', 'الخميس', 'الجمعة', 'السبت', 'الحد'];

  function showError(msg) {
    byId('ba-error').textContent = msg;
    byId('ba-error').hidden = false;
  }

  async function api(path, opts) {
    var session = (await supabase.auth.getSession()).data.session;
    if (!session) { var e = new Error('login'); e.login = true; throw e; }
    opts = opts || {};
    var res = await fetch(path, {
      method: opts.method || 'GET',
      headers: { Authorization: 'Bearer ' + session.access_token, 'Content-Type': 'application/json' },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (res.status === 401 || res.status === 403) { var e2 = new Error('login'); e2.login = true; throw e2; }
    var body = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(body.message || ('HTTP ' + res.status));
    return body.data || {};
  }

  function when(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    return isNaN(d) ? '' : d.toLocaleString('ar-EG', { dateStyle: 'short', timeStyle: 'short' });
  }

  async function loadSilenced() {
    var ul = byId('ba-silenced');
    var data = await api('/api/admin/bot/silenced');
    ul.textContent = '';
    if (!data.items || !data.items.length) {
      var li0 = document.createElement('li');
      li0.className = 'empty';
      li0.textContent = 'مفيش حاجة ✅';
      ul.appendChild(li0);
      return;
    }
    data.items.forEach(function (it) {
      var li = document.createElement('li');
      li.className = 'item';
      var meta = document.createElement('div');
      meta.className = 'meta';
      var head = document.createElement('div');
      head.textContent = it.phone + ' ';
      var tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = it.reason_ar;
      head.appendChild(tag);
      var sub = document.createElement('div');
      sub.className = 'muted';
      sub.textContent = when(it.at) + (it.last_message ? ' · «' + it.last_message + '»' : '');
      meta.appendChild(head);
      meta.appendChild(sub);
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn ghost';
      btn.textContent = 'رجّع البوت';
      btn.addEventListener('click', async function () {
        btn.disabled = true;
        try {
          await api('/api/admin/bot/silenced/' + encodeURIComponent(it.id) + '/restore', { method: 'POST' });
          btn.textContent = 'اترجّع ✅';
        } catch (e) {
          btn.disabled = false;
          showError('تعذّر الرجوع: ' + e.message);
        }
      });
      li.appendChild(meta);
      li.appendChild(btn);
      ul.appendChild(li);
    });
  }

  async function loadKnowledge() {
    var data = await api('/api/admin/bot/knowledge');
    var ta = byId('ba-kb');
    ta.maxLength = data.max || 8000;
    ta.value = data.text || '';
    if (!ta.value) {
      ta.placeholder = 'مثال:\n• بنبيع في: دبي، أبوظبي، ...\n• بره الإمارات: ...\n'
        + '• المطورين اللي بنشتغل معاهم: ...\n• العنوان والمواعيد: ...\n• ممنوع البوت يقول: ...';
    }
  }

  async function saveKnowledge() {
    var st = byId('ba-kb-status');
    st.textContent = 'بيحفظ…';
    try {
      await api('/api/admin/bot/knowledge', { method: 'PUT', body: { text: byId('ba-kb').value } });
      st.textContent = 'اتحفظ ✅ (البوت بيقراه خلال نص دقيقة)';
    } catch (e) {
      st.textContent = '';
      showError('تعذّر الحفظ: ' + e.message);
    }
  }

  async function loadBooking() {
    var data = await api('/api/admin/bot/booking');
    var s = data.settings || {};
    byId('bk-enabled').checked = !!s.enabled;
    byId('bk-start').value = s.start_hour;
    byId('bk-end').value = s.end_hour;
    byId('bk-slot').value = s.slot_minutes;
    byId('bk-lead').value = s.min_lead_hours;
    var box = byId('bk-days');
    box.textContent = '';
    DAYS.forEach(function (name, i) {
      var lab = document.createElement('label');
      var cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.value = String(i);
      cb.checked = (s.weekdays || []).indexOf(i) !== -1;
      lab.appendChild(cb);
      lab.appendChild(document.createTextNode(' ' + name));
      box.appendChild(lab);
    });
    var ul = byId('bk-upcoming');
    ul.textContent = '';
    var up = data.upcoming || [];
    if (!up.length) {
      var li0 = document.createElement('li');
      li0.className = 'empty';
      li0.textContent = 'مفيش مواعيد جاية';
      ul.appendChild(li0);
    }
    up.forEach(function (a) {
      var li = document.createElement('li');
      li.textContent = a.when + ' · ' + a.customer_phone + (a.employee_name ? ' · ' + a.employee_name : '')
        + (a.reminded_at ? ' · اتفكّر ✅' : '');
      ul.appendChild(li);
    });
  }

  async function saveBooking() {
    var st = byId('bk-status');
    var days = Array.prototype.slice.call(byId('bk-days').querySelectorAll('input:checked'))
      .map(function (c) { return Number(c.value); });
    st.textContent = 'بيحفظ…';
    try {
      await api('/api/admin/bot/booking', { method: 'PUT', body: {
        enabled: byId('bk-enabled').checked, weekdays: days,
        start_hour: Number(byId('bk-start').value), end_hour: Number(byId('bk-end').value),
        slot_minutes: Number(byId('bk-slot').value), min_lead_hours: Number(byId('bk-lead').value),
      } });
      st.textContent = 'اتحفظ ✅';
    } catch (e) {
      st.textContent = '';
      showError('تعذّر الحفظ: ' + e.message);
    }
  }

  async function boot() {
    try {
      var cfg = await fetch('/api/config').then(function (r) { return r.json(); });
      supabase = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, {
        auth: { persistSession: true, autoRefreshToken: true, storageKey: 'alsaeb-auth', storage: window.localStorage },
      });
      await Promise.all([loadSilenced(), loadKnowledge(), loadBooking()]);
      byId('ba-body').hidden = false;
    } catch (e) {
      if (e && e.login) { byId('ba-login').hidden = false; return; }
      showError('تعذّر التحميل: ' + (e && e.message ? e.message : e));
    }
    byId('ba-kb-save').addEventListener('click', saveKnowledge);
    byId('bk-save').addEventListener('click', saveBooking);
  }

  boot();
})();
