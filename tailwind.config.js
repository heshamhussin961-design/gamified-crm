/**  إعداد Tailwind — منقول حرفياً من `tailwind.config` اللي كان
 *   جوّه `templates/admin.html`، عشان الملف المبني يطلع بنفس
 *   التوكنات بالظبط ومايتغيّرش أي شكل.
 */
const REPO = '.';

module.exports = {
  content: [
    `${REPO}/templates/**/*.html`,
    `${REPO}/static/**/*.js`,
  ],
  // كلاسات بتتبنى في وقت التشغيل بتركيب نصّي — الماسح مش شايفها،
  // فلازم تتحدد بالاسم وإلا بتضيع من الملف المبني.
  //   AD_STATUS_COLORS = { active:'emerald', paused:'amber', draft:'slate', ended:'red' }
  //   statusColors     = { 'crm-secondary','crm-success','crm-danger','sky-400','yellow-400' } + افتراضي 'sky-500'
  safelist: [
    { pattern: /^(bg|text|border)-(emerald|amber|slate|red|sky|yellow)-(400|500)$/ },
    { pattern: /^(bg|text|border)-(emerald|amber|slate|red|sky|yellow)-(400|500)\/(10|12|20|25)$/ },
    { pattern: /^(bg|text|border)-crm-(secondary|success|danger|primary|accent|warning|gold)$/ },
    { pattern: /^(bg|text|border)-crm-(secondary|success|danger|primary|accent|warning|gold)\/(10|12|20|25)$/ },
  ],
  theme: {
    extend: {
      colors: {
        crm: {
          bg: '#0a0a0a',
          surface: '#141414',
          card: '#1a1a1a',
          border: 'rgba(37,99,235,0.12)',
          primary: '#2563EB',
          secondary: '#1E3A8A',
          accent: '#3B82F6',
          success: '#22c55e',
          danger: '#ef4444',
          warning: '#2563EB',
          muted: '#6b6b6b',
          gold: '#2563EB', goldDark: '#1E3A8A', goldLight: '#3B82F6',
        },
      },
      fontFamily: {
        heading: ['Inter', 'IBM Plex Sans Arabic', 'sans-serif'],
        body: ['IBM Plex Sans Arabic', 'Inter', 'sans-serif'],
      },
      boxShadow: {
        soft: '0 1px 3px rgba(0,0,0,0.3), 0 1px 2px rgba(0,0,0,0.2)',
        card: '0 4px 6px -1px rgba(0,0,0,0.25), 0 2px 4px -2px rgba(0,0,0,0.15)',
        glow: '0 0 15px rgba(37,99,235,0.25)',
        gold: '0 4px 16px rgba(37,99,235,0.25)',
      },
    },
  },
};
