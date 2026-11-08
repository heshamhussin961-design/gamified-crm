import { EN } from './en';
import { companyLabel } from './companyBrand';

/**
 * عربي/إنجليزي. العربي هو الأصل: `t('نص')` بيرجّع النص نفسه بالعربي، والترجمة
 * من `en.ts` بالإنجليزي (ولو مالقاش ترجمة بيرجّع العربي — أحسن من فراغ).
 * `{0} {1}` في النص بتتملى من باقي البارامترات.
 * تغيير اللغة بيعيد تحميل الصفحة: كل التسميات بتتحسب مرة واحدة وقت التحميل.
 */
export type Lang = 'ar' | 'en';

export const lang: Lang = (() => {
  try { return (localStorage.getItem('barq-lang') as Lang) === 'en' ? 'en' : 'ar'; } catch { return 'ar'; }
})();

export const isEn = lang === 'en';
export const dir: 'rtl' | 'ltr' = isEn ? 'ltr' : 'rtl';

export function t(s: string, ...args: unknown[]): string {
  const base = companyLabel(isEn ? (EN[s] ?? s) : s);
  return args.length ? base.replace(/\{(\d+)\}/g, (_, i) => String(args[Number(i)] ?? '')) : base;
}

export function setLang(l: Lang) {
  try { localStorage.setItem('barq-lang', l); } catch { /* مش مهم */ }
  location.reload();
}

document.documentElement.lang = lang;
document.documentElement.dir = dir;
