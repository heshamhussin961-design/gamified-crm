import { Alert, Space, Tag, Typography } from 'antd';
import { isEn, t } from '../i18n';

export function refreshReason(reason?: string | null) {
  if (!reason) return t('راجع نتيجة آخر محاولة تحديث');
  if (['reelly_full_catalog_key_required', 'reelly_clients_trial_scope'].includes(reason)) return t('تحديث كتالوج ريللي ينتظر مفتاح الوصول الكامل');
  if (reason.includes('storage_low')) return t('المساحة المتاحة لا تكفي لتحديث آمن');
  if (reason.includes('login')) return t('يحتاج تسجيل الدخول في متصفح السيرفر');
  if (reason.includes('access')) return t('المصدر يطلب فحص أمان أو السماح بالوصول');
  if (reason === 'dari_counter_missing') return t('تعذّر قراءة عدد السجلات من داري');
  if (reason === 'dari_export_count_mismatch') return t('عدد السجلات في الملف مختلف عن العدد المعلن');
  if (reason.includes('timeout')) return t('انتهت مهلة الانتظار قبل اكتمال التحديث');
  if (reason.includes('import') || reason.startsWith('reelly_clients_')) return t('لم يتأكد حفظ كل السجلات في النظام');
  if (reason.includes('changed') || reason === 'dari_unexpected_filter') return t('راجع تغييرات صفحة المصدر والفلاتر');
  return t('راجع نتيجة آخر محاولة تحديث');
}

const states: Record<string, [string, string]> = {
  current: ['success', t('محدّث')],
  running: ['processing', t('التحديث جارٍ')],
  scheduled: ['processing', t('مجدول')],
  partial: ['warning', t('تحديث جزئي')],
  stale: ['warning', t('بيانات قديمة')],
  failed: ['error', t('تعذّر التحديث')],
  disabled: ['default', t('متوقف')],
  unknown: ['default', t('غير مؤكد')],
};

export function sourceBadge(state: string) {
  const [color, label] = states[state] || states.unknown;
  return <Tag color={color}>{label}</Tag>;
}

export function SourceRefreshStatus({ value, sources }: { value: any; sources: string[] }) {
  if (value?.executor !== 'server') return null;
  const names: Record<string, string> = { dari: 'DARI / ADREC', dxbinteract: 'DXBinteract', reelly: 'Reelly' };
  const date = (v?: string) => v && Number.isFinite(Date.parse(v))
    ? new Date(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE', { timeZone: 'Asia/Dubai' }) : '—';
  const active = value.enabled && sources.some(key => value.sources?.[key]?.enabled !== false);
  return <Alert style={{ marginBottom: 16 }} type="info" showIcon message={t('سلمى — تحديث تلقائي من السيرفر')} description={<>
    {value.catalogue_mirror && value.mirror_completed_at && <div>{t('آخر مزامنة لهذه النسخة')}: {date(value.mirror_completed_at)}</div>}
    {active && <div>{value.catalogue_mirror ? t('مزامنة يومية للكتالوج الساعة ١٢ ظهرًا بتوقيت دبي، حتى وجهازك مغلق.') : sources.includes('reelly') ? t('تحديث الأوفبلان كل ٢٤ ساعة، حتى وجهازك مغلق.') : t('موعد تحديث السوق اليومي: ٩ صباحًا بتوقيت دبي. حالة كل مصدر موضحة أدناه.')}</div>}
    {sources.map(key => {
      const item = value.sources?.[key];
      const info = value.health?.[key];
      const state = !value.enabled || item?.enabled === false ? 'disabled' : info?.state || ({completed:'current',running:'running',scheduled:'scheduled',completed_with_gaps:'partial',needs_attention:'failed'} as Record<string,string>)[item?.status] || 'unknown';
      const attempt = info ? info.last_attempt : item?.last_attempt;
      const success = info ? info.last_success : item?.last_success;
      const captured = info ? info.captured_at : item?.receipt?.captured_at;
      const reason = info ? info.reason : item?.reason;
      return <div key={key} style={{ marginTop: 8 }}>
        <Space wrap><b>{names[key]}</b>{sourceBadge(state)}</Space>
        {attempt && <div>{t('آخر محاولة تحديث')}: {date(attempt)}</div>}
        <div>{t('آخر حفظ ناجح')}: {date(success)}</div>
        {captured && <div>{t('تاريخ سحب النسخة من المصدر')}: {date(captured)}</div>}
        {(state === 'failed' || (state === 'disabled' && reason)) && <Typography.Text type="warning">{refreshReason(reason)}</Typography.Text>}
        {state === 'partial' && <Typography.Text type="warning">{t('التغطية محدودة أو بعض التفاصيل ناقصة')}</Typography.Text>}
      </div>;
    })}
  </>} />;
}
