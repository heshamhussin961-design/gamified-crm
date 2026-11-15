import { Alert, Card, Progress, Space, Typography } from 'antd';
import { useApi } from '../hooks';
import { t } from '../i18n';

export function LeadBatchProgress() {
  const { data, error } = useApi<any>('/api/lead-batches', [], { poll: 15000 });
  if (error) return <Alert type="warning" message={t('تعذر قراءة تقدم الدفعات')} />;
  if (!data?.enabled) return null;
  const progress = <Space wrap size="large">{(data.batches || []).map((b: any) => <div key={b.id} style={{ minWidth: 190 }}>
    <b>{b.full_name}</b><Progress percent={Math.round(Number(b.recorded) * 100 / 50)} format={() => <bdi dir="ltr">{b.recorded} / 50</bdi>} />
    {Number(b.total) < 50 && <Typography.Text type="secondary">{t('المتاح في الدفعة: {0}؛ في انتظار ليدز إضافية', b.total)}</Typography.Text>}
  </div>)}</Space>;
  return <Card size="small" title={data.fresh_routing ? t('أولوية الليدز الجديدة') : t('دفعات الـ٥٠ ليد')} style={{ marginBottom: 16 }}>
    {!data.runtime?.healthy && <Alert type="warning" message={t('تحديث الدفعات متأخر أو متوقف؛ النتائج محفوظة')} style={{ marginBottom: 12 }} />}
    <Typography.Paragraph>{data.fresh_routing ? t('الليد الجديد يتوزع تلقائيا بالتناوب بين المندوبين المتاحين، بدون انتظار إنهاء القديم. كل ليد لمندوب واحد. القديم والمتابعات محفوظين في قوائمهم.') : t('سجل نتيجة التواصل من حالة كل ليد. بعد نتائج الـ٥٠ تفتح دفعة جديدة تلقائيا؛ المتابعات والسجل يفضلوا محفوظين. الأولوية للإعلانات الجديدة ثم الأقدم.')}</Typography.Paragraph>
    {data.fresh_routing ? <details><summary style={{ cursor: 'pointer', marginBottom: 12 }}>{t('متابعة الدفعات القديمة')}</summary>{progress}</details> : progress}
  </Card>;
}
