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

  Object.defineProperty(Element.prototype, 'innerHTML', {
    configurable: true,
    enumerable: desc.enumerable,
    get: desc.get,
    set: function (value) {
      if (window.__silentRefresh) {
        var html = String(value == null ? '' : value);
        try {
          // (٢) هيكل تحميل فوق محتوى موجود
          if (this.children.length && LOADING.test(html)) return;
          // (١) نفس الناتج بالحرف
          if (desc.get.call(this) === html) return;
        } catch (e) { /* أي مشكلة في المقارنة → نكتب عادي */ }
      }
      desc.set.call(this, value);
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
