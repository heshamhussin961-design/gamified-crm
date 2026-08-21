/* ══════════════════════════════════════════════════════════════════
 *  ⚠️ مولّد آليًا — متعدّلش الملف ده بإيدك.
 *  المصدر: templates/admin.html
 *  الأداة:  node tools/convert_inline_handlers.js
 * ══════════════════════════════════════════════════════════════════
 *
 *  كل دالة هنا هي **نفس الكود** اللي كان مكتوب في `onclick="..."`
 *  بالحرف، ملفوف في دالة وبس. مفيش أي إعادة كتابة — عشان نقدر نعيد
 *  تركيب القالب الأصلي ونقارنه (`--verify`).
 *
 *  `this` جوّه الدوال دي = العنصر، لأن `handlers.js` بينادي
 *  بـ`.call(el, event)`.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  var H = (window.__H = window.__H || Object.create(null));
  var G = {
  1: function (event) { changeCurrency(this.value) },
  2: function (event) { toggleLang() },
  3: function (event) { openDemoModal() },
  4: function (event) { openDemoModal() },
  5: function (event) { updateROI() },
  6: function (event) { updateROI() },
  7: function (event) { setCurr('EGP') },
  8: function (event) { setCurr('AED') },
  9: function (event) { setCurr('USD') },
  10: function (event) { togglePeriod() },
  11: function (event) { openDemoModal('Core') },
  12: function (event) { openDemoModal('AI Suite') },
  13: function (event) { openDemoModal('Enterprise') },
  14: function (event) { openDemoModal() },
  15: function (event) { closeDemoModal() },
  16: function (event) { handleDemoSubmit(event) },
  };
  for (var k in G) H[k] = G[k];
})();
