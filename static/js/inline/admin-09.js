/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 9 من 9
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ الترتيب والمكان **مهمّين**: الملف ده بيتحمّل من غير `defer`
 *  وفي نفس مكانه القديم بالظبط في القالب. البلوك IIFE بيشتغل
 *  فورًا وممكن يلمس عناصر فوقه في الصفحة — أي نقل أو دمج مع
 *  بلوك تاني بيغيّر حالة الـDOM وقت التشغيل.
 *
 *  السبب: `script-src-elem` كان بيتخالف على /admin، وده بيمنع
 *  شيل `unsafe-inline` من الـCSP. المحتوى اتنقل حرفيًا.
 * ══════════════════════════════════════════════════════════════ */
// txm-page-fix — تفاصيل العملية كصفحة جوه <main> مش كارت
(function () {
  function relocate(ov) {
    var mainEl = document.querySelector('main');
    if (!mainEl || ov.parentNode === mainEl) return;
    mainEl.appendChild(ov);
    if (!ov.querySelector('.txm-back')) {
      var box = ov.querySelector('.txm-box') || ov;
      var bar = document.createElement('div');
      bar.className = 'txm-back';
      bar.innerHTML = '<button type="button">\u2190 رجوع للعمليات</button>';
      bar.querySelector('button').onclick = function () { ov.remove(); };
      box.insertBefore(bar, box.firstChild);
    }
  }
  var obs = new MutationObserver(function (muts) {
    muts.forEach(function (m) {
      (m.addedNodes || []).forEach(function (n) {
        if (n.nodeType === 1 && n.classList && n.classList.contains('txm-overlay')) {
          try { relocate(n); } catch (e) {}
        }
      });
    });
  });
  try { obs.observe(document.body, { childList: true }); } catch (e) {}
})();
