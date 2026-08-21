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
  1: function (event) { toggleLang() },
  2: function (event) { toggleTheme() },
  3: function (event) { cityZoom(1.25) },
  4: function (event) { cityZoom(0.8) },
  5: function (event) { centerOnPlayer() },
  6: function (event) { if(event.target===this)closeClaimToast() },
  7: function (event) { closeClaimToast() },
  8: function (event) { if(event.target===this)closeMsModal() },
  9: function (event) { driveToOpenModal() },
  10: function (event) { closeMsModal() },
  };
  for (var k in G) H[k] = G[k];
})();
