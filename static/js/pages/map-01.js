/* ══════════════════════════════════════════════════════════
 *  اتستخرج من templates/map.html — بلوك 1 من 2
 * ══════════════════════════════════════════════════════════
 *  الكود **مانتقلش فيه حرف**. الاستخراج عشان الـCSP الصارم
 *  يمنع السكربت الـinline، مش عشان إعادة تنظيم — فمتعيدش
 *  ترتيبه من غير داعي، والترتيب في الصفحة مهم زي ما هو.
 *  الأداة: tools/extract_inline_scripts.js
 * ══════════════════════════════════════════════════════════ */
// هروب HTML لأي بيانات جاية من السيرفر قبل ما تتحقن في innerHTML.
// ⚠️ الصفحة كانت بتنادي esc() في 3 أماكن (اسم المشروع، لوحة
// المتصدرين، قايمة المهارات) من غير ما تكون معرّفة أصلاً — يعني
// ReferenceError وكسر الرندر عند النقطة دي. نفس تعريف offer.html.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[c]));

(function(){
  const t = localStorage.getItem('alsaeb_theme') || 'dark';
  document.documentElement.setAttribute('data-theme', t);
})();
function toggleTheme(){
  const cur = document.documentElement.getAttribute('data-theme') || 'dark';
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('alsaeb_theme', next);
  const icon = document.getElementById('theme-icon');
  if (icon) icon.textContent = next === 'dark' ? '🌙' : '☀️';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', next === 'dark' ? '#0a0a0a' : '#f5f5f5');
  if (window.buildCity) { window.buildCity(); window.renderCity(); }
}
document.addEventListener('DOMContentLoaded', () => {
  const t = document.documentElement.getAttribute('data-theme') || 'dark';
  const icon = document.getElementById('theme-icon');
  if (icon) icon.textContent = t === 'dark' ? '🌙' : '☀️';
});
