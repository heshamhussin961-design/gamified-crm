/*
 * freeze-watch.js — كاشف تجميد الواجهة (تشخيصي، مؤقت).
 *
 * بيراقب نبض القلب في الخيط الرئيسي: لو الخيط اتقفل أكتر من عتبة
 * معيّنة (تجميد)، بيبلّغ /api/_clientlog بمدة التجميد + آخر عملية
 * كانت شغّالة + الشاشة الظاهرة. مبيغيّرش أي سلوك — قراءة بس.
 *
 * الهدف: نعرف بالضبط أنهي عملية بتعطّل عند إضافة/تعديل ليد بدل
 * التخمين. يتشال بعد ما نلاقي السبب.
 */
(function () {
  'use strict';
  var THRESH = 1500;          // تجميد أطول من كده يتبلّغ (مللي ثانية)
  var last = Date.now();
  var reportedAt = 0;

  // آخر عملية بدأت — بيحطّها الكود المُراقَب عبر window.__mark
  window.__op = 'idle';
  window.__mark = function (label) { window.__op = label + ''; };

  // آخر طلب شبكة (fetch) — عشان نعرف إيه اللي اتنده قبل التجميد
  var lastFetch = '';
  try {
    var _f = window.fetch;
    if (_f) {
      window.fetch = function (input, init) {
        try {
          var u = (typeof input === 'string') ? input : (input && input.url) || '';
          var m = (init && init.method) || (input && input.method) || 'GET';
          lastFetch = m + ' ' + u.replace(/^https?:\/\/[^/]+/, '');
        } catch (e) {}
        return _f.apply(this, arguments);
      };
    }
  } catch (e) {}

  function currentView() {
    try {
      var v = document.querySelector('.view:not(.hidden)');
      return (v && v.getAttribute('data-view')) || 'unknown';
    } catch (e) { return 'unknown'; }
  }

  function report(gap) {
    try {
      var body = JSON.stringify({
        kind: 'freeze', frozen_ms: gap, op: window.__op,
        view: currentView(), last_fetch: lastFetch,
        lang: (function () { try { return localStorage.getItem('alsaeb_lang') || 'ar'; } catch (e) { return '?'; } })(),
        page: location.pathname, at: new Date().toISOString()
      });
      // sendBeacon مبيتأثرش بالتجميد ومبيحتاجش رد
      if (navigator.sendBeacon) navigator.sendBeacon('/api/_clientlog', body);
      else { var x = new XMLHttpRequest(); x.open('POST', '/api/_clientlog', true); x.send(body); }
    } catch (e) {}
  }

  setInterval(function () {
    var now = Date.now();
    var gap = now - last;
    last = now;
    // الفجوة الكبيرة = الخيط الرئيسي كان مقفول طول المدة دي
    if (gap > THRESH && now - reportedAt > 3000) {
      reportedAt = now;
      report(gap);
    }
  }, 500);
})();
