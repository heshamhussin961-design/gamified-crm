/* ══════════════════════════════════════════════════════════════
 *  عين إظهار كلمة السر — على كل خانات الباسورد في النظام
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ **ليه:** الباسورد بيتكتب أعمى، والمستخدم اللي بيغلط حرف
 *  بيشوف «Invalid login credentials» ويفتكر إن الحساب نفسه فيه
 *  مشكلة. حصلت فعلاً على نسخة عميل يوم ١٨ سبتمبر ٢٠٢٦.
 *
 *  ⚠️ **الربط بالتفويض مش بـMutationObserver.** الخانات بتتولد جوه
 *  نوافذ بتتفتح وقت الحاجة، ومراقب على الصفحة كلها بيتكلف في كل
 *  رسمة (ممنوع في المشروع ده — شوف tools/lint_frontend.js).
 *  فبنربط عند أول `focusin` على الخانة: صفر تكلفة لحد ما المستخدم
 *  يقرب منها.
 *
 *  ⚠️ تحت CSP صارم: `addEventListener` بس، مفيش `onclick`.
 *
 *  ⚠️ الزرار `type="button"` عن قصد — من غيرها بيتحسب زرار إرسال
 *  جوه الفورم، فالضغط عليه كان هيبعت الفورم بدل ما يظهر الباسورد.
 */
(function () {
  'use strict';
  var SHOW = 'إظهار كلمة السر', HIDE = 'إخفاء كلمة السر';
  var EYE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/>' +
    '<path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>' +
    '<path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

  function attach(input) {
    if (!input || input.dataset.pwEye === '1') return;
    input.dataset.pwEye = '1';

    var btn = document.createElement('button');
    btn.type = 'button';                 // مش submit — شوف التعليق فوق
    btn.className = 'pw-eye-btn';
    btn.innerHTML = EYE;
    btn.title = SHOW;
    btn.setAttribute('aria-label', SHOW);
    btn.tabIndex = -1;                   // التنقل بالتاب يفضل بين الخانات
    btn.style.cssText = 'position:absolute;inset-block-start:50%;transform:translateY(-50%);' +
      'inset-inline-end:10px;background:none;border:0;padding:2px;cursor:pointer;' +
      'color:#94a3b8;display:flex;align-items:center;z-index:5;line-height:0';

    // الحاوية لازم تكون نسبية عشان الزرار يقع جوه الخانة
    var host = input.parentElement;
    if (!host) return;
    var pos = getComputedStyle(host).position;
    if (pos === 'static') host.style.position = 'relative';
    // مساحة للزرار عشان مايغطّيش آخر حرف
    var pad = (document.documentElement.dir === 'rtl') ? 'paddingLeft' : 'paddingRight';
    input.style[pad] = '38px';

    btn.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.innerHTML = show ? EYE_OFF : EYE;
      btn.title = show ? HIDE : SHOW;
      btn.setAttribute('aria-label', btn.title);
      // ⚠️ الرجوع للخانة بعد الضغط: من غيره المستخدم بيفقد مكان
      // المؤشر ويعيد كتابة الباسورد من الأول.
      try { input.focus({ preventScroll: true }); } catch (e) { input.focus(); }
    });
    host.appendChild(btn);
  }

  function scan(root) {
    (root || document).querySelectorAll('input[type="password"]').forEach(attach);
  }

  // أول تحميل + أي خانة يقرب منها المستخدم (نوافذ بتتفتح وقت الحاجة)
  document.addEventListener('focusin', function (e) {
    var t = e.target;
    if (t && t.tagName === 'INPUT' && t.type === 'password') attach(t);
  });
  // فتح نافذة بيخلي الخانة موجودة قبل ما حد يلمسها — بنمسح بعد أي ضغطة
  document.addEventListener('click', function () { setTimeout(scan, 120); });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { scan(); });
  } else { scan(); }
})();
