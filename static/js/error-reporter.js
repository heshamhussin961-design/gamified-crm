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
      report('resource', {
        message: 'فشل تحميل ' + e.target.tagName,
        source: e.target.src || e.target.href || '',
      });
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
