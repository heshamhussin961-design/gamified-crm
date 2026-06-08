// Session persistence backup — mirrors the Supabase session (localStorage) into a
// 400-day cookie and restores it on load, so users stay logged in even if the browser
// clears localStorage when closed. Page-agnostic: include this BEFORE any createClient.
(function () {
  var KEY = 'alsaeb-auth';
  var COOKIE = 'alsaeb_sess';

  function backup() {
    try {
      var raw = localStorage.getItem(KEY);
      if (raw) {
        var session = JSON.parse(raw);
        if (session && session.access_token) {
          // Store only essential fields to avoid exceeding the 4KB cookie size limit
          var compact = {
            access_token: session.access_token,
            refresh_token: session.refresh_token,
            expires_at: session.expires_at,
            token_type: session.token_type || 'bearer',
            user: session.user ? {
              id: session.user.id,
              email: session.user.email,
              role: session.user.role
            } : null
          };
          var value = JSON.stringify(compact);
          // 400 days = the maximum cookie lifetime modern browsers honour (Chrome caps here).
          document.cookie = COOKIE + '=' + encodeURIComponent(value) +
            '; path=/; max-age=' + (60 * 60 * 24 * 400) + '; SameSite=Lax' +
            (location.protocol === 'https:' ? '; Secure' : '');
        }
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
      if (m) {
        localStorage.setItem(KEY, decodeURIComponent(m[1]));
        console.log('Session successfully restored from cookie backup.');
      }
    } catch (e) {}
  }

  function hasBackup() {
    try {
      var m = document.cookie.match(/(?:^|; )alsaeb_sess=([^;]+)/);
      return !!m;
    } catch (e) {
      return false;
    }
  }

  window.backupSession = backup;
  window.clearSessionBackup = clearBackup;
  window.restoreSession = restore;
  window.hasSessionBackup = hasBackup;

  // Restore immediately so any Supabase client created afterwards sees the session.
  restore();
  // Keep the cookie in sync with localStorage throughout the session.
  backup();
  setInterval(backup, 20000);
  document.addEventListener('visibilitychange', function () { if (document.hidden) backup(); });
  window.addEventListener('beforeunload', backup);
})();

