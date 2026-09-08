/* ══════════════════════════════════════════════════════════════════
 *  قواميس الترجمة — بتتحمّل **بس لو اللغة إنجليزي**
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ المشكلة اللي بيحلها:
 *
 *  الستة قواميس دي كانوا وسوم `<script>` عادية في آخر الصفحة —
 *  يعني بيتحمّلوا **لكل مستخدم في كل فتحة**:
 *
 *      i18n-dict.js          ٧٨ ك
 *      i18n-dict-full.js     ٤١ ك
 *      i18n-dict-pages.js    ٣٥ ك
 *      i18n-dict-server.js   ٢١ ك
 *      i18n-dict-extra.js     ٨ ك
 *      i18n-dict-ui.js        ٨ ك
 *      ─────────────────────────
 *                           ١٩١ ك
 *
 *  والاستخدام الوحيد ليهم هو الترجمة للإنجليزي. الافتراضي عربي
 *  (`getLang()` بيرجّع 'ar' غير لو المستخدم بدّل بنفسه)، والفريق
 *  كله بيشتغل عربي. يعني ١٩١ كيلوبايت بتتنقل وتتحلّل في كل فتحة
 *  صفحة لميزة الأغلبية العظمى مابتفتحهاش أبدًا.
 *
 *  ─── ليه التأجيل آمن هنا بالذات ───
 *
 *  `toggleLang` بيعمل `location.reload()` بعد ما يكتب اللغة في
 *  `localStorage` (شوف `static/js/i18n.js`). يعني التبديل للإنجليزي
 *  بيعدّي على تحميل صفحة كامل — واللي بعده `getLang()` بيرجّع 'en'
 *  والقواميس بتتحمّل عادي.
 *
 *  فمفيش أي حالة يكون فيها المستخدم إنجليزي والقواميس مش موجودة.
 *
 *  ─── نفس نمط `ensureLib` ───
 *
 *  المشروع بيأجّل `xlsx.min.js` (٨٦١ ك) بنفس الفكرة بالظبط: مكتبة
 *  كبيرة لميزة معظم الجلسات مابتفتحهاش. ده تطبيق لنفس المبدأ على
 *  أكبر كتلة باقية.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  // الترتيب مهم: `i18n-dict.js` بيعمل **إسناد** لـ`window.I18N_AR_EN`،
  // والباقي بيعمل `Object.assign` عليه. لو اتقلب، الأول بيدهس الباقي.
  var DICTS = [
    '/static/js/i18n-dict.js',
    '/static/js/i18n-dict-extra.js',
    '/static/js/i18n-dict-ui.js',
    '/static/js/i18n-dict-full.js',
    '/static/js/i18n-dict-pages.js',
    '/static/js/i18n-dict-server.js',
    // ⚠️ ده قاموس المحرّك القديم (`static/i18n.js`) — ١٢١ كيلوبايت،
    // أكبر ملف مفرد في الصفحة بعد `supabase.js`. كان `defer` بس
    // برضه بيتحمّل لكل مستخدم. استخدامه كله محمي بـ
    // `if (window.I18N_EXTRA)`، فغيابه بالنسبة للعربي مالوش أثر.
    '/static/i18n_extra.js',
  ];

  function isEnglish() {
    try {
      return localStorage.getItem('alsaeb_lang') === 'en';
    } catch (e) {
      // متصفح مقفّل فيه التخزين — العربي هو الافتراضي، فمفيش تحميل.
      return false;
    }
  }

  function loadOne(src) {
    return new Promise(function (resolve) {
      var s = document.createElement('script');
      s.src = src;
      s.async = false;          // الترتيب لازم يتحفظ
      s.onload = function () { resolve(true); };
      // ⚠️ الفشل مايكسرش الصفحة. القاموس ناقص = نص عربي بدل
      // إنجليزي — وده أوحش من فراغ، بس أحسن بكتير من صفحة واقفة.
      s.onerror = function () { resolve(false); };
      document.head.appendChild(s);
    });
  }

  function loadAll() {
    var chain = Promise.resolve();
    DICTS.forEach(function (src) {
      chain = chain.then(function () { return loadOne(src); });
    });
    return chain.then(function () {
      // `DICT` جوّه المحرّك اتقرا قبل ما القواميس توصل، فلازم
      // يعيد قراءتها ويعيد التطبيق.
      if (typeof window.__i18nRefresh === 'function') window.__i18nRefresh();
      // المحرّك القديم بيكاشش خريطة عربي→إنجليزي. لازم تتبطّل عشان
      // تتبني تاني بالقاموس اللي لسه وصل.
      if (typeof window.__i18nExtraArrived === 'function') window.__i18nExtraArrived();
    });
  }

  if (isEnglish()) {
    loadAll();
  }

  // متاحة لأي حد عايز يحمّلهم من غير إعادة تحميل الصفحة.
  window.ensureI18nDicts = function () {
    if (!window.__i18nDictsPromise) window.__i18nDictsPromise = loadAll();
    return window.__i18nDictsPromise;
  };
})();
