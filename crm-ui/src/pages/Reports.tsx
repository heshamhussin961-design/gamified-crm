import { FilePdfOutlined } from '@ant-design/icons';
import { t, systemText } from '../i18n';
import { useState } from 'react';
import { Alert, Button, Card, Col, Descriptions, Drawer, Empty, List, Row, Segmented, Select, Space, Table, Tag, Typography } from 'antd';
import { DownloadOutlined, EyeOutlined } from '@ant-design/icons';
import { api, SOURCE, STATUS } from '../api';
import { ago, downloadCsv, downloadPdf, dt, Err, Kpis, money, PageTitle, useAction, useApi } from '../hooks';
import { EXPENSE_CAT, ROLE } from '../labels';
import { useMe } from '../me';

function reportRange(data?: { period_start?: string; period_end?: string } | null) {
  return data?.period_start && data?.period_end ? t('من {0} إلى {1} بتوقيت دبي', data.period_start, data.period_end) : '';
}

/** مؤشرات الأداء. */
export function KpiPage() {
  const { data, error, loading } = useApi<any>('/api/kpi');
  const sc = useApi<any>('/api/analytics/lead-scores');
  const k = data?.kpis || {};
  const scores=sc.data?.distribution;
  const count=sc.data?.total_scored;
  const valid=!sc.error && typeof count==='number' && Number.isInteger(count) && count>=0 &&
    scores!=null && typeof scores==='object' && !Array.isArray(scores) &&
    ['0-20','21-40','41-60','61-80','81-100'].every(key=>key in scores) && Object.keys(scores).length===5 &&
    Object.values(scores).every(n=>typeof n==='number' && Number.isInteger(n) && n>=0) &&
    Object.values(scores).reduce<number>((sum,v)=>sum+Number(v),0)===count;
  return (
    <section className="pulse-kpi">
      <PageTitle title={t('مؤشرات الأداء')} sub={reportRange(data) || t('ملخص الشهر الحالي وتوزيع التقييمات لكل الفترات')} />
      <Err error={error} />
      {!error && <Kpis loading={loading || !data} items={[
        [t('صفقات الشهر'), k.monthly_deals ?? '—'], [t('إيراد الشهر'), k.monthly_revenue==null?'—':money(k.monthly_revenue)],
        [t('نسبة التحويل'), k.conversion_rate==null?'—':`${k.conversion_rate}%`], [t('متوسط أيام الإغلاق'), k.avg_close_days ?? '—'],
      ]} />}
      <div className="pulse-panels">
        <Card title={t('توزيع تقييم الليدز')} className="pulse-stats">
          <div className="pulse-meta">
            <span>{t('الليدز النشطة ذات التقييم · كل الفترات')}</span>
            {valid && <b aria-live="polite">{t('{0} ليد متقيّم',count)}</b>}
          </div>
          {sc.loading&&!valid?<p role="status">{t('جاري التحميل…')}</p>:!valid?
            <div role="alert">{t('توزيع التقييمات غير متاح')} <Button onClick={()=>void sc.reload()}>{t('إعادة المحاولة')}</Button></div>:
            count===0?<Empty description={t('لا توجد تقييمات مسجّلة')}/>:
            Object.entries(scores).map(([range,n])=>{
              const total=Number(n);
              return <div className="pulse-row" key={range}>
                <bdi dir="ltr">{range}</bdi>
                <progress aria-label={range} max={count} value={total}/>
                <bdi>{total}</bdi><span>{Math.round(total/count*1000)/10}%</span>
              </div>;
            })}
        </Card>
        <Card title={t('أعلى ١٠ مندوبين · كل الفترات')}>
          <Table rowKey={(r: any) => r.employee_id || r.name} loading={loading} dataSource={data?.team_performance || []} pagination={false}
            columns={[{ title: t('الموظف'), dataIndex: 'name' }, { title: t('الصفقات'), dataIndex: 'deals' }]} />
        </Card>
      </div>
    </section>
  );
}

