import { isEn, t } from '../i18n';
import './ProjectMapCard.css';

/** Build with textContent, never interpolate source content into HTML. */
function text(tag: string, className: string, value: string) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = value;
  return element;
}

export function mapHandover(value?: string): string {
  const match = String(value || '').match(/^(\d{4})-(\d{2})-\d{2}/);
  if (!match || Number(match[2]) < 1 || Number(match[2]) > 12) return value || t('موعد التسليم غير محدد');
  const quarter = Math.ceil(Number(match[2]) / 3);
  return isEn ? `Q${quarter} ${match[1]}` : t('الربع {0} {1}', quarter, match[1]);
}

const saleLabels: Record<string, string> = {
  on_sale: t('متاح للبيع'), sold_out: t('مباع بالكامل'), out_of_stock: t('لا يوجد مخزون متاح'),
  eoi: t('إبداء اهتمام'), presale: t('ما قبل البيع'), announced: t('مُعلن عنه'), start_of_sales: t('بدء المبيعات'),
};

export function projectMapCard(projects: any[], onOpen: (id: string) => void, initialId?: string) {
  const box = document.createElement('div');
  box.className = 'project-map-card';
  box.dir = isEn ? 'ltr' : 'rtl';
  let index = Math.max(0, projects.findIndex(p => String(p.id) === initialId));
  const content = document.createElement('div');
  box.append(content);
  const render = () => {
    const p = projects[index];
    const name = (isEn ? p.name : p.name_ar || p.name) || t('المشروع');
    const link = document.createElement('a');
    link.className = 'project-map-card__link';
    link.href = `/app/offplan/${encodeURIComponent(p.id)}`;
    link.setAttribute('aria-label', t('فتح تفاصيل {0}', name));
    link.onclick = event => { if (!event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) { event.preventDefault(); onOpen(p.id); } };
    const visual = document.createElement('div');
    visual.className = 'project-map-card__visual';
    if (typeof p.cover_image === 'string' && /^(https:\/\/|\/api\/offplan\/catalog-assets\/)/.test(p.cover_image)) {
      const img = document.createElement('img'); img.src = p.cover_image; img.alt = name;
      img.onerror = () => { img.remove(); visual.append(text('span', 'project-map-card__no-image', t('لا توجد صورة بالمصدر'))); };
      visual.append(img);
    } else visual.append(text('span', 'project-map-card__no-image', t('لا توجد صورة بالمصدر')));
    visual.append(text('span', 'project-map-card__status', saleLabels[p.source_sale_status] || t('حالة البيع غير محددة')));
    const body = document.createElement('div'); body.className = 'project-map-card__body';
    const title = text('strong', 'project-map-card__title', name); title.title = name;
    const developer = text('span', 'project-map-card__developer', (isEn ? p.developer : p.developer_ar || p.developer) || '—');
    developer.title = developer.textContent || '';
    body.append(title, developer, text('span', 'project-map-card__from', t('السعر من')),
      text('strong', 'project-map-card__price', p.price_from == null ? t('السعر غير متاح') : (isEn ? 'AED ' : '') + Number(p.price_from).toLocaleString(isEn ? 'en-AE' : 'ar-AE') + (isEn ? '' : ' ' + t('درهم'))),
      text('span', 'project-map-card__handover', mapHandover(p.handover_date || p.source_handover)));
    link.append(visual, body); content.replaceChildren(link);
  };
  render();
  if (projects.length > 1) {
    const nav = document.createElement('div'); nav.className = 'project-map-card__pages';
    const counter = text('span', '', ''); counter.setAttribute('aria-live', 'polite');
    const change = (step: number) => { index = (index + step + projects.length) % projects.length; render(); counter.textContent = `${index + 1} / ${projects.length}`; };
    for (const [step, label, glyph] of [[-1, t('المشروع السابق'), '‹'], [1, t('المشروع التالي'), '›']] as const) {
      const button = document.createElement('button'); button.type = 'button'; button.textContent = glyph;
      button.setAttribute('aria-label', label); button.onclick = () => change(step); nav.append(button);
      if (step === -1) nav.append(counter);
    }
    change(0); box.append(nav);
  }
  return box;
}
