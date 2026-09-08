/* ══════════════════════════════════════════════════════════════════
 *  تراجع بدل «هل أنت متأكد؟»
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ المشكلة اللي بيحلها:
 *
 *  في الواجهة ٤٠ نداء لـ`confirm()` و`prompt()` الأصليين، و**صفر**
 *  تراجع في النظام كله.
 *
 *  والاتنين غلط مع بعض:
 *
 *    • `confirm()` نافذة نظام. شكلها وحش على الموبايل، بتقفل
 *      الصفحة كلها، مالهاش علاقة بتصميم البرنامج، ومش قابلة
 *      للترجمة ولا للتنسيق.
 *
 *    • وأهم من الشكل: هي **ضغطة زيادة على كل عملية صح** عشان
 *      تحمي من الغلط النادر. الموظف بيدوس «تمام» ٥٠ مرة في اليوم
 *      من غير ما يقرا، وأول ما يغلط بجد بيبقى داس عليها بنفس
 *      السرعة. يعني بتاخد وقت من كل الناس وبتحمي من ولا حاجة.
 *
 *  ─── الطريقة ───
 *
 *  الفعل بيحصل **على طول** في الواجهة، والنداء الحقيقي بيتأجّل
 *  شوية. في المدة دي فيه شريط فيه «تراجع». لو المستخدم داس، النداء
 *  مابيحصلش خالص — مش بنرجّع حاجة اتمسحت، إحنا بنمنعها من الأول.
 *
 *  ده مهم: معناه إن الميزة دي **مش محتاجة أي مسار استرجاع في
 *  السيرفر**. أي فعل خطر يقدر يستخدمها من غير هجرة ولا endpoint.
 *
 *  ─── الحالة الصعبة ───
 *
 *  لو المستخدم قفل التاب أو نقل لصفحة تانية والمهلة لسه شغّالة،
 *  الفعل كان هيضيع في صمت — الموظف شايف إنه اتمسح والسيرفر
 *  مايعرفش. فبننفّذ كل المؤجّل فورًا عند إخفاء الصفحة.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var DEFAULT_DELAY = 6000;
  var pending = [];          // [{timer, run, done}]

  function motionOk() {
    try {
      return !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (e) { return true; }
  }

  function host() {
    var h = document.getElementById('undo-host');
    if (!h) {
      h = document.createElement('div');
      h.id = 'undo-host';
      h.className = 'undo-host';
      // ⚠️ `polite` مش `assertive`: الشريط ده مش طارئ، وقارئ الشاشة
      // مالوش لازمة يقطع اللي بيقوله عشانه. و`aria-live` بيخلّي
      // الرسالة تتقري من غير ما التركيز يتسرق من المستخدم.
      h.setAttribute('aria-live', 'polite');
      document.body.appendChild(h);
    }
    return h;
  }

  function flushAll() {
    // نسخة — `settle` بيعدّل المصفوفة وهي بتتلف عليها
    pending.slice().forEach(function (p) { settle(p, true); });
  }

  function settle(p, runIt) {
    if (p.done) return;
    p.done = true;
    clearTimeout(p.timer);
    var i = pending.indexOf(p);
    if (i !== -1) pending.splice(i, 1);
    if (p.bar && p.bar.remove) p.bar.remove();
    if (runIt) {
      try { p.run(); } catch (e) { }
    }
  }

  /**
   * ينفّذ فعل خطر مع فرصة تراجع.
   *
   * @param {Object} o
   * @param {string} o.text      اللي بيتقال للمستخدم («الليد اتمسح»)
   * @param {Function} o.run     النداء الحقيقي — بيتأجّل
   * @param {Function} [o.onUndo] بيتنادى لو المستخدم تراجع (رجّع الصف مثلاً)
   * @param {number} [o.delayMs] المهلة
   */
  function undoAction(o) {
    if (!o || typeof o.run !== 'function') return;
    var delay = o.delayMs || DEFAULT_DELAY;

    var bar = document.createElement('div');
    bar.className = 'undo-bar' + (motionOk() ? ' undo-anim' : '');

    var msg = document.createElement('span');
    msg.className = 'undo-msg';
    msg.textContent = o.text || 'تم';

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'undo-btn';
    btn.textContent = 'تراجع';
    btn.setAttribute('aria-label', 'تراجع عن: ' + (o.text || 'الإجراء'));

    var meter = document.createElement('span');
    meter.className = 'undo-meter';
    if (motionOk()) meter.style.animationDuration = delay + 'ms';

    bar.appendChild(msg);
    bar.appendChild(btn);
    bar.appendChild(meter);
    host().appendChild(bar);

    var p = { bar: bar, run: o.run, done: false, timer: null };
    p.timer = setTimeout(function () { settle(p, true); }, delay);
    pending.push(p);

    btn.addEventListener('click', function () {
      settle(p, false);                       // النداء الحقيقي مابيحصلش
      try { if (o.onUndo) o.onUndo(); } catch (e) { }
      if (typeof window.toast === 'function') window.toast('اترجع ↩️');
    });
  }

  // ⚠️ من غير ده الفعل بيضيع لو التاب اتقفل والمهلة شغّالة:
  // الموظف شايف إنه اتمسح، والسيرفر مايعرفش حاجة.
  window.addEventListener('pagehide', flushAll);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') flushAll();
  });

  window.undoAction = undoAction;
  window.undoFlushAll = flushAll;
  window.undoPendingCount = function () { return pending.length; };
})();