/** الأداء الأسبوعي للمندوبين. */
export function WeeklyReportPage() {
  const { data, error, loading, reload } = useApi<any>('/api/reports/weekly-performance');
  const [ai, setAi] = useState<any>(null);
  const { run, busy } = useAction();
  const a = data?.average || {};
  return (
    <>
      <PageTitle title={t('الأداء الأسبوعي')} sub={reportRange(data) || t('آخر {0} أيام', data?.period_days ?? 7)}
        extra={<Button loading={busy} onClick={() => run(async () => setAi(await api<any>('/api/admin/reports/weekly')))}>{t('🤖 اكتبلي تقرير بالذكاء')}</Button>} />
      {ai && <Card title={t('تقرير الأسبوع')} style={{ marginBottom: 16 }} extra={<Typography.Text type="secondary">{dt(ai.generated_at)}</Typography.Text>}>
        <div className="note-text">{String(ai.ai_report || '').replace(/\*\*/g, '')}</div></Card>}
      <Err error={error} />
      {error && <Button onClick={() => void reload()}>{t('إعادة المحاولة')}</Button>}
      {!error && <Kpis loading={loading || !data} items={[[t('متوسط الأنشطة'), a.actions ?? '—'], [t('متوسط الصفقات'), a.deals ?? '—'], [t('متوسط العمولة'), money(a.commission)], [t('متوسط النقاط'), a.xp ?? '—']]} />}
      <Table rowKey="employee_id" loading={loading} dataSource={data?.agents || []}
        columns={[{ title: t('المندوب'), dataIndex: 'name' }, { title: t('الأنشطة'), dataIndex: 'actions' }, { title: t('الصفقات'), dataIndex: 'deals' },
          { title: t('العمولة'), dataIndex: 'commission', render: money }, { title: t('النقاط'), dataIndex: 'xp' }]} />
    </>
  );
}

/** التقرير الشامل: فلوس + ليدز + موظفين. */
export function MasterReportPage() {
  const [days, setDays] = useState(30);
  return <>
    <PageTitle title={t('التقرير الشامل')} extra={<Segmented value={days} onChange={(v) => setDays(v as number)}
      options={[7, 30, 90, 365].map((value) => ({ value, label: t('آخر {0} يوم', value) }))} />} />
    <MasterPeriod key={days} days={days} />
  </>;
}

function MasterPeriod({ days }: { days: number }) {
  const { data, error, loading, reload } = useApi<any>(`/api/reports/master?days=${days}`);
  if (error) return <><Err error={error} /><Button onClick={() => void reload()}>{t('إعادة المحاولة')}</Button></>;
  if (!data || loading) return <Card loading />;
  const f = data?.financial || {};
  const L = data?.leads || {};
  const pairs = (o: Record<string, number> = {}, lab: Record<string, any> = {}) =>
    Object.entries(o).map(([k, v]) => ({ id: k, k: typeof lab[k] === 'string' ? lab[k] : lab[k]?.label || k, v }));
  return (
    <>
      <Typography.Paragraph type="secondary">{reportRange(data)}</Typography.Paragraph>
      <Kpis loading={loading} items={[[t('الإيرادات'), money(f.revenue_total)], [t('المصروفات'), money(f.expense_total)], [t('صافي الربح'), money(f.net_profit)], [t('الليدز'), L.total ?? 0]]} />
      <Kpis items={[[t('صفقات الفترة'), f.deals ?? '—'], [t('إجمالي المبيعات'), money(f.sales_total)], [t('إجمالي العمولات'), money(f.commission_total)]]} />
      <Row gutter={16}>
        {[[t('الليدز حسب المصدر'), pairs(L.by_source, SOURCE)], [t('الليدز حسب الحالة'), pairs(L.by_status, STATUS)], [t('المصروفات حسب الفئة'), pairs(f.expense_by_category, EXPENSE_CAT)]]
          .map(([title, rows]: any, idx: number) => (
            <Col xs={24} md={8} key={title}>
              <Card title={title} style={{ marginBottom: 16 }}>
                <Table size="small" rowKey="id" pagination={false} dataSource={rows}
                  columns={[{ title: '', dataIndex: 'k' }, { title: '', dataIndex: 'v', render: (v) => (idx === 2 ? money(v) : v) }]} />
              </Card>
            </Col>
          ))}
      </Row>
      <Card title={t('أداء الفريق')}>
        <Table rowKey="employee_id" dataSource={data.employees || []} scroll={{ x: 620 }}
          columns={[{ title: t('الموظف'), dataIndex: 'name' }, { title: t('الأنشطة'), dataIndex: 'actions' },
            { title: t('الصفقات'), dataIndex: 'deals' }, { title: t('القيمة'), dataIndex: 'value', render: money },
            { title: t('العمولة'), dataIndex: 'commission', render: money }]} />
      </Card>
    </>
  );
}

