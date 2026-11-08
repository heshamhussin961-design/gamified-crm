import { EN } from './en';
import { SERVER_EN } from './serverMessages';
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

/** Translate application responses only; never call on names, documents or user messages. */
export function systemText(s?: string): string {
  if (!s || !isEn) return s || '';
  if (EN[s] || SERVER_EN[s]) return companyLabel(EN[s] || SERVER_EN[s]);
  // Report counters contain a translated label and a numeric value, never prose.
  const counter = s.match(/^([^:]+):\s*([\d,.% -]+)(?:\s*(\u062f\.\u0625))?$/);
  if (counter && (EN[counter[1]] || SERVER_EN[counter[1]])) {
    return `${EN[counter[1]] || SERVER_EN[counter[1]]}: ${counter[2].trim()}${counter[3] ? ' AED' : ''}`;
  }
  const error = s.match(/^\u062e\u0637\u0623:\s*(.*)$/);
  if (error) return `Error: ${systemText(error[1])}`;
  return s;
}

export function setLang(l: Lang) {
  try { localStorage.setItem('barq-lang', l); } catch { /* مش مهم */ }
  location.reload();
}

document.documentElement.lang = lang;
document.documentElement.dir = dir;
