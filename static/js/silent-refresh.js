/* ══════════════════════════════════════════════════════════════
 *  التحديث الصامت — الشاشة ثابتة، والداتا هي اللي بتتحرك
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ **المشكلة اللي الملف ده اتكتب عشانها:**
 *
 *  كل شاشة بتحدّث نفسها كل ٤٥ ثانية، والتحديث بينده **نفس دالة
 *  التحميل بتاعة أول فتحة**. يعني الجدول بيتمسح، بيتحط مكانه هيكل
 *  تحميل رمادي، وبعد الرد بيترسم من الأول — حتى لو مفيش ولا صف
 *  اتغيّر. النتيجة: الشاشة «بتتقطع» كل ٤٥ ثانية، والسطر اللي
 *  المستخدم بيقراه بيقفز من تحت إيده، وأي تحديد أو تمرير بيضيع.
 *
 *  حسين شاف ده على نسخة عميل يوم ١٨ سبتمبر ٢٠٢٦ وطلبها في النظام
 *  كله مش في شاشة بعينها.
 *
 *  **الحل هنا عام مش لكل شاشة على حدة:** أثناء التحديث الخلفي بس
 *  (`window.__silentRefresh`) بنمنع نوعين كتابة:
 *
 *    ١. كتابة **مطابقة** للموجود — بتهدّ الـDOM وتبنيه زيه بالظبط:
 *       رعشة وضياع تمرير مقابل صفر تغيير.
 *    ٢. **هيكل التحميل** فوق محتوى موجود — مالوش لازمة، الداتا
 *       القديمة أنفع من صفوف رمادية لحد ما الجديدة توصل.
 *
 *  ⚠️ **بس أثناء التحديث الخلفي.** أي رسم بيطلبه المستخدم بإيده
 *  (فلتر، بحث، زرار تحديث) بيعدّي زي ما هو — لو منعناه، المستخدم
 *  بيدوس ومايحصلش حاجة، وده أسوأ من الرعشة بكتير.
 *
 *  ⚠️ والمقارنة نفسها بتتعمل **جوه التحديث الخلفي بس** — قراية
 *  `innerHTML` على جدول كبير مش ببلاش، ومكانش ينفع تتدفع في كل
 *  كتابة عادية في النظام.
 */
(function () {
  'use strict';
  var desc = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
  if (!desc || !desc.set) return;                 // متصفح قديم — بلاش تدخّل

  // علامات هيكل التحميل المستخدمة في النظام
  var LOADING = /class="[^"]*skeleton|جاري التحميل|جارٍ التحميل|Loading…|loading-row/i;

  // ⚠️ **ليه بصمة آخر كتابة، مش مقارنة بالـDOM**
  //
  // النسخة الأولى كانت بتقارن بـ`innerHTML` الحالي، ودي مقارنة **عمرها
  // ما بتنجح** — اتكشف ١٨ سبتمبر لما العقارات فضلت تختفي وترجع رغم
  // وجود الحارس:
  //   • `__on()` بيولّد معرّف جديد في كل نداء (`data-h-click="d1480"`
  //     ثم `d1481`)، فنفس الداتا بتطلع نص مختلف في كل رسم.
  //   • والمتصفح بيعيد صياغة الـHTML (علامات التنصيص، المسافات،
  //     `&amp;`)، فاللي بيتقري من الـDOM مابيطابقش اللي اتكتب أبدًا.
  //
  // فبنحفظ بصمة **اللي إحنا كتبناه** (بعد ما نشيل معرّفات `__on`)،
  // ونقارن الكتابة الجاية بيها. ومعاها عدد العناصر وقت الكتابة: لو
  // حاجة تانية ضافت/شالت عناصر بعدها، البصمة مابقتش بتوصف الـDOM
  // فبنكتب عادي.
  //
  // ⚠️ لما الكتابة بتتلغي، العناصر القديمة بتفضل بمعرّفاتها القديمة —
  // ودي لسه متسجّلة لأن الكنّاس في handlers.js بيشيل بس المعرّفات
  // اللي **مش** في الصفحة. والجديدة اللي ماتكتبتش بيكنسها هو.
  var ONID = /data-h-([\w-]+)="d\d+"/g;
  var MIN_LEN = 400;                       // الكتابات الصغيرة مابتعملش رعشة تستاهل
  var last = typeof WeakMap === 'function' ? new WeakMap() : null;
  function sig(html) {
    var n = html.replace(ONID, 'data-h-$1=""'), h = 0;
    for (var i = 0; i < n.length; i++) { h = ((h << 5) - h + n.charCodeAt(i)) | 0; }
    return n.length + ':' + h;
  }

  Object.defineProperty(Element.prototype, 'innerHTML', {
    configurable: true,
    enumerable: desc.enumerable,
    get: desc.get,
    set: function (value) {
      var html = String(value == null ? '' : value);
      var s = null;
      if (window.__silentRefresh) {
        try {
          // (٢) هيكل تحميل فوق محتوى موجود
          if (this.children.length && LOADING.test(html)) return;
          // (١) نفس اللي كتبناه آخر مرة، والعناصر ماحدش لمسها بعده
          if (last && html.length >= MIN_LEN) {
            var prev = last.get(this);
            s = sig(html);
            if (prev && prev.s === s && prev.n === this.childElementCount) return;
          }
        } catch (e) { /* أي مشكلة في المقارنة → نكتب عادي */ }
      }
      desc.set.call(this, value);
      if (last) {
        try {
          if (html.length >= MIN_LEN) last.set(this, { s: s || sig(html), n: this.childElementCount });
          else last.delete(this);
        } catch (e) { /* البصمة تحسين مش شرط */ }
      }
    },
  });

  // التمرير: لو الرسم حصل فعلاً أثناء تحديث خلفي، نرجّع المستخدم
  // لمكانه. من غير ده الصفحة بتقفز لفوق وهو بيقرا.
  var y = 0;
  document.addEventListener('scroll', function () {
    if (!window.__silentRefresh) y = window.scrollY || 0;
  }, { passive: true });
  var raf = window.requestAnimationFrame || function (f) { return setTimeout(f, 16); };
  setInterval(function () {
    if (!window.__silentRefresh) return;
    var before = window.scrollY || 0;
    raf(function () {
      var after = window.scrollY || 0;
      if (Math.abs(after - before) > 40 && before > 0) window.scrollTo(0, before);
      y = after;
    });
  }, 300);
})();