/** مركز التقارير: أي قسم ← معاينة وتحميل CSV. */
export function ReportsCenterPage() {
  const sec = useApi<any>('/api/reports/sections');
  const [days, setDays] = useState(90);
  const [view, setView] = useState<any | null>(null);
  const { run, busy } = useAction();
  const canExport = sec.data?.can_export === true;
  const fetchSec = async (key: string, exporting = false) => {
    const r = await api<any>(`/api/reports/section/${key}?days=${days}`);
    if (exporting && (!r.can_export || r.rows?.length !== r.count)) throw new Error(t('تعذّر تحميل التقرير'));
    return { ...r, label: systemText(r.label), headers: (r.headers || []).map(systemText), summary: (r.summary || []).map(systemText) };
  };
  return (
    <>
      <PageTitle title={t('مركز التقارير')} sub={canExport ? t('البيانات بتيجي كاملة من السيرفر، مش الصفحة المعروضة بس') : t('الملخصات متاحة للفريق الإداري. تصدير البيانات للمالك فقط.')}
        extra={<Select aria-label={t('فترة التقارير')} value={days} disabled={busy} onChange={(n) => { setDays(n); setView(null); }} style={{ width: 160 }}
          options={[1, 7, 30, 90, 365, 3650].map((value) => ({ value, label: value === 1 ? t('النهاردة') : t('آخر {0} يوم', value) }))} />} />
      <Err error={sec.error} />
      <List grid={{ gutter: 16, xs: 1, md: 2, lg: 3 }} dataSource={sec.data?.sections || []} loading={sec.loading}
        renderItem={(s: any) => (
          <List.Item>
            <Card title={systemText(s.label)} actions={[
              <Button key="v" type="text" icon={<EyeOutlined />} loading={busy} onClick={() => run(async () => { setView(null); setView(await fetchSec(s.key)); })}>{t('معاينة')}</Button>,
              ...(canExport ? [
              <Button key="d" type="text" icon={<DownloadOutlined />} loading={busy}
                onClick={() => run(async () => { const r = await fetchSec(s.key, true); downloadCsv(`${r.label}-${r.period_start}-${r.period_end}`, r.headers, r.rows); }, t('اتحمّل'))}>CSV</Button>,
              <Button key="p" type="text" icon={<FilePdfOutlined />} loading={busy}
                onClick={() => run(async () => {
                  const r = await fetchSec(s.key, true);
                  downloadPdf(r.label, reportRange(r), r.headers || [], r.rows || [], r.summary || []);
                })}>PDF</Button>,
              ] : []),
            ]} />
          </List.Item>
        )} />
      {view && (
        <Card title={t('{0} — {1} صف', view.label, view.count)} extra={<Button onClick={() => setView(null)}>{t('قفل')}</Button>}>
          <Typography.Paragraph type="secondary">{reportRange(view)}</Typography.Paragraph>
          {(view.summary || []).map((x: string) => <Tag key={x}>{x}</Tag>)}
          {view.can_export && <Table style={{ marginTop: 12 }} size="small" scroll={{ x: true }} rowKey="0"
            dataSource={(view.rows || []).map((r: any[]) => Object.fromEntries(r.map((v, i) => [i, v])))}
            columns={(view.headers || []).map((h: string, i: number) => ({ title: h, dataIndex: String(i) }))} />}
        </Card>
      )}
    </>
  );
}

/** تقييم الموظفين (مين شغّال ومين لأ). */
export function StaffReportPage() {
  const { data, error, loading } = useApi<any>('/api/reports/employees');
  return (
    <>
      <PageTitle title={t('تقييم الموظفين')} sub={t('آخر {0} يوم', data?.window_days ?? 14)} />
      <Err error={error} />
      {/* الملخص جاي Markdown من agent_brain.team_verdict: **عريض** وسطور فاضية — نفس طريقة Rich في AgentChat */}
      {data?.summary && <Alert type="info" showIcon style={{ marginBottom: 16 }} message={<div className="note-text">
        {String(data.summary).split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : <span key={i}>{p}</span>))}
      </div>} />}
      <Table rowKey="employee_id" loading={loading} dataSource={data?.employees || []} scroll={{ x: 800 }}
        columns={[
          { title: t('الموظف'), dataIndex: 'name' },
          { title: t('ليدز مفتوحة'), dataIndex: 'open_leads' },
          { title: t('أنشطة'), dataIndex: 'actions_total' },
          { title: t('مكالمات'), dataIndex: 'calls' },
          { title: t('مستنيين رد'), dataIndex: 'unanswered' },
          { title: t('آخر نشاط'), dataIndex: 'last_activity', render: ago },
          { title: t('التقييم'), dataIndex: 'verdict', render: (v) => (v ? <Tag>{typeof v === 'string' ? v : v.text}</Tag> : '—') },
        ]} />
    </>
  );
}

/** تقرير AI: موديل تقييم الليدز. */
export function AiReportPage() {
  const { me } = useMe();
  if (!me) return <Card loading />;
  return me.role === 'manager' ? <WeeklyReportPage /> : <ModelReportPage />;
}

