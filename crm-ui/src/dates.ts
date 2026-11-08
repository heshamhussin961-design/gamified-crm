import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import 'dayjs/locale/ar';
import { isEn } from './i18n';

dayjs.extend(relativeTime);
dayjs.locale(isEn ? 'en' : 'ar');

// Lazy-loaded UI libraries may change the global locale. Pin every displayed date.
export const dateText = (v: string | undefined, format: string) =>
  v ? dayjs(v).locale(isEn ? 'en' : 'ar').format(format) : '—';
export const dt = (v?: string) => dateText(v, 'D MMM YYYY — h:mm a');
export const d = (v?: string) => dateText(v, 'D MMM YYYY');
export const ago = (v?: string) => v ? dayjs(v).locale(isEn ? 'en' : 'ar').fromNow() : '—';
