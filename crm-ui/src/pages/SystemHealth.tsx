import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Alert, Button, Card, Skeleton, Tag, Typography } from 'antd';
import { CloudServerOutlined, DatabaseOutlined, ReloadOutlined, RobotOutlined, WhatsAppOutlined } from '@ant-design/icons';
import { isEn, t } from '../i18n';
import { PageTitle, useApi } from '../hooks';
import { isAdmin, useMe } from '../me';
import { refreshReason, sourceBadge } from '../components/SourceRefreshStatus';
import './SystemHealth.css';

type Source = {
  state: string; reason?: string; last_success?: string; last_attempt?: string; captured_at?: string;
};
type Health = {
  generated_at: string;
  operations?: {
    sources: Record<string, Source>;
    agents: { known: boolean; available: boolean; last_seen?: string; last_success?: string;
      blocked: number; needs_review: number; waiting: number; in_progress: number };
  };
  backup: { known: boolean; at?: string; ok: boolean; stale: boolean; copies?: number;
    remote: boolean; remote_uploaded?: boolean | null };
  whatsapp: { known: boolean; accounts: {status: string}[]; cloud_configured: boolean; last_timeline_outbound?: string };
  server_errors: { known: boolean; last_24h: number };
  client_errors: { errors: number; page_dead: number; resource: number };
};

const unknown = t('غير مؤكد');
const date = new Intl.DateTimeFormat(isEn ? 'en-GB' : 'ar-AE', {
  timeZone: 'Asia/Dubai', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
});
function when(value?: string) {
  return value && Number.isFinite(Date.parse(value)) ? date.format(new Date(value)) : '—';
}

function Metric({ label, value }: { label: string; value: ReactNode }) {
  return <div className="health-metric"><Typography.Text type="secondary">{label}</Typography.Text><bdi>{value ?? '—'}</bdi></div>;
}

function SourcePanel({name, item, to}: {name: string; item?: Source; to: string}) {
  const state = item?.state || 'unknown';
  return <section>
    <div className="health-line"><Link to={to} dir="ltr">{name}</Link>{sourceBadge(state)}</div>
    <Metric label={t('آخر محاولة تحديث')} value={when(item?.last_attempt)} />
    <Metric label={t('آخر حفظ ناجح')} value={when(item?.last_success)} />
    {item?.captured_at && <Metric label={t('تاريخ السحب')} value={when(item.captured_at)} />}
    {(state === 'failed' || (state === 'disabled' && item?.reason)) &&
      <Typography.Text type="warning">{refreshReason(item?.reason)}</Typography.Text>}
    {state === 'stale' && <Typography.Text type="warning">{t('مرّ أكثر من ٢٦ ساعة دون بيانات حديثة مؤكدة')}</Typography.Text>}
    {state === 'partial' && <Typography.Text type="warning">{t('التغطية محدودة أو بعض التفاصيل ناقصة')}</Typography.Text>}
  </section>;
}