function ModelReportPage() {
  const { data, error, loading, reload } = useApi<any>('/api/admin/ml/status');
  const { run, busy } = useAction();
  return (
    <>
      <PageTitle title={t('تقييم الليدز بالذكاء الاصطناعي')} extra={<Space>
        <Button loading={busy} onClick={() => run(() => api('/api/admin/ml/train', { method: 'POST' }), t('التدريب خلص ✅'), reload)}>{t('درّب الموديل')}</Button>
        <Button type="primary" loading={busy} onClick={() => run(() => api('/api/admin/leads/score-batch', { method: 'POST' }), t('الليدز اتقيّمت ✅'))}>{t('قيّم كل الليدز')}</Button>
      </Space>} />
      <Err error={error} />
      <Card loading={loading}>
        <Descriptions column={1}>
          <Descriptions.Item label={t('الدقة')}>{data ? `${Math.round((data.accuracy || 0) * 100)}%` : '—'}</Descriptions.Item>
          <Descriptions.Item label={t('عدد العينات')}>{data?.samples ?? 0}</Descriptions.Item>
          <Descriptions.Item label={t('آخر تدريب')}>{dt(data?.trained_at)}</Descriptions.Item>
        </Descriptions>
        {!data?.samples && <Typography.Text type="secondary">{t('الموديل محتاج صفقات مقفولة (ناجحة وخاسرة) عشان يتعلم منها.')}</Typography.Text>}
      </Card>
    </>
  );
}

/** سجل النشاط: مين دخل وقعد قد إيه (للمالك). */
export function ActivityPage() {
  const [days, setDays] = useState(7);
  const { data, error, loading } = useApi<any>(`/api/admin/activity/overview?days=${days}`);
  const [emp, setEmp] = useState<any | null>(null);
  const sess = useApi<any>(emp ? `/api/admin/activity/sessions/${emp.employee_id}?days=${days}` : null);
  const raw = useApi<any>('/api/admin/activity?per_page=50');
  return (
    <>
      <PageTitle title={t('سجل النشاط')} extra={<Segmented value={days} onChange={(v) => setDays(v as number)}
        options={[{ value: 1, label: t('النهارده') }, { value: 7, label: t('أسبوع') }, { value: 30, label: t('شهر') }]} />} />
      <Err error={error} />
      <Table rowKey="employee_id" loading={loading} dataSource={data?.employees || []} onRow={(r: any) => ({ onClick: () => setEmp(r), style: { cursor: 'pointer' } })}
        columns={[
          { title: t('الموظف'), dataIndex: 'employee_name' },
          { title: t('الدور'), dataIndex: 'role', render: (v) => ROLE[v] || v },
          { title: t('آخر ظهور'), dataIndex: 'last_seen', render: ago },
          { title: t('الجلسات'), dataIndex: 'sessions' },
          { title: t('الوقت'), dataIndex: 'total_minutes', render: (v) => (v ? t('{0} ساعة', Math.round(v / 60 * 10) / 10) : '—') },
          { title: t('أفعال حقيقية'), dataIndex: 'real_actions' },
        ]} />
      <Card title={t('آخر الطلبات على السيستم')} style={{ marginTop: 16 }}>
        <Table size="small" rowKey={(r: any) => r.created_at + r.path} loading={raw.loading} dataSource={raw.data?.items || []} scroll={{ x: 900 }}
          columns={[{ title: t('الوقت'), dataIndex: 'created_at', render: dt }, { title: t('مين'), dataIndex: 'employee_name' },
            { title: t('العملية'), render: (_, r: any) => <span dir="ltr">{r.method} {r.path}</span> }, { title: t('المكان'), render: (_, r: any) => [r.geo_city, r.geo_country].filter(Boolean).join(t('، ')) || '—' },
            { title: 'IP', dataIndex: 'ip_address', render: (v) => <span dir="ltr">{v}</span> }]} />
      </Card>
      <Drawer open={!!emp} onClose={() => setEmp(null)} title={t('جلسات {0}', emp?.employee_name || '')} width={520}>
        <Table size="small" rowKey={(r: any) => r.start || r.started_at} loading={sess.loading} dataSource={sess.data?.sessions || []}
          columns={[{ title: t('البداية'), render: (_, r: any) => dt(r.start || r.started_at) }, { title: t('النهاية'), render: (_, r: any) => dt(r.end || r.ended_at) },
            { title: t('المدة'), render: (_, r: any) => t('{0} د', Math.round(r.minutes || r.duration_min || 0)) }, { title: t('طلبات'), render: (_, r: any) => r.requests ?? '—' }]} />
      </Drawer>
    </>
  );
}

export function EmptyPage({ title }: { title: string }) {
  return <><PageTitle title={title} /><Empty /></>;
}
