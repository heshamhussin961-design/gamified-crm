// Session persistence backup — mirrors the Supabase session (localStorage) into a
// 30-day cookie and restores it on load, so users stay logged in even if the browser
// clears localStorage when closed. Page-agnostic: include this BEFORE any createClient.
(function () {
  var KEY = 'alsaeb-auth';
  var COOKIE = 'alsaeb_sess';
  function backup() {
    try {
      var raw = localStorage.getItem(KEY);
      if (raw) {
        document.cookie = COOKIE + '=' + encodeURIComponent(raw) +
          '; path=/; max-age=' + (60 * 60 * 24 * 30) + '; SameSite=Lax' +
          (location.protocol === 'https:' ? '; Secure' : '');
      }
    } catch (e) {}
  }
  function clearBackup() {
    document.cookie = COOKIE + '=; path=/; max-age=0; SameSite=Lax';
  }
  function restore() {
    try {
      if (localStorage.getItem(KEY)) return;
      var m = document.cookie.match(/(?:^|; )alsaeb_sess=([^;]+)/);
      if (m) localStorage.setItem(KEY, decodeURIComponent(m[1]));
    } catch (e) {}
  }
  window.backupSession = backup;
  window.clearSessionBackup = clearBackup;
  window.restoreSession = restore;

  // Restore immediately so any Supabase client created afterwards sees the session.
  restore();
  // Keep the cookie in sync with localStorage throughout the session.
  backup();
  setInterval(backup, 60000);
  document.addEventListener('visibilitychange', function () { if (document.hidden) backup(); });
  window.addEventListener('beforeunload', backup);
})();
