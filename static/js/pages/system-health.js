/* شاشة «صحة النظام» — /admin/health
 * الجلسة نفسها بتاعة لوحة الأدمن (storageKey: alsaeb-auth)، فمفيش دخول تاني.
 * البيانات من /api/admin/system-health — شوف modules/system_health.py. */
(function () {
  'use strict';

  var supabase = null;
  var byId = function (id) { return document.getElementById(id); };

  function fmtWhen(iso) {
    if (!iso) return '—';
    var d = new Date(iso);
    if (isNaN(d)) return String(iso);
    var mins = Math.round((Date.now() - d.getTime()) / 60000);
    if (mins < 1) return 'دلوقتي';
    if (mins < 60) return 'من ' + mins + ' دقيقة';
    if (mins < 48 * 60) return 'من ' + Math.round(mins / 60) + ' ساعة';
    return 'من ' + Math.round(mins / 1440) + ' يوم';
  }

  function tile(id, state, big, sub) {
    var el = byId(id);
    el.classList.remove('ok', 'warn', 'bad');
    el.classList.add(state);
    el.querySelector('.big').textContent = big;
    el.querySelector('.sub').textContent = sub;
  }

  function list(id, rows, render) {
    var ul = byId(id);
    ul.textContent = '';
    if (!rows || !rows.length) {
      var li = document.createElement('li');
      li.className = 'empty';
      li.textContent = 'مفيش حاجة ✅';
      ul.appendChild(li);
      return;
    }
    rows.forEach(function (r) {
      var li = document.createElement('li');
      var when = document.createElement('span');
      when.className = 'when';
      when.textContent = fmtWhen(r.at);
      li.appendChild(when);
      li.appendChild(document.createTextNode(render(r)));
      ul.appendChild(li);
    });
  }

  function render(d) {
    var b = d.backup || {};
    if (!b.known) tile('t-backup', 'warn', 'مش معروف', 'السكربت لسه ماكتبش حالته');
    else if (!b.ok) tile('t-backup', 'bad', 'فشلت', fmtWhen(b.at));
    else if (b.stale) tile('t-backup', 'bad', 'متأخرة', 'آخر نسخة ' + fmtWhen(b.at));
    else tile('t-backup', b.remote_uploaded === true ? 'ok' : 'warn', 'سليمة',
      fmtWhen(b.at) + ' · ' + Math.round((b.db_bytes || 0) / 1048576 * 10) / 10 + ' MB'
      + (b.remote_uploaded === true ? ' · اكتمل الرفع الخارجي' :
        b.remote && b.remote_uploaded == null ? ' · الرفع الخارجي غير مؤكد' : ' · لم يكتمل الرفع الخارجي'));

    var w = d.whatsapp || {};
    if (!w.known) tile('t-wa', 'warn', 'مش معروف', 'تعذّر القراءة');
    else {
      var accs = w.accounts || [];
      var down = accs.filter(function (a) { return a.status !== 'connected'; });
      var state = !accs.length || down.length ? 'bad' : (w.bot_env_enabled ? 'ok' : 'warn');
      tile('t-wa', state,
        accs.length ? (down.length ? down.length + ' مش متصل' : 'متصل') : 'مفيش رقم مربوط',
        'آخر رسالة جاية ' + fmtWhen(w.last_inbound) + ' · آخر رد للبوت ' + fmtWhen(w.last_bot_reply)
        + ' · ' + (w.conversations_24h || 0) + ' محادثة (' + (w.silenced_24h || 0) + ' ساكت فيها)'
        + (w.bot_env_enabled ? '' : ' · البوت مقفول'));
    }

    var c = d.client_errors || {};
    tile('t-client', c.page_dead ? 'bad' : (c.errors ? 'warn' : 'ok'),
      String((c.errors || 0) + (c.page_dead || 0)),
      (c.page_dead || 0) + ' صفحة وقفت · ' + (c.resource || 0) + ' ملف ماتحملش (اتعالج لوحده)');

    var s = d.server_errors || {};
    if (!s.known) tile('t-server', 'warn', 'مش معروف', 'تعذّر القراءة');
    else tile('t-server', s.last_24h > 20 ? 'bad' : (s.last_24h ? 'warn' : 'ok'), String(s.last_24h), 'من جدول system_error_logs');

    var a = d.alerts || {};
    tile('t-alerts', a.last_24h ? 'warn' : 'ok', String(a.last_24h || 0), 'آخر ٧ أيام: ' + (a.last_7d || 0));

    var f = d.funnel || {};
    if (!f.known) tile('t-funnel', 'warn', 'مش معروف', 'تعذّر الحساب');
    else tile('t-funnel', 'ok',
      (f.conversations || 0) + ' ← ' + (f.leads || 0) + ' ← ' + (f.appointments == null ? '—' : f.appointments) + ' ← ' + (f.won || 0),
      'محادثات ← ليدز ← مواعيد ← صفقات · أول رد للمندوب بعد التحويل: '
      + (f.agent_reply_median_min == null ? 'لسه مفيش بيانات' : f.agent_reply_median_min + ' دقيقة (' + f.agent_reply_samples + ')'));

    list('l-alerts', a.recent, function (r) { return r.title + (r.body ? ' — ' + r.body : ''); });
    list('l-client', c.recent, function (r) {
      return (r.who ? r.who + ' · ' : '') + r.kind + ' · ' + r.message + ' · ' + r.source + ' · ' + (r.page || '');
    });
    list('l-server', s.recent, function (r) { return (r.endpoint || '') + ' · ' + r.message; });

    byId('sh-updated').textContent = 'اتحدّث ' + new Date(d.generated_at).toLocaleString('ar-EG');
    byId('sh-tiles').hidden = false;
    byId('sh-lists').hidden = false;
  }

  async function load() {
    byId('sh-error').hidden = true;
    try {
      var session = (await supabase.auth.getSession()).data.session;
      if (!session) { byId('sh-login').hidden = false; byId('sh-updated').textContent = ''; return; }
      var res = await fetch('/api/admin/system-health', { headers: { Authorization: 'Bearer ' + session.access_token } });
      if (res.status === 401 || res.status === 403) {
        byId('sh-login').hidden = false;
        byId('sh-updated').textContent = '';
        return;
      }
      var body = await res.json();
      if (!res.ok) throw new Error(body.message || ('HTTP ' + res.status));
      render(body.data || {});
    } catch (e) {
      byId('sh-error').textContent = 'تعذّر تحميل الحالة: ' + (e && e.message ? e.message : e);
      byId('sh-error').hidden = false;
    }
  }

  async function boot() {
    try {
      var cfg = await fetch('/api/config').then(function (r) { return r.json(); });
      supabase = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, {
        auth: { persistSession: true, autoRefreshToken: true, storageKey: 'alsaeb-auth', storage: window.localStorage },
      });
    } catch (e) {
      byId('sh-error').textContent = 'تعذّر تحميل الإعدادات';
      byId('sh-error').hidden = false;
      return;
    }
    byId('sh-refresh').addEventListener('click', load);
    load();
    setInterval(load, 60000);
  }

  boot();
})();
