/* ══════════════════════════════════════════════════════════════
 *  تحميل البيانات — لمالك النظام وحده
 * ══════════════════════════════════════════════════════════════
 *
 *  طلب حسين (٧ سبتمبر ٢٠٢٦): «أي حد يضيف عادي، بس ميحملش أي داتا
 *  من السيستم». يعني الإضافة والتعديل زي ما هما، والتصدير يتشال من
 *  كل الرتب ما عدا المالك.
 *
 *  ─── ليه ملف واحد بدل ما نعدّل كل زرار ───
 *
 *  التصدير متفرّق في ٧ ملفات واجهة (ليدز، حضور، ملاك، عمليات،
 *  تقارير، حسابات...) وكل واحد بيبني الملف في المتصفح من داتا
 *  موجودة على الشاشة أصلاً — يعني **السيرفر مايقدرش يمنعه**.
 *  إخفاء زرار زرار معناه إن أي زرار جديد بكرة هيفلت من غير ما حد
 *  ياخد باله. المنع هنا في مكان واحد، وبيمسك:
 *
 *    ١. الدوال العامة للتصدير (`window.exportLeadsCsv` وإخواتها)
 *    ٢. أي زرار معالجه بينده واحدة منهم — بيتخفي من الشجرة
 *    ٣. أي `<a download>` (رابط تحميل مباشر)
 *
 *  ⚠️ **الإخفاء مش هو المنع.** التصديرات اللي ليها مسار سيرفر
 *  (`/api/admin/leads/export` و`/api/accounts/transactions.csv`)
 *  متقفلة في السيرفر كمان بـ`require_data_owner`. اللي بيتبني في
 *  المتصفح مالوش غير الحاجز ده — واللي بيفتح devtools ويستدعي
 *  الدالة بنفسه مش هننكر إننا مش قافلينه، بس هو ساعتها بيقرا داتا
 *  هو أصلاً شايفها على الشاشة.
 * ══════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  // أسماء دوال التصدير في كل ملفات الواجهة
  var EXPORT_FNS = [
    'exportLeadsCsv', 'exportLeadsPDF', 'exportLeadsXlsx',
    'exportOwnersCSV', 'exportOwnersPDF',
    'exportAttendanceCsv', 'exportAttendancePDF', 'exportAttendanceXlsx',
    'exportTransactionsCSV', 'exportTransactionsPDF',
    'exportStaffReport', 'exportMasterReport', 'exportKpiReport',
    'exportMasterReportPDF', 'exportMasterReportXlsx', 'exportMonthlyPDF', 'exportMonthlyXlsx', 'exportTeamPDF',
    'downloadReport', 'exportSelected', 'exportCSV', 'exportPDF', 'exportXlsx',
  ];

  function canDownload() {
    try {
      var u = window.currentUser || {};
      var p = u.perms || {};
      if (typeof p.downloads === 'boolean') return p.downloads;
      // سيرفر قديم مكاشش: الدور هو الاحتياطي، والافتراضي مقفول
      var e = u.employee || u;
      return (e && e.role) === 'owner';
    } catch (err) {
      return false;
    }
  }
  window.canDownloadData = canDownload;

  function deny() {
    var msg = '🔒 تحميل البيانات لمالك النظام وحده';
    if (typeof window.toast === 'function') window.toast(msg, 'error');
    return false;
  }

  // ① الدوال نفسها — الغلاف بيفضل شغّال حتى لو حد ناداها من الكونسول
  function wrap() {
    EXPORT_FNS.forEach(function (name) {
      var fn = window[name];
      if (typeof fn !== 'function' || fn.__guarded) return;
      var guarded = function () {
        if (!canDownload()) return deny();
        return fn.apply(this, arguments);
      };
      guarded.__guarded = true;
      try { window[name] = guarded; } catch (e) { /* غير قابلة للكتابة */ }
    });
  }

  // ② الزراير اللي معالجها بينده تصدير + روابط التحميل المباشرة
  function hideDownload(el) {
    if (el.classList.contains('hidden')) return;
    el.setAttribute('data-download-hidden', '1');
    el.classList.add('hidden');
  }
  function hideButtons(root) {
    var scope = (root && root.querySelectorAll) ? root : document;
    if (canDownload()) {
      // Only undo our own pre-login hiding. Other UI conditions stay intact.
      scope.querySelectorAll('[data-download-hidden]').forEach(function (el) {
        el.removeAttribute('data-download-hidden');
        el.classList.remove('hidden');
      });
      return;
    }
    var H = window.__H || {};
    try {
      scope.querySelectorAll('[data-h-click]').forEach(function (el) {
        var h = H[el.getAttribute('data-h-click')];
        if (!h) return;
        var src = String(h);
        for (var i = 0; i < EXPORT_FNS.length; i++) {
          if (src.indexOf(EXPORT_FNS[i]) !== -1) { hideDownload(el); return; }
        }
      });
      scope.querySelectorAll('a[download]').forEach(function (a) {
        hideDownload(a);
      });
    } catch (e) { /* مايوقفش الصفحة */ }
  }

  // ③ آخر حاجز: أي دوسة على رابط تحميل بتتلغي
  document.addEventListener('click', function (ev) {
    if (canDownload()) return;
    var a = ev.target && ev.target.closest && ev.target.closest('a[download]');
    if (a) { ev.preventDefault(); ev.stopPropagation(); deny(); }
  }, true);

  function run() { wrap(); hideButtons(document); }
  document.addEventListener('crm-permissions-ready', run);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run);
  } else {
    run();
  }
  // الواجهة بترسم شاشاتها بعد الدخول، فبنعيد الفحص مع كل رسم.
  // rAF مجمّعة زي محرّك الترجمة — الرندر الواحد بيولّد عشرات
  // التعديلات، والمرور الكامل مع كل واحدة كان هيعطّل الصفحة.
  var queued = false;
  new MutationObserver(function () {
    if (queued || canDownload()) return;
    queued = true;
    (window.requestAnimationFrame ? window.requestAnimationFrame.bind(window)
                                  : function (f) { setTimeout(f, 0); })(function () {
      queued = false;
      wrap();
      hideButtons(document);
    });
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
