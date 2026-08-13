/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 1 من 9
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
// Apply saved theme BEFORE first paint to avoid flash
(function() {
  // الوضع الداكن هو الافتراضي — كان 'light' فالسيستم كان بيفتح أبيض دايماً
  const saved = localStorage.getItem('alsaeb_theme') || 'dark';
  document.documentElement.setAttribute('data-theme', saved);
})();
function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme') || 'dark';
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('alsaeb_theme', next);
  const icon = document.getElementById('theme-icon');
  const label = document.getElementById('theme-label');
  const btn = document.getElementById('theme-toggle-btn');
  // الأيقونة بتوضّح اللي هيحصل لو دوست تاني
  if (icon) icon.className = 'ti ' + (next === 'dark' ? 'ti-sun' : 'ti-moon');
  if (label) label.textContent = next === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح';
  if (btn) btn.title = next === 'dark' ? 'التحويل للوضع الفاتح' : 'التحويل للوضع الداكن';
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', next === 'dark' ? '#0a0a0a' : '#ffffff');
  // الرسوم البيانية محتاجة تتعاد رسمها بألوان الثيم الجديد
  if (typeof loadAccOverview === 'function' && !document.getElementById('acc-overview')?.classList.contains('hidden')) {
    try { loadAccOverview(); } catch (e) {}
  }
}
/* ─── طي القايمة الجانبية (محفوظ) ─── */
function _sbApply(collapsed) {
  document.documentElement.setAttribute('data-sidebar', collapsed ? 'collapsed' : 'expanded');
  const ic = document.getElementById('sb-collapse-icon');
  const bt = document.getElementById('sb-collapse-btn');
  const lb = document.getElementById('sb-collapse-label');
  // السهم بيشاور على اللي هيحصل — والواجهة RTL فالاتجاه معكوس
  if (ic) ic.className = 'ti ' + (collapsed ? 'ti-chevrons-left' : 'ti-chevrons-right');
  // النص ده بيتكتب بالـ JS بعد ما محرّك الترجمة يخلّص، والمراقب
  // بيشوف العُقد الجديدة بس — مش تغيير نص عقدة موجودة. فلازم
  // نختار اللغة هنا بنفسنا.
  const _en = (window.getLang && window.getLang() === 'en');
  const _lbl = collapsed
    ? (_en ? 'Expand menu' : 'فتح القايمة')
    : (_en ? 'Collapse menu' : 'طي القايمة');
  if (bt) bt.title = _lbl;
  if (lb) lb.textContent = _lbl;
  // نحمّل التلميحات من نص كل عنصر عشان تظهر وهي مطويّة
  document.querySelectorAll('#main-nav .sidebar-link').forEach(a => {
    if (!a.dataset.tip) {
      const sp = a.querySelector('span');
      if (sp) a.dataset.tip = sp.textContent.trim();
    }
  });
}
function toggleSidebarCollapse() {
  const now = document.documentElement.getAttribute('data-sidebar') === 'collapsed';
  const next = !now;
  try { localStorage.setItem('alsaeb_sidebar', next ? 'collapsed' : 'expanded'); } catch (e) {}
  _sbApply(next);
}
(function(){
  let v = 'expanded';
  try { v = localStorage.getItem('alsaeb_sidebar') || 'expanded'; } catch (e) {}
  document.documentElement.setAttribute('data-sidebar', v);
})();

document.addEventListener('DOMContentLoaded', () => {
  _sbApply(document.documentElement.getAttribute('data-sidebar') === 'collapsed');
  const t = document.documentElement.getAttribute('data-theme') || 'dark';
  const icon = document.getElementById('theme-icon');
  const label = document.getElementById('theme-label');
  const btn = document.getElementById('theme-toggle-btn');
  // الأيقونة توضّح اللي هيحصل لو دوست: في الداكن نوريه شمس (يروح للفاتح)
  if (icon) icon.className = 'ti ' + (t === 'dark' ? 'ti-sun' : 'ti-moon');
  if (label) label.textContent = t === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح';
  if (btn) btn.title = t === 'dark' ? 'التحويل للوضع الفاتح' : 'التحويل للوضع الداكن';
});