function Snapshot({data}: {data: Health}) {
  const {backup, whatsapp, server_errors, client_errors} = data;
  const team = data.operations?.agents;
  const sources = data.operations?.sources;
  const backupTag = !backup.known ? <Tag>{unknown}</Tag> :
    !backup.ok ? <Tag color="error">{t('فشل النسخ')}</Tag> :
    backup.stale ? <Tag color="warning">{t('توقيت غير مؤكد أو قديم')}</Tag> :
    <Tag color="success">{t('اكتمل النسخ')}</Tag>;
  const upload = !backup.remote ? t('غير مهيأ') : backup.remote_uploaded === true ? t('تم تأكيد الرفع') :
    backup.remote_uploaded === false ? t('لم يكتمل الرفع') : t('الرفع غير مؤكد');
  const connected = whatsapp.accounts?.filter(a => a.status === 'connected').length;
  return <div className="health-grid" data-health="ready">
    <Card className="health-sources" title={t('تحديث بيانات السوق والمشاريع')}>
      <div className="health-feeds">
        <SourcePanel name="DARI / ADREC" to="/market-data" item={sources?.dari} />
        <SourcePanel name="DXBinteract" to="/market-data" item={sources?.dxbinteract} />
        <SourcePanel name="Reelly" to="/offplan" item={sources?.reelly} />
      </div>
    </Card>
    <Card title={<><RobotOutlined /> {t('تنفيذ التكليفات')}</>} extra={<Link to="/agent?review=1">{t('مراجعة التكليفات')}</Link>}>
      {team?.known ? <>
        <Metric label={t('خدمة التنفيذ')} value={team.available ? <Tag color="success">{t('متصلة')}</Tag> : <Tag color="warning">{t('لا توجد إشارة حديثة')}</Tag>} />
        <Metric label={t('تكليفات متوقفة')} value={team.blocked} />
        <Metric label={t('تحتاج مراجعة')} value={team.needs_review} />
        <Metric label={t('الخطوات المنتظرة')} value={team.waiting} />
        <Metric label={t('قيد التنفيذ أو في الطابور')} value={team.in_progress} />
        <Metric label={t('آخر تكليف ناجح')} value={when(team.last_success)} />
      </> : unknown}
    </Card>
    <Card title={<><DatabaseOutlined /> {t('النسخ الاحتياطي')}</>} extra={<Link to="/database">{t('قاعدة البيانات')}</Link>}>
      <Metric label={t('نتيجة آخر نسخة')} value={backupTag} />
      {backup.known && <>
        <Metric label={t('وقت المحاولة')} value={when(backup.at)} />
        <Metric label={t('النسخ المحلية')} value={backup.copies} />
        <Metric label={t('رفع قاعدة البيانات خارج السيرفر')} value={upload} />
        <Typography.Text type="secondary">{t('الاسترجاع يحتاج اختبارًا مستقلًا.')}</Typography.Text>
      </>}
    </Card>
    <Card title={<><WhatsAppOutlined /> {t('واتساب')}</>} extra={<Link to="/whatsapp">{t('فتح واتساب')}</Link>}>
      {whatsapp.known ? <>
        <Metric label={t('أرقام متصلة مباشرة')} value={connected} />
        <Metric label={t('إعدادات الربط السحابي')} value={whatsapp.cloud_configured ? t('موجودة') : t('غير مهيأ')} />
        <Metric label={t('آخر رسالة صادرة مسجّلة')} value={when(whatsapp.last_timeline_outbound)} />
      </> : unknown}
    </Card>
    <Card title={<><CloudServerOutlined /> {t('الأخطاء المسجّلة خلال ٢٤ ساعة')}</>}>
      <Metric label={t('أخطاء السيرفر')} value={server_errors.known ? server_errors.last_24h : unknown} />
      <Metric label={t('أخطاء المتصفح')} value={client_errors.errors} />
      <Metric label={t('صفحات توقفت عن الاستجابة')} value={client_errors.page_dead} />
      <Metric label={t('ملفات تعذّر تحميلها')} value={client_errors.resource} />
    </Card>
  </div>;
}

function OperationsPanel() {
  const {data, error, loading, reload} = useApi<Health>('/api/admin/system-health');
  return <>
    <PageTitle title={t('صحة النظام')} sub={data && !error ? t('آخر فحص بتوقيت دبي {0}', when(data.generated_at)) : undefined}
      extra={<Button data-health="refresh" icon={<ReloadOutlined />} loading={loading} onClick={reload}>{t('تحديث الحالة')}</Button>} />
    {error ? <div data-health="unavailable"><Alert type="warning" showIcon message={t('تعذّر قراءة حالة النظام. أعد المحاولة.')} /></div>
      : data ? <Snapshot data={data} /> : <Skeleton active />}
  </>;
}

export default function SystemHealthPage() {
  const {me, loading} = useMe();
  if (loading) return <Skeleton active />;
  if (!isAdmin(me)) return <div data-health="denied"><Alert type="warning" showIcon message={t('هذه الصفحة متاحة للإدارة فقط')} /></div>;
  return <OperationsPanel key={me?.id} />;
}
