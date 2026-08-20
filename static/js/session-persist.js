// ⚠️ أمان (SEC-01): النسخة القديمة كانت بتحفظ access_token و
// refresh_token في كوكي `alsaeb_sess` عبر document.cookie — يعني
// JS يقدر يقراه (مش HttpOnly)، بيتبعت مع كل طلب، وعمره ٤٠٠ يوم. ده
// رفع أثر أي XSS بشكل خطير (سرقة الجلسة).
//
// دلوقتي: **بطّلنا النسخ نهائيًا**. بننقل أي نسخة قديمة لـlocalStorage
// مرة أخيرة (عشان محدش يتسجّل خروج فجأة)، وبعدين نمسح الكوكي الخطر
// خالص ومنكتبوش تاني. الجلسة بتفضل في localStorage (سلوك Supabase
// نفسه) — إزالة ده كليًا محتاجة جلسة خادمية (BFF) وده مشروع منفصل.
(function () {
  var KEY = 'alsaeb-auth';
  var COOKIE = 'alsaeb_sess';

  function killCookie() {
    document.cookie = COOKIE + '=; path=/; max-age=0; SameSite=Lax' +
      (location.protocol === 'https:' ? '; Secure' : '');
  }

  try {
    // نقل أخير من الكوكي القديم للـlocalStorage — عشان المستخدمين
    // اللي جلستهم كانت مخزّنة في الكوكي بس ما يطلعوش بره.
    if (!localStorage.getItem(KEY)) {
      var m = document.cookie.match(/(?:^|; )alsaeb_sess=([^;]+)/);
      if (m) { try { localStorage.setItem(KEY, decodeURIComponent(m[1])); } catch (e) {} }
    }
  } catch (e) {}

  killCookie();   // امسح الكوكي الخطر نهائيًا

  // دوال no-op — عشان أي كود قديم بينده الدوال دي ما يقعش.
  window.backupSession = function () {};
  window.restoreSession = function () {};
  window.hasSessionBackup = function () { return false; };
  window.clearSessionBackup = killCookie;
})();
