/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 2 من 9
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
// Collapsible sidebar sections (persisted)
function toggleNavGroup(g) {
  const grp = document.getElementById('grp-' + g);
  const btn = document.querySelector('.sidebar-section[data-group="' + g + '"]');
  if (!grp || !btn) return;
  grp.classList.toggle('collapsed');
  btn.classList.toggle('collapsed');
  const st = JSON.parse(localStorage.getItem('alsaeb_navgroups') || '{}');
  st[g] = grp.classList.contains('collapsed');
  localStorage.setItem('alsaeb_navgroups', JSON.stringify(st));
}
document.addEventListener('DOMContentLoaded', () => {
  const groups = ['sales', 'realestate', 'marketing', 'wa', 'team', 'integrations', 'reports', 'settings'];
  let st = JSON.parse(localStorage.getItem('alsaeb_navgroups') || 'null');
  if (!st) st = { sales: false, realestate: false, marketing: true, wa: false, team: true, integrations: true, reports: true, settings: true };
  groups.forEach(g => {
    const grp = document.getElementById('grp-' + g);
    const btn = document.querySelector('.sidebar-section[data-group="' + g + '"]');
    if (!grp || !btn) return;
    if (st[g]) { grp.classList.add('collapsed'); btn.classList.add('collapsed'); }
  });
  const active = document.querySelector('.sidebar-link.active');
  if (active) {
    const grp = active.closest('.nav-group');
    if (grp && grp.classList.contains('collapsed')) {
      grp.classList.remove('collapsed');
      const g = grp.id.replace('grp-', '');
      const btn = document.querySelector('.sidebar-section[data-group="' + g + '"]');
      if (btn) btn.classList.remove('collapsed');
    }
  }
});
