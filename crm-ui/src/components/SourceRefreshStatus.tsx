import { Alert, Space, Tag, Typography } from 'antd';
import { isEn, t } from '../i18n';

export function SourceRefreshStatus({ value, sources }: { value: any; sources: string[] }) {
  if (!value?.enabled || value.executor !== 'server') return null;
  const names: Record<string, string> = { dari: 'DARI / ADREC', dxbinteract: 'DXBinteract', reelly: 'Reelly' };
  const date = (v: string) => v ? new Date(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE', { timeZone: 'Asia/Dubai' }) : t('لم يكتمل تحديث من السيرفر بعد');
  const status = (v: string, warnings: string[] = []) => v === 'completed' ? t('اكتمل تحديث البيانات') : v === 'running' ? t('التحديث جارٍ') : v === 'scheduled' ? t('مجدول') : v === 'completed_with_gaps' ? warnings.length > 0 && warnings.every(w => w === 'source:incomplete_sections') ? t('تم التحديث؛ بعض التفاصيل غير متاحة لدى المصدر') : t('تم تحديث البيانات؛ ملفات أو ترجمة تحتاج مراجعة') : t('التحديث متوقف ويحتاج مراجعة');
  const reason = (v: string) => ['reelly_full_catalog_key_required','reelly_clients_trial_scope'].includes(v) ? t('تحديث كتالوج ريللي ينتظر مفتاح الوصول الكامل') : v?.includes('storage_low') ? t('المساحة المتاحة لا تكفي لتحديث آمن') : v?.includes('login') ? t('يحتاج تسجيل الدخول في متصفح السيرفر') : v?.includes('access') ? t('المصدر يطلب فحص أمان أو السماح بالوصول') : t('راجع نتيجة آخر محاولة تحديث');
  return <Alert style={{ marginBottom: 16 }} type="info" showIcon message={t('سلمى — تحديث تلقائي من السيرفر')} description={<>
    <div>{sources.includes('reelly') ? t('تحديث الأوفبلان كل ٢٤ ساعة، حتى وجهازك مغلق.') : t('موعد تحديث السوق اليومي: ٩ صباحًا بتوقيت دبي. حالة كل مصدر موضحة أدناه.')}</div>
    {sources.map(key => { const item = value.sources?.[key]; if (!item) return null; return <div key={key} style={{ marginTop: 8 }}>
      <Space wrap><b>{names[key]}</b><Tag color={item.status === 'completed' ? 'green' : item.status === 'running' ? 'blue' : 'gold'}>{status(item.status, item.warnings)}</Tag></Space>
      {item.enabled === false && <div><Tag color="gold">{t('التحديث التلقائي معطل لهذا المصدر')}</Tag></div>}
      {item.last_attempt && <div>{t('آخر محاولة تحديث')}: {date(item.last_attempt)}</div>}
      <div>{t('آخر حفظ ناجح')}: {date(item.last_success)}</div>
      {item.receipt?.captured_at && <div>{t('تاريخ سحب النسخة من المصدر')}: {date(item.receipt.captured_at)}</div>}
      {item.status === 'needs_attention' && <Typography.Text type="warning">{reason(item.reason)}</Typography.Text>}
    </div>; })}
  </>} />;
}
