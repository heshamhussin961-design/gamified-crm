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
  1: function (event) { location.href='/agent' },
  2: function (event) { window.toggleMic() },
  3: function (event) { window.toggleLang && window.toggleLang() },
  4: function (event) { window.__photoFilter('none') },
  5: function (event) { window.__photoFilter('warm') },
  6: function (event) { window.__photoFilter('cool') },
  7: function (event) { window.__photoFilter('bw') },
  8: function (event) { window.__photoFilter('sepia') },
  9: function (event) { window.__takePhoto() },
  10: function (event) { window.__closePhotoMode() },
  11: function (event) { window.__closeNpcChat() },
  12: function (event) { if(event.key==='Enter')window.__sendNpcMessage() },
  13: function (event) { window.__sendNpcMessage() },
  14: function (event) { document.getElementById('custom-panel').style.display='none' },
  15: function (event) { document.getElementById('quick-travel').style.display='none' },
  16: function (event) { document.getElementById('recap-overlay').style.display='none' },
  17: function (event) { window.closeModal('crm-modal') },
  18: function (event) { window.closeModal('lb-modal') },
  19: function (event) { window.closeModal('garage-modal') },
  20: function (event) { window.closeModal('break-modal') },
  21: function (event) { window.closeModal('break-modal') },
  };
  for (var k in G) H[k] = G[k];
})();
