/* ══════════════════════════════════════════════════════════════
 *  فترة التجربة — عدّاد تنازلي، وشاشة تواصل بعد ما تخلص
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ **ده عرض مش حماية.** القفل الحقيقي في السيرفر
 *  (`trial_gate.py` → 402 على كل نداء API). الملف ده بيخلّي
 *  المستخدم يفهم اللي حصل بدل ما يشوف أخطاء.
 *
 *  ⚠️ تحت CSP صارم: مفيش `onclick` ولا `<script>` جوّه الصفحة —
 *  كل حاجة هنا بـ`addEventListener`.
 */
(function () {
  'use strict';
  var POLL_MS = 60000;
  var state = null;
  var timer = null;

  function t(ar, en) {
    try {
      return (localStorage.getItem('alsaeb_lang') === 'en') ? en : ar;
    } catch (e) { return ar; }
  }

  function digits(n) { return (n < 10 ? '0' : '') + n; }

  function fmtLeft(sec) {
    var d = Math.floor(sec / 86400);
    var h = Math.floor((sec % 86400) / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = Math.floor(sec % 60);
    if (d > 0) return d + t(' يوم ', ' d ') + digits(h) + ':' + digits(m) + ':' + digits(s);
    return digits(h) + ':' + digits(m) + ':' + digits(s);
  }

  // ── شريط العدّاد ──
  function bar() {
    var el = document.getElementById('trial-bar');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'trial-bar';
    el.style.cssText = 'position:fixed;z-index:2147482000;inset-block-start:10px;inset-inline-start:12px;' +
      'display:flex;align-items:center;gap:8px;padding:7px 13px;border-radius:999px;' +
      'background:rgba(15,23,42,.94);border:1px solid rgba(56,189,248,.45);color:#e2e8f0;' +
      'font:700 12.5px/1 "Segoe UI",Tahoma,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.35);' +
      'pointer-events:none;direction:rtl';
    document.body.appendChild(el);
    return el;
  }

  function renderBar(s) {
    var el = bar();
    var left = s.seconds_left;
    // آخر ٢٤ ساعة: اللون بيتغيّر — التنبيه اللي شكله ثابت محدش بيلاحظه
    var urgent = left < 86400;
    el.style.borderColor = urgent ? 'rgba(248,113,113,.6)' : 'rgba(56,189,248,.45)';
    el.style.color = urgent ? '#fecaca' : '#e2e8f0';
    el.textContent = t('⏳ التجربة تنتهي خلال ', '⏳ Trial ends in ') + fmtLeft(left);
  }

  function removeBar() {
    var el = document.getElementById('trial-bar');
    if (el) el.remove();
  }

  // ── شاشة انتهاء التجربة ──
  function lock(s) {
    if (document.getElementById('trial-lock')) return;
    var wa = (s.whatsapp || '').replace(/[^\d+]/g, '');
    var ph = (s.phone || '').replace(/[^\d+]/g, '');
    var box = document.createElement('div');
    box.id = 'trial-lock';
    box.setAttribute('role', 'dialog');
    box.style.cssText = 'position:fixed;inset:0;z-index:2147483600;background:#050b14;color:#e2e8f0;' +
      'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;' +
      'text-align:center;padding:28px;direction:rtl;font-family:"Segoe UI",Tahoma,sans-serif';

    var h = document.createElement('div');
    h.style.cssText = 'font-size:40px;font-weight:800;color:#38bdf8;letter-spacing:2px';
    h.textContent = s.company || 'BARQ 360';

    var m = document.createElement('div');
    m.style.cssText = 'font-size:23px;font-weight:700;max-width:620px;line-height:1.6';
    m.textContent = t('انتهت فترة التجربة', 'The trial period has ended');

    var sub = document.createElement('div');
    sub.style.cssText = 'font-size:16px;opacity:.85;max-width:620px;line-height:1.7';
    sub.textContent = t(
      'بياناتكم محفوظة زي ما هي. كلّمونا وهنرجّع النظام يشتغل في دقايق.',
      'Your data is safe. Contact us and we will switch the system back on in minutes.');

    var row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:12px;flex-wrap:wrap;justify-content:center;margin-top:8px';

    if (wa) {
      var a = document.createElement('a');
      a.href = 'https://wa.me/' + wa.replace(/^\+/, '');
      a.target = '_blank'; a.rel = 'noopener';
      a.style.cssText = 'background:#25D366;color:#04121c;font-weight:800;font-size:16px;' +
        'padding:12px 22px;border-radius:12px;text-decoration:none;direction:ltr';
      a.textContent = '💬 WhatsApp ' + s.whatsapp;
      row.appendChild(a);
    }
    if (ph) {
      var c = document.createElement('a');
      c.href = 'tel:' + ph;
      c.style.cssText = 'background:#1e293b;color:#e2e8f0;font-weight:800;font-size:16px;' +
        'padding:12px 22px;border-radius:12px;text-decoration:none;border:1px solid #334155;direction:ltr';
      c.textContent = '📞 ' + s.phone;
      row.appendChild(c);
    }

    box.appendChild(h); box.appendChild(m); box.appendChild(sub); box.appendChild(row);
    document.body.appendChild(box);
    removeBar();
  }

  function tick() {
    if (!state || !state.seconds_left) return;
    state.seconds_left -= 1;
    if (state.seconds_left <= 0) { check(); return; }
    renderBar(state);
  }

  function apply(s) {
    state = s;
    if (!s || !s.enabled) { removeBar(); return; }
    if (s.expired) { lock(s); return; }
    if (s.show_countdown) {
      renderBar(s);
      if (!timer) timer = setInterval(tick, 1000);
    } else {
      removeBar();
    }
  }

  function check() {
    fetch('/api/trial', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) apply(j); })
      .catch(function () { /* الشبكة واقعة — الفحص الجاي هيتصرّف */ });
  }

  // أي نداء API بيرجّع 402 معناه القفل اشتغل من السيرفر دلوقتي حالاً
  var _fetch = window.fetch;
  window.fetch = function () {
    return _fetch.apply(this, arguments).then(function (res) {
      if (res && res.status === 402) check();
      return res;
    });
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', check);
  } else { check(); }
  setInterval(check, POLL_MS);
})();
