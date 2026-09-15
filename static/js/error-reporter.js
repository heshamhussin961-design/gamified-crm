/* ══════════════════════════════════════════════════════════════════
 *  مبلّغ أخطاء الواجهة
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ السبب اللي خلاني أكتبه دلوقتي بالذات:
 *
 *  الباك إند فيه `/api/_clientlog` من زمان — مسار جاهز بيستقبل أخطاء
 *  الواجهة ويكتبها في ملف، محدود بمعدّل ٢٠/دقيقة لكل IP. بس **مفيش
 *  حاجة في الواجهة بتنده عليه**. صفر. المسار قاعد فاضي من يوم ما
 *  اتكتب.
 *
 *  يعني لو زرار وقف في وش الفريق، مفيش أي أثر: لا لوج ولا تنبيه ولا
 *  حتى عدّاد. المندوب بيدوس، مايحصلش حاجة، وبيكمّل شغله بطريقة تانية
 *  ومحدش يعرف.
 *
 *  وده مهم دلوقتي أكتر من أي وقت: تحويل الـ٥٣١ معالج inline (عشان
 *  نشيل `unsafe-inline` من الـCSP) هو بالظبط النوع اللي بيكسر زرار
 *  واحد في شاشة واحدة **من غير أي خطأ ظاهر**. من غير المبلّغ ده،
 *  الطريقة الوحيدة لاكتشاف الكسر هي إن حد يشتكي.
 *
 *  ─── ليه مش Sentry؟ ───
 *  Sentry متركّب على الباك إند بالفعل، بس ربط الواجهة بيه معناه سكربت
 *  خارجي جديد في الـCSP وتكلفة اشتراك. ده ٦٠ سطر بيستخدم مسار موجود.
 *
 *  ─── حدود مقصودة ───
 *  • ٢٠ بلاغ لكل جلسة كحد أقصى — الخطأ اللي بيتكرر في حلقة مايغرقش
 *    السجل ولا يستهلك شبكة المستخدم.
 *  • نفس الرسالة مابتتبعتش مرتين.
 *  • `keepalive` عشان البلاغ يوصل حتى لو الصفحة بتتقفل.
 *  • فشل الإرسال بيتبلع تمامًا — مبلّغ أخطاء بيرمي أخطاء = حلقة.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var MAX_PER_SESSION = 20;
  var sent = 0;
  var seen = Object.create(null);

  // ─── ملف أساسي ماتحملش = الصفحة كلها ميتة ───
  //
  // ١٥ سبتمبر ٢٠٢٦: `01-config-supabase.js` اتقفل في نص التحميل (السيرفر
  // كان بيجدّد عمّاله). الملف ده بيعرّف `$` و`bootstrap`، فالـ٥ ملفات
  // اللي بعده رمت «$ is not defined» — والموظف قدامه شاشة واقفة من غير
  // أي رسالة، وديسكورد وصله ٤ إنذارات بالنتيجة ومفيش ولا واحد بالسبب.
  //
  // دلوقتي: أول مرة → الصفحة بتعيد تحميل نفسها لوحدها (غالبًا بتنجح).
  // لو وقعت تاني خلال دقيقتين → شريط «حدّث الصفحة» + بلاغ واحد
  // `page-dead` بالملف السبب. والأخطاء اللي بتيجي بعده بتتعلّم `cascade`
  // فالسيرفر مابيبعتش عليها إنذار.
  var CRITICAL = /\/static\/js\/(app\/|bundle-main|handlers|supabase\.js|session-persist)/;
  var RELOAD_KEY = '__er_reload_at';
  var RELOAD_WINDOW_MS = 120000;
  var criticalFailed = '';

  function lastReload() {
    try { return Number(sessionStorage.getItem(RELOAD_KEY) || 0); } catch (e) { return -1; }
  }

  function markReload() {
    try { sessionStorage.setItem(RELOAD_KEY, String(Date.now())); return true; } catch (e) { return false; }
  }

  function showDeadBanner() {
    try {
      if (document.getElementById('er-dead-banner')) return;
      var bar = document.createElement('div');
      bar.id = 'er-dead-banner';
      bar.setAttribute('role', 'alert');
      bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;'
        + 'background:#b91c1c;color:#fff;padding:12px 16px;font:600 15px system-ui,sans-serif;'
        + 'display:flex;gap:12px;align-items:center;justify-content:center;flex-wrap:wrap;direction:rtl';
      var txt = document.createElement('span');
      txt.textContent = 'الصفحة ماتحمّلتش كاملة بسبب النت — حدّثها عشان تكمّل شغلك';
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = 'تحديث الصفحة';
      btn.style.cssText = 'background:#fff;color:#b91c1c;border:0;border-radius:8px;padding:8px 16px;'
        + 'font:700 14px system-ui,sans-serif;cursor:pointer';
      btn.addEventListener('click', function () { location.reload(); });
      bar.appendChild(txt);
      bar.appendChild(btn);
      (document.body || document.documentElement).appendChild(bar);
    } catch (e) { /* مايوقعش الصفحة أكتر ما هي واقعة */ }
  }

  function onCriticalFailure(src) {
    if (criticalFailed) return;
    criticalFailed = src;
    var last = lastReload();
    if (last >= 0 && Date.now() - last > RELOAD_WINDOW_MS && markReload()) {
      // البلاغ بيطلع بـkeepalive قبل إعادة التحميل
      setTimeout(function () { location.reload(); }, 400);
      return;
    }
    report('page-dead', { message: 'ملف أساسي ماتحملش والصفحة وقفت', source: src });
    if (document.body) showDeadBanner();
    else document.addEventListener('DOMContentLoaded', showDeadBanner);
  }

  function report(kind, payload) {
    try {
      if (sent >= MAX_PER_SESSION) return;
      var key = kind + '|' + (payload.message || '') + '|' + (payload.line || '');
      if (seen[key]) return;
      seen[key] = 1;
      sent++;

      var body = JSON.stringify({
        kind: kind,
        message: String(payload.message || '').slice(0, 500),
        source: String(payload.source || '').slice(0, 300),
        line: payload.line,
        col: payload.col,
        stack: String(payload.stack || '').slice(0, 1500),
        page: location.pathname + location.search,
        cascade: !!criticalFailed && kind !== 'page-dead' && kind !== 'resource',
        ua: navigator.userAgent.slice(0, 200),
        at: new Date().toISOString(),
      });

      fetch('/api/_clientlog', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body,
        keepalive: true,
      }).catch(function () { /* مبلّغ الأخطاء مايبلّغش عن نفسه */ });
    } catch (e) { /* ولا حتى هنا */ }
  }

  window.addEventListener('error', function (e) {
    // أخطاء تحميل الموارد (صورة/سكربت مش لاقيهم) بتيجي هنا كمان،
    // وبيبقى `e.error` فاضي. دي مفيدة برضه — سكربت مش بيتحمّل =
    // شاشة كاملة واقفة.
    if (e.target && e.target !== window && e.target.tagName) {
      var src = e.target.src || e.target.href || '';
      report('resource', {
        message: 'فشل تحميل ' + e.target.tagName,
        source: src,
      });
      if (e.target.tagName === 'SCRIPT' && CRITICAL.test(src)) onCriticalFailure(src);
      return;
    }
    report('error', {
      message: e.message,
      source: e.filename,
      line: e.lineno,
      col: e.colno,
      stack: e.error && e.error.stack,
    });
  }, true);   // capture عشان نلقط أخطاء الموارد كمان

  window.addEventListener('unhandledrejection', function (e) {
    var r = e.reason;
    report('promise', {
      message: (r && (r.message || r.toString())) || 'وعد مرفوض من غير سبب',
      stack: r && r.stack,
    });
  });
})();
