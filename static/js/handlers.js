/* ══════════════════════════════════════════════════════════════════
 *  مفوّض الأحداث — بديل معالجات `onclick=` المكتوبة في الوسوم
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه موجود: الـCSP مايقدرش يشيل `'unsafe-inline'` من `script-src`
 *  طول ما فيه `onclick="..."` في الصفحة — المتصفح بيعتبر كل واحد
 *  منهم سكربت inline. و`unsafe-inline` هو اللي بيخلّي أي XSS ينفّذ
 *  كود فعلاً بدل ما يقف عند الحقن.
 *
 *  ─── إزاي بيشتغل ───
 *
 *  الوسم بيتحوّل من:
 *      <button onclick="saveLead(3)">
 *  لـ:
 *      <button data-h-click="17">
 *
 *  والكود بيتحط في جدول:
 *      H[17] = function (event) { saveLead(3) }
 *
 *  ومستمع **واحد** على `document` لكل نوع حدث بيلقط الحدث وهو طالع
 *  وينادي الدالة الصح.
 *
 *  ─── تلات تفاصيل مالهاش بديل ───
 *
 *  ١. `this` جوّه المعالج القديم = العنصر نفسه. ٢٥ معالج بيستخدموا
 *     `this.style...` فعلاً. عشان كده بننادي بـ`.call(el, event)`
 *     مش `fn(event)` — من غيرها الكود ده بيرمي أو يعدّل الحاجة الغلط.
 *
 *  ٢. الالتقاط بيبدأ من `event.target` ويطلع لفوق بـ`closest()`، لأن
 *     الدوسة بتقع على العنصر الجوّاني (`<i>` أو `<span>`) مش على
 *     الزرار اللي عليه المعالج.
 *
 *  ٣. المستمع على `document` مش على العناصر — فالماركب اللي بيتحقن
 *     بـ`innerHTML` بعد كده بيشتغل من غير أي ربط جديد. ده أهم فرق
 *     عن `addEventListener` على كل عنصر.
 *
 *  ─── الأحداث اللي مالهاش تفويض ───
 *  `focus` و`blur` مابيطلعوش لفوق. لو احتجناهم بنستخدم `focusin`
 *  و`focusout`. القايمة تحت مشتقّة من الموجود فعلاً في الصفحة.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  // الجدول بيتملّى من `handlers-generated.js` اللي بيتولّد وقت البناء
  var H = (window.__H = window.__H || Object.create(null));

  // مسجّل للمعالجات اللي بتتولّد وقت التشغيل (الماركب اللي جاي من
  // template literals جوّه الجافاسكربت). بيرجّع سمة جاهزة للحقن.
  var dynId = 0;
  window.__on = function (ev, fn) {
    var id = 'd' + (++dynId);
    H[id] = fn;
    return 'data-h-' + ev + '="' + id + '"';
  };

  var EVENTS = ['click', 'change', 'input', 'submit', 'dblclick',
                'mouseover', 'mouseout', 'keydown', 'keyup', 'focusin',
                'focusout', 'error'];

  EVENTS.forEach(function (ev) {
    document.addEventListener(ev, function (event) {
      var attr = 'data-h-' + ev;
      var el = event.target;
      if (!el || !el.closest) return;
      el = el.closest('[' + attr + ']');
      if (!el) return;
      var fn = H[el.getAttribute(attr)];
      if (!fn) return;
      try {
        // `.call(el, ...)` مش `fn(...)` — شوف التفصيلة ١ فوق
        fn.call(el, event);
      } catch (e) {
        // الخطأ بيطلع لمبلّغ الأخطاء (error-reporter.js) بدل ما
        // يتبلع — معالج واقف من غير أثر هو بالظبط اللي بنحاول
        // نمنعه بالتحويل ده.
        setTimeout(function () { throw e; }, 0);
      }
    }, ev === 'error');   // أخطاء الموارد مابتطلعش، محتاجة capture
  });
  // ─── تحميل الستايل غير المتزامن ───
  //
  // `<link rel="preload" as="style" onload="this.rel='stylesheet'">`
  // هي الحيلة القياسية لتحميل CSS من غير ما يحجب الرسم. بس الـ`onload`
  // ده معالج inline زي أي واحد تاني — والـCSP مابيفرّقش.
  //
  // `load` على `<link>` **مابيطلعش لفوق**، فالتفويض العادي مايشوفوش.
  // بنعمل الحاجة نفسها بالإيد: نلف على الروابط المعلّمة ونحوّلها.
  //
  // ⚠️ لو الرابط خلص تحميل **قبل** ما السطر ده يتنفّذ، الحدث فات.
  // عشان كده بنحوّل على طول بدل ما نستنى `load` — تحويل `rel`
  // لـ`stylesheet` بيخلّي المتصفح يطبّق الملف سواء اتحمّل ولا لسه.
  function swapStyles() {
    document.querySelectorAll('link[data-swap-style]').forEach(function (l) {
      l.removeAttribute('data-swap-style');
      l.rel = 'stylesheet';
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', swapStyles);
  } else {
    swapStyles();
  }
})();
