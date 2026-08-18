/* rdWatch — مراقب DOM آمن ضد التجمّد.
 *
 * المشكلة اللي بيحلّها: الصفحة فيها ٩ مراقبات DOM، ستة منهم على
 * `document.body` بـ`subtree:true`، وكلهم **بيعدّلوا** الـDOM جوّه
 * الـcallback (بيحقنوا عمود ترقيم، بيبدّلوا innerHTML، بيضيفوا أزرار).
 * فتعديل أي واحد بيوقظ الباقي، وتعديلهم بيوقظه — موجات لا نهائية
 * كل ١٦ مللي (rAF) على صفحة فيها آلاف العناصر = تهنيج.
 *
 * الحمايات (نفس اللي اتعملت في `emoji-icons.js`، بس مركزّة هنا عشان
 * كل المراقبات تبقى على نفس المستوى بدل ما واحد محمي والباقي لأ):
 *   ١. تهدئة ١٥٠ مللي بدل rAF — بتلمّ موجة المراقبين التانيين في نداء واحد.
 *   ٢. فصل المراقب وقت تنفيذ الـcallback — مانوقظش نفسنا بتعديلنا.
 *   ٣. قاطع دائرة: أكتر من ٤٠ تشغيلة في ٤ ثواني = حلقة، نطفي المراقب.
 *      الصفحة بتفضل شغّالة (بأثر بصري ناقص) بدل ما تتجمّد.
 *
 * الاستخدام:  rdWatch(target, {childList:true,subtree:true}, fn)
 * بترجّع المراقب (أو null لو فشل) — مافيش داعي تتعامل معاه.
 */
(function () {
  'use strict';
  window.rdWatch = function (target, opts, fn) {
    if (!target || typeof fn !== 'function') return null;
    var timer = null, dead = false, hits = 0, winStart = Date.now(), obs;
    try {
      obs = new MutationObserver(function () {
        if (dead || timer) return;
        timer = setTimeout(flush, 150);
      });
    } catch (e) { return null; }
    function flush() {
      timer = null;
      var now = Date.now();
      if (now - winStart > 4000) { winStart = now; hits = 0; }
      if (++hits > 40) { dead = true; obs.disconnect(); return; }   // قاطع الدائرة
      obs.disconnect();
      try { fn(); } catch (e) { /* الطبقة دي ما تكسرش الصفحة */ }
      if (!dead) { try { obs.observe(target, opts); } catch (e) {} }
    }
    try { obs.observe(target, opts); } catch (e) { return null; }
    return obs;
  };
})();
