/* ══════════════════════════════════════════════════════════════════
 *  لوحة الأوامر — Ctrl+K
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ المشكلة اللي بيحلها:
 *
 *  النظام فيه ٢٧ شاشة، ومفيش أي بحث شامل. عشان تدوّر على عميل
 *  برقمه لازم: تفتح الشاشة الصح، تستنى تحمّل، تكتب في خانة البحث
 *  بتاعتها. وده أكتر فعل بيتكرر في اليوم.
 *
 *  وفي الـSPA كلها كان فيه **مستمعين اتنين بس** للكيبورد. يعني
 *  البرنامج كله ماوس، على شاشة الموظف قاعد قدامها ٨ ساعات.
 *
 *  ─── القرارات ───
 *
 *  • ملف مستقل مش جزء من `static/js/app/`. الأجزاء دي لازم تفضل
 *    بتلزق للأصل بايت ببايت (`npm run split:check`)، وده كود جديد
 *    مالوش علاقة بالتقسيمة.
 *
 *  • مفيش `onclick` ولا `<script>` جوّاني — الصفحة تحت CSP صارمة.
 *    العناصر بتتبني بـ`createElement` والربط بـ`addEventListener`،
 *    وده مسموح تمامًا (الـCSP بيمنع السمات والبلوكات الجوّانية بس).
 *
 *  • الشاشات بتتفلتر بـ`roleAllows` — نفس الدالة اللي بتفلتر
 *    القايمة الجانبية. من غير كده اللوحة كانت هتبقى باب خلفي
 *    لشاشات الموظف مايشوفهاش.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var OPEN_KEY = 'k';
  var DEBOUNCE_MS = 220;
  var MAX_LEADS = 8;

  var root = null, input = null, list = null;
  var items = [];
  var active = 0;
  var lastFocus = null;
  var searchTimer = null;
  var reqSeq = 0;

  // الحركة بتتلغى لو المستخدم طالب تقليلها من إعدادات نظامه.
  function motionOk() {
    try {
      return !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (e) { return true; }
  }

  function escHtml(s) {
    var d = document.createElement('div');
    d.textContent = (s == null ? '' : String(s));
    return d.innerHTML;
  }

  // ─── الشاشات المتاحة للمستخدم ده ───
  function screenItems() {
    var out = [];
    if (typeof NAV_TABS !== 'object' || !NAV_TABS) return out;
    Object.keys(NAV_TABS).forEach(function (sec) {
      var group = NAV_TABS[sec];
      (group.tabs || []).forEach(function (t) {
        // نفس فلتر القايمة الجانبية — اللوحة مش باب خلفي.
        if (typeof roleAllows === 'function' && !roleAllows(t.v)) return;
        out.push({
          type: 'screen',
          label: t.t,
          sub: group.label || '',
          run: function () { if (typeof navigate === 'function') navigate(t.v); }
        });
      });
    });
    return out;
  }

  function matches(item, q) {
    if (!q) return true;
    return (item.label + ' ' + (item.sub || '')).toLowerCase().indexOf(q) !== -1;
  }

  function render() {
    list.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'cmdk-empty';
      empty.textContent = 'مفيش نتيجة';
      list.appendChild(empty);
      return;
    }
    items.forEach(function (it, i) {
      var row = document.createElement('div');
      row.className = 'cmdk-row';
      row.setAttribute('role', 'option');
      row.id = 'cmdk-opt-' + i;
      row.innerHTML =
        '<span class="cmdk-ico">' + (it.type === 'lead' ? '\u{1F464}' : '\u{1F9ED}') + '</span>' +
        '<span class="cmdk-main">' +
          '<span class="cmdk-label">' + escHtml(it.label) + '</span>' +
          (it.sub ? '<span class="cmdk-sub">' + escHtml(it.sub) + '</span>' : '') +
        '</span>' +
        '<span class="cmdk-kind">' + (it.type === 'lead' ? 'ليد' : 'شاشة') + '</span>';
      row.addEventListener('mouseenter', function () { active = i; paintActive(); });
      row.addEventListener('click', function () { choose(i); });
      list.appendChild(row);
    });
    paintActive();
  }

  function paintActive() {
    var rows = list.querySelectorAll('.cmdk-row');
    for (var i = 0; i < rows.length; i++) {
      var on = (i === active);
      rows[i].classList.toggle('is-active', on);
      rows[i].setAttribute('aria-selected', on ? 'true' : 'false');
      if (on) {
        input.setAttribute('aria-activedescendant', 'cmdk-opt-' + i);
        if (rows[i].scrollIntoView) rows[i].scrollIntoView({ block: 'nearest' });
      }
    }
  }

  function choose(i) {
    var it = items[i];
    if (!it) return;
    close();
    try { it.run(); } catch (e) { }
  }

  function refresh() {
    var q = (input.value || '').trim().toLowerCase();
    items = screenItems().filter(function (it) { return matches(it, q); });
    active = 0;
    render();

    clearTimeout(searchTimer);
    // ⚠️ حرفين على الأقل — من غير الحد ده كل ضغطة زرار بتبعت طلب
    // بحث على آلاف الليدز، والنتيجة بتوصل بعد ما المستخدم يكمّل.
    if (q.length < 2) return;

    searchTimer = setTimeout(function () {
      var seq = ++reqSeq;
      if (typeof api !== 'function') return;
      api('/api/leads?search=' + encodeURIComponent(q) + '&limit=' + MAX_LEADS)
        .then(function (r) {
          // ⚠️ رد قديم ممكن يوصل بعد رد أحدث (سباق شبكة). من غير
          // الفحص ده المستخدم بيشوف نتايج كلمة كتبها ومسحها.
          if (seq !== reqSeq || !root) return;
          var leads = (r && (r.leads || r.data)) || [];
          if (!leads.length) return;
          leads.slice(0, MAX_LEADS).forEach(function (l) {
            items.push({
              type: 'lead',
              label: l.name || 'بدون اسم',
              sub: l.phone || '',
              run: function () {
                if (typeof openLeadDetail === 'function') openLeadDetail(l.id);
              }
            });
          });
          render();
        })
        .catch(function () { /* البحث الفرعي فشل — الشاشات لسه شغّالة */ });
    }, DEBOUNCE_MS);
  }

  function open() {
    if (root) return;
    lastFocus = document.activeElement;

    root = document.createElement('div');
    root.className = 'cmdk-backdrop' + (motionOk() ? ' cmdk-anim' : '');
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    root.setAttribute('aria-label', 'بحث وتنقل سريع');

    var box = document.createElement('div');
    box.className = 'cmdk-box';

    input = document.createElement('input');
    input.className = 'cmdk-input';
    input.type = 'text';
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-expanded', 'true');
    input.setAttribute('aria-controls', 'cmdk-list');
    input.setAttribute('aria-autocomplete', 'list');
    input.placeholder = 'اكتب اسم شاشة، أو اسم أو رقم عميل...';
    input.setAttribute('aria-label', 'اكتب اسم شاشة، أو اسم أو رقم عميل');

    list = document.createElement('div');
    list.className = 'cmdk-list';
    list.id = 'cmdk-list';
    list.setAttribute('role', 'listbox');

    var hint = document.createElement('div');
    hint.className = 'cmdk-hint';
    hint.textContent = 'اسهم لأعلى وأسفل للتنقل · Enter للفتح · Esc للخروج';

    box.appendChild(input);
    box.appendChild(list);
    box.appendChild(hint);
    root.appendChild(box);
    document.body.appendChild(root);

    root.addEventListener('click', function (e) { if (e.target === root) close(); });
    input.addEventListener('input', refresh);
    input.addEventListener('keydown', onKeys);

    refresh();
    input.focus();
  }

  function close() {
    if (!root) return;
    clearTimeout(searchTimer);
    reqSeq++;
    root.remove();
    root = input = list = null;
    items = [];
    // رجّع التركيز لمكانه — مستخدم الكيبورد بيضيع من غير كده.
    try { if (lastFocus && lastFocus.focus) lastFocus.focus(); } catch (e) { }
    lastFocus = null;
  }

  function onKeys(e) {
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (items.length) { active = (active + 1) % items.length; paintActive(); }
      return;
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (items.length) { active = (active - 1 + items.length) % items.length; paintActive(); }
      return;
    }
    if (e.key === 'Enter') { e.preventDefault(); choose(active); }
  }

  document.addEventListener('keydown', function (e) {
    if (!(e.ctrlKey || e.metaKey)) return;
    if ((e.key || '').toLowerCase() !== OPEN_KEY) return;
    e.preventDefault();
    if (root) { close(); } else { open(); }
  });

  // زرار ظاهر كمان — الاختصار لوحده مش اكتشاف.
  // ⚠️ محدش بيكتشف Ctrl+K من نفسه. من غير الزرار ده الميزة موجودة
  // لواحد بس: اللي كتبها.
  document.addEventListener('DOMContentLoaded', function () {
    var btn = document.getElementById('cmdk-open');
    if (btn) btn.addEventListener('click', open);
  });

  window.openCommandPalette = open;
})();
