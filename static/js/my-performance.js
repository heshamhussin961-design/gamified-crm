/* ============================================================
   AlSaeb CRM — كارت «أدائي» الشخصي على الداشبورد
   ============================================================ */
(function () {
  'use strict';
  function callApi(p) { return window.api ? window.api(p) : Promise.reject(); }

  /* لون نص مقروء فوق أي خلفية — بيحسب الإضاءة النسبية (WCAG)
     ويختار الأبيض أو الغامق حسب أيهم أعلى تباينًا. */
  function _readableOn(hex) {
    try {
      var h = String(hex || '').replace('#', '').trim();
      if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
      if (h.length !== 6) return '#fff';
      var ch = [0, 2, 4].map(function (i) {
        var v = parseInt(h.substr(i, 2), 16) / 255;
        return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
      });
      var L = 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
      // تباين الأبيض فوقه مقابل تباين الغامق فوقه
      return ((1.05) / (L + 0.05)) >= ((L + 0.05) / 0.0722) ? '#fff' : '#0F172A';
    } catch (e) { return '#fff'; }
  }
  function injectStyle() {
    if (document.getElementById('mp-style')) return;
    var s = document.createElement('style'); s.id = 'mp-style';
    s.textContent =
      '#my-perf{ padding:18px 20px; margin-bottom:18px; animation:mpRise .4s cubic-bezier(.22,.61,.36,1) both; }' +
      '@keyframes mpRise{ from{opacity:0;transform:translateY(10px);} to{opacity:1;transform:none;} }' +
      '.mp-top{ display:flex; align-items:center; justify-content:space-between; gap:16px; flex-wrap:wrap; margin-bottom:16px; }' +
      '.mp-id{ display:flex; align-items:center; gap:12px; }' +
      '.mp-av{ width:52px; height:52px; border-radius:14px; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:800; font-size:22px; flex:none; }' +
      '.mp-name{ font-size:18px; font-weight:800; color:var(--color-text,#111827); }' +
      '.mp-sub{ font-size:12.5px; color:var(--color-text-muted,#667085); margin-top:2px; }' +
      '.mp-xpwrap{ flex:1; min-width:200px; max-width:340px; }' +
      '.mp-xprow{ display:flex; justify-content:space-between; font-size:12px; color:var(--color-text-muted,#667085); margin-bottom:5px; }' +
      '.mp-xpbar{ height:8px; border-radius:999px; background:var(--color-divider,#e5e7eb); overflow:hidden; }' +
      '.mp-xpfill{ height:100%; border-radius:999px; background:linear-gradient(90deg,#3B82F6,#2563EB); transition:width .9s ease; }' +
      '.mp-grid{ display:grid; grid-template-columns:repeat(auto-fit,minmax(108px,1fr)); gap:12px; }' +
      '.mp-stat{ background:var(--color-bg,#f7f9fc); border:1px solid var(--color-divider,#EAECF0); border-radius:12px; padding:13px; text-align:center; }' +
      '.mp-stat .n{ font-size:22px; font-weight:800; font-variant-numeric:tabular-nums; line-height:1.1; }' +
      '.mp-stat .t{ font-size:12px; color:var(--color-text-muted,#667085); margin-top:3px; }';
    document.head.appendChild(s);
  }
  function animateNum(el, target) {
    try { target = Number(target) || 0; var dur = 850, s = performance.now();
      function tick(now) { var p = Math.min(1, (now - s) / dur), e = 1 - Math.pow(1 - p, 3); el.textContent = Math.round(target * e).toLocaleString('en-US'); if (p < 1) requestAnimationFrame(tick); else el.textContent = target.toLocaleString('en-US'); }
      requestAnimationFrame(tick); } catch (e) { el.textContent = target; }
  }
  function build(emp) {
    var sec = document.querySelector('section[data-view="dashboard"]'); if (!sec) return;
    if (document.getElementById('my-perf')) return;
    var name = emp.full_name || emp.email || 'صديقي';
    var initial = (name || '?').charAt(0).toUpperCase();
    var color = emp.avatar_color || '#2563EB';
    // ⚠️ لون الأفاتار جاي من الداتا — ممكن يكون أي لون. الحرف كان
    // أبيض دايمًا، فعلى خلفية فاتحة (سماوي مثلًا) التباين بيوصل
    // 1.5:1 — الحرف بيختفي تقريبًا. CSS ماتقدرش تحسب ده، فبنحسب
    // إضاءة الخلفية ونختار أبيض ولا غامق.
    var onColor = _readableOn(color);
    var level = emp.level || 1, streak = emp.daily_streak || 0;
    var curXp = emp.current_xp || 0, nextXp = level * 1000;
    var pct = Math.min(100, Math.round((curXp / (nextXp || 1000)) * 100));
    var stats = [
      ['صفقات', emp.total_deals || 0, '#16a34a'],
      ['مكالمات', emp.total_calls || 0, '#2563eb'],
      ['رسائل واتساب', emp.total_messages || 0, '#25D366'],
      ['XP', emp.total_xp || 0, '#7c3aed'],
      ['عملات', emp.syb_coins || 0, '#eab308']
    ];
    // ⚠️ الصفر مايتلوّنش. الرقم الملوّن معناه «بُص هنا» — ولو كل
    // الأصفار ملوّنة، الشاشة بتنادي على حاجة مش موجودة، والعين
    // بتبطّل تفرّق بين اللي فيه شغل واللي فاضي.
    var grid = stats.map(function (s) {
      var tone = (Number(s[1]) || 0) > 0 ? s[2] : 'var(--color-text-dim,#7A8AA0)';
      return '<div class="mp-stat"><div class="n" data-n="' + s[1] + '" style="color:' + tone + '">0</div><div class="t">' + s[0] + '</div></div>';
    }).join('');
    var card = document.createElement('div'); card.id = 'my-perf'; card.className = 'card-v2';
    card.innerHTML =
      '<div class="mp-top"><div class="mp-id"><div class="mp-av" style="background:' + color + ';color:' + onColor + '">' + initial + '</div>' +
      '<div><div class="mp-name">أهلاً، ' + name + ' 👋</div><div class="mp-sub">' + (emp.title || 'مبتدئ') + ' · المستوى ' + level + (streak ? ' · 🔥 ' + streak + ' يوم متتالي' : '') + '</div></div></div>' +
      /* ⚠️ dir="ltr" إجباري هنا. الرقمين والشرطة المائلة لغة لاتينية
         جوّه فقرة عربية — من غيرها المتصفح بيقلبهم بصريًا فيبان
         "٢٠٠٠ / ١٧٥٥" (الهدف قبل الرصيد) بدل "١٧٥٥ / ٢٠٠٠". نفس
         العطل اتصلح قبل كده في 02-lead-reassign.js، الكارت ده كان
         ناقصه. */
      '<div class="mp-xpwrap"><div class="mp-xprow"><span>تقدّم المستوى</span><span dir="ltr">' + curXp.toLocaleString() + ' / ' + nextXp.toLocaleString() + ' XP</span></div><div class="mp-xpbar"><div class="mp-xpfill" style="width:0"></div></div></div></div>' +
      '<div class="mp-grid">' + grid + '</div>';
    // ⚠️ الكارت ده بيتحط **بعد** بطاقات المؤشرات مش قبلها.
    //
    // كان قبلها، يعني أول حاجة يشوفها مالك الشركة أول ما يفتح
    // لوحة الإدارة: «المستوى ٢» وشريط XP — والأرقام التجارية
    // (إجمالي الليدز، معدل التحويل) تحتها. وعلى الموبايل كان
    // لازم يعدّي الكارت بالكامل عشان يوصل لأول رقم شغل.
    //
    // التلعيب أداة تحفيز للمندوب، مش ملخص إداري. مكانه بعد
    // الأرقام اللي الواحد فاتح البرنامج عشانها.
    var anchor = document.getElementById('dash-quick-stats');
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(card, anchor.nextSibling);
    else sec.insertBefore(card, sec.firstChild);
    setTimeout(function () { var f = card.querySelector('.mp-xpfill'); if (f) f.style.width = pct + '%'; }, 60);
    Array.prototype.forEach.call(card.querySelectorAll('.mp-stat .n'), function (el) { animateNum(el, el.getAttribute('data-n')); });
  }
  function load() {
    if (document.getElementById('my-perf')) return;
    if (!window.accessToken) return;
    callApi('/api/me').then(function (res) {
      var emp = (res && res.employee) || (res && res.data && res.data.employee) || res || {};
      if (emp.employee) emp = emp.employee;
      injectStyle(); build(emp);
    }).catch(function () {});
  }
  function init() { load(); var n = 0; var iv = setInterval(function () { load(); if (++n > 10) clearInterval(iv); }, 800); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
